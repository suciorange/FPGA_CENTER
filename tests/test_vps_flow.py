"""Unit tests for rtl_engine/vps_flow.py (workspace prep, staged runner, cancel, collect, tarball)."""

from __future__ import annotations

import tarfile
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import List

from rtl_engine.vps_flow import (
    VPS_STAGE_IDS,
    collect_vps_artifacts,
    normalize_vps_options,
    package_vps_outputs_tarball,
    prepare_vps_workspace,
    run_vps_flow,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_PHD = REPO_ROOT / "vp1902_flow_bundle_20261203" / "hardware.phd"
REAL_PART_RDC = REPO_ROOT / "vp1902_flow_bundle_20261203" / "part_assignments.rdc"

SAMPLE_TIMING = """
Design Timing Summary
------------------------------------------------------------------------------------------------
| WNS(ns)      | TNS(ns)      | TNS Failing Endpoints  | TNS Total Endpoints  | WHS(ns)      | THS(ns)      | THS Failing Endpoints  | THS Total Endpoints  | WPWS(ns)     | TPWS(ns)     | TPWS Failing Endpoints  | TPWS Total Endpoints  |
| -------      | -------      | ---------------------  | -------------------  | -------      | -------      | ---------------------  | -------------------  | --------     | --------     | ----------------------  | ---------------------  |
|       1.450  |       0.000  |                     0  |                 128  |       0.120  |       0.000  |                     0  |                 128  |       4.200  |       0.000  |                      0  |                   32  |
All user specified timing constraints are met.
"""

SAMPLE_IO = """
| Pin | Signal Name | Direction | IO Standard |
|-----|-------------|-----------|-------------|
| E55 | gpio_out    | OUTPUT    | LVCMOS12    |
| C54 | rst_n       | INPUT     | LVCMOS12    |
"""


def _make_dummy_ws(tmp: Path) -> Path:
    ws = tmp / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    rtl_v = ws / "design_top.sv"
    rtl_v.write_text(
        "module design_top(input logic clk, input logic rst_n, input logic in_a, output logic out_y);\n"
        "  always_ff @(posedge clk or negedge rst_n) if(!rst_n) out_y <= 1'b0; else out_y <= in_a;\n"
        "endmodule\n",
        encoding="utf-8",
    )
    (ws / "rtl.f").write_text(str(rtl_v) + "\n", encoding="utf-8")
    return ws


class TestVPSFlowEngine(unittest.TestCase):
    def test_prepare_vps_workspace_emits_generic_local_scripts_and_disconnect_policy(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = _make_dummy_ws(tmp)
            phd = REAL_PHD if REAL_PHD.is_file() else (tmp / "dummy.phd")
            if not phd.is_file():
                phd.write_text("<phd/>\n", encoding="utf-8")

            top_ports = [
                {"name": "clk", "direction": "In", "width_bits": 1},
                {"name": "rst_n", "direction": "In", "width_bits": 1},
                {"name": "in_a", "direction": "In", "width_bits": 1},
                {"name": "out_y", "direction": "Out", "width_bits": 1},
            ]
            cons = {
                "hardware_profile": {"phd_path": str(phd), "fpga_slot": "RA0_MB0_FA1"},
                "clocks": [{"name": "clk", "port": "clk", "freq_mhz": 25.0, "preserve_period": True}],
                "resets": [{"name": "RST", "port": "rst_n", "clock": "clk", "active": "low"}],
                "pin_assignments": [
                    {
                        "port": "out_y",
                        "mode": "phd_protocol",
                        "protocol_pin": "RA0_MB0_FA1/RA0_RA0_MB0_FA1_SERDES_EB-V0-SERDES-R1_PCIE1/pcie1_pwren",
                        "iostandard": "LVCMOS12",
                    }
                ],
                "extra_xdc_lines": ["set_false_path -from [get_ports rst_n]"],
            }
            prep = prepare_vps_workspace(
                workspace_dir=ws,
                top_module="design_top",
                rtl_f=ws / "rtl.f",
                top_ports=top_ports,
                constraints_config=cons,
                options={
                    "strategy": "route_x2",
                    "unassigned_port_policy": "disconnect_unassigned",
                    "execution_mode": "local",
                    "extra_redcomp_lines": ["set_filling_rate -resources {lut} 0.80"],
                },
            )
            vps_dir = Path(prep["vps_dir"])
            self.assertEqual(prep["auto_disconnected_ports"], ["in_a"])
            redcomp_tcl = (vps_dir / "redcomp.tcl").read_text(encoding="utf-8")
            self.assertIn("set_top_module design_top", redcomp_tcl)
            self.assertIn("set_phd_file ./hardware.phd", redcomp_tcl)
            self.assertIn("set_rdc_file ./design_top.rdc", redcomp_tcl)
            self.assertNotIn("-distrib_flow lsf", redcomp_tcl)
            self.assertIn("set_filling_rate -resources {lut} 0.80", redcomp_tcl)

            strat_tcl = (vps_dir / "strategy_profile.tcl").read_text(encoding="utf-8")
            self.assertIn("$::env(RED_HOME)", strat_tcl)
            self.assertIn("route_x2", strat_tcl)

            rdc_txt = (vps_dir / "design_top.rdc").read_text(encoding="utf-8")
            self.assertIn("set_port_assignment [get_ports in_a] -disconnect", rdc_txt)
            self.assertNotIn("set_port_assignment [get_ports clk] -disconnect", rdc_txt)
            self.assertIn("set_assignment -targets [get_fpgas RA0_MB0_FA1]", rdc_txt)

            xdc_txt = (vps_dir / "design_top_backend.xdc").read_text(encoding="utf-8")
            self.assertIn("set_false_path", xdc_txt)
            self.assertNotIn("create_clock", xdc_txt)

            wrap_txt = (vps_dir / "wrap_settings.tcl").read_text(encoding="utf-8")
            self.assertIn("post_route_reports.tcl", wrap_txt)
            self.assertIn("design_top_backend.xdc", wrap_txt)

    def test_run_vps_flow_full_collect_and_tarball_with_fake_runner(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = _make_dummy_ws(tmp)
            phd = tmp / "fake.phd"
            phd.write_text("<phd/>\n", encoding="utf-8")

            seen_stages: List[str] = []

            def fake_runner(stage_id, cmd, cwd, log_path, cancel_ev, on_log):
                seen_stages.append(stage_id)
                log_path.write_text(f"ran {stage_id}: {cmd}\n", encoding="utf-8")
                if on_log:
                    on_log(stage_id, f"OK {stage_id}")
                out_root = cwd / "redcomp.out"
                if stage_id == "part" and REAL_PART_RDC.is_file():
                    pdir = out_root / "part" / "outputs"
                    pdir.mkdir(parents=True, exist_ok=True)
                    (pdir / "part_assignments.rdc").write_text(
                        REAL_PART_RDC.read_text(encoding="utf-8"), encoding="utf-8"
                    )
                if stage_id == "spnr":
                    sdir = out_root / "spnr" / "RA0_MB0_FA1" / "tag_spnr" / "default_redtag"
                    sdir.mkdir(parents=True, exist_ok=True)
                    (sdir / "fpga_center_timing.rpt").write_text(SAMPLE_TIMING, encoding="utf-8")
                    (sdir / "fpga_center_io.rpt").write_text(SAMPLE_IO, encoding="utf-8")
                    (sdir / "RA0_MB0_FA1.pdi").write_bytes(b"\xde\xad\xbe\xefPDI_TEST")
                if stage_id == "package":
                    odir = out_root / "outputs" / "generated_bitstreams"
                    odir.mkdir(parents=True, exist_ok=True)
                    (odir / "RA0_MB0_FA1.pdi").write_bytes(b"\xde\xad\xbe\xefPDI_PACKAGED")
                    (out_root / "outputs" / "hardware.red22.cfg").write_text("cfg=1\n", encoding="utf-8")
                    (out_root / "outputs" / "alt_FB2_minimal_hardware.red22.cfg").write_text(
                        "cfg=fb2\n", encoding="utf-8"
                    )
                return 0

            state = run_vps_flow(
                workspace_dir=ws,
                top_module="design_top",
                rtl_f=ws / "rtl.f",
                top_ports=[],
                constraints_config={"hardware_profile": {"phd_path": str(phd), "fpga_slot": "RA0_MB0_FA1"}},
                options={"target_stage": "pdi", "strategy": "default_fast"},
                cmd_runner=fake_runner,
            )
            self.assertEqual(state["status"], "completed")
            self.assertEqual(seen_stages[0], "analyze")
            self.assertEqual(seen_stages[-1], "package")
            arts = state["artifacts"]
            self.assertTrue(arts["pdi"]["exists"])
            self.assertEqual(arts["pdi"]["name"], "RA0_MB0_FA1.pdi")
            self.assertTrue(arts["timing"]["met"])
            self.assertEqual(arts["timing"]["wns_ns"], 1.45)
            self.assertEqual(arts["io"]["pin_count"], 2)
            self.assertEqual(len(arts["cfg_files"]), 2)
            if REAL_PART_RDC.is_file():
                self.assertTrue(arts["utilization"]["parsed"])

            pkg = package_vps_outputs_tarball(ws / "vps_build", "design_top_run1.tar.gz")
            self.assertGreater(pkg["size_bytes"], 0)
            with tarfile.open(pkg["tarball_path"], "r:gz") as tf:
                names = tf.getnames()
                pdi_members = [m for m in tf.getmembers() if m.name.endswith("RA0_MB0_FA1.pdi")]
            self.assertTrue(any(n.endswith("redcomp.out/outputs/hardware.red22.cfg") for n in names))
            self.assertTrue(
                any(n.endswith("redcomp.out/outputs/generated_bitstreams/RA0_MB0_FA1.pdi") for n in names)
            )
            self.assertTrue(pdi_members and pdi_members[0].isfile() and pdi_members[0].size > 0)

    def test_run_vps_flow_stops_on_stage_failure_and_supports_resume_and_cancel(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = _make_dummy_ws(tmp)
            phd = tmp / "fake.phd"
            phd.write_text("<phd/>\n", encoding="utf-8")

            # 1. Fail at qualify
            ran_1: List[str] = []

            def fail_qualify(stage_id, cmd, cwd, log_path, cancel_ev, on_log):
                ran_1.append(stage_id)
                log_path.write_text(f"log {stage_id}\n", encoding="utf-8")
                return 2 if stage_id == "qualify" else 0

            st1 = run_vps_flow(
                workspace_dir=ws,
                top_module="design_top",
                rtl_f=ws / "rtl.f",
                top_ports=[],
                constraints_config={"hardware_profile": {"phd_path": str(phd)}},
                options={"target_stage": "wrap"},
                cmd_runner=fail_qualify,
            )
            self.assertEqual(st1["status"], "failed")
            self.assertEqual(st1["failed_stage"], "qualify")
            self.assertNotIn("part", ran_1)

            # 2. Resume at qualify -> wrap
            ran_2: List[str] = []

            def ok_runner(stage_id, cmd, cwd, log_path, cancel_ev, on_log):
                ran_2.append(stage_id)
                log_path.write_text(f"ok {stage_id}\n", encoding="utf-8")
                return 0

            st2 = run_vps_flow(
                workspace_dir=ws,
                top_module="design_top",
                rtl_f=ws / "rtl.f",
                top_ports=[],
                constraints_config={"hardware_profile": {"phd_path": str(phd)}},
                options={"start_stage": "qualify", "target_stage": "wrap"},
                cmd_runner=ok_runner,
            )
            self.assertEqual(st2["status"], "completed")
            self.assertEqual(ran_2, ["qualify", "part", "split", "tbuild", "route", "edit", "wrap"])

            # 3. Cancel before analyze
            cev = threading.Event()
            cev.set()
            st3 = run_vps_flow(
                workspace_dir=ws,
                top_module="design_top",
                rtl_f=ws / "rtl.f",
                top_ports=[],
                constraints_config={"hardware_profile": {"phd_path": str(phd)}},
                options={"target_stage": "rdc_check"},
                cancel_event=cev,
                cmd_runner=ok_runner,
            )
            self.assertEqual(st3["status"], "cancelled")

    def test_normalize_vps_options_validation(self):
        norm = normalize_vps_options({"target_stage": "full", "strategy": "default_fast"})
        self.assertEqual(norm["target_stage"], "package")
        self.assertIn("spnr", VPS_STAGE_IDS)
        with self.assertRaises(Exception):
            normalize_vps_options({"target_stage": "bogus_stage"})
        with self.assertRaises(Exception):
            normalize_vps_options({"start_stage": "spnr", "target_stage": "wrap"})


if __name__ == "__main__":
    unittest.main()
