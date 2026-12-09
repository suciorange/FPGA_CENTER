"""Post-generation structural verifier and pluggable Verilator/VCS simulator backends."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple, Union

from .analyzer import analyze_project
from .filelist import parse_filelist
from .models import DesignAnalysis, RTLEngineError, TransformResult, VerifyResult
from .vps_flow import detect_vps_toolchain

DEFAULT_VERILATOR_CANDIDATES = (
    "/data/tools/VPS-2026.2/verilator/bin/verilator",
)
DEFAULT_CXX_DIR_CANDIDATES = (
    "/opt/gcc/11.4.0/bin",
)


def _find_verilator() -> Optional[str]:
    env_bin = os.environ.get("VERILATOR_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    for cand in DEFAULT_VERILATOR_CANDIDATES:
        if Path(cand).is_file():
            return cand
    return shutil.which("verilator")


def _find_cxx_dir() -> Optional[str]:
    env_dir = os.environ.get("VERILATOR_CXX_DIR", "").strip()
    if env_dir and (Path(env_dir) / "g++").is_file():
        return env_dir
    for cand in DEFAULT_CXX_DIR_CANDIDATES:
        if (Path(cand) / "g++").is_file():
            return cand
    gpp = shutil.which("g++")
    return str(Path(gpp).parent) if gpp else None


def _run_version(cmd: Sequence[str], env: Optional[Dict[str, str]] = None) -> str:
    try:
        proc = subprocess.run(
            list(cmd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=5,
            env=env,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        return out.splitlines()[0] if out else ""
    except Exception:
        return ""


def detect_tools() -> Dict[str, Any]:
    """Probe availability of pyslang, Verilator, GCC/g++, and VCS."""
    pyslang_ok = False
    pyslang_path = ""
    try:
        import pyslang  # type: ignore

        pyslang_ok = True
        pyslang_path = str(getattr(pyslang, "__file__", ""))
    except ImportError:
        pass

    verilator_bin = _find_verilator()
    cxx_dir = _find_cxx_dir()
    vcs_bin = os.environ.get("VCS_BIN", "").strip() or shutil.which("vcs")
    if vcs_bin and not Path(vcs_bin).is_file():
        vcs_bin = None

    vps_tc = detect_vps_toolchain(probe_versions=True)

    return {
        "pyslang": {
            "available": pyslang_ok,
            "path": pyslang_path,
        },
        "verilator": {
            "available": bool(verilator_bin),
            "path": verilator_bin or "",
            "version": _run_version([verilator_bin, "--version"]) if verilator_bin else "",
            "cxx_dir": cxx_dir or "",
            "cxx_version": _run_version([str(Path(cxx_dir) / "g++"), "--version"]) if cxx_dir else "",
        },
        "vcs": {
            "available": bool(vcs_bin),
            "path": vcs_bin or "",
        },
        "vps": vps_tc["vps"],
        "profpga_cs": vps_tc["profpga_cs"],
        "vivado": vps_tc["vivado"],
        "vps_ready_for_frontend": vps_tc["ready_for_frontend"],
        "vps_ready_for_pdi": vps_tc["ready_for_pdi"],
        "vps_lsf_available": vps_tc["lsf_available"],
        "vps_strategies": vps_tc["strategies"],
    }


def _resolve_effective_leaf_node(gen_node: Any) -> Any:
    """Descend through any __fpga_sel_* generate dispatch wrapper to its active u_impl child."""
    cur = gen_node
    while cur.module_name.startswith("__fpga_sel_") and len(cur.children) == 1:
        cur = cur.children[0]
    return cur


def _lookup_gen_node(gen: DesignAnalysis, orig_path: str) -> Any:
    """Resolve an original canonical instance path even when an ancestor is a __fpga_sel_* wrapper."""
    direct = gen.instances_by_path.get(orig_path)
    if direct is not None:
        return _resolve_effective_leaf_node(direct)

    # Walk down original path segments, stepping through any intermediate __fpga_sel_* wrapper
    top_name = gen.root.path
    if orig_path == top_name:
        return gen.root
    if not orig_path.startswith(top_name + "."):
        return None

    cur = gen.root
    rest = orig_path[len(top_name) + 1 :]
    while rest:
        cur = _resolve_effective_leaf_node(cur)
        matched = None
        matched_rem = ""
        # Match child whose relative suffix under cur.path is a prefix of rest
        cur_prefix = cur.path + "."
        for ch in cur.children:
            if not ch.path.startswith(cur_prefix):
                continue
            rel = ch.path[len(cur_prefix) :]
            if rest == rel:
                matched = ch
                matched_rem = ""
                break
            if rest.startswith(rel + "."):
                matched = ch
                matched_rem = rest[len(rel) + 1 :]
                break
        if matched is None:
            return None
        cur = matched
        rest = matched_rem
    return _resolve_effective_leaf_node(cur)


def verify_structural(original: DesignAnalysis, result: TransformResult) -> Dict[str, Any]:
    """Re-elaborate generated rtl.f via pyslang and verify structural & port invariants."""
    errors: List[str] = []
    try:
        gen = analyze_project(
            project_root=result.workspace_dir,
            filelist_path=result.rtl_f,
            top_module=result.top_module,
            ignore_missing=original.lenient_elab,
            lenient_elab=original.lenient_elab,
            max_depth=original.max_depth,
        )
    except Exception as exc:
        return {
            "passed": False,
            "top_ports_match": False,
            "verified_dummy_count": 0,
            "verified_kept_leaves": 0,
            "errors": [f"Post-generation pyslang elaboration failed: {exc}"],
        }

    # 1. Top port contract check
    orig_ports = [(p.name, p.direction, p.type_str) for p in original.root.ports]
    gen_ports = [(p.name, p.direction, p.type_str) for p in gen.root.ports]
    top_ports_match = orig_ports == gen_ports
    if not top_ports_match:
        errors.append(f"Top port mismatch: original={orig_ports} vs generated={gen_ports}")

    # 2. Check all effective dummy targets (module binding, empty body, & port width/direction contract - R03/R04)
    verified_dummies = 0
    for dpath in result.validation.effective_dummy:
        expected_mod = result.instance_mapping.get(dpath, {}).get("effective_module")
        orig_dnode = original.instances_by_path.get(dpath)
        actual = _lookup_gen_node(gen, dpath)
        if actual is None:
            errors.append(f"Dummied instance path missing in generated hierarchy: {dpath}")
            continue
        if actual.module_name != expected_mod:
            errors.append(
                f"Dummied instance {dpath} expected module '{expected_mod}', got '{actual.module_name}'"
            )
            continue
        if actual.children:
            errors.append(f"Dummied instance {dpath} unexpectedly has child instances")
            continue
        if orig_dnode is not None:
            orig_dports = [(p.name, p.direction, p.width_bits) for p in orig_dnode.ports]
            gen_dports = [(p.name, p.direction, p.width_bits) for p in actual.ports]
            if orig_dports != gen_dports:
                errors.append(
                    f"Dummied instance {dpath} port contract changed: expected {orig_dports}, got {gen_dports}"
                )
                continue
        verified_dummies += 1

    # 3. Check all kept leaf instances retain original module, resolved parameters, & port widths (R02/R04)
    verified_kept_leaves = 0
    for path, orig_node in original.instances_by_path.items():
        if not orig_node.is_leaf:
            continue
        mapping = result.instance_mapping.get(path, {})
        if mapping.get("action") != "keep":
            continue
        actual = _lookup_gen_node(gen, path)
        if actual is None:
            errors.append(f"Kept leaf instance missing in generated hierarchy: {path}")
            continue
        if actual.module_name != orig_node.module_name:
            errors.append(
                f"Kept leaf {path} module changed: expected '{orig_node.module_name}', got '{actual.module_name}'"
            )
            continue
        orig_params = {p.name: p.value for p in orig_node.parameters}
        actual_params = {p.name: p.value for p in actual.parameters}
        if orig_params != actual_params:
            errors.append(
                f"Kept leaf {path} parameters changed: expected {orig_params}, got {actual_params}"
            )
            continue
        orig_kports = [(p.name, p.direction, p.width_bits) for p in orig_node.ports]
        gen_kports = [(p.name, p.direction, p.width_bits) for p in actual.ports]
        if orig_kports != gen_kports:
            errors.append(
                f"Kept leaf {path} port contract changed: expected {orig_kports}, got {gen_kports}"
            )
            continue
        verified_kept_leaves += 1

    # 4. R15: Detect FPGA_CENTER_NO_DUMMY_TIE macro disabling configured dummy tie-offs
    warnings: List[str] = []
    no_tie_defined = any(name == "FPGA_CENTER_NO_DUMMY_TIE" for name, _ in gen.filelist.defines)
    if no_tie_defined and result.validation.effective_dummy:
        msg = (
            "Macro 'FPGA_CENTER_NO_DUMMY_TIE' is defined in the filelist and disables all dummy "
            "tie-off assign statements."
        )
        # If any dummy uses custom tie-off (module name has hash suffix), treat as error; otherwise warn
        has_custom_tie = any(
            (result.instance_mapping.get(dp, {}).get("effective_module") or "").startswith(
                f"{original.instances_by_path[dp].module_name}__fpga_dummy_"
            )
            for dp in result.validation.effective_dummy
            if dp in original.instances_by_path
        )
        if has_custom_tie:
            errors.append(msg)
        else:
            warnings.append(msg)

    return {
        "passed": len(errors) == 0,
        "top_ports_match": top_ports_match,
        "verified_dummy_count": verified_dummies,
        "verified_kept_leaves": verified_kept_leaves,
        "generated_instance_count": len(gen.instances_by_path),
        "errors": errors,
        "warnings": warnings,
    }


class SimulatorBackend(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def run(
        self,
        rtl_f: Path,
        top_module: str,
        mode: str,
        sim_tb_files: Sequence[str],
        sim_top: Optional[str],
        plusargs: Sequence[str],
        work_dir: Path,
        timeout_s: int,
    ) -> VerifyResult: ...


_VERILATOR_DROP_EXACT_FLAGS = {
    "+v2k",
    "-v2k",
    "-sverilog",
    "+notimingchecks",
    "+nospecify",
    "+delay_mode_zero",
    "+delay_mode_unit",
    "-notice",
    "-nc",
    "-full64",
    "-kdb",
    "-r",
    "-q",
    "-ntb",
    "-assert",
}
_VERILATOR_DROP_PREFIXES = (
    "+lint=",
    "+vcs+",
    "-debug_access",
    "+systemverilogext+",
    "+verilog2001ext+",
    "+verilog1995ext+",
    "+rad",
    "+memcbk",
)


def _decode_proc_out(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return str(val)


def _is_binary_encrypted_rtl(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return b"\x00" in f.read(512)
    except OSError:
        return False


def _prepare_verilator_filelist(
    rtl_f: Path,
    sim_dir: Path,
    extra_files: Sequence[Path] = (),
) -> Tuple[Path, List[str], List[str]]:
    """Sanitize a generic EDA rtl.f for Verilator (translate VCS flags, skip binary-encrypted IP)."""
    out_lines: List[str] = []
    notes: List[str] = []
    skipped_encrypted: List[str] = []

    raw_lines = rtl_f.read_text(encoding="utf-8", errors="replace").splitlines()
    for raw in raw_lines:
        s = raw.strip()
        if not s or s.startswith("//") or s.startswith("#"):
            continue
        low = s.lower()
        if low.startswith("-timescale="):
            ts = s.split("=", 1)[1].strip()
            if ts:
                out_lines.append(f"--timescale {ts}")
                notes.append(f"Translated VCS flag '{s}' -> '--timescale {ts}'")
            continue
        if low.startswith("-override_timescale="):
            ts = s.split("=", 1)[1].strip()
            if ts:
                out_lines.append(f"--timescale-override {ts}")
                notes.append(f"Translated VCS flag '{s}' -> '--timescale-override {ts}'")
            continue
        if low in _VERILATOR_DROP_EXACT_FLAGS or any(low.startswith(p) for p in _VERILATOR_DROP_PREFIXES):
            notes.append(f"Skipped VCS-only flag '{s}'")
            continue
        # Detect binary/encrypted RTL source files so Verilator does not emit garbled syntax errors
        if not s.startswith(("-", "+")):
            s_unq = s[1:-1] if len(s) >= 2 and s[0] == '"' and s[-1] == '"' else s
            cand = Path(s_unq) if Path(s_unq).is_absolute() else (rtl_f.parent / s_unq)
            if cand.is_file() and _is_binary_encrypted_rtl(cand):
                skipped_encrypted.append(str(cand.resolve()))
                continue
        out_lines.append(s)

    for ef in extra_files:
        out_lines.append(str(Path(ef).resolve()))

    vf_path = sim_dir / "verilator.f"
    vf_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return vf_path, notes, skipped_encrypted


def _extract_verilator_missing_modules(log_text: str) -> List[str]:
    found: List[str] = []
    seen: set = set()
    for m in re.finditer(r"Cannot find file containing module:\s*'([^']+)'", log_text or ""):
        name = m.group(1).strip()
        if name and name not in seen:
            seen.add(name)
            found.append(name)
    return found


def synthesize_blackbox_stubs(
    rtl_f: Path,
    top_module: str,
    sim_dir: Path,
    extra_missing_modules: Sequence[str] = (),
    filename: str = "verilator_blackboxes.sv",
) -> Tuple[Optional[Path], List[str]]:
    """Inspect rtl.f via pyslang (ignore-unknown-modules) and emit standalone blackbox stubs."""
    try:
        import pyslang  # type: ignore
    except ImportError:
        return None, []

    try:
        plan = parse_filelist(rtl_f, rtl_f.parent, ignore_missing=True)
        driver = pyslang.Driver()
        driver.addStandardArgs()
        jobs = max(1, min(16, os.cpu_count() or 1))
        args: List[str] = [
            "pyslang",
            "-j",
            str(jobs),
            "--top",
            top_module,
            "--ignore-unknown-modules",
            "--allow-use-before-declare",
            "--allow-dup-initial-drivers",
            "--allow-hierarchical-const",
        ]
        for inc in plan.incdirs:
            args.extend(["-I", inc])
        for name, val in plan.defines:
            args.extend(["-D", name if val is None else f"{name}={val}"])
        for pname, pval in plan.param_overrides:
            args.extend(["-G", f"{pname}={pval}"])
        for ld in plan.libdirs:
            args.extend(["-y", ld])
        for lf in plan.libfiles:
            args.extend(["-v", lf])
        for src in plan.source_files:
            if not _is_binary_encrypted_rtl(Path(src)):
                args.append(src)
        cmd_str = " ".join('"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"' for a in args)
        if not (driver.parseCommandLine(cmd_str) and driver.processOptions() and driver.parseAllSources()):
            return None, []
        comp = driver.createCompilation()
        top_insts = list(comp.getRoot().topInstances)
        if not top_insts:
            return None, []

        bb_ports: Dict[str, Dict[str, int]] = {}
        bb_pos_counts: Dict[str, int] = {}
        bb_params: Dict[str, set] = {}
        bb_pos_params: Dict[str, int] = {}

        def _walk(scope: Any) -> None:
            for member in scope:
                kind = member.kind
                if kind == pyslang.SymbolKind.Instance:
                    _walk(member.body)
                elif kind == pyslang.SymbolKind.UninstantiatedDef:
                    dn = str(member.definitionName)
                    ports = bb_ports.setdefault(dn, {})
                    pnames = list(getattr(member, "portNames", []) or [])
                    pconns = list(getattr(member, "portConnections", []) or [])
                    named_any = False
                    for idx, pname in enumerate(pnames):
                        if pname:
                            named_any = True
                            w = 1
                            if idx < len(pconns):
                                try:
                                    t = getattr(pconns[idx], "type", None)
                                    bw = int(getattr(t, "bitWidth", 0) or 0)
                                    if bw > 1:
                                        w = bw
                                except Exception:
                                    pass
                            ports[pname] = max(ports.get(pname, 1), w)
                    if not named_any and pconns:
                        bb_pos_counts[dn] = max(bb_pos_counts.get(dn, 0), len(pconns))
                    params = bb_params.setdefault(dn, set())
                    try:
                        syn = getattr(member, "syntax", None)
                        parent_syn = getattr(syn, "parent", None) if syn is not None else None
                        param_list = getattr(parent_syn, "parameters", None) if parent_syn is not None else None
                        if param_list is not None:
                            pos_cnt = 0
                            for item in param_list.parameters:
                                ik = getattr(item, "kind", None)
                                if ik == pyslang.SyntaxKind.NamedParamAssignment:
                                    nm = getattr(item, "name", None)
                                    nm_txt = str(getattr(nm, "valueText", "") or str(nm or "")).strip()
                                    if nm_txt:
                                        params.add(nm_txt)
                                elif ik == pyslang.SyntaxKind.OrderedParamAssignment:
                                    pos_cnt += 1
                            if pos_cnt > 0:
                                bb_pos_params[dn] = max(bb_pos_params.get(dn, 0), pos_cnt)
                    except Exception:
                        pass
                elif kind in (pyslang.SymbolKind.GenerateBlock, pyslang.SymbolKind.GenerateBlockArray):
                    _walk(member)

        _walk(top_insts[0].body)

        # Also cover missing modules referenced inside inactive `generate if (0)` branches
        # that Verilator parses syntactically even though pyslang elides them.
        extra_needed = {m for m in extra_missing_modules if m and m not in bb_ports}
        if extra_needed:
            def _walk_syntax(node: Any) -> None:
                if node is None:
                    return
                if getattr(node, "kind", None) == pyslang.SyntaxKind.HierarchyInstantiation:
                    t_tok = getattr(node, "type", None)
                    dn = str(getattr(t_tok, "valueText", "") or "").strip()
                    if dn in extra_needed:
                        ports = bb_ports.setdefault(dn, {})
                        params = bb_params.setdefault(dn, set())
                        param_list = getattr(node, "parameters", None)
                        if param_list is not None:
                            pos_cnt = 0
                            for item in param_list.parameters:
                                ik = getattr(item, "kind", None)
                                if ik == pyslang.SyntaxKind.NamedParamAssignment:
                                    nm = getattr(item, "name", None)
                                    nm_txt = str(getattr(nm, "valueText", "") or "").strip()
                                    if nm_txt:
                                        params.add(nm_txt)
                                elif ik == pyslang.SyntaxKind.OrderedParamAssignment:
                                    pos_cnt += 1
                            if pos_cnt > 0:
                                bb_pos_params[dn] = max(bb_pos_params.get(dn, 0), pos_cnt)
                        for inst in getattr(node, "instances", []) or []:
                            conns = getattr(inst, "connections", None)
                            if conns is None:
                                continue
                            named_any = False
                            pos_ports = 0
                            for c in conns:
                                ck = getattr(c, "kind", None)
                                if ck == pyslang.SyntaxKind.NamedPortConnection:
                                    nm = getattr(c, "name", None)
                                    nm_txt = str(getattr(nm, "valueText", "") or "").strip()
                                    if nm_txt:
                                        named_any = True
                                        ports.setdefault(nm_txt, 1)
                                elif ck == pyslang.SyntaxKind.OrderedPortConnection:
                                    pos_ports += 1
                            if not named_any and pos_ports > 0:
                                bb_pos_counts[dn] = max(bb_pos_counts.get(dn, 0), pos_ports)
                    return
                try:
                    for i in range(len(node)):
                        ch = node[i]
                        if ch is not None and hasattr(ch, "kind"):
                            _walk_syntax(ch)
                except Exception:
                    pass

            for tree in driver.syntaxTrees:
                _walk_syntax(tree.root)
            for dn in extra_needed:
                bb_ports.setdefault(dn, {})

        if not bb_ports:
            return None, []

        stub_lines: List[str] = [
            "/* Auto-generated blackbox shims for Verilator elab/lint of lenient-elab designs */",
            "/* verilator lint_off UNUSEDSIGNAL */",
            "/* verilator lint_off UNDRIVEN */",
            "/* verilator lint_off PINCONNECTEMPTY */",
            "/* verilator lint_off WIDTHEXPAND */",
            "/* verilator lint_off WIDTHTRUNC */",
            "/* verilator lint_off MULTIDRIVEN */",
            "/* verilator lint_off DECLFILENAME */",
            "",
        ]
        bb_names = sorted(bb_ports.keys())
        for mod in bb_names:
            params = sorted(bb_params.get(mod, set()))
            pos_pc = bb_pos_params.get(mod, 0)
            p_decls = [f"parameter {p} = 0" for p in params]
            if not p_decls and pos_pc > 0:
                p_decls = [f"parameter _BB_P{i} = 0" for i in range(pos_pc)]
            p_hdr = (" #(" + ", ".join(p_decls) + ")") if p_decls else ""
            ports = bb_ports[mod]
            port_decls: List[str] = []
            if ports:
                for pname, w in ports.items():
                    rng = f"[{w - 1}:0] " if w > 1 else ""
                    port_decls.append(f"  input wire {rng}{pname}")
            else:
                for i in range(bb_pos_counts.get(mod, 0)):
                    port_decls.append(f"  input wire _bb_p{i}")
            if port_decls:
                stub_lines.append(f"module {mod}{p_hdr} (")
                stub_lines.append(",\n".join(port_decls))
                stub_lines.append(");")
            else:
                stub_lines.append(f"module {mod}{p_hdr};")
            stub_lines.append("endmodule\n")

        stub_path = sim_dir / filename
        stub_path.write_text("\n".join(stub_lines), encoding="utf-8")
        return stub_path, bb_names
    except Exception:
        return None, []


class VerilatorBackend:
    name = "verilator"

    def __init__(self, verilator_bin: Optional[str] = None, cxx_dir: Optional[str] = None):
        self.verilator_bin = verilator_bin or _find_verilator()
        self.cxx_dir = cxx_dir or _find_cxx_dir()

    def is_available(self) -> bool:
        return bool(self.verilator_bin and Path(self.verilator_bin).is_file())

    def _build_env(self) -> Dict[str, str]:
        env = dict(os.environ)
        if self.cxx_dir:
            env["PATH"] = f"{self.cxx_dir}:{env.get('PATH', '')}"
            lib64 = Path(self.cxx_dir).parent / "lib64"
            if lib64.is_dir():
                prev_ld = env.get("LD_LIBRARY_PATH", "")
                env["LD_LIBRARY_PATH"] = f"{lib64}:{prev_ld}" if prev_ld else str(lib64)
        return env

    def run(
        self,
        rtl_f: Path,
        top_module: str,
        mode: str,
        sim_tb_files: Sequence[str],
        sim_top: Optional[str],
        plusargs: Sequence[str],
        work_dir: Path,
        timeout_s: int,
    ) -> VerifyResult:
        if not self.is_available():
            raise RTLEngineError("Verilator binary not found. Set VERILATOR_BIN or ensure verilator is on PATH.")
        assert self.verilator_bin is not None

        t0 = time.monotonic()
        env = self._build_env()
        sim_dir = (work_dir / "sim_build").resolve()
        sim_dir.mkdir(parents=True, exist_ok=True)

        if mode == "elab":
            vf_path, flag_notes, skipped_encrypted = _prepare_verilator_filelist(rtl_f, sim_dir)
            cmd = [
                self.verilator_bin,
                "--lint-only",
                "-O0",
                "-Wno-lint",
                "-Wno-UNOPTFLAT",
                "--bbox-unsup",
                "--bbox-sys",
                "-Wno-TIMESCALEMOD",
                "-Wno-ASSIGNIN",
                "-Wno-fatal",
                "-f",
                str(vf_path),
                "--top-module",
                top_module,
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    universal_newlines=True,
                    timeout=timeout_s,
                    env=env,
                )
            except subprocess.TimeoutExpired as exc:
                dur = round(time.monotonic() - t0, 3)
                log_text = _decode_proc_out(exc.stdout) + f"\n[TIMEOUT after {timeout_s}s]"
                (sim_dir / "compile.log").write_text(log_text, encoding="utf-8")
                return VerifyResult(
                    mode=mode,
                    simulator=self.name,
                    passed=False,
                    compile_ok=False,
                    sim_ok=None,
                    exit_code=124,
                    duration_s=dur,
                    summary=f"Verilator elab timed out after {timeout_s}s",
                    compile_log=log_text,
                    command=cmd,
                )

            log_text = proc.stdout or ""
            shimmed_blackboxes: List[str] = []

            # If missing blackbox modules (e.g. foundry IO pads / excluded analog PHYs / inactive generate branches),
            # auto-synthesize Verilator-only blackbox stubs and re-lint transparently (up to 2 passes).
            missing_seen: List[str] = []
            for _shim_pass in range(2):
                if proc.returncode == 0 or "%Error-MODMISSING" not in log_text:
                    break
                newly_missing = _extract_verilator_missing_modules(log_text)
                for nm in newly_missing:
                    if nm not in missing_seen:
                        missing_seen.append(nm)
                stub_path, bb_names = synthesize_blackbox_stubs(
                    rtl_f, top_module, sim_dir, extra_missing_modules=missing_seen
                )
                if stub_path is None or not bb_names:
                    break
                if set(bb_names).issubset(set(shimmed_blackboxes)):
                    break
                shimmed_blackboxes = bb_names
                vf_path, flag_notes, skipped_encrypted = _prepare_verilator_filelist(
                    rtl_f, sim_dir, extra_files=[stub_path]
                )
                rem_timeout = max(15, int(timeout_s - (time.monotonic() - t0)))
                try:
                    proc = subprocess.run(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        universal_newlines=True,
                        timeout=rem_timeout,
                        env=env,
                    )
                    log_text = proc.stdout or ""
                except subprocess.TimeoutExpired as exc:
                    dur = round(time.monotonic() - t0, 3)
                    log_text = _decode_proc_out(exc.stdout) + f"\n[TIMEOUT after {timeout_s}s]"
                    (sim_dir / "compile.log").write_text(log_text, encoding="utf-8")
                    return VerifyResult(
                        mode=mode,
                        simulator=self.name,
                        passed=False,
                        compile_ok=False,
                        sim_ok=None,
                        exit_code=124,
                        duration_s=dur,
                        summary=f"Verilator elab timed out after {timeout_s}s",
                        compile_log=log_text,
                        command=cmd,
                    )

            preamble: List[str] = []
            for note in flag_notes:
                preamble.append(f"[verilator-adapt] {note}")
            if skipped_encrypted:
                preamble.append(
                    f"[verilator-adapt] Skipped {len(skipped_encrypted)} binary/encrypted RTL file(s) "
                    f"unsupported by Verilator (e.g. {Path(skipped_encrypted[0]).name})."
                )
            if shimmed_blackboxes:
                preamble.append(
                    f"[verilator-adapt] Auto-shimmed {len(shimmed_blackboxes)} blackbox module(s) for lint: "
                    + ", ".join(shimmed_blackboxes[:15])
                    + (" ..." if len(shimmed_blackboxes) > 15 else "")
                )
            if preamble:
                log_text = "\n".join(preamble) + "\n\n" + log_text

            (sim_dir / "compile.log").write_text(log_text, encoding="utf-8")
            dur = round(time.monotonic() - t0, 3)
            ok = proc.returncode == 0
            if ok:
                details: List[str] = []
                if shimmed_blackboxes:
                    details.append(f"shimmed {len(shimmed_blackboxes)} blackbox(es)")
                if skipped_encrypted:
                    details.append(f"skipped {len(skipped_encrypted)} encrypted IP file(s)")
                suffix = f" ({'; '.join(details)})" if details else ""
                summary = f"Verilator lint/elaboration passed{suffix}"
            else:
                summary = f"Verilator lint failed (rc={proc.returncode})"
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=ok,
                compile_ok=ok,
                sim_ok=None,
                exit_code=proc.returncode,
                duration_s=dur,
                summary=summary,
                compile_log=log_text,
                command=cmd,
            )

        if mode != "sim":
            raise RTLEngineError(f"Unsupported verification mode: {mode}")
        if not sim_tb_files or not sim_top:
            raise RTLEngineError("Simulation mode requires both sim_tb_files and sim_top.")

        # Clean stale build artifacts so changed sim_top/TB files never reuse stale objects
        if sim_dir.exists():
            shutil.rmtree(sim_dir, ignore_errors=True)
        sim_dir.mkdir(parents=True, exist_ok=True)
        simv_path = sim_dir / "simv"
        vf_path, _flag_notes, _skipped_encrypted = _prepare_verilator_filelist(rtl_f, sim_dir)

        jobs = max(1, min(4, os.cpu_count() or 1))
        compile_cmd = [
            self.verilator_bin,
            "--binary",
            "--timing",
            "--build-jobs",
            str(jobs),
            "-CFLAGS",
            "-std=c++20 -fcoroutines",
            "-Wno-TIMESCALEMOD",
            "-Wno-ASSIGNIN",
            "-Wno-fatal",
            "-f",
            str(vf_path),
            *[str(Path(f).resolve()) for f in sim_tb_files],
            "--top-module",
            sim_top,
            "--Mdir",
            str(sim_dir),
            "-o",
            str(simv_path),
        ]
        try:
            cproc = subprocess.run(
                compile_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=timeout_s,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            dur = round(time.monotonic() - t0, 3)
            clog = _decode_proc_out(exc.stdout) + f"\n[COMPILE TIMEOUT after {timeout_s}s]"
            (sim_dir / "compile.log").write_text(clog, encoding="utf-8")
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=False,
                compile_ok=False,
                sim_ok=False,
                exit_code=124,
                duration_s=dur,
                summary=f"Verilator compile timed out after {timeout_s}s",
                compile_log=clog,
                command=compile_cmd,
            )

        clog = cproc.stdout or ""
        (sim_dir / "compile.log").write_text(clog, encoding="utf-8")
        if cproc.returncode != 0 or not simv_path.is_file():
            dur = round(time.monotonic() - t0, 3)
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=False,
                compile_ok=False,
                sim_ok=False,
                exit_code=cproc.returncode or 1,
                duration_s=dur,
                summary=f"Verilator compile failed (rc={cproc.returncode})",
                compile_log=clog,
                command=compile_cmd,
            )

        sim_cmd = [str(simv_path)] + [str(a) for a in plusargs if str(a).strip()]
        sim_timeout = min(timeout_s, 60)
        try:
            sproc = subprocess.run(
                sim_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=sim_timeout,
                cwd=str(sim_dir),
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            dur = round(time.monotonic() - t0, 3)
            slog = _decode_proc_out(exc.stdout) + f"\n[SIM TIMEOUT after {sim_timeout}s]"
            (sim_dir / "sim.log").write_text(slog, encoding="utf-8")
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=False,
                compile_ok=True,
                sim_ok=False,
                exit_code=124,
                duration_s=dur,
                summary=f"Simulation timed out after {sim_timeout}s",
                compile_log=clog,
                sim_log=slog,
                command=sim_cmd,
            )

        slog = sproc.stdout or ""
        (sim_dir / "sim.log").write_text(slog, encoding="utf-8")
        dur = round(time.monotonic() - t0, 3)
        sim_ok = sproc.returncode == 0
        summary_line = ""
        for ln in reversed(slog.splitlines()):
            s = ln.strip()
            if s and not s.startswith("- "):
                summary_line = s
                break
        if not summary_line:
            summary_line = "Simulation passed" if sim_ok else f"Simulation failed (rc={sproc.returncode})"

        return VerifyResult(
            mode=mode,
            simulator=self.name,
            passed=sim_ok,
            compile_ok=True,
            sim_ok=sim_ok,
            exit_code=sproc.returncode,
            duration_s=dur,
            summary=summary_line,
            compile_log=clog,
            sim_log=slog,
            command=sim_cmd,
        )


class VcsBackend:
    name = "vcs"

    def __init__(self, vcs_bin: Optional[str] = None):
        self.vcs_bin = vcs_bin or os.environ.get("VCS_BIN", "").strip() or shutil.which("vcs")

    def is_available(self) -> bool:
        return bool(self.vcs_bin and Path(self.vcs_bin).is_file())

    def run(
        self,
        rtl_f: Path,
        top_module: str,
        mode: str,
        sim_tb_files: Sequence[str],
        sim_top: Optional[str],
        plusargs: Sequence[str],
        work_dir: Path,
        timeout_s: int,
    ) -> VerifyResult:
        if not self.is_available():
            raise RTLEngineError("VCS binary not found on this host.")
        assert self.vcs_bin is not None

        t0 = time.monotonic()
        sim_dir = (work_dir / "vcs_build").resolve()
        sim_dir.mkdir(parents=True, exist_ok=True)
        simv_path = sim_dir / "simv"
        target_top = sim_top if (mode == "sim" and sim_top) else top_module
        extra_files = [str(Path(f).resolve()) for f in sim_tb_files] if mode == "sim" else []

        cmd = [
            self.vcs_bin,
            "-full64",
            "-sverilog",
            "-timescale=1ns/1ps",
            "-f",
            str(rtl_f),
            *extra_files,
            "-top",
            target_top,
            f"-Mdir={sim_dir / 'csrc'}",
            "-o",
            str(simv_path),
            "-l",
            str(sim_dir / "compile.log"),
        ]
        try:
            cproc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=timeout_s,
                cwd=str(sim_dir),
            )
        except subprocess.TimeoutExpired as exc:
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=False,
                compile_ok=False,
                sim_ok=None if mode == "elab" else False,
                exit_code=124,
                duration_s=round(time.monotonic() - t0, 3),
                summary=f"VCS compile timed out after {timeout_s}s",
                compile_log=(exc.stdout or "") + f"\n[COMPILE TIMEOUT after {timeout_s}s]",
                command=cmd,
            )
        clog = cproc.stdout or ""
        if cproc.returncode != 0:
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=False,
                compile_ok=False,
                sim_ok=None if mode == "elab" else False,
                exit_code=cproc.returncode,
                duration_s=round(time.monotonic() - t0, 3),
                summary=f"VCS compile failed (rc={cproc.returncode})",
                compile_log=clog,
                command=cmd,
            )
        if mode == "elab":
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=True,
                compile_ok=True,
                sim_ok=None,
                exit_code=0,
                duration_s=round(time.monotonic() - t0, 3),
                summary="VCS compile/elaboration passed",
                compile_log=clog,
                command=cmd,
            )

        sim_cmd = [str(simv_path)] + [str(a) for a in plusargs if str(a).strip()]
        sim_timeout = min(timeout_s, 60)
        try:
            sproc = subprocess.run(
                sim_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=sim_timeout,
                cwd=str(sim_dir),
            )
        except subprocess.TimeoutExpired as exc:
            return VerifyResult(
                mode=mode,
                simulator=self.name,
                passed=False,
                compile_ok=True,
                sim_ok=False,
                exit_code=124,
                duration_s=round(time.monotonic() - t0, 3),
                summary=f"VCS simulation timed out after {sim_timeout}s",
                compile_log=clog,
                sim_log=_decode_proc_out(exc.stdout) + f"\n[SIM TIMEOUT after {sim_timeout}s]",
                command=sim_cmd,
            )
        slog = sproc.stdout or ""
        ok = sproc.returncode == 0
        return VerifyResult(
            mode=mode,
            simulator=self.name,
            passed=ok,
            compile_ok=True,
            sim_ok=ok,
            exit_code=sproc.returncode,
            duration_s=round(time.monotonic() - t0, 3),
            summary="VCS simulation passed" if ok else f"VCS simulation failed (rc={sproc.returncode})",
            compile_log=clog,
            sim_log=slog,
            command=sim_cmd,
        )


def get_backend(simulator: str) -> SimulatorBackend:
    key = (simulator or "verilator").strip().lower()
    if key == "verilator":
        return VerilatorBackend()
    if key == "vcs":
        return VcsBackend()
    raise RTLEngineError(f"Unknown simulator backend: '{simulator}'")


def verify_workspace(
    rtl_f: Union[Path, str],
    top_module: str,
    mode: str = "elab",
    simulator: str = "verilator",
    sim_tb_files: Optional[Sequence[str]] = None,
    sim_top: Optional[str] = None,
    plusargs: Optional[Sequence[str]] = None,
    work_dir: Optional[Union[Path, str]] = None,
    timeout_s: int = 300,
) -> VerifyResult:
    """Run elab or simulation verification on a generated workspace using a pluggable backend."""
    rtl_path = Path(rtl_f).resolve()
    if not rtl_path.is_file():
        raise RTLEngineError(f"Generated filelist not found: {rtl_path}")
    wdir = Path(work_dir).resolve() if work_dir else rtl_path.parent
    backend = get_backend(simulator)
    return backend.run(
        rtl_f=rtl_path,
        top_module=top_module,
        mode=mode,
        sim_tb_files=list(sim_tb_files or []),
        sim_top=sim_top,
        plusargs=list(plusargs or []),
        work_dir=wdir,
        timeout_s=timeout_s,
    )
