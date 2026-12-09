"""Stateful RTL project, workspace generation, and verification service for FPGA Center."""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from fpga_backend import BackendError, BadRequestError, ConflictError, NotFoundError
from rtl_engine.analyzer import analyze_project
from rtl_engine.filelist import compute_filelist_fingerprint
from rtl_engine.constraints import (
    detect_clocks_and_resets,
    materialize_constraints,
    normalize_constraints,
    check_run_pin_keep_activity,
    render_rdc,
    render_xdc,
    suggest_initial_constraints,
    validate_constraints,
)
from rtl_engine.models import (
    DesignAnalysis,
    PortInfo,
    RTLEngineError,
    TieOffRule,
    TransformConfig,
    ValidationError,
    VerifyResult,
)
from rtl_engine.phd_parser import discover_hardware_profiles, parse_phd
from rtl_engine.report_parser import (
    inspect_pdi_file,
    parse_io_report,
    parse_timing_report,
    parse_utilization_report,
)
from rtl_engine.transformer import transform_design
from rtl_engine.validator import validate_config
from rtl_engine.verifier import detect_tools, verify_structural, verify_workspace
from rtl_engine.vps_flow import (
    VPS_STAGES,
    normalize_vps_options,
    package_vps_outputs_tarball,
    run_vps_flow,
)

TZ_BJ = timezone(timedelta(hours=8))
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _now_bj_iso() -> str:
    return datetime.now(TZ_BJ).isoformat(timespec="seconds")


