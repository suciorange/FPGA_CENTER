import json
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path

from fpga_backend import (
    ConflictError,
    FPGAManager,
    NotFoundError,
    SSHResult,
    StateStore,
    parse_profpga_reservations,
    reconcile_devices,
)


SAMPLE_PROFPGA_OUTPUT = """\
[2026-12-04 02:19:06.680] [profpga_logger] [info] ProFPGA resources with current reservation:
[2026-12-04 02:19:06.680] [profpga_logger] [info] 
____________________Motherboard rack_0.motherboard_0____________________
Serial number: B793801
Hardware date/time: 2026-Dec-04 07:19
Resource       | Job Id| User Name      | Host Name                          | Reserved Since(host time)| Reserved for   | Additional information
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Fa1            | 1     | jinhui.gong    | fpga2                              | 2026-Dec-04 01:51        |                | 
Fa2            | 2     | jinhui.gong    | fpga2                              | 2026-Dec-04 01:51        |                | 
Fb1            | 4     | nuc            | vhost2                             | 2026-Dec-04 02:04        |                | 
Fb2            |       |                |                                    |                          |                | 
Clk1           | 1     | jinhui.gong    | fpga2                              | 2026-Dec-04 01:51        |                |  20000000 Hz
"""

SAMPLE_PROFPGA_FB2_OWNED = """\
____________________Motherboard rack_0.motherboard_0____________________
Serial number: B793801
Hardware date/time: 2026-Dec-04 08:00
Resource       | Job Id| User Name      | Host Name                          | Reserved Since(host time)| Reserved for   | Additional information
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Fa1            | 1     | jinhui.gong    | fpga2                              | 2026-Dec-04 01:51        |                | 
Fa2            | 2     | jinhui.gong    | fpga2                              | 2026-Dec-04 01:51        |                | 
Fb1            | 4     | nuc            | vhost2                             | 2026-Dec-04 02:04        |                | 
Fb2            | 7     | nuc            | vhost2                             | 2026-Dec-04 03:00        |                | 
"""


