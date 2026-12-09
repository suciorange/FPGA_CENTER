"""Generic Top-Level Clock, Reset, and Pinout (VPS RDC + Vivado XDC) constraint engine."""

from __future__ import annotations

import json
import os
import re
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from .models import PortInfo

# Tiered ASIC/FPGA clock & reset naming classifiers
_CLK_EXCLUDE_OUT_RE = re.compile(
    r"(^|_)(xo|xout|clko|clk_o|clk_out|clkout|txc|tx_clk_o|tck_o)(_|\d|$)",
    re.IGNORECASE,
)
_CLK_DIFF_NEG_RE = re.compile(
    r"(clk_?[nm]|ref_?clk_?[nm]|ck_?[nm]|xtal_?[nm]|osc_?[nm])$",
    re.IGNORECASE,
)
_CLK_DIFF_POS_RE = re.compile(
    r"^(.+?)(clk_?p|ref_?clk_?p|ck_?p)$",
    re.IGNORECASE,
)
_CLK_PRIMARY_RE = re.compile(
    r"(^|_)(clk|clock|sysclk|core_?clk|osc|osc_?in|xtal|xtal_?xi|xtal_?in|xi|xin|clki|clkin|refclk|ref_?clk)(_|\d|$)",
    re.IGNORECASE,
)
_CLK_INTERFACE_RE = re.compile(
    r"(^|_)(tck|jtag_?tck|sclk|spi_?clk|rxc|rx_?clk|mclk|pclk|hclk|aclk|bclk|fclk|uclk|dclk)(_|\d|$)",
    re.IGNORECASE,
)
_RST_NAME_RE = re.compile(
    r"(^|_)(rst|reset|rstn|rst_n|resetn|reset_n|por|porn|por_n|trst|trstn|srst)(_|\d|$)",
    re.IGNORECASE,
)
_PORT_INDEX_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_$]*)(?:\[(-?\d+)\])?$")
_PACKED_RANGE_RE = re.compile(r"\[\s*(-?\d+)\s*:\s*(-?\d+)\s*\]")
_DUMMY_MOD_RE = re.compile(r"__fpga_dummy(?:_[0-9a-fA-F]+)?$")
_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_$]*\b")


def empty_constraints() -> Dict[str, Any]:
    return {
        "hardware_profile": {
            "phd_path": "",
            "fpga_slot": "RA0_MB0_FA1",
            "board_tcl": "",
        },
        "clocks": [],
        "resets": [],
        "pin_assignments": [],
        "io_delays": [],
        "extra_rdc_lines": [],
        "extra_xdc_lines": [],
        "external_files": {
            "rdc_files": [],
            "xdc_files": [],
            "pre_link_tcl": [],
            "post_link_tcl": [],
        },
    }


