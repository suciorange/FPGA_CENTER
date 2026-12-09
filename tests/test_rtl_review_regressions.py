"""Regression tests covering Codex RTL Review findings R01-R16 and U03 (T01-T16, T21)."""

from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from fpga_backend import BadRequestError, ConflictError
from rtl_backend import RTLManager
from rtl_engine.analyzer import analyze_project
from rtl_engine.constraints import (
    detect_clocks_and_resets,
    validate_constraints,
)
from rtl_engine.filelist import parse_filelist
from rtl_engine.models import (
    PortInfo,
    RTLEngineError,
    TieOffRule,
    TransformConfig,
    VerifyResult,
)
from rtl_engine.transformer import transform_design
from rtl_engine.validator import validate_config
from rtl_engine.verifier import VerilatorBackend, verify_structural, verify_workspace
from rtl_engine.vps_flow import (
    collect_vps_artifacts,
    prepare_vps_workspace,
    run_vps_flow,
)


def _has_verilator() -> bool:
    return VerilatorBackend().is_available()


def _make_mgr(data_dir: Path, **kwargs) -> RTLManager:
    data_dir.mkdir(parents=True, exist_ok=True)
    return RTLManager(
        state_path=data_dir / "rtl_state.json",
        workspaces_dir=data_dir / "workspaces",
        **kwargs,
    )


