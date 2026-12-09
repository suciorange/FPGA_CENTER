import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fpga_backend import FPGAManager
from server import create_server
from tests.test_fpga_backend import FakeSSHRunner


class TestHTTPServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmp.name)
        self.static_dir = tmp_path / "static"
        self.static_dir.mkdir()
        (self.static_dir / "index.html").write_text("<!doctype html><html><body>FPGA Control Live</body></html>", encoding="utf-8")

        self.runner = FakeSSHRunner()
        self.manager = FPGAManager(runner=self.runner, state_path=tmp_path / "state.json")
        self.httpd = create_server("127.0.0.1", 0, self.manager, self.static_dir)
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif isinstance(body, bytes):
            data = body
        req = urllib.request.Request(self.base_url + path, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read()
                return resp.status, raw, resp.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def test_index_and_devices_and_images_endpoints(self):
        status, body, _ = self._req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"FPGA Control Live", body)

        status, body, _ = self._req("GET", "/api/devices")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertTrue(payload["connected"])
        self.assertEqual(len(payload["devices"]), 4)
        fb2 = {d["slot"]: d for d in payload["devices"]}["FB2"]
        self.assertEqual(fb2["state"], "available")

        status, body, _ = self._req("GET", "/api/images")
        self.assertEqual(status, 200)
        images = json.loads(body)["images"]
        self.assertEqual(images[0]["id"], "test_xgmac")
        self.assertTrue(images[0]["exists"])

    def test_conflict_on_occupied_slot_returns_409(self):
        status, body, _ = self._req("POST", "/api/devices/FA1/reserve", {})
        self.assertEqual(status, 409)
        self.assertIn("jinhui.gong", json.loads(body)["error"])

        status, _, _ = self._req("POST", "/api/devices/FA1/program", {"image_id": "test_xgmac"})
        self.assertEqual(status, 409)

    def test_program_poll_reset_release_via_http(self):
        status, body, _ = self._req("POST", "/api/devices/FB2/program", {"image_id": "test_xgmac"})
        self.assertEqual(status, 202)
        job_id = json.loads(body)["job_id"]

        deadline = time.time() + 5
        job = None
        while time.time() < deadline:
            st, b, _ = self._req("GET", f"/api/jobs/{job_id}")
            self.assertEqual(st, 200)
            job = json.loads(b)
            if job["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)
        self.assertEqual(job["status"], "completed")

        st, b, _ = self._req("POST", "/api/devices/FB2/reset", {})
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(b)["ok"])

        st, b, _ = self._req("POST", "/api/devices/FB2/release", {})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(b)["device"]["state"], "available")

        st, b, _ = self._req("GET", "/api/logs?level=PASS")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(json.loads(b)["logs"]), 3)

    def test_upload_image_endpoint_validates_and_registers(self):
        st, _, _ = self._req("POST", "/api/images/upload", b"abc", headers={"X-Filename": "bad.pdi"})
        self.assertEqual(st, 400)

        st, b, _ = self._req("POST", "/api/images/upload", b"fake-tar-gz", headers={"X-Filename": "custom_redcomp.out.tar.gz"})
        self.assertEqual(st, 201)
        rec = json.loads(b)["image"]
        self.assertEqual(rec["name"], "custom_redcomp.out.tar.gz")
        self.assertTrue(rec["exists"])

    def test_cleanup_endpoint_clears_stale_orphan_and_rejects_active(self):
        # Make FB1 a local stale orphan (no scheduler row, no running processes)
        self.runner.scheduler_rows = [r for r in self.runner.scheduler_rows if r["slot"] != "FB1"]
        self.runner.processes = []
        self.runner.runtime_procs = []

        # Active FA1 is rejected with 409
        st_fa1, _, _ = self._req("POST", "/api/devices/FA1/cleanup", {"job_id": 1, "force": True})
        self.assertEqual(st_fa1, 409)

        # Stale orphan FB1 Job #4 succeeds with 200 and frees FB1
        st_fb1, body, _ = self._req("POST", "/api/devices/FB1/cleanup", {"job_id": 4})
        self.assertEqual(st_fb1, 200, msg=body.decode("utf-8"))
        data = json.loads(body)
        self.assertTrue(data["ok"])
        self.assertEqual(data["device"]["state"], "available")

    def test_live_clock_control_http_endpoints(self):
        # Other user's FA1 must be rejected with 409
        st_fa1, _, _ = self._req("GET", "/api/devices/FA1/clocks")
        self.assertEqual(st_fa1, 409)

        # Program FB2 first
        st, body, _ = self._req("POST", "/api/devices/FB2/program", {"image_id": "test_xgmac"})
        self.assertEqual(st, 202)
        job_id = json.loads(body)["job_id"]
        deadline = time.time() + 5
        while time.time() < deadline:
            _, b, _ = self._req("GET", f"/api/jobs/{job_id}")
            if json.loads(b)["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)

        # GET /clocks
        st, body, _ = self._req("GET", "/api/devices/FB2/clocks")
        self.assertEqual(st, 200, msg=body.decode("utf-8"))
        snap = json.loads(body)
        self.assertTrue(snap["running"])
        self.assertEqual(snap["clocks"][0]["name"], "clk_core")

        # POST /clocks/period
        st, body, _ = self._req("POST", "/api/devices/FB2/clocks/period", {"clock": "clk_core", "freq_mhz": 25.0})
        self.assertEqual(st, 200, msg=body.decode("utf-8"))
        self.assertEqual(json.loads(body)["actual"]["freq_mhz"], 25.0)

        # POST /clocks/control (stop -> step -> run)
        st, body, _ = self._req("POST", "/api/devices/FB2/clocks/control", {"action": "stop"})
        self.assertEqual(st, 200)
        self.assertFalse(json.loads(body)["snapshot"]["running"])

        st, body, _ = self._req("POST", "/api/devices/FB2/clocks/control", {"action": "step", "clock": "clk_core", "cycles": 5})
        self.assertEqual(st, 200)

        st, body, _ = self._req("POST", "/api/devices/FB2/clocks/control", {"action": "run"})
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(body)["snapshot"]["running"])

        # POST /clocks/master
        st, body, _ = self._req("POST", "/api/devices/FB2/clocks/master", {"frequency_mhz": 50.0, "start_clocks": True})
        self.assertEqual(st, 200, msg=body.decode("utf-8"))
        self.assertEqual(json.loads(body)["actual_master_mhz"], 50.0)


if __name__ == "__main__":
    unittest.main()
