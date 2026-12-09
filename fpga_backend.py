"""Live FPGA Resource Pool backend bridging ic00 to vhost2 (10.11.42.118)."""

from __future__ import annotations

import io
import json
import math
import os
import pty
import re
import select
import shlex
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

TZ_BJ = timezone(timedelta(hours=8))

SLOTS = ("FA1", "FA2", "FB1", "FB2")
SLOT_META: dict[str, dict[str, Any]] = {
    "FA1": {"id": "FPGA-01", "slot": "FA1", "tab_num": 0, "location": "RA0_MB0_FA1", "port": 53533, "model": "VP1902", "board": "VPS VP1902"},
    "FA2": {"id": "FPGA-02", "slot": "FA2", "tab_num": 1, "location": "RA0_MB0_FA2", "port": 53534, "model": "VP1902", "board": "VPS VP1902"},
    "FB1": {"id": "FPGA-03", "slot": "FB1", "tab_num": 2, "location": "RA0_MB0_FB1", "port": 53536, "model": "VP1902", "board": "VPS VP1902"},
    "FB2": {"id": "FPGA-04", "slot": "FB2", "tab_num": 3, "location": "RA0_MB0_FB2", "port": 53537, "model": "VP1902", "board": "VPS VP1902"},
}

DEFAULT_SSH_ALIAS = os.environ.get("FPGA_SSH_ALIAS", "fpga-118")
MOTHERBOARD_IP = "10.11.42.117"
MOTHERBOARD_TYPE = os.environ.get("FPGA_MOTHERBOARD_TYPE", "MB-CS-4M-R1")
PROFPGA_CFG_PATH = "/home/nuc/redreserve_203/redreserve-genfarm.out/outputs/system0_RA0_MB0.cfg"
LOCAL_BRIDGE_HOST = "vhost2"
LOCAL_VPS2026_ROOT = Path("/data/tools/VPS-2026.2")
LOCAL_PROFPGA2026_ROOT = Path("/data/tools/PROFPGA_CS-2026.2")
REMOTE_WORK_ROOT = "/home/nuc/fpga_bitfile/yang.su/web_runs"
REMOTE_UPLOAD_ROOT = "/home/nuc/fpga_bitfile/yang.su/web_uploads"
DEFAULT_IMAGE_PATH = "/home/nuc/fpga_bitfile/yang.su/test_xgmac_redcomp.out.tar.gz"
PLATFORM_USER = "yang.su (web)"

DEFAULT_CATALOG: list[dict[str, Any]] = [
    {
        "id": "test_xgmac",
        "name": "test_xgmac_redcomp.out.tar.gz",
        "project": "XGMAC 4-Lane (redcomp.out)",
        "model": "VP1902",
        "board": "VPS VP1902",
        "version": "2026-11-16",
        "remote_path": DEFAULT_IMAGE_PATH,
        "suppress_ids": [24486],
        "system": "system0",
        "source": "catalog",
    }
]


class BackendError(Exception):
    status_code = 500


class BadRequestError(BackendError):
    status_code = 400


class NotFoundError(BackendError):
    status_code = 404


class ConflictError(BackendError):
    status_code = 409


@dataclass
class SSHResult:
    returncode: int
    stdout: str
    stderr: str


class SSHRunner(Protocol):
    def run(self, script: str, timeout: int = 30, on_line=None) -> SSHResult: ...
    def upload(self, local_path: Path, remote_path: str, timeout: int = 180) -> SSHResult: ...


class SubprocessSSHRunner:
    def __init__(self, host_alias: str = DEFAULT_SSH_ALIAS):
        self.host_alias = host_alias

    def run(self, script: str, timeout: int = 30, on_line=None) -> SSHResult:
        cmd = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", self.host_alias, "bash", "-s"]
        if on_line is None:
            try:
                proc = subprocess.run(cmd, input=script, text=True, capture_output=True, timeout=timeout)
                return SSHResult(proc.returncode, proc.stdout, proc.stderr)
            except subprocess.TimeoutExpired as exc:
                return SSHResult(124, exc.stdout or "", f"SSH command timed out after {timeout}s")
            except OSError as exc:
                return SSHResult(255, "", str(exc))

        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            return SSHResult(255, "", str(exc))

        assert proc.stdin and proc.stdout and proc.stderr
        try:
            proc.stdin.write(script)
            proc.stdin.close()
        except OSError:
            pass

        out_lines: list[str] = []
        err_chunks: list[str] = []

        def _drain_err() -> None:
            err_chunks.append(proc.stderr.read())

        t_err = threading.Thread(target=_drain_err, daemon=True)
        t_err.start()

        deadline = time.monotonic() + timeout
        timed_out = False
        for line in proc.stdout:
            out_lines.append(line)
            try:
                on_line(line.rstrip("\r\n"))
            except Exception:
                pass
            if time.monotonic() > deadline:
                timed_out = True
                proc.kill()
                break

        try:
            remaining = max(0.5, deadline - time.monotonic())
            rc = proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            rc = 124
        t_err.join(timeout=2)
        stderr = "".join(err_chunks)
        if timed_out:
            return SSHResult(124, "".join(out_lines), stderr or f"SSH command timed out after {timeout}s")
        return SSHResult(rc, "".join(out_lines), stderr)

    def upload(self, local_path: Path, remote_path: str, timeout: int = 180) -> SSHResult:
        try:
            proc = subprocess.run(
                [
                    "scp",
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "ConnectTimeout=5",
                    str(local_path),
                    f"{self.host_alias}:{remote_path}",
                ],
                text=True,
                capture_output=True,
                timeout=timeout,
            )
            return SSHResult(proc.returncode, proc.stdout, proc.stderr)
        except subprocess.TimeoutExpired:
            return SSHResult(124, "", f"SCP upload timed out after {timeout}s")
        except OSError as exc:
            return SSHResult(255, "", str(exc))


def now_bj_iso() -> str:
    return datetime.now(TZ_BJ).isoformat(timespec="seconds")


def now_bj_hms() -> str:
    return datetime.now(TZ_BJ).strftime("%H:%M:%S")


def parse_profpga_reservations(text: str) -> dict[str, Any]:
    serial = None
    hw_time = None
    slots: dict[str, dict[str, Any]] = {}
    clocks: dict[str, dict[str, Any]] = {}
    resources_by_job: dict[int, list[str]] = {}

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("Serial number:"):
            serial = line.split(":", 1)[1].strip()
        elif line.startswith("Hardware date/time:"):
            hw_time = line.split(":", 1)[1].strip()
        elif "|" in line and not line.startswith("Resource"):
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 5:
                continue
            resource, job_str, user, host, since = parts[:5]
            extra = parts[6] if len(parts) > 6 else ""
            if not job_str or not job_str.isdigit():
                continue
            jid = int(job_str)
            entry = {
                "resource": resource,
                "job_id": jid,
                "user": user,
                "host": host,
                "since_raw": since,
                "extra": extra,
            }
            res_list = resources_by_job.setdefault(jid, [])
            if resource not in res_list:
                res_list.append(resource)
            upper = resource.upper()
            if upper in SLOTS:
                slots[upper] = entry
            elif upper.startswith("CLK") or upper.startswith("SYNC"):
                clocks[resource] = entry

    return {
        "serial": serial,
        "hw_time": hw_time,
        "slots": slots,
        "clocks": clocks,
        "resources_by_job": resources_by_job,
    }


class StateStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write_unlocked(self._default_state())

    @staticmethod
    def _default_state() -> dict[str, Any]:
        return {
            "soft_locks": {},
            "sessions": {},
            "uploaded_images": [],
            "logs": [],
        }

    def _write_unlocked(self, data: dict[str, Any]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def read(self) -> dict[str, Any]:
        with self._lock:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = self._default_state()
            for key, default in self._default_state().items():
                data.setdefault(key, default if not isinstance(default, (dict, list)) else type(default)())
            return data

    def update(self, fn) -> dict[str, Any]:
        with self._lock:
            data = self.read()
            fn(data)
            self._write_unlocked(data)
            return data

    def append_log(self, level: str, msg: str) -> dict[str, str]:
        entry = {"time": now_bj_hms(), "iso": now_bj_iso(), "level": level.upper(), "msg": msg}

        def _add(data: dict[str, Any]) -> None:
            data["logs"].insert(0, entry)
            del data["logs"][500:]

        self.update(_add)
        return entry


def reconcile_devices(
    snapshot: dict[str, Any],
    state: dict[str, Any],
    programming_slots: dict[str, dict[str, Any]] | None = None,
    local_active_slots: set[str] | None = None,
) -> list[dict[str, Any]]:
    programming_slots = programming_slots or {}
    local_active_slots = local_active_slots or set()
    parsed = parse_profpga_reservations(snapshot.get("profpga_raw", ""))
    board_slots = parsed["slots"]
    resources_by_job = parsed.get("resources_by_job", {})
    sched_by_slot = {row["slot"].upper(): row for row in snapshot.get("scheduler", []) if row.get("slot")}
    proc_by_slot = {row["slot"].upper(): row for row in snapshot.get("processes", []) if row.get("slot")}
    runtime_procs = list(snapshot.get("runtime_procs", []))
    tmux_set = set(snapshot.get("tmux_sessions", []))
    sessions = state.get("sessions", {})
    soft_locks = state.get("soft_locks", {})

    devices: list[dict[str, Any]] = []
    for slot in SLOTS:
        meta = SLOT_META[slot]
        sched = sched_by_slot.get(slot)
        board = board_slots.get(slot)
        proc = proc_by_slot.get(slot)
        sess = sessions.get(slot)
        soft = soft_locks.get(slot)
        prog = programming_slots.get(slot)

        sess_alive = bool(
            sess
            and (
                (sess.get("runtime_mode") == "local_2026" and slot in local_active_slots)
                or (sess.get("tmux_session") in tmux_set)
            )
        )
        has_hw_lock = bool(sched or board)

        # Resolve owner preferring full DB owner -> board owner -> displayed scheduler owner
        hw_owner = None
        if sched:
            hw_owner = sched.get("db_owner") or sched.get("displayed_owner")
        if not hw_owner and board:
            hw_owner = board.get("user")

        host_name = (board.get("host") if board else None) or "vhost2"
        rid = sched.get("resid") if sched else None
        job_id = (board.get("job_id") if board else None) or (sched.get("board_job") if sched else None)
        since_raw = board.get("since_raw") if board else None

        image_label = None
        if proc and proc.get("project"):
            image_label = proc["project"]

        if prog:
            state_str = "programming"
            owner = PLATFORM_USER
            image_label = prog.get("image_name")
            selectable = True
            session_active = False
            resettable = False
            releasable = False
        elif sess_alive:
            state_str = "owned"
            owner = PLATFORM_USER
            image_label = sess.get("image_name") or image_label
            selectable = True
            session_active = True
            resettable = True
            releasable = True
        elif has_hw_lock:
            state_str = "busy"
            owner = hw_owner or "unknown"
            if proc and proc.get("label") and owner == "nuc":
                owner = f"nuc ({proc['label']})"
            selectable = False
            session_active = False
            resettable = False
            releasable = False
        elif soft:
            state_str = "owned"
            owner = PLATFORM_USER
            selectable = True
            session_active = False
            resettable = False
            releasable = True
        else:
            state_str = "available"
            owner = None
            selectable = True
            session_active = False
            resettable = False
            releasable = False

        # Build transparent per-slot lock diagnostics for Lab Ops / Stale Lock Cleanup
        held_resources = list(resources_by_job.get(job_id, [])) if job_id is not None else []
        board_owner_raw = board.get("user") if board else None
        is_local_host = (host_name or "").lower() == LOCAL_BRIDGE_HOST
        matching_procs: list[dict[str, Any]] = []
        if proc:
            matching_procs.append(
                {
                    "pid": proc.get("pid"),
                    "comm": "redsm",
                    "user": board_owner_raw or hw_owner or "nuc",
                    "project": proc.get("project"),
                    "label": proc.get("label"),
                }
            )
        if is_local_host and board_owner_raw:
            seen_pids = {p.get("pid") for p in matching_procs if p.get("pid") is not None}
            for rp in runtime_procs:
                if rp.get("user") == board_owner_raw and rp.get("pid") not in seen_pids:
                    matching_procs.append(rp)
                    seen_pids.add(rp.get("pid"))

        if state_str == "available":
            lock_source = "none"
            stale_status = "none"
            process_check = "n/a"
            cleanup_eligible = False
            force_cleanup_available = False
            manual_cmd = ""
            diag_summary = f"{slot} is free (no board lock and no scheduler reservation)."
        elif state_str == "programming":
            lock_source = "platform_session"
            stale_status = "active"
            process_check = "verified_running"
            cleanup_eligible = False
            force_cleanup_available = False
            manual_cmd = ""
            diag_summary = f"{slot} is currently being programmed by the web platform."
        elif sess_alive:
            lock_source = "platform_session"
            stale_status = "active"
            process_check = "verified_running"
            cleanup_eligible = False
            force_cleanup_available = False
            manual_cmd = ""
            if sess.get("runtime_mode") == "local_2026":
                diag_summary = f"Active local VPS-2026.2 redrun session on fpga01 (pid {sess.get('pid', '?')})."
            else:
                diag_summary = f"Active platform redrun session in tmux '{sess.get('tmux_session')}'."
        elif soft and not has_hw_lock:
            lock_source = "soft_lock"
            stale_status = "active"
            process_check = "n/a"
            cleanup_eligible = False
            force_cleanup_available = False
            manual_cmd = ""
            diag_summary = "Soft-reserved in web console only (no hardware lock acquired yet)."
        else:
            if sched and board:
                lock_source = "scheduler_and_board"
            elif board:
                lock_source = "board_only"
            else:
                lock_source = "scheduler_only"

            if not is_local_host:
                process_check = "remote_host_unverifiable"
            elif matching_procs:
                process_check = "verified_running"
            else:
                process_check = "verified_no_process"

            manual_cmd = (
                f"profpga_cs_run {PROFPGA_CFG_PATH} --kill-reservation {job_id}"
                if (board and job_id is not None)
                else ""
            )

            if lock_source == "board_only" and is_local_host and process_check == "verified_no_process":
                stale_status = "stale_orphan"
                cleanup_eligible = True
                force_cleanup_available = True
                res_txt = ", ".join(held_resources) if held_resources else slot
                diag_summary = (
                    f"Residual board-only lock: Job #{job_id} ({board_owner_raw}@{host_name}"
                    f"{f' since {since_raw}' if since_raw else ''}) holds [{res_txt}], "
                    f"but no scheduler reservation (rid) and no live redrun/redsm process exist on 10.11.42.118. Safe to clean up."
                )
            elif lock_source == "board_only" and not is_local_host:
                stale_status = "remote_board_only"
                cleanup_eligible = False
                force_cleanup_available = True
                diag_summary = (
                    f"Board-only lock without scheduler rid: Job #{job_id} ({owner}@{host_name}"
                    f"{f' since {since_raw}' if since_raw else ''}). Origin host is '{host_name}' — "
                    f"processes on remote host cannot be verified from 118; confirm with {owner} before force-clearing."
                )
            elif lock_source == "scheduler_and_board":
                stale_status = "active"
                cleanup_eligible = False
                force_cleanup_available = False
                diag_summary = (
                    f"Active reservation: Job #{job_id} + scheduler rid {rid} ({owner}@{host_name}"
                    f"{f' since {since_raw}' if since_raw else ''}). Protected against accidental cleanup."
                )
            else:
                stale_status = "active"
                cleanup_eligible = False
                force_cleanup_available = False
                diag_summary = (
                    f"Active lock on {slot} ({owner}@{host_name}); "
                    f"{len(matching_procs)} matching runtime process(es) detected on 118."
                    if matching_procs
                    else f"Scheduler lock active (rid {rid}, owner {owner})."
                )

        devices.append(
            {
                "id": meta["id"],
                "slot": slot,
                "tab_num": meta["tab_num"],
                "location": meta["location"],
                "port": meta["port"],
                "model": meta["model"],
                "board": meta["board"],
                "serial": parsed["serial"] or "B793801",
                "server": host_name,
                "state": state_str,
                "owner": owner,
                "image": image_label,
                "rid": str(rid) if rid is not None else None,
                "job_id": job_id,
                "since_raw": since_raw,
                "selectable": selectable,
                "session_active": session_active,
                "soft_reserved": bool(soft and not session_active and not has_hw_lock),
                "resettable": resettable,
                "releasable": releasable,
                "work_dir": sess.get("work_dir") if sess_alive else None,
                "tmux_session": sess.get("tmux_session") if sess_alive else None,
                "lock_info": {
                    "lock_source": lock_source,
                    "stale_status": stale_status,
                    "process_check": process_check,
                    "held_resources": held_resources,
                    "running_procs": matching_procs,
                    "cleanup_eligible": cleanup_eligible,
                    "force_cleanup_available": force_cleanup_available,
                    "manual_cmd": manual_cmd,
                    "summary": diag_summary,
                },
            }
        )
    return devices


def _build_probe_script(image_paths: list[str]) -> str:
    paths_json = json.dumps(image_paths)
    return f"""# PROBE_SNAPSHOT_V1
set -eo pipefail
if ! type module >/dev/null 2>&1; then
    source /etc/profile.d/modules.sh >/dev/null 2>&1 || true
fi
source /fpga/env_vp1902.sh >/dev/null 2>&1
python3 -B - <<'PY'
import json, os, re, sqlite3, subprocess, sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, '/home/nuc/.local/libexec/vp19d')
tz_bj = timezone(timedelta(hours=8))
out = {{
    'host_time_bj': datetime.now(tz_bj).strftime('%Y-%m-%dT%H:%M:%S+08:00'),
    'scheduler': [],
    'tmux_sessions': [],
    'profpga_raw': '',
    'profpga_rc': -1,
    'images': [],
    'processes': [],
    'runtime_procs': [],
}}

try:
    import fpga_job_audit as a
    rows = a.scheduler_reservations(only_current=False)
    details = {{}}
    try:
        with sqlite3.connect(a.DB.as_uri() + '?mode=ro', uri=True) as db:
            for rid, owner, job in db.execute('SELECT id, user, j_id FROM reservation'):
                details[str(rid)] = (owner, job)
    except Exception:
        pass
    for r in rows:
        db_owner, db_job = details.get(str(r.resid), (None, None))
        out['scheduler'].append({{
            'slot': r.slot,
            'resid': str(r.resid),
            'displayed_owner': r.owner,
            'db_owner': db_owner,
            'board_job': db_job,
        }})
except Exception as exc:
    out['scheduler_error'] = str(exc)

p = subprocess.run(
    ['profpga_cs_run', '/home/nuc/redreserve_203/redreserve-genfarm.out/outputs/system0_RA0_MB0.cfg', '--get-reservations', 'all'],
    universal_newlines=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
)
out['profpga_rc'] = p.returncode
out['profpga_raw'] = p.stdout + ('\\n' + p.stderr if p.stderr else '')

t = subprocess.run(['tmux', 'list-sessions', '-F', '#{{session_name}}'], universal_newlines=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
if t.returncode == 0:
    out['tmux_sessions'] = [ln.strip() for ln in t.stdout.splitlines() if ln.strip()]

slot_by_tab = {{'0': 'FA1', '1': 'FA2', '2': 'FB1', '3': 'FB2'}}
runtime_comms = set(['redrun', 'redsm', 'redarb_mmi', 'redhwserver', 'rtlcwrapper', 'vivado', 'hw_server', 'fa1_native'])
ps = subprocess.run(['ps', '-ww', '-eo', 'pid=,user=,stat=,comm=,args='], universal_newlines=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
for ln in ps.stdout.splitlines():
    parts = ln.strip().split(None, 4)
    if len(parts) < 5:
        continue
    try:
        pid = int(parts[0])
    except ValueError:
        continue
    puser, pstat, pcomm, args = parts[1], parts[2], parts[3], parts[4]
    if pstat and pstat[0] not in 'ZXx' and (pcomm in runtime_comms or pcomm.startswith('start_bitfile')):
        out['runtime_procs'].append({{'pid': pid, 'user': puser, 'comm': pcomm, 'args': args[:160]}})
    if 'redsm' in args and '-compile_dir' in args and '-out_dir' in args:
        m_out = re.search(r'-out_dir\\s+(\\S+)', args)
        m_cmp = re.search(r'-compile_dir\\s+(\\S+)', args)
        if not m_out:
            continue
        out_dir = m_out.group(1)
        slot = None
        label = None
        m_fpga = re.search(r'/tmp/([^/]+)/fpga([0-3])(?:$|/)', out_dir)
        if m_fpga:
            label = m_fpga.group(1)
            slot = slot_by_tab.get(m_fpga.group(2))
        else:
            m_slot = re.search(r'(FA1|FA2|FB1|FB2)', out_dir, re.IGNORECASE)
            if m_slot:
                slot = m_slot.group(1).upper()
        proj = None
        if m_cmp:
            cmp_path = m_cmp.group(1).rstrip('/')
            if cmp_path.endswith('/redcomp.out'):
                proj = os.path.basename(os.path.dirname(cmp_path))
            else:
                proj = os.path.basename(cmp_path)
        if slot:
            out['processes'].append({{'pid': pid, 'slot': slot, 'label': label, 'project': proj, 'out_dir': out_dir}})

for path in {paths_json}:
    exists = os.path.isfile(path)
    size = os.path.getsize(path) if exists else 0
    out['images'].append({{'path': path, 'exists': exists, 'size': size}})

print(json.dumps(out))
PY
"""


def _build_prepare_script(work_dir: str, archive_path: str, slot: str, system_name: str, suppress_ids: list[int]) -> str:
    location = SLOT_META[slot]["location"]
    suppress_lines = "\n".join(
        f'if {{[catch {{suppress -id {sid}}} sup_res]}} {{ puts "WEB_WARN:suppress_{sid}=$sup_res" }}'
        for sid in suppress_ids
    )
    q_work = shlex.quote(work_dir)
    q_arch = shlex.quote(archive_path)
    return f"""# PROGRAM_PREPARE_V1
set -euo pipefail
mkdir -p {q_work}
cd {q_work}
tar -xzf {q_arch}
if [ ! -f redcomp.out/outputs/minimal_hardware.red22.cfg ]; then
    echo "Archive does not contain redcomp.out/outputs/minimal_hardware.red22.cfg" >&2
    exit 1
fi
for cfgf in redcomp.out/outputs/*.red22.cfg; do
    [ -f "$cfgf" ] && sed -i -E 's#ipaddr[[:space:]]*=[[:space:]]*"[^"]*";#ipaddr = "{MOTHERBOARD_IP}";#' "$cfgf"
done
cat > web_program.tcl <<'TCL_EOF'
puts "WEB_STAGE:configure"
{suppress_lines}
if {{[catch {{configure -system {system_name} -location {location}}} cfg_res]}} {{
    puts "WEB_ERROR:configure:$cfg_res"
    return -code error $cfg_res
}}
puts "WEB_STAGE:download"
if {{[catch {{download -v}} dl_res]}} {{
    puts "WEB_ERROR:download:$dl_res"
    return -code error $dl_res
}}
puts "WEB_STAGE:clocks_and_reset"
if {{[catch {{run}} run_res]}} {{
    puts "WEB_ERROR:run:$run_res"
    return -code error $run_res
}}
catch {{report clocks}}
set clk_rc [catch {{is_clock_running}} clk_val]
if {{$clk_rc != 0 || $clk_val ne "1"}} {{
    puts "WEB_ERROR:clocks:rc=$clk_rc val=$clk_val"
    return -code error "clocks failed"
}}
if {{[catch {{reset -deassert RST}} rst_res]}} {{
    puts "WEB_ERROR:reset_deassert:$rst_res"
    return -code error $rst_res
}}
set rst_val [get_reset_state -reset RST]
if {{$rst_val ne "De-assert"}} {{
    puts "WEB_ERROR:reset_readback:$rst_val"
    return -code error "reset readback failed"
}}
puts "WEB_PROGRAM_COMPLETE clocks=$clk_val RST=$rst_val"
TCL_EOF
echo "PREPARED_OK"
"""


def _build_execute_script(work_dir: str, tmux_session: str, slot: str, system_name: str, suppress_ids: list[int]) -> str:
    location = SLOT_META[slot]["location"]
    q_work = shlex.quote(work_dir)
    q_sess = shlex.quote(tmux_session)
    # Include key TCL strings in comment for traceability/audit
    audit_note = f"suppress -id {','.join(str(x) for x in suppress_ids)} ; configure -system {system_name} -location {location} ; download -v ; run ; reset -deassert RST"
    return f"""# PROGRAM_EXECUTE_V1 ({audit_note})
set -euo pipefail
WORK_DIR={q_work}
SESS={q_sess}
LOG="$WORK_DIR/console.log"
: > "$LOG"

if tmux has-session -t "$SESS" 2>/dev/null; then
    echo "tmux session $SESS already exists" >&2
    exit 1
fi

tmux new-session -d -s "$SESS" -c "$WORK_DIR"
tmux pipe-pane -o -t "$SESS" "cat >> '$LOG'"
tmux send-keys -t "$SESS" "if ! type module >/dev/null 2>&1; then source /etc/profile.d/modules.sh; fi; source /fpga/env_vp1902.sh && redrun -out_dir redrt.out -mode t" C-m

echo "WEB_STAGE:launch_redrun"
READY=0
for i in $(seq 1 60); do
    if grep -q "@redrun>" "$LOG" 2>/dev/null; then
        READY=1
        break
    fi
    sleep 1
done
if [ "$READY" != "1" ]; then
    echo "Timed out waiting for @redrun> prompt" >&2
    tail -n 30 "$LOG" >&2 || true
    tmux send-keys -t "$SESS" "quit" C-m || true
    sleep 2
    tmux kill-session -t "$SESS" 2>/dev/null || true
    exit 1
fi

tmux send-keys -t "$SESS" "source web_program.tcl" C-m

DONE=0
SEEN_CFG=0
SEEN_DL=0
SEEN_CLK=0
for i in $(seq 1 420); do
    if [ "$SEEN_CFG" = "0" ] && grep -q "WEB_STAGE:configure" "$LOG" 2>/dev/null; then
        SEEN_CFG=1; echo "WEB_STAGE:configure"
    fi
    if [ "$SEEN_DL" = "0" ] && grep -q "WEB_STAGE:download" "$LOG" 2>/dev/null; then
        SEEN_DL=1; echo "WEB_STAGE:download"
    fi
    if [ "$SEEN_CLK" = "0" ] && grep -q "WEB_STAGE:clocks_and_reset" "$LOG" 2>/dev/null; then
        SEEN_CLK=1; echo "WEB_STAGE:clocks_and_reset"
    fi
    if grep -q "WEB_PROGRAM_COMPLETE" "$LOG" 2>/dev/null; then
        DONE=1
        break
    fi
    if grep -q "WEB_ERROR:" "$LOG" 2>/dev/null; then
        echo "Programming failed inside redrun:" >&2
        grep -E "WEB_ERROR:|Error" "$LOG" | tail -n 25 >&2 || true
        tmux send-keys -t "$SESS" "quit" C-m || true
        sleep 3
        tmux send-keys -t "$SESS" "exit" C-m || true
        sleep 1
        tmux kill-session -t "$SESS" 2>/dev/null || true
        exit 1
    fi
    sleep 1
done

if [ "$DONE" != "1" ]; then
    echo "Timed out waiting for WEB_PROGRAM_COMPLETE" >&2
    tail -n 40 "$LOG" >&2 || true
    tmux send-keys -t "$SESS" "quit" C-m || true
    sleep 3
    tmux kill-session -t "$SESS" 2>/dev/null || true
    exit 1
fi

grep -E "WEB_PROGRAM_COMPLETE" "$LOG" | tail -n 1 || true
"""


def _build_reset_script(work_dir: str, tmux_session: str, nonce: str) -> str:
    q_work = shlex.quote(work_dir)
    q_sess = shlex.quote(tmux_session)
    tcl_name = f"web_reset_{nonce}.tcl"
    return f"""# RESET_SESSION_V1
set -euo pipefail
WORK_DIR={q_work}
SESS={q_sess}
LOG="$WORK_DIR/console.log"
if ! tmux has-session -t "$SESS" 2>/dev/null; then
    echo "tmux session $SESS is not running" >&2
    exit 1
fi
cat > "$WORK_DIR/{tcl_name}" <<'TCL_EOF'
if {{[catch {{reset -assert RST}} r1]}} {{ puts "WEB_RESET_ERROR_{nonce}:$r1"; return -code error $r1 }}
set s1 [get_reset_state -reset RST]
puts "WEB_RESET_ASSERT=$s1"
if {{[catch {{reset -deassert RST}} r2]}} {{ puts "WEB_RESET_ERROR_{nonce}:$r2"; return -code error $r2 }}
set s2 [get_reset_state -reset RST]
puts "WEB_RESET_DEASSERT=$s2"
if {{$s2 ne "De-assert"}} {{ puts "WEB_RESET_ERROR_{nonce}:state=$s2"; return -code error "RST state=$s2" }}
puts "WEB_RESET_COMPLETE_{nonce}"
TCL_EOF
tmux send-keys -t "$SESS" "source {tcl_name}" C-m
for i in $(seq 1 30); do
    if grep -q "WEB_RESET_COMPLETE_{nonce}" "$LOG" 2>/dev/null; then
        grep -E "WEB_RESET_ASSERT=|WEB_RESET_DEASSERT=|WEB_RESET_COMPLETE_{nonce}" "$LOG" | tail -n 5
        exit 0
    fi
    if grep -q "WEB_RESET_ERROR_{nonce}" "$LOG" 2>/dev/null; then
        grep "WEB_RESET_ERROR_{nonce}" "$LOG" | tail -n 5 >&2
        exit 1
    fi
    sleep 1
done
echo "Timed out waiting for reset readback" >&2
exit 1
"""


def _build_release_script(work_dir: str, tmux_session: str) -> str:
    q_work = shlex.quote(work_dir)
    q_sess = shlex.quote(tmux_session)
    return f"""# RELEASE_SESSION_V1
set -euo pipefail
SESS={q_sess}
WORK_DIR={q_work}
if tmux has-session -t "$SESS" 2>/dev/null; then
    tmux send-keys -t "$SESS" "quit" C-m
    for i in $(seq 1 45); do
        if ! pgrep -f "$WORK_DIR/redrt.out" >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
    tmux send-keys -t "$SESS" "exit" C-m || true
    sleep 1
    tmux kill-session -t "$SESS" 2>/dev/null || true
fi
echo "WEB_RELEASE_COMPLETE"
"""


def _build_remote_session_tcl_script(
    work_dir: str,
    tmux_session: str,
    action_tag: str,
    nonce: str,
    tcl_body: str,
    timeout_sec: int = 35,
) -> str:
    """Run an arbitrary nonce-delimited TCL block inside an active remote tmux redrun session on 118."""
    q_work = shlex.quote(work_dir)
    q_sess = shlex.quote(tmux_session)
    safe_tag = re.sub(r"[^A-Za-z0-9_]", "_", action_tag)
    tcl_name = f"web_{safe_tag}_{nonce}.tcl"
    eof_tok = f"TCL_EOF_{nonce}"
    wrapped_tcl = (
        f'puts "WEB_TCL_BEGIN_{nonce}"\n'
        f"{tcl_body.rstrip()}\n"
        f'puts "WEB_TCL_DONE_{nonce}"\n'
    )
    return f"""# SESSION_TCL_V1 ({safe_tag})
set -euo pipefail
WORK_DIR={q_work}
SESS={q_sess}
LOG="$WORK_DIR/console.log"
if ! tmux has-session -t "$SESS" 2>/dev/null; then
    echo "tmux session $SESS is not running" >&2
    exit 1
fi
cat > "$WORK_DIR/{tcl_name}" <<'{eof_tok}'
{wrapped_tcl}{eof_tok}
tmux send-keys -t "$SESS" "source {tcl_name}" C-m
for i in $(seq 1 {int(max(5, timeout_sec))}); do
    if grep -q "WEB_TCL_DONE_{nonce}" "$LOG" 2>/dev/null; then
        awk '/WEB_TCL_BEGIN_{nonce}/{{flag=1; buf=""; next}} /WEB_TCL_DONE_{nonce}/{{if(flag){{printf "%s", buf; exit 0}}}} flag{{buf=buf $0 ORS}}' "$LOG"
        exit 0
    fi
    if grep -q "WEB_TCL_ERR_{nonce}" "$LOG" 2>/dev/null; then
        grep "WEB_TCL_ERR_{nonce}" "$LOG" | tail -n 5 >&2
        exit 1
    fi
    sleep 1
done
echo "Timed out waiting for redrun TCL completion ({safe_tag})" >&2
exit 1
"""


_CLOCK_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\[\]/$-]{0,127}$")


