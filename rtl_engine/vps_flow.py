"""Generic Siemens VPS-2026.2 + Vivado SPnR PDI build orchestration engine."""

from __future__ import annotations

import hashlib
import json
import os
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from .constraints import normalize_constraints, port_bit_indices, render_rdc, render_xdc
from .models import RTLEngineError
from .report_parser import (
    inspect_pdi_file,
    parse_io_report,
    parse_timing_report,
    parse_utilization_report,
)

TZ_BJ = timezone(timedelta(hours=8))

DEFAULT_VPS_ROOT = "/data/tools/VPS-2026.2"
DEFAULT_PROFPGA_CS_ROOT = "/data/tools/PROFPGA_CS-2026.2"
DEFAULT_VIVADO_CANDIDATES = (
    "/data/tools/xilinx/Vivado/2024.02/Vivado/2024.2",
    "/data/tools/xilinx/Vivado/2024.2",
)
DEFAULT_XILINX_LIC_DIR = "/data/tools/xepic_lic"

VPS_STAGES: Tuple[Dict[str, str], ...] = (
    {"id": "prepare", "label": "Prepare", "phase": "setup"},
    {"id": "analyze", "label": "Analyze RTL", "phase": "frontend"},
    {"id": "rdc_check", "label": "RDC Check", "phase": "frontend"},
    {"id": "rtlc", "label": "RTLC", "phase": "frontend"},
    {"id": "rtldbgen", "label": "RTL DB", "phase": "frontend"},
    {"id": "condition", "label": "Condition", "phase": "frontend"},
    {"id": "qualify", "label": "Qualify", "phase": "frontend"},
    {"id": "part", "label": "Partition", "phase": "frontend"},
    {"id": "split", "label": "Split", "phase": "frontend"},
    {"id": "tbuild", "label": "TBuild", "phase": "frontend"},
    {"id": "route", "label": "Route", "phase": "frontend"},
    {"id": "edit", "label": "Edit", "phase": "frontend"},
    {"id": "wrap", "label": "Wrap", "phase": "frontend"},
    {"id": "spnr", "label": "Vivado SPnR", "phase": "backend"},
    {"id": "package", "label": "Package PDI", "phase": "package"},
    {"id": "collect", "label": "Collect Reports", "phase": "collect"},
)
VPS_STAGE_IDS: Tuple[str, ...] = tuple(s["id"] for s in VPS_STAGES)

TARGET_STAGE_ALIASES: Dict[str, str] = {
    "rdc": "rdc_check",
    "rdc_check": "rdc_check",
    "frontend": "wrap",
    "wrap": "wrap",
    "spnr": "spnr",
    "pdi": "package",
    "package": "package",
    "full": "package",
}

STRATEGY_PRESETS: Dict[str, Dict[str, str]] = {
    "default_fast": {
        "label": "Fast Default (default_redtag)",
        "kind": "single",
        "value": "default_redtag",
    },
    "route_x2": {
        "label": "Route x2 (route_x2)",
        "kind": "single",
        "value": "route_x2",
    },
    "explore_2": {
        "label": "Explore Bundle 2 (REDFPGA_BUNDLE_EXPLORE_2)",
        "kind": "bundle",
        "value": "REDFPGA_BUNDLE_EXPLORE_2",
    },
    "single_fpga_all": {
        "label": "Single FPGA All (REDFPGA_SINGLE_FPGA_ALL_STRATEGIES)",
        "kind": "bundle",
        "value": "REDFPGA_SINGLE_FPGA_ALL_STRATEGIES",
    },
}


def _now_bj_iso() -> str:
    return datetime.now(TZ_BJ).isoformat(timespec="seconds")


def _find_vps_root(override: Optional[str] = None) -> Optional[Path]:
    for cand in (override, os.environ.get("VPS_ROOT"), os.environ.get("RED_HOME"), DEFAULT_VPS_ROOT):
        if cand and (Path(cand) / "bin" / "redcomp").exists():
            return Path(cand)
    redcomp_path = shutil.which("redcomp")
    if redcomp_path:
        return Path(redcomp_path).resolve().parent.parent
    return None


def _find_profpga_root(override: Optional[str] = None) -> Optional[Path]:
    for cand in (override, os.environ.get("PROFPGA_CS_ROOT"), DEFAULT_PROFPGA_CS_ROOT):
        if cand and Path(cand).is_dir():
            return Path(cand)
    return None


def _find_vivado_home(override: Optional[str] = None) -> Optional[Path]:
    cands = [override, os.environ.get("VIVADO_HOME"), os.environ.get("XILINX_VIVADO")]
    cands.extend(DEFAULT_VIVADO_CANDIDATES)
    for cand in cands:
        if cand and (Path(cand) / "bin" / "vivado").is_file():
            return Path(cand)
    vivado_path = shutil.which("vivado")
    if vivado_path:
        return Path(vivado_path).resolve().parent.parent
    return None


def _probe_cmd_version(cmd: Sequence[str], env: Optional[Dict[str, str]] = None, timeout: int = 8) -> str:
    """Run a quick version probe inside an isolated temp directory (never pollutes repo CWD)."""
    try:
        with tempfile.TemporaryDirectory(prefix="fpga_center_probe_") as tmpdir:
            proc = subprocess.run(
                list(cmd),
                cwd=tmpdir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                timeout=timeout,
                env=env,
            )
            txt = (proc.stdout or proc.stderr or "").strip()
            for ln in txt.splitlines():
                s = ln.strip()
                if any(k in s for k in ("Version:", "vivado v", "Vivado v", "Build:")):
                    return s.lstrip("# ").strip()
            return txt.splitlines()[0].lstrip("# ").strip() if txt else ""
    except Exception:
        return ""


