"""Generic JSON case-suite regression runner and CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from .analyzer import analyze_project
from .models import TieOffRule, TransformConfig, ValidationError
from .transformer import transform_design
from .verifier import verify_structural, verify_workspace


def _format_mask_hex(mask_raw: Any) -> str:
    s = str(mask_raw).strip()
    if s.lower().startswith("0x"):
        s = s[2:]
    return s


def run_case_suite(
    project_root: Union[Path, str],
    filelist: str,
    cases_json: Union[Path, str],
    out_root: Union[Path, str],
    sim_tb_files: Optional[Sequence[str]] = None,
    sim_top: Optional[str] = None,
    top_module: Optional[str] = None,
    simulator: str = "verilator",
    plusarg_template: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Run a generic list of Keep/Dummy cases against any RTL project into isolated workspaces."""
    analysis = analyze_project(project_root, filelist, top_module=top_module)
    cases = json.loads(Path(cases_json).read_text(encoding="utf-8"))
    out_base = Path(out_root).resolve()
    out_base.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []

    for idx, case in enumerate(cases):
        name = str(case.get("name") or f"case_{idx}")
        dummy = list(case.get("dummy") or [])
        keep = list(case.get("keep") or [])
        rules = [
            TieOffRule(
                port_pattern=r["port_pattern"],
                value=r["value"],
                instance_pattern=r.get("instance_pattern", "*"),
            )
            for r in (case.get("tie_off_rules") or [])
        ]
        cfg = TransformConfig(dummy=dummy, keep=keep, tie_off_rules=rules)
        expects_reject = bool(case.get("expected")) and ("mask" not in case) and ("plusargs" not in case)
        ws = out_base / f"{idx:02d}_{name}"

        if expects_reject:
            try:
                transform_design(analysis, cfg, ws, run_id=name, post_checker=verify_structural)
                results.append(
                    {
                        "name": name,
                        "kind": "conflict_check",
                        "passed": False,
                        "error_codes": [],
                        "detail": "Expected conflict rejection, but transform succeeded.",
                    }
                )
            except ValidationError as exc:
                codes = [e.code for e in (exc.validation.errors if exc.validation else [])]
                results.append(
                    {
                        "name": name,
                        "kind": "conflict_check",
                        "passed": len(codes) > 0,
                        "error_codes": codes,
                        "detail": str(exc),
                    }
                )
            continue

        tr = transform_design(analysis, cfg, ws, run_id=name, post_checker=verify_structural)
        post_ok = bool(tr.post_check.get("passed"))

        plusargs = list(case.get("plusargs") or [])
        if not plusargs and plusarg_template and ("mask" in case):
            plusargs.append(plusarg_template.format(mask_hex=_format_mask_hex(case["mask"])))

        mode = "sim" if (sim_tb_files and sim_top) else "elab"
        vr = verify_workspace(
            rtl_f=tr.rtl_f,
            top_module=analysis.top_module,
            mode=mode,
            simulator=simulator,
            sim_tb_files=sim_tb_files,
            sim_top=sim_top,
            plusargs=plusargs,
            work_dir=ws,
        )
        results.append(
            {
                "name": name,
                "kind": "simulation" if mode == "sim" else "elab",
                "passed": bool(post_ok and vr.passed),
                "post_check_ok": post_ok,
                "post_check": tr.post_check,
                "rtl_f": tr.rtl_f,
                "workspace_dir": tr.workspace_dir,
                "summary": vr.summary,
                "duration_s": vr.duration_s,
                "compile_log": vr.compile_log,
                "sim_log": vr.sim_log,
            }
        )

    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run generic RTL Keep/Dummy regression suite.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--filelist", required=True)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--top", default=None)
    parser.add_argument("--tb", action="append", default=[])
    parser.add_argument("--sim-top", default=None)
    parser.add_argument("--simulator", default="verilator", choices=["verilator", "vcs"])
    parser.add_argument("--plusarg-template", default=None)
    ns = parser.parse_args(argv)

    rows = run_case_suite(
        project_root=ns.project_root,
        filelist=ns.filelist,
        cases_json=ns.cases,
        out_root=ns.out_dir,
        sim_tb_files=ns.tb,
        sim_top=ns.sim_top,
        top_module=ns.top,
        simulator=ns.simulator,
        plusarg_template=ns.plusarg_template,
    )
    failed = 0
    for row in rows:
        status = "PASS" if row["passed"] else "FAIL"
        if not row["passed"]:
            failed += 1
        print(f"[{status}] {row['name']} ({row['kind']}): {row.get('summary') or row.get('detail', '')}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
