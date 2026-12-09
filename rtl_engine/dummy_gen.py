"""Standalone Dummy Wrapper and Parameterized Generate Dispatch Wrapper codegen."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .models import ModuleDefInfo, ParamInfo, PortInfo, TieOffRule

_DIR_TO_SV = {
    "In": "input",
    "Out": "output",
    "InOut": "inout",
}


def _instance_matches(instance_path: str, pattern: str) -> bool:
    pat = (pattern or "*").strip()
    if not pat or pat == "*":
        return True
    if pat.startswith("re:"):
        return re.search(pat[3:], instance_path) is not None
    return fnmatch.fnmatchcase(instance_path, pat)


def resolve_port_tie_offs(
    instance_path: str,
    ports: Sequence[PortInfo],
    rules: Sequence[TieOffRule],
) -> Tuple[Dict[str, str], bool]:
    """Resolve tie-off expression for every Out/InOut port.

    Returns (port_name -> expr, is_pure_default).
    """
    tie_offs: Dict[str, str] = {}
    is_default = True
    for pt in ports:
        if pt.direction not in ("Out", "InOut"):
            continue
        is_unpacked = "$" in (pt.type_str or "")
        if pt.direction == "Out":
            default_val = "'{default:'0}" if is_unpacked else "'0"
        else:
            default_val = "'{default:'z}" if is_unpacked else "'z"
        chosen = default_val
        for rule in rules:
            if not _instance_matches(instance_path, rule.instance_pattern):
                continue
            if re.search(rule.port_pattern, pt.name):
                chosen = rule.value.strip()
                break
        if chosen != default_val:
            is_default = False
        tie_offs[pt.name] = chosen
    return tie_offs, is_default


def compute_tie_off_fingerprint(tie_offs: Dict[str, str]) -> str:
    payload = json.dumps(sorted(tie_offs.items()), separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def dummy_module_name(module_name: str, tie_offs: Dict[str, str], is_default_tie: bool) -> str:
    if is_default_tie:
        return f"{module_name}__fpga_dummy"
    return f"{module_name}__fpga_dummy_{compute_tie_off_fingerprint(tie_offs)}"


def _format_sv_port_decl(pt: PortInfo) -> str:
    sv_dir = _DIR_TO_SV.get(pt.direction, "input")
    tstr = (pt.type_str or "logic").strip()
    # Handle unpacked array suffixes like "logic[7:0]$[0:1]" or standard "logic[7:0]"
    if "$" in tstr:
        base, unpacked = tstr.split("$", 1)
        return f"{sv_dir} {base.strip()} {pt.name} {unpacked.strip()}"
    return f"{sv_dir} {tstr} {pt.name}"


def _format_sv_param_decl(param: ParamInfo) -> str:
    if param.is_type_param:
        val = (param.value or "logic").strip()
        return f"parameter type {param.name} = {val}"
    tstr = (param.type_str or "").strip()
    val = (param.value or "0").strip()
    if tstr and not tstr.startswith("bit signed[31:0]"):
        return f"parameter {tstr} {param.name} = {val}"
    return f"parameter {param.name} = {val}"


def _sanitize_non_ansi_port_decl(decl: str) -> str:
    """Strip 'reg' storage qualifier from non-ANSI output port decls so continuous assign / sub-instance binds work."""
    return re.sub(r"\b(output\s+)reg\b", r"\1", decl)


def _needs_body_fpga_sel(mod_def: ModuleDefInfo, inject_fpga_sel: bool) -> bool:
    if not inject_fpga_sel or mod_def.has_param_port_list:
        return False
    has_body_param = any(d.lstrip().startswith("parameter") for d in mod_def.body_param_decls)
    return (not mod_def.is_ansi and bool(mod_def.body_port_decls)) or has_body_param


def _build_renamed_header(
    mod_def: ModuleDefInfo,
    new_module_name: str,
    inject_fpga_sel: bool = False,
) -> str:
    """Build module header preserving ANSI or symbolic non-ANSI parameters/ports."""
    preserve_orig_header = (mod_def.is_ansi or bool(mod_def.body_port_decls)) and bool(mod_def.file_path)
    if preserve_orig_header:
        raw = Path(mod_def.file_path).read_text(encoding="utf-8", errors="replace")
        hdr = raw[mod_def.header_start : mod_def.header_end]
        rel_ns = mod_def.name_start - mod_def.header_start
        rel_ne = mod_def.name_end - mod_def.header_start
        delta = len(new_module_name) - (rel_ne - rel_ns)
        hdr = hdr[:rel_ns] + new_module_name + hdr[rel_ne:]

        if inject_fpga_sel and not _needs_body_fpga_sel(mod_def, inject_fpga_sel):
            if mod_def.has_param_port_list:
                after_name = rel_ns + len(new_module_name)
                m_hash = re.search(r"#\s*\(", hdr[after_name:])
                if m_hash:
                    pos = after_name + m_hash.end()
                    rest = hdr[pos:].lstrip()
                    sep = "" if rest.startswith(")") else ", "
                    hdr = hdr[:pos] + f"parameter int FPGA_SEL = 0{sep}" + hdr[pos:]
            else:
                ins_base = (
                    (mod_def.param_insert_offset - mod_def.header_start + delta)
                    if mod_def.param_insert_offset is not None
                    else (rel_ns + len(new_module_name))
                )
                hdr = hdr[:ins_base] + " #(parameter int FPGA_SEL = 0)" + hdr[ins_base:]
        hdr = hdr.rstrip()
        if not hdr.endswith(";"):
            hdr += ";"
        return hdr

    # Non-ANSI fallback: synthesize clean ANSI header from pyslang-resolved params & ports
    param_decls: List[str] = []
    if inject_fpga_sel:
        param_decls.append("parameter int FPGA_SEL = 0")
    for p in mod_def.parameters:
        param_decls.append(_format_sv_param_decl(p))

    param_block = ""
    if param_decls:
        param_block = " #(\n    " + ",\n    ".join(param_decls) + "\n)"

    port_decls = [_format_sv_port_decl(pt) for pt in mod_def.ports]
    if port_decls:
        port_block = " (\n    " + ",\n    ".join(port_decls) + "\n);"
    else:
        port_block = " ();"

    return f"module {new_module_name}{param_block}{port_block}"


def generate_dummy_module(
    mod_def: ModuleDefInfo,
    new_module_name: str,
    tie_offs: Dict[str, str],
) -> str:
    """Generate a standalone, synthesis-friendly Dummy Wrapper module."""
    lines: List[str] = [
        f"// Auto-generated by FPGA Center Dummy Engine (from module '{mod_def.name}')",
    ]
    for d in mod_def.leading_directives:
        lines.append(d)
    lines.append(_build_renamed_header(mod_def, new_module_name, inject_fpga_sel=False))

    if mod_def.body_param_decls:
        for decl in mod_def.body_param_decls:
            lines.append(f"    {decl}")
    if not mod_def.is_ansi and mod_def.body_port_decls:
        for decl in mod_def.body_port_decls:
            lines.append(f"    {_sanitize_non_ansi_port_decl(decl)}")

    if tie_offs:
        lines.append("`ifndef FPGA_CENTER_NO_DUMMY_TIE")
        for pt in mod_def.ports:
            if pt.name in tie_offs:
                lines.append(f"    assign {pt.name} = {tie_offs[pt.name]};")
        lines.append("`endif")

    lines.append("endmodule")
    lines.append("")
    return "\n".join(lines)


def generate_dispatch_wrapper(
    mod_def: ModuleDefInfo,
    wrapper_name: str,
    variant_modules: Sequence[str],
) -> str:
    """Generate a parameterized generate-dispatch wrapper selecting among variant_modules via FPGA_SEL."""
    if not variant_modules:
        raise ValueError("variant_modules must be non-empty")

    lines: List[str] = [
        f"// Auto-generated by FPGA Center Generate Dispatch Wrapper (for module '{mod_def.name}')",
    ]
    for d in mod_def.leading_directives:
        lines.append(d)
    lines.append(_build_renamed_header(mod_def, wrapper_name, inject_fpga_sel=True))

    if _needs_body_fpga_sel(mod_def, inject_fpga_sel=True):
        lines.append("    parameter int FPGA_SEL = 0;")
    if mod_def.body_param_decls:
        for decl in mod_def.body_param_decls:
            lines.append(f"    {decl}")
    if not mod_def.is_ansi and mod_def.body_port_decls:
        for decl in mod_def.body_port_decls:
            lines.append(f"    {_sanitize_non_ansi_port_decl(decl)}")

    param_conns = ", ".join(f".{p.name}({p.name})" for p in mod_def.parameters)
    param_part = f" #({param_conns})" if param_conns else ""
    port_conns = ", ".join(f".{pt.name}({pt.name})" for pt in mod_def.ports)

    lines.append("    generate")
    for idx, target_mod in enumerate(variant_modules):
        kw = "if" if idx == 0 else "else if"
        lines.append(f"        {kw} (FPGA_SEL == {idx}) begin : g_v{idx}")
        lines.append(f"            {target_mod}{param_part} u_impl ({port_conns});")
        lines.append("        end")
    lines.append("    endgenerate")
    lines.append("endmodule")
    lines.append("")
    return "\n".join(lines)
