from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


class TestFilelistParser(unittest.TestCase):
    def test_parses_options_comments_env_and_nested_f_vs_F(self):
        from rtl_engine.filelist import parse_filelist

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "inc1").mkdir()
            (root / "inc2").mkdir()
            (root / "libdir").mkdir()
            (root / "rtl").mkdir()
            (root / "sub").mkdir()
            (root / "sub" / "local_inc").mkdir()

            pkg = root / "rtl" / "my_pkg.sv"
            pkg.write_text("package my_pkg; endpackage\n", encoding="utf-8")
            m_a = root / "rtl" / "a.sv"
            m_a.write_text("module a; endmodule\n", encoding="utf-8")
            m_b = root / "sub" / "b.sv"
            m_b.write_text("module b; endmodule\n", encoding="utf-8")
            m_top = root / "rtl" / "top.sv"
            m_top.write_text("module top; endmodule\n", encoding="utf-8")

            # -f resolves internal paths relative to project_root
            (root / "sub" / "rel_f.f").write_text(
                "// line comment\n"
                "rtl/a.sv /* inline comment */\n",
                encoding="utf-8",
            )
            # -F resolves internal paths relative to sub/
            (root / "sub" / "rel_F.F").write_text(
                "# hash comment\n"
                "+incdir+local_inc\n"
                "b.sv\n",
                encoding="utf-8",
            )
            (root / "top.f").write_text(
                "+incdir+inc1+inc2\n"
                "+define+ENABLE_X\n"
                "+define+WIDTH=16\n"
                "+libext+.v+.sv\n"
                "-y libdir\n"
                "$MY_RTL_DIR/my_pkg.sv\n"
                "-f sub/rel_f.f\n"
                "-F sub/rel_F.F\n"
                "rtl/a.sv\n"  # duplicate should be deduplicated preserving first occurrence
                "rtl/top.sv\n",
                encoding="utf-8",
            )

            plan = parse_filelist(
                root / "top.f",
                root,
                env={"MY_RTL_DIR": str(root / "rtl")},
            )

            self.assertEqual(plan.project_root, str(root.resolve()))
            self.assertEqual(
                plan.incdirs,
                [
                    str((root / "inc1").resolve()),
                    str((root / "inc2").resolve()),
                    str((root / "sub" / "local_inc").resolve()),
                ],
            )
            self.assertEqual(plan.defines, [("ENABLE_X", None), ("WIDTH", "16")])
            self.assertEqual(plan.libext, [".v", ".sv"])
            self.assertEqual(plan.libdirs, [str((root / "libdir").resolve())])
            self.assertEqual(
                plan.source_files,
                [
                    str(pkg.resolve()),
                    str(m_a.resolve()),
                    str(m_b.resolve()),
                    str(m_top.resolve()),
                ],
            )

    def test_rejects_circular_filelist_include(self):
        from rtl_engine.filelist import parse_filelist
        from rtl_engine.models import FilelistError

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.f").write_text("-f b.f\n", encoding="utf-8")
            (root / "b.f").write_text("-f a.f\n", encoding="utf-8")

            with self.assertRaises(FilelistError) as ctx:
                parse_filelist(root / "a.f", root)
            self.assertIn("circular", str(ctx.exception).lower())

    def test_write_relocated_filelist_preserves_order_and_substitutes_files(self):
        from rtl_engine.filelist import parse_filelist, write_relocated_filelist

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "inc").mkdir()
            pkg = root / "pkg.sv"
            pkg.write_text("package p; endpackage\n", encoding="utf-8")
            leaf = root / "leaf.sv"
            leaf.write_text("module leaf; endmodule\n", encoding="utf-8")
            top = root / "top.sv"
            top.write_text("module top; endmodule\n", encoding="utf-8")
            (root / "rtl.f").write_text(
                "+incdir+inc\n+define+FOO=1\npkg.sv\nleaf.sv\ntop.sv\n",
                encoding="utf-8",
            )

            plan = parse_filelist(root / "rtl.f", root)
            out_dir = root / "out"
            out_dir.mkdir()
            dummy_sv = out_dir / "leaf__fpga_dummy.sv"
            dummy_sv.write_text("module leaf__fpga_dummy; endmodule\n", encoding="utf-8")
            mod_top = out_dir / "top.sv"
            mod_top.write_text("module top; endmodule\n", encoding="utf-8")

            out_f = write_relocated_filelist(
                out_dir / "rtl.f",
                plan,
                extra_before_top=[dummy_sv],
                file_replacements={str(top.resolve()): str(mod_top.resolve())},
            )
            lines = [ln.strip() for ln in out_f.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(lines[0], f"+incdir+{(root / 'inc').resolve()}")
            self.assertEqual(lines[1], "+define+FOO=1")
            src_lines = lines[2:]
            self.assertEqual(
                src_lines,
                [
                    str(pkg.resolve()),
                    str(leaf.resolve()),
                    str(dummy_sv.resolve()),
                    str(mod_top.resolve()),
                ],
            )


class TestAnalyzer(unittest.TestCase):
    def test_elaborates_hierarchy_params_generate_ifdef_package_and_shared_file(self):
        from rtl_engine.analyzer import analyze_project

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "inc").mkdir()
            (root / "inc" / "defs.svh").write_text("`define MY_TAG 8'h5A\n", encoding="utf-8")
            (root / "pkg.sv").write_text(
                "package test_pkg;\n  localparam logic [7:0] BASE = 8'h20;\nendpackage\n",
                encoding="utf-8",
            )
            (root / "shared.sv").write_text(
                "module lane #(parameter logic [7:0] ID = 0, parameter bit INV = 0) (\n"
                "  input logic clk, input logic d, output logic q, output logic [7:0] tag\n"
                ");\n"
                "  assign q = INV ? ~d : d;\n"
                "  assign tag = test_pkg::BASE + ID;\n"
                "endmodule\n\n"
                "module aux_blk (input logic [7:0] a, output logic [7:0] y);\n"
                "  assign y = a;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "opt_blk.sv").write_text(
                "`include \"defs.svh\"\n"
                "module opt_blk (output logic [7:0] o);\n"
                "  assign o = `MY_TAG;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "sub.sv").write_text(
                "module sub (input logic clk, input logic [1:0] d, output logic [1:0] q, output logic [7:0] t0, output logic [7:0] t1);\n"
                "  logic [7:0] tags [0:1];\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : gen_lane\n"
                "    lane #(.ID(i + 1), .INV(i[0])) u_l (.clk(clk), .d(d[i]), .q(q[i]), .tag(tags[i]));\n"
                "  end\n"
                "  assign t0 = tags[0];\n"
                "  assign t1 = tags[1];\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic clk, input logic [1:0] d, output logic [1:0] q, output logic [7:0] t0, output logic [7:0] t1, output logic [7:0] aux_o, output logic [7:0] opt_o);\n"
                "  sub u_sub (.clk(clk), .d(d), .q(q), .t0(t0), .t1(t1));\n"
                "  aux_blk u_aux (.a(8'h11), .y(aux_o));\n"
                "`ifdef ENABLE_OPT\n"
                "  opt_blk u_opt (.o(opt_o));\n"
                "`else\n"
                "  assign opt_o = 8'h00;\n"
                "`endif\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text(
                "+incdir+inc\n+define+ENABLE_OPT\npkg.sv\nshared.sv\nopt_blk.sv\nsub.sv\ntop.sv\n",
                encoding="utf-8",
            )

            analysis = analyze_project(root, "rtl.f")
            self.assertEqual(analysis.top_module, "top")
            paths = set(analysis.instances_by_path.keys())
            self.assertIn("top.u_sub.gen_lane[0].u_l", paths)
            self.assertIn("top.u_sub.gen_lane[1].u_l", paths)
            self.assertIn("top.u_aux", paths)
            self.assertIn("top.u_opt", paths)

            l1 = analysis.instances_by_path["top.u_sub.gen_lane[1].u_l"]
            self.assertEqual(l1.module_name, "lane")
            self.assertEqual(len(l1.gen_frames), 1)
            self.assertEqual(l1.gen_frames[0].block_name, "gen_lane")
            self.assertEqual(l1.gen_frames[0].genvar_name, "i")
            self.assertEqual(l1.gen_frames[0].index_value, 1)
            self.assertIsNotNone(l1.inst_ref)
            self.assertFalse(l1.inst_ref.in_macro_expansion)
            param_map = {p.name: p.value for p in l1.parameters}
            self.assertIn("ID", param_map)
            self.assertIn("INV", param_map)

            # Shared source file detection
            self.assertTrue(analysis.module_defs["lane"].shared_file)
            self.assertTrue(analysis.module_defs["aux_blk"].shared_file)
            self.assertIn("aux_blk", analysis.module_defs["lane"].sibling_modules)

            # Inactive ifdef branch must NOT appear
            (root / "rtl_no_opt.f").write_text(
                "+incdir+inc\npkg.sv\nshared.sv\nopt_blk.sv\nsub.sv\ntop.sv\n",
                encoding="utf-8",
            )
            analysis_no_opt = analyze_project(root, "rtl_no_opt.f", top_module="top")
            self.assertNotIn("top.u_opt", analysis_no_opt.instances_by_path)

    def test_auto_detects_single_top_and_errors_on_ambiguous_top(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import AnalysisError

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "m1.sv").write_text("module m1 (output logic y); assign y = 1'b0; endmodule\n", encoding="utf-8")
            (root / "m2.sv").write_text("module m2 (output logic y); assign y = 1'b1; endmodule\n", encoding="utf-8")
            (root / "rtl.f").write_text("m1.sv\nm2.sv\n", encoding="utf-8")

            with self.assertRaises(AnalysisError) as ctx:
                analyze_project(root, "rtl.f")
            self.assertEqual(set(ctx.exception.candidates), {"m1", "m2"})

            chosen = analyze_project(root, "rtl.f", top_module="m2")
            self.assertEqual(chosen.top_module, "m2")

    def test_flags_unsupported_constructs_interface_instance_array_and_macro_inst(self):
        from rtl_engine.analyzer import analyze_project

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "design.sv").write_text(
                "`define MAKE_LEAF(INST, I, O) leaf INST (.a(I), .y(O));\n"
                "interface simple_if; logic sig; modport mp(output sig); endinterface\n"
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module if_leaf (simple_if.mp bus); assign bus.sig = 1'b0; endmodule\n"
                "module top (input logic [1:0] a, output logic [1:0] y, output logic ym);\n"
                "  simple_if u_bus();\n"
                "  if_leaf u_if (.bus(u_bus.mp));\n"
                "  leaf u_arr [0:1] (.a(a), .y(y));\n"
                "  `MAKE_LEAF(u_mac, a[0], ym)\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            self.assertIn("INTERFACE_PORT", analysis.instances_by_path["top.u_if"].unsupported_reasons)
            arr_nodes = [n for p, n in analysis.instances_by_path.items() if "u_arr" in p]
            self.assertTrue(len(arr_nodes) >= 1)
            self.assertTrue(all("INSTANCE_ARRAY" in n.unsupported_reasons for n in arr_nodes))
            self.assertIn("MACRO_INSTANTIATION", analysis.instances_by_path["top.u_mac"].unsupported_reasons)


class TestValidator(unittest.TestCase):
    def _build_basic_analysis(self, root: Path):
        from rtl_engine.analyzer import analyze_project

        (root / "design.sv").write_text(
            "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
            "module sub (input logic a0, input logic a1, output logic y0, output logic y1);\n"
            "  leaf u_a (.a(a0), .y(y0));\n"
            "  leaf u_b (.a(a1), .y(y1));\n"
            "endmodule\n"
            "module top (input logic a0, input logic a1, output logic y0, output logic y1);\n"
            "  sub u_sub (.a0(a0), .a1(a1), .y0(y0), .y1(y1));\n"
            "endmodule\n",
            encoding="utf-8",
        )
        (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
        return analyze_project(root, "rtl.f", top_module="top")

    def test_accepts_valid_leaf_and_keep_parent_dummy_child(self):
        from rtl_engine.models import TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            analysis = self._build_basic_analysis(Path(td))
            res = validate_config(
                analysis,
                TransformConfig(keep=["top.u_sub"], dummy=["top.u_sub.u_b"]),
            )
            self.assertTrue(res.valid)
            self.assertEqual(res.errors, [])
            self.assertEqual(res.effective_dummy, ["top.u_sub.u_b"])

    def test_rejects_unknown_path_top_dummy_and_direct_conflict(self):
        from rtl_engine.models import TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            analysis = self._build_basic_analysis(Path(td))
            res_unk = validate_config(analysis, TransformConfig(dummy=["top.u_missing"]))
            self.assertFalse(res_unk.valid)
            self.assertEqual(res_unk.errors[0].code, "UNKNOWN_PATH")

            res_top = validate_config(analysis, TransformConfig(dummy=["top"]))
            self.assertFalse(res_top.valid)
            self.assertEqual(res_top.errors[0].code, "TOP_CANNOT_BE_DUMMY")

            res_dir = validate_config(
                analysis,
                TransformConfig(dummy=["top.u_sub.u_a"], keep=["top.u_sub.u_a"]),
            )
            self.assertFalse(res_dir.valid)
            self.assertEqual(res_dir.errors[0].code, "DIRECT_CONFLICT")

    def test_rejects_parent_dummy_with_child_keep_conflict(self):
        from rtl_engine.models import TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            analysis = self._build_basic_analysis(Path(td))
            res = validate_config(
                analysis,
                TransformConfig(dummy=["top.u_sub"], keep=["top.u_sub.u_a"]),
            )
            self.assertFalse(res.valid)
            self.assertTrue(any(e.code == "PARENT_CHILD_CONFLICT" for e in res.errors))
            conflict = [e for e in res.errors if e.code == "PARENT_CHILD_CONFLICT"][0]
            self.assertEqual(conflict.paths, ["top.u_sub", "top.u_sub.u_a"])

    def test_normalizes_redundant_descendant_dummy_with_warning(self):
        from rtl_engine.models import TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            analysis = self._build_basic_analysis(Path(td))
            res = validate_config(
                analysis,
                TransformConfig(dummy=["top.u_sub", "top.u_sub.u_a"]),
            )
            self.assertTrue(res.valid)
            self.assertEqual(res.effective_dummy, ["top.u_sub"])
            self.assertTrue(any(w.code == "REDUNDANT_DUMMY" for w in res.warnings))

    def test_rejects_unsupported_constructs_only_when_targeted(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "design.sv").write_text(
                "`define MAKE_LEAF(INST, I, O) leaf INST (.a(I), .y(O));\n"
                "interface simple_if; logic sig; modport mp(output sig); endinterface\n"
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module if_leaf (simple_if.mp bus); assign bus.sig = 1'b0; endmodule\n"
                "module top (input logic [1:0] a, output logic [1:0] y, output logic ym, output logic yn);\n"
                "  simple_if u_bus();\n"
                "  if_leaf u_if (.bus(u_bus.mp));\n"
                "  leaf u_arr [0:1] (.a(a), .y(y));\n"
                "  `MAKE_LEAF(u_mac, a[0], ym)\n"
                "  leaf u_normal (.a(a[1]), .y(yn));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")

            # Normal instance can still be dummied cleanly
            ok = validate_config(analysis, TransformConfig(dummy=["top.u_normal"]))
            self.assertTrue(ok.valid)

            # Targeting any unsupported construct fails cleanly
            for target in ("top.u_if", "top.u_arr[0]", "top.u_mac"):
                bad = validate_config(analysis, TransformConfig(dummy=[target]))
                self.assertFalse(bad.valid, msg=f"Expected rejection for {target}")
                self.assertTrue(any(e.code == "UNSUPPORTED_CONSTRUCT" for e in bad.errors))

    def test_rejects_invalid_tie_off_regex(self):
        from rtl_engine.models import TieOffRule, TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            analysis = self._build_basic_analysis(Path(td))
            res = validate_config(
                analysis,
                TransformConfig(
                    dummy=["top.u_sub.u_a"],
                    tie_off_rules=[TieOffRule(port_pattern="[invalid(", value="1'b1")],
                ),
            )
            self.assertFalse(res.valid)
            self.assertTrue(any(e.code == "INVALID_TIE_OFF_RULE" for e in res.errors))


class TestDummyGen(unittest.TestCase):
    def test_default_and_scoped_tie_off_rules(self):
        from rtl_engine.dummy_gen import dummy_module_name, resolve_port_tie_offs
        from rtl_engine.models import PortInfo, TieOffRule

        ports = [
            PortInfo(name="clk", direction="In", type_str="logic"),
            PortInfo(name="prdata", direction="Out", type_str="logic[31:0]", width_bits=32),
            PortInfo(name="pready", direction="Out", type_str="logic", width_bits=1),
            PortInfo(name="pad_io", direction="InOut", type_str="logic", width_bits=1),
        ]
        # Default tie-offs
        default_ties, is_def = resolve_port_tie_offs("top.u_apb", ports, [])
        self.assertTrue(is_def)
        self.assertEqual(default_ties, {"prdata": "'0", "pready": "'0", "pad_io": "'z"})
        self.assertEqual(dummy_module_name("apb_slave", default_ties, is_def), "apb_slave__fpga_dummy")

        # Scoped rules: xspi overrides global pready=1'b1 with 1'b0
        rules = [
            TieOffRule(port_pattern=r"^pready$", value="1'b0", instance_pattern="*u_xspi*"),
            TieOffRule(port_pattern=r"^pready$", value="1'b1", instance_pattern="*"),
        ]
        apb_ties, apb_def = resolve_port_tie_offs("top.u_apb0", ports, rules)
        xspi_ties, xspi_def = resolve_port_tie_offs("top.u_xspi", ports, rules)
        self.assertFalse(apb_def)
        self.assertFalse(xspi_def)
        self.assertEqual(apb_ties["pready"], "1'b1")
        self.assertEqual(xspi_ties["pready"], "1'b0")
        name_apb = dummy_module_name("apb_slave", apb_ties, apb_def)
        name_xspi = dummy_module_name("apb_slave", xspi_ties, xspi_def)
        self.assertNotEqual(name_apb, name_xspi)
        self.assertTrue(name_apb.startswith("apb_slave__fpga_dummy_"))

    def test_generates_ansi_dummy_preserving_params_includes_and_tie_guard(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.dummy_gen import generate_dummy_module, resolve_port_tie_offs

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "defs.svh").write_text("`define D_SIG 8'hAA\n", encoding="utf-8")
            (root / "m.sv").write_text(
                '`include "defs.svh"\n'
                "module blk #(parameter logic [7:0] ID = 8'd1) (\n"
                "  input logic clk,\n"
                "  output logic [7:0] dout,\n"
                "  output logic [7:0] sig\n"
                ");\n"
                "  always_ff @(posedge clk) dout <= ID;\n"
                "  assign sig = `D_SIG;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("+incdir+.\nm.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="blk")
            mdef = analysis.module_defs["blk"]
            ties, _ = resolve_port_tie_offs("blk", mdef.ports, [])
            code = generate_dummy_module(mdef, "blk__fpga_dummy", ties)

            self.assertIn('`include "defs.svh"', code)
            self.assertIn("module blk__fpga_dummy #(parameter logic [7:0] ID = 8'd1)", code)
            self.assertIn("`ifndef FPGA_CENTER_NO_DUMMY_TIE", code)
            self.assertIn("assign dout = '0;", code)
            self.assertIn("assign sig = '0;", code)
            self.assertNotIn("always_ff", code)

            # Verify generated SV parses and elaborates cleanly with pyslang
            (root / "blk__fpga_dummy.sv").write_text(code, encoding="utf-8")
            (root / "dummy.f").write_text("+incdir+.\nblk__fpga_dummy.sv\n", encoding="utf-8")
            check = analyze_project(root, "dummy.f", top_module="blk__fpga_dummy")
            self.assertEqual(check.top_module, "blk__fpga_dummy")

    def test_generates_non_ansi_dummy_from_resolved_ports(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.dummy_gen import generate_dummy_module, resolve_port_tie_offs

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "old.v").write_text(
                "module old_blk(clk, din, dout);\n"
                "  parameter W = 4;\n"
                "  input clk;\n"
                "  input [W-1:0] din;\n"
                "  output [W-1:0] dout;\n"
                "  assign dout = din;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("old.v\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="old_blk")
            mdef = analysis.module_defs["old_blk"]
            self.assertFalse(mdef.is_ansi)
            ties, _ = resolve_port_tie_offs("old_blk", mdef.ports, [])
            code = generate_dummy_module(mdef, "old_blk__fpga_dummy", ties)
            self.assertIn("module old_blk__fpga_dummy", code)
            self.assertIn("assign dout = '0;", code)

            (root / "old_dummy.sv").write_text(code, encoding="utf-8")
            (root / "d.f").write_text("old_dummy.sv\n", encoding="utf-8")
            check = analyze_project(root, "d.f", top_module="old_blk__fpga_dummy")
            self.assertEqual(check.top_module, "old_blk__fpga_dummy")

    def test_generates_dispatch_wrapper_selecting_keep_and_dummy_variants(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.dummy_gen import (
            generate_dispatch_wrapper,
            generate_dummy_module,
            resolve_port_tie_offs,
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "ch.sv").write_text(
                "module ch #(parameter logic [7:0] ID = 0, parameter logic [7:0] STEP = 1) (\n"
                "  input logic clk, input logic en, output logic [7:0] addr\n"
                ");\n"
                "  always_ff @(posedge clk) if (en) addr <= addr + STEP;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("ch.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="ch")
            mdef = analysis.module_defs["ch"]
            ties, _ = resolve_port_tie_offs("ch", mdef.ports, [])
            dummy_code = generate_dummy_module(mdef, "ch__fpga_dummy", ties)
            wrap_code = generate_dispatch_wrapper(
                mdef, "__fpga_sel_ch_1", ["ch", "ch__fpga_dummy"]
            )
            self.assertIn("parameter int FPGA_SEL = 0", wrap_code)
            self.assertIn("ch__fpga_dummy", wrap_code)

            (root / "ch_dummy.sv").write_text(dummy_code, encoding="utf-8")
            (root / "ch_wrap.sv").write_text(wrap_code, encoding="utf-8")
            (root / "all.f").write_text("ch.sv\nch_dummy.sv\nch_wrap.sv\n", encoding="utf-8")
            check = analyze_project(root, "all.f", top_module="__fpga_sel_ch_1")
            self.assertEqual(check.top_module, "__fpga_sel_ch_1")


class TestTransformer(unittest.TestCase):
    def test_repeated_instance_and_shared_source_file_isolation(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "shared.sv").write_text(
                "module u_mod #(parameter bit INV = 0) (input logic rx, output logic tx, output logic [7:0] sig);\n"
                "  assign tx = INV ? ~rx : rx;\n"
                "  assign sig = INV ? 8'hA2 : 8'hA1;\n"
                "endmodule\n"
                "module other_mod (input logic [7:0] a, output logic [7:0] y, output logic [7:0] sig);\n"
                "  assign y = a ^ 8'h5A;\n"
                "  assign sig = 8'hA4;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "periph.sv").write_text(
                "module periph (input logic rx0, input logic rx1, output logic tx0, output logic tx1,\n"
                "               input logic [7:0] a, output logic [7:0] y,\n"
                "               output logic [7:0] s0, output logic [7:0] s1, output logic [7:0] s2);\n"
                "  u_mod #(.INV(1'b0)) u0 (.rx(rx0), .tx(tx0), .sig(s0));\n"
                "  u_mod #(.INV(1'b1)) u1 (.rx(rx1), .tx(tx1), .sig(s1));\n"
                "  other_mod u2 (.a(a), .y(y), .sig(s2));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic rx0, input logic rx1, output logic tx0, output logic tx1,\n"
                "            input logic [7:0] a, output logic [7:0] y,\n"
                "            output logic [7:0] s0, output logic [7:0] s1, output logic [7:0] s2);\n"
                "  periph u_p (.rx0(rx0), .rx1(rx1), .tx0(tx0), .tx1(tx1), .a(a), .y(y), .s0(s0), .s1(s1), .s2(s2));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("shared.sv\nperiph.sv\ntop.sv\n", encoding="utf-8")

            before_snapshot = {p.name: p.read_bytes() for p in root.iterdir()}
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u_p.u1"]), ws)

            # Source tree untouched
            after_snapshot = {p.name: p.read_bytes() for p in root.iterdir()}
            self.assertEqual(before_snapshot, after_snapshot)

            # Re-elaborate generated workspace with pyslang
            gen_analysis = analyze_project(ws, res.rtl_f, top_module="top")
            self.assertEqual(gen_analysis.instances_by_path["top.u_p.u0"].module_name, "u_mod")
            self.assertEqual(gen_analysis.instances_by_path["top.u_p.u1"].module_name, "u_mod__fpga_dummy")
            self.assertEqual(gen_analysis.instances_by_path["top.u_p.u2"].module_name, "other_mod")

    def test_generate_for_partial_dummy_with_positional_params_preserves_paths(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "ch.sv").write_text(
                "module ch #(parameter logic [7:0] ID = 0, parameter logic [7:0] STEP = 1) (\n"
                "  input logic clk, output logic [7:0] sig\n"
                ");\n"
                "  assign sig = 8'hD0 + ID + STEP;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic clk, output logic [7:0] s0, output logic [7:0] s1);\n"
                "  logic [7:0] sigs [0:1];\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : gen_ch\n"
                "    localparam logic [7:0] CID = i;\n"
                "    localparam logic [7:0] CSTEP = i + 1;\n"
                "    ch #(CID, CSTEP) u_c (.clk(clk), .sig(sigs[i]));\n"
                "  end\n"
                "  assign s0 = sigs[0];\n"
                "  assign s1 = sigs[1];\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("ch.sv\ntop.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.gen_ch[1].u_c"]), ws)
            gen_analysis = analyze_project(ws, res.rtl_f, top_module="top")

            # Exact paths preserved; g_v0 selects original ch, g_v1 selects ch__fpga_dummy
            self.assertIn("top.gen_ch[0].u_c", gen_analysis.instances_by_path)
            self.assertIn("top.gen_ch[1].u_c", gen_analysis.instances_by_path)
            self.assertEqual(gen_analysis.instances_by_path["top.gen_ch[0].u_c.g_v0.u_impl"].module_name, "ch")
            self.assertEqual(gen_analysis.instances_by_path["top.gen_ch[1].u_c.g_v1.u_impl"].module_name, "ch__fpga_dummy")

    def test_multi_parent_cloning_isolates_sibling_subsystems(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "design.sv").write_text(
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module subsys (input logic a, output logic y);\n"
                "  leaf u_leaf (.a(a), .y(y));\n"
                "endmodule\n"
                "module top (input logic a0, input logic a1, output logic y0, output logic y1);\n"
                "  subsys u_s0 (.a(a0), .y(y0));\n"
                "  subsys u_s1 (.a(a1), .y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u_s0.u_leaf"]), ws)
            gen_analysis = analyze_project(ws, res.rtl_f, top_module="top")

            self.assertTrue(gen_analysis.instances_by_path["top.u_s0"].module_name.startswith("subsys__fpga_v"))
            self.assertEqual(gen_analysis.instances_by_path["top.u_s0.u_leaf"].module_name, "leaf__fpga_dummy")
            self.assertEqual(gen_analysis.instances_by_path["top.u_s1"].module_name, "subsys")
            self.assertEqual(gen_analysis.instances_by_path["top.u_s1.u_leaf"].module_name, "leaf")

    def test_comma_separated_multi_instance_split(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "design.sv").write_text(
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module top (input logic a0, input logic a1, output logic y0, output logic y1);\n"
                "  leaf u0 (.a(a0), .y(y0)), u1 (.a(a1), .y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u1"]), ws)
            gen_analysis = analyze_project(ws, res.rtl_f, top_module="top")

            self.assertEqual(gen_analysis.instances_by_path["top.u0"].module_name, "leaf")
            self.assertEqual(gen_analysis.instances_by_path["top.u1"].module_name, "leaf__fpga_dummy")

    def test_top_module_in_shared_file_preserves_sibling_module(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "all_in_one.sv").write_text(
                "module aux (input logic a, output logic y); assign y = ~a; endmodule\n"
                "module top (input logic a, output logic y0, output logic y1);\n"
                "  aux u0 (.a(a), .y(y0));\n"
                "  aux u1 (.a(a), .y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("all_in_one.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u1"]), ws)
            gen_analysis = analyze_project(ws, res.rtl_f, top_module="top")

            self.assertEqual(gen_analysis.instances_by_path["top.u0"].module_name, "aux")
            self.assertEqual(gen_analysis.instances_by_path["top.u1"].module_name, "aux__fpga_dummy")

    def test_validation_failure_raises_without_creating_workspace(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig, ValidationError
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws_should_not_exist"
            (root / "d.sv").write_text(
                "module leaf (output logic y); assign y = 1'b1; endmodule\n"
                "module sub (output logic y); leaf u_l (.y(y)); endmodule\n"
                "module top (output logic y); sub u_s (.y(y)); endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("d.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            with self.assertRaises(ValidationError):
                transform_design(analysis, TransformConfig(dummy=["top.u_s"], keep=["top.u_s.u_l"]), ws)
            self.assertFalse(ws.exists())


class TestVerifier(unittest.TestCase):
    def test_detect_tools_reports_pyslang(self):
        from rtl_engine.verifier import detect_tools

        info = detect_tools()
        self.assertTrue(info["pyslang"]["available"])
        self.assertIn("verilator", info)
        self.assertIn("vcs", info)

    def test_verify_structural_confirms_top_ports_dummy_binding_and_kept_params(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "blk.sv").write_text(
                "module blk #(parameter logic [7:0] ID = 1) (input logic a, output logic [7:0] y);\n"
                "  assign y = a ? ID : 8'h00;\n"
                "endmodule\n"
                "module top (input logic a, output logic [7:0] y0, output logic [7:0] y1);\n"
                "  blk #(.ID(8'h11)) u0 (.a(a), .y(y0));\n"
                "  blk #(.ID(8'h22)) u1 (.a(a), .y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("blk.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u1"]), ws)
            chk = verify_structural(analysis, res)
            self.assertTrue(chk["passed"], msg=str(chk))
            self.assertTrue(chk["top_ports_match"])
            self.assertEqual(chk["verified_dummy_count"], 1)
            self.assertGreaterEqual(chk["verified_kept_leaves"], 1)

    def test_verilator_elab_and_sim_if_available(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import detect_tools, verify_workspace

        tools = detect_tools()
        if not tools["verilator"]["available"]:
            self.skipTest("Verilator not accessible in this sandbox")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "leaf.sv").write_text(
                "module leaf (input logic a, output logic [7:0] sig);\n"
                "  assign sig = a ? 8'h5A : 8'hA5;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic a, output logic [7:0] s0, output logic [7:0] s1);\n"
                "  leaf u0 (.a(a), .sig(s0));\n"
                "  leaf u1 (.a(a), .sig(s1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "tb.sv").write_text(
                "`timescale 1ns/1ps\n"
                "module tb;\n"
                "  logic a = 1;\n"
                "  logic [7:0] s0, s1;\n"
                "  top dut (.a(a), .s0(s0), .s1(s1));\n"
                "  initial begin\n"
                "    #10;\n"
                "    if (s0 !== 8'h5A) $fatal(1, \"s0 mismatch\");\n"
                "    if (s1 !== 8'h00) $fatal(1, \"s1 not dummy\");\n"
                "    $display(\"PASS_MINI\");\n"
                "    $finish;\n"
                "  end\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("leaf.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u1"]), ws)

            elab = verify_workspace(res.rtl_f, "top", mode="elab", simulator="verilator", work_dir=ws)
            self.assertTrue(elab.passed, msg=elab.compile_log)

            sim = verify_workspace(
                res.rtl_f,
                "top",
                mode="sim",
                simulator="verilator",
                sim_tb_files=[str(root / "tb.sv")],
                sim_top="tb",
                work_dir=ws,
            )
            self.assertTrue(sim.passed, msg=sim.compile_log + "\n" + sim.sim_log)
            self.assertIn("PASS_MINI", sim.sim_log)


class TestReviewFindings(unittest.TestCase):
    def test_utf8_multibyte_comments_preserve_exact_ast_slicing(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "leaf.sv").write_text(
                "// 中文注释：叶子模块 — 版权 © 2026\n"
                "module leaf #(parameter int W = 8) (input logic [W-1:0] a, output logic [W-1:0] y);\n"
                "  assign y = a;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "// 中文注释：顶层模块 — 包含多字节 UTF-8 字符\n"
                "module top (input logic [7:0] a, output logic [7:0] y0, output logic [7:0] y1);\n"
                "  // 实例一\n"
                "  leaf #(.W(8)) u0 (.a(a), .y(y0));\n"
                "  // 实例二\n"
                "  leaf #(.W(8)) u1 (.a(a), .y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("leaf.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u1"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_comma_separated_multi_instance_inside_generate_for(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "design.sv").write_text(
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module top (input logic [1:0] a, output logic [1:0] y0, output logic [1:0] y1);\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : g\n"
                "    leaf u0 (.a(a[i]), .y(y0[i])), u1 (.a(a[i]), .y(y1[i]));\n"
                "  end\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.g[1].u1"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_cloned_parent_with_labeled_endmodule(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "design.sv").write_text(
                "module leaf (input logic a, output logic y); assign y = a; endmodule : leaf\n"
                "module subsys (input logic a, output logic y);\n"
                "  leaf u_leaf (.a(a), .y(y));\n"
                "endmodule : subsys\n"
                "module top (input logic a0, input logic a1, output logic y0, output logic y1);\n"
                "  subsys u_s0 (.a(a0), .y(y0));\n"
                "  subsys u_s1 (.a(a1), .y(y1));\n"
                "endmodule : top\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u_s0.u_leaf"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_non_leaf_subsystem_in_generate_for_passes_verify_structural(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "design.sv").write_text(
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module sub (input logic a, output logic y); leaf u_l (.a(a), .y(y)); endmodule\n"
                "module top (input logic [1:0] a, output logic [1:0] y);\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : g\n"
                "    sub u_sub (.a(a[i]), .y(y[i]));\n"
                "  end\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.g[1].u_sub"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_ansi_header_with_package_import_and_unpacked_array_output(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "pkg.sv").write_text("package myp; typedef logic [7:0] byte_t; endpackage\n", encoding="utf-8")
            (root / "leaf.sv").write_text(
                "module leaf import myp::*; (input byte_t a, output byte_t y [0:1]);\n"
                "  assign y[0] = a; assign y[1] = ~a;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top import myp::*; (input byte_t a [0:1], output byte_t y0 [0:1], output byte_t y1 [0:1]);\n"
                "  byte_t tmp [0:1][0:1];\n"
                "  for (genvar i = 0; i < 2; i = i + 1) begin : g\n"
                "    leaf u_l (.a(a[i]), .y(tmp[i]));\n"
                "  end\n"
                "  assign y0 = tmp[0]; assign y1 = tmp[1];\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("pkg.sv\nleaf.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.g[1].u_l"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))

    def test_included_instantiation_rejected_cleanly(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.validator import validate_config

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "insts.svh").write_text("leaf u_inc (.a(a), .y(y));\n", encoding="utf-8")
            (root / "top.sv").write_text(
                "module leaf (input logic a, output logic y); assign y = a; endmodule\n"
                "module top (input logic a, output logic y);\n"
                '`include "insts.svh"\n'
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("+incdir+.\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            val = validate_config(analysis, TransformConfig(dummy=["top.u_inc"]))
            self.assertFalse(val.valid)
            self.assertTrue(any(e.code == "UNSUPPORTED_CONSTRUCT" for e in val.errors))

    def test_ansi_module_with_body_parameter_and_space_D_filelist(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "design.sv").write_text(
                "package inline_p; localparam logic [7:0] K = 8'h33; endpackage\n"
                "module bmod (input logic a, output logic [7:0] y);\n"
                "  parameter logic [7:0] TAG = inline_p::K;\n"
                "  assign y = a ? TAG : 8'h00;\n"
                "endmodule\n"
                "module top (input logic a, output logic [7:0] y0, output logic [7:0] y1);\n"
                "`ifdef USE_BMOD\n"
                "  bmod #(.TAG(8'h11)) u0 (.a(a), .y(y0));\n"
                "  bmod #(.TAG(8'h22)) u1 (.a(a), .y(y1));\n"
                "`else\n"
                "  assign y0 = 0; assign y1 = 0;\n"
                "`endif\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("-D USE_BMOD\ndesign.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u1"]), ws, post_checker=verify_structural)
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))


class TestLargeSocAdaptation(unittest.TestCase):
    def test_parse_filelist_ignore_missing_exclude_override_defines_and_resilience(self):
        from rtl_engine.filelist import parse_filelist

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "lib_d").mkdir()
            (root / "model").mkdir()
            (root / "extra.v").write_text("module extra_cell; endmodule\n", encoding="utf-8")
            (root / "top.v").write_text("module top; endmodule\n", encoding="utf-8")
            (root / "top_fpga.v").write_text("module top; endmodule\n", encoding="utf-8")
            (root / "phy_gate_level.v").write_text("module phy; endmodule\n", encoding="utf-8")
            (root / "model" / "behav.v").write_text("module behav; endmodule\n", encoding="utf-8")
            (root / "chip.vlist").write_text(
                "+define++define+DW_72\n"
                "+define+GATE_LEVEL_SIM\n"
                "$WORKAREA/missing_pdk.v\n"
                "$WORKAREA/phy_gate_level.v\n"
                "$WORKAREA/model/behav.v\n"
                "$PROJECT_ROOT/top.v\n",
                encoding="utf-8",
            )

            plan = parse_filelist(
                "chip.vlist",
                root,
                env={"WORKAREA": "$PROJECT_ROOT"},
                ignore_missing=True,
                exclude_patterns=["*gate_level.v", "*/model/*.v"],
                file_overrides={"top.v": "top_fpga.v"},
                extra_defines=["FPGA"],
                undefines=["GATE_LEVEL_SIM"],
                extra_libdirs=["lib_d"],
                extra_libfiles=["extra.v"],
            )

            self.assertEqual(len(plan.missing_files), 1)
            self.assertIn("missing_pdk.v", plan.missing_files[0])
            self.assertEqual(len(plan.excluded_files), 2)
            self.assertEqual(len(plan.overridden_files), 1)
            self.assertEqual(plan.source_files, [str((root / "top_fpga.v").resolve())])
            define_names = [k for k, _ in plan.defines]
            self.assertIn("FPGA", define_names)
            self.assertIn("DW_72", define_names)
            self.assertNotIn("GATE_LEVEL_SIM", define_names)
            self.assertNotIn("define", define_names)
            self.assertEqual(plan.libdirs, [str((root / "lib_d").resolve())])
            self.assertEqual(plan.libfiles, [str((root / "extra.v").resolve())])

    def test_analyze_lenient_elab_blackbox_and_max_depth(self):
        from rtl_engine.analyzer import analyze_project

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "design.v").write_text(
                "module leaf (input a, output y); assign y = a; endmodule\n"
                "module mid (input a, output y); leaf u_leaf (.a(a), .y(y)); endmodule\n"
                "module top (input a, output y, output z);\n"
                "  mid u_mid (.a(a), .y(y));\n"
                "  ext_phy u_phy (.a(a), .z(z));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("design.v\n", encoding="utf-8")

            analysis = analyze_project(
                root,
                "rtl.f",
                top_module="top",
                lenient_elab=True,
                max_depth=1,
            )
            self.assertTrue(analysis.lenient_elab)
            self.assertEqual(analysis.max_depth, 1)
            self.assertIn("ext_phy", analysis.blackbox_modules)
            phy_node = analysis.instances_by_path["top.u_phy"]
            self.assertTrue(phy_node.is_blackbox)
            self.assertIn("BLACKBOX_MODULE", phy_node.unsupported_reasons)
            mid_node = analysis.instances_by_path["top.u_mid"]
            self.assertTrue(mid_node.has_truncated_children)
            self.assertNotIn("top.u_mid.u_leaf", analysis.instances_by_path)

    def test_transform_prune_unused_sources_drops_dummied_leaf_keeps_shared(self):
        import json
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import verify_structural

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "leaf_a.sv").write_text(
                "module mod_a (input logic a, output logic y); assign y = a; endmodule\n",
                encoding="utf-8",
            )
            (root / "leaf_b.sv").write_text(
                "module mod_b (input logic a, output logic y); assign y = ~a; endmodule\n",
                encoding="utf-8",
            )
            (root / "shared.sv").write_text(
                "module mod_s1 (input logic a, output logic y); assign y = a; endmodule\n"
                "module mod_s2 (input logic a, output logic y); assign y = ~a; endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic a, output logic ya, output logic yb, output logic ys1, output logic ys2);\n"
                "  mod_a u_a (.a(a), .y(ya));\n"
                "  mod_b u_b (.a(a), .y(yb));\n"
                "  mod_s1 u_s1 (.a(a), .y(ys1));\n"
                "  mod_s2 u_s2 (.a(a), .y(ys2));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("leaf_a.sv\nleaf_b.sv\nshared.sv\ntop.sv\n", encoding="utf-8")

            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(
                analysis,
                TransformConfig(dummy=["top.u_a", "top.u_s1"]),
                ws,
                post_checker=verify_structural,
                prune_unused_sources=True,
            )
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))
            rtl_f_text = Path(res.rtl_f).read_text(encoding="utf-8")
            self.assertNotIn("leaf_a.sv", rtl_f_text)
            self.assertIn("leaf_b.sv", rtl_f_text)
            self.assertIn("shared.sv", rtl_f_text)
            manifest = json.loads(Path(res.manifest_path).read_text(encoding="utf-8"))
            self.assertTrue(any("leaf_a.sv" in p for p in manifest["pruned_source_files"]))

    def test_full_depth_reachability_pruning_and_verilator_vcs_flags_and_blackbox(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design
        from rtl_engine.verifier import detect_tools, verify_structural, verify_workspace

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            # Deep leaf inside dummied subsystem (beyond max_depth=1)
            (root / "deep_leaf.v").write_text(
                "module deep_leaf (input a, output y); assign y = a; endmodule\n",
                encoding="utf-8",
            )
            (root / "sub_dummy.v").write_text(
                "module sub_dummy (input a, output y); deep_leaf u_deep (.a(a), .y(y)); endmodule\n",
                encoding="utf-8",
            )
            # Fake binary-encrypted IP file that should be pruned when unused
            (root / "encrypted_ip.v").write_bytes(b"\xd2Ii2\xe3\xb3*\xf2\xff\x00ENCRYPTED_PAYLOAD")
            (root / "top.v").write_text(
                "module top (input a, output y, output z);\n"
                "  sub_dummy u_sd (.a(a), .y(y));\n"
                "  ext_pad u_pad (.IN(a), .OUT(z));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text(
                "-timescale=1ps/1ps\n"
                "+v2k\n"
                "encrypted_ip.v\n"
                "deep_leaf.v\n"
                "sub_dummy.v\n"
                "top.v\n",
                encoding="utf-8",
            )

            analysis = analyze_project(root, "rtl.f", top_module="top", lenient_elab=True, max_depth=1)
            res = transform_design(
                analysis,
                TransformConfig(dummy=["top.u_sd"]),
                ws,
                post_checker=verify_structural,
                prune_unused_sources=True,
            )
            self.assertTrue(res.post_check["passed"], msg=str(res.post_check))
            rtl_f_text = Path(res.rtl_f).read_text(encoding="utf-8")
            self.assertNotIn("deep_leaf.v", rtl_f_text)
            self.assertNotIn("sub_dummy.v", rtl_f_text)
            self.assertNotIn("encrypted_ip.v", rtl_f_text)

            if detect_tools()["verilator"]["available"]:
                v_res = verify_workspace(res.rtl_f, "top", mode="elab", simulator="verilator", work_dir=ws)
                self.assertTrue(v_res.passed, msg=v_res.compile_log)
                self.assertIn("ext_pad", v_res.compile_log)

    def test_smart_clock_reset_auto_detect_asic_ports_and_run_reachability(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.constraints import detect_clocks_and_resets
        from rtl_engine.models import PortInfo, TransformConfig
        from rtl_engine.transformer import transform_design

        # 1. Layer 1: ASIC-style crystal, diff pairs, InOut pads, outputs excluded
        asic_ports = [
            PortInfo("XTAL_XI", "In", "logic", 1),
            PortInfo("XTAL_XO", "Out", "logic", 1),
            PortInfo("RTC_XI", "In", "logic", 1),
            PortInfo("PCIE_REFCLKP", "In", "logic", 1),
            PortInfo("PCIE_REFCLKM", "In", "logic", 1),
            PortInfo("GEPHY0_RXC", "InOut", "logic", 1),
            PortInfo("RSTN", "In", "logic", 1),
            PortInfo("PHY_SCAN_RST", "In", "logic", 1),
            PortInfo("DDR_RESETN", "InOut", "logic", 1),
            PortInfo("GPIO0", "InOut", "logic", 1),
        ]
        det1 = detect_clocks_and_resets(asic_ports)
        auto_clks = [c["port"] for c in det1["suggested_clocks"]]
        self.assertIn("XTAL_XI", auto_clks)
        self.assertIn("RTC_XI", auto_clks)
        self.assertNotIn("XTAL_XO", auto_clks)
        self.assertNotIn("PCIE_REFCLKM", auto_clks)
        all_cand_ports = {c["port"]: c for c in det1["clock_candidates"]}
        self.assertIn("PCIE_REFCLKP", all_cand_ports)
        self.assertEqual(all_cand_ports["PCIE_REFCLKP"]["diff_neg_port"], "PCIE_REFCLKM")
        self.assertNotIn("PCIE_REFCLKM", all_cand_ports)
        self.assertIn("GEPHY0_RXC", all_cand_ports)
        # Non-scan RSTN should be first reset ("RST")
        self.assertEqual(det1["suggested_resets"][0]["port"], "RSTN")
        self.assertEqual(det1["suggested_resets"][0]["active"], "low")

        # 2. Layer 2: Run-aware reachability demotes clock whose consumers are dummied
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "kept_blk.sv").write_text(
                "module kept_blk (input logic clk, input logic rst_n, output logic q);\n"
                "  always_ff @(posedge clk or negedge rst_n) if (!rst_n) q <= 0; else q <= ~q;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "dummy_blk.sv").write_text(
                "module dummy_blk (input logic clk, output logic q);\n"
                "  always_ff @(posedge clk) q <= ~q;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic clk_core, input logic clk_io, input logic rst_n, output logic q0, output logic q1);\n"
                "  kept_blk u_k (.clk(clk_core), .rst_n(rst_n), .q(q0));\n"
                "  dummy_blk u_d (.clk(clk_io), .q(q1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("kept_blk.sv\ndummy_blk.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u_d"]), ws)
            det2 = detect_clocks_and_resets(analysis.root.ports, rtl_f=res.rtl_f, top_module="top")
            self.assertEqual(det2["detection_mode"], "run_ast_and_name")
            auto_ports2 = [c["port"] for c in det2["suggested_clocks"]]
            self.assertIn("clk_core", auto_ports2)
            self.assertNotIn("clk_io", auto_ports2)
            cand_map2 = {c["port"]: c for c in det2["clock_candidates"]}
            self.assertTrue(cand_map2["clk_core"]["active_in_run"])
            self.assertFalse(cand_map2["clk_io"]["active_in_run"])

    def test_prune_unused_sources_preserves_deep_shared_leaf_beyond_max_depth(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "shared_leaf.sv").write_text(
                "module shared_leaf (input logic a, output logic y); assign y = a; endmodule\n",
                encoding="utf-8",
            )
            (root / "mid_blk.sv").write_text(
                "module mid_blk (input logic a, output logic y); shared_leaf u_leaf (.a(a), .y(y)); endmodule\n",
                encoding="utf-8",
            )
            (root / "kept_blk.sv").write_text(
                "module kept_blk (input logic a, output logic y); mid_blk u_mid (.a(a), .y(y)); endmodule\n",
                encoding="utf-8",
            )
            (root / "dummy_blk.sv").write_text(
                "module dummy_blk (input logic a, output logic y); shared_leaf u_leaf_d (.a(a), .y(y)); endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic a, output logic y0, output logic y1);\n"
                "  kept_blk u_k (.a(a), .y(y0));\n"
                "  dummy_blk u_d (.a(a), .y(y1));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text(
                "shared_leaf.sv\nmid_blk.sv\nkept_blk.sv\ndummy_blk.sv\ntop.sv\n",
                encoding="utf-8",
            )
            analysis = analyze_project(root, "rtl.f", top_module="top", max_depth=1)
            res = transform_design(
                analysis,
                TransformConfig(dummy=["top.u_d"]),
                ws,
                prune_unused_sources=True,
            )
            rtl_txt = Path(res.rtl_f).read_text(encoding="utf-8")
            self.assertIn("shared_leaf.sv", rtl_txt)
            self.assertNotIn("dummy_blk.sv", rtl_txt)

    def test_vps_tolerance_options_and_failure_diagnostics(self):
        from rtl_engine.vps_flow import (
            _render_redcomp_tcl,
            diagnose_vps_failure,
            normalize_vps_options,
        )

        opts_default = normalize_vps_options({"unassigned_port_policy": "disconnect_unassigned"})
        self.assertTrue(opts_default["suppress_uninit_ram_opt"])
        self.assertFalse(opts_default["suppress_gating_clock_roots"])
        tcl1 = _render_redcomp_tcl("chip", "chip.rdc", opts_default)
        self.assertIn("set_message_severity suppress -ids condition-67081", tcl1)
        self.assertIn("set_message_severity suppress -ids qualify-31291", tcl1)
        self.assertNotIn("qualify-31112", tcl1)

        opts_gating = normalize_vps_options({"suppress_gating_clock_roots": True, "suppress_uninit_ram_opt": False})
        tcl2 = _render_redcomp_tcl("chip", "chip.rdc", opts_gating)
        self.assertIn("set_message_severity suppress -ids qualify-31112", tcl2)
        self.assertNotIn("condition-67081", tcl2)

        h1 = diagnose_vps_failure(
            ["Error [condition-67081] (suppressible): <rom.douta> doesn't have initialization file"],
            stage_id="condition",
        )
        self.assertEqual([h["code"] for h in h1], ["condition-67081"])

        h2 = diagnose_vps_failure(
            ["Error [qualify-31112][02](suppressible): Primary clock BSD_MODE does not have SDC create_clock constraint."],
            stage_id="qualify",
        )
        self.assertEqual([h["code"] for h in h2], ["qualify-31112"])
        self.assertIn("BSD_MODE", h2[0]["title"])

        h3 = diagnose_vps_failure(
            [
                "Error [qualify-31113][02](suppressible): There were no clocks found in the design.",
                "Fatal [part-35047][02]: PLACER: Design has no instances under the TOP module.",
            ],
            stage_id="part",
        )
        self.assertEqual([h["code"] for h in h3], ["qualify-31113", "part-35047"])

        h4 = diagnose_vps_failure(["ERROR: cannot find module 'PDXOEDG_H_G'"], stage_id="analyze")
        self.assertEqual([h["code"] for h in h4], ["missing-module"])

    def test_check_run_pin_keep_activity_warns_when_all_pins_hit_dummy(self):
        from rtl_engine.analyzer import analyze_project
        from rtl_engine.constraints import check_run_pin_keep_activity
        from rtl_engine.models import TransformConfig
        from rtl_engine.transformer import transform_design

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            ws = Path(td) / "ws"
            (root / "kept_blk.sv").write_text(
                "module kept_blk (input logic clk, input logic d, output logic q);\n"
                "  always_ff @(posedge clk) q <= d;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "dummy_blk.sv").write_text(
                "module dummy_blk (input logic clk, input logic d, output logic q);\n"
                "  always_ff @(posedge clk) q <= d;\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "top.sv").write_text(
                "module top (input logic clk, input logic d_keep, input logic d_dum, output logic q_keep, output logic q_dum);\n"
                "  kept_blk u_k (.clk(clk), .d(d_keep), .q(q_keep));\n"
                "  dummy_blk u_d (.clk(clk), .d(d_dum), .q(q_dum));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            (root / "rtl.f").write_text("kept_blk.sv\ndummy_blk.sv\ntop.sv\n", encoding="utf-8")
            analysis = analyze_project(root, "rtl.f", top_module="top")
            res = transform_design(analysis, TransformConfig(dummy=["top.u_d"]), ws)
            warns_dummy_only = check_run_pin_keep_activity(res.rtl_f, "top", ["d_dum"])
            self.assertEqual(len(warns_dummy_only), 1)
            self.assertIn("part-35047", warns_dummy_only[0])
            warns_with_kept = check_run_pin_keep_activity(res.rtl_f, "top", ["d_dum", "d_keep"])
            self.assertEqual(warns_with_kept, [])


if __name__ == "__main__":
    unittest.main()
