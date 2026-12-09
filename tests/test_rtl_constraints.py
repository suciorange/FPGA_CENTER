"""Unit tests for PHD parser, top-level constraints/RDC/XDC engine, and report parsers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

BUNDLE_DIR = Path(__file__).resolve().parent.parent / "vp1902_flow_bundle_20261203"


class TestPHDParser(unittest.TestCase):
    def test_parses_real_hardware_phd_slots_boards_and_resolved_pins(self):
        from rtl_engine.phd_parser import discover_hardware_profiles, parse_phd

        phd_file = BUNDLE_DIR / "hardware.phd"
        if not phd_file.is_file():
            self.skipTest("vp1902_flow_bundle_20261203/hardware.phd not present")

        profiles = discover_hardware_profiles([BUNDLE_DIR.parent])
        self.assertTrue(any(p["phd_path"] == str(phd_file.resolve()) for p in profiles))

        data = parse_phd(phd_file)
        self.assertIn("RA0_MB0_FA1", [f["name"] for f in data["fpgas"]])
        boards = {b["name"]: b for b in data["extension_boards"]}
        self.assertIn("RA0_MB0_FA1_SERDES", boards)
        self.assertEqual(boards["RA0_MB0_FA1_SERDES"]["connector"], "TB2V0")

        by_path = {p["full_pin_path"]: p for p in data["protocol_pins"]}
        pcie_pwren = "RA0_MB0_FA1/RA0_RA0_MB0_FA1_SERDES_EB-V0-SERDES-R1_PCIE1/pcie1_pwren"
        self.assertIn(pcie_pwren, by_path)
        self.assertEqual(by_path[pcie_pwren]["internal_index"], "213")
        self.assertEqual(by_path[pcie_pwren]["package_pin"], "E55")
        self.assertEqual(by_path[pcie_pwren]["connector"], "TB2V0")

        uart_tx = "RA0_MB0_FA1/RA0_RA0_MB0_FA1_DEBUG_EB-V0-DEBUG-R1_UART/uart_txd"
        self.assertIn(uart_tx, by_path)
        self.assertEqual(by_path[uart_tx]["connector"], "TB1V0")


class TestConstraintsEngine(unittest.TestCase):
    def test_auto_suggests_clocks_and_resets_and_renders_rdc_xdc(self):
        from rtl_engine.constraints import (
            materialize_constraints,
            render_rdc,
            render_xdc,
            suggest_initial_constraints,
            validate_constraints,
        )
        from rtl_engine.models import PortInfo

        ports = [
            PortInfo(name="clk_a", direction="In", type_str="logic", width_bits=1),
            PortInfo(name="clk_b", direction="In", type_str="logic", width_bits=1),
            PortInfo(name="rst_n", direction="In", type_str="logic", width_bits=1),
            PortInfo(name="tx_out", direction="Out", type_str="logic", width_bits=1),
            PortInfo(name="rx_in", direction="In", type_str="logic", width_bits=1),
            PortInfo(name="bus_data", direction="Out", type_str="logic[3:0]", width_bits=4),
        ]

        cfg = suggest_initial_constraints(ports)
        self.assertEqual([c["port"] for c in cfg["clocks"]], ["clk_a", "clk_b"])
        # R11: multi-clock auto-detect should NOT invent async clock groups or blindly bind reset to clk_a
        self.assertTrue(all(c["async_group"] == "" for c in cfg["clocks"]))
        self.assertEqual([r["port"] for r in cfg["resets"]], ["rst_n"])
        self.assertEqual(cfg["resets"][0]["active"], "low")
        self.assertEqual(cfg["resets"][0]["clock"], "")

        # Explicitly configure async clock groups and reset clock domain to verify RDC rendering
        cfg["clocks"][0]["async_group"] = "grp_clk_a"
        cfg["clocks"][1]["async_group"] = "grp_clk_b"
        cfg["resets"][0]["clock"] = "clk_a"

        # Assign pins: one PHD protocol pin, one direct XDC pin, one bit-indexed pin, one disconnect
        cfg["pin_assignments"] = [
            {
                "port": "tx_out",
                "mode": "phd_protocol",
                "protocol_pin": "RA0_MB0_FA1/RA0_RA0_MB0_FA1_DEBUG_EB-V0-DEBUG-R1_UART/uart_txd",
                "package_pin": "AA10",
                "iostandard": "LVCMOS12",
                "pullup": False,
            },
            {
                "port": "rx_in",
                "mode": "direct_xdc",
                "protocol_pin": "",
                "package_pin": "AB11",
                "iostandard": "LVCMOS12",
                "pullup": True,
            },
            {
                "port": "bus_data[0]",
                "mode": "disconnect",
                "protocol_pin": "",
                "package_pin": "",
                "iostandard": "",
                "pullup": False,
            },
        ]

        val = validate_constraints(ports, cfg)
        self.assertTrue(val["valid"], msg=str(val))
        self.assertEqual(val["coverage"]["clock_count"], 2)
        self.assertEqual(val["coverage"]["reset_count"], 1)
        self.assertEqual(val["coverage"]["assigned_ports"], 2)
        self.assertEqual(val["coverage"]["disconnected_ports"], 1)

        rdc = render_rdc("my_top", cfg)
        self.assertIn("create_clock -name clk_a -period [expr {1000.0/50.0}] [get_ports clk_a]", rdc)
        self.assertIn("create_reset -name RST -clock clk_a [get_ports rst_n] -active low", rdc)
        self.assertIn("set_clock_groups", rdc)
        self.assertIn("set_port_assignment [get_ports tx_out] -protocol_instance_pin [get_hw_protocol_instance_pins {RA0_MB0_FA1/RA0_RA0_MB0_FA1_DEBUG_EB-V0-DEBUG-R1_UART/uart_txd}] -iostandard LVCMOS12", rdc)
        self.assertIn("set_port_assignment [get_ports {bus_data[0]}] -disconnect", rdc)

        xdc = render_xdc("my_top", cfg)
        self.assertIn("create_clock -name clk_a", xdc)
        self.assertIn("set_property PACKAGE_PIN AB11 [get_ports rx_in]", xdc)
        self.assertIn("set_property PULLUP true [get_ports rx_in]", xdc)

        with tempfile.TemporaryDirectory() as td:
            mat = materialize_constraints(Path(td), "my_top", cfg)
            self.assertTrue(Path(mat["rdc_path"]).is_file())
            self.assertTrue(Path(mat["xdc_path"]).is_file())
            self.assertTrue(Path(mat["json_path"]).is_file())

    def test_detects_duplicate_protocol_pin_and_package_pin_conflicts(self):
        from rtl_engine.constraints import validate_constraints
        from rtl_engine.models import PortInfo

        ports = [
            PortInfo(name="p0", direction="Out", type_str="logic", width_bits=1),
            PortInfo(name="p1", direction="Out", type_str="logic", width_bits=1),
            PortInfo(name="p2", direction="Out", type_str="logic", width_bits=1),
        ]
        cfg = {
            "clocks": [],
            "resets": [],
            "pin_assignments": [
                {
                    "port": "p0",
                    "mode": "phd_protocol",
                    "protocol_pin": "RA0_MB0_FA1/PROTO/pin0",
                    "package_pin": "E55",
                    "iostandard": "LVCMOS12",
                },
                {
                    "port": "p1",
                    "mode": "phd_protocol",
                    "protocol_pin": "RA0_MB0_FA1/PROTO/pin0",
                    "package_pin": "E55",
                    "iostandard": "LVCMOS12",
                },
                {
                    "port": "p2",
                    "mode": "direct_xdc",
                    "protocol_pin": "",
                    "package_pin": "E55",
                    "iostandard": "LVCMOS12",
                },
            ],
        }
        val = validate_constraints(ports, cfg)
        self.assertFalse(val["valid"])
        codes = {e["code"] for e in val["errors"]}
        self.assertIn("DUPLICATE_PROTOCOL_PIN", codes)
        self.assertIn("DUPLICATE_PACKAGE_PIN", codes)


class TestReportParser(unittest.TestCase):
    def test_parses_redcomp_part_assignments_resource_matrix(self):
        from rtl_engine.report_parser import parse_utilization_report

        part_rdc = BUNDLE_DIR / "part_assignments.rdc"
        if not part_rdc.is_file():
            self.skipTest("vp1902_flow_bundle_20261203/part_assignments.rdc not present")

        parsed = parse_utilization_report(part_rdc.read_text(encoding="utf-8", errors="replace"))
        self.assertEqual(parsed["source_format"], "redcomp_part_rdc")
        rows = {r["resource"].lower(): r for r in parsed["resources"]}
        self.assertIn("lut", rows)
        self.assertAlmostEqual(rows["lut"]["percent"], 29.85, places=2)
        self.assertAlmostEqual(rows["reg"]["percent"], 8.33, places=2)
        self.assertAlmostEqual(rows["bram"]["percent"], 11.67, places=2)
        self.assertAlmostEqual(rows["ddr"]["percent"], 33.33, places=2)

    def test_parses_vivado_timing_io_and_pdi_metadata(self):
        from rtl_engine.report_parser import inspect_pdi_file, parse_io_report, parse_timing_report

        timing_txt = """