class FakeSSHRunner:
    def __init__(self, board_output=SAMPLE_PROFPGA_OUTPUT, fail_ssh=False):
        self.board_output = board_output
        self.fail_ssh = fail_ssh
        self.commands = []
        self.uploads = []
        self.tmux_sessions = set()
        self.program_delay = 0.0
        self.program_should_fail = False
        self.clk_running = True
        self.clk_periods = {"clk_core": 20.0, "clk_peri": 40.0}
        self.clk_powerup = {"clk_core": 20.0, "clk_peri": 40.0}
        self.master_freq_mhz = 100.0
        self.scheduler_rows = [
            {"slot": "FA1", "resid": "246750629", "displayed_owner": "jinhui.g", "db_owner": "jinhui.gong", "board_job": 1},
            {"slot": "FA2", "resid": "246750677", "displayed_owner": "jinhui.g", "db_owner": "jinhui.gong", "board_job": 2},
            {"slot": "FB1", "resid": "246758508", "displayed_owner": "nuc", "db_owner": "nuc", "board_job": 4},
        ]
        self.remote_files = {
            "/home/nuc/fpga_bitfile/yang.su/test_xgmac_redcomp.out.tar.gz": 129209622
        }
        self.processes = [
            {"pid": 61669, "slot": "FB1", "label": "kaijun.huang", "project": "36_DE0.8.2.v036_20260930_104245"}
        ]
        self.runtime_procs = []

    def run(self, script: str, timeout: int = 30, on_line=None) -> SSHResult:
        self.commands.append(script)
        if self.fail_ssh:
            return SSHResult(returncode=255, stdout="", stderr="ssh: connect to host 10.11.42.118 port 22: Connection timed out")

        if "PROBE_SNAPSHOT_V1" in script:
            payload = {
                "host_time_bj": "2026-12-04T16:10:00+08:00",
                "scheduler": self.scheduler_rows,
                "tmux_sessions": sorted(self.tmux_sessions),
                "profpga_raw": self.board_output,
                "profpga_rc": 0,
                "images": [
                    {"path": p, "exists": True, "size": sz}
                    for p, sz in self.remote_files.items()
                ],
                "processes": list(self.processes),
                "runtime_procs": list(self.runtime_procs),
            }
            return SSHResult(returncode=0, stdout=json.dumps(payload), stderr="")

        if "CHECK_IMAGES_V1" in script:
            out = [
                {"path": p, "exists": True, "size": sz}
                for p, sz in self.remote_files.items()
            ]
            return SSHResult(returncode=0, stdout=json.dumps(out), stderr="")

        if "PROGRAM_PREPARE_V1" in script:
            return SSHResult(returncode=0, stdout="PREPARED_OK\n", stderr="")

        if "PROGRAM_EXECUTE_V1" in script:
            if self.program_delay:
                time.sleep(self.program_delay)
            if self.program_should_fail:
                return SSHResult(
                    returncode=1,
                    stdout="WEB_STAGE:configure\nError [redrun-24486]: simulated failure\n",
                    stderr="program failed",
                )
            self.tmux_sessions.add("fpga_web_FB2")
            self.board_output = SAMPLE_PROFPGA_FB2_OWNED
            self.scheduler_rows.append(
                {"slot": "FB2", "resid": "246799999", "displayed_owner": "nuc", "db_owner": "nuc", "board_job": 7}
            )
            lines = [
                "WEB_STAGE:launch_redrun",
                "WEB_STAGE:configure",
                "WEB_STAGE:download",
                "WEB_STAGE:clocks_and_reset",
                "WEB_PROGRAM_COMPLETE clocks=1 RST=De-assert",
            ]
            if on_line:
                for ln in lines:
                    on_line(ln)
            return SSHResult(returncode=0, stdout="\n".join(lines) + "\n", stderr="")

        if "RESET_SESSION_V1" in script:
            m = re.search(r"WEB_RESET_COMPLETE_([A-Za-z0-9]+)", script)
            marker = f"WEB_RESET_COMPLETE_{m.group(1)}" if m else "WEB_RESET_COMPLETE"
            return SSHResult(
                returncode=0,
                stdout=f"WEB_RESET_ASSERT=Assert\nWEB_RESET_DEASSERT=De-assert\n{marker}\n",
                stderr="",
            )

        if "RELEASE_SESSION_V1" in script:
            self.tmux_sessions.discard("fpga_web_FB2")
            self.board_output = SAMPLE_PROFPGA_OUTPUT
            self.scheduler_rows = [r for r in self.scheduler_rows if r["slot"] != "FB2"]
            return SSHResult(returncode=0, stdout="WEB_RELEASE_COMPLETE\n", stderr="")

        if "SESSION_TCL_V1" in script:
            if "rcm set_master_clock_freq" in script:
                m_f = re.search(r"rcm set_master_clock_freq\s+-frequency\s+([0-9.]+)", script)
                if m_f:
                    old_m = self.master_freq_mhz
                    new_m = float(m_f.group(1))
                    scale = old_m / new_m if new_m > 0 else 1.0
                    self.master_freq_mhz = new_m
                    for k in list(self.clk_periods.keys()):
                        self.clk_periods[k] = round(self.clk_periods[k] * scale, 6)
                self.clk_running = "-startclocks" in script
            elif "set_period -clock" in script:
                m_p = re.search(r"set_period\s+-clock\s+(\S+)\s+-period\s+([0-9.]+)", script)
                if m_p:
                    self.clk_periods[m_p.group(1)] = float(m_p.group(2))
            elif "(clk_stop)" in script:
                self.clk_running = False
            elif "(clk_run)" in script:
                self.clk_running = True
            elif "(clk_step)" in script:
                self.clk_running = False

            lines = [
                f"WEB_CLK_RUNNING={'1' if self.clk_running else '0'}",
                "WEB_CLK_LIST=" + " ".join(self.clk_periods.keys()),
            ]
            for cname, per in self.clk_periods.items():
                pu = self.clk_powerup.get(cname, per)
                lines.append(f"WEB_CLK_ITEM={cname}|{per:g}|{pu:g}")
            lines.append(f"WEB_RCM_MASTER={self.master_freq_mhz:g}")
            lines.append("WEB_REPORT_CLOCKS_BEGIN")
            lines.append("-----------------------------------------------------------------------------------")
            lines.append(f"Number of clocks in FPGA RA0_MB0_FA1: {len(self.clk_periods)}")
            lines.append("-----------------------------------------------------------------------------------")
            st_word = "runs" if self.clk_running else "stopped"
            for idx, (cname, per) in enumerate(self.clk_periods.items()):
                mhz = 1000.0 / per
                lines.append(f"   {cname:20s} (RCM_CD[{idx}])   {st_word} @   {mhz:6.2f} MHz")
            lines.append("WEB_REPORT_CLOCKS_END")
            lines.append("WEB_REPORT_RCM_BEGIN")
            lines.append("Group Name: default")
            lines.append("WEB_REPORT_RCM_END")
            return SSHResult(returncode=0, stdout="\n".join(lines) + "\n", stderr="")

        if "KILL_BOARD_RESERVATION_V1" in script:
            m = re.search(r"job_id=(\d+)", script)
            jid = m.group(1) if m else ""
            # Clear the matching job row from board_output
            new_lines = []
            for ln in self.board_output.splitlines():
                if "|" in ln and re.search(rf"\|\s*{jid}\s*\|", ln):
                    slot_name = ln.split("|", 1)[0].strip()
                    new_lines.append(f"{slot_name:15s}|       |                |                                    |                          |                | ")
                else:
                    new_lines.append(ln)
            self.board_output = "\n".join(new_lines) + "\n"
            return SSHResult(
                returncode=0,
                stdout="Successfully finished executing command 'kill-reservation'\n",
                stderr="",
            )

        return SSHResult(returncode=0, stdout="", stderr="")

    def upload(self, local_path: Path, remote_path: str, timeout: int = 120) -> SSHResult:
        self.uploads.append((str(local_path), remote_path))
        self.remote_files[remote_path] = local_path.stat().st_size
        return SSHResult(returncode=0, stdout="", stderr="")


