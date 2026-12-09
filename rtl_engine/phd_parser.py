"""Generic XML parser for Siemens Veloce proFPGA hardware.phd databases."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .models import RTLEngineError

_PHD_CACHE: Dict[Tuple[str, int], Dict[str, Any]] = {}


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_phd(phd_path: Union[Path, str]) -> Dict[str, Any]:
    """Parse any proFPGA hardware.phd XML into FPGA slots, extension boards, and protocol pins."""
    p = Path(phd_path).resolve()
    if not p.is_file():
        raise RTLEngineError(f"PHD hardware file does not exist: {p}")

    mtime = int(p.stat().st_mtime_ns)
    cache_key = (str(p), mtime)
    if cache_key in _PHD_CACHE:
        return _PHD_CACHE[cache_key]

    try:
        tree = ET.parse(str(p))
        root = tree.getroot()
    except ET.ParseError as exc:
        raise RTLEngineError(f"Failed to parse PHD XML {p}: {exc}") from exc

    # 1. Index modules -> connectors -> (internal index -> package_pin) & FPGA device package
    module_connectors: Dict[str, Dict[str, Dict[str, str]]] = {}
    module_packages: Dict[str, str] = {}
    module_direct_pis: Dict[str, List[ET.Element]] = {}

    for mod in root.findall(".//module"):
        mname = mod.attrib.get("name", "").strip()
        if not mname:
            continue
        conns: Dict[str, Dict[str, str]] = {}
        for conn in mod.findall(".//connector"):
            cname = conn.attrib.get("name", "").strip()
            if not cname:
                continue
            pin_map: Dict[str, str] = {}
            for cp in conn.findall(".//connectorPort"):
                idx = cp.attrib.get("index", "").strip()
                pin = cp.attrib.get("name", "").strip()
                if idx and pin:
                    pin_map[idx] = pin
            if pin_map:
                conns[cname] = pin_map
        module_connectors[mname] = conns

        pkg_el = mod.find(".//package")
        if pkg_el is not None and pkg_el.attrib.get("name"):
            module_packages[mname] = pkg_el.attrib["name"]
        else:
            for inst in mod.findall(".//instance"):
                iname = inst.attrib.get("name", "")
                if iname.startswith("VS") or "XC" in iname:
                    module_packages[mname] = iname
                    break

        pis = mod.findall("./protocolInstances/protocolInstance")
        if pis:
            module_direct_pis[mname] = pis

    # 2. Index connectionModels -> protocolInstances
    conn_model_pis: Dict[str, List[ET.Element]] = {}
    for cm in root.findall(".//connectionModel"):
        cm_name = cm.attrib.get("name", "").strip()
        if cm_name:
            conn_model_pis[cm_name] = cm.findall(".//protocolInstance")

    # 3. Discover FPGA instances & logical paths (e.g., RA0/MB0/FA1 -> RA0_MB0_FA1)
    fpga_mod_by_path: Dict[str, str] = {}
    fpgas: List[Dict[str, Any]] = []
    seen_fpgas = set()

    # Walk module hierarchy starting from TOP if present
    modules_by_name = {
        m.attrib.get("name", ""): m for m in root.findall(".//module") if m.attrib.get("name")
    }

    def _walk_mod(mod_name: str, path_parts: List[str]) -> None:
        mod = modules_by_name.get(mod_name)
        if mod is None:
            return
        for inst in mod.findall("./instances/instance"):
            iname = inst.attrib.get("name", "").strip()
            mref_el = inst.find("moduleRef")
            if mref_el is None:
                continue
            ref_name = mref_el.attrib.get("name", "").strip()
            next_parts = path_parts + [iname]
            if ref_name in module_connectors and module_connectors[ref_name]:
                slash_path = "/".join(next_parts)
                logical = "_".join(next_parts)
                fpga_mod_by_path[slash_path] = ref_name
                if logical not in seen_fpgas:
                    seen_fpgas.add(logical)
                    fpgas.append(
                        {
                            "name": logical,
                            "instance_path": slash_path,
                            "module": ref_name,
                            "package": module_packages.get(ref_name, ""),
                            "connectors": sorted(module_connectors[ref_name].keys()),
                        }
                    )
            _walk_mod(ref_name, next_parts)

    if "TOP" in modules_by_name:
        _walk_mod("TOP", [])

    # 4. Walk connections (extension boards) and resolve protocol pins -> INTERNAL -> PACKAGE_PIN
    extension_boards: List[Dict[str, Any]] = []
    protocol_pins: List[Dict[str, Any]] = []

    for conn in root.findall(".//connection"):
        conn_name = conn.attrib.get("name", "").strip()
        cm_ref = conn.attrib.get("connectionModelRef", "").strip()
        if not conn_name or not cm_ref:
            continue
        cref = conn.find("./connectorRefs/connectorRef")
        if cref is None:
            continue
        inst_path = cref.attrib.get("instancePath", "").strip()
        connector = cref.attrib.get("connector", "").strip()
        fpga_logical = inst_path.replace("/", "_") if inst_path else ""
        rack_prefix = inst_path.split("/")[0] if "/" in inst_path else ""
        fpga_mod = fpga_mod_by_path.get(inst_path, "")
        conn_pin_map = module_connectors.get(fpga_mod, {}).get(connector, {})

        extension_boards.append(
            {
                "name": conn_name,
                "model": cm_ref,
                "fpga": fpga_logical,
                "connector": connector,
            }
        )

        for pi in conn_model_pis.get(cm_ref, []):
            pi_name = pi.attrib.get("name", "").strip()
            if not pi_name:
                continue
            for mapping in pi.findall(".//protocolInstanceMapping"):
                proto_port = mapping.attrib.get("protocolPort", "").strip()
                if not proto_port:
                    continue
                internal_indices: List[str] = []
                for cm_el in mapping.findall(".//connectorMapping"):
                    if cm_el.attrib.get("name") == "INTERNAL":
                        idx_val = cm_el.attrib.get("index", "").strip()
                        if idx_val:
                            internal_indices.append(idx_val)
                iostds: List[str] = []
                for ios in mapping.findall(".//ioStandard"):
                    val = ios.attrib.get("value", "").strip()
                    if val and val.lower() != "none" and val not in iostds:
                        iostds.append(val)

                prefix = f"{rack_prefix}_{conn_name}_{pi_name}" if rack_prefix else f"{conn_name}_{pi_name}"
                if len(internal_indices) > 1:
                    for bit_i, internal_idx in enumerate(internal_indices):
                        bit_port = f"{proto_port}[{bit_i}]"
                        pkg_pin = conn_pin_map.get(internal_idx, "")
                        full_pin_path = f"{fpga_logical}/{prefix}/{bit_port}" if fpga_logical else f"{prefix}/{bit_port}"
                        protocol_pins.append(
                            {
                                "full_pin_path": full_pin_path,
                                "fpga": fpga_logical,
                                "board": conn_name,
                                "board_model": cm_ref,
                                "connector": connector,
                                "protocol": pi_name,
                                "pin": bit_port,
                                "internal_index": internal_idx,
                                "package_pin": pkg_pin,
                                "iostandards": iostds,
                            }
                        )
                else:
                    internal_idx = internal_indices[0] if internal_indices else ""
                    pkg_pin = conn_pin_map.get(internal_idx, "") if internal_idx else ""
                    full_pin_path = f"{fpga_logical}/{prefix}/{proto_port}" if fpga_logical else f"{prefix}/{proto_port}"
                    protocol_pins.append(
                        {
                            "full_pin_path": full_pin_path,
                            "fpga": fpga_logical,
                            "board": conn_name,
                            "board_model": cm_ref,
                            "connector": connector,
                            "protocol": pi_name,
                            "pin": proto_port,
                            "internal_index": internal_idx,
                            "package_pin": pkg_pin,
                            "iostandards": iostds,
                        }
                    )

    result = {
        "phd_path": str(p),
        "name": p.parent.name + "/" + p.name,
        "fpgas": fpgas,
        "extension_boards": extension_boards,
        "protocol_pin_count": len(protocol_pins),
        "protocol_pins": protocol_pins,
    }
    _PHD_CACHE[cache_key] = result
    return result


def discover_hardware_profiles(search_dirs: Sequence[Union[Path, str]]) -> List[Dict[str, Any]]:
    """Discover available .phd hardware profiles under given directories (depth <= 2)."""
    found: List[Dict[str, Any]] = []
    seen = set()
    for d in search_dirs:
        base = Path(d).resolve()
        if not base.is_dir():
            continue
        candidates: List[Path] = []
        for pattern in ("*.phd", "*/*.phd"):
            candidates.extend(sorted(base.glob(pattern)))
        for cand in candidates:
            canon = str(cand.resolve())
            if canon in seen:
                continue
            seen.add(canon)
            try:
                parsed = parse_phd(cand)
                board_tcl = cand.parent / "board.tcl"
                found.append(
                    {
                        "name": f"{cand.parent.name} ({cand.name})",
                        "phd_path": canon,
                        "board_tcl": str(board_tcl.resolve()) if board_tcl.is_file() else "",
                        "fpgas": [f["name"] for f in parsed["fpgas"]],
                        "extension_board_count": len(parsed["extension_boards"]),
                        "protocol_pin_count": parsed["protocol_pin_count"],
                    }
                )
            except RTLEngineError:
                continue
    return found