def _validate_clock_ident(value: str, label: str = "clock") -> str:
    s = str(value or "").strip()
    if not s or not _CLOCK_IDENT_RE.match(s):
        raise BadRequestError(f"Invalid {label} identifier: {value!r}")
    return s


def _validate_positive_float(value: Any, label: str, lo: float, hi: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise BadRequestError(f"Invalid numeric {label}: {value!r}")
    if not math.isfinite(num) or num < lo or num > hi:
        raise BadRequestError(f"{label} must be between {lo} and {hi} (got {num}).")
    return num


def _validate_positive_int(value: Any, label: str, lo: int, hi: int) -> int:
    try:
        if isinstance(value, bool):
            raise ValueError("bool")
        num = int(value)
    except (TypeError, ValueError):
        raise BadRequestError(f"Invalid integer {label}: {value!r}")
    if num < lo or num > hi:
        raise BadRequestError(f"{label} must be between {lo} and {hi} (got {num}).")
    return num


def _parse_first_float(text: str) -> float | None:
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", str(text or ""))
    if not m:
        return None
    try:
        v = float(m.group(1))
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _build_clock_query_tcl(nonce: str) -> str:
    """Build a read-only TCL script that queries live clocks, periods, powerup defaults & RCM groups."""
    return f"""set _running 0
catch {{set _running [is_clock_running]}}
puts "WEB_CLK_RUNNING=$_running"
set _clks [list]
catch {{set _clks [get_clocks]}}
puts "WEB_CLK_LIST=$_clks"
foreach _c $_clks {{
    set _p ""
    set _pu ""
    catch {{set _p [get_period -clock $_c]}}
    catch {{set _pu [get_period -clock $_c -powerup]}}
    puts "WEB_CLK_ITEM=$_c|$_p|$_pu"
}}
set _mf ""
if {{[catch {{set _mf [rcm get_master_clock_freq]}} _merr]}} {{
    puts "WEB_RCM_MASTER_ERR=$_merr"
}} else {{
    puts "WEB_RCM_MASTER=$_mf"
}}
puts "WEB_REPORT_CLOCKS_BEGIN"
catch {{report clocks}}
puts "WEB_REPORT_CLOCKS_END"
puts "WEB_REPORT_RCM_BEGIN"
catch {{report rcm_groups}}
puts "WEB_REPORT_RCM_END"
"""


def parse_redrun_clock_snapshot(raw_output: str, slot: str = "") -> dict[str, Any]:
    """Parse structured markers + `report clocks` / `report rcm_groups` output from redrun."""
    text = (raw_output or "").replace("\r\n", "\n").replace("\r", "\n")
    running = False
    clk_items: dict[str, dict[str, Any]] = {}
    clk_order: list[str] = []
    master_freq_mhz: float | None = None
    master_freq_error: str | None = None

    for line in text.splitlines():
        s = line.strip()
        if s.startswith("WEB_CLK_RUNNING="):
            running = s.split("=", 1)[1].strip() == "1"
        elif s.startswith("WEB_CLK_ITEM="):
            payload = s.split("=", 1)[1]
            parts = payload.split("|")
            if parts and parts[0].strip():
                cname = parts[0].strip()
                per_ns = _parse_first_float(parts[1]) if len(parts) > 1 else None
                pu_ns = _parse_first_float(parts[2]) if len(parts) > 2 else None
                if cname not in clk_items:
                    clk_order.append(cname)
                clk_items[cname] = {
                    "name": cname,
                    "fpga": None,
                    "rcm_channel": None,
                    "period_ns": round(per_ns, 6) if per_ns and per_ns > 0 else None,
                    "freq_mhz": round(1000.0 / per_ns, 4) if per_ns and per_ns > 0 else None,
                    "powerup_period_ns": round(pu_ns, 6) if pu_ns and pu_ns > 0 else None,
                    "powerup_freq_mhz": round(1000.0 / pu_ns, 4) if pu_ns and pu_ns > 0 else None,
                    "reported_freq_mhz": None,
                    "status": "running" if running else "stopped",
                    "is_modified": False,
                }
        elif s.startswith("WEB_RCM_MASTER="):
            master_freq_mhz = _parse_first_float(s.split("=", 1)[1])
        elif s.startswith("WEB_RCM_MASTER_ERR="):
            master_freq_error = s.split("=", 1)[1].strip()

    def _extract_block(begin_tok: str, end_tok: str) -> str:
        m = re.search(rf"{re.escape(begin_tok)}\s*\n(.*?)\n\s*{re.escape(end_tok)}", text, re.DOTALL)
        return m.group(1).strip() if m else ""

    report_clocks = _extract_block("WEB_REPORT_CLOCKS_BEGIN", "WEB_REPORT_CLOCKS_END")
    report_rcm = _extract_block("WEB_REPORT_RCM_BEGIN", "WEB_REPORT_RCM_END")

    # Parse `report clocks` lines such as:
    #   Number of clocks in FPGA RA0_MB0_FA1: 1
    #   clk_core   (RCM_CD[0])   runs @    50.00 MHz
    cur_fpga: str | None = None
    for line in report_clocks.splitlines():
        m_fpga = re.search(r"Number\s+of\s+clocks\s+in\s+FPGA\s+(\S+?)\s*:", line, re.IGNORECASE)
        if m_fpga:
            cur_fpga = m_fpga.group(1)
            continue
        m_row = re.match(
            r"^\s*([A-Za-z_][A-Za-z0-9_.\[\]/$-]*)\s+\(([^)]+)\)\s+(runs|stopped|is\s+stopped)\s*(?:@\s*([0-9]+(?:\.[0-9]+)?)\s*(GHz|MHz|kHz|Hz))?",
            line,
            re.IGNORECASE,
        )
        if not m_row:
            continue
        cname, rcm_ch, st_raw, freq_str, unit = m_row.groups()
        rep_mhz: float | None = None
        if freq_str:
            val = float(freq_str)
            u = (unit or "MHz").lower()
            if u == "ghz":
                rep_mhz = val * 1000.0
            elif u == "khz":
                rep_mhz = val / 1000.0
            elif u == "hz":
                rep_mhz = val / 1_000_000.0
            else:
                rep_mhz = val
            rep_mhz = round(rep_mhz, 4)

        if cname not in clk_items:
            clk_order.append(cname)
            clk_items[cname] = {
                "name": cname,
                "fpga": cur_fpga,
                "rcm_channel": rcm_ch.strip(),
                "period_ns": round(1000.0 / rep_mhz, 6) if rep_mhz and rep_mhz > 0 else None,
                "freq_mhz": rep_mhz,
                "powerup_period_ns": None,
                "powerup_freq_mhz": None,
                "reported_freq_mhz": rep_mhz,
                "status": "running" if "run" in st_raw.lower() else "stopped",
                "is_modified": False,
            }
        else:
            item = clk_items[cname]
            item["fpga"] = cur_fpga or item["fpga"]
            item["rcm_channel"] = rcm_ch.strip()
            item["reported_freq_mhz"] = rep_mhz
            item["status"] = "running" if "run" in st_raw.lower() else "stopped"
            if item["freq_mhz"] is None and rep_mhz is not None:
                item["freq_mhz"] = rep_mhz
            if item["period_ns"] is None and rep_mhz and rep_mhz > 0:
                item["period_ns"] = round(1000.0 / rep_mhz, 6)

    # Mark clocks whose active period differs from powerup default (>0.1%)
    clocks_list: list[dict[str, Any]] = []
    for cname in clk_order:
        item = clk_items[cname]
        p_cur = item.get("period_ns")
        p_pu = item.get("powerup_period_ns")
        if p_cur and p_pu and p_pu > 0:
            item["is_modified"] = abs(p_cur - p_pu) / p_pu > 0.001
        clocks_list.append(item)

    # Parse `report rcm_groups` for group names & optional master clock info
    rcm_groups: list[dict[str, Any]] = []
    seen_groups: set[str] = set()
    for line in report_rcm.splitlines():
        m_g = re.search(r"(?:Group\s*Name|RCM\s*Group)\s*[:=]\s*([A-Za-z0-9_.-]+)", line, re.IGNORECASE)
        if m_g:
            gname = m_g.group(1).strip()
            if gname and gname not in seen_groups:
                seen_groups.add(gname)
                rcm_groups.append({"group": gname, "master_freq_mhz": master_freq_mhz})
    if not rcm_groups and (master_freq_mhz is not None or clocks_list):
        rcm_groups.append({"group": "default", "master_freq_mhz": master_freq_mhz})

    raw_parts = []
    if report_clocks:
        raw_parts.append("=== report clocks ===\n" + report_clocks)
    if report_rcm:
        raw_parts.append("=== report rcm_groups ===\n" + report_rcm)
    if master_freq_mhz is not None:
        raw_parts.append(f"=== rcm get_master_clock_freq ===\n{master_freq_mhz} MHz")
    elif master_freq_error:
        raw_parts.append(f"=== rcm get_master_clock_freq ===\n{master_freq_error}")

    return {
        "slot": slot,
        "running": running,
        "clocks": clocks_list,
        "rcm_groups": rcm_groups,
        "master_freq_mhz": round(master_freq_mhz, 4) if master_freq_mhz is not None else None,
        "master_freq_supported": master_freq_mhz is not None or master_freq_error is None,
        "raw_report": "\n\n".join(raw_parts).strip(),
        "checked_at_bj": now_bj_iso(),
    }


def _build_kill_reservation_script(job_id: int) -> str:
    return f"""# KILL_BOARD_RESERVATION_V1 (job_id={job_id})
set -euo pipefail
export RED_HOME=/home/nuc/fpga
if [ -f "$RED_HOME/profpga_cs/bin/linux/settings64.sh" ]; then
    source "$RED_HOME/profpga_cs/bin/linux/settings64.sh"
else
    if ! type module >/dev/null 2>&1; then
        source /etc/profile.d/modules.sh >/dev/null 2>&1 || true
    fi
    source /fpga/env_vp1902.sh >/dev/null 2>&1 || true
fi
profpga_cs_run {shlex.quote(PROFPGA_CFG_PATH)} --kill-reservation {int(job_id)}
"""


def _detect_archive_vps_version(data: bytes) -> str:
    """Inspect redcomp.out/outputs/package.info inside a .tar.gz archive to detect VPS version."""
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
            for member in tf.getmembers():
                if member.isfile() and member.name.endswith("package.info"):
                    fh = tf.extractfile(member)
                    if fh is None:
                        continue
                    txt = fh.read().decode("utf-8", errors="replace")
                    m = re.search(r"redcomp\s+release\s+version\s*:\s*(\S+)", txt, re.IGNORECASE)
                    if m:
                        return m.group(1).strip()
                    m2 = re.search(r"Version:\s*(\S+)", txt)
                    if m2:
                        return m2.group(1).strip()
    except Exception:
        pass
    return ""


def _local_vps2026_available() -> bool:
    return (LOCAL_VPS2026_ROOT / "bin" / "redrun").exists() and LOCAL_PROFPGA2026_ROOT.is_dir()


def _ensure_local_vps2026_home_overlay(base_dir: Path) -> Path:
    """Create a workspace-local RED_HOME symlink overlay merging VPS-2026.2 and PROFPGA_CS-2026.2.

    Both redrun and redarb_mmi expect `$RED_HOME/profpga_cs` (for board XML files such as
    `MB-CS-4M-R1.xml`) and `$RED_HOME/runtime/lib.linux64_gnu122` (for `libruntime_hal_skywalker.so`).
    This overlay merges them inside `<repo>/data/` without touching `/data/tools`.
    """
    home_overlay = (base_dir / "data" / "vps_2026_home_overlay").resolve()
    rt_overlay = home_overlay / "runtime"
    lib_dir = rt_overlay / "lib.linux64_gnu122"
    lib_dir.mkdir(parents=True, exist_ok=True)

    for item in LOCAL_VPS2026_ROOT.iterdir():
        if item.name in ("runtime", "profpga_cs"):
            continue
        dst = home_overlay / item.name
        if not dst.exists() and not dst.is_symlink():
            dst.symlink_to(item)

    profpga_src = LOCAL_PROFPGA2026_ROOT / "profpga_cs"
    profpga_dst = home_overlay / "profpga_cs"
    if profpga_dst.is_symlink():
        profpga_dst.unlink()
    boards_dst = profpga_dst / "boards"
    boards_dst.mkdir(parents=True, exist_ok=True)
    for item in profpga_src.iterdir():
        if item.name == "boards":
            continue
        dst = profpga_dst / item.name
        if not dst.exists() and not dst.is_symlink():
            dst.symlink_to(item)
    src_boards = profpga_src / "boards"
    if src_boards.is_dir():
        for item in src_boards.iterdir():
            dst = boards_dst / item.name
            if not dst.exists() and not dst.is_symlink():
                dst.symlink_to(item)
    custom_xml_dir = base_dir / "data" / "custom_board_xmls"
    if custom_xml_dir.is_dir():
        for item in custom_xml_dir.iterdir():
            if item.is_file():
                dst = boards_dst / item.name
                if dst.is_symlink() or dst.exists():
                    dst.unlink()
                dst.symlink_to(item)

    vps_rt = LOCAL_VPS2026_ROOT / "runtime"
    pro_rt_lib = LOCAL_PROFPGA2026_ROOT / "runtime" / "lib.linux64_gnu122"
    for item in vps_rt.iterdir():
        if item.name == "lib.linux64_gnu122":
            continue
        dst = rt_overlay / item.name
        if not dst.exists() and not dst.is_symlink():
            dst.symlink_to(item)
    for src_dir in (vps_rt / "lib.linux64_gnu122", pro_rt_lib):
        if src_dir.is_dir():
            for item in src_dir.iterdir():
                dst = lib_dir / item.name
                if dst.is_symlink() or dst.exists():
                    dst.unlink()
                dst.symlink_to(item)
    return home_overlay


def _local_vps2026_env(base_dir: Path) -> dict[str, str]:
    home_overlay = _ensure_local_vps2026_home_overlay(base_dir)
    profpga_cs_dir = home_overlay / "profpga_cs"
    env = dict(os.environ)
    env["RED_HOME"] = str(home_overlay)
    env["RED_RUNTIME_HOME"] = str(home_overlay / "runtime")
    env["RED_PROFPGA_CS_HOME"] = str(profpga_cs_dir)
    env["PROFPGA_CS"] = str(profpga_cs_dir)
    env["RED_DISABLE_OS_CHECK"] = "1"
    env["VMW_DISABLE_OS_CHECK"] = "1"
    env["MGLS_HOME"] = str(LOCAL_VPS2026_ROOT / "license" / "salt" / "salt_2.6.0" / "salt_sdk" / "lnx64")
    env.setdefault("MGLS_LICENSE_FILE", "27017@10.10.51.5")
    env.setdefault("SALT_LICENSE_SERVER", "27017@10.10.51.5")
    env.setdefault("REDRESERVE_HOST", "10.11.42.118:56024")
    extra_path = [
        str(home_overlay / "bin"),
        str(home_overlay / "runtime" / "bin"),
        str(home_overlay / "partitioner" / "bin"),
        str(profpga_cs_dir / "bin" / "linux" / "x86_64" / "el8"),
        str(LOCAL_PROFPGA2026_ROOT / "runtime" / "bin"),
    ]
    env["PATH"] = ":".join(extra_path) + ":" + env.get("PATH", "")
    extra_ld = [
        str(profpga_cs_dir / "lib" / "linux" / "x86_64" / "el8.gnu122"),
        str(LOCAL_VPS2026_ROOT / "debug" / "runtime" / "x86_64" / "lib"),
        str(LOCAL_VPS2026_ROOT / "jshpi" / "lib"),
        str(LOCAL_VPS2026_ROOT / "os3fp" / "lib" / "amd64.linux"),
        str(LOCAL_VPS2026_ROOT / "os3fp" / "TBX_25_0_0-VPS-18" / "lib" / "linux64_el30_gnu122"),
        "/usr/local/lib64",
    ]
    prev_ld = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = ":".join(extra_ld) + (":" + prev_ld if prev_ld else "")
    return env


def _build_remote_reserve_script(
    remote_res_dir: str,
    remote_archive: str,
    slot: str,
    system_name: str,
) -> str:
    """Acquire an official redreserve reservation on 118 (2025.3_1) for local VPS-2026.2 redrun handoff."""
    location = SLOT_META[slot]["location"]
    q_dir = shlex.quote(remote_res_dir)
    q_arch = shlex.quote(remote_archive)
    q_req = shlex.quote(f"{system_name}:{location}")
    q_cmt = shlex.quote(f"fpga_center_{slot}")
    return f"""# REMOTE_RESERVE_2026_HANDOFF_V1
set -euo pipefail
if ! type module >/dev/null 2>&1; then
    source /etc/profile.d/modules.sh >/dev/null 2>&1 || true
fi
source /fpga/env_vp1902.sh >/dev/null 2>&1
rm -rf {q_dir}
mkdir -p {q_dir}
trap 'rm -rf {q_dir}' EXIT
cd {q_dir}
tar -xzf {q_arch} redcomp.out/outputs
for cfgf in redcomp.out/outputs/*.cfg; do
    [ -f "$cfgf" ] && sed -i -E 's/profpga_cs_release[[:space:]]*=[[:space:]]*"[^"]*";/profpga_cs_release = "2025.4";/' "$cfgf"
done
redreserve -platform profpga_cs -request {q_req} -compile_dir redcomp.out -out_dir redrt.out -timeout 24h -comment {q_cmt} >&2
RES_FILE=$(find redrt.out/reservations -maxdepth 2 -name 'reservation_*.txt' | head -n 1)
if [ -z "$RES_FILE" ] || [ ! -s "$RES_FILE" ]; then
    echo "redreserve did not generate a reservation file" >&2
    exit 1
fi
echo "RES_JSON_BEGIN"
cat "$RES_FILE"
echo ""
echo "RES_JSON_END"
CFG_FILE=$(dirname "$RES_FILE")/profpga_temp.cfg
if [ -s "$CFG_FILE" ]; then
    echo "CFG_TEXT_BEGIN"
    cat "$CFG_FILE"
    echo ""
    echo "CFG_TEXT_END"
fi
"""


def _build_remote_release_res_script(reservation_id: str | None, board_job_id: int | None = None) -> str:
    """Release an external redreserve reservation on 118 and clear any lingering board job ID."""
    lines = [
        "# REMOTE_RELEASE_2026_HANDOFF_V1",
        "set -uo pipefail",
        "if ! type module >/dev/null 2>&1; then source /etc/profile.d/modules.sh >/dev/null 2>&1 || true; fi",
        "source /fpga/env_vp1902.sh >/dev/null 2>&1",
    ]
    if reservation_id:
        lines.append(f"redreserve -release {shlex.quote(str(reservation_id))} || true")
    if board_job_id is not None:
        lines.append(
            f"profpga_cs_run {shlex.quote(PROFPGA_CFG_PATH)} --kill-reservation {int(board_job_id)} >/dev/null 2>&1 || true"
        )
    lines.append('echo "RELEASE_HANDOFF_OK"')
    return "\n".join(lines) + "\n"


def _parse_reservation_json(stdout: str) -> dict[str, Any]:
    m = re.search(r"RES_JSON_BEGIN\s*(\{.*?\})\s*RES_JSON_END", stdout, re.DOTALL)
    if not m:
        raise RuntimeError(f"Reservation JSON markers not found in redreserve output: {stdout[-400:]}")
    return json.loads(m.group(1))


def _parse_reservation_cfg(stdout: str) -> str:
    m = re.search(r"CFG_TEXT_BEGIN\s*(.*?)\s*CFG_TEXT_END", stdout, re.DOTALL)
    return m.group(1).strip() if m else ""


def _patch_slot_cfg_for_direct_run(
    outputs_dir: Path,
    slot: str,
    used_clocks: set[int] | None = None,
    motherboard_type: str = MOTHERBOARD_TYPE,
) -> Path:
    """Select and patch the slot-specific .red22.cfg for direct TCP connection to MOTHERBOARD_IP.

    Ensures motherboard type matches physical board (e.g. MB-CS-4M-R1), IP/port match the slot,
    and clock/sync channel avoids any channels currently reserved by other jobs on the board.
    """
    slot_u = slot.upper()
    slot_l = slot_u.lower()
    port = str(SLOT_META[slot_u]["port"])
    occupied = set(used_clocks or ())

    alt_cfg = outputs_dir / f"alt_{slot_u}_minimal_hardware.red22.cfg"
    base_cfg = outputs_dir / "minimal_hardware.red22.cfg"
    target_cfg = alt_cfg if (slot_u != "FA1" and alt_cfg.is_file()) else base_cfg
    if not target_cfg.is_file():
        raise RuntimeError(f"Archive does not contain {base_cfg.name}")

    for cfg_path in outputs_dir.glob("*.red22.cfg"):
        txt = cfg_path.read_text(encoding="utf-8", errors="replace")
        txt = re.sub(r'ipaddr\s*=\s*"[^"]*";', f'ipaddr = "{MOTHERBOARD_IP}";', txt)
        txt = re.sub(r'type\s*=\s*"MB-CS-[^"]*";', f'type = "{motherboard_type}";', txt)
        cfg_path.write_text(txt, encoding="utf-8")

    txt = target_cfg.read_text(encoding="utf-8", errors="replace")
    if slot_u != "FA1" and target_cfg == alt_cfg:
        txt = re.sub(r'backend_fa1\s*=\s*"tcp";', f'backend_{slot_l} = "tcp";', txt)
        txt = re.sub(r'fa1_port\s*=\s*"[^"]*";', f'{slot_l}_port = "{port}";', txt)

    # Avoid colliding with motherboard Clk/Sync channels reserved by other active slots
    m_clk = re.search(r'\bclk_(\d+)\s*:', txt)
    if m_clk and occupied:
        cur_ch = int(m_clk.group(1))
        if cur_ch in occupied:
            free_channels = [ch for ch in range(8) if ch not in occupied]
            if free_channels:
                new_ch = free_channels[0]
                txt = re.sub(rf'\bclk_{cur_ch}\b', f'clk_{new_ch}', txt)
                txt = re.sub(rf'\bsync_{cur_ch}\b', f'sync_{new_ch}', txt)
                txt = re.sub(rf'\bLOC_CLK{cur_ch}\b', f'LOC_CLK{new_ch}', txt)
                txt = re.sub(rf'\bGLOBAL_CLK{cur_ch}\b', f'GLOBAL_CLK{new_ch}', txt)
                txt = re.sub(rf'\bLOC_SYNC{cur_ch}\b', f'LOC_SYNC{new_ch}', txt)
                txt = re.sub(rf'\bGLOBAL_SYNC{cur_ch}\b', f'GLOBAL_SYNC{new_ch}', txt)

    target_cfg.write_text(txt, encoding="utf-8")
    return target_cfg


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


class LocalRedrunSession:
    """Interactive PTY-backed local VPS-2026.2 redrun session (no tmux required on fpga01)."""

    def __init__(self, work_dir: Path, env: dict[str, str]):
        self.work_dir = work_dir
        self.log_path = work_dir / "console.log"
        self._lock = threading.RLock()
        self._buf = ""
        self._line_cb = None
        self._closed = False

        master_fd, slave_fd = pty.openpty()
        self.master_fd = master_fd
        try:
            self.proc = subprocess.Popen(
                ["redrun", "-out_dir", "redrt.out", "-mode", "t"],
                cwd=str(work_dir),
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                env=env,
                start_new_session=True,
                close_fds=True,
            )
        except Exception:
            os.close(master_fd)
            os.close(slave_fd)
            raise
        os.close(slave_fd)

        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()

    def _read_loop(self) -> None:
        partial = ""
        with self.log_path.open("a", encoding="utf-8", errors="replace") as lf:
            while True:
                try:
                    r, _, _ = select.select([self.master_fd], [], [], 0.25)
                except (OSError, ValueError):
                    break
                if r:
                    try:
                        chunk = os.read(self.master_fd, 4096)
                    except OSError:
                        break
                    if not chunk:
                        break
                    text = _ANSI_RE.sub("", chunk.decode("utf-8", errors="replace"))
                    lf.write(text)
                    lf.flush()
                    with self._lock:
                        self._buf += text
                        if len(self._buf) > 200000:
                            self._buf = self._buf[-150000:]
                        cb = self._line_cb
                    if cb:
                        partial += text
                        while "\n" in partial:
                            ln, partial = partial.split("\n", 1)
                            try:
                                cb(ln.rstrip("\r"))
                            except Exception:
                                pass
                elif self.proc.poll() is not None:
                    break

    def set_line_callback(self, cb) -> None:
        with self._lock:
            self._line_cb = cb

    def is_alive(self) -> bool:
        return self.proc.poll() is None

    def send(self, cmd: str) -> None:
        os.write(self.master_fd, (cmd.rstrip("\r\n") + "\n").encode("utf-8"))

    def snapshot_output(self) -> str:
        with self._lock:
            return self._buf

    def wait_for(self, marker: str, error_marker: str | None = None, timeout: float = 60.0) -> tuple[bool, str]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            txt = self.snapshot_output()
            if marker in txt:
                return True, txt
            if error_marker and error_marker in txt:
                return False, txt
            if not self.is_alive():
                time.sleep(0.2)
                return (marker in self.snapshot_output()), self.snapshot_output()
            time.sleep(0.25)
        return False, self.snapshot_output()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.is_alive():
                try:
                    self.send("quit")
                except OSError:
                    pass
                deadline = time.monotonic() + 30.0
                while time.monotonic() < deadline and self.is_alive():
                    time.sleep(0.25)
            if self.is_alive():
                try:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
                except OSError:
                    pass
                time.sleep(1.5)
            if self.is_alive():
                try:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
                except OSError:
                    pass
        finally:
            try:
                os.close(self.master_fd)
            except OSError:
                pass


class FPGAManager:
    def __init__(self, runner: SSHRunner | None = None, state_path: Path | None = None):
        self.base_dir = Path(__file__).resolve().parent
        self.runner: SSHRunner = runner or SubprocessSSHRunner()
        self.store = StateStore(state_path or (self.base_dir / "data" / "state.json"))
        self._op_lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._programming_slots: dict[str, dict[str, Any]] = {}
        self._last_snapshot_images: dict[str, dict[str, Any]] = {}
        self._local_sessions: dict[str, LocalRedrunSession] = {}

        if not self.store.read()["logs"]:
            self.store.append_log("INFO", "FPGA Control backend initialized (live bridge to fpga-118).")

    def _validate_slot(self, slot: str) -> str:
        s = (slot or "").strip().upper()
        if s not in SLOTS:
            raise NotFoundError(f"Unknown FPGA slot: {slot}")
        return s

    def _all_catalog_entries(self) -> list[dict[str, Any]]:
        state = self.store.read()
        entries = [dict(c) for c in DEFAULT_CATALOG]
        for u in state.get("uploaded_images", []):
            entries.append(dict(u))
        return entries

    def _probe(self) -> tuple[dict[str, Any] | None, str | None]:
        entries = self._all_catalog_entries()
        paths = [e["remote_path"] for e in entries if e.get("remote_path")]
        res = self.runner.run(_build_probe_script(paths), timeout=25)
        if res.returncode != 0:
            err = (res.stderr or res.stdout or f"SSH exit {res.returncode}").strip()
            return None, err
        try:
            snap = json.loads(res.stdout)
        except json.JSONDecodeError as exc:
            return None, f"Invalid probe JSON from 118: {exc}"
        for img in snap.get("images", []):
            self._last_snapshot_images[img["path"]] = img
        # Prune stale sessions whose tmux no longer exists and no hardware lock remains
        tmux_set = set(snap.get("tmux_sessions", []))
        parsed = parse_profpga_reservations(snap.get("profpga_raw", ""))
        sched_slots = {r["slot"].upper() for r in snap.get("scheduler", []) if r.get("slot")}

        with self._op_lock:
            local_active = {s for s, ls in self._local_sessions.items() if ls.is_alive()}

        def _cleanup(data: dict[str, Any]) -> None:
            for s in list(data["sessions"].keys()):
                sess = data["sessions"][s]
                is_local_alive = sess.get("runtime_mode") == "local_2026" and s in local_active
                is_remote_alive = sess.get("tmux_session") in tmux_set
                if not is_local_alive and not is_remote_alive and s not in parsed["slots"] and s not in sched_slots:
                    del data["sessions"][s]
            for s in list(data["soft_locks"].keys()):
                if s in parsed["slots"] or s in sched_slots:
                    del data["soft_locks"][s]

        self.store.update(_cleanup)
        return snap, None

    def list_devices(self) -> dict[str, Any]:
        snap, err = self._probe()
        if snap is None:
            offline = []
            for slot in SLOTS:
                meta = SLOT_META[slot]
                offline.append(
                    {
                        "id": meta["id"],
                        "slot": slot,
                        "tab_num": meta["tab_num"],
                        "location": meta["location"],
                        "port": meta["port"],
                        "model": meta["model"],
                        "board": meta["board"],
                        "serial": "B793801",
                        "server": "vhost2",
                        "state": "offline",
                        "owner": None,
                        "image": None,
                        "rid": None,
                        "job_id": None,
                        "since_raw": None,
                        "selectable": False,
                        "session_active": False,
                        "soft_reserved": False,
                        "resettable": False,
                        "releasable": False,
                    }
                )
            return {
                "connected": False,
                "error": err,
                "host": "10.11.42.118",
                "motherboard_ip": MOTHERBOARD_IP,
                "checked_at_bj": now_bj_iso(),
                "hw_time_raw": None,
                "devices": offline,
            }

        state = self.store.read()
        with self._op_lock:
            prog_copy = dict(self._programming_slots)
            local_active = {s for s, ls in self._local_sessions.items() if ls.is_alive()}
        devices = reconcile_devices(snap, state, prog_copy, local_active_slots=local_active)
        parsed = parse_profpga_reservations(snap.get("profpga_raw", ""))
        return {
            "connected": True,
            "error": None,
            "host": "10.11.42.118",
            "motherboard_ip": MOTHERBOARD_IP,
            "serial": parsed["serial"] or "B793801",
            "checked_at_bj": snap.get("host_time_bj") or now_bj_iso(),
            "hw_time_raw": parsed["hw_time"],
            "devices": devices,
        }

    def list_images(self) -> list[dict[str, Any]]:
        entries = self._all_catalog_entries()
        paths = [e["remote_path"] for e in entries if e.get("remote_path")]
        # Refresh image existence from 118 if not cached yet
        if any(p not in self._last_snapshot_images for p in paths):
            check_script = (
                "# CHECK_IMAGES_V1\n"
                "python3 -B - <<'PY'\n"
                f"import json, os\npaths = {json.dumps(paths)}\n"
                "print(json.dumps([{'path': p, 'exists': os.path.isfile(p), 'size': os.path.getsize(p) if os.path.isfile(p) else 0} for p in paths]))\n"
                "PY\n"
            )
            res = self.runner.run(check_script, timeout=15)
            if res.returncode == 0:
                try:
                    for item in json.loads(res.stdout):
                        self._last_snapshot_images[item["path"]] = item
                except json.JSONDecodeError:
                    pass
        result = []
        for entry in entries:
            info = self._last_snapshot_images.get(entry["remote_path"], {})
            item = dict(entry)
            lp = item.get("local_path")
            if lp and Path(lp).is_file():
                item["exists"] = True
                item["size"] = int(Path(lp).stat().st_size)
            else:
                item["exists"] = bool(info.get("exists", False))
                item["size"] = int(info.get("size", 0))
            result.append(item)
        return result

    def upload_image(
        self,
        filename: str,
        data: bytes,
        local_path: str | None = None,
        project: str | None = None,
    ) -> dict[str, Any]:
        base = Path(filename or "").name
        if not base or not (base.endswith(".tar.gz") or base.endswith(".tgz")):
            raise BadRequestError("Only redcomp.out .tar.gz / .tgz archives are supported for live VPS programming.")
        if not data:
            raise BadRequestError("Uploaded archive is empty.")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", base)
        stamp = datetime.now(TZ_BJ).strftime("%Y%m%d_%H%M%S")
        remote_name = f"{stamp}_{safe}"
        remote_path = f"{REMOTE_UPLOAD_ROOT}/{remote_name}"
        vps_version = _detect_archive_vps_version(data)

        saved_local = local_path if (local_path and Path(local_path).is_file()) else ""
        if not saved_local and vps_version.startswith("2026."):
            loc_dir = self.base_dir / "data" / "local_images"
            loc_dir.mkdir(parents=True, exist_ok=True)
            loc_file = loc_dir / remote_name
            loc_file.write_bytes(data)
            saved_local = str(loc_file)

        mk = self.runner.run(f"mkdir -p {shlex.quote(REMOTE_UPLOAD_ROOT)}", timeout=15)
        if mk.returncode != 0:
            raise BackendError(f"Failed to prepare upload directory on 118: {mk.stderr or mk.stdout}")

        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tf:
            tf.write(data)
            tmp_local = Path(tf.name)
        try:
            up = self.runner.upload(tmp_local, remote_path, timeout=300)
            if up.returncode != 0:
                raise BackendError(f"SCP upload to 118 failed: {up.stderr or up.stdout}")
        finally:
            tmp_local.unlink(missing_ok=True)

        img_id = f"upload_{uuid.uuid4().hex[:8]}"
        record = {
            "id": img_id,
            "name": safe,
            "project": project or (f"VPS {vps_version} redcomp.out" if vps_version else "Uploaded redcomp.out archive"),
            "model": "VP1902",
            "board": "VPS VP1902",
            "version": f"vps-{vps_version}" if vps_version else f"upload-{stamp}",
            "vps_version": vps_version,
            "local_path": saved_local,
            "remote_path": remote_path,
            "suppress_ids": [24486],
            "system": "system0",
            "source": "upload",
            "size": len(data),
            "exists": True,
        }
        self._last_snapshot_images[remote_path] = {"path": remote_path, "exists": True, "size": len(data)}

        def _add(st: dict[str, Any]) -> None:
            st["uploaded_images"].insert(0, record)

        self.store.update(_add)
        self.store.append_log("INFO", f"Uploaded archive {safe} ({len(data)} bytes) to 118:{remote_path}.")
        return record

    def _find_device(self, slot: str) -> dict[str, Any]:
        slot = self._validate_slot(slot)
        listing = self.list_devices()
        if not listing["connected"]:
            raise BackendError(f"Cannot reach 10.11.42.118: {listing['error']}")
        for d in listing["devices"]:
            if d["slot"] == slot:
                return d
        raise NotFoundError(f"Slot {slot} not found")

    def soft_reserve(self, slot: str) -> dict[str, Any]:
        slot = self._validate_slot(slot)
        with self._op_lock:
            dev = self._find_device(slot)
            if dev["state"] == "programming":
                raise ConflictError(f"{slot} is currently programming.")
            if dev["state"] == "busy":
                raise ConflictError(f"{slot} is currently in use by {dev['owner']}. Cannot reserve.")
            if dev["session_active"]:
                return dev

            def _set(st: dict[str, Any]) -> None:
                st["soft_locks"][slot] = {"owner": PLATFORM_USER, "since": now_bj_iso()}

            self.store.update(_set)
            self.store.append_log("INFO", f"Soft-reserved {slot} in web console (no hardware lock acquired until Program).")
            return self._find_device(slot)

    def start_program(self, slot: str, image_id: str) -> dict[str, Any]:
        slot = self._validate_slot(slot)
        images = {img["id"]: img for img in self.list_images()}
        img = images.get(image_id)
        if not img:
            raise NotFoundError(f"Image not found: {image_id}")
        if not img.get("exists"):
            raise BadRequestError(f"Archive not found on 118: {img['remote_path']}")

        with self._op_lock:
            if slot in self._programming_slots:
                raise ConflictError(f"{slot} already has a programming job running.")
            dev = self._find_device(slot)
            if dev["state"] == "busy":
                raise ConflictError(f"{slot} is occupied by {dev['owner']}. Refusing to program.")
            if dev["session_active"]:
                raise ConflictError(f"{slot} already has an active platform redrun session. Release it before reprogramming.")

            use_local_2026 = self._should_use_local_2026(img)
            job_id = f"job_{uuid.uuid4().hex[:10]}"
            stamp = datetime.now(TZ_BJ).strftime("%Y%m%d_%H%M%S")
            work_dir = (
                str((self.base_dir / "data" / "local_web_runs" / f"{slot}_{stamp}_{job_id}").resolve())
                if use_local_2026
                else f"{REMOTE_WORK_ROOT}/{slot}_{stamp}_{job_id}"
            )
            tmux_session = None if use_local_2026 else f"fpga_web_{slot}"
            job = {
                "job_id": job_id,
                "slot": slot,
                "device_id": SLOT_META[slot]["id"],
                "image_id": img["id"],
                "image_name": img["name"],
                "remote_path": img["remote_path"],
                "work_dir": work_dir,
                "tmux_session": tmux_session,
                "status": "running",
                "progress": 10,
                "stage": (
                    "Preflight passed · preparing local VPS 2026.2 workspace"
                    if use_local_2026
                    else "Preflight passed · preparing workspace on 118"
                ),
                "started_at": now_bj_iso(),
                "finished_at": None,
                "error": None,
            }
            self._jobs[job_id] = job
            self._programming_slots[slot] = job

        self.store.append_log("INFO", f"PROGRAM START [{slot}]: {img['name']} -> {SLOT_META[slot]['location']} (work_dir={work_dir}).")
        t = threading.Thread(target=self._run_program_job, args=(job_id, img), daemon=True)
        t.start()
        return dict(job)

    def _update_job(self, job_id: str, **kwargs: Any) -> None:
        with self._op_lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _should_use_local_2026(self, img: dict[str, Any]) -> bool:
        if not _local_vps2026_available():
            return False
        lp = img.get("local_path")
        if not lp or not Path(lp).is_file():
            return False
        ver = str(img.get("vps_version") or "").strip()
        if ver.startswith("2026."):
            return True
        try:
            ver = _detect_archive_vps_version(Path(lp).read_bytes())
        except OSError:
            ver = ""
        return ver.startswith("2026.")

    def _release_remote_reservation(self, reservation_id: str | None, board_job_id: int | None = None) -> None:
        if not reservation_id and board_job_id is None:
            return
        try:
            self.runner.run(_build_remote_release_res_script(reservation_id, board_job_id), timeout=30)
        except Exception:
            pass

    def _run_local_program_job(self, job_id: str, img: dict[str, Any]) -> None:
        job = self._jobs[job_id]
        slot = job["slot"]
        suppress_ids = img.get("suppress_ids") or [24486]
        system_name = img.get("system") or "system0"
        location = SLOT_META[slot]["location"]
        work_dir = Path(job["work_dir"]).resolve()
        work_dir.mkdir(parents=True, exist_ok=True)
        local_archive = Path(img["local_path"]).resolve()
        session: LocalRedrunSession | None = None
        reservation_id: str | None = None
        board_job_id: int | None = None

        try:
            self._update_job(job_id, progress=18, stage="Unpacking VPS 2026.2 archive on fpga01")
            with tarfile.open(str(local_archive), "r:gz") as tf:
                tf.extractall(str(work_dir))

            outputs_dir = work_dir / "redcomp.out" / "outputs"
            if not (outputs_dir / "minimal_hardware.red22.cfg").is_file():
                raise RuntimeError("Archive does not contain redcomp.out/outputs/minimal_hardware.red22.cfg")
            for cfg_path in outputs_dir.glob("*.red22.cfg"):
                txt = cfg_path.read_text(encoding="utf-8", errors="replace")
                txt = re.sub(r'ipaddr\s*=\s*"[^"]*";', f'ipaddr = "{MOTHERBOARD_IP}";', txt)
                cfg_path.write_text(txt, encoding="utf-8")

            # Acquire an official reservation from 118's redreserve-server (2025.3_1) so
            # redrun 2026.2 receives the exact clock_map (e.g. LOC_CLK1 -> LOC_CLK3), fpgas_map
            # (MB0/FA1 -> MB0/FB2), MB-CS-4M-R1 backend, and visible scheduler lock on 118.
            self._update_job(job_id, progress=28, stage=f"Acquiring redreserve reservation for {location} on 118")
            remote_res_dir = f"/tmp/fpga_web_res_{slot}_{job_id}"
            res_run = self.runner.run(
                _build_remote_reserve_script(remote_res_dir, img["remote_path"], slot, system_name),
                timeout=60,
            )
            if res_run.returncode != 0:
                detail = (res_run.stderr or res_run.stdout or "redreserve -request failed").strip()
                raise RuntimeError(f"Failed to acquire reservation on 118: {detail[-500:]}")

            res_data = _parse_reservation_json(res_run.stdout)
            res_cfg_text = _parse_reservation_cfg(res_run.stdout)
            reservation_id = str(res_data.get("reservation_id") or "")
            raw_jid = res_data.get("job_id")
            board_job_id = int(raw_jid) if raw_jid is not None else None
            res_file = work_dir / "reservation_1.txt"
            res_file.write_text(json.dumps(res_data, indent=2), encoding="utf-8")
            if res_cfg_text:
                patched_cfg = res_cfg_text.replace(remote_res_dir, str(work_dir))
                patched_cfg = re.sub(
                    r'profpga_cs_release\s*=\s*"[^"]*";',
                    'profpga_cs_release = "2026.2";',
                    patched_cfg,
                )
                (work_dir / "profpga_temp.cfg").write_text(patched_cfg + "\n", encoding="utf-8")

            clock_map = {}
            for ch in res_data.get("reserved_chassis") or []:
                if isinstance(ch, dict) and ch.get("clock_map"):
                    clock_map = ch["clock_map"]
                    break
            self.store.append_log(
                "INFO",
                f"[{slot}] Acquired 118 redreserve rid={reservation_id} (job_id={board_job_id}, clock_map={clock_map}) for local VPS-2026.2 redrun.",
            )

            suppress_lines = "\n".join(
                f'if {{[catch {{suppress -id {sid}}} sup_res]}} {{ puts "WEB_WARN:suppress_{sid}=$sup_res" }}'
                for sid in suppress_ids
            )
            tcl_script = (
                'puts "WEB_STAGE:configure"\n'
                f"{suppress_lines}\n"
                'if {[catch {configure} cfg_res]} {\n'
                '    puts "WEB_ERROR:configure:$cfg_res"\n'
                "    return -code error $cfg_res\n"
                "}\n"
                'puts "WEB_STAGE:download"\n'
                'if {[catch {download -v} dl_res]} {\n'
                '    puts "WEB_ERROR:download:$dl_res"\n'
                "    return -code error $dl_res\n"
                "}\n"
                'puts "WEB_STAGE:clocks_and_reset"\n'
                'if {[catch {run} run_res]} {\n'
                '    puts "WEB_ERROR:run:$run_res"\n'
                "    return -code error $run_res\n"
                "}\n"
                "catch {report clocks}\n"
                "set clk_rc [catch {is_clock_running} clk_val]\n"
                'if {$clk_rc != 0 || $clk_val ne "1"} {\n'
                '    puts "WEB_ERROR:clocks:rc=$clk_rc val=$clk_val"\n'
                '    return -code error "clocks failed"\n'
                "}\n"
                'set rst_val "N/A"\n'
                'if {[catch {reset -deassert RST} rst_res]} {\n'
                '    puts "WEB_WARN:reset_deassert=$rst_res"\n'
                "} else {\n"
                "    catch {set rst_val [get_reset_state -reset RST]}\n"
                "}\n"
                'puts "WEB_PROGRAM_COMPLETE clocks=$clk_val RST=$rst_val"\n'
            )
            (work_dir / "web_program.tcl").write_text(tcl_script, encoding="utf-8")

            self._update_job(job_id, progress=36, stage="Launching local VPS 2026.2 redrun on fpga01")
            env = _local_vps2026_env(self.base_dir)
            env["REDRESERVE_RESERVATION_FILE"] = str(res_file)
            session = LocalRedrunSession(work_dir, env)

            def _on_line(line: str) -> None:
                if "WEB_STAGE:configure" in line:
                    self._update_job(job_id, progress=55, stage=f"Configuring {location} (rid={reservation_id})")
                    self.store.append_log("INFO", f"[{slot}] redrun 2026.2 configure via reservation rid={reservation_id}.")
                elif "WEB_STAGE:download" in line:
                    self._update_job(job_id, progress=72, stage="Downloading PDI to VP1902")
                    self.store.append_log("INFO", f"[{slot}] Downloading PDI bitstream (download -v)...")
                elif "WEB_STAGE:clocks_and_reset" in line:
                    self._update_job(job_id, progress=88, stage="Starting clocks & releasing reset")
                    self.store.append_log("INFO", f"[{slot}] Starting clocks (run) and de-asserting RST...")

            session.set_line_callback(_on_line)
            ok_prompt, out_prompt = session.wait_for("@redrun>", timeout=60.0)
            if not ok_prompt:
                raise RuntimeError(f"Timed out waiting for local redrun 2026.2 @redrun> prompt:\n{out_prompt[-600:]}")

            self._update_job(job_id, progress=45, stage="Running web_program.tcl in redrun 2026.2")
            session.send("source web_program.tcl")
            ok_done, out_done = session.wait_for("WEB_PROGRAM_COMPLETE", error_marker="WEB_ERROR:", timeout=420.0)
            if not ok_done:
                raise RuntimeError(f"Local redrun 2026.2 programming failed:\n{out_done[-800:]}")

            self._update_job(job_id, progress=92, stage="Verifying clocks, reset readback & board lock")
            with self._op_lock:
                old = self._local_sessions.pop(slot, None)
                if old is not None:
                    old.close()
                self._local_sessions[slot] = session

            def _save_session(st: dict[str, Any]) -> None:
                st["soft_locks"].pop(slot, None)
                st["sessions"][slot] = {
                    "runtime_mode": "local_2026",
                    "pid": session.proc.pid,
                    "tmux_session": None,
                    "work_dir": str(work_dir),
                    "image_id": img["id"],
                    "image_name": img["name"],
                    "remote_path": img.get("remote_path", ""),
                    "local_path": str(local_archive),
                    "reservation_id": reservation_id,
                    "board_job_id": board_job_id,
                    "started_at": now_bj_iso(),
                    "job_id": job_id,
                }

            self.store.update(_save_session)
            self._update_job(
                job_id,
                status="completed",
                progress=100,
                stage="Programmed (VPS 2026.2) · clocks running (RST=De-assert)",
                finished_at=now_bj_iso(),
            )
            self.store.append_log(
                "PASS",
                f"PROGRAM DONE [{slot}]: {img['name']} running via local VPS-2026.2 redrun (pid={session.proc.pid}, rid={reservation_id}, clocks=1).",
            )
            session = None  # keep alive in self._local_sessions
        except Exception as exc:
            if session is not None:
                session.close()
            self._release_remote_reservation(reservation_id, board_job_id)
            err_msg = str(exc)
            self._update_job(
                job_id,
                status="failed",
                stage="Programming failed",
                error=err_msg,
                finished_at=now_bj_iso(),
            )
            self.store.append_log("ERROR", f"PROGRAM FAILED [{slot}]: {err_msg}")
        finally:
            with self._op_lock:
                self._programming_slots.pop(slot, None)

    def _run_program_job(self, job_id: str, img: dict[str, Any]) -> None:
        if self._should_use_local_2026(img):
            self._run_local_program_job(job_id, img)
            return

        job = self._jobs[job_id]
        slot = job["slot"]
        work_dir = job["work_dir"]
        tmux_session = job["tmux_session"]
        suppress_ids = img.get("suppress_ids") or [24486]
        system_name = img.get("system") or "system0"

        try:
            self._update_job(job_id, progress=20, stage="Unpacking redcomp.out archive on 118")
            prep_script = _build_prepare_script(work_dir, img["remote_path"], slot, system_name, suppress_ids)
            prep = self.runner.run(prep_script, timeout=120)
            if prep.returncode != 0:
                raise RuntimeError((prep.stderr or prep.stdout or "Archive unpack failed").strip())
            self.store.append_log("INFO", f"[{slot}] Unpacked {img['name']} and patched motherboard IP {MOTHERBOARD_IP}.")

            self._update_job(job_id, progress=35, stage="Launching redrun in tmux on 118")
            exec_script = _build_execute_script(work_dir, tmux_session, slot, system_name, suppress_ids)

            def _on_stage_line(line: str) -> None:
                if line == "WEB_STAGE:launch_redrun":
                    self._update_job(job_id, progress=40, stage="Starting redrun session")
                elif line == "WEB_STAGE:configure":
                    self._update_job(job_id, progress=55, stage=f"Configuring system0 / {SLOT_META[slot]['location']}")
                    self.store.append_log("INFO", f"[{slot}] redrun configure -system {system_name} -location {SLOT_META[slot]['location']}.")
                elif line == "WEB_STAGE:download":
                    self._update_job(job_id, progress=72, stage="Downloading PDI to VP1902")
                    self.store.append_log("INFO", f"[{slot}] Downloading PDI bitstream (download -v)...")
                elif line == "WEB_STAGE:clocks_and_reset":
                    self._update_job(job_id, progress=88, stage="Starting clocks & releasing reset")
                    self.store.append_log("INFO", f"[{slot}] Starting clocks (run) and de-asserting RST...")

            ex = self.runner.run(exec_script, timeout=460, on_line=_on_stage_line)
            if ex.returncode != 0 or "WEB_PROGRAM_COMPLETE" not in ex.stdout:
                detail = (ex.stderr or ex.stdout or f"redrun exited with code {ex.returncode}").strip()
                raise RuntimeError(detail[-600:])

            self._update_job(job_id, progress=90, stage="Verifying clocks, reset readback & board lock")

            def _save_session(st: dict[str, Any]) -> None:
                st["soft_locks"].pop(slot, None)
                st["sessions"][slot] = {
                    "tmux_session": tmux_session,
                    "work_dir": work_dir,
                    "image_id": img["id"],
                    "image_name": img["name"],
                    "remote_path": img["remote_path"],
                    "started_at": now_bj_iso(),
                    "job_id": job_id,
                }

            self.store.update(_save_session)
            self._update_job(
                job_id,
                status="completed",
                progress=100,
                stage="Programmed · clocks running (RST=De-assert)",
                finished_at=now_bj_iso(),
            )
            self.store.append_log("PASS", f"PROGRAM DONE [{slot}]: {img['name']} running in tmux '{tmux_session}' (clocks=1, RST=De-assert).")
        except Exception as exc:
            err_msg = str(exc)
            self._update_job(
                job_id,
                status="failed",
                stage="Programming failed",
                error=err_msg,
                finished_at=now_bj_iso(),
            )
            self.store.append_log("ERROR", f"PROGRAM FAILED [{slot}]: {err_msg}")
        finally:
            with self._op_lock:
                self._programming_slots.pop(slot, None)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._op_lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def reset_slot(self, slot: str) -> dict[str, Any]:
        slot = self._validate_slot(slot)
        with self._op_lock:
            dev = self._find_device(slot)
            if dev["state"] == "programming":
                raise ConflictError(f"{slot} is currently programming.")
            if not dev["session_active"]:
                if dev["state"] == "busy":
                    raise ConflictError(f"{slot} is owned by {dev['owner']}. Cannot reset another user's session.")
                raise ConflictError(f"{slot} has no active programmed redrun session to reset.")

            sess = self.store.read()["sessions"].get(slot)
            if not sess:
                raise ConflictError(f"No tracked session metadata for {slot}.")
            nonce = uuid.uuid4().hex[:8]
            if sess.get("runtime_mode") == "local_2026":
                ls = self._local_sessions.get(slot)
                if not ls or not ls.is_alive():
                    raise ConflictError(f"Local redrun 2026.2 session for {slot} is no longer running.")
                work_dir = Path(sess["work_dir"])
                tcl_name = f"web_reset_{nonce}.tcl"
                (work_dir / tcl_name).write_text(
                    f'if {{[catch {{reset -assert RST}} r1]}} {{ puts "WEB_RESET_ERROR_{nonce}:$r1"; return -code error $r1 }}\n'
                    'set s1 [get_reset_state -reset RST]\n'
                    'puts "WEB_RESET_ASSERT=$s1"\n'
                    f'if {{[catch {{reset -deassert RST}} r2]}} {{ puts "WEB_RESET_ERROR_{nonce}:$r2"; return -code error $r2 }}\n'
                    'set s2 [get_reset_state -reset RST]\n'
                    'puts "WEB_RESET_DEASSERT=$s2"\n'
                    f'if {{$s2 ne "De-assert"}} {{ puts "WEB_RESET_ERROR_{nonce}:state=$s2"; return -code error "RST state=$s2" }}\n'
                    f'puts "WEB_RESET_COMPLETE_{nonce}"\n',
                    encoding="utf-8",
                )
                self.store.append_log("INFO", f"RESET START [{slot}]: assert/deassert RST via local redrun 2026.2.")
                ls.send(f"source {tcl_name}")
                ok, out_txt = ls.wait_for(f"WEB_RESET_COMPLETE_{nonce}", error_marker=f"WEB_RESET_ERROR_{nonce}", timeout=30.0)
                if not ok:
                    detail = out_txt[-400:].strip()
                    self.store.append_log("ERROR", f"RESET FAILED [{slot}]: {detail}")
                    raise BackendError(f"Reset failed on {slot}: {detail}")
                self.store.append_log("PASS", f"RESET DONE [{slot}]: RST asserted and de-asserted (verified De-assert).")
                return {"ok": True, "slot": slot, "output": f"WEB_RESET_COMPLETE_{nonce}"}

            self.store.append_log("INFO", f"RESET START [{slot}]: assert/deassert RST via tmux '{sess['tmux_session']}'.")
            res = self.runner.run(_build_reset_script(sess["work_dir"], sess["tmux_session"], nonce), timeout=45)
            if res.returncode != 0 or f"WEB_RESET_COMPLETE_{nonce}" not in res.stdout:
                detail = (res.stderr or res.stdout or "Reset command failed").strip()
                self.store.append_log("ERROR", f"RESET FAILED [{slot}]: {detail}")
                raise BackendError(f"Reset failed on {slot}: {detail}")
            self.store.append_log("PASS", f"RESET DONE [{slot}]: RST asserted and de-asserted (verified De-assert).")
            return {"ok": True, "slot": slot, "output": res.stdout.strip()}

    def release_slot(self, slot: str) -> dict[str, Any]:
        slot = self._validate_slot(slot)
        with self._op_lock:
            dev = self._find_device(slot)
            if dev["state"] == "programming":
                raise ConflictError(f"{slot} is currently programming.")
            if dev["state"] == "busy":
                raise ConflictError(f"{slot} is owned by {dev['owner']}. Refusing to release another user's slot.")

            state = self.store.read()
            if not dev["session_active"]:
                if slot in state["soft_locks"]:
                    self.store.update(lambda st: st["soft_locks"].pop(slot, None))
                    self.store.append_log("INFO", f"Released soft reservation on {slot}.")
                return self._find_device(slot)

            sess = state["sessions"].get(slot)
            if not sess:
                raise ConflictError(f"No tracked session metadata for {slot}.")

            if sess.get("runtime_mode") == "local_2026":
                self.store.append_log("INFO", f"RELEASE START [{slot}]: sending quit to local redrun 2026.2 and releasing 118 reservation.")
                ls = self._local_sessions.pop(slot, None)
                if ls is not None:
                    ls.close()
                self._release_remote_reservation(sess.get("reservation_id"), sess.get("board_job_id"))
                self.store.update(lambda st: (st["sessions"].pop(slot, None), st["soft_locks"].pop(slot, None)))
                after = self._find_device(slot)
                if after["state"] != "available":
                    self.store.append_log(
                        "WARN",
                        f"RELEASE WARNING [{slot}]: local redrun exited but slot still reports '{after['state']}'.",
                    )
                else:
                    self.store.append_log("PASS", f"RELEASE DONE [{slot}]: local redrun 2026.2 exited, scheduler & board locks verified clear.")
                return after

            self.store.append_log("INFO", f"RELEASE START [{slot}]: sending quit to tmux '{sess['tmux_session']}'.")
            res = self.runner.run(_build_release_script(sess["work_dir"], sess["tmux_session"]), timeout=60)
            if res.returncode != 0:
                detail = (res.stderr or res.stdout or "Release failed").strip()
                self.store.append_log("ERROR", f"RELEASE FAILED [{slot}]: {detail}")
                raise BackendError(f"Failed to exit redrun on {slot}: {detail}")

            self.store.update(lambda st: (st["sessions"].pop(slot, None), st["soft_locks"].pop(slot, None)))
            after = self._find_device(slot)
            if after["state"] != "available":
                self.store.append_log(
                    "WARN",
                    f"RELEASE WARNING [{slot}]: redrun exited but slot still reports '{after['state']}' (check fpga_job_reconcile.py on 118).",
                )
            else:
                self.store.append_log("PASS", f"RELEASE DONE [{slot}]: scheduler and board locks verified clear.")
            return after

    def cleanup_slot(
        self,
        slot: str,
        expected_job_id: int | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        """Safely kill a verified stale/residual board-only reservation via profpga_cs_run --kill-reservation."""
        slot = self._validate_slot(slot)
        with self._op_lock:
            dev = self._find_device(slot)
            if dev["state"] == "programming":
                raise ConflictError(f"{slot} is currently programming.")
            if dev["state"] == "available":
                raise ConflictError(f"{slot} is already available; nothing to clean up.")
            if dev["session_active"]:
                raise ConflictError(
                    f"{slot} has an active platform redrun session. Use 'Release FPGA (quit)' instead."
                )

            li = dev.get("lock_info") or {}
            job_id = dev.get("job_id")
            if job_id is None:
                raise ConflictError(
                    f"{slot} has no motherboard reservation job_id to kill (lock_source={li.get('lock_source')})."
                )
            if expected_job_id is not None and int(expected_job_id) != int(job_id):
                raise ConflictError(
                    f"{slot} live board Job #{job_id} does not match requested Job #{expected_job_id}. Refresh and recheck."
                )

            lock_source = li.get("lock_source")
            stale_status = li.get("stale_status")
            proc_check = li.get("process_check")

            if lock_source == "scheduler_and_board":
                raise ConflictError(
                    f"Refusing to clean up {slot}: active scheduler reservation (rid {dev.get('rid')}) is held by {dev.get('owner')}."
                )
            if proc_check == "verified_running":
                pids = ", ".join(str(p.get("pid")) for p in (li.get("running_procs") or []))
                raise ConflictError(
                    f"Refusing to clean up {slot}: live runtime process(es) [{pids}] detected on 10.11.42.118."
                )
            if stale_status != "stale_orphan" and not force:
                raise ConflictError(
                    f"{slot} Job #{job_id} ({dev.get('owner')}@{dev.get('server')}) is not verified as a local 118 orphan "
                    f"(status={stale_status}). Confirm with owner and pass force=true to clear board-only lock."
                )

            mode_label = "FORCE CLEANUP" if force and stale_status != "stale_orphan" else "STALE CLEANUP"
            self.store.append_log(
                "WARN" if force and stale_status != "stale_orphan" else "INFO",
                f"{mode_label} START [{slot}]: killing board Job #{job_id} ({dev.get('owner')}@{dev.get('server')}, resources={li.get('held_resources')}).",
            )
            res = self.runner.run(_build_kill_reservation_script(int(job_id)), timeout=30)
            out_txt = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
            if res.returncode != 0:
                detail = out_txt.strip()[-400:] or f"profpga_cs_run exited with code {res.returncode}"
                self.store.append_log("ERROR", f"{mode_label} FAILED [{slot}] Job #{job_id}: {detail}")
                raise BackendError(f"Failed to kill board reservation Job #{job_id} on {slot}: {detail}")

            after = self._find_device(slot)
            if after["state"] == "available":
                self.store.append_log(
                    "PASS",
                    f"{mode_label} DONE [{slot}]: Job #{job_id} cleared; {slot} is now AVAILABLE.",
                )
            else:
                self.store.append_log(
                    "WARN",
                    f"{mode_label} READBACK [{slot}]: kill-reservation ran for Job #{job_id}, but slot still reports '{after['state']}' (Job #{after.get('job_id')}).",
                )
            return {
                "ok": after["state"] == "available",
                "slot": slot,
                "killed_job_id": int(job_id),
                "forced": bool(force and stale_status != "stale_orphan"),
                "device": after,
                "output": out_txt.strip()[-600:],
            }

    def _exec_session_tcl(
        self,
        slot: str,
        action_tag: str,
        tcl_body: str,
        timeout: float = 35.0,
        nonce: str | None = None,
    ) -> str:
        """Execute a nonce-delimited TCL block on an active owned redrun session (local 2026.2 or 118 tmux)."""
        slot = self._validate_slot(slot)
        with self._op_lock:
            dev = self._find_device(slot)
            if dev["state"] == "programming":
                raise ConflictError(f"{slot} is currently programming.")
            if not dev["session_active"]:
                if dev["state"] == "busy":
                    raise ConflictError(f"{slot} is owned by {dev['owner']}. Cannot control clocks on another user's session.")
                raise ConflictError(f"{slot} has no active programmed redrun session.")

            sess = self.store.read()["sessions"].get(slot)
            if not sess:
                raise ConflictError(f"No tracked session metadata for {slot}.")

            nonce = nonce or uuid.uuid4().hex[:8]
            safe_tag = re.sub(r"[^A-Za-z0-9_]", "_", action_tag)
            if sess.get("runtime_mode") == "local_2026":
                ls = self._local_sessions.get(slot)
                if not ls or not ls.is_alive():
                    raise ConflictError(f"Local redrun 2026.2 session for {slot} is no longer running.")
                work_dir = Path(sess["work_dir"])
                tcl_name = f"web_{safe_tag}_{nonce}.tcl"
                wrapped = (
                    f'puts "WEB_TCL_BEGIN_{nonce}"\n'
                    f"{tcl_body.rstrip()}\n"
                    f'puts "WEB_TCL_DONE_{nonce}"\n'
                )
                (work_dir / tcl_name).write_text(wrapped, encoding="utf-8")
                ls.send(f"source {tcl_name}")
                ok, out_txt = ls.wait_for(
                    f"WEB_TCL_DONE_{nonce}",
                    error_marker=f"WEB_TCL_ERR_{nonce}",
                    timeout=timeout,
                )
                if not ok:
                    b_tok = f"WEB_TCL_BEGIN_{nonce}"
                    e_tok = f"WEB_TCL_ERR_{nonce}"
                    e_idx = out_txt.rfind(e_tok)
                    b_idx = out_txt.rfind(b_tok, 0, e_idx if e_idx != -1 else None)
                    seg = out_txt[b_idx + len(b_tok) : e_idx] if (b_idx != -1 and e_idx != -1) else out_txt[-600:]
                    red_errs = [
                        ln.strip() for ln in seg.splitlines()
                        if ln.strip().startswith("Error")
                    ]
                    m_err = re.search(rf"WEB_TCL_ERR_{nonce}:([^\r\n]+)", out_txt)
                    err_tail = m_err.group(1).strip() if m_err else ""
                    detail = " | ".join(red_errs[-2:]) if red_errs else (err_tail or out_txt[-400:].strip())
                    if err_tail and err_tail not in detail:
                        detail = f"{err_tail}: {detail}"
                    raise BackendError(f"redrun {safe_tag} failed on {slot}: {detail}")
                b_tok = f"WEB_TCL_BEGIN_{nonce}"
                d_tok = f"WEB_TCL_DONE_{nonce}"
                end_idx = out_txt.rfind(d_tok)
                start_idx = out_txt.rfind(b_tok, 0, end_idx if end_idx != -1 else None)
                if start_idx != -1 and end_idx != -1:
                    return out_txt[start_idx + len(b_tok) : end_idx].strip()
                return out_txt[-2000:].strip()

            script = _build_remote_session_tcl_script(
                sess["work_dir"],
                sess["tmux_session"],
                safe_tag,
                nonce,
                tcl_body,
                timeout_sec=int(timeout),
            )
            res = self.runner.run(script, timeout=int(timeout) + 15)
            if res.returncode != 0:
                detail = (res.stderr or res.stdout or f"redrun {safe_tag} failed").strip()
                m_err = re.search(rf"WEB_TCL_ERR_{nonce}:([^\r\n]+)", detail)
                if m_err:
                    detail = m_err.group(1).strip()
                raise BackendError(f"redrun {safe_tag} failed on {slot}: {detail[-400:]}")
            return res.stdout

    def get_slot_clocks(self, slot: str) -> dict[str, Any]:
        """Read live DUT clocks, periods, powerup defaults, and RCM master clock frequency."""
        slot = self._validate_slot(slot)
        with self._op_lock:
            nonce = uuid.uuid4().hex[:8]
            out = self._exec_session_tcl(slot, "clk_query", _build_clock_query_tcl(nonce), timeout=35.0, nonce=nonce)
            return parse_redrun_clock_snapshot(out, slot=slot)

    def set_slot_clock_period(
        self,
        slot: str,
        clock_name: str,
        *,
        period_ns: float | None = None,
        freq_mhz: float | None = None,
        duty_pct: float | None = None,
        force: bool = False,
        auto_resume: bool = True,
    ) -> dict[str, Any]:
        """Dynamically adjust a DUT clock's period/frequency via `stop -> set_period -> run`."""
        slot = self._validate_slot(slot)
        cname = _validate_clock_ident(clock_name, "clock")
        if period_ns is None and freq_mhz is None:
            raise BadRequestError("Provide either 'freq_mhz' or 'period_ns'.")
        if period_ns is not None and freq_mhz is not None:
            raise BadRequestError("Provide only one of 'freq_mhz' or 'period_ns', not both.")

        if freq_mhz is not None:
            target_mhz = _validate_positive_float(freq_mhz, "freq_mhz", 0.001, 1000.0)
            target_ns = round(1000.0 / target_mhz, 6)
        else:
            target_ns = round(_validate_positive_float(period_ns, "period_ns", 1.0, 1_000_000_000.0), 6)
            target_mhz = round(1000.0 / target_ns, 4)

        wf_arg = ""
        if duty_pct is not None and str(duty_pct).strip() != "":
            dp = _validate_positive_float(duty_pct, "duty_pct", 1.0, 99.0)
            fall_ns = round(target_ns * (dp / 100.0), 6)
            wf_arg = f" -waveform {{0 {fall_ns:g}}}"
        force_arg = " -force" if force else ""

        with self._op_lock:
            before = self.get_slot_clocks(slot)
            known = {c["name"]: c for c in before.get("clocks", [])}
            if known and cname not in known:
                raise BadRequestError(
                    f"Clock '{cname}' not found on {slot}. Available clocks: {', '.join(sorted(known.keys()))}"
                )
            prev_clk = known.get(cname) or {}

            nonce = uuid.uuid4().hex[:8]
            resume_flag = "1" if auto_resume else "0"
            tcl_body = f"""set _was_run [is_clock_running]
if {{$_was_run eq "1"}} {{
    if {{[catch {{stop}} _serr]}} {{
        puts "WEB_TCL_ERR_{nonce}:stop failed: $_serr"
        return -code error $_serr
    }}
}}
if {{[catch {{set_period -clock {cname} -period {target_ns:g}{wf_arg}{force_arg}}} _perr]}} {{
    if {{$_was_run eq "1" && "{resume_flag}" eq "1"}} {{ catch {{run}} }}
    puts "WEB_TCL_ERR_{nonce}:$_perr"
    return -code error $_perr
}}
if {{$_was_run eq "1" && "{resume_flag}" eq "1"}} {{
    if {{[catch {{run}} _rerr]}} {{
        puts "WEB_TCL_ERR_{nonce}:run failed after set_period: $_rerr"
        return -code error $_rerr
    }}
}}
{_build_clock_query_tcl(nonce)}"""
            self.store.append_log(
                "INFO",
                f"CLOCK PERIOD [{slot}]: adjusting {cname} -> {target_mhz:g} MHz ({target_ns:g} ns).",
            )
            try:
                out = self._exec_session_tcl(slot, "clk_period", tcl_body, timeout=45.0, nonce=nonce)
            except BackendError as exc:
                self.store.append_log("ERROR", f"CLOCK PERIOD FAILED [{slot}]: {cname} -> {exc}")
                raise
            snap = parse_redrun_clock_snapshot(out, slot=slot)
            actual = next((c for c in snap["clocks"] if c["name"] == cname), None)
            actual_mhz = actual.get("freq_mhz") if actual else None
            actual_ns = actual.get("period_ns") if actual else None
            prev_mhz = prev_clk.get("freq_mhz")
            self.store.append_log(
                "PASS",
                f"CLOCK PERIOD DONE [{slot}]: {cname} {prev_mhz if prev_mhz is not None else '?'} MHz -> "
                f"{actual_mhz if actual_mhz is not None else '?'} MHz ({actual_ns if actual_ns is not None else '?'} ns, running={snap['running']}).",
            )
            return {
                "ok": True,
                "slot": slot,
                "clock": cname,
                "requested": {"freq_mhz": target_mhz, "period_ns": target_ns, "duty_pct": duty_pct, "force": bool(force)},
                "actual": actual,
                "snapshot": snap,
            }

    def set_slot_master_clock_freq(
        self,
        slot: str,
        frequency_mhz: float,
        *,
        group: str = "",
        start_clocks: bool = True,
        pulse_reset: bool = False,
    ) -> dict[str, Any]:
        """Reconfigure the RCM master PLL frequency (MHz) via `rcm set_master_clock_freq`."""
        slot = self._validate_slot(slot)
        freq = round(_validate_positive_float(frequency_mhz, "frequency_mhz", 1.0, 500.0), 4)
        grp = str(group or "").strip()
        grp_arg = ""
        if grp and grp.lower() != "default":
            grp = _validate_clock_ident(grp, "group")
            grp_arg = f" -group {grp}"
        start_arg = " -startclocks" if start_clocks else ""

        with self._op_lock:
            nonce = uuid.uuid4().hex[:8]
            rst_block = ""
            if pulse_reset:
                rst_block = (
                    f'if {{[catch {{reset -assert RST}} _ra]}} {{ puts "WEB_TCL_ERR_{nonce}:reset assert failed: $_ra"; return -code error $_ra }}\n'
                    f'if {{[catch {{reset -deassert RST}} _rd]}} {{ puts "WEB_TCL_ERR_{nonce}:reset deassert failed: $_rd"; return -code error $_rd }}\n'
                )
            tcl_body = f"""if {{[catch {{rcm set_master_clock_freq -frequency {freq:g}{grp_arg}{start_arg}}} _merr]}} {{
    puts "WEB_TCL_ERR_{nonce}:$_merr"
    return -code error $_merr
}}
{rst_block}{_build_clock_query_tcl(nonce)}"""
            self.store.append_log(
                "INFO",
                f"RCM MASTER PLL [{slot}]: configuring master clock -> {freq:g} MHz"
                f"{f' (group={grp})' if grp_arg else ''}{', pulse_reset=True' if pulse_reset else ''}.",
            )
            try:
                out = self._exec_session_tcl(slot, "clk_master", tcl_body, timeout=60.0, nonce=nonce)
            except BackendError as exc:
                self.store.append_log("ERROR", f"RCM MASTER PLL FAILED [{slot}]: {exc}")
                raise
            snap = parse_redrun_clock_snapshot(out, slot=slot)
            self.store.append_log(
                "PASS",
                f"RCM MASTER PLL DONE [{slot}]: master={snap.get('master_freq_mhz')} MHz, running={snap['running']}.",
            )
            return {
                "ok": True,
                "slot": slot,
                "requested_mhz": freq,
                "actual_master_mhz": snap.get("master_freq_mhz"),
                "group": grp or "default",
                "pulse_reset": bool(pulse_reset),
                "snapshot": snap,
            }

    def control_slot_clocks(
        self,
        slot: str,
        action: str,
        *,
        clock_name: str = "",
        cycles: int = 1,
    ) -> dict[str, Any]:
        """Run, stop, or single-step DUT clocks on an active redrun session."""
        slot = self._validate_slot(slot)
        act = str(action or "").strip().lower()
        if act not in ("run", "stop", "step"):
            raise BadRequestError(f"Unsupported clock control action: {action!r} (expected run, stop, or step).")

        with self._op_lock:
            nonce = uuid.uuid4().hex[:8]
            if act == "run":
                cmd_tcl = (
                    f'if {{[catch {{run}} _err]}} {{ puts "WEB_TCL_ERR_{nonce}:$_err"; return -code error $_err }}\n'
                )
                desc = "run"
            elif act == "stop":
                cmd_tcl = (
                    f'if {{[catch {{stop}} _err]}} {{ puts "WEB_TCL_ERR_{nonce}:$_err"; return -code error $_err }}\n'
                )
                desc = "stop"
            else:
                cnt = _validate_positive_int(cycles, "cycles", 1, 10_000_000)
                before = self.get_slot_clocks(slot)
                clks = [c["name"] for c in before.get("clocks", [])]
                cname = _validate_clock_ident(clock_name, "clock") if clock_name else (clks[0] if clks else "")
                if not cname:
                    raise BadRequestError(f"No clock specified and none discovered on {slot}.")
                if clks and cname not in clks:
                    raise BadRequestError(f"Clock '{cname}' not found on {slot}. Available: {', '.join(clks)}")
                cmd_tcl = (
                    "set _was_run [is_clock_running]\n"
                    'if {$_was_run eq "1"} { catch {stop} }\n'
                    f'if {{[catch {{step -clock {cname} -cycle {cnt}}} _err]}} {{ puts "WEB_TCL_ERR_{nonce}:$_err"; return -code error $_err }}\n'
                )
                desc = f"step {cname} x{cnt}"

            tcl_body = f"{cmd_tcl}{_build_clock_query_tcl(nonce)}"
            self.store.append_log("INFO", f"CLOCK CONTROL [{slot}]: {desc}.")
            try:
                out = self._exec_session_tcl(slot, f"clk_{act}", tcl_body, timeout=45.0, nonce=nonce)
            except BackendError as exc:
                self.store.append_log("ERROR", f"CLOCK CONTROL FAILED [{slot}]: {desc} -> {exc}")
                raise
            snap = parse_redrun_clock_snapshot(out, slot=slot)
            self.store.append_log("PASS", f"CLOCK CONTROL DONE [{slot}]: {desc} (running={snap['running']}).")
            return {
                "ok": True,
                "slot": slot,
                "action": act,
                "snapshot": snap,
            }

    def get_logs(self, level: str = "all") -> list[dict[str, Any]]:
        logs = self.store.read().get("logs", [])
        lv = (level or "all").upper()
        if lv == "ALL":
            return logs
        return [row for row in logs if row.get("level") == lv]
