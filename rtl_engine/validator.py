"""Keep/Dummy configuration, parent-child conflict, and Phase A construct validator."""

from __future__ import annotations

import re
from typing import Dict, List, Set

from .models import (
    DesignAnalysis,
    InstanceNode,
    TransformConfig,
    ValidationIssue,
    ValidationResult,
)


def _is_strict_ancestor(ancestor: str, descendant: str) -> bool:
    return descendant.startswith(ancestor + ".")


def _dedup_preserve(items: List[str]) -> List[str]:
    out: List[str] = []
    seen: Set[str] = set()
    for item in items:
        s = item.strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def validate_config(analysis: DesignAnalysis, config: TransformConfig) -> ValidationResult:
    """Validate TransformConfig against elaborated hierarchy and Phase A rules."""
    errors: List[ValidationIssue] = []
    warnings: List[ValidationIssue] = []

    if config.conflict_policy != "reject":
        errors.append(
            ValidationIssue(
                code="UNSUPPORTED_POLICY",
                message=f"Unsupported conflict_policy '{config.conflict_policy}'; only 'reject' is supported.",
                paths=[],
                severity="error",
            )
        )

    for idx, rule in enumerate(config.tie_off_rules):
        if not rule.port_pattern or not rule.value:
            errors.append(
                ValidationIssue(
                    code="INVALID_TIE_OFF_RULE",
                    message=f"Tie-off rule #{idx + 1} requires non-empty port_pattern and value.",
                    paths=[],
                    severity="error",
                )
            )
            continue
        try:
            re.compile(rule.port_pattern)
        except re.error as exc:
            errors.append(
                ValidationIssue(
                    code="INVALID_TIE_OFF_RULE",
                    message=f"Invalid port_pattern regex '{rule.port_pattern}': {exc}",
                    paths=[],
                    severity="error",
                )
            )
        if rule.instance_pattern and rule.instance_pattern.startswith("re:"):
            try:
                re.compile(rule.instance_pattern[3:])
            except re.error as exc:
                errors.append(
                    ValidationIssue(
                        code="INVALID_TIE_OFF_RULE",
                        message=f"Invalid instance_pattern regex '{rule.instance_pattern}': {exc}",
                        paths=[],
                        severity="error",
                    )
                )

    dummy_paths = _dedup_preserve(config.dummy)
    keep_paths = _dedup_preserve(config.keep)
    by_path: Dict[str, InstanceNode] = analysis.instances_by_path
    top_path = analysis.root.path

    # 1. Path existence
    for p in dummy_paths:
        if p not in by_path:
            errors.append(
                ValidationIssue(
                    code="UNKNOWN_PATH",
                    message=f"Dummy instance path does not exist in elaborated hierarchy: '{p}'",
                    paths=[p],
                    severity="error",
                )
            )
    for p in keep_paths:
        if p not in by_path:
            errors.append(
                ValidationIssue(
                    code="UNKNOWN_PATH",
                    message=f"Keep instance path does not exist in elaborated hierarchy: '{p}'",
                    paths=[p],
                    severity="error",
                )
            )

    # 2. Top protection
    if top_path in dummy_paths:
        errors.append(
            ValidationIssue(
                code="TOP_CANNOT_BE_DUMMY",
                message=f"Top module instance '{top_path}' cannot be set to DUMMY (top port contract must remain unchanged).",
                paths=[top_path],
                severity="error",
            )
        )

    # 3. Direct contradiction
    keep_set = set(keep_paths)
    for p in dummy_paths:
        if p in keep_set:
            errors.append(
                ValidationIssue(
                    code="DIRECT_CONFLICT",
                    message=f"Instance '{p}' cannot be in both DUMMY and KEEP lists.",
                    paths=[p],
                    severity="error",
                )
            )

    # 4. Parent-child conflict (ancestor DUMMY + descendant KEEP)
    for anc in dummy_paths:
        if anc not in by_path:
            continue
        for desc in keep_paths:
            if desc not in by_path:
                continue
            if _is_strict_ancestor(anc, desc):
                errors.append(
                    ValidationIssue(
                        code="PARENT_CHILD_CONFLICT",
                        message=(
                            f"Parent-child conflict: ancestor '{anc}' is DUMMY while "
                            f"descendant '{desc}' is explicitly KEEP."
                        ),
                        paths=[anc, desc],
                        severity="error",
                    )
                )

    # 5. Normalize redundant descendant dummies
    valid_dummies = [p for p in dummy_paths if p in by_path and p != top_path]
    effective_dummy: List[str] = []
    for p in valid_dummies:
        subsuming = [other for other in valid_dummies if other != p and _is_strict_ancestor(other, p)]
        if subsuming:
            warnings.append(
                ValidationIssue(
                    code="REDUNDANT_DUMMY",
                    message=f"Dummy path '{p}' is already subsumed by ancestor dummy '{subsuming[0]}'.",
                    paths=[subsuming[0], p],
                    severity="warning",
                )
            )
        else:
            effective_dummy.append(p)

    # 6. Phase A unsupported construct check on targeted dummy instances & rewritten ancestors
    checked_rewrite_nodes: Set[str] = set()
    for p in effective_dummy:
        node = by_path[p]
        # Target dummy itself cannot have interface/ref ports or unsupported inst syntax
        for reason in node.unsupported_reasons:
            errors.append(
                ValidationIssue(
                    code="UNSUPPORTED_CONSTRUCT",
                    message=(
                        f"Instance '{p}' (module '{node.module_name}') uses unsupported Phase A construct "
                        f"'{reason}' and cannot be automatically dummied."
                    ),
                    paths=[p],
                    severity="error",
                )
            )
        if node.inst_ref is None:
            errors.append(
                ValidationIssue(
                    code="UNSUPPORTED_CONSTRUCT",
                    message=f"Instance '{p}' has no directly rewritable instantiation syntax in parent module.",
                    paths=[p],
                    severity="error",
                )
            )
        # Walk ancestors that must be rewritten/cloned to reach p
        cur = node.parent_path
        while cur is not None and cur != top_path:
            if cur not in checked_rewrite_nodes:
                checked_rewrite_nodes.add(cur)
                anc_node = by_path[cur]
                if anc_node.inst_ref is None:
                    errors.append(
                        ValidationIssue(
                            code="UNSUPPORTED_CONSTRUCT",
                            message=(
                                f"Ancestor instance '{cur}' (required to specialize path to '{p}') "
                                f"has no directly rewritable instantiation syntax."
                            ),
                            paths=[cur, p],
                            severity="error",
                        )
                    )
                for reason in anc_node.unsupported_reasons:
                    if reason in ("INSTANCE_ARRAY", "MACRO_INSTANTIATION", "INCLUDED_INSTANTIATION", "AMBIGUOUS_PATH_COLLISION"):
                        errors.append(
                            ValidationIssue(
                                code="UNSUPPORTED_CONSTRUCT",
                                message=(
                                    f"Ancestor instance '{cur}' (required to specialize path to '{p}') "
                                    f"uses unsupported Phase A construct '{reason}'."
                                ),
                                paths=[cur, p],
                                severity="error",
                            )
                        )
            cur = by_path[cur].parent_path

    # 7. R14: Detect shadowed nested genvar names when partial generate dispatch is needed
    eff_dummy_set = set(effective_dummy)
    changed_nodes: Set[str] = set(eff_dummy_set)
    for p in effective_dummy:
        cur = by_path[p].parent_path
        while cur is not None and cur != top_path:
            changed_nodes.add(cur)
            cur = by_path[cur].parent_path

    gen_slot_groups: Dict[Tuple[Optional[str], str, int, int, int], List[str]] = {}
    for path, node in by_path.items():
        if not node.gen_frames or node.inst_ref is None:
            continue
        key = (
            node.parent_path,
            node.inst_ref.file_path,
            node.inst_ref.stmt_start,
            node.inst_ref.stmt_end,
            node.inst_ref.hier_index,
        )
        gen_slot_groups.setdefault(key, []).append(path)

    for grp_paths in gen_slot_groups.values():
        if not any(p in changed_nodes for p in grp_paths):
            continue
        states = {
            ("dummy" if p in eff_dummy_set else ("mod" if p in changed_nodes else "keep"))
            for p in grp_paths
        }
        if len(states) <= 1 and "mod" not in states:
            continue
        for p in grp_paths:
            gnames = [g.genvar_name for g in by_path[p].gen_frames]
            if len(set(gnames)) < len(gnames):
                errors.append(
                    ValidationIssue(
                        code="SHADOWED_GENVAR_UNSUPPORTED",
                        message=(
                            f"Nested generate loops shadow the same genvar name ({gnames}) on '{p}'. "
                            "Rename the inner genvar or apply a uniform action to all iterations."
                        ),
                        paths=[p],
                        severity="error",
                    )
                )
                break

    return ValidationResult(
        valid=(len(errors) == 0),
        errors=errors,
        warnings=warnings,
        effective_dummy=effective_dummy,
        explicit_keep=keep_paths,
    )