def detect_vps_toolchain(
    vps_root: Optional[str] = None,
    vivado_home: Optional[str] = None,
    profpga_root: Optional[str] = None,
    probe_versions: bool = True,
) -> Dict[str, Any]:
    """Detect Siemens VPS-2026.2, PROFPGA_CS, Vivado, licenses, and LSF availability."""
    vps_dir = _find_vps_root(vps_root)
    profpga_dir = _find_profpga_root(profpga_root)
    vivado_dir = _find_vivado_home(vivado_home)

    vps_bins: Dict[str, bool] = {}
    if vps_dir:
        for b in ("redlib", "redmap", "redanalyze", "redcomp", "redboardgen", "redrun"):
            vps_bins[b] = (vps_dir / "bin" / b).exists()

    vps_setup = (vps_dir / "setup.sh") if vps_dir and (vps_dir / "setup.sh").is_file() else None
    profpga_setup = (
        (profpga_dir / "setup.sh")
        if profpga_dir and (profpga_dir / "setup.sh").is_file()
        else None
    )
    vivado_setup = (
        (vivado_dir / "settings64.sh")
        if vivado_dir and (vivado_dir / "settings64.sh").is_file()
        else None
    )

    vps_ver = ""
    if probe_versions and vps_dir and vps_bins.get("redcomp"):
        env = dict(os.environ)
        env["RED_HOME"] = str(vps_dir)
        env["RED_DISABLE_OS_CHECK"] = "1"
        env["VMW_DISABLE_OS_CHECK"] = "1"
        vps_ver = _probe_cmd_version([str(vps_dir / "bin" / "redcomp"), "-version"], env=env)

    vivado_ver = ""
    if probe_versions and vivado_dir:
        vivado_ver = _probe_cmd_version([str(vivado_dir / "bin" / "vivado"), "-version"])

    lic_dir = Path(DEFAULT_XILINX_LIC_DIR)
    vivado_lic = os.environ.get("XILINXD_LICENSE_FILE", "").strip()
    if not vivado_lic and (lic_dir / "vivado.lic").is_file():
        vivado_lic = str(lic_dir / "vivado.lic")

    lsf_available = bool(shutil.which("bsub"))
    vps_ok = bool(vps_dir and vps_bins.get("redcomp") and vps_bins.get("redanalyze"))
    vivado_ok = bool(vivado_dir)

    return {
        "vps": {
            "available": vps_ok,
            "root": str(vps_dir) if vps_dir else "",
            "setup_sh": str(vps_setup) if vps_setup else "",
            "version": vps_ver,
            "binaries": vps_bins,
        },
        "profpga_cs": {
            "available": bool(profpga_dir),
            "root": str(profpga_dir) if profpga_dir else "",
            "setup_sh": str(profpga_setup) if profpga_setup else "",
        },
        "vivado": {
            "available": vivado_ok,
            "home": str(vivado_dir) if vivado_dir else "",
            "setup_sh": str(vivado_setup) if vivado_setup else "",
            "version": vivado_ver,
            "license_file": vivado_lic,
        },
        "lsf_available": lsf_available,
        "ready_for_frontend": vps_ok,
        "ready_for_pdi": vps_ok and vivado_ok,
        "strategies": {k: v["label"] for k, v in STRATEGY_PRESETS.items()},
    }


