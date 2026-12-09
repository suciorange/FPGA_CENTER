"""HTTP API integration tests for /api/rtl/* endpoints."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fpga_backend import FPGAManager
from rtl_backend import RTLManager
from server import create_server
from tests.test_fpga_backend import FakeSSHRunner


class TestRTLAPI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmp.name)
        self.static_dir = tmp_path / "static"
        self.static_dir.mkdir()
        (self.static_dir / "index.html").write_text("<!doctype html><html><body>OK</body></html>", encoding="utf-8")

        # Create a small read-only synthetic RTL project
        self.proj_dir = tmp_path / "demo_soc"
        self.proj_dir.mkdir()
        (self.proj_dir / "leaf.sv").write_text(
            "module leaf #(parameter logic [7:0] TAG = 8'h11) (input logic a, output logic y, output logic [7:0] sig);\n"
            "  assign y = a;\n"
            "  assign sig = TAG;\n"
            "endmodule\n",
            encoding="utf-8",
        )
        (self.proj_dir / "sub.sv").write_text(
            "module sub (input logic a0, input logic a1, output logic y0, output logic y1, output logic [7:0] s0, output logic [7:0] s1);\n"
            "  leaf #(.TAG(8'hA1)) u0 (.a(a0), .y(y0), .sig(s0));\n"
            "  leaf #(.TAG(8'hA2)) u1 (.a(a1), .y(y1), .sig(s1));\n"
            "endmodule\n",
            encoding="utf-8",
        )
        (self.proj_dir / "top.sv").write_text(
            "module demo_top (input logic a0, input logic a1, output logic y0, output logic y1, output logic [7:0] s0, output logic [7:0] s1);\n"
            "  sub u_sub (.a0(a0), .a1(a1), .y0(y0), .y1(y1), .s0(s0), .s1(s1));\n"
            "endmodule\n",
            encoding="utf-8",
        )
        (self.proj_dir / "rtl.f").write_text("leaf.sv\nsub.sv\ntop.sv\n", encoding="utf-8")

        self.fpga_mgr = FPGAManager(runner=FakeSSHRunner(), state_path=tmp_path / "state.json")
        self.rtl_mgr = RTLManager(
            state_path=tmp_path / "rtl_state.json",
            workspaces_dir=tmp_path / "workspaces",
        )
        self.httpd = create_server("127.0.0.1", 0, self.fpga_mgr, self.static_dir, rtl_manager=self.rtl_mgr)
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body=None):
        hdrs = {}
        data = None
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base_url + path, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, {"error": raw}

    def test_tools_and_project_register_rescan_hierarchy_delete_lifecycle(self):
        st, tools = self._req("GET", "/api/rtl/tools")
        self.assertEqual(st, 200)
        self.assertTrue(tools["pyslang"]["available"])

        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {
                "name": "Demo SoC",
                "project_root": str(self.proj_dir),
                "filelist": "rtl.f",
            },
        )
        self.assertEqual(st, 201, msg=str(created))
        pid = created["project"]["id"]
        self.assertEqual(created["project"]["top_module"], "demo_top")
        self.assertEqual(created["project"]["leaf_count"], 2)

        st, listing = self._req("GET", "/api/rtl/projects")
        self.assertEqual(st, 200)
        self.assertEqual(len(listing["projects"]), 1)

        st, hier = self._req("GET", f"/api/rtl/projects/{pid}/hierarchy")
        self.assertEqual(st, 200)
        self.assertEqual(hier["top_module"], "demo_top")
        self.assertEqual(hier["root"]["path"], "demo_top")

        st, rescanned = self._req("POST", f"/api/rtl/projects/{pid}/rescan", {})
        self.assertEqual(st, 200)
        self.assertEqual(rescanned["project"]["top_module"], "demo_top")

        st, deleted = self._req("DELETE", f"/api/rtl/projects/{pid}")
        self.assertEqual(st, 200)
        self.assertTrue(deleted["ok"])

        st, listing2 = self._req("GET", "/api/rtl/projects")
        self.assertEqual(len(listing2["projects"]), 0)

    def test_validate_conflict_and_generate_rejection(self):
        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {"name": "Demo", "project_root": str(self.proj_dir), "filelist": "rtl.f"},
        )
        self.assertEqual(st, 201)
        pid = created["project"]["id"]

        st, val = self._req(
            "POST",
            f"/api/rtl/projects/{pid}/validate",
            {"dummy": ["demo_top.u_sub"], "keep": ["demo_top.u_sub.u0"]},
        )
        self.assertEqual(st, 200)
        self.assertFalse(val["valid"])
        self.assertEqual(val["errors"][0]["code"], "PARENT_CHILD_CONFLICT")

        st, gen_err = self._req(
            "POST",
            f"/api/rtl/projects/{pid}/generate",
            {"dummy": ["demo_top.u_sub"], "keep": ["demo_top.u_sub.u0"]},
        )
        self.assertEqual(st, 400)
        self.assertIn("validation", gen_err)

    def test_generate_read_file_and_path_traversal_blocked(self):
        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {"name": "Demo", "project_root": str(self.proj_dir), "filelist": "rtl.f"},
        )
        self.assertEqual(st, 201)
        pid = created["project"]["id"]

        before_files = sorted(p.name for p in self.proj_dir.iterdir())

        st, gen = self._req(
            "POST",
            f"/api/rtl/projects/{pid}/generate",
            {"dummy": ["demo_top.u_sub.u1"], "keep": ["demo_top.u_sub.u0"]},
        )
        self.assertEqual(st, 201, msg=str(gen))
        run = gen["run"]
        run_id = run["run_id"]
        self.assertTrue(run["post_check"]["passed"])

        # Source directory must be completely untouched
        self.assertEqual(before_files, sorted(p.name for p in self.proj_dir.iterdir()))

        # Read valid workspace file
        st, fl_resp = self._req("GET", f"/api/rtl/runs/{run_id}/file?path=rtl.f")
        self.assertEqual(st, 200)
        self.assertIn("leaf__fpga_dummy.sv", fl_resp["content"])

        # Block path traversal attempts
        for bad_path in ("../../etc/passwd", "../rtl_state.json", "/etc/passwd"):
            q = urllib.parse.quote(bad_path, safe="")
            st, err = self._req("GET", f"/api/rtl/runs/{run_id}/file?path={q}")
            self.assertIn(st, (400, 403), msg=f"Path traversal not blocked for {bad_path}: {st} {err}")

        # List runs and get run
        st, runs = self._req("GET", f"/api/rtl/runs?project_id={pid}")
        self.assertEqual(st, 200)
        self.assertEqual(len(runs["runs"]), 1)

        st, detail = self._req("GET", f"/api/rtl/runs/{run_id}")
        self.assertEqual(st, 200)
        self.assertEqual(detail["run"]["run_id"], run_id)

        # Existing Resource Pool endpoint must still work
        st, devs = self._req("GET", "/api/devices")
        self.assertEqual(st, 200)
        self.assertEqual(len(devs["devices"]), 4)

    def test_async_verify_job_and_run_persistence(self):
        from rtl_engine.models import VerifyResult

        calls = []

        def fake_verifier(**kwargs):
            calls.append(kwargs)
            return VerifyResult(
                mode=kwargs["mode"],
                simulator=kwargs["simulator"],
                passed=True,
                compile_ok=True,
                sim_ok=None if kwargs["mode"] == "elab" else True,
                exit_code=0,
                duration_s=0.12,
                summary="Fake verify OK",
                compile_log="compiled",
                sim_log="simulated",
                command=["fake"],
            )

        self.rtl_mgr._verifier_fn = fake_verifier

        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {"name": "Demo", "project_root": str(self.proj_dir), "filelist": "rtl.f"},
        )
        self.assertEqual(st, 201)
        pid = created["project"]["id"]

        st, gen = self._req(
            "POST",
            f"/api/rtl/projects/{pid}/generate",
            {"dummy": ["demo_top.u_sub.u1"]},
        )
        self.assertEqual(st, 201)
        run_id = gen["run"]["run_id"]

        st, job_start = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/verify",
            {"mode": "elab", "simulator": "verilator"},
        )
        self.assertEqual(st, 202)
        job_id = job_start["job_id"]

        deadline = time.time() + 5
        job = None
        while time.time() < deadline:
            st, job = self._req("GET", f"/api/rtl/jobs/{job_id}")
            self.assertEqual(st, 200)
            if job["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)

        self.assertEqual(job["status"], "completed")
        self.assertTrue(job["result"]["passed"])
        self.assertEqual(len(calls), 1)

        st, run_after = self._req("GET", f"/api/rtl/runs/{run_id}")
        self.assertEqual(st, 200)
        self.assertTrue(run_after["run"]["last_verify"]["passed"])

    def test_index_html_has_rtl_sheets_and_zero_soc_hardcoding(self):
        html_path = Path(__file__).resolve().parent.parent / "static" / "index.html"
        html = html_path.read_text(encoding="utf-8")
        # Sheet 01 & 02 RTL flow controls must exist
        self.assertIn("id=\"rtlProjectForm\"", html)
        self.assertIn("id=\"rtlHierarchyTree\"", html)
        self.assertIn("id=\"rtlGenerateBtn\"", html)
        self.assertIn("id=\"rtlVerifyBtn\"", html)
        self.assertIn("/api/rtl/projects", html)
        self.assertIn("/api/rtl/runs/", html)
        # Sheet 03 Resource Pool anchors remain intact
        self.assertIn("id=\"view-dashboard\"", html)
        self.assertIn("id=\"programBtn\"", html)
        # Zero SOC1/SOC2/a9soc hardcoding
        lower = html.lower()
        self.assertNotIn("soc1_top", lower)
        self.assertNotIn("soc2_top", lower)
        self.assertNotIn("dummy_mask", lower)
        self.assertNotIn("a9soc", lower)
        # Verify UI resets verify bar & cancels polling on project switch / unverified run load
        self.assertIn("function resetRtlVerifyDeck", html)
        # Sheet 03 Constraints & Run Dossier modal anchors
        self.assertIn('data-view="constraints"', html)
        self.assertIn('id="view-constraints"', html)
        self.assertIn('id="rtlRunDossierDialog"', html)
        self.assertIn("data-rtl-dossier", html)
        self.assertIn("data-rtl-build-pdi", html)
        self.assertIn("/api/rtl/hardware/profiles", html)
        self.assertIn("/vps/build", html)
        self.assertIn("/vps/push-image", html)
        self.assertIn("/api/rtl/vps/jobs/", html)
        self.assertIn("/api/rtl/runs/${encodeURIComponent", html)

    def test_constraints_phd_run_dossier_and_artifacts_api(self):
        # 1. Hardware profiles discovery
        st, profs = self._req("GET", "/api/rtl/hardware/profiles")
        self.assertEqual(st, 200)
        self.assertIn("profiles", profs)

        # 2. Register demo project and fetch initial auto-suggested constraints
        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {"name": "Demo", "project_root": str(self.proj_dir), "filelist": "rtl.f"},
        )
        self.assertEqual(st, 201)
        pid = created["project"]["id"]

        st, c_get = self._req("GET", f"/api/rtl/projects/{pid}/constraints")
        self.assertEqual(st, 200)
        self.assertEqual(c_get["top_module"], "demo_top")
        self.assertEqual(len(c_get["top_ports"]), 6)

        # 3. Save constraints with a clock and direct XDC pin assignment
        new_cfg = c_get["constraints"]
        new_cfg["clocks"] = [{"name": "clk_a0", "port": "a0", "freq_mhz": 100.0, "preserve_period": True, "async_group": "g0"}]
        new_cfg["pin_assignments"] = [
            {"port": "y0", "mode": "direct_xdc", "package_pin": "E55", "iostandard": "LVCMOS12", "pullup": False}
        ]
        st, c_save = self._req("POST", f"/api/rtl/projects/{pid}/constraints", {"constraints": new_cfg})
        self.assertEqual(st, 200, msg=str(c_save))
        self.assertTrue(c_save["validation"]["valid"])
        self.assertIn("create_clock -name clk_a0", c_save["rdc_preview"])
        self.assertIn("PACKAGE_PIN E55", c_save["xdc_preview"])

        # 4. Generate workspace -> emits constraints/*.rdc, *.xdc and full Run Dossier
        st, gen = self._req("POST", f"/api/rtl/projects/{pid}/generate", {"dummy": ["demo_top.u_sub.u1"]})
        self.assertEqual(st, 201, msg=str(gen))
        run_id = gen["run"]["run_id"]
        self.assertIn("constraints/demo_top.rdc", gen["run"]["preview_files"])
        self.assertIn("constraints/demo_top_backend.xdc", gen["run"]["preview_files"])

        st, dossier = self._req("GET", f"/api/rtl/runs/{run_id}/dossier")
        self.assertEqual(st, 200, msg=str(dossier))
        self.assertEqual(dossier["run_id"], run_id)
        self.assertEqual(dossier["modules"]["counts"]["dummied"], 1)
        self.assertEqual(dossier["modules"]["counts"]["kept"], 1)
        self.assertEqual(dossier["constraints"]["config"]["clocks"][0]["name"], "clk_a0")
        self.assertEqual(dossier["build_artifacts"]["status"], "not_built")

        # 5. Attach timing + utilization + PDI artifacts and verify they appear in Dossier
        fake_pdi = Path(self.tmp.name) / "RA0_MB0_FA1.pdi"
        fake_pdi.write_bytes(b"DEMO_PDI_PAYLOAD")
        timing_txt = (
            "WNS(ns) TNS(ns) TNS Failing Endpoints TNS Total Endpoints WHS(ns) THS(ns) THS Failing Endpoints THS Total Endpoints\n"
            "------- ------- --------------------- ------------------- ------- ------- --------------------- -------------------\n"
            "  0.812   0.000                     0                 420   0.110   0.000                     0                 420\n"
            "All user specified timing constraints are met.\n"
        )
        util_txt = (
            "#   USED/MAX MATRIX\n"
            "# | Part \\ Res |lut |reg |\n"
            "# | | Use/Max | Use/Max |\n"
            "# |RA0_MB0_FA1 | 100/1000 | 50/2000 |\n"
            "# | | 10.00% | 2.50% |\n"
        )
        st, att = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/artifacts",
            {
                "timing_text": timing_txt,
                "utilization_text": util_txt,
                "pdi_path": str(fake_pdi),
            },
        )
        self.assertEqual(st, 200, msg=str(att))
        self.assertEqual(att["build_artifacts"]["status"], "pdi_ready")
        self.assertAlmostEqual(att["build_artifacts"]["timing"]["wns_ns"], 0.812, places=3)
        self.assertEqual(att["build_artifacts"]["pdi"]["size_bytes"], 16)

        st, dossier2 = self._req("GET", f"/api/rtl/runs/{run_id}/dossier")
        self.assertEqual(st, 200)
        self.assertEqual(dossier2["build_artifacts"]["status"], "pdi_ready")
        self.assertEqual(len(dossier2["build_artifacts"]["utilization"]["resources"]), 2)

    def test_vps_build_job_collect_cancel_and_push_image_api(self):
        fake_phd = Path(self.tmp.name) / "board.phd"
        fake_phd.write_text("<phd/>\n", encoding="utf-8")

        def fake_vps_runner(stage_id, cmd, cwd, log_path, cancel_ev, on_log):
            log_path.write_text(f"stage={stage_id}\ncmd={cmd}\n", encoding="utf-8")
            if on_log:
                on_log(stage_id, f"running {stage_id}")
            out_root = cwd / "redcomp.out"
            if stage_id == "spnr":
                sdir = out_root / "spnr" / "RA0_MB0_FA1" / "tag_spnr" / "default_redtag"
                sdir.mkdir(parents=True, exist_ok=True)
                (sdir / "fpga_center_timing.rpt").write_text(
                    "WNS(ns) TNS(ns) TNS Failing Endpoints TNS Total Endpoints WHS(ns) THS(ns) THS Failing Endpoints THS Total Endpoints\n"
                    "------- ------- --------------------- ------------------- ------- ------- --------------------- -------------------\n"
                    "  2.345   0.000                     0                 300   0.180   0.000                     0                 300\n"
                    "All user specified timing constraints are met.\n",
                    encoding="utf-8",
                )
                (sdir / "fpga_center_io.rpt").write_text(
                    "| Pin | Signal Name | Direction | IO Standard |\n"
                    "| E55 | y0 | OUTPUT | LVCMOS12 |\n",
                    encoding="utf-8",
                )
            if stage_id == "package":
                odir = out_root / "outputs" / "generated_bitstreams"
                odir.mkdir(parents=True, exist_ok=True)
                (odir / "RA0_MB0_FA1.pdi").write_bytes(b"FAKE_VP1902_PDI_BINARY")
                (out_root / "outputs" / "hardware.red22.cfg").write_text("bitstream=ok\n", encoding="utf-8")
            return 0

        self.rtl_mgr._vps_cmd_runner = fake_vps_runner

        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {"name": "Demo", "project_root": str(self.proj_dir), "filelist": "rtl.f"},
        )
        self.assertEqual(st, 201)
        pid = created["project"]["id"]

        st, gen = self._req("POST", f"/api/rtl/projects/{pid}/generate", {"dummy": ["demo_top.u_sub.u1"]})
        self.assertEqual(st, 201)
        run_id = gen["run"]["run_id"]

        # 1. Start full VPS Flow (mocked runner)
        st, started = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/vps/build",
            {
                "target_stage": "pdi",
                "strategy": "default_fast",
                "unassigned_port_policy": "disconnect_unassigned",
                "phd_path": str(fake_phd),
            },
        )
        self.assertEqual(st, 202, msg=str(started))
        job_id = started["job_id"]

        deadline = time.time() + 5
        job = None
        while time.time() < deadline:
            st, job = self._req("GET", f"/api/rtl/vps/jobs/{job_id}?log_tail=50")
            self.assertEqual(st, 200)
            if job["status"] in ("completed", "failed", "cancelled"):
                break
            time.sleep(0.02)

        self.assertEqual(job["status"], "completed", msg=str(job))
        self.assertTrue(job["artifacts"]["pdi"]["exists"])
        self.assertAlmostEqual(job["artifacts"]["timing"]["wns_ns"], 2.345, places=3)

        # 2. Dossier auto-reflects PDI, timing, IO, and vps_build
        st, dossier = self._req("GET", f"/api/rtl/runs/{run_id}/dossier")
        self.assertEqual(st, 200)
        self.assertEqual(dossier["build_artifacts"]["status"], "pdi_ready")
        self.assertEqual(dossier["build_artifacts"]["pdi"]["name"], "RA0_MB0_FA1.pdi")
        self.assertEqual(dossier["vps_build"]["status"], "completed")

        # 3. Package & push to Image Repo (test harness uses FakeSSHRunner -> succeeds!)
        st, pushed = self._req("POST", f"/api/rtl/runs/{run_id}/vps/push-image", {})
        self.assertEqual(st, 200, msg=str(pushed))
        self.assertTrue(pushed["pushed"], msg=str(pushed))
        self.assertGreater(pushed["tarball"]["size_bytes"], 0)
        self.assertIn("id", pushed["image"])

        # 4. Concurrent build conflict & cancel
        blocker = threading.Event()

        def blocking_runner(stage_id, cmd, cwd, log_path, cancel_ev, on_log):
            log_path.write_text("blocking\n", encoding="utf-8")
            while not cancel_ev.is_set() and not blocker.is_set():
                time.sleep(0.02)
            return -15 if cancel_ev.is_set() else 0

        self.rtl_mgr._vps_cmd_runner = blocking_runner
        st, j2 = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/vps/build",
            {"target_stage": "rdc_check", "phd_path": str(fake_phd)},
        )
        self.assertEqual(st, 202)
        j2_id = j2["job_id"]
        st_conf, _ = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/vps/build",
            {"target_stage": "rdc_check", "phd_path": str(fake_phd)},
        )
        self.assertEqual(st_conf, 409)

        st_can, can_res = self._req("POST", f"/api/rtl/vps/jobs/{j2_id}/cancel", {})
        self.assertEqual(st_can, 200)
        self.assertIn(can_res["status"], ("cancelling", "cancelled"))

        deadline = time.time() + 5
        while time.time() < deadline:
            _, snap = self._req("GET", f"/api/rtl/vps/jobs/{j2_id}")
            if snap["status"] in ("cancelled", "completed", "failed"):
                break
            time.sleep(0.02)
        self.assertEqual(snap["status"], "cancelled")

    def test_large_soc_analysis_options_end_to_end_api(self):
        soc_root = Path(self.tmp.name) / "large_soc"
        soc_root.mkdir()
        (soc_root / "leaf_a.v").write_text(
            "module leaf_a (a, y);\n  input a; output y;\n  assign y = a;\nendmodule\n",
            encoding="utf-8",
        )
        (soc_root / "leaf_b.v").write_text(
            "module leaf_b (a, y);\n  input a; output y;\n  assign y = ~a;\nendmodule\n",
            encoding="utf-8",
        )
        (soc_root / "sub.v").write_text(
            "module sub (a, ya, yb);\n"
            "  input a; output ya; output yb;\n"
            "  leaf_a u_leaf_a (.a(a), .y(ya));\n"
            "  leaf_b u_leaf_b (.a(a), .y(yb));\n"
            "endmodule\n",
            encoding="utf-8",
        )
        (soc_root / "phy_gate_level.v").write_text(
            "module broken_gate_netlist( !!! syntax error if not excluded !!!\n",
            encoding="utf-8",
        )
        (soc_root / "chip.v").write_text(
            "module chip (input a, output ya); assign ya = a; endmodule\n",
            encoding="utf-8",
        )
        (soc_root / "chip_fpga.v").write_text(
            "module chip (clk, a, ya, yb, z);\n"
            "  input clk, a; output ya, yb, z;\n"
            "`ifdef FPGA\n"
            "  sub u_sub (.a(a), .ya(ya), .yb(yb));\n"
            "  analog_pll u_pll (.clk_in(clk), .clk_out(z));\n"
            "`else\n"
            "  SYNTAX_ERROR_IF_FPGA_NOT_DEFINED\n"
            "`endif\n"
            "endmodule\n",
            encoding="utf-8",
        )
        (soc_root / "chip.vlist").write_text(
            "+define+GATE_LEVEL_SIM\n"
            "$WORKAREA/missing_pdk/tsmc28.v\n"
            "$WORKAREA/phy_gate_level.v\n"
            "$WORKAREA/leaf_a.v\n"
            "$WORKAREA/leaf_b.v\n"
            "$WORKAREA/sub.v\n"
            "$WORKAREA/chip.v\n",
            encoding="utf-8",
        )

        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {
                "name": "LargeSoC",
                "project_root": str(soc_root),
                "filelist": "chip.vlist",
                "top_module": "chip",
                "analysis_options": {
                    "env_vars": {"WORKAREA": "$PROJECT_ROOT"},
                    "extra_defines": ["FPGA"],
                    "undefines": ["GATE_LEVEL_SIM"],
                    "exclude_patterns": ["*gate_level.v"],
                    "file_overrides": {"chip.v": "chip_fpga.v"},
                    "ignore_missing_files": True,
                    "lenient_elab": True,
                    "max_depth": 3,
                    "prune_unused_sources": True,
                },
            },
        )
        self.assertEqual(st, 201, msg=str(created))
        pid = created["project"]["id"]
        warns = created["project"]["scan_warnings"]
        self.assertEqual(warns["missing_count"], 1)
        self.assertEqual(warns["excluded_count"], 1)
        self.assertEqual(warns["overridden_count"], 1)
        self.assertEqual(warns["blackbox_modules"], ["analog_pll"])
        self.assertTrue(warns["lenient_elab"])

        st, hier = self._req("GET", f"/api/rtl/projects/{pid}/hierarchy")
        self.assertEqual(st, 200)
        self.assertEqual(hier["top_module"], "chip")
        pll_children = [c for c in hier["root"]["children"] if c["instance_name"] == "u_pll"]
        self.assertEqual(len(pll_children), 1)
        self.assertTrue(pll_children[0]["is_blackbox"])

        st, gen = self._req(
            "POST",
            f"/api/rtl/projects/{pid}/generate",
            {"dummy": ["chip.u_sub.u_leaf_a"]},
        )
        self.assertEqual(st, 201, msg=str(gen))
        self.assertTrue(gen["run"]["post_check"]["passed"], msg=str(gen["run"]["post_check"]))
        rtl_f = Path(gen["run"]["rtl_f"]).read_text(encoding="utf-8")
        self.assertNotIn("leaf_a.v", rtl_f)
        self.assertIn("leaf_b.v", rtl_f)

    def test_run_scoped_in_place_constraints_and_auto_detect_api(self):
        st, created = self._req(
            "POST",
            "/api/rtl/projects",
            {"name": "RunConsDemo", "project_root": str(self.proj_dir), "filelist": "rtl.f"},
        )
        self.assertEqual(st, 201)
        pid = created["project"]["id"]

        st, gen = self._req("POST", f"/api/rtl/projects/{pid}/generate", {"dummy": ["demo_top.u_sub.u1"]})
        self.assertEqual(st, 201)
        run_id = gen["run"]["run_id"]
        ws_dir = Path(gen["run"]["workspace_dir"])

        # 1. GET run constraints
        st, rc = self._req("GET", f"/api/rtl/runs/{run_id}/constraints")
        self.assertEqual(st, 200)
        self.assertEqual(rc["run_id"], run_id)
        self.assertEqual(len(rc["top_ports"]), 6)

        # 2. POST run auto-detect
        st, det = self._req("POST", f"/api/rtl/runs/{run_id}/constraints/auto-detect", {})
        self.assertEqual(st, 200)
        self.assertEqual(det["run_id"], run_id)
        self.assertIn("clock_candidates", det)
        self.assertIn("reset_candidates", det)

        # 3. POST save run constraints directly (without changing project default)
        cfg = rc["constraints"]
        cfg["clocks"] = [{"name": "clk_run_only", "port": "a0", "freq_mhz": 80.0, "preserve_period": True, "async_group": "g_run"}]
        cfg["pin_assignments"] = [{"port": "y0", "mode": "direct_xdc", "package_pin": "F44", "iostandard": "LVCMOS12", "pullup": False}]
        st, saved = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/constraints",
            {"constraints": cfg, "save_as_project_default": False},
        )
        self.assertEqual(st, 200, msg=str(saved))
        self.assertTrue(saved["validation"]["valid"])
        self.assertIn("create_clock -name clk_run_only", saved["rdc_preview"])
        self.assertIn("PACKAGE_PIN F44", saved["xdc_preview"])

        # Verify files materialized directly into the Run workspace
        rdc_disk = (ws_dir / "constraints" / "demo_top.rdc").read_text(encoding="utf-8")
        xdc_disk = (ws_dir / "constraints" / "demo_top_backend.xdc").read_text(encoding="utf-8")
        self.assertIn("clk_run_only", rdc_disk)
        self.assertIn("PACKAGE_PIN F44", xdc_disk)

        # Verify project default was NOT overwritten
        st, pc = self._req("GET", f"/api/rtl/projects/{pid}/constraints")
        self.assertEqual(st, 200)
        self.assertFalse(any(c["name"] == "clk_run_only" for c in pc["constraints"]["clocks"]))

        # Verify Run Dossier immediately reflects updated Run constraints
        st, dossier = self._req("GET", f"/api/rtl/runs/{run_id}/dossier")
        self.assertEqual(st, 200)
        self.assertEqual(dossier["constraints"]["config"]["clocks"][0]["name"], "clk_run_only")
        self.assertIn("PACKAGE_PIN F44", dossier["constraints"]["xdc_preview"])

        # Verify save_as_project_default=True syncs to project default
        st, saved2 = self._req(
            "POST",
            f"/api/rtl/runs/{run_id}/constraints",
            {"constraints": cfg, "save_as_project_default": True},
        )
        self.assertEqual(st, 200)
        st, pc2 = self._req("GET", f"/api/rtl/projects/{pid}/constraints")
        self.assertTrue(any(c["name"] == "clk_run_only" for c in pc2["constraints"]["clocks"]))


if __name__ == "__main__":
    unittest.main()