def normalize_constraints(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    base = empty_constraints()
    if not isinstance(raw, dict):
        return base

    hp = raw.get("hardware_profile")
    if isinstance(hp, dict):
        base["hardware_profile"] = {
            "phd_path": str(hp.get("phd_path") or "").strip(),
            "fpga_slot": str(hp.get("fpga_slot") or "RA0_MB0_FA1").strip() or "RA0_MB0_FA1",
            "board_tcl": str(hp.get("board_tcl") or "").strip(),
        }

    for c in raw.get("clocks") or []:
        if not isinstance(c, dict):
            continue
        port = str(c.get("port") or "").strip()
        name = str(c.get("name") or port).strip()
        if not port and not name:
            continue
        try:
            freq = float(c.get("freq_mhz", 50.0))
        except (TypeError, ValueError):
            freq = 0.0
        base["clocks"].append(
            {
                "name": name,
                "port": port,
                "freq_mhz": freq,
                "preserve_period": bool(c.get("preserve_period", True)),
                "async_group": str(c.get("async_group") or "").strip(),
                "is_generated": bool(c.get("is_generated", False)),
                "source_port": str(c.get("source_port") or "").strip(),
                "divide_by": int(c.get("divide_by") or 1),
            }
        )

    for r in raw.get("resets") or []:
        if not isinstance(r, dict):
            continue
        port = str(r.get("port") or "").strip()
        if not port:
            continue
        active = str(r.get("active") or "low").strip().lower()
        if active not in ("low", "high"):
            active = "low"
        base["resets"].append(
            {
                "name": str(r.get("name") or "RST").strip() or "RST",
                "port": port,
                "clock": str(r.get("clock") or "").strip(),
                "active": active,
            }
        )

    for pa in raw.get("pin_assignments") or []:
        if not isinstance(pa, dict):
            continue
        port = str(pa.get("port") or "").strip()
        if not port:
            continue
        mode = str(pa.get("mode") or "unassigned").strip().lower()
        if mode not in ("unassigned", "phd_protocol", "direct_xdc", "disconnect"):
            mode = "unassigned"
        base["pin_assignments"].append(
            {
                "port": port,
                "mode": mode,
                "protocol_pin": str(pa.get("protocol_pin") or "").strip(),
                "package_pin": str(pa.get("package_pin") or "").strip(),
                "iostandard": str(pa.get("iostandard") or "LVCMOS12").strip(),
                "pullup": bool(pa.get("pullup", False)),
                "notes": str(pa.get("notes") or "").strip(),
            }
        )

    for d in raw.get("io_delays") or []:
        if isinstance(d, dict) and d.get("port") and d.get("clock"):
            base["io_delays"].append(
                {
                    "port": str(d["port"]).strip(),
                    "kind": "output" if str(d.get("kind", "input")).lower() == "output" else "input",
                    "clock": str(d["clock"]).strip(),
                    "min_ns": float(d.get("min_ns", 0.0)),
                    "max_ns": float(d.get("max_ns", 1.0)),
                }
            )

    for key in ("extra_rdc_lines", "extra_xdc_lines"):
        val = raw.get(key)
        if isinstance(val, str):
            base[key] = [ln.rstrip() for ln in val.splitlines() if ln.strip()]
        elif isinstance(val, list):
            base[key] = [str(ln).rstrip() for ln in val if str(ln).strip()]

    ext = raw.get("external_files")
    if isinstance(ext, dict):
        for k in ("rdc_files", "xdc_files", "pre_link_tcl", "post_link_tcl"):
            v = ext.get(k) or []
            if isinstance(v, str):
                base["external_files"][k] = [x.strip() for x in v.splitlines() if x.strip()]
            elif isinstance(v, list):
                base["external_files"][k] = [str(x).strip() for x in v if str(x).strip()]

    return base


def _find_diff_neg_partner(port_name: str, all_port_names: Set[str]) -> str:
    """If port_name is a differential +P clock leg, return its matching -N/-M leg if present."""
    low = port_name.lower()
    if low.endswith("_p"):
        for suf in ("_n", "_m", "_N", "_M"):
            cand = port_name[:-2] + suf
            if cand in all_port_names:
                return cand
    elif low.endswith("p"):
        for suf in ("n", "m", "N", "M"):
            cand = port_name[:-1] + suf
            if cand in all_port_names:
                return cand
    return ""


def _trace_run_port_activity(
    rtl_f: Union[Path, str],
    top_module: str,
    candidate_port_names: Sequence[str],
    lenient_elab: bool = False,
) -> Optional[Dict[str, Dict[str, Any]]]:
    """Trace top-port reachability in a generated Run workspace via pyslang.

    Returns per-port dict:
      {"active_in_run": bool, "reaches_posedge": bool, "only_dummy_sinks": bool, "kept_sinks": [...], "dummy_sinks": [...]}
    or None if tracing is unavailable.
    """
    try:
        import pyslang  # type: ignore
        from .filelist import parse_filelist
    except Exception:
        return None

    rtl_path = Path(rtl_f).resolve()
    if not rtl_path.is_file():
        return None

    try:
        plan = parse_filelist(rtl_path, rtl_path.parent, ignore_missing=True)
        driver = pyslang.Driver()
        driver.addStandardArgs()
        jobs = max(1, min(16, os.cpu_count() or 1))
        args: List[str] = ["pyslang", "-j", str(jobs), "--top", top_module]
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
            args.extend(["-D", name if val is None else f"{name}={val}"])
        for ld in plan.libdirs:
            args.extend(["-y", ld])
        for lf in plan.libfiles:
            args.extend(["-v", lf])
        for src in plan.source_files:
            args.append(src)
        cmd_str = " ".join('"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"' for a in args)
        if not (driver.parseCommandLine(cmd_str) and driver.processOptions() and driver.parseAllSources()):
            return None
        comp = driver.createCompilation()
        top_insts = list(comp.getRoot().topInstances)
        if not top_insts:
            return None

        top_sym = top_insts[0]
        # Build lightweight signal propagation graph across kept hierarchy
        # Node key: (scope_id, signal_name)
        edges: Dict[Tuple[int, str], Set[Tuple[int, str]]] = {}
        posedge_nodes: Set[Tuple[int, str]] = set()
        kept_logic_nodes: Set[Tuple[int, str]] = set()
        dummy_sinks_map: Dict[Tuple[int, str], Set[str]] = {}
        kept_sinks_map: Dict[Tuple[int, str], Set[str]] = {}
        visited_scopes: Set[int] = set()

        def _add_edge(src: Tuple[int, str], dst: Tuple[int, str]) -> None:
            if src != dst:
                edges.setdefault(src, set()).add(dst)

        def _extract_idents(syn: Any) -> List[str]:
            if syn is None:
                return []
            txt = str(syn)
            return [m.group(0) for m in _IDENT_RE.finditer(txt)]

        def _scan_scope(scope: Any, scope_path: str, depth: int) -> None:
            sid = id(scope)
            if sid in visited_scopes or depth > 6:
                return
            visited_scopes.add(sid)

            for member in scope:
                kind = member.kind
                if kind == pyslang.SymbolKind.ContinuousAssign:
                    syn = getattr(member, "syntax", None)
                    if syn is not None:
                        txt = str(syn)
                        if "=" in txt:
                            lhs_s, rhs_s = txt.split("=", 1)
                            lhs_ids = _IDENT_RE.findall(lhs_s)
                            rhs_ids = _IDENT_RE.findall(rhs_s)
                            for r in rhs_ids:
                                for l in lhs_ids:
                                    if l not in ("assign", "wire", "logic"):
                                        _add_edge((sid, r), (sid, l))
                elif kind == pyslang.SymbolKind.ProceduralBlock:
                    syn = getattr(member, "syntax", None)
                    if syn is not None:
                        txt = str(syn)
                        # Detect @(posedge sig) / @(negedge sig) event controls
                        for em in re.finditer(r"\b(?:posedge|negedge)\s+([A-Za-z_][A-Za-z0-9_$]*)", txt):
                            sig = em.group(1)
                            posedge_nodes.add((sid, sig))
                            kept_sinks_map.setdefault((sid, sig), set()).add(scope_path)
                        for sig in _IDENT_RE.findall(txt):
                            kept_logic_nodes.add((sid, sig))
                elif kind == pyslang.SymbolKind.Instance:
                    child_body = member.body
                    child_sid = id(child_body)
                    mod_name = str(getattr(child_body.definition, "name", "") or "")
                    inst_name = str(getattr(member, "name", "") or "")
                    child_path = f"{scope_path}.{inst_name}" if inst_name else scope_path
                    is_dummy = bool(_DUMMY_MOD_RE.search(mod_name))

                    for conn in member.portConnections:
                        p_name = str(getattr(conn.port, "name", "") or "")
                        expr = getattr(conn, "expression", None)
                        if expr is None:
                            continue
                        expr_syn = getattr(expr, "syntax", None)
                        idents = _extract_idents(expr_syn) if expr_syn is not None else _extract_idents(str(expr))
                        if is_dummy:
                            for ident in idents:
                                dummy_sinks_map.setdefault((sid, ident), set()).add(child_path)
                        else:
                            for ident in idents:
                                _add_edge((sid, ident), (child_sid, p_name))
                                # Also allow reverse edge for InOut/pad pass-through
                                _add_edge((child_sid, p_name), (sid, ident))
                                kept_sinks_map.setdefault((sid, ident), set()).add(child_path)

                    if not is_dummy:
                        _scan_scope(child_body, child_path, depth + 1)
                elif kind == pyslang.SymbolKind.UninstantiatedDef:
                    # Small blackbox IO pad / buffer cell (<= 12 ports): propagate across cell ports
                    pnames = list(getattr(member, "portNames", []) or [])
                    pconns = list(getattr(member, "portConnections", []) or [])
                    if 0 < len(pconns) <= 12:
                        connected_nets: List[str] = []
                        for c in pconns:
                            csyn = getattr(c, "syntax", None)
                            connected_nets.extend(_extract_idents(csyn))
                        uniq = list(dict.fromkeys(connected_nets))
                        for a in uniq:
                            for b in uniq:
                                if a != b:
                                    _add_edge((sid, a), (sid, b))
                    else:
                        dn = str(getattr(member, "definitionName", "") or "blackbox")
                        for c in pconns:
                            for ident in _extract_idents(getattr(c, "syntax", None)):
                                kept_sinks_map.setdefault((sid, ident), set()).add(f"{scope_path}.{dn}")
                elif kind == pyslang.SymbolKind.InstanceArray:
                    for elem in getattr(member, "elements", []) or []:
                        if elem.kind == pyslang.SymbolKind.Instance:
                            child_body = elem.body
                            child_sid = id(child_body)
                            mod_name = str(getattr(child_body.definition, "name", "") or "")
                            inst_name = str(getattr(elem, "name", "") or "")
                            child_path = f"{scope_path}.{inst_name}" if inst_name else scope_path
                            is_dummy = bool(_DUMMY_MOD_RE.search(mod_name))
                            for conn in elem.portConnections:
                                p_name = str(getattr(conn.port, "name", "") or "")
                                expr = getattr(conn, "expression", None)
                                if expr is None:
                                    continue
                                expr_syn = getattr(expr, "syntax", None)
                                idents = _extract_idents(expr_syn) if expr_syn is not None else _extract_idents(str(expr))
                                if is_dummy:
                                    for ident in idents:
                                        dummy_sinks_map.setdefault((sid, ident), set()).add(child_path)
                                else:
                                    for ident in idents:
                                        _add_edge((sid, ident), (child_sid, p_name))
                                        _add_edge((child_sid, p_name), (sid, ident))
                                        kept_sinks_map.setdefault((sid, ident), set()).add(child_path)
                            if not is_dummy:
                                _scan_scope(child_body, child_path, depth + 1)
                        else:
                            _scan_scope(elem, scope_path, depth)
                elif kind in (pyslang.SymbolKind.GenerateBlock, pyslang.SymbolKind.GenerateBlockArray):
                    _scan_scope(member, scope_path, depth)

        top_sid = id(top_sym.body)
        _scan_scope(top_sym.body, top_module, 0)

        results: Dict[str, Dict[str, Any]] = {}
        for pname in candidate_port_names:
            start = (top_sid, pname)
            q: deque = deque([start])
            seen: Set[Tuple[int, str]] = {start}
            reaches_posedge = False
            reaches_kept_logic = False
            kept_sinks: Set[str] = set()
            dummy_sinks: Set[str] = set()

            steps = 0
            while q and steps < 2000:
                cur = q.popleft()
                steps += 1
                if cur in posedge_nodes:
                    reaches_posedge = True
                if cur in kept_logic_nodes:
                    reaches_kept_logic = True
                if cur in kept_sinks_map:
                    kept_sinks.update(kept_sinks_map[cur])
                if cur in dummy_sinks_map:
                    dummy_sinks.update(dummy_sinks_map[cur])
                for nxt in edges.get(cur, ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        q.append(nxt)

            only_dummy = bool(dummy_sinks) and not reaches_posedge and not reaches_kept_logic and not kept_sinks
            active_in_run = bool(reaches_posedge or reaches_kept_logic or (kept_sinks and not only_dummy))
            results[pname] = {
                "active_in_run": active_in_run,
                "reaches_posedge": reaches_posedge,
                "only_dummy_sinks": only_dummy,
                "kept_sinks": sorted(kept_sinks)[:6],
                "dummy_sinks": sorted(dummy_sinks)[:6],
            }
        return results
    except Exception:
        return None


def detect_clocks_and_resets(
    top_ports: Sequence[PortInfo],
    *,
    rtl_f: Optional[Union[Path, str]] = None,
    top_module: Optional[str] = None,
    lenient_elab: bool = False,
) -> Dict[str, Any]:
    """Two-layer Clock & Reset auto-detection:
    Layer 1: Tiered ASIC/FPGA naming + differential pair grouping + direction filtering.
    Layer 2 (when rtl_f is provided): Run-aware pyslang reachability / posedge verification.
    """
    all_names = {p.name for p in top_ports}
    clock_candidates: List[Dict[str, Any]] = []
    reset_candidates: List[Dict[str, Any]] = []
    suppressed_neg_legs: Set[str] = set()

    # Pass 1: Identify differential +P clock legs and collect their -N/-M partners to suppress duplicates
    diff_partners: Dict[str, str] = {}
    for pt in top_ports:
        if pt.width_bits != 1 or pt.direction not in ("In", "InOut"):
            continue
        if _CLK_DIFF_POS_RE.match(pt.name):
            neg = _find_diff_neg_partner(pt.name, all_names)
            diff_partners[pt.name] = neg
            if neg:
                suppressed_neg_legs.add(neg)

    # Pass 2: Classify clock and reset candidates by tier
    for pt in top_ports:
        if pt.width_bits != 1 or pt.direction not in ("In", "InOut"):
            continue
        name = pt.name
        low = name.lower()

        # Reset detection (prioritize before clock so e.g. clk_rst_n isn't mistaken for clock)
        if _RST_NAME_RE.search(name):
            active = "low" if (low.endswith("_n") or low.endswith("n")) else "high"
            is_in = pt.direction == "In"
            reset_candidates.append(
                {
                    "port": name,
                    "direction": pt.direction,
                    "active": active,
                    "tier": "primary" if is_in else "pad_inout",
                    "reason": "Input reset port" if is_in else "Bidirectional pad reset port",
                    "active_in_run": None,
                    "auto_select": is_in,
                }
            )
            continue

        if name in suppressed_neg_legs:
            continue
        if _CLK_EXCLUDE_OUT_RE.search(name):
            continue
        if _CLK_DIFF_NEG_RE.search(name):
            continue

        if name in diff_partners:
            neg = diff_partners[name]
            is_in = pt.direction == "In"
            clock_candidates.append(
                {
                    "port": name,
                    "suggested_name": name,
                    "default_freq_mhz": 100.0 if "ref" in low else 50.0,
                    "direction": pt.direction,
                    "tier": "diff_p",
                    "diff_neg_port": neg,
                    "reason": f"Differential +P clock{' (paired with ' + neg + ')' if neg else ''}"
                    + ("" if is_in else " · InOut pad"),
                    "active_in_run": None,
                    "reaches_posedge": None,
                    "auto_select": False,
                }
            )
            continue

        if _CLK_PRIMARY_RE.search(name):
            is_in = pt.direction == "In"
            is_xtal = any(k in low for k in ("xtal", "osc")) or low.endswith("_xi") or low.endswith("_xin")
            reason = (
                "Crystal / OSC input"
                if is_xtal
                else ("Primary clock input" if is_in else "Bidirectional pad clock")
            )
            clock_candidates.append(
                {
                    "port": name,
                    "suggested_name": name,
                    "default_freq_mhz": 50.0,
                    "direction": pt.direction,
                    "tier": "primary" if is_in else "interface",
                    "diff_neg_port": "",
                    "reason": reason,
                    "active_in_run": None,
                    "reaches_posedge": None,
                    "auto_select": is_in,
                }
            )
            continue

        if _CLK_INTERFACE_RE.search(name):
            is_in = pt.direction == "In"
            clock_candidates.append(
                {
                    "port": name,
                    "suggested_name": name,
                    "default_freq_mhz": 25.0 if "tck" in low else 50.0,
                    "direction": pt.direction,
                    "tier": "interface",
                    "diff_neg_port": "",
                    "reason": "Interface clock input" if is_in else "Bidirectional interface/pad clock",
                    "active_in_run": None,
                    "reaches_posedge": None,
                    "auto_select": False,
                }
            )

    # Layer 2: Optional Run-aware AST reachability trace via pyslang
    detection_mode = "name_only"
    if rtl_f and top_module:
        # Include all candidate ports plus any 1-bit Input ports not matched by name (up to 64) to catch unnamed posedge clocks
        probe_ports: List[str] = [c["port"] for c in clock_candidates] + [r["port"] for r in reset_candidates]
        probe_set = set(probe_ports)
        extra_in = [
            pt.name
            for pt in top_ports
            if pt.direction == "In" and pt.width_bits == 1 and pt.name not in probe_set
        ]
        if len(extra_in) <= 64:
            probe_ports.extend(extra_in)

        trace = _trace_run_port_activity(rtl_f, top_module, probe_ports, lenient_elab=lenient_elab)
        if trace is not None:
            detection_mode = "run_ast_and_name"
            for c in clock_candidates:
                info = trace.get(c["port"])
                if not info:
                    continue
                c["active_in_run"] = info["active_in_run"]
                c["reaches_posedge"] = info["reaches_posedge"]
                if info["only_dummy_sinks"]:
                    c["auto_select"] = False
                    c["reason"] = f"{c['reason']} · consumer dummied in this run"
                elif info["reaches_posedge"] and c["direction"] == "In":
                    c["reason"] = f"{c['reason']} · drives kept sequential logic"
                    if c["tier"] == "primary":
                        c["auto_select"] = True
                elif not info["active_in_run"]:
                    c["auto_select"] = False
                    c["reason"] = f"{c['reason']} · unused in this run"

            # Promote any AST-verified posedge input clock missed by naming heuristics
            known_clk_ports = {c["port"] for c in clock_candidates} | {r["port"] for r in reset_candidates}
            for pt in top_ports:
                if pt.name in known_clk_ports or pt.direction != "In" or pt.width_bits != 1:
                    continue
                info = trace.get(pt.name)
                if info and info.get("reaches_posedge") and not info.get("only_dummy_sinks"):
                    clock_candidates.insert(
                        0,
                        {
                            "port": pt.name,
                            "suggested_name": pt.name,
                            "default_freq_mhz": 50.0,
                            "direction": pt.direction,
                            "tier": "primary",
                            "diff_neg_port": "",
                            "reason": "AST-verified sequential clock input (posedge in kept logic)",
                            "active_in_run": True,
                            "reaches_posedge": True,
                            "auto_select": True,
                        },
                    )

            for r in reset_candidates:
                info = trace.get(r["port"])
                if not info:
                    continue
                r["active_in_run"] = info["active_in_run"]
                if info["only_dummy_sinks"]:
                    r["auto_select"] = False
                    r["reason"] = f"{r['reason']} · consumer dummied in this run"

    # Sort candidates: auto_select first, then primary -> diff_p -> interface
    tier_order = {"primary": 0, "diff_p": 1, "interface": 2, "pad_inout": 3}
    clock_candidates.sort(
        key=lambda c: (0 if c["auto_select"] else 1, tier_order.get(c["tier"], 9), c["port"])
    )
    reset_candidates.sort(
        key=lambda r: (
            0 if r["auto_select"] else 1,
            tier_order.get(r["tier"], 9),
            1 if any(k in r["port"].lower() for k in ("scan", "test", "bist", "jtag", "trst")) else 0,
            r["port"],
        )
    )

    suggested_clocks: List[Dict[str, Any]] = []
    for c in clock_candidates:
        if c["auto_select"]:
            suggested_clocks.append(
                {
                    "name": c["suggested_name"],
                    "port": c["port"],
                    "freq_mhz": c["default_freq_mhz"],
                    "preserve_period": True,
                    # Do NOT auto-assign async_group across clocks; CDC waivers must be explicit (R11).
                    "async_group": "",
                    "is_generated": False,
                    "source_port": "",
                    "divide_by": 1,
                }
            )

    # Only bind a reset to a clock automatically when the design has a single unambiguous primary clock (R11).
    primary_clk = suggested_clocks[0]["name"] if len(suggested_clocks) == 1 else ""
    suggested_resets: List[Dict[str, Any]] = []
    for idx, r in enumerate(x for x in reset_candidates if x["auto_select"]):
        suggested_resets.append(
            {
                "name": "RST" if idx == 0 else f"RST_{idx}",
                "port": r["port"],
                "clock": primary_clk,
                "active": r["active"],
            }
        )

    return {
        "detection_mode": detection_mode,
        "suggested_clocks": suggested_clocks,
        "suggested_resets": suggested_resets,
        "clock_candidates": clock_candidates,
        "reset_candidates": reset_candidates,
    }


def suggest_initial_constraints(top_ports: Sequence[PortInfo]) -> Dict[str, Any]:
    """Generate sensible, non-binding initial clock & reset suggestions from top ports."""
    cfg = empty_constraints()
    det = detect_clocks_and_resets(top_ports)
    cfg["clocks"] = det["suggested_clocks"]
    cfg["resets"] = det["suggested_resets"]
    return cfg


def port_bit_range(pt: Any) -> Tuple[int, int]:
    """Return (left, right) declared packed range for a PortInfo or port dict."""
    if isinstance(pt, dict):
        rl = pt.get("range_left")
        rr = pt.get("range_right")
        tstr = str(pt.get("type_str") or "")
        w = int(pt.get("width_bits") or 1)
    else:
        rl = getattr(pt, "range_left", None)
        rr = getattr(pt, "range_right", None)
        tstr = str(getattr(pt, "type_str", "") or "")
        w = int(getattr(pt, "width_bits", 1) or 1)
    if rl is not None and rr is not None:
        return int(rl), int(rr)
    m = _PACKED_RANGE_RE.search(tstr)
    if m:
        return int(m.group(1)), int(m.group(2))
    return max(0, w - 1), 0


def port_bit_indices(pt: Any) -> List[int]:
    """Return all declared bit indices of a port in declaration order."""
    if isinstance(pt, dict):
        w = int(pt.get("width_bits") or 1)
        rl = pt.get("range_left")
        rr = pt.get("range_right")
    else:
        w = int(getattr(pt, "width_bits", 1) or 1)
        rl = getattr(pt, "range_left", None)
        rr = getattr(pt, "range_right", None)
    if w <= 1 and rl is None and rr is None:
        return [0]
    left, right = port_bit_range(pt)
    step = -1 if left >= right else 1
    return list(range(left, right + step, step))


def _check_port_ref(port_ref: str, port_map: Dict[str, PortInfo]) -> Tuple[bool, str]:
    m = _PORT_INDEX_RE.match(port_ref.strip())
    if not m:
        return False, f"Invalid port reference syntax: '{port_ref}'"
    base_name, bit_idx_str = m.group(1), m.group(2)
    pt = port_map.get(base_name)
    if pt is None:
        return False, f"Port '{base_name}' does not exist on top module."
    if bit_idx_str is not None:
        bit_idx = int(bit_idx_str)
        left, right = port_bit_range(pt)
        lo, hi = min(left, right), max(left, right)
        if bit_idx < lo or bit_idx > hi:
            return (
                False,
                f"Bit index {bit_idx} out of range for port '{base_name}' (range [{left}:{right}]).",
            )
    return True, ""


def validate_constraints(
    top_ports: Sequence[PortInfo],
    raw_config: Dict[str, Any],
    phd_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate clocks, resets, pinout assignments, and physical pin resource conflicts."""
    cfg = normalize_constraints(raw_config)
    port_map = {p.name: p for p in top_ports}
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    phd_pin_index: Dict[str, Dict[str, Any]] = {}
    if phd_data and phd_data.get("protocol_pins"):
        phd_pin_index = {p["full_pin_path"]: p for p in phd_data["protocol_pins"]}

    # 1. Validate clocks
    seen_clk_names: Set[str] = set()
    for clk in cfg["clocks"]:
        cname = clk["name"]
        if cname in seen_clk_names:
            errors.append({"code": "DUPLICATE_CLOCK", "message": f"Duplicate clock name '{cname}'.", "port": clk["port"]})
        seen_clk_names.add(cname)

        if not clk["is_generated"]:
            ok, msg = _check_port_ref(clk["port"], port_map)
            if not ok:
                errors.append({"code": "UNKNOWN_CLOCK_PORT", "message": msg, "port": clk["port"]})
            if clk["freq_mhz"] <= 0:
                errors.append({"code": "INVALID_CLOCK_FREQ", "message": f"Clock '{cname}' frequency must be > 0 MHz.", "port": clk["port"]})
        else:
            if not clk["port"]:
                errors.append({"code": "INVALID_GENERATED_CLOCK", "message": f"Generated clock '{cname}' must specify a target port/pin.", "port": ""})
            else:
                # Target may be a top port or hierarchical pin (contains '/')
                if "/" not in clk["port"]:
                    ok, msg = _check_port_ref(clk["port"], port_map)
                    if not ok:
                        errors.append({"code": "UNKNOWN_CLOCK_PORT", "message": msg, "port": clk["port"]})
            src_port = clk.get("source_port") or ""
            if not src_port:
                errors.append({"code": "MISSING_GENERATED_CLOCK_SOURCE", "message": f"Generated clock '{cname}' requires source_port.", "port": clk["port"]})
            elif "/" not in src_port and src_port not in seen_clk_names:
                ok_s, msg_s = _check_port_ref(src_port, port_map)
                if not ok_s:
                    errors.append({"code": "UNKNOWN_GENERATED_CLOCK_SOURCE", "message": f"Generated clock '{cname}' source '{src_port}': {msg_s}", "port": src_port})
            if int(clk.get("divide_by") or 0) < 1:
                errors.append({"code": "INVALID_CLOCK_DIVIDE_BY", "message": f"Generated clock '{cname}' divide_by must be >= 1.", "port": clk["port"]})

    # 2. Validate resets
    for rst in cfg["resets"]:
        ok, msg = _check_port_ref(rst["port"], port_map)
        if not ok:
            errors.append({"code": "UNKNOWN_RESET_PORT", "message": msg, "port": rst["port"]})
        if rst["clock"] and rst["clock"] not in seen_clk_names:
            warnings.append({"code": "RESET_CLOCK_UNDECLARED", "message": f"Reset '{rst['name']}' references clock '{rst['clock']}' which is not defined in Clocks.", "port": rst["port"]})

    # 3. Validate pin assignments + physical resource conflicts
    used_ports: Set[str] = set()
    used_whole_bases: Set[str] = set()
    used_bit_bases: Dict[str, Set[str]] = {}
    used_proto_pins: Dict[str, str] = {}
    used_pkg_pins: Dict[str, str] = {}
    assigned_count = 0
    disconnected_count = 0

    for pa in cfg["pin_assignments"]:
        pref = pa["port"]
        mode = pa["mode"]
        if mode == "unassigned":
            continue
        ok, msg = _check_port_ref(pref, port_map)
        if not ok:
            errors.append({"code": "UNKNOWN_PIN_PORT", "message": msg, "port": pref})
            continue
        if pref in used_ports:
            errors.append({"code": "DUPLICATE_PORT_ASSIGNMENT", "message": f"Port '{pref}' has multiple pin assignments.", "port": pref})
            continue
        base_name = pref.split("[", 1)[0]
        is_bit = "[" in pref
        if is_bit and base_name in used_whole_bases:
            errors.append({"code": "PORT_BIT_OVERLAP", "message": f"Bit assignment '{pref}' overlaps with whole-bus assignment '{base_name}'.", "port": pref})
            continue
        if not is_bit and base_name in used_bit_bases:
            errors.append({"code": "PORT_BIT_OVERLAP", "message": f"Whole-bus assignment '{pref}' overlaps with bit assignment(s) {sorted(used_bit_bases[base_name])}.", "port": pref})
            continue
        used_ports.add(pref)
        if is_bit:
            used_bit_bases.setdefault(base_name, set()).add(pref)
        else:
            used_whole_bases.add(base_name)

        if mode == "disconnect":
            disconnected_count += 1
            continue

        if mode == "phd_protocol":
            ppin = pa["protocol_pin"]
            if not ppin:
                errors.append({"code": "MISSING_PROTOCOL_PIN", "message": f"Port '{pref}' uses PHD Protocol mode but has no protocol_pin selected.", "port": pref})
                continue
            if phd_pin_index and ppin not in phd_pin_index:
                errors.append({"code": "INVALID_PROTOCOL_PIN", "message": f"Protocol pin '{ppin}' not found in loaded hardware.phd.", "port": pref})
            if ppin in used_proto_pins:
                errors.append({
                    "code": "DUPLICATE_PROTOCOL_PIN",
                    "message": f"PHD protocol pin '{ppin}' is assigned to both '{used_proto_pins[ppin]}' and '{pref}'.",
                    "port": pref,
                })
            else:
                used_proto_pins[ppin] = pref

            pkg_pin = pa["package_pin"] or (phd_pin_index.get(ppin, {}).get("package_pin", "") if phd_pin_index else "")
            if pkg_pin:
                if pkg_pin in used_pkg_pins:
                    errors.append({
                        "code": "DUPLICATE_PACKAGE_PIN",
                        "message": f"Physical PACKAGE_PIN '{pkg_pin}' is occupied by both '{used_pkg_pins[pkg_pin]}' and '{pref}'.",
                        "port": pref,
                    })
                else:
                    used_pkg_pins[pkg_pin] = pref
            assigned_count += 1

        elif mode == "direct_xdc":
            pkg_pin = pa["package_pin"]
            if not pkg_pin:
                errors.append({"code": "MISSING_PACKAGE_PIN", "message": f"Port '{pref}' uses Direct XDC mode but has no PACKAGE_PIN.", "port": pref})
                continue
            if pkg_pin in used_pkg_pins:
                errors.append({
                    "code": "DUPLICATE_PACKAGE_PIN",
                    "message": f"Physical PACKAGE_PIN '{pkg_pin}' is occupied by both '{used_pkg_pins[pkg_pin]}' and '{pref}'.",
                    "port": pref,
                })
            else:
                used_pkg_pins[pkg_pin] = pref
            assigned_count += 1

    # 4. Validate I/O delays (R12)
    for d in cfg.get("io_delays") or []:
        dport = d.get("port") or ""
        dclk = d.get("clock") or ""
        ok_d, msg_d = _check_port_ref(dport, port_map)
        if not ok_d:
            errors.append({"code": "UNKNOWN_IO_DELAY_PORT", "message": msg_d, "port": dport})
        if dclk not in seen_clk_names:
            errors.append({"code": "UNKNOWN_IO_DELAY_CLOCK", "message": f"I/O delay on '{dport}' references undeclared clock '{dclk}'.", "port": dport})
        if float(d.get("min_ns", 0.0)) > float(d.get("max_ns", 0.0)):
            errors.append({"code": "INVALID_IO_DELAY_RANGE", "message": f"I/O delay on '{dport}' has min_ns ({d['min_ns']}) > max_ns ({d['max_ns']}).", "port": dport})

    total_top_ports = len(top_ports)
    total_top_bits = sum(max(1, p.width_bits) for p in top_ports)
    unassigned_ports = max(0, total_top_ports - len({p.split("[")[0] for p in used_ports}))

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "coverage": {
            "total_top_ports": total_top_ports,
            "total_top_bits": total_top_bits,
            "clock_count": len(cfg["clocks"]),
            "reset_count": len(cfg["resets"]),
            "assigned_ports": assigned_count,
            "disconnected_ports": disconnected_count,
            "unassigned_ports": unassigned_ports,
        },
    }


def _tcl_port(port_ref: str) -> str:
    return f"{{{port_ref}}}" if "[" in port_ref or " " in port_ref else port_ref


def render_rdc(
    top_module: str,
    raw_config: Dict[str, Any],
    default_fpga_slot: Optional[str] = None,
    disconnect_ports: Optional[Sequence[str]] = None,
) -> str:
    """Render Siemens VPS RedComp .rdc constraint file."""
    cfg = normalize_constraints(raw_config)
    lines: List[str] = [
        f"# Auto-generated by FPGA Center Constraints Engine for top '{top_module}'",
        f"# Target FPGA: {cfg['hardware_profile']['fpga_slot']}",
    ]
    if cfg["hardware_profile"]["phd_path"]:
        lines.append(f"# PHD Database: {cfg['hardware_profile']['phd_path']}")
    lines.append("")

    # Clocks
    if cfg["clocks"]:
        lines.append("#########")
        lines.append("## Clocks")
        lines.append("#########")
        for clk in cfg["clocks"]:
            if clk["is_generated"]:
                lines.append(
                    f"create_generated_clock -name {clk['name']} "
                    f"-source [get_ports {_tcl_port(clk['source_port'])}] "
                    f"-divide_by {clk['divide_by']} [get_nets {clk['port']}]"
                )
            else:
                lines.append(
                    f"create_clock -name {clk['name']} "
                    f"-period [expr {{1000.0/{clk['freq_mhz']}}}] "
                    f"[get_ports {_tcl_port(clk['port'])}]"
                )
        lines.append("")
        for clk in cfg["clocks"]:
            if clk["preserve_period"] and not clk["is_generated"]:
                lines.append(f"set_property PRESERVE_PERIOD true [get_clocks {clk['name']}]")

        # Async clock groups
        groups: Dict[str, List[str]] = {}
        for clk in cfg["clocks"]:
            grp = clk["async_group"]
            if grp:
                groups.setdefault(grp, []).append(clk["name"])
        if len(groups) >= 2:
            lines.append("")
            grp_parts = []
            for gname in groups:
                members = groups[gname]
                if len(members) == 1:
                    grp_parts.append(f"-group [get_clocks {members[0]} -include_generated_clocks]")
                else:
                    grp_parts.append(f"-group [get_clocks {{{' '.join(members)}}} -include_generated_clocks]")
            lines.append("set_clock_groups " + " \\\n                 ".join(grp_parts) + " \\\n                 -asynchronous")
        lines.append("")

    # Resets
    if cfg["resets"]:
        lines.append("#########")
        lines.append("## Resets")
        lines.append("#########")
        for rst in cfg["resets"]:
            clk_part = f" -clock {rst['clock']}" if rst["clock"] else ""
            lines.append(
                f"create_reset -name {rst['name']}{clk_part} "
                f"[get_ports {_tcl_port(rst['port'])}] -active {rst['active']}"
            )
        lines.append("")

    # Port assignments
    active_pins = [p for p in cfg["pin_assignments"] if p["mode"] in ("phd_protocol", "disconnect")]
    already_handled = {p["port"] for p in active_pins}
    already_handled_whole = {p["port"] for p in active_pins if "[" not in p["port"]}
    if active_pins:
        lines.append("##################")
        lines.append("## Port Assignments")
        lines.append("##################")
        for pa in active_pins:
            pexpr = _tcl_port(pa["port"])
            if pa["mode"] == "disconnect":
                lines.append(f"set_port_assignment [get_ports {pexpr}] -disconnect")
            else:
                iostd = f" -iostandard {pa['iostandard']}" if pa["iostandard"] else ""
                pullup = " -pullup" if pa["pullup"] else ""
                lines.append(
                    f"set_port_assignment [get_ports {pexpr}] "
                    f"-protocol_instance_pin [get_hw_protocol_instance_pins {{{pa['protocol_pin']}}}]"
                    f"{iostd}{pullup}"
                )
        lines.append("")

    extra_disc = [
        p for p in (disconnect_ports or [])
        if p and p not in already_handled and p.split("[")[0] not in already_handled_whole
    ]
    if extra_disc:
        lines.append("#####################################")
        lines.append("## Auto-Disconnected Unassigned Ports")
        lines.append("#####################################")
        for pref in extra_disc:
            lines.append(f"set_port_assignment [get_ports {_tcl_port(pref)}] -disconnect")
        lines.append("")

    if default_fpga_slot:
        has_target_assign = any(
            "set_assignment" in ln and "-targets" in ln for ln in cfg["extra_rdc_lines"]
        )
        if not has_target_assign:
            lines.append("#########################")
            lines.append("## Default FPGA Partition")
            lines.append("#########################")
            lines.append(f"set_assignment -targets [get_fpgas {default_fpga_slot}]")
            lines.append("")

    if cfg["extra_rdc_lines"]:
        lines.append("## Custom RDC Lines")
        lines.extend(cfg["extra_rdc_lines"])
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_xdc(top_module: str, raw_config: Dict[str, Any]) -> str:
    """Render Vivado backend .xdc constraint file."""
    cfg = normalize_constraints(raw_config)
    lines: List[str] = [
        f"# Auto-generated by FPGA Center Constraints Engine (Vivado XDC) for top '{top_module}'",
        "",
    ]
    if cfg["clocks"]:
        lines.append("# Clocks")
        for clk in cfg["clocks"]:
            if not clk["is_generated"] and clk["freq_mhz"] > 0:
                period = round(1000.0 / clk["freq_mhz"], 4)
                lines.append(f"create_clock -name {clk['name']} -period {period} [get_ports {_tcl_port(clk['port'])}]")
        groups: Dict[str, List[str]] = {}
        for clk in cfg["clocks"]:
            if clk["async_group"] and not clk["is_generated"]:
                groups.setdefault(clk["async_group"], []).append(clk["name"])
        if len(groups) >= 2:
            grp_parts = [f"-group [get_clocks {{{' '.join(m)}}}]" for m in groups.values()]
            lines.append("set_clock_groups -asynchronous " + " ".join(grp_parts))
        lines.append("")

    direct_pins = [p for p in cfg["pin_assignments"] if p["mode"] == "direct_xdc" and p["package_pin"]]
    if direct_pins:
        lines.append("# Direct Physical Pin Constraints")
        for pa in direct_pins:
            pexpr = _tcl_port(pa["port"])
            lines.append(f"set_property PACKAGE_PIN {pa['package_pin']} [get_ports {pexpr}]")
            if pa["iostandard"]:
                lines.append(f"set_property IOSTANDARD {pa['iostandard']} [get_ports {pexpr}]")
            if pa["pullup"]:
                lines.append(f"set_property PULLUP true [get_ports {pexpr}]")
        lines.append("")

    if cfg["io_delays"]:
        lines.append("# IO Timing Delays")
        for d in cfg["io_delays"]:
            cmd = "set_output_delay" if d["kind"] == "output" else "set_input_delay"
            pexpr = _tcl_port(d["port"])
            lines.append(f"{cmd} -clock [get_clocks {d['clock']}] -min {d['min_ns']} [get_ports {pexpr}]")
            lines.append(f"{cmd} -clock [get_clocks {d['clock']}] -max {d['max_ns']} [get_ports {pexpr}]")
        lines.append("")

    if cfg["extra_xdc_lines"]:
        lines.append("# Custom XDC Lines")
        lines.extend(cfg["extra_xdc_lines"])
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def materialize_constraints(
    workspace_dir: Union[Path, str],
    top_module: str,
    raw_config: Dict[str, Any],
    top_ports: Optional[Sequence[PortInfo]] = None,
    phd_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Write constraints/<top>.rdc, constraints/<top>_backend.xdc, and constraints/constraints.json."""
    cfg = normalize_constraints(raw_config)
    ws = Path(workspace_dir).resolve()
    cdir = ws / "constraints"
    cdir.mkdir(parents=True, exist_ok=True)

    rdc_path = cdir / f"{top_module}.rdc"
    xdc_path = cdir / f"{top_module}_backend.xdc"
    json_path = cdir / "constraints.json"

    rdc_text = render_rdc(top_module, cfg)
    xdc_text = render_xdc(top_module, cfg)
    rdc_path.write_text(rdc_text, encoding="utf-8")
    xdc_path.write_text(xdc_text, encoding="utf-8")

    validation = validate_constraints(top_ports or [], cfg, phd_data=phd_data) if top_ports is not None else None
    snapshot = {
        "top_module": top_module,
        "config": cfg,
        "validation": validation,
        "rdc_file": f"constraints/{top_module}.rdc",
        "xdc_file": f"constraints/{top_module}_backend.xdc",
    }
    json_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "rdc_path": str(rdc_path),
        "xdc_path": str(xdc_path),
        "json_path": str(json_path),
        "rel_files": [
            f"constraints/{top_module}.rdc",
            f"constraints/{top_module}_backend.xdc",
            "constraints/constraints.json",
        ],
        "validation": validation,
        "config": cfg,
    }


def check_run_pin_keep_activity(
    rtl_f: Union[Path, str],
    top_module: str,
    assigned_ports: Sequence[str],
    lenient_elab: bool = False,
) -> List[str]:
    """Warn (non-blocking) if every assigned top pin only reaches dummied/inactive logic."""
    ports = [str(p).split("[")[0].strip() for p in assigned_ports if str(p).strip()]
    uniq_ports = list(dict.fromkeys(ports))
    if not uniq_ports:
        return []
    activity = _trace_run_port_activity(rtl_f, top_module, uniq_ports, lenient_elab=lenient_elab)
    if not activity:
        return []
    any_kept = any(
        bool((activity.get(p) or {}).get("active_in_run"))
        and not bool((activity.get(p) or {}).get("only_dummy_sinks"))
        for p in uniq_ports
    )
    if any_kept:
        return []
    return [
        "All assigned top-level pins currently trace only into dummied or inactive cones in this Run. "
        "Under 'disconnect_unassigned', VPS condition.optimize may trim the design to 0 LUT / 0 REG "
        "(triggering qualify-31113 / part-35047). Consider binding at least one pin driven by a kept module."
    ]