def normalize_vps_options(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    target_raw = str(src.get("target_stage") or "pdi").strip().lower()
    target_stage = TARGET_STAGE_ALIASES.get(target_raw, target_raw)
    if target_stage not in VPS_STAGE_IDS:
        raise RTLEngineError(f"Unsupported VPS target_stage: '{target_raw}'.")

    start_raw = str(src.get("start_stage") or "").strip().lower()
    if start_raw and start_raw not in VPS_STAGE_IDS:
        raise RTLEngineError(f"Unsupported VPS start_stage: '{start_raw}'.")
    if start_raw and VPS_STAGE_IDS.index(start_raw) > VPS_STAGE_IDS.index(target_stage):
        raise RTLEngineError(
            f"VPS start_stage '{start_raw}' cannot come after target_stage '{target_stage}'."
        )

    strategy = str(src.get("strategy") or "default_fast").strip()
    if strategy not in STRATEGY_PRESETS:
        raise RTLEngineError(
            f"Unsupported VPS strategy: '{strategy}'. Choose one of {sorted(STRATEGY_PRESETS)}."
        )

    unassigned_policy = str(src.get("unassigned_port_policy") or "strict").strip().lower()
    if unassigned_policy not in ("strict", "disconnect_unassigned"):
        raise RTLEngineError(
            "unassigned_port_policy must be 'strict' or 'disconnect_unassigned'."
        )

    exec_mode = str(src.get("execution_mode") or "local").strip().lower()
    if exec_mode not in ("local", "lsf"):
        raise RTLEngineError("execution_mode must be 'local' or 'lsf'.")

    extra_lines_raw = src.get("extra_redcomp_lines") or []
    if isinstance(extra_lines_raw, str):
        extra_redcomp_lines = [ln.rstrip() for ln in extra_lines_raw.splitlines() if ln.strip()]
    elif isinstance(extra_lines_raw, list):
        extra_redcomp_lines = [str(ln).rstrip() for ln in extra_lines_raw if str(ln).strip()]
    else:
        extra_redcomp_lines = []

    ips_raw = src.get("backend_ips") or []
    if isinstance(ips_raw, str):
        backend_ips = [x.strip() for x in ips_raw.splitlines() if x.strip()]
    elif isinstance(ips_raw, list):
        backend_ips = [str(x).strip() for x in ips_raw if str(x).strip()]
    else:
        backend_ips = []

    return {
        "target_stage": target_stage,
        "start_stage": start_raw,
        "strategy": strategy,
        "unassigned_port_policy": unassigned_policy,
        "execution_mode": exec_mode,
        "lsf_queue": str(src.get("lsf_queue") or "fpga").strip() or "fpga",
        "lsf_options": str(src.get("lsf_options") or "-R 'select[mem>1024] rusage[mem=16384]'").strip(),
        "extra_redcomp_lines": extra_redcomp_lines,
        "backend_ips": backend_ips,
        "dry_run": bool(src.get("dry_run", False)),
        "suppress_unused_clocks": bool(src.get("suppress_unused_clocks", False)),
        "suppress_uninit_ram_opt": bool(src.get("suppress_uninit_ram_opt", True)),
        "suppress_gating_clock_roots": bool(src.get("suppress_gating_clock_roots", False)),
        "allow_blackbox_shim": bool(src.get("allow_blackbox_shim", False)),
        "disable_spnr_version_check": bool(src.get("disable_spnr_version_check", True)),
        "vps_root": str(src.get("vps_root") or "").strip(),
        "vivado_home": str(src.get("vivado_home") or "").strip(),
        "profpga_root": str(src.get("profpga_root") or "").strip(),
        "phd_path": str(src.get("phd_path") or "").strip(),
        "fpga_slot": str(src.get("fpga_slot") or "").strip(),
    }


def _render_vps_env_sh(tc: Dict[str, Any]) -> str:
    lines = [
        "#!/usr/bin/env bash",
        "# Auto-generated VPS-2026.2 + Vivado environment bootstrap",
        "export RED_DISABLE_OS_CHECK=1",
        "export VMW_DISABLE_OS_CHECK=1",
    ]
    vps_setup = tc["vps"].get("setup_sh")
    if vps_setup:
        lines.append(f'source "{vps_setup}"')
    elif tc["vps"].get("root"):
        vroot = tc["vps"]["root"]
        lines.append(f'export RED_HOME="{vroot}"')
        lines.append('export PATH="$RED_HOME/bin:$RED_HOME/partitioner/bin:$PATH"')

    profpga_setup = tc["profpga_cs"].get("setup_sh")
    if profpga_setup:
        lines.append(f'source "{profpga_setup}"')

    vivado_home = tc["vivado"].get("home")
    vivado_setup = tc["vivado"].get("setup_sh")
    if vivado_home:
        lines.append(f'export VIVADO_HOME="{vivado_home}"')
        lines.append(f'export XILINX_VIVADO="{vivado_home}"')
        if vivado_setup:
            lines.append(f'source "{vivado_setup}"')
        else:
            lines.append(f'export PATH="{vivado_home}/bin:$PATH"')

    lic_dir = Path(DEFAULT_XILINX_LIC_DIR)
    v_lic = tc["vivado"].get("license_file")
    if v_lic:
        lines.append(f'export XILINXD_LICENSE_FILE="${{XILINXD_LICENSE_FILE:-{v_lic}}}"')
        ip_lic = str(lic_dir / "vivado_ip.lic") if (lic_dir / "vivado_ip.lic").is_file() else ""
        if ip_lic:
            lines.append(f'export VIVADO_LIB_LICENSE_FILE="${{VIVADO_LIB_LICENSE_FILE:-{ip_lic}}}"')
            lines.append(
                'export LM_LICENSE_FILE="${LM_LICENSE_FILE:-$XILINXD_LICENSE_FILE:$VIVADO_LIB_LICENSE_FILE}"'
            )
    lines.append("")
    return "\n".join(lines)


def _render_strategy_profile_tcl(strategy: str) -> str:
    preset = STRATEGY_PRESETS[strategy]
    lines = [
        f"# Auto-generated VPS-2026.2 Versal strategy profile ({strategy})",
        "global env",
        "source $::env(RED_HOME)/partitioner/systems/fpga/xilinx/common/redfpga/bundles/versal/redfpga__strategies.tcl",
        "source $::env(RED_HOME)/partitioner/systems/fpga/xilinx/common/redfpga/redfpga__events.tcl",
        "",
    ]
    exec_sh = '$::env(RED_HOME)/partitioner/systems/fpga/xilinx/common/redfpga/redfpga__strategies_exec.sh'
    if preset["kind"] == "single":
        sname = preset["value"]
        lines.append(f'set_strategy {sname} -exec "{exec_sh}"')
        lines.append(f"start [list {sname}]")
    else:
        bvar = preset["value"]
        lines.append(f"foreach strategy ${bvar} {{")
        lines.append(f'    set_strategy $strategy -exec "{exec_sh}"')
        lines.append("}")
        lines.append(f"start ${bvar}")
    lines.append("")
    return "\n".join(lines)


def _render_post_route_reports_tcl() -> str:
    return (
        "# Auto-generated Vivado post-route report hook for FPGA Center\n"
        "catch { report_timing_summary -delay_type min_max -report_unconstrained "
        "-max_paths 20 -file fpga_center_timing.rpt }\n"
        "catch { report_utilization -file fpga_center_util.rpt }\n"
        "catch { report_io -file fpga_center_io.rpt }\n"
        "catch { report_drc -file fpga_center_drc.rpt }\n"
    )


def _render_backend_only_xdc(top_module: str, cfg: Dict[str, Any]) -> str:
    """Render backend XDC containing direct pin/IO delay/custom lines without duplicating RDC clocks."""
    sub = dict(cfg)
    sub["clocks"] = []
    txt = render_xdc(top_module, sub)
    meaningful = [ln for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    return txt if meaningful else ""


def _render_wrap_settings_tcl(
    fpga_slot: str,
    backend_xdc_rel: Optional[str],
    external_files: Dict[str, List[str]],
    post_route_tcl_rel: str,
) -> str:
    lines = [
        "# Auto-generated VPS-2026.2 wrap_settings.tcl",
        f"add_vivado_command_files -task pnr -phase post-route -file {post_route_tcl_rel} -fpga {fpga_slot}",
    ]
    for fpath in external_files.get("pre_link_tcl") or []:
        lines.append(
            f'add_vivado_command_files -task pnr -phase pre-link -file "{fpath}" -fpga {fpga_slot}'
        )
    for fpath in external_files.get("post_link_tcl") or []:
        lines.append(
            f'add_vivado_command_files -task pnr -phase post-link -file "{fpath}" -fpga {fpga_slot}'
        )
    if backend_xdc_rel:
        lines.append(
            f'add_backend_constraint_files -task pnr -file "{backend_xdc_rel}" -synth vivado -type read_xdc'
        )
    for fpath in external_files.get("xdc_files") or []:
        lines.append(
            f'add_backend_constraint_files -task pnr -file "{fpath}" -synth vivado -type read_xdc'
        )
    lines.append("")
    return "\n".join(lines)


def _render_pnr_settings_tcl() -> str:
    return (
        "# Auto-generated VPS-2026.2 pnr_settings.tcl\n"
        'generate_dcp -phase "post-route"\n'
    )


def _render_redcomp_tcl(
    top_module: str,
    rdc_filename: str,
    options: Dict[str, Any],
) -> str:
    lines = [
        f"# Auto-generated VPS-2026.2 redcomp.tcl for top '{top_module}'",
        "",
        "############## RTLC Options ##############",
        "set_rtlc_options -enable_red_param_dsp -allow_ISL",
        "set_rtlc_options -allow_4ST",
        "set_rtlc_options -allow_CVD",
        "set_rtlc_options -allow_GSD",
        "set_rtlc_options -allow_IAD",
        "set_rtlc_options -allow_mdr_on_reg",
        "set_rtlc_options -allow_UFO",
        "set_rtlc_options -allow_IVM",
        "",
        "############## Design & Hardware ##############",
        f"set_top_module {top_module}",
        "set_phd_file ./hardware.phd",
        f"set_rdc_file ./{rdc_filename}",
        "enable_part_congestion_reporting",
        "enable_multidriver_resolution",
        "",
        "############## Wrap & Backend Hooks ##############",
        "source ./wrap_settings.tcl",
        "",
        "############## SPnR Strategy ##############",
        "create_spnr_tags tag_spnr -pnr_settings ./pnr_settings.tcl -strategy_profile ./strategy_profile.tcl",
        "configure_fpgas [get_fpgas] -spnr_tags tag_spnr",
        "",
    ]

    if options.get("disable_spnr_version_check", True):
        lines.extend(
            [
                "############## Vivado Version Compatibility ##############",
                "disable_spnr_version_check",
                "",
            ]
        )

    suppress_ids: List[str] = []
    if options["unassigned_port_policy"] == "disconnect_unassigned" or options.get("suppress_unused_clocks"):
        suppress_ids.append("qualify-31291")
    if options.get("suppress_uninit_ram_opt", True):
        suppress_ids.append("condition-67081")
    if options.get("suppress_gating_clock_roots"):
        suppress_ids.append("qualify-31112")
    if suppress_ids:
        lines.append("############## Keep/Dummy & Prototyping Message Tolerance ##############")
        for mid in suppress_ids:
            lines.append(f"set_message_severity suppress -ids {mid}")
        lines.append("")

    if options["execution_mode"] == "lsf":
        q = options["lsf_queue"]
        lsf_opt = options["lsf_options"]
        lines.extend(
            [
                "############## LSF Distribution ##############",
                f'create_distrib_tags red -lsf_queue {q} -distrib_flow lsf -lsf_options {{"{lsf_opt}"}}',
                "configure_tasks [get_tasks] -distrib_tag red",
                "",
            ]
        )

    if options["backend_ips"]:
        lines.append("############## Backend IP Checkpoints ##############")
        for ip_path in options["backend_ips"]:
            lines.append(f'read_backend_ip -task pnr -file "{ip_path}"')
        lines.append("")

    if options["extra_redcomp_lines"]:
        lines.append("############## Custom RedComp Directives ##############")
        lines.extend(options["extra_redcomp_lines"])
        lines.append("")

    return "\n".join(lines)


def _render_makefile(rtl_f_path: str) -> str:
    return (
        "# Auto-generated reproducible VPS-2026.2 Makefile\n"
        "SHELL := /bin/bash\n"
        f"RTL_F := {rtl_f_path}\n\n"
        ".PHONY: analyze rdc frontend spnr package all clean\n\n"
        "analyze:\n"
        "\tsource ./vps_env.sh && rm -rf work && redlib work && redmap work work && redanalyze -work work -sv -mfcu -f $(RTL_F)\n\n"
        "rdc:\n"
        "\tsource ./vps_env.sh && redcomp -task rdc -settings redcomp.tcl\n\n"
        "frontend:\n"
        "\tsource ./vps_env.sh && redcomp -end_task wrap -settings redcomp.tcl\n\n"
        "spnr:\n"
        "\tsource ./vps_env.sh && redcomp -task spnr -settings redcomp.tcl\n\n"
        "package:\n"
        "\tsource ./vps_env.sh && (redcomp -update_outputs || true) && redcomp -package outputs\n\n"
        "all: analyze rdc frontend spnr package\n\n"
        "clean:\n"
        "\trm -rf redcomp.out redrt.out work veloce.map velrunopts.ini _red_veloce.* logs\n"
    )


def prepare_vps_workspace(
    workspace_dir: Union[Path, str],
    top_module: str,
    rtl_f: Union[Path, str],
    top_ports: Sequence[Dict[str, Any]],
    constraints_config: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None,
    phd_fallback_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Materialize a self-contained <workspace>/vps_build/ directory for VPS-2026.2."""
    ws_dir = Path(workspace_dir).resolve()
    vps_dir = ws_dir / "vps_build"
    vps_dir.mkdir(parents=True, exist_ok=True)
    (vps_dir / "logs").mkdir(parents=True, exist_ok=True)

    opts = normalize_vps_options(options)
    cfg = normalize_constraints(constraints_config)

    if opts["phd_path"]:
        cfg["hardware_profile"]["phd_path"] = opts["phd_path"]
    if opts["fpga_slot"]:
        cfg["hardware_profile"]["fpga_slot"] = opts["fpga_slot"]

    phd_src_str = cfg["hardware_profile"]["phd_path"] or (phd_fallback_path or "")
    if not phd_src_str:
        raise RTLEngineError(
            "No hardware.phd configured. Select a hardware profile in 03 Constraints before running VPS Flow."
        )
    phd_src = Path(phd_src_str).resolve()
    if not phd_src.is_file():
        raise RTLEngineError(f"hardware.phd file not found: {phd_src}")
    cfg["hardware_profile"]["phd_path"] = str(phd_src)

    fpga_slot = cfg["hardware_profile"]["fpga_slot"] or "RA0_MB0_FA1"
    rtl_f_resolved = Path(rtl_f).resolve()
    if not rtl_f_resolved.is_file():
        raise RTLEngineError(f"Workspace rtl.f not found: {rtl_f_resolved}")

    # Link hardware.phd into vps_build/
    phd_link = vps_dir / "hardware.phd"
    if phd_link.exists() or phd_link.is_symlink():
        phd_link.unlink()
    try:
        phd_link.symlink_to(phd_src)
    except OSError:
        shutil.copy2(str(phd_src), str(phd_link))

    # Determine unassigned top ports if disconnect_unassigned policy is active (per-bit aware, R12)
    clk_ports = {c["port"].split("[")[0] for c in cfg["clocks"] if c.get("port") and not c.get("is_generated")}
    rst_ports = {r["port"].split("[")[0] for r in cfg["resets"] if r.get("port")}
    assigned_whole: set = set()
    assigned_bits_by_base: Dict[str, set] = {}
    for p in cfg["pin_assignments"]:
        if p.get("mode") not in ("phd_protocol", "direct_xdc", "disconnect"):
            continue
        pref = str(p.get("port") or "").strip()
        if not pref:
            continue
        m_bit = re.match(r"^([A-Za-z_][A-Za-z0-9_$]*)\[(-?\d+)\]$", pref)
        if m_bit:
            assigned_bits_by_base.setdefault(m_bit.group(1), set()).add(int(m_bit.group(2)))
        else:
            assigned_whole.add(pref)

    disconnect_ports: List[str] = []
    if opts["unassigned_port_policy"] == "disconnect_unassigned":
        for pt in top_ports:
            pname = str(pt.get("name") if isinstance(pt, dict) else getattr(pt, "name", "")).strip()
            if not pname:
                continue
            if pname in clk_ports or pname in rst_ports or pname in assigned_whole:
                continue
            if pname in assigned_bits_by_base:
                w = int(pt.get("width_bits") if isinstance(pt, dict) else getattr(pt, "width_bits", 1) or 1)
                if w > 1:
                    used_bits = assigned_bits_by_base[pname]
                    for b in port_bit_indices(pt):
                        if b not in used_bits:
                            disconnect_ports.append(f"{pname}[{b}]")
                continue
            disconnect_ports.append(pname)

    # Render RDC (including external_files.rdc_files sources)
    rdc_filename = f"{top_module}.rdc"
    rdc_text = render_rdc(
        top_module,
        cfg,
        default_fpga_slot=fpga_slot,
        disconnect_ports=disconnect_ports,
    )
    ext_rdc = cfg["external_files"].get("rdc_files") or []
    if ext_rdc:
        rdc_text += "\n## External RDC Includes\n"
        for rf in ext_rdc:
            rdc_text += f'source "{rf}"\n'
    (vps_dir / rdc_filename).write_text(rdc_text, encoding="utf-8")

    # Render backend-only XDC (direct pins / io_delays / extra XDC without duplicating RDC clocks)
    backend_xdc_rel: Optional[str] = None
    backend_xdc_text = _render_backend_only_xdc(top_module, cfg)
    if backend_xdc_text:
        backend_xdc_rel = f"{top_module}_backend.xdc"
        (vps_dir / backend_xdc_rel).write_text(backend_xdc_text, encoding="utf-8")

    # Write Vivado post-route report hook, wrap_settings, pnr_settings, strategy_profile, redcomp.tcl, vps_env.sh, Makefile
    post_route_tcl_rel = "post_route_reports.tcl"
    (vps_dir / post_route_tcl_rel).write_text(_render_post_route_reports_tcl(), encoding="utf-8")
    (vps_dir / "wrap_settings.tcl").write_text(
        _render_wrap_settings_tcl(fpga_slot, backend_xdc_rel, cfg["external_files"], post_route_tcl_rel),
        encoding="utf-8",
    )
    (vps_dir / "pnr_settings.tcl").write_text(_render_pnr_settings_tcl(), encoding="utf-8")
    (vps_dir / "strategy_profile.tcl").write_text(
        _render_strategy_profile_tcl(opts["strategy"]), encoding="utf-8"
    )
    (vps_dir / "redcomp.tcl").write_text(
        _render_redcomp_tcl(top_module, rdc_filename, opts), encoding="utf-8"
    )

    tc = detect_vps_toolchain(
        vps_root=opts["vps_root"] or None,
        vivado_home=opts["vivado_home"] or None,
        profpga_root=opts["profpga_root"] or None,
        probe_versions=False,
    )
    env_sh_path = vps_dir / "vps_env.sh"
    env_sh_path.write_text(_render_vps_env_sh(tc), encoding="utf-8")
    try:
        env_sh_path.chmod(0o755)
    except OSError:
        pass

    effective_rtl_f = rtl_f_resolved
    shimmed_blackboxes: List[str] = []
    bringup_only = False
    from .verifier import synthesize_blackbox_stubs

    stub_path, bb_names = synthesize_blackbox_stubs(
        rtl_f_resolved, top_module, vps_dir, filename="vps_blackboxes.sv"
    )
    if stub_path is not None and bb_names:
        if not opts.get("allow_blackbox_shim", False):
            try:
                stub_path.unlink()
            except OSError:
                pass
            raise RTLEngineError(
                f"Unresolved blackbox module(s) in kept RTL: {', '.join(bb_names)}. "
                "Provide real RTL/library files, dummy the enclosing subsystem, or explicitly enable "
                "'allow_blackbox_shim' (Bring-up Mode) for exploratory builds."
            )
        shimmed_blackboxes = bb_names
        bringup_only = True
        vps_f = vps_dir / "rtl_vps.f"
        orig_txt = rtl_f_resolved.read_text(encoding="utf-8", errors="replace").rstrip()
        vps_f.write_text(
            f"{orig_txt}\n{stub_path.resolve()}\n",
            encoding="utf-8",
        )
        effective_rtl_f = vps_f.resolve()

    (vps_dir / "Makefile").write_text(_render_makefile(str(effective_rtl_f)), encoding="utf-8")

    digest_hasher = hashlib.sha256()
    digest_hasher.update(rdc_text.encode("utf-8", errors="replace"))
    digest_hasher.update(b"\n--XDC--\n")
    digest_hasher.update((backend_xdc_text or "").encode("utf-8", errors="replace"))
    digest_hasher.update(b"\n--OPTS--\n")
    digest_hasher.update(json.dumps(opts, sort_keys=True).encode("utf-8"))
    constraints_digest = digest_hasher.hexdigest()

    summary = {
        "vps_dir": str(vps_dir),
        "top_module": top_module,
        "fpga_slot": fpga_slot,
        "phd_path": str(phd_src),
        "rtl_f": str(effective_rtl_f),
        "source_rtl_f": str(rtl_f_resolved),
        "shimmed_blackboxes": shimmed_blackboxes,
        "bringup_only": bringup_only,
        "constraints_digest": constraints_digest,
        "rdc_file": rdc_filename,
        "backend_xdc_file": backend_xdc_rel or "",
        "auto_disconnected_ports": disconnect_ports,
        "options": opts,
        "toolchain": tc,
        "generated_files": sorted(
            f"vps_build/{p.name}" for p in vps_dir.iterdir() if p.is_file()
        ),
    }
    (vps_dir / "build_config.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def _stage_shell_command(stage_id: str, rtl_f: str) -> str:
    if stage_id == "analyze":
        return (
            "source ./vps_env.sh && rm -rf work && redlib work && redmap work work && "
            f"redanalyze -work work -sv -mfcu -f {shlex.quote(rtl_f)}"
        )
    if stage_id == "rdc_check":
        return "source ./vps_env.sh && redcomp -task rdc -settings redcomp.tcl"
    if stage_id in (
        "rtlc",
        "rtldbgen",
        "condition",
        "qualify",
        "part",
        "split",
        "tbuild",
        "route",
        "edit",
        "wrap",
        "spnr",
    ):
        return f"source ./vps_env.sh && redcomp -task {stage_id} -settings redcomp.tcl"
    if stage_id == "package":
        return (
            "source ./vps_env.sh && "
            "(test -d redcomp.out/outputs || redcomp -update_outputs || true) && "
            "redcomp -package outputs"
        )
    raise RTLEngineError(f"No shell command defined for stage '{stage_id}'.")


def _default_stage_runner(
    stage_id: str,
    cmd: str,
    cwd: Path,
    log_path: Path,
    cancel_event: threading.Event,
    on_log: Optional[Callable[[str, str], None]] = None,
) -> int:
    """Execute a shell command inside its own process group with live line streaming & cancellation."""
    proc = subprocess.Popen(
        ["bash", "-lc", cmd],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
        universal_newlines=True,
        start_new_session=True,
    )
    assert proc.stdout is not None
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ)

    def _terminate_pgroup() -> None:
        try:
            pgid = os.getpgid(proc.pid)
        except OSError:
            return
        try:
            os.killpg(pgid, signal.SIGTERM)
        except OSError:
            pass
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                return
            time.sleep(0.1)
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError:
            pass

    cancelled = False
    with log_path.open("w", encoding="utf-8", errors="replace") as lf:
        lf.write(f"# Stage: {stage_id}\n# Command: {cmd}\n# Started: {_now_bj_iso()}\n\n")
        lf.flush()
        while True:
            if cancel_event.is_set():
                cancelled = True
                lf.write("\n# [CANCELLED] Terminating VPS/Vivado process group...\n")
                lf.flush()
                _terminate_pgroup()
                break
            events = sel.select(timeout=0.25)
            if events:
                line = proc.stdout.readline()
                if line == "":
                    if proc.poll() is not None:
                        break
                else:
                    lf.write(line)
                    lf.flush()
                    if on_log is not None:
                        try:
                            on_log(stage_id, line.rstrip("\r\n"))
                        except Exception:
                            pass
            elif proc.poll() is not None:
                # Drain any remaining buffered lines
                for rem in proc.stdout:
                    lf.write(rem)
                    if on_log is not None:
                        try:
                            on_log(stage_id, rem.rstrip("\r\n"))
                        except Exception:
                            pass
                break

    sel.close()
    rc = proc.wait()
    return -15 if cancelled else rc


_SLOT_TOKEN_RE = re.compile(r"RA\d+_MB\d+_F[AB]\d+", re.IGNORECASE)


def _filter_paths_for_slot(paths: Sequence[Path], fpga_slot: str) -> List[Path]:
    """Filter candidate artifact paths to match fpga_slot (R13).

    - Matches paths whose filename or directory components contain fpga_slot (case-insensitive).
    - If fpga_slot is given and other explicit RA*_MB*_F* slot paths exist without matching fpga_slot,
      returns [] rather than silently picking the wrong FPGA partition's PDI/report.
    - If none of the paths carry any slot identifier (e.g. generic 'top.pdi'), falls back to all paths.
    """
    existing = [p for p in paths if p.is_file() and p.stat().st_size > 0]
    if not existing or not fpga_slot:
        return existing
    slot_low = fpga_slot.lower()
    matched = [
        p
        for p in existing
        if slot_low in p.name.lower() or any(slot_low == part.lower() for part in p.parts)
    ]
    if matched:
        return matched
    has_any_slot_tag = any(
        _SLOT_TOKEN_RE.search(p.name) or any(_SLOT_TOKEN_RE.search(part) for part in p.parts)
        for p in existing
    )
    if has_any_slot_tag:
        return []
    return existing


def _pick_newest_file(paths: Sequence[Path], fpga_slot: str = "") -> Optional[Path]:
    existing = _filter_paths_for_slot(paths, fpga_slot) if fpga_slot else [
        p for p in paths if p.is_file() and p.stat().st_size > 0
    ]
    if not existing:
        return None
    return max(existing, key=lambda p: p.stat().st_mtime)


def collect_vps_artifacts(
    vps_dir: Union[Path, str],
    fpga_slot: str = "RA0_MB0_FA1",
) -> Dict[str, Any]:
    """Scan <vps_build>/redcomp.out and collect PDI, CFG, timing, utilization, and IO reports."""
    vdir = Path(vps_dir).resolve()
    out_root = vdir / "redcomp.out"
    ws_root = vdir.parent

    result: Dict[str, Any] = {
        "fpga_slot": fpga_slot,
        "pdi": None,
        "cfg_path": "",
        "cfg_files": [],
        "timing": None,
        "utilization": None,
        "io": None,
        "drc_path": "",
        "source_reports": {},
        "report_files": [],
    }
    if not out_root.is_dir():
        return result

    # 1. PDI discovery: prefer packaged generated_bitstreams/*.pdi matching fpga_slot, fallback to spnr/**/*.pdi
    pdi_cands = list((out_root / "outputs" / "generated_bitstreams").glob("*.pdi"))
    pdi_file = _pick_newest_file(pdi_cands, fpga_slot=fpga_slot)
    if pdi_file is None:
        pdi_file = _pick_newest_file(list(out_root.glob("spnr/**/*.pdi")), fpga_slot=fpga_slot)
    if pdi_file is not None:
        result["pdi"] = inspect_pdi_file(pdi_file)

    # 2. CFG discovery
    outputs_dir = out_root / "outputs"
    if outputs_dir.is_dir():
        cfgs = sorted(p for p in outputs_dir.glob("*.red22.cfg") if p.is_file())
        result["cfg_files"] = [str(p) for p in cfgs]
        for preferred in ("hardware.red22.cfg", "minimal_hardware.red22.cfg"):
            cand = outputs_dir / preferred
            if cand.is_file():
                result["cfg_path"] = str(cand)
                break
        if not result["cfg_path"] and cfgs:
            result["cfg_path"] = str(cfgs[0])

    # 3. Timing report discovery (prefer fpga_center_timing.rpt, fallback to Vivado post-route timing)
    timing_cands = list(out_root.glob("spnr/**/fpga_center_timing.rpt"))
    if not timing_cands:
        timing_cands = [
            p for p in out_root.glob("spnr/**/*timing*.rpt")
            if "summary" in p.name.lower() or "post_route" in p.name.lower() or "route" in p.name.lower()
        ]
    if not timing_cands:
        timing_cands = list(out_root.glob("spnr/**/*timing*.rpt"))
    timing_file = _pick_newest_file(timing_cands, fpga_slot=fpga_slot)
    if timing_file is not None:
        txt = timing_file.read_text(encoding="utf-8", errors="replace")
        result["timing"] = parse_timing_report(txt)
        result["source_reports"]["timing"] = str(timing_file)

    # 4. Utilization report: prefer Vivado post-route utilization, fallback to RedComp part_assignments.rdc
    util_cands = list(out_root.glob("spnr/**/fpga_center_util.rpt"))
    if not util_cands:
        util_cands = [
            p for p in out_root.glob("spnr/**/*utilization*.rpt")
            if "post_route" in p.name.lower() or "route" in p.name.lower()
        ]
    if not util_cands:
        util_cands = list(out_root.glob("spnr/**/*utilization*.rpt"))
    part_rdc = out_root / "part" / "outputs" / "part_assignments.rdc"
    util_file = _pick_newest_file(util_cands, fpga_slot=fpga_slot)
    if util_file is not None:
        txt = util_file.read_text(encoding="utf-8", errors="replace")
        parsed_u = parse_utilization_report(txt)
        if parsed_u.get("parsed"):
            result["utilization"] = parsed_u
            result["source_reports"]["utilization"] = str(util_file)
    if result["utilization"] is None and part_rdc.is_file():
        txt = part_rdc.read_text(encoding="utf-8", errors="replace")
        parsed_p = parse_utilization_report(txt)
        if parsed_p.get("parsed"):
            result["utilization"] = parsed_p
            result["source_reports"]["utilization"] = str(part_rdc)
    if part_rdc.is_file():
        result["source_reports"]["part_assignments_rdc"] = str(part_rdc)

    # 5. IO report discovery
    io_cands = list(out_root.glob("spnr/**/fpga_center_io.rpt"))
    if not io_cands:
        io_cands = list(out_root.glob("spnr/**/*io*.rpt"))
    io_file = _pick_newest_file(io_cands, fpga_slot=fpga_slot)
    if io_file is not None:
        txt = io_file.read_text(encoding="utf-8", errors="replace")
        parsed_io = parse_io_report(txt)
        if parsed_io.get("parsed"):
            result["io"] = parsed_io
            result["source_reports"]["io"] = str(io_file)

    # 6. DRC report discovery
    drc_file = _pick_newest_file(
        list(out_root.glob("spnr/**/fpga_center_drc.rpt"))
        or list(out_root.glob("spnr/**/*drc*.rpt")),
        fpga_slot=fpga_slot,
    )
    if drc_file is not None:
        result["drc_path"] = str(drc_file)
        result["source_reports"]["drc"] = str(drc_file)

    # Copy discovered text reports into <workspace>/reports/ for safe preview via /api/rtl/runs/<id>/file
    rep_dir = ws_root / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    for key, dest_name in (
        ("timing", "vps_timing_summary.rpt"),
        ("utilization", "vps_utilization.rpt"),
        ("io", "vps_io.rpt"),
        ("drc", "vps_drc.rpt"),
        ("part_assignments_rdc", "part_assignments.rdc"),
    ):
        src_p = result["source_reports"].get(key)
        if src_p and Path(src_p).is_file():
            try:
                shutil.copy2(src_p, str(rep_dir / dest_name))
                rel = f"reports/{dest_name}"
                if rel not in result["report_files"]:
                    result["report_files"].append(rel)
            except OSError:
                pass

    return result


def package_vps_outputs_tarball(
    vps_dir: Union[Path, str],
    archive_name: str,
) -> Dict[str, Any]:
    """Pack redcomp.out/outputs into a .tar.gz archive compatible with fpga_backend redrun deploy."""
    vdir = Path(vps_dir).resolve()
    redcomp_out = vdir / "redcomp.out"
    outputs_dir = redcomp_out / "outputs"
    if not outputs_dir.is_dir():
        raise RTLEngineError(
            f"VPS packaged outputs directory not found: {outputs_dir}. Run VPS Flow through 'package' first."
        )
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(archive_name).name)
    if not (safe_name.endswith(".tar.gz") or safe_name.endswith(".tgz")):
        safe_name += ".tar.gz"
    tar_path = vdir / safe_name

    # Prefer official redcomp -package outputs tarball (already dereferenced by Siemens redcomp)
    official_pkgs = sorted(
        (p for p in redcomp_out.glob("redcomp.outputs.*.tar.gz") if p.is_file() and p.stat().st_size > 0),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if official_pkgs:
        shutil.copy2(str(official_pkgs[0]), str(tar_path))
    else:
        # dereference=True ensures symlinked generated_bitstreams/*.pdi is packed as a real file
        with tarfile.open(str(tar_path), "w:gz", dereference=True) as tf:
            tf.add(str(outputs_dir), arcname="redcomp.out/outputs")

    return {
        "tarball_path": str(tar_path),
        "filename": safe_name,
        "size_bytes": int(tar_path.stat().st_size),
    }


def _extract_redcomp_inner_errors(vps_dir: Path, stage_id: str) -> List[str]:
    """Read detailed Error/Fatal lines from redcomp.out/logs/<stage>* when a stage fails."""
    logs_dir = vps_dir / "redcomp.out" / "logs"
    if not logs_dir.is_dir():
        return []
    key = "rdc" if stage_id == "rdc_check" else stage_id
    cands = sorted(set(list(logs_dir.glob(f"{key}*.log")) + list(logs_dir.glob(f"{key}/**/*.log"))))
    # Also scan SPnR vivado logs when spnr fails
    if stage_id == "spnr":
        spnr_dir = vps_dir / "redcomp.out" / "spnr"
        if spnr_dir.is_dir():
            cands.extend(sorted(spnr_dir.glob("**/vivado*.log")))
            cands.extend(sorted(spnr_dir.glob("**/*.log")))
    found: List[str] = []
    for lf in cands:
        if not lf.is_file():
            continue
        try:
            txt = lf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for ln in txt.splitlines():
            s = ln.strip()
            if s.startswith(("Error", "Fatal", "ERROR:")):
                if s not in found:
                    found.append(s)
    return found[:12]


def diagnose_vps_failure(
    error_lines: Sequence[str],
    stage_id: str = "",
    log_text: str = "",
) -> List[Dict[str, str]]:
    """Map known VPS / Vivado failure signatures to structured, actionable diagnostics."""
    combined = "\n".join(list(error_lines) + ([log_text] if log_text else []))
    if not combined.strip():
        return []

    hints: List[Dict[str, str]] = []
    seen_codes: set = set()

    def _add(code: str, title: str, cause: str, fix: str) -> None:
        if code in seen_codes:
            return
        seen_codes.add(code)
        hints.append({"code": code, "title": title, "cause": cause, "fix": fix})

    if "condition-67081" in combined:
        _add(
            "condition-67081",
            "Uninitialized ROM/RAM Optimized Out",
            "A ROM/SRAM instance has no initialization file (.hex/.mem), which VPS condition treats as a suppressible error.",
            "Enable 'Suppress Uninit Memory Opt (condition-67081)' in VPS Build Options, or supply an initialization file for the memory.",
        )

    m_clk = re.search(r"qualify-31112.*?Primary clock\s+([A-Za-z0-9_.\[\]]+)\s+does not have", combined)
    if "qualify-31112" in combined:
        port_hint = f" ('{m_clk.group(1)}')" if m_clk else ""
        _add(
            "qualify-31112",
            f"Unconstrained Clock-Cone Root{port_hint}",
            f"An external control/mode port{port_hint} feeds a combinational clock mux or gating cone, so VPS Qualify treats it as a primary clock without create_clock.",
            f"Either disconnect/tie-off static mode pins{port_hint} in Constraints, add a create_clock constraint if it is a real clock, or enable 'Tolerate Clock-Cone Control Roots (qualify-31112)'.",
        )

    if "qualify-31113" in combined:
        _add(
            "qualify-31113",
            "No Active Clocks Found After Optimization",
            "All sequential logic clocked by your declared clocks was trimmed as loadless during condition.optimize (typically because assigned PHD pins only reach dummied modules or constant outputs).",
            "Bind at least one active output port driven by a kept sequential module in Constraints (02 · CONSTRAINTS), and verify the clock port reaches kept flip-flops.",
        )

    if "part-35047" in combined or "Design has no instances under the TOP module" in combined:
        _add(
            "part-35047",
            "Empty Netlist Under Top Module",
            "condition.optimize removed all logic instances (0 LUT / 0 REG) because no kept logic cone reached an assigned top-level output port.",
            "Verify your Keep/Dummy selection and PHD pin assignments: at least one assigned output pin must observe live logic from a kept module.",
        )

    if "qualify-31291" in combined:
        _add(
            "qualify-31291",
            "Unused Clock Constraint",
            "A declared clock in RDC does not drive any remaining sequential elements after Keep/Dummy pruning.",
            "Remove the unused clock from Constraints or enable 'disconnect_unassigned' / 'suppress_unused_clocks' tolerance.",
        )

    if stage_id in ("analyze", "rtlc") and any(
        k in combined.lower()
        for k in ("cannot find module", "undefined module", "unresolved module", "not defined", "failed to bind")
    ):
        _add(
            "missing-module",
            "Unresolved Submodule or Cell Primitive",
            "The filelist is missing an ASIC/FPGA primitive library (e.g. IO pad wrapper, boundary-scan cell, or gtech library) or an encrypted .vp model.",
            "Add the synthesizable FPGA wrapper or library (-v <lib.v>) to the project filelist, or dummy the enclosing subsystem.",
        )

    return hints


def run_vps_flow(
    workspace_dir: Union[Path, str],
    top_module: str,
    rtl_f: Union[Path, str],
    top_ports: Sequence[Dict[str, Any]],
    constraints_config: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None,
    phd_fallback_path: Optional[str] = None,
    cancel_event: Optional[threading.Event] = None,
    on_stage_update: Optional[Callable[[Dict[str, Any]], None]] = None,
    on_log: Optional[Callable[[str, str], None]] = None,
    cmd_runner: Optional[
        Callable[[str, str, Path, Path, threading.Event, Optional[Callable[[str, str], None]]], int]
    ] = None,
) -> Dict[str, Any]:
    """Execute staged VPS-2026.2 flow from start_stage through target_stage + artifact collection."""
    opts = normalize_vps_options(options)
    cancel = cancel_event or threading.Event()
    runner = cmd_runner or _default_stage_runner

    end_idx = VPS_STAGE_IDS.index(opts["target_stage"])
    start_idx = VPS_STAGE_IDS.index(opts["start_stage"]) if opts["start_stage"] else 0

    stages_state: List[Dict[str, Any]] = []
    for idx, st in enumerate(VPS_STAGES):
        sid = st["id"]
        if sid == "collect":
            init_status = "pending"
        elif idx < start_idx:
            init_status = "skipped"
        elif idx > end_idx:
            init_status = "skipped"
        else:
            init_status = "pending"
        stages_state.append(
            {
                "id": sid,
                "label": st["label"],
                "phase": st["phase"],
                "status": init_status,
                "started_at": None,
                "finished_at": None,
                "duration_sec": 0.0,
                "exit_code": None,
                "log_file": "",
            }
        )

    ws_dir = Path(workspace_dir).resolve()
    vps_dir = ws_dir / "vps_build"
    state_file = vps_dir / "build_state.json"

    attempt_id = f"att_{datetime.now(TZ_BJ).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    build_state: Dict[str, Any] = {
        "attempt_id": attempt_id,
        "status": "running",
        "top_module": top_module,
        "vps_dir": str(vps_dir),
        "options": opts,
        "started_at": _now_bj_iso(),
        "finished_at": None,
        "current_stage": None,
        "failed_stage": None,
        "error": None,
        "bringup_only": False,
        "shimmed_blackboxes": [],
        "constraints_digest": "",
        "diagnostic_hints": [],
        "stages": stages_state,
        "prepared": None,
        "artifacts": None,
    }

    def _emit_state() -> None:
        if vps_dir.is_dir():
            try:
                tmp = state_file.with_suffix(".tmp")
                tmp.write_text(json.dumps(build_state, ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(state_file)
            except OSError:
                pass
        if on_stage_update is not None:
            try:
                on_stage_update(json.loads(json.dumps(build_state)))
            except Exception:
                pass

    def _stage_rec(sid: str) -> Dict[str, Any]:
        for s in stages_state:
            if s["id"] == sid:
                return s
        raise KeyError(sid)

    # Always refresh vps_build/ control scripts (never deletes work/ or redcomp.out/, so resume stays intact)
    srec = _stage_rec("prepare")
    srec["status"] = "running"
    srec["started_at"] = _now_bj_iso()
    build_state["current_stage"] = "prepare"
    t0 = time.monotonic()
    _emit_state()
    try:
        prep = prepare_vps_workspace(
            workspace_dir=ws_dir,
            top_module=top_module,
            rtl_f=rtl_f,
            top_ports=top_ports,
            constraints_config=constraints_config,
            options=opts,
            phd_fallback_path=phd_fallback_path,
        )
        build_state["prepared"] = prep
        build_state["bringup_only"] = bool(prep.get("bringup_only", False))
        build_state["shimmed_blackboxes"] = list(prep.get("shimmed_blackboxes") or [])
        build_state["constraints_digest"] = str(prep.get("constraints_digest") or "")
        srec["status"] = "passed"
        srec["exit_code"] = 0
        srec["duration_sec"] = round(time.monotonic() - t0, 2)
        srec["finished_at"] = _now_bj_iso()
        if on_log:
            on_log(
                "prepare",
                f"Prepared vps_build/ (slot={prep['fpga_slot']}, strategy={opts['strategy']}, auto_disconnected={len(prep['auto_disconnected_ports'])})",
            )
    except Exception as exc:
        srec["status"] = "failed"
        srec["exit_code"] = 1
        srec["duration_sec"] = round(time.monotonic() - t0, 2)
        srec["finished_at"] = _now_bj_iso()
        build_state["status"] = "failed"
        build_state["failed_stage"] = "prepare"
        build_state["error"] = str(exc)
        build_state["finished_at"] = _now_bj_iso()
        _emit_state()
        return build_state
    _emit_state()

    if opts["dry_run"]:
        for s in stages_state:
            if s["status"] == "pending":
                s["status"] = "skipped"
        build_state["status"] = "completed"
        build_state["current_stage"] = "prepare"
        build_state["finished_at"] = _now_bj_iso()
        _emit_state()
        return build_state

    # Execute EDA stages
    rtl_f_str = str(Path(prep.get("rtl_f") or rtl_f).resolve())
    for idx, srec in enumerate(stages_state):
        sid = srec["id"]
        if sid in ("prepare", "collect") or srec["status"] == "skipped":
            continue
        if cancel.is_set():
            srec["status"] = "cancelled"
            build_state["status"] = "cancelled"
            build_state["error"] = "Build cancelled by user."
            break

        srec["status"] = "running"
        srec["started_at"] = _now_bj_iso()
        log_name = f"{idx:02d}_{sid}.log"
        log_path = vps_dir / "logs" / log_name
        srec["log_file"] = f"vps_build/logs/{log_name}"
        build_state["current_stage"] = sid
        t0 = time.monotonic()
        _emit_state()

        cmd = _stage_shell_command(sid, rtl_f_str)
        rc = runner(sid, cmd, vps_dir, log_path, cancel, on_log)
        srec["duration_sec"] = round(time.monotonic() - t0, 2)
        srec["finished_at"] = _now_bj_iso()
        srec["exit_code"] = rc

        if cancel.is_set() or rc == -15:
            srec["status"] = "cancelled"
            build_state["status"] = "cancelled"
            build_state["error"] = f"Cancelled during stage '{sid}'."
            _emit_state()
            break
        if rc != 0:
            inner_errs = _extract_redcomp_inner_errors(vps_dir, sid)
            if inner_errs:
                try:
                    with log_path.open("a", encoding="utf-8", errors="replace") as lf:
                        lf.write("\n# === RedComp Detailed Stage Errors ===\n")
                        for el in inner_errs:
                            lf.write(el + "\n")
                except OSError:
                    pass
                if on_log is not None:
                    for el in inner_errs:
                        try:
                            on_log(sid, el)
                        except Exception:
                            pass
            detail = f" ({inner_errs[0]})" if inner_errs else ""
            log_tail_txt = ""
            try:
                log_tail_txt = log_path.read_text(encoding="utf-8", errors="replace")[-8000:]
            except OSError:
                pass
            build_state["diagnostic_hints"] = diagnose_vps_failure(
                inner_errs, stage_id=sid, log_text=log_tail_txt
            )
            srec["status"] = "failed"
            build_state["status"] = "failed"
            build_state["failed_stage"] = sid
            build_state["error"] = f"Stage '{sid}' failed with exit code {rc}{detail}. Check {srec['log_file']}."
            _emit_state()
            break
        srec["status"] = "passed"
        _emit_state()

    # Collect artifacts (runs even after partial wrap or failure so available part_assignments/reports are surfaced)
    crec = _stage_rec("collect")
    crec["status"] = "running"
    crec["started_at"] = _now_bj_iso()
    build_state["current_stage"] = "collect"
    t0 = time.monotonic()
    _emit_state()
    fpga_slot = (
        (build_state.get("prepared") or {}).get("fpga_slot")
        or normalize_constraints(constraints_config)["hardware_profile"]["fpga_slot"]
    )
    artifacts = collect_vps_artifacts(vps_dir, fpga_slot=fpga_slot)
    build_state["artifacts"] = artifacts
    crec["status"] = "passed"
    crec["exit_code"] = 0
    crec["duration_sec"] = round(time.monotonic() - t0, 2)
    crec["finished_at"] = _now_bj_iso()

    if build_state["status"] == "running":
        if (
            opts["target_stage"] in ("spnr", "package")
            and not opts["dry_run"]
            and not (artifacts.get("pdi") and artifacts["pdi"].get("exists"))
        ):
            build_state["status"] = "failed"
            build_state["failed_stage"] = opts["target_stage"]
            build_state["error"] = (
                f"Stage '{opts['target_stage']}' completed with rc=0 but produced no valid PDI "
                f"for target FPGA slot '{fpga_slot}'."
            )
        else:
            build_state["status"] = "completed"
    build_state["finished_at"] = _now_bj_iso()
    _emit_state()
    return build_state
