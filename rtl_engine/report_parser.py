"""Parsers for Vivado timing/utilization/IO reports, RedComp part_assignments.rdc, and PDI metadata."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

TZ_BJ = timezone(timedelta(hours=8))

_NUM_RE = r"[-+]?\d+(?:\.\d+)?"


def parse_timing_report(text: str) -> Dict[str, Any]:
    """Parse Vivado report_timing_summary text for WNS/TNS/WHS/THS/WPWS metrics."""
    lines = text.splitlines()
    wns = tns = whs = ths = wpws = tpws = None
    fail_setup = total_setup = fail_hold = total_hold = fail_pw = total_pw = None

    for idx, ln in enumerate(lines):
        if "WNS(ns)" in ln and "TNS(ns)" in ln:
            # Find next numeric line after separator dashes
            for cand in lines[idx + 1 : idx + 6]:
                stripped = cand.strip()
                if not stripped or set(stripped) <= set("- =|"):
                    continue
                nums = re.findall(r"(?:NA|" + _NUM_RE + r")", stripped)
                if len(nums) >= 8:
                    def _f(v: str) -> Optional[float]:
                        return None if v == "NA" else float(v)

                    def _i(v: str) -> Optional[int]:
                        return None if v == "NA" else int(float(v))

                    wns, tns = _f(nums[0]), _f(nums[1])
                    fail_setup, total_setup = _i(nums[2]), _i(nums[3])
                    whs, ths = _f(nums[4]), _f(nums[5])
                    fail_hold, total_hold = _i(nums[6]), _i(nums[7])
                    if len(nums) >= 12:
                        wpws, tpws = _f(nums[8]), _f(nums[9])
                        fail_pw, total_pw = _i(nums[10]), _i(nums[11])
                    break
            break

    met_text = "all user specified timing constraints are met" in text.lower()
    met = met_text or (
        wns is not None
        and wns >= 0.0
        and (whs is None or whs >= 0.0)
        and (fail_setup in (None, 0))
        and (fail_hold in (None, 0))
    )

    return {
        "parsed": wns is not None or met_text,
        "met": bool(met),
        "wns_ns": wns,
        "tns_ns": tns,
        "failing_setup_endpoints": fail_setup,
        "total_setup_endpoints": total_setup,
        "whs_ns": whs,
        "ths_ns": ths,
        "failing_hold_endpoints": fail_hold,
        "total_hold_endpoints": total_hold,
        "wpws_ns": wpws,
        "tpws_ns": tpws,
        "failing_pw_endpoints": fail_pw,
        "total_pw_endpoints": total_pw,
    }


def parse_utilization_report(text: str) -> Dict[str, Any]:
    """Parse either RedComp part_assignments.rdc USED/MAX MATRIX or Vivado report_utilization."""
    lines = text.splitlines()

    # Format 1: RedComp part_assignments.rdc USED/MAX MATRIX
    for idx, ln in enumerate(lines):
        if "USED/MAX MATRIX" in ln:
            headers: List[str] = []
            resources: List[Dict[str, Any]] = []
            fpga_name = ""
            for j in range(idx + 1, min(len(lines), idx + 20)):
                row = lines[j].lstrip("#").strip()
                if row.startswith("| Part"):
                    headers = [c.strip() for c in row.strip("|").split("|")[1:] if c.strip()]
                elif "Use/Max" in row:
                    continue
                elif headers and row.startswith("|") and "/" in row and not row.startswith("|    TOTAL"):
                    cols = [c.strip() for c in row.strip("|").split("|")]
                    fpga_name = cols[0]
                    vals = cols[1:]
                    pct_row: List[str] = []
                    if j + 1 < len(lines):
                        nxt = lines[j + 1].lstrip("#").strip()
                        if "%" in nxt:
                            pct_row = [c.strip().rstrip("%") for c in nxt.strip("|").split("|")[1:]]
                    for k, h in enumerate(headers):
                        if k >= len(vals) or "/" not in vals[k]:
                            continue
                        used_s, max_s = [x.strip() for x in vals[k].split("/", 1)]
                        try:
                            used_v = float(used_s)
                            max_v = float(max_s)
                        except ValueError:
                            continue
                        pct_v = (
                            float(pct_row[k])
                            if k < len(pct_row) and pct_row[k]
                            else (round(used_v / max_v * 100.0, 2) if max_v else 0.0)
                        )
                        resources.append(
                            {
                                "resource": h.upper(),
                                "used": int(used_v) if used_v.is_integer() else used_v,
                                "available": int(max_v) if max_v.is_integer() else max_v,
                                "percent": round(pct_v, 2),
                            }
                        )
                    break
            if resources:
                return {
                    "parsed": True,
                    "source_format": "redcomp_part_rdc",
                    "target_fpga": fpga_name,
                    "resources": resources,
                }

    # Format 2: Vivado report_utilization table (supports both 5-col UltraScale+ and 6-col Versal tables)
    vivado_targets = (
        ("CLB LUTs", "LUT"),
        ("Slice LUTs", "LUT"),
        ("CLB Registers", "REG"),
        ("Slice Registers", "REG"),
        ("Registers", "REG"),
        ("Block RAM Tile", "BRAM"),
        ("URAM", "URAM"),
        ("DSPs", "DSP"),
    )
    found: Dict[str, Dict[str, Any]] = {}
    used_idx, avail_idx, util_idx = 1, 3, 4
    for ln in lines:
        if "|" not in ln:
            continue
        cols = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cols) < 4:
            continue
        low_cols = [c.lower() for c in cols]
        if low_cols[0] in ("site type", "resource") and "used" in low_cols:
            used_idx = low_cols.index("used")
            if "available" in low_cols:
                avail_idx = low_cols.index("available")
            elif "avail" in low_cols:
                avail_idx = low_cols.index("avail")
            else:
                avail_idx = used_idx + 2
            for ukey in ("util%", "util %", "utilization%"):
                if ukey in low_cols:
                    util_idx = low_cols.index(ukey)
                    break
            else:
                util_idx = avail_idx + 1
            continue
        site = cols[0]
        for prefix, label in vivado_targets:
            if label not in found and site == prefix:
                try:
                    used_v = float(cols[used_idx])
                    avail_v = float(cols[avail_idx]) if avail_idx < len(cols) else 0.0
                    pct_v = (
                        float(cols[util_idx])
                        if util_idx < len(cols) and cols[util_idx]
                        else (used_v / avail_v * 100.0 if avail_v else 0.0)
                    )
                except (ValueError, IndexError):
                    continue
                found[label] = {
                    "resource": label,
                    "used": int(used_v) if used_v.is_integer() else used_v,
                    "available": int(avail_v) if avail_v.is_integer() else avail_v,
                    "percent": round(pct_v, 2),
                }
                break

    return {
        "parsed": len(found) > 0,
        "source_format": "vivado_utilization" if found else "raw",
        "target_fpga": "",
        "resources": list(found.values()),
    }


def parse_io_report(text: str) -> Dict[str, Any]:
    """Parse Vivado report_io table rows (header-aware for both 4-col and Versal 25-col reports)."""
    pins: List[Dict[str, str]] = []
    pin_idx, sig_idx, dir_idx, ios_idx = 0, 1, 2, 3
    for ln in text.splitlines():
        if "|" not in ln:
            continue
        cols = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cols) < 4:
            continue
        low_cols = [c.lower() for c in cols]
        if low_cols[0] in ("pin", "pin number") and ("signal name" in low_cols or "port" in low_cols):
            pin_idx = 0
            sig_idx = low_cols.index("signal name") if "signal name" in low_cols else low_cols.index("port")
            if "direction" in low_cols:
                dir_idx = low_cols.index("direction")
            elif "use" in low_cols:
                dir_idx = low_cols.index("use")
            else:
                dir_idx = 2
            if "io standard" in low_cols:
                ios_idx = low_cols.index("io standard")
            elif "iostandard" in low_cols:
                ios_idx = low_cols.index("iostandard")
            else:
                ios_idx = 3
            continue

        if max(pin_idx, sig_idx, dir_idx, ios_idx) >= len(cols):
            continue
        pin = cols[pin_idx]
        port = cols[sig_idx]
        direction = cols[dir_idx]
        iostd = cols[ios_idx]
        if not pin or pin.lower() in ("pin", "pin number") or set(pin) <= set("- "):
            continue
        if not port or port.lower() in ("signal name", "port", "unnamed"):
            continue
        pins.append(
            {
                "package_pin": pin,
                "port": port,
                "direction": direction,
                "iostandard": iostd,
            }
        )
    return {"parsed": len(pins) > 0, "pin_count": len(pins), "pins": pins}


def inspect_pdi_file(pdi_path: Union[Path, str]) -> Dict[str, Any]:
    """Compute size, mtime, and SHA256 for a PDI bitstream artifact."""
    p = Path(pdi_path).resolve()
    if not p.is_file():
        return {"exists": False, "path": str(p), "size_bytes": 0, "sha256": "", "mtime": ""}
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    st = p.stat()
    mtime_iso = datetime.fromtimestamp(st.st_mtime, tz=TZ_BJ).isoformat(timespec="seconds")
    return {
        "exists": True,
        "path": str(p),
        "name": p.name,
        "size_bytes": int(st.st_size),
        "sha256": h.hexdigest(),
        "mtime": mtime_iso,
    }