class _RTLStateStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write_unlocked(self._default())

    @staticmethod
    def _default() -> Dict[str, Any]:
        return {"projects": [], "runs": []}

    def _write_unlocked(self, data: Dict[str, Any]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def read(self) -> Dict[str, Any]:
        with self._lock:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = self._default()
            data.setdefault("projects", [])
            data.setdefault("runs", [])
            return data

    def update(self, fn: Callable[[Dict[str, Any]], None]) -> Dict[str, Any]:
        with self._lock:
            data = self.read()
            fn(data)
            self._write_unlocked(data)
            return data


def _parse_config_payload(payload: Dict[str, Any]) -> TransformConfig:
    dummy = payload.get("dummy")
    keep = payload.get("keep")
    if dummy is None:
        dummy = []
    if keep is None:
        keep = []
    if not isinstance(dummy, list) or not all(isinstance(x, str) for x in dummy):
        raise BadRequestError("'dummy' must be a list of instance path strings.")
    if not isinstance(keep, list) or not all(isinstance(x, str) for x in keep):
        raise BadRequestError("'keep' must be a list of instance path strings.")

    policy = str(payload.get("conflict_policy") or "reject").strip()
    raw_rules = payload.get("tie_off_rules") or []
    if not isinstance(raw_rules, list):
        raise BadRequestError("'tie_off_rules' must be a list of rule objects.")
    rules: List[TieOffRule] = []
    for item in raw_rules:
        if not isinstance(item, dict):
            raise BadRequestError("Each tie_off_rules entry must be an object.")
        rules.append(
            TieOffRule(
                port_pattern=str(item.get("port_pattern") or "").strip(),
                value=str(item.get("value") or "").strip(),
                instance_pattern=str(item.get("instance_pattern") or "*").strip() or "*",
            )
        )
    return TransformConfig(dummy=dummy, keep=keep, conflict_policy=policy, tie_off_rules=rules)


def _normalize_tb_files(raw: Any, project_root: str) -> List[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        items = [x.strip() for x in raw.split(",") if x.strip()]
    elif isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        raise BadRequestError("'sim_tb_files' must be a string or list of file paths.")
    root = Path(project_root).resolve()
    resolved: List[str] = []
    for item in items:
        p = Path(item)
        if not p.is_absolute():
            p = (root / p).resolve()
        else:
            p = p.resolve()
        resolved.append(str(p))
    return resolved


def _parse_kv_map(raw: Any) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            ks = str(k or "").strip()
            if ks:
                out[ks] = str(v if v is not None else "").strip()
        return out
    if isinstance(raw, str):
        for ln in raw.splitlines():
            s = ln.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            ks = k.strip()
            if ks:
                out[ks] = v.strip()
    return out


def _parse_str_list(raw: Any) -> List[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x or "").strip()]
    if isinstance(raw, str):
        items: List[str] = []
        for ln in raw.splitlines():
            for part in ln.split(","):
                s = part.strip()
                if s and not s.startswith("#"):
                    items.append(s)
        return items
    return []


def _normalize_analysis_options(payload: Dict[str, Any]) -> Dict[str, Any]:
    src = payload.get("analysis_options") if isinstance(payload.get("analysis_options"), dict) else payload
    raw_md = src.get("max_depth")
    max_depth: Optional[int] = None
    if raw_md is not None and str(raw_md).strip() != "":
        try:
            md_val = int(raw_md)
            if md_val < 1 or md_val > 20:
                raise BadRequestError("max_depth must be between 1 and 20.")
            max_depth = md_val
        except ValueError as exc:
            raise BadRequestError(f"Invalid max_depth: {raw_md!r}") from exc
    return {
        "env_vars": _parse_kv_map(src.get("env_vars")),
        "extra_defines": _parse_str_list(src.get("extra_defines")),
        "undefines": _parse_str_list(src.get("undefines")),
        "extra_libdirs": _parse_str_list(src.get("extra_libdirs")),
        "extra_libfiles": _parse_str_list(src.get("extra_libfiles")),
        "exclude_patterns": _parse_str_list(src.get("exclude_patterns")),
        "file_overrides": _parse_kv_map(src.get("file_overrides")),
        "ignore_missing_files": bool(src.get("ignore_missing_files", False)),
        "lenient_elab": bool(src.get("lenient_elab", False)),
        "max_depth": max_depth,
        "prune_unused_sources": bool(src.get("prune_unused_sources", False)),
    }


def _build_scan_warnings(analysis: DesignAnalysis) -> Dict[str, Any]:
    fl = analysis.filelist
    return {
        "missing_count": len(fl.missing_files),
        "missing_sample": list(fl.missing_files[:15]),
        "excluded_count": len(fl.excluded_files),
        "excluded_sample": list(fl.excluded_files[:15]),
        "overridden_count": len(fl.overridden_files),
        "overridden_files": list(fl.overridden_files[:15]),
        "blackbox_count": len(analysis.blackbox_modules),
        "blackbox_modules": list(analysis.blackbox_modules[:30]),
        "max_depth": analysis.max_depth,
        "lenient_elab": analysis.lenient_elab,
    }


class RTLManager:
    """Manages registered RTL projects, elaborated hierarchies, workspaces, and verify jobs."""

    def __init__(
        self,
        state_path: Optional[Path] = None,
        workspaces_dir: Optional[Path] = None,
        log_sink: Optional[Callable[[str, str], Any]] = None,
        verifier_fn: Optional[Callable[..., VerifyResult]] = None,
        vps_cmd_runner: Optional[Callable[..., int]] = None,
    ):
        base = Path(__file__).resolve().parent
        self.base_dir = base
        self.store = _RTLStateStore(state_path or (base / "data" / "rtl_state.json"))
        self.workspaces_dir = (workspaces_dir or (base / "data" / "workspaces")).resolve()
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)
        self._log_sink = log_sink
        self._verifier_fn = verifier_fn or verify_workspace
        self._vps_cmd_runner = vps_cmd_runner
        self._lock = threading.RLock()
        self._analysis_cache: Dict[str, DesignAnalysis] = {}
        self._analysis_fingerprints: Dict[str, str] = {}
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._vps_jobs: Dict[str, Dict[str, Any]] = {}
        self._vps_cancel_events: Dict[str, threading.Event] = {}

    def _log(self, level: str, msg: str) -> None:
        if self._log_sink is not None:
            try:
                self._log_sink(level, msg)
            except Exception:
                pass

    @staticmethod
    def _validate_id(raw: str, label: str) -> str:
        val = (raw or "").strip()
        if not _ID_RE.match(val):
            raise BadRequestError(f"Invalid {label}: {raw}")
        return val

    def get_tools(self) -> Dict[str, Any]:
        return detect_tools()

    def list_projects(self) -> List[Dict[str, Any]]:
        return list(self.store.read().get("projects", []))

    def _get_project_record(self, project_id: str) -> Dict[str, Any]:
        pid = self._validate_id(project_id, "project_id")
        for proj in self.store.read().get("projects", []):
            if proj.get("id") == pid:
                return dict(proj)
        raise NotFoundError(f"RTL project not found: {pid}")

    def _get_or_analyze(self, proj: Dict[str, Any], force: bool = False) -> DesignAnalysis:
        pid = proj["id"]
        with self._lock:
            cached = self._analysis_cache.get(pid) if not force else None
            cached_fp = self._analysis_fingerprints.get(pid) if not force else None
        if cached is not None and cached_fp:
            # R10: verify cached input fingerprint has not drifted before returning cached analysis
            try:
                cur_fp = compute_filelist_fingerprint(cached.filelist)
                if cur_fp == cached_fp:
                    return cached
            except Exception:
                pass
        opts = _normalize_analysis_options(proj)
        try:
            analysis = analyze_project(
                project_root=proj["project_root"],
                filelist_path=proj["filelist"],
                top_module=proj.get("top_module") or None,
                env=opts["env_vars"] or None,
                ignore_missing=opts["ignore_missing_files"],
                exclude_patterns=opts["exclude_patterns"],
                file_overrides=opts["file_overrides"],
                extra_defines=opts["extra_defines"],
                undefines=opts["undefines"],
                extra_libdirs=opts["extra_libdirs"],
                extra_libfiles=opts["extra_libfiles"],
                lenient_elab=opts["lenient_elab"],
                max_depth=opts["max_depth"],
            )
        except RTLEngineError as exc:
            raise BadRequestError(str(exc)) from exc
        new_fp = compute_filelist_fingerprint(analysis.filelist)
        with self._lock:
            self._analysis_cache[pid] = analysis
            self._analysis_fingerprints[pid] = new_fp
        return analysis

    def register_project(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        project_root = str(payload.get("project_root") or "").strip()
        filelist = str(payload.get("filelist") or "").strip()
        if not project_root or not filelist:
            raise BadRequestError("Both 'project_root' and 'filelist' are required.")

        root_path = Path(project_root).resolve()
        if not root_path.is_dir():
            raise BadRequestError(f"Project root directory does not exist: {root_path}")

        name = str(payload.get("name") or root_path.name).strip() or root_path.name
        top_opt = str(payload.get("top_module") or "").strip() or None
        sim_tb_files = _normalize_tb_files(payload.get("sim_tb_files"), str(root_path))
        sim_top = str(payload.get("sim_top") or "").strip() or None
        opts = _normalize_analysis_options(payload)

        try:
            analysis = analyze_project(
                root_path,
                filelist,
                top_module=top_opt,
                env=opts["env_vars"] or None,
                ignore_missing=opts["ignore_missing_files"],
                exclude_patterns=opts["exclude_patterns"],
                file_overrides=opts["file_overrides"],
                extra_defines=opts["extra_defines"],
                undefines=opts["undefines"],
                extra_libdirs=opts["extra_libdirs"],
                extra_libfiles=opts["extra_libfiles"],
                lenient_elab=opts["lenient_elab"],
                max_depth=opts["max_depth"],
            )
        except RTLEngineError as exc:
            raise BadRequestError(str(exc)) from exc

        pid = f"proj_{uuid.uuid4().hex[:8]}"
        init_constraints = suggest_initial_constraints(analysis.root.ports)
        init_val = validate_constraints(analysis.root.ports, init_constraints)
        scan_warn = _build_scan_warnings(analysis)
        rec = {
            "id": pid,
            "name": name,
            "project_root": str(root_path),
            "filelist": filelist,
            "resolved_filelist": analysis.filelist.filelist_path,
            "top_module": analysis.top_module,
            "sim_tb_files": sim_tb_files,
            "sim_top": sim_top,
            "analysis_options": opts,
            "scan_warnings": scan_warn,
            "instance_count": len(analysis.instances_by_path),
            "leaf_count": sum(1 for n in analysis.instances_by_path.values() if n.is_leaf),
            "module_count": len(analysis.module_defs),
            "source_file_count": len(analysis.filelist.source_files),
            "defines": [[k, v] for k, v in analysis.filelist.defines],
            "incdir_count": len(analysis.filelist.incdirs),
            "constraints": init_constraints,
            "constraints_summary": init_val["coverage"],
            "created_at": _now_bj_iso(),
            "scanned_at": _now_bj_iso(),
        }

        with self._lock:
            self._analysis_cache[pid] = analysis
        self.store.update(lambda st: st["projects"].insert(0, rec))
        self._log(
            "INFO",
            f"RTL project registered: {name} (top={analysis.top_module}, files={rec['source_file_count']}, instances={rec['instance_count']}, leaves={rec['leaf_count']}).",
        )
        return rec

    def delete_project(self, project_id: str) -> Dict[str, Any]:
        pid = self._validate_id(project_id, "project_id")
        self._get_project_record(pid)

        def _rm(st: Dict[str, Any]) -> None:
            st["projects"] = [p for p in st["projects"] if p.get("id") != pid]

        self.store.update(_rm)
        with self._lock:
            self._analysis_cache.pop(pid, None)
        self._log("INFO", f"Unregistered RTL project {pid} (source RTL untouched).")
        return {"ok": True, "id": pid}

    def rescan_project(self, project_id: str) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj, force=True)
        updated = dict(proj)
        updated.update(
            {
                "resolved_filelist": analysis.filelist.filelist_path,
                "top_module": analysis.top_module,
                "instance_count": len(analysis.instances_by_path),
                "leaf_count": sum(1 for n in analysis.instances_by_path.values() if n.is_leaf),
                "module_count": len(analysis.module_defs),
                "source_file_count": len(analysis.filelist.source_files),
                "defines": [[k, v] for k, v in analysis.filelist.defines],
                "incdir_count": len(analysis.filelist.incdirs),
                "scan_warnings": _build_scan_warnings(analysis),
                "scanned_at": _now_bj_iso(),
            }
        )

        def _replace(st: Dict[str, Any]) -> None:
            for i, p in enumerate(st["projects"]):
                if p.get("id") == updated["id"]:
                    st["projects"][i] = updated
                    break

        self.store.update(_replace)
        return updated

    def get_hierarchy(self, project_id: str) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj)
        cfg = self._project_constraints(proj, analysis)
        val = validate_constraints(analysis.root.ports, cfg, phd_data=self._load_phd_if_set(cfg))
        data = analysis.to_dict()
        data["project"] = proj
        data["constraints_summary"] = val["coverage"]
        data["constraints_valid"] = val["valid"]
        return data

    def list_hardware_profiles(self) -> List[Dict[str, Any]]:
        return discover_hardware_profiles([self.base_dir])

    def get_phd_details(self, phd_path: str) -> Dict[str, Any]:
        raw = (phd_path or "").strip()
        if not raw:
            raise BadRequestError("Missing 'path' query parameter for hardware.phd.")
        try:
            return parse_phd(raw)
        except RTLEngineError as exc:
            raise BadRequestError(str(exc)) from exc

    def _project_constraints(self, proj: Dict[str, Any], analysis: DesignAnalysis) -> Dict[str, Any]:
        stored = proj.get("constraints")
        if isinstance(stored, dict):
            return normalize_constraints(stored)
        return suggest_initial_constraints(analysis.root.ports)

    def _load_phd_if_set(self, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        pp = (cfg.get("hardware_profile") or {}).get("phd_path", "").strip()
        if not pp:
            return None
        try:
            return parse_phd(pp)
        except RTLEngineError:
            return None

    def get_project_constraints(self, project_id: str) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj)
        cfg = self._project_constraints(proj, analysis)
        phd_data = self._load_phd_if_set(cfg)
        val = validate_constraints(analysis.root.ports, cfg, phd_data=phd_data)
        return {
            "project_id": proj["id"],
            "project_name": proj["name"],
            "top_module": analysis.top_module,
            "top_ports": [p.to_dict() for p in analysis.root.ports],
            "constraints": cfg,
            "validation": val,
            "rdc_preview": render_rdc(analysis.top_module, cfg),
            "xdc_preview": render_xdc(analysis.top_module, cfg),
            "phd_loaded": bool(phd_data),
        }

    def save_project_constraints(self, project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj)
        raw_cfg = payload.get("constraints") if "constraints" in payload else payload
        if not isinstance(raw_cfg, dict):
            raise BadRequestError("Constraints payload must be a JSON object.")
        cfg = normalize_constraints(raw_cfg)
        phd_data = self._load_phd_if_set(cfg)
        val = validate_constraints(analysis.root.ports, cfg, phd_data=phd_data)

        def _update(st: Dict[str, Any]) -> None:
            for p in st["projects"]:
                if p.get("id") == proj["id"]:
                    p["constraints"] = cfg
                    p["constraints_summary"] = val["coverage"]
                    break

        self.store.update(_update)
        self._log(
            "INFO" if val["valid"] else "WARN",
            f"Saved constraints [{proj['name']}]: {val['coverage']['clock_count']} clk, {val['coverage']['reset_count']} rst, {val['coverage']['assigned_ports']} pins.",
        )
        return {
            "project_id": proj["id"],
            "project_name": proj["name"],
            "top_module": analysis.top_module,
            "top_ports": [p.to_dict() for p in analysis.root.ports],
            "constraints": cfg,
            "validation": val,
            "rdc_preview": render_rdc(analysis.top_module, cfg),
            "xdc_preview": render_xdc(analysis.top_module, cfg),
            "phd_loaded": bool(phd_data),
        }

    def auto_detect_project_constraints(self, project_id: str) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj)
        det = detect_clocks_and_resets(analysis.root.ports)
        return {
            "project_id": proj["id"],
            "top_module": analysis.top_module,
            **det,
        }

    def _load_run_manifest_and_ports(self, run: Dict[str, Any]) -> tuple:
        manifest: Dict[str, Any] = {}
        mpath = Path(run["manifest_path"])
        if mpath.is_file():
            try:
                manifest = json.loads(mpath.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                manifest = {}

        raw_ports = ((manifest.get("module_summary") or {}).get("top_ports")) or []
        top_ports: List[PortInfo] = []
        for rp in raw_ports:
            if isinstance(rp, dict) and rp.get("name"):
                top_ports.append(
                    PortInfo(
                        name=str(rp["name"]),
                        direction=str(rp.get("direction", "In")),
                        type_str=str(rp.get("type_str", "logic")),
                        width_bits=int(rp.get("width_bits", 1) or 1),
                        is_interface=bool(rp.get("is_interface", False)),
                        is_ref=bool(rp.get("is_ref", False)),
                    )
                )
        if not top_ports:
            try:
                proj = self._get_project_record(run["project_id"])
                analysis = self._get_or_analyze(proj)
                top_ports = list(analysis.root.ports)
            except Exception:
                top_ports = []
        return manifest, top_ports

    def _load_run_constraints_cfg(
        self, run: Dict[str, Any], manifest: Dict[str, Any], top_ports: List[PortInfo]
    ) -> Dict[str, Any]:
        ws_root = Path(run["workspace_dir"])
        cjson = ws_root / "constraints" / "constraints.json"
        if cjson.is_file():
            try:
                snap = json.loads(cjson.read_text(encoding="utf-8"))
                if isinstance(snap, dict) and isinstance(snap.get("config"), dict):
                    return normalize_constraints(snap["config"])
            except (OSError, json.JSONDecodeError):
                pass
        mc = manifest.get("constraints")
        if isinstance(mc, dict) and isinstance(mc.get("config"), dict):
            return normalize_constraints(mc["config"])
        try:
            proj = self._get_project_record(run["project_id"])
            stored = proj.get("constraints")
            if isinstance(stored, dict):
                return normalize_constraints(stored)
        except Exception:
            pass
        return suggest_initial_constraints(top_ports)

    def get_run_constraints(self, run_id: str) -> Dict[str, Any]:
        run = self.get_run(run_id)
        manifest, top_ports = self._load_run_manifest_and_ports(run)
        cfg = self._load_run_constraints_cfg(run, manifest, top_ports)
        phd_data = self._load_phd_if_set(cfg)
        val = validate_constraints(top_ports, cfg, phd_data=phd_data)
        top_mod = run["top_module"]
        return {
            "run_id": run["run_id"],
            "project_id": run["project_id"],
            "project_name": run["project_name"],
            "top_module": top_mod,
            "top_ports": [p.to_dict() for p in top_ports],
            "constraints": cfg,
            "validation": val,
            "rdc_preview": render_rdc(top_mod, cfg),
            "xdc_preview": render_xdc(top_mod, cfg),
            "phd_loaded": bool(phd_data),
        }

    def save_run_constraints(self, run_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        run = self.get_run(run_id)
        raw_cfg = payload.get("constraints") if "constraints" in payload else payload
        if not isinstance(raw_cfg, dict):
            raise BadRequestError("Constraints payload must be a JSON object.")
        save_as_default = bool(payload.get("save_as_project_default", False))

        manifest, top_ports = self._load_run_manifest_and_ports(run)
        cfg = normalize_constraints(raw_cfg)
        phd_data = self._load_phd_if_set(cfg)
        ws_root = Path(run["workspace_dir"]).resolve()
        top_mod = run["top_module"]

        mat = materialize_constraints(
            workspace_dir=ws_root,
            top_module=top_mod,
            raw_config=cfg,
            top_ports=top_ports,
            phd_data=phd_data,
        )
        val = mat["validation"] or validate_constraints(top_ports, cfg, phd_data=phd_data)
        active_assigned = [
            pa["port"]
            for pa in cfg.get("pin_assignments") or []
            if pa.get("mode") in ("phd_protocol", "direct_xdc") and pa.get("port")
        ]
        eff_dummy = (manifest.get("validation") or {}).get("effective_dummy") or []
        if active_assigned and eff_dummy and run.get("rtl_f"):
            try:
                proj = self._get_project_record(run["project_id"])
                lenient = bool((proj.get("meta") or {}).get("lenient_elab", False))
            except Exception:
                lenient = False
            pin_warns = check_run_pin_keep_activity(
                run["rtl_f"], top_mod, active_assigned, lenient_elab=lenient
            )
            for pw in pin_warns:
                if pw not in val["warnings"]:
                    val["warnings"].append(pw)
        constraints_snap = {
            "config": mat["config"],
            "validation": val,
            "rdc_file": mat["rel_files"][0],
            "xdc_file": mat["rel_files"][1],
            "json_file": mat["rel_files"][2],
        }

        # Update manifest.json on disk
        mpath = Path(run["manifest_path"])
        if mpath.is_file():
            try:
                manifest["constraints"] = constraints_snap
                mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                pass

        def _update(st: Dict[str, Any]) -> None:
            for r in st["runs"]:
                if r.get("run_id") == run["run_id"]:
                    r["constraints_summary"] = val["coverage"]
                    pfiles = list(r.get("preview_files") or [])
                    for rf in mat["rel_files"]:
                        if rf not in pfiles:
                            pfiles.append(rf)
                    r["preview_files"] = pfiles
                    # R13: invalidate stale pdi_ready status whenever run constraints are modified
                    ba_cur = dict(r.get("build_artifacts") or {})
                    if ba_cur.get("status") == "pdi_ready":
                        if ba_cur.get("pdi"):
                            ba_cur["previous_pdi"] = ba_cur["pdi"]
                        ba_cur["status"] = "stale_constraints_changed"
                        ba_cur["updated_at"] = _now_bj_iso()
                        r["build_artifacts"] = ba_cur
                    break
            if save_as_default:
                for p in st["projects"]:
                    if p.get("id") == run["project_id"]:
                        p["constraints"] = mat["config"]
                        p["constraints_summary"] = val["coverage"]
                        break

        self.store.update(_update)
        self._log(
            "INFO" if val["valid"] else "WARN",
            f"Saved run constraints [{run['project_name']} / {run['run_id']}]: "
            f"{val['coverage']['clock_count']} clk, {val['coverage']['reset_count']} rst, "
            f"{val['coverage']['assigned_ports']} pins"
            + (" (+project default)." if save_as_default else "."),
        )
        return {
            "run_id": run["run_id"],
            "project_id": run["project_id"],
            "project_name": run["project_name"],
            "top_module": top_mod,
            "top_ports": [p.to_dict() for p in top_ports],
            "constraints": mat["config"],
            "validation": val,
            "rdc_preview": render_rdc(top_mod, mat["config"]),
            "xdc_preview": render_xdc(top_mod, mat["config"]),
            "phd_loaded": bool(phd_data),
            "saved_as_project_default": save_as_default,
        }

    def auto_detect_run_constraints(self, run_id: str) -> Dict[str, Any]:
        run = self.get_run(run_id)
        _manifest, top_ports = self._load_run_manifest_and_ports(run)
        lenient = False
        try:
            proj = self._get_project_record(run["project_id"])
            lenient = bool(_normalize_analysis_options(proj).get("lenient_elab", False))
        except Exception:
            lenient = False
        det = detect_clocks_and_resets(
            top_ports,
            rtl_f=run.get("rtl_f"),
            top_module=run.get("top_module"),
            lenient_elab=lenient,
        )
        return {
            "run_id": run["run_id"],
            "project_id": run["project_id"],
            "top_module": run["top_module"],
            **det,
        }

    def validate_project_config(self, project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj)
        cfg = _parse_config_payload(payload)
        val = validate_config(analysis, cfg)
        out = val.to_dict()
        out["total_instances"] = len(analysis.instances_by_path)
        out["leaf_count"] = sum(1 for n in analysis.instances_by_path.values() if n.is_leaf)
        return out

    def generate_workspace(self, project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        proj = self._get_project_record(project_id)
        analysis = self._get_or_analyze(proj)
        cfg = _parse_config_payload(payload)

        stamp = datetime.now(TZ_BJ).strftime("%Y%m%d_%H%M%S")
        run_id = f"run_{stamp}_{uuid.uuid4().hex[:6]}"
        ws_dir = self.workspaces_dir / proj["id"] / run_id
        proj_constraints = self._project_constraints(proj, analysis)
        phd_data = self._load_phd_if_set(proj_constraints)

        opts = _normalize_analysis_options(proj)
        try:
            tr = transform_design(
                analysis=analysis,
                config=cfg,
                workspace_dir=ws_dir,
                run_id=run_id,
                post_checker=verify_structural,
                constraints_config=proj_constraints,
                phd_data=phd_data,
                prune_unused_sources=bool(opts.get("prune_unused_sources", False)),
            )
        except ValidationError:
            raise
        except RTLEngineError as exc:
            raise BadRequestError(str(exc)) from exc

        rel_generated = [
            os.path.relpath(f, tr.workspace_dir).replace("\\", "/")
            for f in tr.generated_files
        ]
        preview_files = ["rtl.f", "manifest.json"] + rel_generated
        c_val = validate_constraints(analysis.root.ports, proj_constraints, phd_data=phd_data)

        run_rec = {
            "run_id": tr.run_id,
            "project_id": proj["id"],
            "project_name": proj["name"],
            "top_module": tr.top_module,
            "created_at": _now_bj_iso(),
            "workspace_dir": tr.workspace_dir,
            "rtl_f": tr.rtl_f,
            "manifest_path": tr.manifest_path,
            "config": cfg.to_dict(),
            "validation": tr.validation.to_dict(),
            "post_check": tr.post_check,
            "generated_files": rel_generated,
            "preview_files": preview_files,
            "dummy_count": len(tr.validation.effective_dummy),
            "constraints_summary": c_val["coverage"],
            "sim_tb_files": list(proj.get("sim_tb_files") or []),
            "sim_top": proj.get("sim_top"),
            "last_verify": None,
            "build_artifacts": {
                "status": "not_built",
                "updated_at": None,
                "pdi": None,
                "cfg_path": "",
                "timing": None,
                "utilization": None,
                "io": None,
                "report_files": [],
            },
        }

        def _add(st: Dict[str, Any]) -> None:
            st["runs"].insert(0, run_rec)
            del st["runs"][200:]

        self.store.update(_add)
        self._log(
            "PASS" if tr.post_check.get("passed") else "WARN",
            f"RTL workspace generated [{proj['name']} / {run_id}]: {len(tr.validation.effective_dummy)} dummy, post_check={'PASS' if tr.post_check.get('passed') else 'FAIL'}.",
        )
        return run_rec

    def list_runs(self, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
        runs = list(self.store.read().get("runs", []))
        if project_id:
            pid = self._validate_id(project_id, "project_id")
            return [r for r in runs if r.get("project_id") == pid]
        return runs

    def get_run(self, run_id: str) -> Dict[str, Any]:
        rid = self._validate_id(run_id, "run_id")
        for r in self.store.read().get("runs", []):
            if r.get("run_id") == rid:
                return dict(r)
        raise NotFoundError(f"RTL run not found: {rid}")

    def get_run_dossier(self, run_id: str) -> Dict[str, Any]:
        """Return full Run ID Dossier: modules/instances, constraints snapshot, PDI/timing/util/IO reports, verify logs."""
        run = self.get_run(run_id)
        manifest: Dict[str, Any] = {}
        mpath = Path(run["manifest_path"])
        if mpath.is_file():
            try:
                manifest = json.loads(mpath.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                manifest = {}

        # Backward-compat synthesis for runs generated before module_summary existed
        mod_summary = manifest.get("module_summary")
        if not mod_summary:
            inst_map = manifest.get("instance_mapping") or {}
            instances = []
            counts = {"total": len(inst_map), "kept": 0, "dummied": 0, "specialized": 0, "subsumed": 0}
            u_mods = set()
            for path, info in inst_map.items():
                act = info.get("action", "keep")
                om = info.get("original_module", "")
                if om:
                    u_mods.add(om)
                if act == "dummy":
                    counts["dummied"] += 1
                elif act == "subsumed_by_dummy":
                    counts["subsumed"] += 1
                elif act in ("keep_specialized", "top_specialized"):
                    counts["specialized"] += 1
                else:
                    counts["kept"] += 1
                instances.append(
                    {
                        "path": path,
                        "instance_name": path.rsplit(".", 1)[-1],
                        "depth": path.count("."),
                        "is_leaf": act in ("keep", "dummy"),
                        "action": act,
                        "original_module": om,
                        "effective_module": info.get("effective_module"),
                        "dummy_ancestor": info.get("dummy_ancestor"),
                        "tie_off_fingerprint": info.get("tie_off_fingerprint"),
                        "parameters": [],
                        "port_count": 0,
                        "def_file": "",
                        "def_line": 0,
                    }
                )
            mod_summary = {
                "counts": counts,
                "unique_modules": sorted(u_mods),
                "top_ports": [],
                "instances": instances,
            }

        constraints_snap = manifest.get("constraints")
        if not constraints_snap:
            # Fallback to current project constraints preview if older run had no snapshot
            try:
                pc = self.get_project_constraints(run["project_id"])
                constraints_snap = {
                    "config": pc["constraints"],
                    "validation": pc["validation"],
                    "rdc_file": "",
                    "xdc_file": "",
                    "rdc_preview": pc["rdc_preview"],
                    "xdc_preview": pc["xdc_preview"],
                    "from_project_live": True,
                }
            except Exception:
                constraints_snap = None
        else:
            ws_root = Path(run["workspace_dir"])
            for fk, pk in (("rdc_file", "rdc_preview"), ("xdc_file", "xdc_preview")):
                rf = constraints_snap.get(fk)
                if rf and (ws_root / rf).is_file():
                    constraints_snap[pk] = (ws_root / rf).read_text(encoding="utf-8", errors="replace")

        build_artifacts = run.get("build_artifacts") or {
            "status": "not_built",
            "updated_at": None,
            "pdi": None,
            "cfg_path": "",
            "timing": None,
            "utilization": None,
            "io": None,
            "report_files": [],
        }

        vps_build = dict(run.get("vps_build") or {})
        vps_state_path = Path(run["workspace_dir"]) / "vps_build" / "build_state.json"
        if vps_state_path.is_file():
            try:
                disk_state = json.loads(vps_state_path.read_text(encoding="utf-8"))
                vps_build.setdefault("stages", disk_state.get("stages") or [])
                vps_build.setdefault("vps_dir", disk_state.get("vps_dir", ""))
                vps_build.setdefault("options", disk_state.get("options") or {})
                vps_build.setdefault("status", disk_state.get("status", "idle"))
                vps_build.setdefault("current_stage", disk_state.get("current_stage"))
                vps_build.setdefault("failed_stage", disk_state.get("failed_stage"))
                vps_build.setdefault("error", disk_state.get("error"))
                vps_build.setdefault("started_at", disk_state.get("started_at"))
                vps_build.setdefault("finished_at", disk_state.get("finished_at"))
            except (OSError, json.JSONDecodeError):
                pass
        with self._lock:
            for jid, jrec in self._vps_jobs.items():
                if jrec.get("run_id") == run["run_id"] and jrec.get("status") in ("running", "cancelling"):
                    vps_build["active_job_id"] = jid
                    vps_build["status"] = jrec["status"]
                    vps_build["progress"] = jrec["progress"]
                    vps_build["current_stage"] = jrec["current_stage"]
                    vps_build["stages"] = jrec["stages"]
                    break

        return {
            "run_id": run["run_id"],
            "project_id": run["project_id"],
            "project_name": run["project_name"],
            "top_module": run["top_module"],
            "created_at": run.get("created_at"),
            "workspace_dir": run["workspace_dir"],
            "rtl_f": run["rtl_f"],
            "preview_files": run.get("preview_files") or [],
            "config": run.get("config") or {},
            "validation": run.get("validation") or {},
            "post_check": run.get("post_check") or {},
            "last_verify": run.get("last_verify"),
            "modules": mod_summary,
            "top_ports": mod_summary.get("top_ports") or [],
            "constraints": constraints_snap,
            "build_artifacts": build_artifacts,
            "vps_build": vps_build or None,
        }

    def attach_run_artifacts(self, run_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Attach and parse Vivado/RedComp timing, utilization, IO reports, and PDI metadata onto a run."""
        run = self.get_run(run_id)
        ws_root = Path(run["workspace_dir"]).resolve()
        rep_dir = ws_root / "reports"
        rep_dir.mkdir(parents=True, exist_ok=True)

        artifacts = dict(
            run.get("build_artifacts")
            or {
                "status": "not_built",
                "updated_at": None,
                "pdi": None,
                "cfg_path": "",
                "timing": None,
                "utilization": None,
                "io": None,
                "report_files": [],
            }
        )
        report_files = list(artifacts.get("report_files") or [])

        def _load_text(path_key: str, text_key: str, save_name: str) -> Optional[str]:
            txt = payload.get(text_key)
            fpath = str(payload.get(path_key) or "").strip()
            if fpath:
                p = Path(fpath).resolve()
                if not p.is_file():
                    raise BadRequestError(f"Report file not found: {p}")
                txt = p.read_text(encoding="utf-8", errors="replace")
            if isinstance(txt, str) and txt.strip():
                dest = rep_dir / save_name
                dest.write_text(txt, encoding="utf-8")
                rel = f"reports/{save_name}"
                if rel not in report_files:
                    report_files.append(rel)
                return txt
            return None

        t_txt = _load_text("timing_report_path", "timing_text", "timing_summary.rpt")
        if t_txt is not None:
            artifacts["timing"] = parse_timing_report(t_txt)

        u_txt = _load_text("utilization_report_path", "utilization_text", "utilization.rpt")
        if u_txt is not None:
            artifacts["utilization"] = parse_utilization_report(u_txt)

        io_txt = _load_text("io_report_path", "io_text", "io.rpt")
        if io_txt is not None:
            artifacts["io"] = parse_io_report(io_txt)

        pdi_path = str(payload.get("pdi_path") or "").strip()
        if pdi_path:
            pdi_info = inspect_pdi_file(pdi_path)
            if not pdi_info["exists"]:
                raise BadRequestError(f"PDI file not found: {pdi_info['path']}")
            artifacts["pdi"] = pdi_info

        cfg_path = str(payload.get("cfg_path") or "").strip()
        if cfg_path:
            artifacts["cfg_path"] = cfg_path

        artifacts["report_files"] = report_files
        artifacts["updated_at"] = _now_bj_iso()
        if artifacts.get("pdi") and artifacts["pdi"].get("exists"):
            artifacts["status"] = "pdi_ready"
        elif artifacts.get("timing") or artifacts.get("utilization") or artifacts.get("io"):
            artifacts["status"] = "reports_attached"

        def _save(st: Dict[str, Any]) -> None:
            for r in st["runs"]:
                if r.get("run_id") == run["run_id"]:
                    r["build_artifacts"] = artifacts
                    pf = list(r.get("preview_files") or [])
                    for rf in report_files:
                        if rf not in pf:
                            pf.append(rf)
                    r["preview_files"] = pf
                    break

        self.store.update(_save)

        # Sync into manifest.json too
        mpath = Path(run["manifest_path"])
        if mpath.is_file():
            try:
                mdata = json.loads(mpath.read_text(encoding="utf-8"))
                mdata["build_artifacts"] = artifacts
                mpath.write_text(json.dumps(mdata, ensure_ascii=False, indent=2), encoding="utf-8")
            except (OSError, json.JSONDecodeError):
                pass

        self._log("PASS", f"Attached build artifacts [{run['run_id']}]: status={artifacts['status']}.")
        return {"run_id": run["run_id"], "build_artifacts": artifacts}

    def read_run_file(self, run_id: str, rel_path: str) -> Dict[str, Any]:
        run = self.get_run(run_id)
        if not rel_path or not isinstance(rel_path, str):
            raise BadRequestError("Missing 'path' query parameter.")
        if os.path.isabs(rel_path):
            raise BadRequestError("Absolute paths are not permitted.")

        ws_root = Path(run["workspace_dir"]).resolve()
        candidate = (ws_root / rel_path).resolve()
        try:
            common = os.path.commonpath([str(ws_root), str(candidate)])
        except ValueError as exc:
            raise BadRequestError("Invalid workspace file path.") from exc
        if common != str(ws_root):
            raise BadRequestError("Path traversal outside run workspace is forbidden.")
        if not candidate.is_file():
            raise NotFoundError(f"File not found in workspace: {rel_path}")

        content = candidate.read_text(encoding="utf-8", errors="replace")
        return {
            "run_id": run["run_id"],
            "path": os.path.relpath(str(candidate), str(ws_root)).replace("\\", "/"),
            "size": len(content.encode("utf-8")),
            "content": content,
        }

    def start_verify(self, run_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        run = self.get_run(run_id)
        mode = str(payload.get("mode") or "elab").strip().lower()
        if mode not in ("elab", "sim"):
            raise BadRequestError("Verification 'mode' must be 'elab' or 'sim'.")
        simulator = str(payload.get("simulator") or "verilator").strip().lower()
        if simulator not in ("verilator", "vcs"):
            raise BadRequestError("Verification 'simulator' must be 'verilator' or 'vcs'.")

        proj_root = run["workspace_dir"]
        try:
            proj = self._get_project_record(run["project_id"])
            proj_root = proj["project_root"]
        except NotFoundError:
            pass

        tb_raw = payload.get("sim_tb_files")
        sim_tb_files = (
            _normalize_tb_files(tb_raw, proj_root)
            if tb_raw is not None
            else list(run.get("sim_tb_files") or [])
        )
        sim_top = str(payload.get("sim_top") or run.get("sim_top") or "").strip() or None

        plusargs_raw = payload.get("plusargs") or []
        if isinstance(plusargs_raw, str):
            plusargs = [p for p in plusargs_raw.split() if p.strip()]
        elif isinstance(plusargs_raw, list):
            plusargs = [str(p).strip() for p in plusargs_raw if str(p).strip()]
        else:
            raise BadRequestError("'plusargs' must be a string or list of strings.")

        if mode == "sim" and (not sim_tb_files or not sim_top):
            raise BadRequestError("Simulation mode requires both 'sim_tb_files' and 'sim_top'.")

        job_id = f"vjob_{uuid.uuid4().hex[:10]}"
        job: Dict[str, Any] = {
            "job_id": job_id,
            "run_id": run["run_id"],
            "project_id": run["project_id"],
            "mode": mode,
            "simulator": simulator,
            "sim_tb_files": sim_tb_files,
            "sim_top": sim_top,
            "plusargs": plusargs,
            "status": "running",
            "progress": 15,
            "stage": f"Starting {simulator} ({mode})",
            "started_at": _now_bj_iso(),
            "finished_at": None,
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        t = threading.Thread(
            target=self._run_verify_job,
            args=(job_id, run, mode, simulator, sim_tb_files, sim_top, plusargs),
            daemon=True,
        )
        t.start()
        return dict(job)

    def _update_job(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _run_verify_job(
        self,
        job_id: str,
        run: Dict[str, Any],
        mode: str,
        simulator: str,
        sim_tb_files: List[str],
        sim_top: Optional[str],
        plusargs: List[str],
    ) -> None:
        try:
            self._update_job(job_id, progress=45, stage=f"Running {simulator} {mode}...")
            verify_work_dir = Path(run["workspace_dir"]) / "verify_jobs" / job_id
            verify_work_dir.mkdir(parents=True, exist_ok=True)
            vr = self._verifier_fn(
                rtl_f=run["rtl_f"],
                top_module=run["top_module"],
                mode=mode,
                simulator=simulator,
                sim_tb_files=sim_tb_files,
                sim_top=sim_top,
                plusargs=plusargs,
                work_dir=verify_work_dir,
            )
            vr_dict = vr.to_dict()
            vr_dict["finished_at"] = _now_bj_iso()
            vr_dict["plusargs"] = list(plusargs)

            def _save_verify(st: Dict[str, Any]) -> None:
                for r in st["runs"]:
                    if r.get("run_id") == run["run_id"]:
                        r["last_verify"] = vr_dict
                        break

            self.store.update(_save_verify)
            self._update_job(
                job_id,
                status="completed",
                progress=100,
                stage="PASS · " + vr.summary if vr.passed else "FAIL · " + vr.summary,
                finished_at=_now_bj_iso(),
                result=vr_dict,
            )
            self._log(
                "PASS" if vr.passed else "ERROR",
                f"RTL verify [{run['project_name']} / {run['run_id']}] {simulator}/{mode}: {'PASS' if vr.passed else 'FAIL'} ({vr.summary}).",
            )
        except Exception as exc:
            self._update_job(
                job_id,
                status="failed",
                progress=100,
                stage="Verification error",
                finished_at=_now_bj_iso(),
                error=str(exc),
            )
            self._log("ERROR", f"RTL verify error [{run['run_id']}]: {exc}")

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    @staticmethod
    def _compute_vps_progress(stages: List[Dict[str, Any]], status: str) -> int:
        if status in ("completed", "failed", "cancelled"):
            return 100
        active = [s for s in stages if s.get("status") != "skipped"]
        if not active:
            return 0
        done = sum(1 for s in active if s.get("status") == "passed")
        running = sum(1 for s in active if s.get("status") == "running")
        pct = int(((done + 0.4 * running) / len(active)) * 100)
        return max(3, min(98, pct))

    def start_vps_build(self, run_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Launch an asynchronous VPS-2026.2 + Vivado SPnR PDI build for a generated run."""
        run = self.get_run(run_id)
        # R04: reject runs whose structural post-check failed
        post_check = run.get("post_check") or {}
        if post_check and not post_check.get("passed", True):
            errs = "; ".join(post_check.get("errors") or []) or "structural post-check failed"
            raise BadRequestError(f"Cannot start VPS build for failed Run '{run['run_id']}': {errs}")

        try:
            opts = normalize_vps_options(payload)
        except RTLEngineError as exc:
            raise BadRequestError(str(exc)) from exc

        job_id = f"vps_{uuid.uuid4().hex[:10]}"
        cancel_event = threading.Event()
        init_stages = [
            {
                "id": s["id"],
                "label": s["label"],
                "phase": s["phase"],
                "status": "pending",
                "started_at": None,
                "finished_at": None,
                "duration_sec": 0.0,
                "exit_code": None,
                "log_file": "",
            }
            for s in VPS_STAGES
        ]
        job: Dict[str, Any] = {
            "job_id": job_id,
            "attempt_id": "",
            "run_id": run["run_id"],
            "project_id": run["project_id"],
            "project_name": run["project_name"],
            "top_module": run["top_module"],
            "options": opts,
            "status": "running",
            "progress": 3,
            "current_stage": "prepare",
            "failed_stage": None,
            "error": None,
            "bringup_only": False,
            "shimmed_blackboxes": [],
            "constraints_digest": "",
            "diagnostic_hints": [],
            "started_at": _now_bj_iso(),
            "finished_at": None,
            "stages": init_stages,
            "log_tail": [],
            "artifacts": None,
            "vps_dir": str(Path(run["workspace_dir"]) / "vps_build"),
        }

        # R16: atomically check active build AND reserve this job slot in one lock acquisition
        with self._lock:
            for existing in self._vps_jobs.values():
                if existing.get("run_id") == run["run_id"] and existing.get("status") in (
                    "running",
                    "cancelling",
                ):
                    raise ConflictError(
                        f"A VPS Flow build ({existing['job_id']}) is already running for {run['run_id']}."
                    )
            self._vps_jobs[job_id] = job
            self._vps_cancel_events[job_id] = cancel_event

        try:
            # Resolve constraints snapshot & top ports for this run
            dossier = self.get_run_dossier(run["run_id"])
            top_ports = (dossier.get("modules") or {}).get("top_ports") or []
            if not top_ports:
                try:
                    proj = self._get_project_record(run["project_id"])
                    analysis = self._get_or_analyze(proj)
                    top_ports = [p.to_dict() for p in analysis.root.ports]
                except Exception:
                    top_ports = []

            cons_cfg = ((dossier.get("constraints") or {}).get("config")) or {}
            if not cons_cfg:
                try:
                    cons_cfg = self.get_project_constraints(run["project_id"])["constraints"]
                except Exception:
                    cons_cfg = {}

            # R04: validate constraints before launching any VPS stage
            if cons_cfg and top_ports:
                port_objs = [
                    p
                    if isinstance(p, PortInfo)
                    else PortInfo(
                        name=str(p.get("name", "")),
                        direction=str(p.get("direction", "In")),
                        type_str=str(p.get("type_str", "logic")),
                        width_bits=int(p.get("width_bits", 1) or 1),
                        is_interface=bool(p.get("is_interface", False)),
                        is_ref=bool(p.get("is_ref", False)),
                        range_left=p.get("range_left"),
                        range_right=p.get("range_right"),
                    )
                    for p in top_ports
                ]
                phd_data = self._load_phd_if_set(cons_cfg)
                cval = validate_constraints(port_objs, cons_cfg, phd_data=phd_data)
                if not cval.get("valid", True):
                    err_msgs = "; ".join(
                        f"[{e.get('code', 'ERR')}] {e.get('message', '')}"
                        for e in (cval.get("errors") or [])[:5]
                    )
                    raise BadRequestError(
                        f"Cannot start VPS build: invalid constraints on Run '{run['run_id']}': {err_msgs}"
                    )

            # Default hardware.phd fallback if none configured yet
            phd_fallback = ""
            if not (cons_cfg.get("hardware_profile") or {}).get("phd_path") and not opts.get("phd_path"):
                profiles = self.list_hardware_profiles()
                if profiles:
                    phd_fallback = profiles[0].get("phd_path", "")
        except Exception:
            with self._lock:
                self._vps_jobs.pop(job_id, None)
                self._vps_cancel_events.pop(job_id, None)
            raise

        self._persist_run_vps_summary(run["run_id"], job)
        self._log(
            "INFO",
            f"VPS Flow build started [{run['project_name']} / {run['run_id']}]: target={opts['target_stage']}, strategy={opts['strategy']}, job={job_id}.",
        )

        t = threading.Thread(
            target=self._run_vps_job,
            args=(job_id, run, top_ports, cons_cfg, opts, phd_fallback, cancel_event),
            daemon=True,
        )
        t.start()
        return self._snapshot_vps_job(job_id)

    def _persist_run_vps_summary(
        self,
        run_id: str,
        job: Dict[str, Any],
        artifacts_update: Optional[Dict[str, Any]] = None,
        extra_preview_files: Optional[List[str]] = None,
    ) -> None:
        summary = {
            "job_id": job["job_id"],
            "attempt_id": job.get("attempt_id") or "",
            "status": job["status"],
            "progress": job["progress"],
            "current_stage": job["current_stage"],
            "failed_stage": job["failed_stage"],
            "error": job["error"],
            "bringup_only": bool(job.get("bringup_only", False)),
            "shimmed_blackboxes": list(job.get("shimmed_blackboxes") or []),
            "constraints_digest": job.get("constraints_digest") or "",
            "diagnostic_hints": job.get("diagnostic_hints") or [],
            "options": job["options"],
            "started_at": job["started_at"],
            "finished_at": job["finished_at"],
            "vps_dir": job["vps_dir"],
            "stages": job["stages"],
        }

        def _upd(st: Dict[str, Any]) -> None:
            for r in st["runs"]:
                if r.get("run_id") == run_id:
                    r["vps_build"] = summary
                    if artifacts_update is not None:
                        cur = dict(r.get("build_artifacts") or {})
                        cur["attempt_id"] = job.get("attempt_id") or ""
                        cur["bringup_only"] = bool(job.get("bringup_only", False))
                        cur["shimmed_blackboxes"] = list(job.get("shimmed_blackboxes") or [])
                        cur["constraints_digest"] = job.get("constraints_digest") or ""
                        if artifacts_update.get("fpga_slot"):
                            cur["fpga_slot"] = artifacts_update["fpga_slot"]
                        for k in ("timing", "utilization", "io", "cfg_path", "cfg_files", "drc_path", "source_reports"):
                            if artifacts_update.get(k):
                                cur[k] = artifacts_update[k]
                        rep_files = list(cur.get("report_files") or [])
                        for rf in artifacts_update.get("report_files") or []:
                            if rf not in rep_files:
                                rep_files.append(rf)
                        cur["report_files"] = rep_files
                        cur["updated_at"] = _now_bj_iso()
                        # R13: failed/cancelled builds MUST invalidate active pdi_ready rather than reusing stale PDI
                        if job["status"] == "failed":
                            if cur.get("pdi"):
                                cur["previous_pdi"] = cur["pdi"]
                            cur["pdi"] = None
                            cur["status"] = "build_failed"
                        elif job["status"] == "cancelled":
                            if cur.get("pdi"):
                                cur["previous_pdi"] = cur["pdi"]
                            cur["pdi"] = None
                            cur["status"] = "cancelled"
                        elif artifacts_update.get("pdi") and artifacts_update["pdi"].get("exists"):
                            cur["pdi"] = artifacts_update["pdi"]
                            cur["status"] = "pdi_ready"
                        elif cur.get("timing") or cur.get("utilization") or cur.get("io"):
                            cur["status"] = "reports_attached"
                        elif job["status"] == "completed":
                            cur["status"] = "frontend_ready"
                        r["build_artifacts"] = cur
                    if extra_preview_files:
                        pf = list(r.get("preview_files") or [])
                        for ef in extra_preview_files:
                            if ef not in pf:
                                pf.append(ef)
                        r["preview_files"] = pf
                    break

        self.store.update(_upd)

    def _run_vps_job(
        self,
        job_id: str,
        run: Dict[str, Any],
        top_ports: List[Dict[str, Any]],
        cons_cfg: Dict[str, Any],
        opts: Dict[str, Any],
        phd_fallback: str,
        cancel_event: threading.Event,
    ) -> None:
        def _on_log(stage_id: str, line: str) -> None:
            entry = f"[{stage_id}] {line}"
            with self._lock:
                j = self._vps_jobs.get(job_id)
                if j is not None:
                    buf = j["log_tail"]
                    buf.append(entry)
                    if len(buf) > 1000:
                        del buf[: len(buf) - 1000]

        def _on_stage(state: Dict[str, Any]) -> None:
            with self._lock:
                j = self._vps_jobs.get(job_id)
                if j is None:
                    return
                j["stages"] = state["stages"]
                j["attempt_id"] = state.get("attempt_id") or j.get("attempt_id") or ""
                j["bringup_only"] = bool(state.get("bringup_only", j.get("bringup_only", False)))
                j["shimmed_blackboxes"] = list(state.get("shimmed_blackboxes") or j.get("shimmed_blackboxes") or [])
                j["constraints_digest"] = state.get("constraints_digest") or j.get("constraints_digest") or ""
                j["current_stage"] = state.get("current_stage")
                j["failed_stage"] = state.get("failed_stage")
                j["error"] = state.get("error")
                j["diagnostic_hints"] = state.get("diagnostic_hints") or []
                if state["status"] != "running" or j["status"] != "cancelling":
                    j["status"] = state["status"]
                j["progress"] = self._compute_vps_progress(state["stages"], state["status"])
                snap = dict(j)
            self._persist_run_vps_summary(run["run_id"], snap)

        try:
            final_state = run_vps_flow(
                workspace_dir=run["workspace_dir"],
                top_module=run["top_module"],
                rtl_f=run["rtl_f"],
                top_ports=top_ports,
                constraints_config=cons_cfg,
                options=opts,
                phd_fallback_path=phd_fallback or None,
                cancel_event=cancel_event,
                on_stage_update=_on_stage,
                on_log=_on_log,
                cmd_runner=self._vps_cmd_runner,
            )
            artifacts = final_state.get("artifacts") or {}
            extra_files: List[str] = []
            if final_state.get("prepared"):
                extra_files.extend(final_state["prepared"].get("generated_files") or [])
            extra_files.extend(artifacts.get("report_files") or [])
            for st in final_state.get("stages") or []:
                if st.get("log_file"):
                    extra_files.append(st["log_file"])

            with self._lock:
                j = self._vps_jobs[job_id]
                j["status"] = final_state["status"]
                j["attempt_id"] = final_state.get("attempt_id") or j.get("attempt_id") or ""
                j["bringup_only"] = bool(final_state.get("bringup_only", False))
                j["shimmed_blackboxes"] = list(final_state.get("shimmed_blackboxes") or [])
                j["constraints_digest"] = final_state.get("constraints_digest") or ""
                j["progress"] = 100
                j["current_stage"] = final_state.get("current_stage")
                j["failed_stage"] = final_state.get("failed_stage")
                j["error"] = final_state.get("error")
                j["diagnostic_hints"] = final_state.get("diagnostic_hints") or []
                j["stages"] = final_state.get("stages") or []
                j["artifacts"] = artifacts
                j["finished_at"] = final_state.get("finished_at") or _now_bj_iso()
                snap = dict(j)

            self._persist_run_vps_summary(
                run["run_id"], snap, artifacts_update=artifacts, extra_preview_files=extra_files
            )

            # Sync build_artifacts into manifest.json
            mpath = Path(run["manifest_path"])
            if mpath.is_file():
                try:
                    updated_run = self.get_run(run["run_id"])
                    mdata = json.loads(mpath.read_text(encoding="utf-8"))
                    mdata["build_artifacts"] = updated_run.get("build_artifacts")
                    mdata["vps_build"] = updated_run.get("vps_build")
                    mpath.write_text(json.dumps(mdata, ensure_ascii=False, indent=2), encoding="utf-8")
                except (OSError, json.JSONDecodeError):
                    pass

            pdi_name = (artifacts.get("pdi") or {}).get("name", "")
            if snap["status"] == "completed":
                detail = f"PDI={pdi_name}" if pdi_name else f"target={opts['target_stage']}"
                self._log("PASS", f"VPS Flow completed [{run['project_name']} / {run['run_id']}]: {detail}.")
            elif snap["status"] == "cancelled":
                self._log("WARN", f"VPS Flow cancelled [{run['project_name']} / {run['run_id']}].")
            else:
                self._log(
                    "ERROR",
                    f"VPS Flow failed [{run['project_name']} / {run['run_id']}] @ {snap['failed_stage']}: {snap['error']}",
                )
        except Exception as exc:
            with self._lock:
                j = self._vps_jobs[job_id]
                j["status"] = "failed"
                j["progress"] = 100
                j["error"] = str(exc)
                j["finished_at"] = _now_bj_iso()
                snap = dict(j)
            self._persist_run_vps_summary(run["run_id"], snap)
            self._log("ERROR", f"VPS Flow internal error [{run['run_id']}]: {exc}")

    def _snapshot_vps_job(self, job_id: str, log_tail: int = 200, stage: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            j = self._vps_jobs.get(job_id)
            if j is None:
                raise NotFoundError(f"VPS job not found: {job_id}")
            snap = dict(j)
            lines = list(j.get("log_tail") or [])

        if stage:
            vps_dir = Path(snap["vps_dir"])
            stage_log = ""
            for s in snap.get("stages") or []:
                if s.get("id") == stage and s.get("log_file"):
                    lp = Path(vps_dir).parent / s["log_file"]
                    if lp.is_file():
                        stage_log = lp.read_text(encoding="utf-8", errors="replace")
                    break
            snap["stage_log"] = stage_log
        n = max(10, min(1000, int(log_tail or 200)))
        snap["log_tail"] = lines[-n:]
        return snap

    def get_vps_job(self, job_id: str, log_tail: int = 200, stage: Optional[str] = None) -> Optional[Dict[str, Any]]:
        try:
            return self._snapshot_vps_job(job_id, log_tail=log_tail, stage=stage)
        except NotFoundError:
            return None

    def cancel_vps_build(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            j = self._vps_jobs.get(job_id)
            ev = self._vps_cancel_events.get(job_id)
            if j is None or ev is None:
                raise NotFoundError(f"VPS job not found: {job_id}")
            if j["status"] in ("completed", "failed", "cancelled"):
                return self._snapshot_vps_job(job_id)
            j["status"] = "cancelling"
            ev.set()
        self._log("WARN", f"Cancel requested for VPS build job {job_id}.")
        return self._snapshot_vps_job(job_id)

    def package_run_to_image_repo(
        self,
        run_id: str,
        fpga_manager: Any,
        allow_bringup: bool = False,
    ) -> Dict[str, Any]:
        """Pack redcomp.out/outputs into a .tar.gz and push to Image Repository (Sheet 05)."""
        run = self.get_run(run_id)
        vb = run.get("vps_build") or {}
        ba = run.get("build_artifacts") or {}
        # R13: block publishing failed/cancelled/stale/missing-PDI builds
        if vb and vb.get("status") not in ("completed",):
            raise BadRequestError(
                f"Cannot push Run '{run['run_id']}' to Image Repository: latest VPS build status is '{vb.get('status')}'."
            )
        if ba.get("status") in ("build_failed", "cancelled", "stale_constraints_changed"):
            raise BadRequestError(
                f"Cannot push Run '{run['run_id']}' to Image Repository: build artifacts status is '{ba.get('status')}'. Rebuild first."
            )
        if not (ba.get("pdi") and ba["pdi"].get("exists")):
            raise BadRequestError(
                f"Cannot push Run '{run['run_id']}' to Image Repository: no verified PDI artifact is present."
            )
        # R05: block publishing bring-up blackbox-shimmed builds unless explicitly overridden
        if (ba.get("bringup_only") or vb.get("bringup_only")) and not allow_bringup:
            raise BadRequestError(
                f"Cannot push Run '{run['run_id']}' to Image Repository: build used auto-shimmed blackboxes (bring-up only). "
                "Resolve blackbox RTL or pass allow_bringup_push=true to override."
            )
        vps_dir = Path(run["workspace_dir"]) / "vps_build"
        archive_name = f"{run['project_name']}_{run['run_id']}_redcomp.out.tar.gz"
        try:
            pkg = package_vps_outputs_tarball(vps_dir, archive_name)
        except RTLEngineError as exc:
            raise BadRequestError(str(exc)) from exc

        tar_bytes = Path(pkg["tarball_path"]).read_bytes()
        pushed = False
        image_rec: Optional[Dict[str, Any]] = None
        warning = ""
        try:
            image_rec = fpga_manager.upload_image(
                pkg["filename"],
                tar_bytes,
                local_path=pkg["tarball_path"],
                project=f"{run['project_name']} ({run['run_id']})",
            )
            pushed = True
        except BackendError as exc:
            warning = str(exc)

        def _record(st: Dict[str, Any]) -> None:
            for r in st["runs"]:
                if r.get("run_id") == run["run_id"]:
                    ba = dict(r.get("build_artifacts") or {})
                    ba["tarball"] = pkg
                    if image_rec:
                        ba["pushed_image"] = image_rec
                    r["build_artifacts"] = ba
                    break

        self.store.update(_record)
        self._log(
            "PASS" if pushed else "WARN",
            f"Packaged VPS outputs [{run['run_id']}] -> {pkg['filename']} ({pkg['size_bytes']} B), pushed_to_repo={pushed}.",
        )
        return {
            "run_id": run["run_id"],
            "pushed": pushed,
            "tarball": pkg,
            "image": image_rec,
            "warning": warning,
        }
