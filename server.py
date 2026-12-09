#!/usr/bin/env python3
"""Zero-dependency HTTP server for FPGA Control Center (live Resource Pool)."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from fpga_backend import BackendError, BadRequestError, FPGAManager, NotFoundError
from rtl_backend import RTLManager
from rtl_engine.models import ValidationError

MAX_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MB


class _FPGAServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address,
        handler_cls,
        manager: FPGAManager,
        static_dir: Path,
        rtl_manager: RTLManager | None = None,
    ):
        self.manager = manager
        self.rtl_manager = rtl_manager or RTLManager(log_sink=manager.store.append_log)
        self.static_dir = static_dir.resolve()
        super().__init__(server_address, handler_cls)


class FPGAHandler(BaseHTTPRequestHandler):
    server: _FPGAServer

    def log_message(self, fmt: str, *args: Any) -> None:
        if os.environ.get("FPGA_HTTP_QUIET") == "1":
            return
        sys.stderr.write(f"[http] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            self._send_json({"error": "Not found"}, status=404)
            return
        ctype, _ = mimetypes.guess_type(str(path))
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", (ctype or "application/octet-stream") + ("; charset=utf-8" if (ctype or "").startswith("text/") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self, max_bytes: int = 2 * 1024 * 1024) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise BadRequestError("Invalid Content-Length header")
        if length < 0 or length > max_bytes:
            raise BadRequestError(f"Request body exceeds limit ({max_bytes} bytes)")
        if length == 0:
            return b""
        return self.rfile.read(length)

    def _read_json(self) -> dict[str, Any]:
        raw = self._read_body()
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BadRequestError(f"Invalid JSON body: {exc}")
        if not isinstance(data, dict):
            raise BadRequestError("JSON body must be an object")
        return data

    def do_GET(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path == "/" or path == "/index.html":
                self._send_file(self.server.static_dir / "index.html")
                return
            if path == "/api/health":
                self._send_json({"ok": True})
                return
            if path == "/api/devices":
                self._send_json(self.server.manager.list_devices())
                return
            if path == "/api/images":
                self._send_json({"images": self.server.manager.list_images()})
                return
            if path == "/api/logs":
                level = (qs.get("level") or ["all"])[0]
                self._send_json({"logs": self.server.manager.get_logs(level)})
                return

            m_dev_clks = re.fullmatch(r"/api/devices/([A-Za-z0-9_-]+)/clocks", path)
            if m_dev_clks:
                self._send_json(self.server.manager.get_slot_clocks(m_dev_clks.group(1)))
                return

            m_job = re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]+)", path)
            if m_job:
                job = self.server.manager.get_job(m_job.group(1))
                if not job:
                    raise NotFoundError(f"Job not found: {m_job.group(1)}")
                self._send_json(job)
                return

            # RTL Engine API (GET)
            if path == "/api/rtl/tools":
                self._send_json(self.server.rtl_manager.get_tools())
                return
            if path == "/api/rtl/hardware/profiles":
                self._send_json({"profiles": self.server.rtl_manager.list_hardware_profiles()})
                return
            if path == "/api/rtl/hardware/phd":
                phd_p = (qs.get("path") or [""])[0]
                self._send_json(self.server.rtl_manager.get_phd_details(phd_p))
                return
            if path == "/api/rtl/projects":
                self._send_json({"projects": self.server.rtl_manager.list_projects()})
                return
            m_hier = re.fullmatch(r"/api/rtl/projects/([A-Za-z0-9_-]+)/hierarchy", path)
            if m_hier:
                self._send_json(self.server.rtl_manager.get_hierarchy(m_hier.group(1)))
                return
            m_cons = re.fullmatch(r"/api/rtl/projects/([A-Za-z0-9_-]+)/constraints", path)
            if m_cons:
                self._send_json(self.server.rtl_manager.get_project_constraints(m_cons.group(1)))
                return
            if path == "/api/rtl/runs":
                pid = (qs.get("project_id") or [None])[0]
                self._send_json({"runs": self.server.rtl_manager.list_runs(pid)})
                return
            m_run_dossier = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/dossier", path)
            if m_run_dossier:
                self._send_json(self.server.rtl_manager.get_run_dossier(m_run_dossier.group(1)))
                return
            m_run_cons = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/constraints", path)
            if m_run_cons:
                self._send_json(self.server.rtl_manager.get_run_constraints(m_run_cons.group(1)))
                return
            m_run_file = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/file", path)
            if m_run_file:
                rel_p = (qs.get("path") or [""])[0]
                self._send_json(self.server.rtl_manager.read_run_file(m_run_file.group(1), rel_p))
                return
            m_run = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)", path)
            if m_run:
                self._send_json({"run": self.server.rtl_manager.get_run(m_run.group(1))})
                return
            m_rjob = re.fullmatch(r"/api/rtl/jobs/([A-Za-z0-9_-]+)", path)
            if m_rjob:
                job = self.server.rtl_manager.get_job(m_rjob.group(1))
                if not job:
                    raise NotFoundError(f"RTL job not found: {m_rjob.group(1)}")
                self._send_json(job)
                return
            m_vjob = re.fullmatch(r"/api/rtl/vps/jobs/([A-Za-z0-9_-]+)", path)
            if m_vjob:
                try:
                    tail = int((qs.get("log_tail") or ["200"])[0])
                except ValueError:
                    tail = 200
                stage_q = (qs.get("stage") or [None])[0]
                job = self.server.rtl_manager.get_vps_job(m_vjob.group(1), log_tail=tail, stage=stage_q)
                if not job:
                    raise NotFoundError(f"VPS job not found: {m_vjob.group(1)}")
                self._send_json(job)
                return

            # Static asset fallback within static_dir (Python 3.8 safe)
            rel = path.lstrip("/")
            candidate = (self.server.static_dir / rel).resolve()
            if os.path.commonpath([str(self.server.static_dir), str(candidate)]) == str(self.server.static_dir) and candidate.is_file():
                self._send_file(candidate)
                return

            self._send_json({"error": f"Not found: {path}"}, status=404)
        except BackendError as exc:
            self._send_json({"error": str(exc)}, status=exc.status_code)
        except Exception as exc:
            self._send_json({"error": f"Internal error: {exc}"}, status=500)

    def do_POST(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/images/upload":
                filename = unquote(self.headers.get("X-Filename", "")).strip()
                data = self._read_body(max_bytes=MAX_UPLOAD_BYTES)
                rec = self.server.manager.upload_image(filename, data)
                self._send_json({"image": rec}, status=201)
                return

            m_dev_clk = re.fullmatch(r"/api/devices/([A-Za-z0-9_-]+)/clocks/(period|master|control)", path)
            if m_dev_clk:
                slot, sub = m_dev_clk.group(1), m_dev_clk.group(2)
                body = self._read_json()
                if sub == "period":
                    res = self.server.manager.set_slot_clock_period(
                        slot,
                        body.get("clock", ""),
                        period_ns=body.get("period_ns"),
                        freq_mhz=body.get("freq_mhz"),
                        duty_pct=body.get("duty_pct"),
                        force=bool(body.get("force", False)),
                        auto_resume=bool(body.get("auto_resume", True)),
                    )
                    self._send_json(res)
                    return
                if sub == "master":
                    res = self.server.manager.set_slot_master_clock_freq(
                        slot,
                        body.get("frequency_mhz"),
                        group=body.get("group") or "",
                        start_clocks=bool(body.get("start_clocks", True)),
                        pulse_reset=bool(body.get("pulse_reset", False)),
                    )
                    self._send_json(res)
                    return
                if sub == "control":
                    res = self.server.manager.control_slot_clocks(
                        slot,
                        body.get("action", ""),
                        clock_name=body.get("clock") or "",
                        cycles=body.get("cycles", 1),
                    )
                    self._send_json(res)
                    return

            m_dev = re.fullmatch(r"/api/devices/([A-Za-z0-9_-]+)/(reserve|release|program|reset|cleanup)", path)
            if m_dev:
                slot, action = m_dev.group(1), m_dev.group(2)
                if action == "reserve":
                    dev = self.server.manager.soft_reserve(slot)
                    self._send_json({"device": dev})
                    return
                if action == "release":
                    dev = self.server.manager.release_slot(slot)
                    self._send_json({"device": dev})
                    return
                if action == "reset":
                    res = self.server.manager.reset_slot(slot)
                    self._send_json(res)
                    return
                if action == "cleanup":
                    body = self._read_json()
                    raw_jid = body.get("job_id")
                    expected_jid = int(raw_jid) if raw_jid is not None and str(raw_jid).strip() != "" else None
                    force = bool(body.get("force", False))
                    res = self.server.manager.cleanup_slot(slot, expected_job_id=expected_jid, force=force)
                    self._send_json(res)
                    return
                if action == "program":
                    body = self._read_json()
                    image_id = body.get("image_id")
                    if not image_id or not isinstance(image_id, str):
                        raise BadRequestError("Missing 'image_id' in request body")
                    job = self.server.manager.start_program(slot, image_id)
                    self._send_json(job, status=202)
                    return

            # RTL Engine API (POST)
            if path == "/api/rtl/projects":
                body = self._read_json()
                rec = self.server.rtl_manager.register_project(body)
                self._send_json({"project": rec}, status=201)
                return

            m_rproj_auto = re.fullmatch(r"/api/rtl/projects/([A-Za-z0-9_-]+)/constraints/auto-detect", path)
            if m_rproj_auto:
                res = self.server.rtl_manager.auto_detect_project_constraints(m_rproj_auto.group(1))
                self._send_json(res)
                return

            m_rproj = re.fullmatch(r"/api/rtl/projects/([A-Za-z0-9_-]+)/(rescan|validate|generate|constraints)", path)
            if m_rproj:
                pid, action = m_rproj.group(1), m_rproj.group(2)
                body = self._read_json()
                if action == "rescan":
                    rec = self.server.rtl_manager.rescan_project(pid)
                    self._send_json({"project": rec})
                    return
                if action == "validate":
                    res = self.server.rtl_manager.validate_project_config(pid, body)
                    self._send_json(res)
                    return
                if action == "generate":
                    run = self.server.rtl_manager.generate_workspace(pid, body)
                    self._send_json({"run": run}, status=201)
                    return
                if action == "constraints":
                    res = self.server.rtl_manager.save_project_constraints(pid, body)
                    self._send_json(res)
                    return

            m_run_auto = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/constraints/auto-detect", path)
            if m_run_auto:
                res = self.server.rtl_manager.auto_detect_run_constraints(m_run_auto.group(1))
                self._send_json(res)
                return

            m_run_cons = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/constraints", path)
            if m_run_cons:
                body = self._read_json()
                res = self.server.rtl_manager.save_run_constraints(m_run_cons.group(1), body)
                self._send_json(res)
                return

            m_rart = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/artifacts", path)
            if m_rart:
                body = self._read_json()
                res = self.server.rtl_manager.attach_run_artifacts(m_rart.group(1), body)
                self._send_json(res)
                return

            m_rver = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/verify", path)
            if m_rver:
                body = self._read_json()
                job = self.server.rtl_manager.start_verify(m_rver.group(1), body)
                self._send_json(job, status=202)
                return

            m_rvps = re.fullmatch(r"/api/rtl/runs/([A-Za-z0-9_-]+)/vps/(build|push-image)", path)
            if m_rvps:
                rid, action = m_rvps.group(1), m_rvps.group(2)
                body = self._read_json()
                if action == "build":
                    job = self.server.rtl_manager.start_vps_build(rid, body)
                    self._send_json(job, status=202)
                    return
                if action == "push-image":
                    res = self.server.rtl_manager.package_run_to_image_repo(
                        rid,
                        self.server.manager,
                        allow_bringup=bool(body.get("allow_bringup_push", False)),
                    )
                    self._send_json(res)
                    return

            m_vcan = re.fullmatch(r"/api/rtl/vps/jobs/([A-Za-z0-9_-]+)/cancel", path)
            if m_vcan:
                job = self.server.rtl_manager.cancel_vps_build(m_vcan.group(1))
                self._send_json(job)
                return

            self._send_json({"error": f"Not found: {path}"}, status=404)
        except ValidationError as exc:
            self._send_json(
                {
                    "error": str(exc),
                    "validation": exc.validation.to_dict() if exc.validation else None,
                },
                status=400,
            )
        except BackendError as exc:
            self._send_json({"error": str(exc)}, status=exc.status_code)
        except Exception as exc:
            self._send_json({"error": f"Internal error: {exc}"}, status=500)

    def do_DELETE(self) -> None:
        try:
            path = urlparse(self.path).path
            m_rproj = re.fullmatch(r"/api/rtl/projects/([A-Za-z0-9_-]+)", path)
            if m_rproj:
                res = self.server.rtl_manager.delete_project(m_rproj.group(1))
                self._send_json(res)
                return
            self._send_json({"error": f"Not found: {path}"}, status=404)
        except BackendError as exc:
            self._send_json({"error": str(exc)}, status=exc.status_code)
        except Exception as exc:
            self._send_json({"error": f"Internal error: {exc}"}, status=500)


def create_server(
    host: str,
    port: int,
    manager: FPGAManager | None = None,
    static_dir: Path | None = None,
    rtl_manager: RTLManager | None = None,
) -> _FPGAServer:
    base = Path(__file__).resolve().parent
    mgr = manager or FPGAManager()
    sdir = static_dir or (base / "static")
    return _FPGAServer((host, port), FPGAHandler, mgr, sdir, rtl_manager=rtl_manager)


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    httpd = create_server(host, port)
    print(f"FPGA Control Center listening on http://{host}:{port} (bridge -> fpga-118)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