class TestParsersAndReconciliation(unittest.TestCase):
    def test_parse_profpga_reservations_extracts_serial_time_and_slots(self):
        parsed = parse_profpga_reservations(SAMPLE_PROFPGA_OUTPUT)
        self.assertEqual(parsed["serial"], "B793801")
        self.assertEqual(parsed["hw_time"], "2026-Dec-04 07:19")
        self.assertEqual(parsed["slots"]["FA1"]["job_id"], 1)
        self.assertEqual(parsed["slots"]["FA1"]["user"], "jinhui.gong")
        self.assertEqual(parsed["slots"]["FA1"]["host"], "fpga2")
        self.assertEqual(parsed["slots"]["FB1"]["job_id"], 4)
        self.assertNotIn("FB2", parsed["slots"])

    def test_reconcile_resolves_truncated_user_and_board_only_lock(self):
        snapshot = {
            "host_time_bj": "2026-12-04T16:10:00+08:00",
            "scheduler": [
                {"slot": "FA1", "resid": "246750629", "displayed_owner": "jinhui.g", "db_owner": "jinhui.gong", "board_job": 1},
            ],
            "tmux_sessions": [],
            "profpga_raw": SAMPLE_PROFPGA_OUTPUT,
            "profpga_rc": 0,
            "processes": [],
        }
        devices = reconcile_devices(snapshot, {"soft_locks": {}, "sessions": {}})
        by_slot = {d["slot"]: d for d in devices}
        # FA1 has truncated displayed_owner but full db_owner
        self.assertEqual(by_slot["FA1"]["state"], "busy")
        self.assertEqual(by_slot["FA1"]["owner"], "jinhui.gong")
        self.assertFalse(by_slot["FA1"]["selectable"])
        # FA2 has ONLY a board lock (no scheduler row in this test) -> must still be busy!
        self.assertEqual(by_slot["FA2"]["state"], "busy")
        self.assertEqual(by_slot["FA2"]["owner"], "jinhui.gong")
        self.assertFalse(by_slot["FA2"]["selectable"])
        # FB2 is free
        self.assertEqual(by_slot["FB2"]["state"], "available")
        self.assertTrue(by_slot["FB2"]["selectable"])

    def test_reconcile_marks_platform_owned_session_and_soft_lock(self):
        snapshot = {
            "host_time_bj": "2026-12-04T16:10:00+08:00",
            "scheduler": [],
            "tmux_sessions": ["fpga_web_FB2"],
            "profpga_raw": SAMPLE_PROFPGA_FB2_OWNED,
            "profpga_rc": 0,
            "processes": [],
        }
        state = {
            "soft_locks": {},
            "sessions": {
                "FB2": {
                    "tmux_session": "fpga_web_FB2",
                    "image_name": "test_xgmac_redcomp.out.tar.gz",
                    "work_dir": "/home/nuc/fpga_bitfile/yang.su/web_runs/FB2_test",
                    "started_at": "2026-12-04T16:05:00+08:00",
                }
            },
        }
        devices = reconcile_devices(snapshot, state)
        fb2 = {d["slot"]: d for d in devices}["FB2"]
        self.assertEqual(fb2["state"], "owned")
        self.assertTrue(fb2["session_active"])
        self.assertTrue(fb2["resettable"])
        self.assertTrue(fb2["releasable"])
        self.assertEqual(fb2["image"], "test_xgmac_redcomp.out.tar.gz")


