# FPGA Resource Pool Live Integration Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a live, zero-dependency web application on `ic00` (`0.0.0.0:8080`) that connects Sheet 03 (`FPGA resource pool`), `Image repository`, and `Activity log` to the real proFPGA VP1902 hardware on `10.11.42.118` (`vhost2`) using `/home/nuc/fpga_bitfile/yang.su/test_xgmac_redcomp.out.tar.gz`.

**Architecture:** A Python 3.12 stdlib HTTP server (`server.py`) serves the prototype frontend (`static/index.html`) and delegates hardware discovery, soft-locking, `tmux`-hosted `redrun` programming, Tcl reset, and clean `quit` release to `fpga_backend.py` over non-interactive SSH (`fpga-118`), persisting session ownership and logs in `data/state.json`.

**Tech Stack:** Python 3.12 standard library (`http.server`, `subprocess`, `threading`, `json`, `unittest`), OpenSSH (`fpga-118`), remote `tmux` + VPS `redrun` + `profpga_cs_run`, vanilla HTML/CSS/JS.

**Spec:** [2026-12-04-resource-pool-live-design.md](file:///home/rvsilicon.cn/yang.su/fpga_platform_manage/docs/superpowers/specs/2026-12-04-resource-pool-live-design.md)

## Global Constraints

- Zero third-party Python/Node dependencies on `ic00` (Python 3.12 stdlib only).
- Never kill, reset, or interfere with non-platform reservations (e.g., `jinhui.gong` on FA1/FA2, `kaijun.huang` on FB1).
- Never invoke `profpga_cs_run --kill-reservation`.
- Always use `suppress -id 24486` and `configure -system system0 -location RA0_MB0_<SLOT>` with isolated per-run working directory under `/home/nuc/fpga_bitfile/yang.su/web_runs/`.
- Record Beijing time (`+08:00`) in logs while preserving raw hardware/host timestamps.

## Review Focus

1. **8-char username truncation in `redreserve`**: scheduler table truncates `jinhui.gong` to `jinhui.g`; backend must recover full username via read-only SQLite DB join and never mark another user's slot as available.
2. **Board lock present without scheduler reservation (or vice versa)**: if either scheduler OR board reports a lock on a slot that is not owned by an active platform session, slot must be reported `busy` and blocked from programming/reset/release.
3. **Concurrent programming / double-click on same slot**: per-slot mutex/in-flight check must reject overlapping program requests with HTTP 409.
4. **Reset/Release attempted on someone else's slot or a slot without a live platform `tmux` session**: backend must reject with HTTP 403/409 without sending any command to `118`.
5. **SSH connectivity drop or `118` command timeout**: `GET /api/devices` must degrade gracefully (mark slots `offline` + surface error message) instead of crashing the HTTP server.

---

### Task 1: Remote Output Parsers & Slot Reconciliation (`fpga_backend.py`)

**Files:**
- Create: `fpga_backend.py`
- Test: `tests/test_fpga_backend.py`

**Interfaces:**
- Produces:
  - `SLOTS = ("FA1", "FA2", "FB1", "FB2")` and `SLOT_META`
  - `parse_profpga_reservations(text: str) -> dict`
  - `reconcile_devices(snapshot: dict, state: dict) -> list[dict]`
  - `StateStore(path: Path)` with atomic JSON persistence

- [ ] **Step 1: Write failing tests in `tests/test_fpga_backend.py`** covering:
  - Parsing real `profpga_cs_run --get-reservations all` output (motherboard serial, hardware UTC timestamp, Fa1/Fa2/Fb1 locks, Fb2 free).
  - Reconciling 8-char truncated scheduler usernames via DB full username, board-only lock safety (`busy`), platform-owned `tmux` session (`owned`), soft reservation (`owned` with `session_active=False`), and SSH error fallback (`offline`).
- [ ] **Step 2: Run `python3 -m unittest tests/test_fpga_backend.py -v`** and verify RED failure (`ModuleNotFoundError`).
- [ ] **Step 3: Implement parsers, `StateStore`, and `reconcile_devices` in `fpga_backend.py`**.
- [ ] **Step 4: Run `python3 -m unittest tests/test_fpga_backend.py -v`** and verify GREEN.

---

### Task 2: Hardware Operations Orchestrator (`FPGAManager` in `fpga_backend.py`)

**Files:**
- Modify: `fpga_backend.py`
- Modify: `tests/test_fpga_backend.py`

**Interfaces:**
- Consumes: Task 1 parsers & `StateStore`
- Produces:
  - `FPGAManager(runner, state_path)` with methods:
    - `list_devices() -> dict`
    - `list_images() -> list[dict]`
    - `upload_image(filename: str, data: bytes) -> dict`
    - `soft_reserve(slot: str) -> dict`
    - `start_program(slot: str, image_id: str) -> dict`
    - `get_job(job_id: str) -> dict | None`
    - `reset_slot(slot: str) -> dict`
    - `release_slot(slot: str) -> dict`
    - `get_logs(level: str = "all") -> list[dict]`

- [ ] **Step 1: Write failing tests in `tests/test_fpga_backend.py`** using a fake `SSHRunner` covering:
  - Rejecting `soft_reserve`, `start_program`, `reset_slot`, `release_slot` on a slot occupied by another user (`jinhui.gong`).
  - Rejecting overlapping `start_program` on the same slot (concurrency guard).
  - Successful `start_program` sequence: isolated workdir unpack, `ipaddr` patch, `tmux` launch, Tcl with `suppress -id 24486` + `configure -system system0 -location RA0_MB0_FB2` + `download -v` + `run` + `reset -deassert RST` + clock/reset readback verification, persisted active session.
  - Successful `reset_slot` (only on platform-owned active session) sending assert/deassert Tcl with readback.
  - Successful `release_slot` on soft-reserved slot (local only) vs active session (`quit` to `tmux` + dual lock readback confirmation).
  - Graceful `offline` degradation when SSH fails.
- [ ] **Step 2: Run tests** and verify RED failure.
- [ ] **Step 3: Implement `FPGAManager` and `SubprocessSSHRunner` in `fpga_backend.py`**.
- [ ] **Step 4: Run `python3 -m unittest tests/test_fpga_backend.py -v`** and verify GREEN.

---

### Task 3: HTTP Server & REST API (`server.py`)

**Files:**
- Create: `server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `FPGAManager`
- Produces:
  - `create_server(host: str, port: int, manager: FPGAManager, static_dir: Path) -> ThreadingHTTPServer`
  - Endpoints:
    - `GET /` → serves `static/index.html`
    - `GET /api/devices`
    - `GET /api/images`
    - `POST /api/images/upload` (raw body + `X-Filename` header, `.tar.gz` / `.tgz` validated)
    - `POST /api/devices/<slot>/reserve`
    - `POST /api/devices/<slot>/release`
    - `POST /api/devices/<slot>/program` (`{"image_id": "..."}`)
    - `POST /api/devices/<slot>/reset`
    - `GET /api/jobs/<job_id>`
    - `GET /api/logs` (`?level=all|INFO|PASS|WARN|ERROR`)

- [ ] **Step 1: Write failing API tests in `tests/test_server.py`** spinning up `create_server("127.0.0.1", 0, ...)` against a fake-SSH `FPGAManager`, asserting status codes (200, 202, 400, 403, 404, 409) and JSON contracts.
- [ ] **Step 2: Run `python3 -m unittest tests/test_server.py -v`** and verify RED failure.
- [ ] **Step 3: Implement `server.py`**.
- [ ] **Step 4: Run `python3 -m unittest discover -s tests -v`** and verify GREEN.

---

### Task 4: Wire Prototype Frontend to Live API (`static/index.html`)

**Files:**
- Create: `static/index.html`

**Interfaces:**
- Consumes: `/api/*` endpoints from Task 3.

- [ ] **Step 1: Port the user's exact HTML/CSS prototype into `static/index.html`** preserving all 6 views and visual styling.
- [ ] **Step 2: Wire Sheet 03 (`Resource pool`), `Image repository`, and `Activity log`** to real `/api/*` calls:
  - Live `LIVE · 10.11.42.118` status badge (turning warning/offline if `118` unreachable).
  - Real 4-slot device grid (`FA1`, `FA2`, `FB1`, `FB2`) showing motherboard `B793801`, host (`fpga2` / `vhost2`), real owner, job ID / rid, and active image.
  - Pre-select `test_xgmac_redcomp.out.tar.gz` in Image Repository & allow uploading local `.tar.gz` archives via `Browse file`.
  - Real Preflight checks (Target availability, Archive verified on 118, Board metadata `VPS VP1902 / system0`, Hardware SSH link).
  - Real `Program FPGA` button launching `/api/devices/<slot>/program` and polling `/api/jobs/<id>` to drive stage label, progress bar, and live logs.
  - Real `Reserve / Release` and `Reset` buttons wired to `/api/devices/<slot>/reserve|release|reset`.
  - Live Operation log & Activity log backed by `/api/logs` + Export log.
- [ ] **Step 3: Verify HTML/JS syntax** (no JS errors, served cleanly by `server.py`).

---

### Task 5: End-to-End Verification Against Live `118` (Read-Only + Live HTTP Check)

**Files:**
- None (verification only)

- [ ] **Step 1: Run full unit test suite** `python3 -m unittest discover -s tests -v` and confirm 0 failures.
- [ ] **Step 2: Start `server.py` on `ic00` (`0.0.0.0:8080`) as a background daemon** and verify:
  - `GET http://127.0.0.1:8080/` returns 200 HTML.
  - `GET http://127.0.0.1:8080/api/devices` returns real live status of FA1/FA2/FB1/FB2 from `10.11.42.118` (matching `profpga_cs_run` + scheduler SQLite).
  - `GET http://127.0.0.1:8080/api/images` verifies `/home/nuc/fpga_bitfile/yang.su/test_xgmac_redcomp.out.tar.gz` exists (~124 MB) on `118`.
  - Safety guard test: attempting `POST /api/devices/FA1/reserve` (occupied by `jinhui.gong`) returns HTTP 409 without touching FA1.
- [ ] **Step 3: Leave the live server running** (or report URL & PID cleanly) and report exact verification evidence to the user.
