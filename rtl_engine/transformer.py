"""Bottom-up path-specialized AST transformer and isolated workspace materializer."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union

import pyslang

from .constraints import materialize_constraints
from .dummy_gen import (
    compute_tie_off_fingerprint,
    dummy_module_name,
    generate_dispatch_wrapper,
    generate_dummy_module,
    resolve_port_tie_offs,
)
from .filelist import compute_filelist_fingerprint, parse_filelist, write_relocated_filelist
from .models import (
    DesignAnalysis,
    GenFrame,
    InstanceNode,
    ModuleDefInfo,
    TransformConfig,
    TransformResult,
    ValidationError,
)
from .validator import validate_config

TZ_BJ = timezone(timedelta(hours=8))


def _split_top_level_commas(text: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    in_str = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '"' and (i == 0 or text[i - 1] != "\\"):
            in_str = not in_str
            buf.append(ch)
        elif not in_str:
            if ch in "([{":
                depth += 1
                buf.append(ch)
            elif ch in ")]}":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _build_genvar_selector_expr(
    iter_entries: Sequence[Tuple[Tuple[Tuple[str, int], ...], int]],
) -> str:
    """Build a constant SV ternary expression mapping genvar values to variant index."""
    # Default fallback is variant 0; emit explicit branches for non-zero indices
    non_zero = [(frames, idx) for frames, idx in iter_entries if idx != 0]
    if not non_zero:
        return "0"
    expr = "0"
    for frames, idx in reversed(non_zero):
        conds = [f"({gvar} == {val})" for gvar, val in frames]
        cond = " && ".join(conds) if len(conds) > 1 else conds[0]
        expr = f"({cond} ? {idx} : {expr})"
    return expr


def _build_param_override_with_sel(
    orig_param_slice: Optional[str],
    sel_expr: str,
    params_are_positional: bool,
    child_mod_def: ModuleDefInfo,
) -> str:
    """Return `#(...)` parameter assignment string injecting `.FPGA_SEL(<sel_expr>)`."""
    if not orig_param_slice:
        return f"#(.FPGA_SEL({sel_expr}))"

    open_idx = orig_param_slice.find("(")
    close_idx = orig_param_slice.rfind(")")
    if open_idx == -1 or close_idx == -1 or close_idx <= open_idx:
        return f"#(.FPGA_SEL({sel_expr}))"

    inner = orig_param_slice[open_idx + 1 : close_idx].strip()
    if not inner:
        return f"#(.FPGA_SEL({sel_expr}))"

    if not params_are_positional:
        return f"#(.FPGA_SEL({sel_expr}), {inner})"

    # Convert positional overrides to named overrides using child module parameter order
    args = _split_top_level_commas(inner)
    named_parts = [f".FPGA_SEL({sel_expr})"]
    for idx, arg in enumerate(args):
        if idx < len(child_mod_def.parameters):
            pname = child_mod_def.parameters[idx].name
            named_parts.append(f".{pname}({arg})")
        else:
            named_parts.append(arg)
    return "#(" + ", ".join(named_parts) + ")"


def _apply_edits(text: str, edits: List[Tuple[int, int, str]]) -> str:
    """Apply non-overlapping (start, end, replacement) edits in reverse offset order."""
    ordered = sorted(edits, key=lambda e: (e[0], e[1]), reverse=True)
    out = text
    last_start = len(text) + 1
    for start, end, repl in ordered:
        if end > last_start:
            raise ValueError(f"Overlapping AST edit detected: ({start}, {end}) vs {last_start}")
        out = out[:start] + repl + out[end:]
        last_start = start
    return out


def _is_binary_file(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return b"\x00" in f.read(512)
    except OSError:
        return False


def _collect_unreachable_sources_full_depth(
    ws: Path,
    rtl_f: Path,
    top_module: str,
    analysis: DesignAnalysis,
) -> Optional[List[str]]:
    """Elaborate generated rtl.f at full depth via pyslang and return source files safe to drop."""
    try:
        plan = parse_filelist(rtl_f, ws, ignore_missing=True)
        driver = pyslang.Driver()
        driver.addStandardArgs()
        jobs = max(1, min(16, os.cpu_count() or 1))
        args: List[str] = ["pyslang", "-j", str(jobs), "--top", top_module]
        if analysis.lenient_elab:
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
            args.extend(["-D", name if val is None else f"{name}={val}"])
        for pname, pval in plan.param_overrides:
            args.extend(["-G", f"{pname}={pval}"])
        for ld in plan.libdirs:
            args.extend(["-y", ld])
        for lf in plan.libfiles:
            args.extend(["-v", lf])
        for src in plan.source_files:
            args.append(src)
        cmd_str = " ".join('"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"' for a in args)
        if not driver.parseCommandLine(cmd_str):
            return None
        if not driver.processOptions():
            return None
        if not driver.parseAllSources():
            return None
        comp = driver.createCompilation()
        root = comp.getRoot()
        top_insts = list(root.topInstances)
        if not top_insts:
            return None
        sm = driver.sourceManager

        # 1. Collect every file defining an actually instantiated module across ALL depths
        reachable_files: Set[str] = set()

        def _walk(scope: Any) -> None:
            for member in scope:
                kind = member.kind
                if kind == pyslang.SymbolKind.Instance:
                    loc = member.body.location
                    if loc:
                        fn = sm.getFileName(loc)
                        if fn:
                            reachable_files.add(str(Path(fn).resolve()))
                    _walk(member.body)
                elif kind == pyslang.SymbolKind.InstanceArray:
                    for elem in getattr(member, "elements", []) or []:
                        if elem.kind == pyslang.SymbolKind.Instance:
                            loc = elem.body.location
                            if loc:
                                fn = sm.getFileName(loc)
                                if fn:
                                    reachable_files.add(str(Path(fn).resolve()))
                            _walk(elem.body)
                        else:
                            _walk(elem)
                elif kind in (pyslang.SymbolKind.GenerateBlock, pyslang.SymbolKind.GenerateBlockArray):
                    _walk(member)

        top_sym = top_insts[0]
        top_fn = sm.getFileName(top_sym.body.location)
        if top_fn:
            reachable_files.add(str(Path(top_fn).resolve()))
        _walk(top_sym.body)

        # 2. Identify files that define modules vs packages/interfaces vs pure macro/header files
        files_with_modules: Set[str] = set()
        files_with_pkg_or_iface: Set[str] = set()
        for tree in driver.syntaxTrees:
            tree_root = tree.root
            if tree_root.kind != pyslang.SyntaxKind.CompilationUnit:
                continue
            for member in tree_root.members:
                mk = member.kind
                loc = member.sourceRange.start
                fn = sm.getFileName(loc) if loc else ""
                if not fn:
                    continue
                rfn = str(Path(fn).resolve())
                if mk == pyslang.SyntaxKind.ModuleDeclaration:
                    files_with_modules.add(rfn)
                elif mk in (
                    pyslang.SyntaxKind.PackageDeclaration,
                    pyslang.SyntaxKind.InterfaceDeclaration,
                    pyslang.SyntaxKind.ProgramDeclaration,
                ):
                    files_with_pkg_or_iface.add(rfn)

        # Also protect any file already marked as having packages in original analysis
        for md in analysis.module_defs.values():
            if md.file_has_package:
                files_with_pkg_or_iface.add(str(Path(md.file_path).resolve()))

        ws_prefix = str(ws.resolve()) + os.sep
        drop_list: List[str] = []
        for orig_src in analysis.filelist.source_files:
            rsrc = str(Path(orig_src).resolve())
            if rsrc.startswith(ws_prefix):
                continue
            if rsrc in reachable_files:
                continue
            if rsrc in files_with_pkg_or_iface:
                continue
            # Drop if it defines uninstantiated modules OR is an unreferenced binary/encrypted file
            if rsrc in files_with_modules or _is_binary_file(Path(rsrc)):
                drop_list.append(orig_src)
        return drop_list
    except Exception:
        return None


def transform_design(
    analysis: DesignAnalysis,
    config: TransformConfig,
    workspace_dir: Union[Path, str],
    run_id: Optional[str] = None,
    post_checker: Optional[Callable[[DesignAnalysis, TransformResult], Dict[str, Any]]] = None,
    constraints_config: Optional[Dict[str, Any]] = None,
    phd_data: Optional[Dict[str, Any]] = None,
    prune_unused_sources: bool = False,
) -> TransformResult:
    """Transform an elaborated DesignAnalysis into an isolated workspace per Keep/Dummy config."""
    validation = validate_config(analysis, config)
    if not validation.valid:
        summary = "; ".join(f"[{e.code}] {e.message}" for e in validation.errors[:3])
        raise ValidationError(f"Keep/Dummy validation failed: {summary}", validation=validation)

    rid = run_id or f"run_{datetime.now(TZ_BJ).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    ws = Path(workspace_dir).resolve()
    effective_dummy_set = set(validation.effective_dummy)

    # Registries populated during bottom-up resolution
    # dummy_specs: dummy_mod_name -> (orig_mod_name, tie_offs)
    dummy_specs: Dict[str, Tuple[str, Dict[str, str]]] = {}
    # wrapper_specs: (orig_mod_name, tuple(variant_modules)) -> wrapper_name
    wrapper_specs: Dict[Tuple[str, Tuple[str, ...]], str] = {}
    wrapper_by_name: Dict[str, Tuple[str, Tuple[str, ...]]] = {}
    # clone_specs: variant_key -> clone_mod_name
    clone_specs: Dict[Any, str] = {}
    clone_counter: Dict[str, int] = {}
    # module_rewrite_plans: target_mod_name -> (orig_mod_def, is_top, rewrite_groups)
    module_rewrite_plans: Dict[str, Tuple[ModuleDefInfo, bool, Dict[Tuple[int, int], List[Tuple[InstanceNode, str]]]]] = {}
    # per-instance provenance for manifest
    instance_mapping: Dict[str, Dict[str, Any]] = {}

    def _get_or_create_wrapper(orig_mod: str, variants: Tuple[str, ...]) -> str:
        key = (orig_mod, variants)
        if key not in wrapper_specs:
            idx = sum(1 for (m, _) in wrapper_specs if m == orig_mod) + 1
            wname = f"__fpga_sel_{orig_mod}_{idx}"
            wrapper_specs[key] = wname
            wrapper_by_name[wname] = key
        return wrapper_specs[key]

    def _mark_subtree_subsumed(node: InstanceNode, dummy_ancestor: str) -> None:
        for ch in node.children:
            instance_mapping[ch.path] = {
                "action": "subsumed_by_dummy",
                "dummy_ancestor": dummy_ancestor,
                "original_module": ch.module_name,
                "effective_module": None,
            }
            _mark_subtree_subsumed(ch, dummy_ancestor)

    def _resolve_node(node: InstanceNode) -> str:
        # 1. Direct DUMMY boundary
        if node.path in effective_dummy_set:
            mdef = analysis.module_defs[node.module_name]
            tie_offs, is_def = resolve_port_tie_offs(node.path, mdef.ports, config.tie_off_rules)
            dname = dummy_module_name(node.module_name, tie_offs, is_def)
            if dname not in dummy_specs:
                dummy_specs[dname] = (node.module_name, tie_offs)
            instance_mapping[node.path] = {
                "action": "dummy",
                "original_module": node.module_name,
                "effective_module": dname,
                "tie_off_fingerprint": compute_tie_off_fingerprint(tie_offs),
            }
            _mark_subtree_subsumed(node, node.path)
            return dname

        # 2. Leaf KEEP
        if not node.children:
            instance_mapping[node.path] = {
                "action": "keep",
                "original_module": node.module_name,
                "effective_module": node.module_name,
            }
            return node.module_name

        # 3. Internal KEEP node: resolve all children first
        child_results: List[Tuple[InstanceNode, str]] = []
        any_child_changed = False
        for ch in node.children:
            ch_eff = _resolve_node(ch)
            child_results.append((ch, ch_eff))
            if ch_eff != ch.module_name:
                any_child_changed = True

        if not any_child_changed:
            instance_mapping[node.path] = {
                "action": "keep",
                "original_module": node.module_name,
                "effective_module": node.module_name,
            }
            return node.module_name

        # Group children by parent statement byte span (stmt_start, stmt_end)
        stmt_groups: Dict[Tuple[int, int], List[Tuple[InstanceNode, str]]] = {}
        key_items: List[Any] = []
        for ch, ch_eff in child_results:
            if ch.inst_ref is None:
                continue
            span = (ch.inst_ref.stmt_start, ch.inst_ref.stmt_end)
            stmt_groups.setdefault(span, []).append((ch, ch_eff))
            gen_key = tuple((g.block_name, g.genvar_name, g.index_value) for g in ch.gen_frames)
            key_items.append((span, ch.inst_ref.hier_index, gen_key, ch_eff))

        is_top = node.parent_path is None
        mdef = analysis.module_defs[node.module_name]
        if is_top:
            target_mod = node.module_name
        else:
            vkey = (node.module_name, tuple(sorted(key_items)))
            if vkey not in clone_specs:
                clone_counter[node.module_name] = clone_counter.get(node.module_name, 0) + 1
                clone_specs[vkey] = f"{node.module_name}__fpga_v{clone_counter[node.module_name]}"
            target_mod = clone_specs[vkey]

        if target_mod not in module_rewrite_plans:
            module_rewrite_plans[target_mod] = (mdef, is_top, stmt_groups)

        instance_mapping[node.path] = {
            "action": "keep_specialized" if not is_top else "top_specialized",
            "original_module": node.module_name,
            "effective_module": target_mod,
        }
        return target_mod

    _resolve_node(analysis.root)

    # Materialize workspace directory structure
    ws.mkdir(parents=True, exist_ok=True)
    dummy_dir = ws / "rtl_gen" / "dummy"
    wrap_dir = ws / "rtl_gen" / "wrappers"
    mod_dir = ws / "rtl_gen" / "modified"
    generated_files: List[str] = []
    extra_before_top: List[Path] = []
    file_replacements: Dict[str, str] = {}

    # 1. Write Dummy Wrappers
    if dummy_specs:
        dummy_dir.mkdir(parents=True, exist_ok=True)
        for dname in sorted(dummy_specs.keys()):
            orig_mod, tie_offs = dummy_specs[dname]
            mdef = analysis.module_defs[orig_mod]
            code = generate_dummy_module(mdef, dname, tie_offs)
            out_file = dummy_dir / f"{dname}.sv"
            out_file.write_text(code, encoding="utf-8")
            extra_before_top.append(out_file)
            generated_files.append(str(out_file))

    # 2. Prepare rewritten parent / top modules (may register dispatch wrappers on demand)
    rendered_modified: List[Tuple[str, bool, Path, str]] = []
    file_text_cache: Dict[str, str] = {}

    def _read_src(fpath: str) -> str:
        if fpath not in file_text_cache:
            file_text_cache[fpath] = Path(fpath).read_text(encoding="utf-8", errors="replace")
        return file_text_cache[fpath]

    for target_mod, (mdef, is_top, stmt_groups) in module_rewrite_plans.items():
        full_src = _read_src(mdef.file_path)
        base_offset = 0 if is_top else mdef.byte_start
        region_text = full_src if is_top else full_src[mdef.byte_start : mdef.byte_end]
        edits: List[Tuple[int, int, str]] = []

        if not is_top:
            edits.append(
                (
                    mdef.name_start - base_offset,
                    mdef.name_end - base_offset,
                    target_mod,
                )
            )
            if mdef.endmodule_name_start is not None and mdef.endmodule_name_end is not None:
                edits.append(
                    (
                        mdef.endmodule_name_start - base_offset,
                        mdef.endmodule_name_end - base_offset,
                        target_mod,
                    )
                )

        for (stmt_start, stmt_end), entries in sorted(stmt_groups.items()):
            # Check if any entry in this statement actually changed
            if not any(ch_eff != ch.module_name for ch, ch_eff in entries):
                continue

            sample_ref = entries[0][0].inst_ref
            assert sample_ref is not None
            has_gen_for = any(len(ch.gen_frames) > 0 for ch, _ in entries)

            if has_gen_for:
                # Partition entries by hier_index to support comma-separated instances inside generate-for
                by_hier: Dict[int, List[Tuple[InstanceNode, str]]] = {}
                for item in entries:
                    ref = item[0].inst_ref
                    assert ref is not None
                    by_hier.setdefault(ref.hier_index, []).append(item)

                orig_param_slice = (
                    full_src[sample_ref.param_start : sample_ref.param_end]
                    if sample_ref.param_start is not None and sample_ref.param_end is not None
                    else None
                )
                param_part = f" {orig_param_slice}" if orig_param_slice else ""

                def _render_gen_slot(slot_entries: List[Tuple[InstanceNode, str]]) -> str:
                    slot_ref = slot_entries[0][0].inst_ref
                    assert slot_ref is not None
                    orig_child_mod = slot_entries[0][0].module_name
                    hier_slice = full_src[slot_ref.hier_start : slot_ref.hier_end]
                    distinct_targets: List[str] = []
                    if any(eff == orig_child_mod for _, eff in slot_entries):
                        distinct_targets.append(orig_child_mod)
                    for _, eff in slot_entries:
                        if eff not in distinct_targets:
                            distinct_targets.append(eff)

                    if len(distinct_targets) == 1:
                        only_target = distinct_targets[0]
                        if only_target == orig_child_mod:
                            return f"{orig_child_mod}{param_part} {hier_slice};"
                        return (
                            f"/* [FPGA Center] Generate replace {orig_child_mod} -> {only_target} */ "
                            f"{only_target}{param_part} {hier_slice};"
                        )

                    variants_tuple = tuple(distinct_targets)
                    for ch, _ in slot_entries:
                        gnames = [g.genvar_name for g in ch.gen_frames]
                        if len(set(gnames)) < len(gnames):
                            raise ValidationError(
                                f"Shadowed nested genvar name(s) {gnames} on '{ch.path}' cannot be disambiguated "
                                "in generate dispatch expression."
                            )
                    wname = _get_or_create_wrapper(orig_child_mod, variants_tuple)
                    variant_idx_map = {m: i for i, m in enumerate(distinct_targets)}
                    iter_entries: List[Tuple[Tuple[Tuple[str, int], ...], int]] = []
                    for ch, ch_eff in slot_entries:
                        frames_key = tuple((g.genvar_name, g.index_value) for g in ch.gen_frames)
                        iter_entries.append((frames_key, variant_idx_map[ch_eff]))
                    sel_expr = _build_genvar_selector_expr(iter_entries)
                    child_mdef = analysis.module_defs[orig_child_mod]
                    new_param_str = _build_param_override_with_sel(
                        orig_param_slice=orig_param_slice,
                        sel_expr=sel_expr,
                        params_are_positional=slot_ref.params_are_positional,
                        child_mod_def=child_mdef,
                    )
                    comment = f"/* [FPGA Center] Generate dispatch for {orig_child_mod} */ "
                    return f"{comment}{wname} {new_param_str} {hier_slice};"

                if len(by_hier) == 1:
                    only_slot = next(iter(by_hier.values()))
                    edits.append((stmt_start - base_offset, stmt_end - base_offset, _render_gen_slot(only_slot)))
                else:
                    stmt_lines = [_render_gen_slot(by_hier[idx]) for idx in sorted(by_hier.keys())]
                    edits.append((stmt_start - base_offset, stmt_end - base_offset, "\n    ".join(stmt_lines)))
            else:
                if sample_ref.hier_count == 1:
                    ch, ch_eff = entries[0]
                    comment = f"/* [FPGA Center] {ch.path}: {ch.module_name} -> {ch_eff} */ "
                    edits.append(
                        (
                            sample_ref.type_start - base_offset,
                            sample_ref.type_end - base_offset,
                            comment + ch_eff,
                        )
                    )
                else:
                    # Multi-instance comma-separated statement: split into individual statements
                    orig_param_slice = (
                        full_src[sample_ref.param_start : sample_ref.param_end]
                        if sample_ref.param_start is not None and sample_ref.param_end is not None
                        else ""
                    )
                    param_part = f" {orig_param_slice}" if orig_param_slice else ""
                    ordered_entries = sorted(entries, key=lambda item: item[0].inst_ref.hier_index)  # type: ignore
                    stmt_lines: List[str] = []
                    for ch, ch_eff in ordered_entries:
                        ref = ch.inst_ref
                        assert ref is not None
                        hier_slice = full_src[ref.hier_start : ref.hier_end]
                        if ch_eff != ch.module_name:
                            stmt_lines.append(
                                f"/* [FPGA Center] {ch.path}: {ch.module_name} -> {ch_eff} */ "
                                f"{ch_eff}{param_part} {hier_slice};"
                            )
                        else:
                            stmt_lines.append(f"{ch.module_name}{param_part} {hier_slice};")
                    edits.append(
                        (
                            stmt_start - base_offset,
                            stmt_end - base_offset,
                            "\n    ".join(stmt_lines),
                        )
                    )

        rewritten = _apply_edits(region_text, edits)
        if not is_top:
            header_lines = [
                f"// Auto-generated by FPGA Center Specialized Clone (from module '{mdef.name}')",
            ]
            header_lines.extend(mdef.leading_directives)
            rewritten = "\n".join(header_lines) + "\n" + rewritten + "\n"
        else:
            rewritten = f"// Auto-generated by FPGA Center Modified Top ('{mdef.name}')\n" + rewritten

        out_path = mod_dir / f"{target_mod}.sv"
        rendered_modified.append((target_mod, is_top, out_path, rewritten))

    # 3. Write Dispatch Wrappers (must precede modified parents/top in rtl.f)
    if wrapper_by_name:
        wrap_dir.mkdir(parents=True, exist_ok=True)
        for wname in sorted(wrapper_by_name.keys()):
            orig_mod, variants = wrapper_by_name[wname]
            mdef = analysis.module_defs[orig_mod]
            wcode = generate_dispatch_wrapper(mdef, wname, variants)
            wfile = wrap_dir / f"{wname}.sv"
            wfile.write_text(wcode, encoding="utf-8")
            extra_before_top.append(wfile)
            generated_files.append(str(wfile))

    # 4. Write Modified Clones & Modified Top
    top_mdef = analysis.module_defs[analysis.top_module]
    if rendered_modified:
        mod_dir.mkdir(parents=True, exist_ok=True)
        for target_mod, is_top, out_path, content in rendered_modified:
            out_path.write_text(content, encoding="utf-8")
            generated_files.append(str(out_path))
            if is_top:
                file_replacements[top_mdef.file_path] = str(out_path)
            else:
                extra_before_top.append(out_path)

    # R07: preserve original source directories in +incdir+ so relative `include works from rtl_gen/*
    extra_incdirs: List[str] = []
    seen_einc: Set[str] = set()
    for orig_mod_name in list(dummy_specs.values()):
        md = analysis.module_defs.get(orig_mod_name[0])
        if md and md.file_path:
            pdir = str(Path(md.file_path).resolve().parent)
            if pdir not in seen_einc:
                seen_einc.add(pdir)
                extra_incdirs.append(pdir)
    for orig_mod_name, _ in wrapper_by_name.values():
        md = analysis.module_defs.get(orig_mod_name)
        if md and md.file_path:
            pdir = str(Path(md.file_path).resolve().parent)
            if pdir not in seen_einc:
                seen_einc.add(pdir)
                extra_incdirs.append(pdir)
    for mdef_m, _, _ in module_rewrite_plans.values():
        if mdef_m.file_path:
            pdir = str(Path(mdef_m.file_path).resolve().parent)
            if pdir not in seen_einc:
                seen_einc.add(pdir)
                extra_incdirs.append(pdir)

    # 5. Optional dead-source pruning for dummied-out subtrees & write relocated rtl.f
    rtl_f = write_relocated_filelist(
        ws / "rtl.f",
        analysis.filelist,
        extra_before_top=extra_before_top,
        file_replacements=file_replacements,
        top_source_file=top_mdef.file_path,
        insert_extras_after_top=top_mdef.file_has_package,
        extra_incdirs=extra_incdirs,
    )

    pruned_source_files: List[str] = []
    if prune_unused_sources and config.dummy:
        # Full-depth reachability pruning on the un-pruned rtl.f avoids falsely dropping
        # shared leaf cells (e.g. synchronizers / clock gates) used deeper than max_depth.
        deep_drops = _collect_unreachable_sources_full_depth(ws, rtl_f, analysis.top_module, analysis)
        if deep_drops is not None:
            pruned_source_files = sorted(deep_drops)
        else:
            kept_files: Set[str] = set()
            dummied_files: Set[str] = set()
            for path, node in analysis.instances_by_path.items():
                if not node.def_file:
                    continue
                act = instance_mapping.get(path, {}).get("action", "keep")
                if act in ("dummy", "subsumed_by_dummy"):
                    dummied_files.add(node.def_file)
                else:
                    kept_files.add(node.def_file)
            for df in sorted(dummied_files - kept_files):
                mdefs_in_f = [md for md in analysis.module_defs.values() if md.file_path == df]
                if any(md.shared_file or md.file_has_package for md in mdefs_in_f):
                    continue
                pruned_source_files.append(df)

        if pruned_source_files:
            rtl_f = write_relocated_filelist(
                ws / "rtl.f",
                analysis.filelist,
                extra_before_top=extra_before_top,
                file_replacements=file_replacements,
                top_source_file=top_mdef.file_path,
                insert_extras_after_top=top_mdef.file_has_package,
                drop_sources=pruned_source_files,
                extra_incdirs=extra_incdirs,
            )

    # 6. Optional Top Constraints snapshot (RDC + XDC + constraints.json)
    constraints_snapshot: Optional[Dict[str, Any]] = None
    if constraints_config is not None:
        mat = materialize_constraints(
            workspace_dir=ws,
            top_module=analysis.top_module,
            raw_config=constraints_config,
            top_ports=analysis.root.ports,
            phd_data=phd_data,
        )
        generated_files.extend([mat["rdc_path"], mat["xdc_path"], mat["json_path"]])
        constraints_snapshot = {
            "config": mat["config"],
            "validation": mat["validation"],
            "rdc_file": mat["rel_files"][0],
            "xdc_file": mat["rel_files"][1],
            "json_file": mat["rel_files"][2],
        }

    # Build structured module/instance summary for Run Dossier
    dossier_instances: List[Dict[str, Any]] = []
    counts = {"total": 0, "kept": 0, "dummied": 0, "specialized": 0, "subsumed": 0}
    unique_modules: Set[str] = set()
    for path, node in analysis.instances_by_path.items():
        m = instance_mapping.get(path, {})
        action = m.get("action", "keep")
        unique_modules.add(node.module_name)
        counts["total"] += 1
        if action == "dummy":
            counts["dummied"] += 1
        elif action == "subsumed_by_dummy":
            counts["subsumed"] += 1
        elif action in ("keep_specialized", "top_specialized"):
            counts["specialized"] += 1
        elif node.is_leaf:
            counts["kept"] += 1
        dossier_instances.append(
            {
                "path": path,
                "instance_name": node.instance_name,
                "depth": node.depth,
                "is_leaf": node.is_leaf,
                "action": action,
                "original_module": node.module_name,
                "effective_module": m.get("effective_module"),
                "dummy_ancestor": m.get("dummy_ancestor"),
                "tie_off_fingerprint": m.get("tie_off_fingerprint"),
                "parameters": [p.to_dict() for p in node.parameters],
                "port_count": len(node.ports),
                "def_file": node.def_file,
                "def_line": node.def_line,
            }
        )

    module_summary = {
        "counts": counts,
        "unique_modules": sorted(unique_modules),
        "top_ports": [p.to_dict() for p in analysis.root.ports],
        "instances": dossier_instances,
    }

    manifest_path = ws / "manifest.json"
    result = TransformResult(
        run_id=rid,
        workspace_dir=str(ws),
        rtl_f=str(rtl_f),
        manifest_path=str(manifest_path),
        top_module=analysis.top_module,
        generated_files=generated_files,
        instance_mapping=instance_mapping,
        validation=validation,
        post_check={},
    )

    if post_checker is not None:
        result.post_check = post_checker(analysis, result)

    manifest_payload = {
        "run_id": result.run_id,
        "created_at": datetime.now(TZ_BJ).isoformat(timespec="seconds"),
        "project_root": analysis.filelist.project_root,
        "source_filelist": analysis.filelist.filelist_path,
        "input_digest": compute_filelist_fingerprint(analysis.filelist),
        "top_module": analysis.top_module,
        "config": config.to_dict(),
        "validation": validation.to_dict(),
        "rtl_f": result.rtl_f,
        "generated_files": result.generated_files,
        "pruned_source_files": pruned_source_files,
        "missing_source_files": list(analysis.filelist.missing_files),
        "excluded_source_files": list(analysis.filelist.excluded_files),
        "overridden_source_files": list(analysis.filelist.overridden_files),
        "instance_mapping": result.instance_mapping,
        "module_summary": module_summary,
        "constraints": constraints_snapshot,
        "post_check": result.post_check,
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
