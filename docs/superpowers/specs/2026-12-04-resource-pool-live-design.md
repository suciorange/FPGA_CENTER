# FPGA Resource Pool Live Integration Design

**Date:** 2026-12-04  
**Scope:** Connect Sheet 03 (`FPGA resource pool`), `Image repository`, and `Activity log` in FPGA Control Center to real proFPGA VP1902 hardware managed by `10.11.42.118` (`vhost2`), served from `ic00` (`10.10.42.152`).

## Intent & Why

The user has an interactive HTML prototype for FPGA Control Center and has established non-interactive SSH from `ic00` (`10.10.42.152`) to `fpga-118` (`nuc@10.11.42.118`). They want Sheet 03 (`FPGA resource pool`) to stop simulating and instead query real hardware status, program real VP1902 slots using `/home/nuc/fpga_bitfile/yang.su/test_xgmac_redcomp.out.tar.gz`, reset platform-owned sessions, and release them safely without touching other users' reservations.

## Goals & Non-Goals

- **Goals:**
  - Live inventory of all 4 real VP1902 slots (`FA1`, `FA2`, `FB1`, `FB2`) on motherboard `B793801` (`10.11.42.117`) via `fpga-118`.
  - Accurate owner resolution by joining `redreserve` CLI output with the read-only scheduler SQLite database (handling the 8-character username truncation bug) and `profpga_cs_run --get-reservations all`.
  - Pre-configured catalog image `/home/nuc/fpga_bitfile/yang.su/test_xgmac_redcomp.out.tar.gz` plus optional local `.tar.gz` upload to an isolated directory on `118`.
  - Plan A lifecycle: soft-reserve in web platform (no empty hardware lock) → real `Program` launches a persistent `tmux`-hosted `redrun` session on `118` (`suppress -id 24486`, `configure -system system0 -location RA0_MB0_<SLOT>`, `download -v`, `run`, `report clocks`, `reset -deassert RST`, readback verify) → `Reset` runs `assert`/`deassert` with readback on the platform-owned `tmux` session → `Release` sends `quit` and verifies both scheduler and board locks clear.
  - Persistent state and Beijing-time activity logs (preserving raw hardware/host timestamps) in `data/state.json`.
  - Preserve the existing visual design and remaining prototype views (`Requirements`, `Build image`, `Settings`).
- **Non-Goals / Anti-Goals:**
  - Never kill, reset, or interfere with another user's slot reservation or running `redrun` session.
  - Never invoke `profpga_cs_run --kill-reservation` directly.
  - Do not connect `153` Vivado builds or VU19P lab boards in this milestone.

## Approaches Considered

1. **Selected — Zero-dependency Python 3.12 backend on `ic00` + SSH to `fpga-118` + `tmux`-hosted `redrun`:**
   - Uses `ic00`'s built-in Python 3.12 (`ThreadingHTTPServer`, `subprocess`, `threading`, `json`) with zero external installs, keeps web infrastructure off the shared `118` lab box, and uses `tmux` on `118` so running FPGA sessions survive web server restarts and browser refreshes.
2. **Rejected — Deploy web server directly on `118`:**
   - Mixes web app deployment onto the shared `nuc` hardware control machine and separates it from the `ic00` project workspace.
3. **Rejected — FastAPI / Node.js stack:**
   - Neither Node nor FastAPI/Flask is installed on `ic00`; stdlib Python is faster to stand up, easier to test, and avoids unnecessary dependency management for this single-page vertical slice.

## Architecture & Interfaces

- **`fpga_backend.py`**:
  - `SSHRunner` protocol (default `SubprocessSSHRunner` executing `ssh -T -o BatchMode=yes fpga-118 bash -s` and `scp`).
  - Pure parsers for scheduler/SQLite snapshot JSON and `profpga_cs_run --get-reservations all` output.
  - `FPGAManager` managing:
    - `list_devices() -> dict` (4 slots `FA1`..`FB2`, metrics, live/offline health, timestamps)
    - `list_images() -> list[dict]` (pre-registered `test_xgmac_redcomp.out.tar.gz` verified on `118` + uploaded `.tar.gz` archives)
    - `register_uploaded_image(filename, content_bytes) -> dict` (transfers to `118` under `/home/nuc/fpga_bitfile/yang.su/web_uploads/`)
    - `soft_reserve(slot) -> dict` / `release(slot) -> dict`
    - `start_program(slot, image_id) -> dict` (spawns background job thread, updates progress stages & logs, persists active `tmux` session on success)
    - `get_job(job_id) -> dict`
    - `reset_slot(slot) -> dict` (platform-owned active session only)
    - `get_logs(level="all") -> list[dict]`
- **`server.py`**:
  - Python 3.12 `ThreadingHTTPServer` binding `HOST` (default `0.0.0.0`) and `PORT` (default `8080`).
  - Serves `static/index.html` at `/` and exposes JSON REST endpoints under `/api/*`.
- **`static/index.html`**:
  - Preserves the exact visual design from the interactive prototype, switches topbar/sidebar badge to `LIVE · 10.11.42.118`, wires Sheet 03, Image Repository, and Activity Log to `/api/*` with live polling for job progress and device refresh.
