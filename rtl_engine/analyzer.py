"""pyslang-based SystemVerilog elaboration and hierarchy/AST analyzer."""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .filelist import parse_filelist
from .models import (
    AnalysisError,
    DesignAnalysis,
    FilelistPlan,
    GenFrame,
    InstanceNode,
    InstSyntaxRef,
    ModuleDefInfo,
    ParamInfo,
    PortInfo,
)

_LEADING_DIRECTIVE_RE = re.compile(
    r"^\s*(`include\b|`timescale\b|`define\b|`undef\b|`default_nettype\b|import\b)"
)


class _OffsetMapper:
    """Convert pyslang UTF-8 byte offsets into Python str character offsets."""

    def __init__(self) -> None:
        self._bytes_cache: Dict[str, bytes] = {}
        self._text_cache: Dict[str, str] = {}
        self._offset_cache: Dict[Tuple[str, int], int] = {}

    def _raw_bytes(self, file_path: str) -> bytes:
        if file_path not in self._bytes_cache:
            try:
                self._bytes_cache[file_path] = Path(file_path).read_bytes()
            except OSError:
                self._bytes_cache[file_path] = b""
        return self._bytes_cache[file_path]

    def text(self, file_path: str) -> str:
        if file_path not in self._text_cache:
            self._text_cache[file_path] = self._raw_bytes(file_path).decode("utf-8", errors="replace")
        return self._text_cache[file_path]

    def to_char(self, file_path: str, byte_offset: int) -> int:
        if not file_path or byte_offset <= 0:
            return max(0, int(byte_offset))
        key = (file_path, int(byte_offset))
        if key not in self._offset_cache:
            raw = self._raw_bytes(file_path)
            self._offset_cache[key] = len(raw[: int(byte_offset)].decode("utf-8", errors="replace"))
        return self._offset_cache[key]


def _import_pyslang():
    try:
        import pyslang  # type: ignore

        return pyslang
    except ImportError as exc:
        raise AnalysisError(
            "pyslang is not available in the current Python interpreter. "
            "Ensure you run with python3.8 where pyslang is installed."
        ) from exc


def _resolve_sm_file(sm: Any, loc: Any, base_dir: Path) -> str:
    if not loc:
        return ""
    buf = getattr(loc, "buffer", None)
    if buf is not None and hasattr(sm, "getFullPath"):
        try:
            full = str(sm.getFullPath(buf))
            if full:
                p = Path(full)
                if p.is_absolute():
                    return str(p.resolve())
                if (Path.cwd() / p).exists():
                    return str((Path.cwd() / p).resolve())
                return str((base_dir / p).resolve())
        except Exception:
            pass
    raw = sm.getFileName(loc)
    if not raw:
        return ""
    p = Path(raw)
    if p.is_absolute():
        return str(p.resolve())
    cwd_cand = (Path.cwd() / p).resolve()
    if cwd_cand.exists():
        return str(cwd_cand)
    return str((base_dir / p).resolve())