| Design Timing Summary
------------------------------------------------------------------------------------------------
    WNS(ns)      TNS(ns)  TNS Failing Endpoints  TNS Total Endpoints      WHS(ns)      THS(ns)  THS Failing Endpoints  THS Total Endpoints     WPWS(ns)     TPWS(ns)  TPWS Failing Endpoints  TPWS Total Endpoints
    -------      -------  ---------------------  -------------------      -------      -------  ---------------------  -------------------     --------     --------  ----------------------  --------------------
      1.245        0.000                      0                12450        0.082        0.000                      0                12450        3.500        0.000                       0                  4100

All user specified timing constraints are met.
"""
        t = parse_timing_report(timing_txt)
        self.assertTrue(t["met"])
        self.assertAlmostEqual(t["wns_ns"], 1.245, places=3)
        self.assertAlmostEqual(t["tns_ns"], 0.0, places=3)
        self.assertEqual(t["failing_setup_endpoints"], 0)
        self.assertAlmostEqual(t["whs_ns"], 0.082, places=3)

        io_txt = """
| Pin  | Signal Name | Dir | IO Standard |
+------+-------------+-----+-------------+
| E55  | PAD_GP_IO0  | OUT | LVCMOS12    |
| C54  | PAD_GP_IO1  | IN  | LVCMOS12    |
"""
        io = parse_io_report(io_txt)
        self.assertEqual(len(io["pins"]), 2)
        self.assertEqual(io["pins"][0]["package_pin"], "E55")
        self.assertEqual(io["pins"][0]["port"], "PAD_GP_IO0")

        with tempfile.TemporaryDirectory() as td:
            pdi = Path(td) / "RA0_MB0_FA1.pdi"
            pdi.write_bytes(b"FAKE_PDI_HEADER_12345")
            meta = inspect_pdi_file(pdi)
            self.assertTrue(meta["exists"])
            self.assertEqual(meta["size_bytes"], 21)
            self.assertEqual(len(meta["sha256"]), 64)

    def test_parses_vivado_2024_2_versal_utilization_io_and_phd_vector_pins(self):
        from rtl_engine.phd_parser import parse_phd
        from rtl_engine.report_parser import parse_io_report, parse_utilization_report

        util_txt = """