class TestRTLReviewRegressions(unittest.TestCase):
    def test_t01_escaped_identifier_path_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "design.sv").write_text(
                "module leaf(output wire y); assign y = 1'b1; endmodule\n"
                "module branch(output wire y); leaf v(y); endmodule\n"
                "module top(output wire nested_y, output wire escaped_y);\n"
                "  branch u(nested_y);\n"
                "  leaf \\u.v (escaped_y);\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            # 4 distinct nodes: top, top.u, top.u.v, top.\u.v
            self.assertEqual(len(analysis.instances_by_path), 4)
            self.assertIn("top.u.v", analysis.instances_by_path)
            self.assertIn("top.\\u.v", analysis.instances_by_path)
            self.assertTrue(analysis.instances_by_path["top.\\u.v"].is_escaped_name)

            # Dummy ONLY nested top.u.v -> expect (nested_y=0, escaped_y=1)
            ws1 = Path(td) / "ws_nested"
            res1 = transform_design(analysis, TransformConfig(dummy=["top.u.v"]), ws1, post_checker=verify_structural)
            self.assertTrue(res1.post_check["passed"], msg=str(res1.post_check))
            self.assertEqual(res1.post_check["verified_dummy_count"], 1)

            # Dummy ONLY escaped top.\u.v -> expect (nested_y=1, escaped_y=0)
            ws2 = Path(td) / "ws_escaped"
            res2 = transform_design(analysis, TransformConfig(dummy=["top.\\u.v"]), ws2, post_checker=verify_structural)
            self.assertTrue(res2.post_check["passed"], msg=str(res2.post_check))
            self.assertEqual(res2.post_check["verified_dummy_count"], 1)

            if _has_verilator():
                tb = Path(td) / "tb.sv"
                tb.write_text(
                    "module tb;\n"
                    "  wire ny, ey;\n"
                    "  top dut(.nested_y(ny), .escaped_y(ey));\n"
                    "  initial begin #1; $display(\"OBS=%0d,%0d\", ny, ey); $finish; end\n"
                    "endmodule\n",
                    encoding="utf-8",
                )
                v1 = verify_workspace(res1.rtl_f, "top", "sim", "verilator", [str(tb)], "tb", work_dir=ws1 / "sim1")
                self.assertTrue(v1.passed, msg=v1.compile_log + v1.sim_log)
                self.assertIn("OBS=0,1", v1.sim_log)

                v2 = verify_workspace(res2.rtl_f, "top", "sim", "verilator", [str(tb)], "tb", work_dir=ws2 / "sim2")
                self.assertTrue(v2.passed, msg=v2.compile_log + v2.sim_log)
                self.assertIn("OBS=1,0", v2.sim_log)

    def test_t02_generate_dispatch_forwards_type_parameter(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "design.sv").write_text(
                "module leaf #(parameter type T = logic [3:0]) (input T a, output T y);\n"
                "  assign y = a;\n"
                "endmodule\n"
                "module top(input logic [7:0] a, output wire [7:0] y0, output wire [7:0] y1);\n"
                "  typedef logic [7:0] wide_t;\n"
                "  wire [7:0] ys[2];\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : g\n"
                "    leaf #(.T(wide_t)) u(.a(a), .y(ys[i]));\n"
                "  end\n"
                "  assign y0 = ys[0];\n"
                "  assign y1 = ys[1];\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            ws = Path(td) / "ws"
            res = transform_design(analysis, TransformConfig(dummy=["top.g[1].u"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

            if _has_verilator():
                tb = Path(td) / "tb.sv"
                tb.write_text(
                    "module tb;\n"
                    "  logic [7:0] a = 8'haf;\n"
                    "  wire [7:0] y0, y1;\n"
                    "  top dut(.a(a), .y0(y0), .y1(y1));\n"
                    "  initial begin #1; if (y0 !== 8'haf || y1 !== 8'h00) $fatal(1, \"GOT=%02x,%02x\", y0, y1); $display(\"PASS_T02\"); $finish; end\n"
                    "endmodule\n",
                    encoding="utf-8",
                )
                vr = verify_workspace(res.rtl_f, "top", "sim", "verilator", [str(tb)], "tb", work_dir=ws / "sim")
                self.assertTrue(vr.passed, msg=vr.compile_log + vr.sim_log)
                self.assertIn("PASS_T02", vr.sim_log)

    def test_t03_non_ansi_parameterized_ports_not_frozen(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "design.sv").write_text(
                "module leaf(a, y);\n"
                "  parameter W = 4;\n"
                "  localparam X = W;\n"
                "  input [X-1:0] a;\n"
                "  output [X-1:0] y;\n"
                "  assign y = a;\n"
                "endmodule\n"
                "module top(input [3:0] a4, input [7:0] a8, output [3:0] y4, output [7:0] y8);\n"
                "  leaf #(.W(4)) u_keep(a4, y4);\n"
                "  leaf #(.W(8)) u_dummy(a8, y8);\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            ws = Path(td) / "ws"
            cfg = TransformConfig(
                dummy=["top.u_dummy"],
                tie_off_rules=[TieOffRule(port_pattern="^y$", value="'1", instance_pattern="*")],
            )
            res = transform_design(analysis, cfg, ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

            if _has_verilator():
                tb = Path(td) / "tb.sv"
                tb.write_text(
                    "module tb;\n"
                    "  logic [3:0] a4 = 4'h9;\n"
                    "  logic [7:0] a8 = 8'ha5;\n"
                    "  wire [3:0] y4; wire [7:0] y8;\n"
                    "  top dut(.a4(a4), .a8(a8), .y4(y4), .y8(y8));\n"
                    "  initial begin #1; if (y4 !== 4'h9 || y8 !== 8'hff) $fatal(1, \"GOT=%01x,%02x\", y4, y8); $display(\"PASS_T03\"); $finish; end\n"
                    "endmodule\n",
                    encoding="utf-8",
                )
                vr = verify_workspace(res.rtl_f, "top", "sim", "verilator", [str(tb)], "tb", work_dir=ws / "sim")
                self.assertTrue(vr.passed, msg=vr.compile_log + vr.sim_log)
                self.assertIn("PASS_T03", vr.sim_log)

    def test_t04_vps_admission_rejects_failed_postcheck_and_invalid_constraints(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            proj_dir = Path(td) / "proj"
            proj_dir.mkdir()
            (proj_dir / "leaf.sv").write_text("module leaf(input logic a, output logic y); assign y = a; endmodule\n", encoding="utf-8")
            (proj_dir / "top.sv").write_text("module top(input logic clk, input logic a, output logic y); leaf u(.a(a), .y(y)); endmodule\n", encoding="utf-8")
            (proj_dir / "rtl.f").write_text("leaf.sv\ntop.sv\n", encoding="utf-8")

            calls = []
            mgr = _make_mgr(data_dir)
            mgr._vps_cmd_runner = lambda *args, **kwargs: (calls.append(args[0]), 0)[1]
            proj = mgr.register_project({"name": "p", "project_root": str(proj_dir), "filelist": "rtl.f"})

            # 1. Invalid tie-off causes post_check failure -> start_vps_build must reject (0 calls)
            gen1 = mgr.generate_workspace(
                proj["id"],
                {"dummy": ["top.u"], "tie_off_rules": [{"port_pattern": "^y$", "value": "UNDECLARED_SYM"}]},
            )
            self.assertFalse(gen1["post_check"]["passed"])
            with self.assertRaises(BadRequestError):
                mgr.start_vps_build(gen1["run_id"], {"target_stage": "rdc_check"})
            self.assertEqual(calls, [])

            # 2. Valid run but invalid constraints (unknown clock port + freq 0) -> must reject (0 calls)
            gen2 = mgr.generate_workspace(proj["id"], {"dummy": ["top.u"]})
            rid2 = gen2["run_id"]
            mgr.save_run_constraints(
                rid2,
                {"clocks": [{"name": "bad_clk", "port": "NO_SUCH_CLK", "freq_mhz": 0}]},
            )
            with self.assertRaises(BadRequestError):
                mgr.start_vps_build(rid2, {"target_stage": "rdc_check"})
            self.assertEqual(calls, [])

    def test_t05_blackbox_shim_opt_in_and_push_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "top.sv").write_text(
                "module top(input logic clk, input logic a, output logic y);\n"
                "  missing_soc_ip u_unknown(.a(a), .y(y));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("top.sv\n", encoding="utf-8")
            fake_phd = Path(td) / "hw.phd"
            fake_phd.write_text("<phd/>\n", encoding="utf-8")
            ws = Path(td) / "ws"
            ws.mkdir()
            top_ports = [
                {"name": "clk", "direction": "In", "type_str": "logic", "width_bits": 1},
                {"name": "a", "direction": "In", "type_str": "logic", "width_bits": 1},
                {"name": "y", "direction": "Out", "type_str": "logic", "width_bits": 1},
            ]
            # Default allow_blackbox_shim=False must fail closed
            with self.assertRaises(RTLEngineError) as ctx:
                prepare_vps_workspace(
                    ws, "top", root / "rtl.f", top_ports, {},
                    options={"phd_path": str(fake_phd)},
                )
            self.assertIn("missing_soc_ip", str(ctx.exception))

            # Explicit allow_blackbox_shim=True succeeds and tags bringup_only=True
            prep = prepare_vps_workspace(
                ws, "top", root / "rtl.f", top_ports, {},
                options={"phd_path": str(fake_phd), "allow_blackbox_shim": True},
            )
            self.assertTrue(prep["bringup_only"])
            self.assertIn("missing_soc_ip", prep["shimmed_blackboxes"])

    def test_t06_param_override_G_syncs_pyslang_and_verilator(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "leaf.sv").write_text("module leaf(output wire y); assign y = 1'b1; endmodule\n", encoding="utf-8")
            (root / "top.sv").write_text(
                "module top #(parameter int USE_B = 0) (output wire y);\n"
                "  if (USE_B) begin : gen_b\n"
                "    leaf u(y);\n"
                "  end else begin : gen_a\n"
                "    leaf u(y);\n"
                "  end\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("-GUSE_B=1\nleaf.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            self.assertIn("top.gen_b.u", analysis.instances_by_path)
            self.assertNotIn("top.gen_a.u", analysis.instances_by_path)
            ws = Path(td) / "ws"
            res = transform_design(analysis, TransformConfig(dummy=["top.gen_b.u"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_t07_relative_include_and_file_local_define_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            rtl_dir = root / "rtl"
            rtl_dir.mkdir(parents=True)
            (rtl_dir / "mode.svh").write_text("localparam logic [7:0] VAL = 8'hab;\n", encoding="utf-8")
            (rtl_dir / "design.sv").write_text(
                "`define SZ 8\n"
                "`include \"mode.svh\"\n"
                "module leaf(output logic [`SZ-1:0] y); assign y = VAL; endmodule\n"
                "module top(output logic [`SZ-1:0] y0, output logic [`SZ-1:0] y1);\n"
                "  leaf u_keep(.y(y0));\n"
                "  leaf u_dum(.y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("rtl/design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            ws = Path(td) / "ws"
            res = transform_design(analysis, TransformConfig(dummy=["top.u_dum"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_t08_filelist_spaces_quoted_and_libfile_top_no_moddup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            # 1. Quoted path with space
            (root / "leaf.sv").write_text("module leaf(output logic y); assign y = 1'b1; endmodule\n", encoding="utf-8")
            (root / "top file.sv").write_text("module top(output logic y); leaf u(y); endmodule\n", encoding="utf-8")
            (root / "space.f").write_text('leaf.sv\n"top file.sv"\n', encoding="utf-8")
            a1 = analyze_project(root, "space.f", top_module="top")
            ws1 = Path(td) / "ws1"
            r1 = transform_design(a1, TransformConfig(dummy=["top.u"]), ws1, post_checker=verify_structural)
            self.assertTrue(r1.post_check["passed"], msg=str(r1.post_check))
            p1 = parse_filelist(Path(r1.rtl_f), ws1)
            self.assertTrue(any(Path(s).name == "top file.sv" or "top" in Path(s).name for s in p1.source_files))

            # 2. Top loaded via -v top.sv -> replaced without duplicate -v
            (root / "top_lib.sv").write_text("module top_lib(output logic y); leaf u(y); endmodule\n", encoding="utf-8")
            (root / "libtop.f").write_text("leaf.sv\n-v top_lib.sv\n", encoding="utf-8")
            a2 = analyze_project(root, "libtop.f", top_module="top_lib")
            ws2 = Path(td) / "ws2"
            r2 = transform_design(a2, TransformConfig(dummy=["top_lib.u"]), ws2, post_checker=verify_structural)
            self.assertTrue(r2.post_check["passed"], msg=str(r2.post_check))
            rtl_txt = Path(r2.rtl_f).read_text(encoding="utf-8")
            self.assertNotIn(f"-v {(root / 'top_lib.sv').resolve()}", rtl_txt)

    def test_t09_prune_unused_sources_preserves_instance_array(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "kept.sv").write_text("module leaf(input logic a, output logic y); assign y = a; endmodule\n", encoding="utf-8")
            (root / "target.sv").write_text("module target(input logic a, output logic y); assign y = ~a; endmodule\n", encoding="utf-8")
            (root / "top.sv").write_text(
                "module top(input logic a, output logic [1:0] yk, output logic yd);\n"
                "  leaf kept[1:0](.a(a), .y(yk));\n"
                "  target u_d(.a(a), .y(yd));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("kept.sv\ntarget.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            ws = Path(td) / "ws"
            res = transform_design(
                analysis,
                TransformConfig(dummy=["top.u_d"]),
                ws,
                prune_unused_sources=True,
                post_checker=verify_structural,
            )
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))
            rtl_txt = Path(res.rtl_f).read_text(encoding="utf-8")
            self.assertIn("kept.sv", rtl_txt)
            self.assertNotIn("target.sv", rtl_txt)

    def test_t10_input_digest_invalidates_stale_analysis_cache(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            proj_dir = Path(td) / "proj"
            proj_dir.mkdir()
            (proj_dir / "leaf.sv").write_text("module leaf(output logic y); assign y = 1'b1; endmodule\n", encoding="utf-8")
            top_f = proj_dir / "top.sv"
            top_f.write_text("module top(output logic y); leaf u(y); endmodule\n", encoding="utf-8")
            (proj_dir / "rtl.f").write_text("leaf.sv\ntop.sv\n", encoding="utf-8")

            mgr = _make_mgr(data_dir)
            proj = mgr.register_project({"name": "p", "project_root": str(proj_dir), "filelist": "rtl.f"})
            a1 = mgr._get_or_analyze(proj)
            self.assertIn("top.u", a1.instances_by_path)

            # Mutate top.sv on disk without calling rescan
            time.sleep(0.02)
            top_f.write_text("module top(output logic y); leaf new_u(y); endmodule\n", encoding="utf-8")
            a2 = mgr._get_or_analyze(proj)
            self.assertIn("top.new_u", a2.instances_by_path)
            self.assertNotIn("top.u", a2.instances_by_path)

    def test_t11_clock_reset_auto_detect_and_custom_dummy_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "sink.sv").write_text(
                "module sink(input logic clk, input logic rst_n, output logic q);\n"
                "  always_ff @(posedge clk or negedge rst_n) if (!rst_n) q <= 0; else q <= ~q;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top(input logic clk_a, input logic clk_b, input logic rst_b_n, output logic qa, output logic qb);\n"
                "  sink u_a(.clk(clk_a), .rst_n(rst_b_n), .q(qa));\n"
                "  sink u_b(.clk(clk_b), .rst_n(rst_b_n), .q(qb));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("sink.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            # Multi-clock auto-detect leaves async_group empty and reset clock empty
            det0 = detect_clocks_and_resets(analysis.root.ports)
            self.assertTrue(all(c["async_group"] == "" for c in det0["suggested_clocks"]))
            self.assertEqual(det0["suggested_resets"][0]["clock"], "")

            # Custom tie-off dummy produces hashed module name sink__fpga_dummy_<hash> -> clk_b must be inactive!
            ws = Path(td) / "ws"
            cfg = TransformConfig(
                dummy=["top.u_b"],
                tie_off_rules=[TieOffRule(port_pattern="^q$", value="1'b1")],
            )
            res = transform_design(analysis, cfg, ws)
            det1 = detect_clocks_and_resets(analysis.root.ports, rtl_f=res.rtl_f, top_module="top")
            cand = {c["port"]: c for c in det1["clock_candidates"]}
            self.assertTrue(cand["clk_a"]["active_in_run"])
            self.assertFalse(cand["clk_b"]["active_in_run"])

    def test_t12_non_zero_bit_range_overlap_per_bit_disconnect_and_timing_validation(self):
        ports = [
            PortInfo(name="clk", direction="In", type_str="logic", width_bits=1),
            PortInfo(name="bus", direction="Out", type_str="logic[15:8]", width_bits=8, range_left=15, range_right=8),
        ]
        # 1. bus[15] is valid, bus[0] is out-of-range
        v_ok = validate_constraints(
            ports,
            {"pin_assignments": [{"port": "bus[15]", "mode": "direct_xdc", "package_pin": "A1"}]},
        )
        self.assertTrue(v_ok["valid"], msg=str(v_ok))

        v_bad_idx = validate_constraints(
            ports,
            {"pin_assignments": [{"port": "bus[0]", "mode": "direct_xdc", "package_pin": "A1"}]},
        )
        self.assertFalse(v_bad_idx["valid"])

        # 2. Whole bus + bit overlap rejected
        v_overlap = validate_constraints(
            ports,
            {
                "pin_assignments": [
                    {"port": "bus", "mode": "direct_xdc", "package_pin": "A1"},
                    {"port": "bus[8]", "mode": "direct_xdc", "package_pin": "A2"},
                ]
            },
        )
        self.assertFalse(v_overlap["valid"])
        self.assertTrue(any(e["code"] == "PORT_BIT_OVERLAP" for e in v_overlap["errors"]))

        # 3. Invalid generated clock & io_delay rejected
        v_timing = validate_constraints(
            ports,
            {
                "clocks": [
                    {"name": "gclk", "port": "NO_PORT", "is_generated": True, "source_port": "NO_SRC", "divide_by": -1},
                ],
                "io_delays": [
                    {"port": "bus[8]", "kind": "output", "clock": "NO_CLK", "min_ns": 4.0, "max_ns": 1.0},
                ],
            },
        )
        self.assertFalse(v_timing["valid"])
        codes = {e["code"] for e in v_timing["errors"]}
        self.assertIn("INVALID_CLOCK_DIVIDE_BY", codes)
        self.assertIn("UNKNOWN_IO_DELAY_CLOCK", codes)
        self.assertIn("INVALID_IO_DELAY_RANGE", codes)

        # 4. Per-bit disconnect_unassigned emits bus[15]..bus[9] when only bus[8] is assigned
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "top.sv").write_text("module top(input logic clk, output logic [15:8] bus); assign bus = 8'h0; endmodule\n", encoding="utf-8")
            (root / "rtl.f").write_text("top.sv\n", encoding="utf-8")
            fake_phd = Path(td) / "hw.phd"
            fake_phd.write_text("<phd/>\n", encoding="utf-8")
            prep = prepare_vps_workspace(
                Path(td) / "ws",
                "top",
                root / "rtl.f",
                [p.to_dict() for p in ports],
                {
                    "clocks": [{"name": "clk", "port": "clk", "freq_mhz": 50.0}],
                    "pin_assignments": [{"port": "bus[8]", "mode": "phd_protocol", "protocol_pin": "RA0_MB0_FA1/P/p0"}],
                },
                options={"phd_path": str(fake_phd), "unassigned_port_policy": "disconnect_unassigned"},
            )
            self.assertEqual(
                prep["auto_disconnected_ports"],
                [f"bus[{b}]" for b in range(15, 8, -1)],
            )
            rdc_txt = (Path(td) / "ws" / "vps_build" / "top.rdc").read_text(encoding="utf-8")
            self.assertIn("set_port_assignment [get_ports {bus[15]}] -disconnect", rdc_txt)
            self.assertNotIn("set_port_assignment [get_ports {bus[8]}] -disconnect", rdc_txt)

    def test_t13_pdi_slot_filtering_stale_invalidation_and_empty_package_failure(self):
        with tempfile.TemporaryDirectory() as td:
            # 1. Multi-slot PDI filtering: FA2 newer than FA1 -> FA1 query must return FA1
            ws = Path(td) / "ws"
            gdir = ws / "vps_build" / "redcomp.out" / "outputs" / "generated_bitstreams"
            gdir.mkdir(parents=True)
            fa1 = gdir / "RA0_MB0_FA1.pdi"
            fa2 = gdir / "RA0_MB0_FA2.pdi"
            fa1.write_bytes(b"FA1_PDI_DATA")
            time.sleep(0.02)
            fa2.write_bytes(b"FA2_PDI_DATA")
            art1 = collect_vps_artifacts(ws / "vps_build", fpga_slot="RA0_MB0_FA1")
            self.assertIsNotNone(art1["pdi"])
            self.assertEqual(art1["pdi"]["name"], "RA0_MB0_FA1.pdi")
            # Missing slot FA3 must NOT fall back to FA2
            art3 = collect_vps_artifacts(ws / "vps_build", fpga_slot="RA0_MB0_FA3")
            self.assertIsNone(art3["pdi"])

            # 2. Empty package stage exiting 0 with no PDI must fail
            src = Path(td) / "src"
            src.mkdir()
            (src / "top.sv").write_text("module top(input logic clk, output logic y); assign y = clk; endmodule\n", encoding="utf-8")
            (src / "rtl.f").write_text("top.sv\n", encoding="utf-8")
            fake_phd = Path(td) / "hw.phd"
            fake_phd.write_text("<phd/>\n", encoding="utf-8")
            st_empty = run_vps_flow(
                workspace_dir=Path(td) / "ws_empty",
                top_module="top",
                rtl_f=src / "rtl.f",
                top_ports=[{"name": "clk", "direction": "In", "type_str": "logic", "width_bits": 1}],
                constraints_config={"clocks": [{"name": "clk", "port": "clk", "freq_mhz": 50.0}]},
                options={"target_stage": "package", "start_stage": "package", "phd_path": str(fake_phd)},
                cmd_runner=lambda *a, **kw: 0,
            )
            self.assertEqual(st_empty["status"], "failed")
            self.assertIn("no valid PDI", st_empty["error"])

            # 3. Failed rebuild invalidates prior pdi_ready and blocks push-image
            mgr = _make_mgr(Path(td) / "data")
            proj = mgr.register_project({"name": "p", "project_root": str(src), "filelist": "rtl.f"})
            rid = mgr.generate_workspace(proj["id"], {"dummy": []})["run_id"]
            phase = {"fail": False}

            def _runner(sid, cmd, cwd, lp, cev, on_log):
                lp.write_text("ok\n", encoding="utf-8")
                if phase["fail"] and sid == "spnr":
                    return 1
                if sid == "package":
                    gd = cwd / "redcomp.out" / "outputs" / "generated_bitstreams"
                    gd.mkdir(parents=True, exist_ok=True)
                    (gd / "RA0_MB0_FA1.pdi").write_bytes(b"VALID_PDI")
                    (cwd / "redcomp.out" / "outputs" / "hardware.red22.cfg").write_text("ok\n", encoding="utf-8")
                return 0

            mgr._vps_cmd_runner = _runner
            j1 = mgr.start_vps_build(rid, {"target_stage": "package", "start_stage": "spnr", "phd_path": str(fake_phd)})
            for _ in range(50):
                snap = mgr.get_vps_job(j1["job_id"])
                if snap["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)
            self.assertEqual(snap["status"], "completed")
            self.assertEqual(mgr.get_run(rid)["build_artifacts"]["status"], "pdi_ready")

            # Now fail rebuild -> pdi_ready MUST be invalidated
            phase["fail"] = True
            j2 = mgr.start_vps_build(rid, {"target_stage": "package", "start_stage": "spnr", "phd_path": str(fake_phd)})
            for _ in range(50):
                snap2 = mgr.get_vps_job(j2["job_id"])
                if snap2["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)
            self.assertEqual(snap2["status"], "failed")
            self.assertEqual(mgr.get_run(rid)["build_artifacts"]["status"], "build_failed")
            self.assertIsNone(mgr.get_run(rid)["build_artifacts"].get("pdi"))
            with self.assertRaises(BadRequestError):
                mgr.package_run_to_image_repo(rid, fpga_manager=None)

    def test_t14_shadowed_nested_genvar_rejected_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "design.sv").write_text(
                "module leaf(output wire y); assign y = 1'b1; endmodule\n"
                "module top(output wire [3:0] y);\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : g\n"
                "    for (genvar i = 0; i < 2; i = i + 1) begin : h\n"
                "      leaf u(y[2*0 + i]);\n"
                "    end\n"
                "  end\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            val = validate_config(analysis, TransformConfig(dummy=["top.g[0].h[1].u"]))
            self.assertFalse(val.valid)
            self.assertTrue(any(e.code == "SHADOWED_GENVAR_UNSUPPORTED" for e in val.errors))

    def test_t15_no_dummy_tie_macro_conflict_detected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            (root / "design.sv").write_text(
                "module leaf(output logic y); assign y = 1'b0; endmodule\n"
                "module top(output logic y); leaf u(y); endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("+define+FPGA_CENTER_NO_DUMMY_TIE\ndesign.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            cfg = TransformConfig(
                dummy=["top.u"],
                tie_off_rules=[TieOffRule(port_pattern="^y$", value="1'b1")],
            )
            res = transform_design(analysis, cfg, Path(td) / "ws", post_checker=verify_structural)
            self.assertFalse(res.post_check["passed"])
            self.assertTrue(any("FPGA_CENTER_NO_DUMMY_TIE" in e for e in res.post_check["errors"]))

    def test_t16_concurrent_vps_start_single_winner(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.mkdir()
            (src / "top.sv").write_text("module top(input logic clk, output logic y); assign y = clk; endmodule\n", encoding="utf-8")
            (src / "rtl.f").write_text("top.sv\n", encoding="utf-8")
            fake_phd = Path(td) / "hw.phd"
            fake_phd.write_text("<phd/>\n", encoding="utf-8")

            mgr = _make_mgr(Path(td) / "data")
            hold = threading.Event()

            def _slow_runner(sid, cmd, cwd, lp, cev, on_log):
                hold.wait(timeout=3.0)
                return 0

            mgr._vps_cmd_runner = _slow_runner
            proj = mgr.register_project({"name": "p", "project_root": str(src), "filelist": "rtl.f"})
            rid = mgr.generate_workspace(proj["id"], {"dummy": []})["run_id"]

            barrier = threading.Barrier(2)
            results = []
            errors = []

            def _worker():
                barrier.wait()
                try:
                    j = mgr.start_vps_build(rid, {"target_stage": "analyze", "phd_path": str(fake_phd)})
                    results.append(j["job_id"])
                except ConflictError as exc:
                    errors.append(str(exc))

            t1 = threading.Thread(target=_worker)
            t2 = threading.Thread(target=_worker)
            t1.start()
            t2.start()
            t1.join(timeout=5.0)
            t2.join(timeout=5.0)
            hold.set()
            self.assertEqual(len(results), 1)
            self.assertEqual(len(errors), 1)
            for _ in range(60):
                if mgr.get_vps_job(results[0])["status"] in ("completed", "failed", "cancelled"):
                    break
                time.sleep(0.05)

    def test_t21_concurrent_verify_jobs_use_isolated_workdirs(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.mkdir()
            (src / "top.sv").write_text("module top(input logic a, output logic y); assign y = a; endmodule\n", encoding="utf-8")
            (src / "rtl.f").write_text("top.sv\n", encoding="utf-8")

            seen_dirs = []
            seen_lock = threading.Lock()
            barrier = threading.Barrier(2)

            def _fake_verify(**kwargs):
                with seen_lock:
                    seen_dirs.append(str(kwargs["work_dir"]))
                barrier.wait(timeout=3.0)
                return VerifyResult(
                    passed=True,
                    simulator="verilator",
                    mode="elab",
                    duration_s=0.01,
                    summary="ok",
                )

            mgr = _make_mgr(Path(td) / "data", verifier_fn=_fake_verify)
            proj = mgr.register_project({"name": "p", "project_root": str(src), "filelist": "rtl.f"})
            rid = mgr.generate_workspace(proj["id"], {"dummy": []})["run_id"]

            j1 = mgr.start_verify(rid, {"mode": "elab", "simulator": "verilator"})
            j2 = mgr.start_verify(rid, {"mode": "elab", "simulator": "verilator"})
            for _ in range(60):
                if (
                    mgr.get_job(j1["job_id"])["status"] == "completed"
                    and mgr.get_job(j2["job_id"])["status"] == "completed"
                ):
                    break
                time.sleep(0.05)
            self.assertEqual(len(seen_dirs), 2)
            self.assertNotEqual(seen_dirs[0], seen_dirs[1])
            self.assertIn(j1["job_id"], seen_dirs[0] + seen_dirs[1])
            self.assertIn(j2["job_id"], seen_dirs[0] + seen_dirs[1])


if __name__ == "__main__":
    unittest.main()