class TestFPGAManager(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_path = Path(self.tmp.name) / "state.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_rejects_operations_on_other_users_slot(self):
        runner = FakeSSHRunner()
        mgr = FPGAManager(runner=runner, state_path=self.state_path)
        with self.assertRaises(ConflictError):
            mgr.soft_reserve("FA1")
        with self.assertRaises(ConflictError):
            mgr.start_program("FA1", "test_xgmac")
        with self.assertRaises(ConflictError):
            mgr.reset_slot("FA1")
        with self.assertRaises(ConflictError):
            mgr.release_slot("FA1")
        # Ensure no write/control script was ever sent to 118 for FA1
        for cmd in runner.commands:
            self.assertNotIn("PROGRAM_EXECUTE_V1", cmd)
            self.assertNotIn("RESET_SESSION_V1", cmd)
            self.assertNotIn("RELEASE_SESSION_V1", cmd)

    def test_soft_reserve_and_release_does_not_touch_hardware_locks(self):
        runner = FakeSSHRunner()
        mgr = FPGAManager(runner=runner, state_path=self.state_path)
        dev = mgr.soft_reserve("FB2")
        self.assertEqual(dev["state"], "owned")
        self.assertFalse(dev["session_active"])
        self.assertFalse(dev["resettable"])
        # Reset must be rejected when only soft-reserved (no live redrun session)
        with self.assertRaises(ConflictError):
            mgr.reset_slot("FB2")
        # Release clears soft lock locally without invoking RELEASE_SESSION_V1
        released = mgr.release_slot("FB2")
        self.assertEqual(released["state"], "available")
        self.assertFalse(any("RELEASE_SESSION_V1" in c for c in runner.commands))

    def test_program_reset_and_release_full_lifecycle(self):
        runner = FakeSSHRunner()
        mgr = FPGAManager(runner=runner, state_path=self.state_path)
        job = mgr.start_program("FB2", "test_xgmac")
        self.assertIn("job_id", job)

        # Wait for background job completion
        deadline = time.time() + 5
        while time.time() < deadline:
            cur = mgr.get_job(job["job_id"])
            if cur["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)
        cur = mgr.get_job(job["job_id"])
        self.assertEqual(cur["status"], "completed", cur)
        self.assertEqual(cur["progress"], 100)

        # Verify generated remote command used suppress 24486 and system0 + RA0_MB0_FB2
        exec_cmds = [c for c in runner.commands if "PROGRAM_EXECUTE_V1" in c]
        self.assertEqual(len(exec_cmds), 1)
        self.assertIn("suppress -id 24486", exec_cmds[0])
        self.assertIn("configure -system system0 -location RA0_MB0_FB2", exec_cmds[0])
        self.assertIn("download -v", exec_cmds[0])
        self.assertIn("reset -deassert RST", exec_cmds[0])

        # Reload manager from persisted state to ensure restart safety
        mgr2 = FPGAManager(runner=runner, state_path=self.state_path)
        snapshot = mgr2.list_devices()
        fb2 = {d["slot"]: d for d in snapshot["devices"]}["FB2"]
        self.assertEqual(fb2["state"], "owned")
        self.assertTrue(fb2["session_active"])
        self.assertTrue(fb2["resettable"])

        # Reset active session
        reset_res = mgr2.reset_slot("FB2")
        self.assertTrue(reset_res["ok"])
        self.assertTrue(any("RESET_SESSION_V1" in c for c in runner.commands))

        # Release active session -> sends quit and verifies board clear
        rel_res = mgr2.release_slot("FB2")
        self.assertEqual(rel_res["state"], "available")
        self.assertTrue(any("RELEASE_SESSION_V1" in c for c in runner.commands))

    def test_rejects_concurrent_program_on_same_slot(self):
        runner = FakeSSHRunner()
        runner.program_delay = 0.25
        mgr = FPGAManager(runner=runner, state_path=self.state_path)
        job = mgr.start_program("FB2", "test_xgmac")
        with self.assertRaises(ConflictError):
            mgr.start_program("FB2", "test_xgmac")
        # Wait for job to finish cleanly before tempdir cleanup
        deadline = time.time() + 5
        while time.time() < deadline:
            if mgr.get_job(job["job_id"])["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)

    def test_ssh_failure_degrades_gracefully_to_offline(self):
        runner = FakeSSHRunner(fail_ssh=True)
        mgr = FPGAManager(runner=runner, state_path=self.state_path)
        data = mgr.list_devices()
        self.assertFalse(data["connected"])
        self.assertEqual(len(data["devices"]), 4)
        self.assertTrue(all(d["state"] == "offline" for d in data["devices"]))

    def test_remote_probe_script_is_python36_compatible(self):
        from fpga_backend import _build_probe_script

        script = _build_probe_script(["/tmp/a.tar.gz"])
        self.assertNotIn("capture_output=", script)
        self.assertNotIn("text=True", script)

    def test_stale_orphan_diagnosis_and_safe_cleanup_protects_active_slots(self):
        board_with_stale = """\
____________________Motherboard rack_0.motherboard_0____________________
Serial number: B793801
Hardware date/time: 2026-Dec-08 02:10
Resource       | Job Id| User Name      | Host Name                          | Reserved Since(host time)| Reserved for   | Additional information
--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
Fa1            | 1     | jinhui.gong    | fpga2                              | 2026-Dec-06 00:31        |                |
Fa2            | 2     | jinhui.gong    | fpga2                              | 2026-Dec-06 00:31        |                |
Fb1            | 4     | nuc            | vhost2                             | 2026-Dec-04 02:04        |                |
Fb2            | 5     | xinjie.xie     | fpga2                              | 2026-Dec-04 07:23        |                |
Clk3           | 4     | nuc            | vhost2                             | 2026-Dec-04 02:04        |                |
Sync3          | 4     | nuc            | vhost2                             | 2026-Dec-04 02:04        |                |
"""
        runner = FakeSSHRunner(board_output=board_with_stale)
        runner.scheduler_rows = [
            {"slot": "FA1", "resid": "248430784", "displayed_owner": "jinhui.gon", "db_owner": "jinhui.gong", "board_job": 1},
            {"slot": "FA2", "resid": "248430878", "displayed_owner": "jinhui.gon", "db_owner": "jinhui.gong", "board_job": 2},
        ]
        runner.processes = []
        runner.runtime_procs = []

        mgr = FPGAManager(runner=runner, state_path=self.state_path)
        by_slot = {d["slot"]: d for d in mgr.list_devices()["devices"]}

        # FA1 has scheduler + board -> active & protected
        self.assertEqual(by_slot["FA1"]["lock_info"]["stale_status"], "active")
        self.assertFalse(by_slot["FA1"]["lock_info"]["cleanup_eligible"])
        with self.assertRaises(ConflictError):
            mgr.cleanup_slot("FA1", expected_job_id=1, force=True)

        # FB2 is remote board-only -> requires force=True
        self.assertEqual(by_slot["FB2"]["lock_info"]["stale_status"], "remote_board_only")
        self.assertFalse(by_slot["FB2"]["lock_info"]["cleanup_eligible"])
        self.assertTrue(by_slot["FB2"]["lock_info"]["force_cleanup_available"])
        with self.assertRaises(ConflictError):
            mgr.cleanup_slot("FB2", expected_job_id=5, force=False)

        # FB1 is local vhost2 board-only with 0 processes -> stale_orphan & eligible!
        fb1_li = by_slot["FB1"]["lock_info"]
        self.assertEqual(fb1_li["stale_status"], "stale_orphan")
        self.assertTrue(fb1_li["cleanup_eligible"])
        self.assertEqual(fb1_li["held_resources"], ["Fb1", "Clk3", "Sync3"])
        self.assertIn("--kill-reservation 4", fb1_li["manual_cmd"])

        # Wrong job_id is rejected
        with self.assertRaises(ConflictError):
            mgr.cleanup_slot("FB1", expected_job_id=999, force=False)

        # Cleanup succeeds and FB1 becomes available
        res = mgr.cleanup_slot("FB1", expected_job_id=4, force=False)
        self.assertTrue(res["ok"])
        self.assertEqual(res["killed_job_id"], 4)
        self.assertEqual(res["device"]["state"], "available")
        self.assertTrue(any("KILL_BOARD_RESERVATION_V1" in c for c in runner.commands))

    def test_vps2026_archive_detection_and_reservation_handoff_parsers(self):
        import io
        import tarfile
        from fpga_backend import (
            _detect_archive_vps_version,
            _parse_reservation_cfg,
            _parse_reservation_json,
            _patch_slot_cfg_for_direct_run,
        )

        # Build an in-memory tar.gz with real package.info format reporting 2026.2
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info_bytes = b"redcomp release version : 2026.2\nBuild : 5903089\n"
            ti = tarfile.TarInfo("redcomp.out/outputs/package.info")
            ti.size = len(info_bytes)
            tf.addfile(ti, io.BytesIO(info_bytes))
        self.assertEqual(_detect_archive_vps_version(buf.getvalue()), "2026.2")

        # Reservation JSON + profpga_temp.cfg handoff parsers
        handoff_out = (
            "noise\n"
            "RES_JSON_BEGIN\n"
            '{"reservation_id": "250325346", "job_id": 5, "reserved_chassis": [{"clock_map": {"LOC_CLK1": "LOC_CLK3"}}]}\n'
            "RES_JSON_END\n"
            "CFG_TEXT_BEGIN\n"
            'name = "hardware";\nprofpga_cs_release = "2025.4";\n'
            "CFG_TEXT_END\n"
        )
        res_json = _parse_reservation_json(handoff_out)
        self.assertEqual(res_json["reservation_id"], "250325346")
        self.assertEqual(res_json["job_id"], 5)
        self.assertIn('profpga_cs_release = "2025.4";', _parse_reservation_cfg(handoff_out))

        # Patch direct-run cfg: MB-CS-6M-R1 -> MB-CS-4M-R1, IP & port, and remap occupied clk_1 -> clk_3
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            (out_dir / "minimal_hardware.red22.cfg").write_text('ipaddr = "1.2.3.4";\n', encoding="utf-8")
            alt = out_dir / "alt_FB2_minimal_hardware.red22.cfg"
            alt.write_text(
                'type = "MB-CS-6M-R1";\n'
                'backend_fa1 = "tcp";\n'
                'fa1_port = "53533";\n'
                'ipaddr = "1.2.3.4";\n'
                'clk_1 : { global_source = "LOC_CLK1"; };\n'
                'sync_1 : { global_source = "LOC_SYNC1"; };\n'
                'clk_1_source = "GLOBAL_CLK1";\n'
                'sync_1_source = "GLOBAL_SYNC1";\n',
                encoding="utf-8",
            )
            patched = _patch_slot_cfg_for_direct_run(out_dir, "FB2", used_clocks={0, 1, 2})
            self.assertEqual(patched, alt)
            txt = alt.read_text(encoding="utf-8")
            self.assertIn('type = "MB-CS-4M-R1";', txt)
            self.assertIn('ipaddr = "10.11.42.117";', txt)
            self.assertIn('backend_fb2 = "tcp";', txt)
            self.assertIn('fb2_port = "53537";', txt)
            self.assertIn("clk_3 :", txt)
            self.assertIn('global_source = "LOC_CLK3";', txt)
            self.assertIn('sync_1_source = "GLOBAL_SYNC3";', txt)

    def test_clock_snapshot_parser_and_live_clock_control_lifecycle(self):
        from fpga_backend import BadRequestError, parse_redrun_clock_snapshot

        sample_raw = (
            "WEB_CLK_RUNNING=1\n"
            "WEB_CLK_LIST=clk_core\n"
            "WEB_CLK_ITEM=clk_core|40|20\n"
            "WEB_RCM_MASTER=100.0\n"
            "WEB_REPORT_CLOCKS_BEGIN\n"
            "Number of clocks in FPGA RA0_MB0_FA1: 1\n"
            "   clk_core (RCM_CD[0]) runs @ 25.00 MHz\n"
            "WEB_REPORT_CLOCKS_END\n"
            "WEB_REPORT_RCM_BEGIN\n"
            "Group Name: rcm_grp0\n"
            "WEB_REPORT_RCM_END\n"
        )
        parsed = parse_redrun_clock_snapshot(sample_raw, slot="FB2")
        self.assertTrue(parsed["running"])
        self.assertEqual(parsed["master_freq_mhz"], 100.0)
        self.assertEqual(len(parsed["clocks"]), 1)
        c0 = parsed["clocks"][0]
        self.assertEqual(c0["name"], "clk_core")
        self.assertEqual(c0["rcm_channel"], "RCM_CD[0]")
        self.assertEqual(c0["freq_mhz"], 25.0)
        self.assertEqual(c0["powerup_freq_mhz"], 50.0)
        self.assertTrue(c0["is_modified"])
        self.assertEqual(parsed["rcm_groups"][0]["group"], "rcm_grp0")

        runner = FakeSSHRunner()
        mgr = FPGAManager(runner=runner, state_path=self.state_path)

        # Unprogrammed FB2 and occupied FA1 must be rejected with ConflictError
        with self.assertRaises(ConflictError):
            mgr.get_slot_clocks("FB2")
        with self.assertRaises(ConflictError):
            mgr.set_slot_clock_period("FA1", "clk_core", freq_mhz=25.0)

        # Program FB2 so it has an active platform session
        job = mgr.start_program("FB2", "test_xgmac")
        deadline = time.time() + 5
        while time.time() < deadline:
            if mgr.get_job(job["job_id"])["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)
        self.assertEqual(mgr.get_job(job["job_id"])["status"], "completed")

        # Query clocks
        snap0 = mgr.get_slot_clocks("FB2")
        self.assertTrue(snap0["running"])
        self.assertEqual(snap0["clocks"][0]["freq_mhz"], 50.0)

        # Validation rejects injection / unknown clock / invalid bounds
        with self.assertRaises(BadRequestError):
            mgr.set_slot_clock_period("FB2", "clk_core; quit", freq_mhz=25.0)
        with self.assertRaises(BadRequestError):
            mgr.set_slot_clock_period("FB2", "nonexistent_clk", freq_mhz=25.0)
        with self.assertRaises(BadRequestError):
            mgr.set_slot_clock_period("FB2", "clk_core", freq_mhz=-5.0)

        # Adjust clk_core -> 25 MHz (40 ns)
        res_p = mgr.set_slot_clock_period("FB2", "clk_core", freq_mhz=25.0)
        self.assertTrue(res_p["ok"])
        self.assertEqual(res_p["actual"]["freq_mhz"], 25.0)
        self.assertEqual(res_p["actual"]["period_ns"], 40.0)
        self.assertTrue(res_p["actual"]["is_modified"])

        # Stop -> Step -> Run
        res_stop = mgr.control_slot_clocks("FB2", "stop")
        self.assertFalse(res_stop["snapshot"]["running"])
        res_step = mgr.control_slot_clocks("FB2", "step", clock_name="clk_core", cycles=12)
        self.assertTrue(res_step["ok"])
        self.assertTrue(any("step -clock clk_core -cycle 12" in c for c in runner.commands))
        res_run = mgr.control_slot_clocks("FB2", "run")
        self.assertTrue(res_run["snapshot"]["running"])

        # RCM master PLL frequency scaling + pulse_reset
        res_m = mgr.set_slot_master_clock_freq("FB2", 50.0, pulse_reset=True)
        self.assertTrue(res_m["ok"])
        self.assertEqual(res_m["actual_master_mhz"], 50.0)
        self.assertTrue(any("rcm set_master_clock_freq -frequency 50 -startclocks" in c for c in runner.commands))
        self.assertTrue(any("reset -assert RST" in c and "rcm set_master_clock_freq" in c for c in runner.commands))


if __name__ == "__main__":
    unittest.main()