def _extract_leading_directives(file_path: str, first_mod_start: int) -> List[str]:
    """Extract file-scope `include / `timescale / import lines preceding modules."""
    if not file_path:
        return []
    try:
        text = Path(file_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    prefix = text[: max(0, first_mod_start)]
    directives: List[str] = []
    for line in prefix.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        if _LEADING_DIRECTIVE_RE.match(stripped):
            directives.append(stripped)
    return directives


def _direction_str(direction: Any) -> str:
    s = str(direction)
    if "." in s:
        s = s.rsplit(".", 1)[-1]
    return s


def _extract_ports(body: Any) -> Tuple[List[PortInfo], List[str]]:
    ports: List[PortInfo] = []
    reasons: List[str] = []
    for pt in body.portList:
        kind = str(pt.kind)
        if kind == "SymbolKind.InterfacePort":
            ports.append(
                PortInfo(
                    name=pt.name,
                    direction="Interface",
                    type_str=str(getattr(pt, "interfaceDef", "interface")),
                    width_bits=0,
                    is_interface=True,
                )
            )
            if "INTERFACE_PORT" not in reasons:
                reasons.append("INTERFACE_PORT")
            continue

        if kind == "SymbolKind.Port":
            dstr = _direction_str(pt.direction)
            is_ref = dstr == "Ref"
            if is_ref and "REF_PORT" not in reasons:
                reasons.append("REF_PORT")
            t = getattr(pt, "type", None)
            tstr = str(t) if t is not None else "logic"
            w = int(getattr(t, "bitWidth", 1) or 1)
            r_left: Optional[int] = None
            r_right: Optional[int] = None
            if t is not None and (getattr(t, "isPackedArray", False) or w > 1):
                fr = getattr(t, "fixedRange", None)
                if fr is not None:
                    try:
                        r_left = int(fr.left)
                        r_right = int(fr.right)
                    except Exception:
                        r_left = None
                        r_right = None
            ports.append(
                PortInfo(
                    name=pt.name,
                    direction=dstr,
                    type_str=tstr,
                    width_bits=w,
                    is_interface=False,
                    is_ref=is_ref,
                    range_left=r_left,
                    range_right=r_right,
                )
            )
    return ports, reasons


def _extract_parameters(body: Any) -> List[ParamInfo]:
    params: List[ParamInfo] = []
    for member in body:
        mk = str(member.kind)
        if mk == "SymbolKind.Parameter":
            if getattr(member, "isLocalParam", False):
                continue
            val = str(getattr(member, "value", ""))
            t = getattr(member, "type", None)
            tstr = str(t) if t is not None else ""
            params.append(ParamInfo(name=member.name, value=val, type_str=tstr, is_type_param=False))
        elif mk == "SymbolKind.TypeParameter":
            if getattr(member, "isLocalParam", False):
                continue
            tt = getattr(member, "targetType", None)
            resolved = ""
            if tt is not None:
                try:
                    tp = getattr(tt, "type", None)
                    ct = getattr(tp, "canonicalType", None) if tp is not None else None
                    resolved = str(ct or tp or "")
                except Exception:
                    resolved = ""
            params.append(
                ParamInfo(
                    name=member.name,
                    value=resolved,
                    type_str="type",
                    is_type_param=True,
                )
            )
    return params


def _extract_inst_ref(sym: Any, sm: Any, base_dir: Path, mapper: _OffsetMapper) -> Optional[InstSyntaxRef]:
    syn = getattr(sym, "syntax", None)
    if syn is None:
        return None
    parent = getattr(syn, "parent", None)
    if parent is None or type(parent).__name__ != "HierarchyInstantiationSyntax":
        return None

    loc = getattr(sym, "location", None)
    in_macro = False
    if loc is not None and hasattr(sm, "isMacroLoc"):
        try:
            in_macro = bool(sm.isMacroLoc(loc))
        except Exception:
            in_macro = False
    if not in_macro and hasattr(sm, "isMacroLoc"):
        try:
            in_macro = bool(sm.isMacroLoc(parent.sourceRange.start)) or bool(
                sm.isMacroLoc(syn.sourceRange.start)
            )
        except Exception:
            pass

    if in_macro:
        orig_loc = sm.getFullyOriginalLoc(loc) if (loc is not None and hasattr(sm, "getFullyOriginalLoc")) else loc
        fpath = _resolve_sm_file(sm, orig_loc, base_dir) if orig_loc is not None else ""
        return InstSyntaxRef(
            file_path=fpath,
            stmt_start=0,
            stmt_end=0,
            type_start=0,
            type_end=0,
            hier_start=0,
            hier_end=0,
            hier_index=0,
            hier_count=1,
            in_macro_expansion=True,
        )

    fpath = _resolve_sm_file(sm, parent.sourceRange.start, base_dir)
    stmt_start = mapper.to_char(fpath, int(parent.sourceRange.start.offset))
    stmt_end = mapper.to_char(fpath, int(parent.sourceRange.end.offset))
    type_tok = parent.type
    type_start = mapper.to_char(fpath, int(type_tok.range.start.offset))
    type_end = mapper.to_char(fpath, int(type_tok.range.end.offset))
    raw_hier_start = int(syn.sourceRange.start.offset)
    raw_hier_end = int(syn.sourceRange.end.offset)
    hier_start = mapper.to_char(fpath, raw_hier_start)
    hier_end = mapper.to_char(fpath, raw_hier_end)

    insts = [
        item for item in parent.instances
        if type(item).__name__ == "HierarchicalInstanceSyntax"
    ]
    hier_count = len(insts)
    hier_index = 0
    for idx, item in enumerate(insts):
        if (
            int(item.sourceRange.start.offset) == raw_hier_start
            and int(item.sourceRange.end.offset) == raw_hier_end
        ):
            hier_index = idx
            break

    param_start = None
    param_end = None
    params_are_positional = False
    param_syn = getattr(parent, "parameters", None)
    if param_syn is not None:
        param_start = mapper.to_char(fpath, int(param_syn.sourceRange.start.offset))
        param_end = mapper.to_char(fpath, int(param_syn.sourceRange.end.offset))
        param_items = [
            p for p in getattr(param_syn, "parameters", [])
            if type(p).__name__ in ("OrderedParamAssignmentSyntax", "NamedParamAssignmentSyntax")
        ]
        if param_items:
            params_are_positional = any(
                type(p).__name__ == "OrderedParamAssignmentSyntax" for p in param_items
            )

    return InstSyntaxRef(
        file_path=fpath,
        stmt_start=stmt_start,
        stmt_end=stmt_end,
        type_start=type_start,
        type_end=type_end,
        hier_start=hier_start,
        hier_end=hier_end,
        hier_index=hier_index,
        hier_count=hier_count,
        param_start=param_start,
        param_end=param_end,
        params_are_positional=params_are_positional,
        in_macro_expansion=False,
    )


def _extract_module_def(body: Any, sm: Any, base_dir: Path, mapper: _OffsetMapper) -> Optional[ModuleDefInfo]:
    mod_syn = getattr(body, "syntax", None)
    if mod_syn is None or type(mod_syn).__name__ != "ModuleDeclarationSyntax":
        return None
    hdr = mod_syn.header
    fpath = _resolve_sm_file(sm, mod_syn.sourceRange.start, base_dir)
    ports_syn = getattr(hdr, "ports", None)
    is_ansi = ports_syn is None or type(ports_syn).__name__ == "AnsiPortListSyntax"
    ports, _ = _extract_ports(body)
    params = _extract_parameters(body)

    endmodule_name_start = None
    endmodule_name_end = None
    blk_name = getattr(mod_syn, "blockName", None)
    if blk_name is not None and getattr(blk_name, "name", None) is not None:
        endmodule_name_start = mapper.to_char(fpath, int(blk_name.name.range.start.offset))
        endmodule_name_end = mapper.to_char(fpath, int(blk_name.name.range.end.offset))

    has_param_port_list = getattr(hdr, "parameters", None) is not None
    imports = list(getattr(hdr, "imports", []))
    if imports:
        param_insert_offset = mapper.to_char(fpath, int(imports[-1].sourceRange.end.offset))
    else:
        param_insert_offset = mapper.to_char(fpath, int(hdr.name.range.end.offset))

    body_param_decls: List[str] = []
    body_port_decls: List[str] = []
    if fpath:
        src_text = mapper.text(fpath)
        collect_body_params = (not has_param_port_list) or (not is_ansi)
        for mem in getattr(mod_syn, "members", []):
            mtype = type(mem).__name__
            if collect_body_params and mtype == "ParameterDeclarationStatementSyntax":
                ms = mapper.to_char(fpath, int(mem.sourceRange.start.offset))
                me = mapper.to_char(fpath, int(mem.sourceRange.end.offset))
                stmt = src_text[ms:me].strip()
                if stmt.startswith(("parameter", "localparam")):
                    body_param_decls.append(stmt)
            elif not is_ansi and mtype == "PortDeclarationSyntax":
                ms = mapper.to_char(fpath, int(mem.sourceRange.start.offset))
                me = mapper.to_char(fpath, int(mem.sourceRange.end.offset))
                stmt = src_text[ms:me].strip()
                if stmt:
                    body_port_decls.append(stmt)

    return ModuleDefInfo(
        name=body.name,
        file_path=fpath,
        byte_start=mapper.to_char(fpath, int(mod_syn.sourceRange.start.offset)),
        byte_end=mapper.to_char(fpath, int(mod_syn.sourceRange.end.offset)),
        header_start=mapper.to_char(fpath, int(hdr.sourceRange.start.offset)),
        header_end=mapper.to_char(fpath, int(hdr.sourceRange.end.offset)),
        name_start=mapper.to_char(fpath, int(hdr.name.range.start.offset)),
        name_end=mapper.to_char(fpath, int(hdr.name.range.end.offset)),
        is_ansi=is_ansi,
        leading_directives=[],
        shared_file=False,
        sibling_modules=[],
        parameters=params,
        ports=ports,
        endmodule_name_start=endmodule_name_start,
        endmodule_name_end=endmodule_name_end,
        has_param_port_list=has_param_port_list,
        param_insert_offset=param_insert_offset,
        body_param_decls=body_param_decls,
        body_port_decls=body_port_decls,
        file_has_package=False,
    )


def _format_diagnostics(comp: Any, sm: Any, pyslang: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    engine = pyslang.DiagnosticEngine(sm)
    all_diags: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    for diag in comp.getAllDiagnostics():
        sev = engine.getSeverity(diag.code, diag.location)
        sev_name = _direction_str(sev)
        if sev_name == "Ignored":
            continue
        loc = diag.location
        fname = sm.getFileName(loc) if loc else ""
        line = int(sm.getLineNumber(loc)) if loc and fname else 0
        msg = engine.formatMessage(diag)
        entry = {
            "severity": sev_name,
            "file": fname,
            "line": line,
            "message": msg,
        }
        all_diags.append(entry)
        if sev in (pyslang.DiagnosticSeverity.Error, pyslang.DiagnosticSeverity.Fatal):
            errors.append(entry)
    return all_diags, errors


def analyze_plan(
    plan: FilelistPlan,
    top_module: Optional[str] = None,
    *,
    lenient_elab: bool = False,
    max_depth: Optional[int] = None,
) -> DesignAnalysis:
    """Elaborate a resolved FilelistPlan via pyslang and extract hierarchy metadata."""
    pyslang = _import_pyslang()
    base_dir = Path(plan.project_root).resolve()

    jobs = max(1, min(16, os.cpu_count() or 4))
    args: List[str] = ["slang", "-j", str(jobs)]
    if lenient_elab:
        args.extend(
            [
                "--ignore-unknown-modules",
                "--allow-use-before-declare",
                "--allow-dup-initial-drivers",
                "--allow-hierarchical-const",
            ]
        )
    for inc in plan.incdirs:
        args.extend(["-I", inc])
    for name, val in plan.defines:
        args.extend(["-D", f"{name}={val}" if val is not None else name])
    for pname, pval in plan.param_overrides:
        args.extend(["-G", f"{pname}={pval}"])
    for ld in plan.libdirs:
        args.extend(["-y", ld])
    for lf in plan.libfiles:
        args.extend(["-v", lf])
    if plan.libext:
        for ext in plan.libext:
            args.extend(["--libext", ext])
    elif lenient_elab and plan.libdirs:
        for ext in (".v", ".sv", ".gv"):
            args.extend(["--libext", ext])
    if top_module:
        args.extend(["--top", top_module])
    args.extend(plan.source_files)

    cmd_str = " ".join(shlex.quote(a) for a in args)
    drv = pyslang.Driver()
    drv.addStandardArgs()
    if not drv.parseCommandLine(cmd_str, pyslang.CommandLineOptions()):
        raise AnalysisError(f"pyslang failed to parse arguments for {plan.filelist_path}")
    if not drv.processOptions():
        raise AnalysisError(f"pyslang failed to process options for {plan.filelist_path}")
    if not drv.parseAllSources():
        raise AnalysisError(f"pyslang failed to parse source files from {plan.filelist_path}")

    comp = drv.createCompilation()
    sm = drv.sourceManager
    all_diags: List[Dict[str, Any]] = []
    if not lenient_elab:
        all_diags, error_diags = _format_diagnostics(comp, sm, pyslang)
        if error_diags:
            first = error_diags[0]
            summary = f"{first['file']}:{first['line']}: {first['message']}" if first["file"] else first["message"]
            raise AnalysisError(
                f"SystemVerilog elaboration failed ({len(error_diags)} error(s)): {summary}",
                diagnostics=all_diags,
            )

    root_sym = comp.getRoot()
    top_instances = list(root_sym.topInstances)
    if not top_instances:
        raise AnalysisError(
            f"No top-level module found in {plan.filelist_path}",
            diagnostics=all_diags,
        )
    if top_module is None and len(top_instances) > 1:
        candidates = sorted({inst.body.name for inst in top_instances})
        raise AnalysisError(
            f"Multiple top-level modules found ({', '.join(candidates)}); please specify top_module.",
            diagnostics=all_diags,
            candidates=candidates,
        )

    selected_top = None
    if top_module:
        for inst in top_instances:
            if inst.body.name == top_module or inst.name == top_module:
                selected_top = inst
                break
        if selected_top is None:
            candidates = sorted({inst.body.name for inst in top_instances})
            raise AnalysisError(
                f"Requested top_module '{top_module}' not found. Candidates: {', '.join(candidates)}",
                diagnostics=all_diags,
                candidates=candidates,
            )
    else:
        selected_top = top_instances[0]

    instances_by_path: Dict[str, InstanceNode] = {}
    module_defs: Dict[str, ModuleDefInfo] = {}
    blackbox_modules: set = set()
    mapper = _OffsetMapper()

    def _scope_has_instances(scope: Any) -> bool:
        for mem in scope:
            k = str(mem.kind)
            if k in ("SymbolKind.Instance", "SymbolKind.InstanceArray", "SymbolKind.UninstantiatedDef"):
                return True
            if k == "SymbolKind.GenerateBlock" and not getattr(mem, "isUninstantiated", False):
                if _scope_has_instances(mem):
                    return True
            if k == "SymbolKind.GenerateBlockArray":
                for entry in mem.entries:
                    if _scope_has_instances(entry):
                        return True
        return False

    def _walk_scope(
        scope: Any,
        prefix: str,
        parent_inst_path: str,
        parent_def_file: str,
        depth: int,
        gen_frames: List[GenFrame],
        in_inst_array: bool,
    ) -> List[InstanceNode]:
        children: List[InstanceNode] = []
        for member in scope:
            kind = str(member.kind)
            if kind == "SymbolKind.Instance":
                child_node = _build_instance(
                    member,
                    prefix=prefix,
                    parent_inst_path=parent_inst_path,
                    parent_def_file=parent_def_file,
                    depth=depth,
                    gen_frames=gen_frames,
                    in_inst_array=in_inst_array,
                )
                children.append(child_node)
            elif kind == "SymbolKind.InstanceArray":
                arr_name = getattr(member, "arrayName", "") or member.name
                for elem_idx, elem in enumerate(member.elements):
                    ekind = str(elem.kind)
                    if ekind == "SymbolKind.Instance":
                        aname = getattr(elem, "arrayName", "") or arr_name
                        apath = getattr(elem, "arrayPath", "") or f"[{elem_idx}]"
                        elem_name = f"{aname}{apath}"
                        elem_node = _build_instance(
                            elem,
                            prefix=prefix,
                            parent_inst_path=parent_inst_path,
                            parent_def_file=parent_def_file,
                            depth=depth,
                            gen_frames=gen_frames,
                            in_inst_array=True,
                            override_name=elem_name,
                        )
                        children.append(elem_node)
                    else:
                        children.extend(
                            _walk_scope(
                                elem,
                                prefix=prefix,
                                parent_inst_path=parent_inst_path,
                                parent_def_file=parent_def_file,
                                depth=depth,
                                gen_frames=gen_frames,
                                in_inst_array=True,
                            )
                        )
            elif kind == "SymbolKind.GenerateBlockArray":
                syn = getattr(member, "syntax", None)
                genvar_tok = getattr(syn, "identifier", None)
                genvar_name = genvar_tok.valueText.strip() if genvar_tok is not None else "i"
                for entry in member.entries:
                    idx_val = int(entry.arrayIndex)
                    sub_prefix = f"{prefix}.{member.name}[{idx_val}]"
                    next_frames = gen_frames + [
                        GenFrame(
                            block_name=member.name,
                            genvar_name=genvar_name,
                            index_value=idx_val,
                        )
                    ]
                    children.extend(
                        _walk_scope(
                            entry,
                            prefix=sub_prefix,
                            parent_inst_path=parent_inst_path,
                            parent_def_file=parent_def_file,
                            depth=depth,
                            gen_frames=next_frames,
                            in_inst_array=in_inst_array,
                        )
                    )
            elif kind == "SymbolKind.UninstantiatedDef":
                bb_inst = getattr(member, "name", "") or "u_blackbox"
                bb_mod = getattr(member, "definitionName", "") or bb_inst
                bb_path = f"{prefix}.{bb_inst}" if prefix else bb_inst
                blackbox_modules.add(bb_mod)
                iloc = getattr(member, "location", None)
                inst_file = _resolve_sm_file(sm, iloc, base_dir) if iloc else None
                inst_line = int(sm.getLineNumber(iloc)) if iloc and inst_file else 0
                bb_node = InstanceNode(
                    path=bb_path,
                    instance_name=bb_inst,
                    module_name=bb_mod,
                    parent_path=parent_inst_path,
                    depth=depth,
                    is_leaf=True,
                    is_blackbox=True,
                    def_file="",
                    def_line=0,
                    inst_file=inst_file,
                    inst_line=inst_line,
                    parameters=[],
                    ports=[],
                    gen_frames=list(gen_frames),
                    inst_ref=None,
                    unsupported_reasons=["BLACKBOX_MODULE"],
                    children=[],
                )
                instances_by_path[bb_path] = bb_node
                children.append(bb_node)
            elif kind == "SymbolKind.GenerateBlock":
                if getattr(member, "isUninstantiated", False):
                    continue
                sub_prefix = f"{prefix}.{member.name}" if member.name else prefix
                children.extend(
                    _walk_scope(
                        member,
                        prefix=sub_prefix,
                        parent_inst_path=parent_inst_path,
                        parent_def_file=parent_def_file,
                        depth=depth,
                        gen_frames=gen_frames,
                        in_inst_array=in_inst_array,
                    )
                )
        return children

    def _build_instance(
        sym: Any,
        prefix: str,
        parent_inst_path: Optional[str],
        parent_def_file: Optional[str],
        depth: int,
        gen_frames: List[GenFrame],
        in_inst_array: bool,
        override_name: Optional[str] = None,
    ) -> InstanceNode:
        is_escaped = False
        if override_name is not None:
            inst_name = override_name
        else:
            raw_tok = getattr(getattr(getattr(sym, "syntax", None), "decl", None), "name", None)
            raw_txt = str(getattr(raw_tok, "rawText", "") or "").strip()
            if raw_txt.startswith("\\"):
                is_escaped = True
                inst_name = raw_txt
            elif any(ch in sym.name for ch in (".", " ", "\t")):
                is_escaped = True
                inst_name = f"\\{sym.name}"
            else:
                inst_name = sym.name
        path = f"{prefix}.{inst_name}" if prefix else inst_name
        body = sym.body
        mod_name = body.name

        if mod_name not in module_defs:
            mdef = _extract_module_def(body, sm, base_dir, mapper)
            if mdef is not None:
                module_defs[mod_name] = mdef

        ports, unsupported = _extract_ports(body)
        params = _extract_parameters(body)
        inst_ref = _extract_inst_ref(sym, sm, base_dir, mapper) if parent_inst_path is not None else None

        if in_inst_array and "INSTANCE_ARRAY" not in unsupported:
            unsupported.append("INSTANCE_ARRAY")
        if inst_ref is not None and inst_ref.in_macro_expansion and "MACRO_INSTANTIATION" not in unsupported:
            unsupported.append("MACRO_INSTANTIATION")
        if (
            inst_ref is not None
            and not inst_ref.in_macro_expansion
            and parent_def_file
            and inst_ref.file_path
            and inst_ref.file_path != parent_def_file
            and "INCLUDED_INSTANTIATION" not in unsupported
        ):
            unsupported.append("INCLUDED_INSTANTIATION")

        def_loc = body.location
        def_file = _resolve_sm_file(sm, def_loc, base_dir)
        def_line = int(sm.getLineNumber(def_loc)) if def_loc and def_file else 0

        inst_file = None
        inst_line = None
        if parent_inst_path is not None:
            iloc = sym.location
            if iloc is not None:
                if hasattr(sm, "isMacroLoc") and sm.isMacroLoc(iloc) and hasattr(sm, "getFullyOriginalLoc"):
                    iloc = sm.getFullyOriginalLoc(iloc)
                inst_file = _resolve_sm_file(sm, iloc, base_dir)
                inst_line = int(sm.getLineNumber(iloc)) if inst_file else 0

        truncated = False
        if max_depth is not None and depth >= max_depth:
            truncated = _scope_has_instances(body)
            children = []
        else:
            children = _walk_scope(
                body,
                prefix=path,
                parent_inst_path=path,
                parent_def_file=def_file,
                depth=depth + 1,
                gen_frames=[],
                in_inst_array=False,
            )

        node = InstanceNode(
            path=path,
            instance_name=inst_name,
            module_name=mod_name,
            parent_path=parent_inst_path,
            depth=depth,
            is_leaf=(len(children) == 0 and not truncated),
            is_blackbox=False,
            has_truncated_children=truncated,
            canonical_id=path,
            is_escaped_name=is_escaped,
            def_file=def_file,
            def_line=def_line,
            inst_file=inst_file,
            inst_line=inst_line,
            parameters=params,
            ports=ports,
            gen_frames=list(gen_frames),
            inst_ref=inst_ref,
            unsupported_reasons=unsupported,
            children=children,
        )
        if path in instances_by_path:
            if "AMBIGUOUS_PATH_COLLISION" not in node.unsupported_reasons:
                node.unsupported_reasons.append("AMBIGUOUS_PATH_COLLISION")
            if "AMBIGUOUS_PATH_COLLISION" not in instances_by_path[path].unsupported_reasons:
                instances_by_path[path].unsupported_reasons.append("AMBIGUOUS_PATH_COLLISION")
        instances_by_path[path] = node
        return node

    root_node = _build_instance(
        selected_top,
        prefix="",
        parent_inst_path=None,
        parent_def_file=None,
        depth=0,
        gen_frames=[],
        in_inst_array=False,
    )

    # Compute shared_file / sibling_modules / file_has_package across ALL declarations
    mods_per_file: Dict[str, List[Tuple[str, int]]] = {}
    files_with_package: set = set()
    for tree in drv.syntaxTrees:
        root_syntax = tree.root
        members = getattr(root_syntax, "members", [])
        for mem in members:
            if type(mem).__name__ == "ModuleDeclarationSyntax":
                fpath = _resolve_sm_file(sm, mem.sourceRange.start, base_dir)
                kw = getattr(mem.header.moduleKeyword, "valueText", "").strip()
                if kw == "package":
                    files_with_package.add(fpath)
                    continue
                mname = mem.header.name.valueText.strip()
                mods_per_file.setdefault(fpath, []).append(
                    (mname, mapper.to_char(fpath, int(mem.sourceRange.start.offset)))
                )

    for mdef in module_defs.values():
        file_mods = mods_per_file.get(mdef.file_path, [])
        all_names = [n for n, _ in file_mods]
        if len(all_names) > 1:
            mdef.shared_file = True
            mdef.sibling_modules = [n for n in all_names if n != mdef.name]
        if mdef.file_path in files_with_package:
            mdef.file_has_package = True
        first_offset = min((off for _, off in file_mods), default=mdef.byte_start)
        mdef.leading_directives = _extract_leading_directives(mdef.file_path, first_offset)

    return DesignAnalysis(
        top_module=root_node.module_name,
        filelist=plan,
        root=root_node,
        instances_by_path=instances_by_path,
        module_defs=module_defs,
        diagnostics=all_diags,
        max_depth=max_depth,
        lenient_elab=lenient_elab,
        blackbox_modules=sorted(blackbox_modules),
    )


def analyze_project(
    project_root: Union[Path, str],
    filelist_path: Union[Path, str],
    top_module: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    *,
    ignore_missing: bool = False,
    exclude_patterns: Optional[Sequence[str]] = None,
    file_overrides: Optional[Dict[str, str]] = None,
    extra_defines: Optional[Sequence[str]] = None,
    undefines: Optional[Sequence[str]] = None,
    extra_libdirs: Optional[Sequence[str]] = None,
    extra_libfiles: Optional[Sequence[str]] = None,
    lenient_elab: bool = False,
    max_depth: Optional[int] = None,
) -> DesignAnalysis:
    """Parse filelist and elaborate project with pyslang."""
    plan = parse_filelist(
        filelist_path=filelist_path,
        project_root=project_root,
        env=env,
        ignore_missing=ignore_missing,
        exclude_patterns=exclude_patterns,
        file_overrides=file_overrides,
        extra_defines=extra_defines,
        undefines=undefines,
        extra_libdirs=extra_libdirs,
        extra_libfiles=extra_libfiles,
    )
    return analyze_plan(plan, top_module=top_module, lenient_elab=lenient_elab, max_depth=max_depth)
