"""End-to-end SOC1 & SOC2 regression suite using generic rtl_engine + Verilator."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

SOC_PROJ_ROOT = Path("/home/rvsilicon.cn/yang.su/soc_proj")


def _snapshot_tree(root: Path):
    items = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            rel = str(p.relative_to(root))
            st = p.stat()
            items[rel] = (st.st_size, int(st.st_mtime_ns))
    return items


@unittest.skipUnless((SOC_PROJ_ROOT / "SOC1").is_dir() and (SOC_PROJ_ROOT / "SOC2").is_dir(), "soc_proj fixtures not mounted")
class TestSOC1AndSOC2Regression(unittest.TestCase):
    def test_soc1_all_cases_and_negative_control(self):
        from rtl_engine.regression import run_case_suite
        from rtl_engine.verifier import detect_tools, verify_workspace

        if not detect_tools()["verilator"]["available"]:
            self.skipTest("Verilator not accessible in this environment")

        soc1_root = SOC_PROJ_ROOT / "SOC1"
        before = _snapshot_tree(soc1_root)

        with tempfile.TemporaryDirectory() as td:
            results = run_case_suite(
                project_root=soc1_root,
                filelist="filelist/rtl.f",
                cases_json=soc1_root / "expected" / "cases.json",
                out_root=Path(td) / "soc1_runs",
                sim_tb_files=[str(soc1_root / "tb" / "tb_soc1_top.sv")],
                sim_top="tb_soc1_top",
                top_module="soc1_top",
                simulator="verilator",
                plusarg_template="+DUMMY_MASK={mask_hex}",
            )
            self.assertEqual(len(results), 4)
            for row in results:
                self.assertTrue(row["passed"], msg=f"SOC1 case {row['name']} failed: {row}")
                self.assertIn("PASS: soc1_top signatures and kept behaviors", row["sim_log"])

            # Negative control: baseline workspace must FAIL with nonzero DUMMY_MASK=4
            baseline_rtl_f = results[0]["rtl_f"]
            neg = verify_workspace(
                rtl_f=baseline_rtl_f,
                top_module="soc1_top",
                mode="sim",
                simulator="verilator",
                sim_tb_files=[str(soc1_root / "tb" / "tb_soc1_top.sv")],
                sim_top="tb_soc1_top",
                plusargs=["+DUMMY_MASK=4"],
                work_dir=Path(td) / "neg_ctrl",
            )
            self.assertFalse(neg.passed, msg="Negative control unexpectedly passed on baseline with DUMMY_MASK=4")

        self.assertEqual(before, _snapshot_tree(soc1_root), "SOC1 source tree was modified!")

    def test_soc2_all_cases_and_parent_child_conflict(self):
        from rtl_engine.regression import run_case_suite
        from rtl_engine.verifier import detect_tools

        if not detect_tools()["verilator"]["available"]:
            self.skipTest("Verilator not accessible in this environment")

        soc2_root = SOC_PROJ_ROOT / "SOC2"
        before = _snapshot_tree(soc2_root)

        with tempfile.TemporaryDirectory() as td:
            results = run_case_suite(
                project_root=soc2_root,
                filelist="filelist/rtl.f",
                cases_json=soc2_root / "expected" / "cases.json",
                out_root=Path(td) / "soc2_runs",
                sim_tb_files=[str(soc2_root / "tb" / "tb_soc2_top.sv")],
                sim_top="tb_soc2_top",
                top_module="soc2_top",
                simulator="verilator",
                plusarg_template="+DUMMY_MASK={mask_hex}",
            )
            self.assertEqual(len(results), 9)
            sim_rows = [r for r in results if r["kind"] == "simulation"]
            conflict_rows = [r for r in results if r["kind"] == "conflict_check"]
            self.assertEqual(len(sim_rows), 8)
            self.assertEqual(len(conflict_rows), 1)

            for row in sim_rows:
                self.assertTrue(row["passed"], msg=f"SOC2 case {row['name']} failed: {row}")
                self.assertIn("PASS: soc2_top signatures and kept behaviors", row["sim_log"])

            c_row = conflict_rows[0]
            self.assertTrue(c_row["passed"], msg=f"Conflict case failed: {c_row}")
            self.assertIn("PARENT_CHILD_CONFLICT", c_row["error_codes"])

        self.assertEqual(before, _snapshot_tree(soc2_root), "SOC2 source tree was modified!")


if __name__ == "__main__":
    unittest.main()