+----------------------------+--------+-------+------------+-----------+-------+
|          Site Type         |  Used  | Fixed | Prohibited | Available | Util% |
+----------------------------+--------+-------+------------+-----------+-------+
| Registers                  | 130472 |     0 |          0 |  16920576 |  0.77 |
| CLB LUTs                   | 132390 |     0 |          0 |   8460288 |  1.56 |
| Block RAM Tile             |  180.5 |     0 |          0 |      6808 |  2.65 |
| URAM                       |     17 |    12 |          0 |      2200 |  0.77 |
+----------------------------+--------+-------+------------+-----------+-------+
"""
        u = parse_utilization_report(util_txt)
        self.assertTrue(u["parsed"])
        by_res = {r["resource"]: r for r in u["resources"]}
        self.assertEqual(by_res["LUT"]["used"], 132390)
        self.assertEqual(by_res["LUT"]["available"], 8460288)
        self.assertAlmostEqual(by_res["LUT"]["percent"], 1.56, places=2)
        self.assertEqual(by_res["REG"]["used"], 130472)
        self.assertEqual(by_res["URAM"]["used"], 17)

        io_txt = """
| Pin Number | Signal Name | Bank Type | Pin Name | SLR Region | Use | IO Standard | IO Bank |
| A24 | uart_rx0 | XP | IO_L5N | 2 | INPUT | LVCMOS12 | 817 |
| G27 | uart_tx0 | XP | IO_L9P | 2 | OUTPUT | LVCMOS12 | 817 |
"""
        io = parse_io_report(io_txt)
        self.assertEqual(io["pin_count"], 2)
        self.assertEqual(io["pins"][0]["direction"], "INPUT")
        self.assertEqual(io["pins"][0]["iostandard"], "LVCMOS12")
        self.assertEqual(io["pins"][1]["package_pin"], "G27")

        phd_file = BUNDLE_DIR / "hardware.phd"
        if phd_file.is_file():
            phd = parse_phd(phd_file)
            gpios = [p for p in phd["protocol_pins"] if "EB-V0-DEBUG-R1_GPIO/gpio_io[" in p["full_pin_path"]]
            self.assertEqual(len(gpios), 24)
            self.assertTrue(all(p["package_pin"] for p in gpios))


if __name__ == "__main__":
    unittest.main()
