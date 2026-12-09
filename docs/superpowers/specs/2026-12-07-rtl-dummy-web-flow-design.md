# Generic Instance-Hierarchy RTL Keep/Dummy Engine & Web Flow Design

**Date:** 2026-12-07  
**Scope:** Add a generic, project-agnostic SystemVerilog RTL analysis, instance-hierarchy Keep/Dummy transformation, isolated workspace generation, and Verilator/VCS verification pipeline to FPGA Center, wired end-to-end into the Web backend (`server.py`) and UI (`static/index.html`, Sheets 01 & 02). Validated against `SOC1` and `SOC2` regression suites without any project-specific hardcoding.

---

## 1. Intent & Why

FPGA Center currently only implements live proFPGA VP1902 hardware pool management (Sheet 03). To evolve FPGA Center into a universal FPGA prototyping platform capable of adapting arbitrary ASIC RTL projects, we need an end-to-end, automated RTL pruning flow:

1. Import any read-only RTL project (via root directory + `.f`/`.F` filelist + optional top/testbench).
2. Accurately analyze real elaborated **Instance Hierarchy**, modules, resolved parameters, ports, and compilation dependencies (`+incdir+`, `+define+`, `package`, `` `include ``, `` `ifdef ``, nested `-f`/`-F`).
3. Let users select **KEEP** or **DUMMY** per **Instance Hierarchy path** (not module name or file name) via Web UI or API, with explicit parent-child conflict checking.
4. Generate a self-contained, non-destructive output workspace containing generated Dummy Wrappers, minimally specialized parent modules, relocated `rtl.f`, and `manifest.json`.
5. Automatically verify the transformed RTL via `pyslang` post-elaboration checks and **Verilator 5.054** compilation/simulation (with pluggable VCS backend), displaying status and logs directly in the Web UI.

`SOC1` and `SOC2` (`/home/rvsilicon.cn/yang.su/soc_proj/{SOC1,SOC2}`) serve as independent regression fixtures to prove cross-project generality—never targets for special-case code.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **100% Instance-Hierarchy-based Keep/Dummy**: Independent control over repeated instantiations of the same module (`u_uart0` vs `u_uart1`), parameterized `generate for` instances (`gen_dma[0].u_chan` vs `gen_dma[1].u_chan`), multiple modules sharing one source file (`serial_blocks.sv`), multi-level hierarchies, and shared parent modules reused across subsystems.
- **Inherit proven Dummy Wrapper semantics**: Replace the target instance's **Module Type** with a standalone, synthesis-friendly Dummy Wrapper while preserving **Instance Name**, exact **Parameter** & **Port** contract, removing internal sequential/memory/submodule logic, and driving deterministic combinational tie-offs.
- **Zero original-project mutation**: Source RTL directories are strictly read-only inputs; all generated RTL, filelists, manifests, and simulation artifacts live in isolated per-run directories under `data/workspaces/`.
- **Pluggable tie-off & simulator architecture**: Default tie-off (`output -> '0`, `inout -> 'z`) satisfies `SOC1`/`SOC2` and safe data-path defaults while supporting rule-based port overrides (e.g., APB `PREADY=1`, AHB `HREADYOUT=1`) for future real ASIC projects. Pluggable simulator backend defaults to local Verilator 5.054 (`/opt/gcc/11.4.0` + `-fcoroutines`) and defines clean adapter interfaces for VCS and future Vivado/RedComp synthesis.
- **End-to-end Web workflow**: Wire Sheets 01 & 02 in `static/index.html` and `/api/rtl/*` in `server.py` while keeping all existing Sheet 03–06 functionality and unit tests intact.
- **Full regression pass**: Pass all baseline and transformed test cases in `SOC1/expected/cases.json` (4 cases) and `SOC2/expected/cases.json` (8 simulation cases + 1 parent-child conflict rejection case), plus unit tests covering multi-parent cloning, nested generates, and tie-off overrides.

### Non-Goals (Phase A Scope)
- Vivado / VPS `redcomp` synthesis, XDC pinout pruning, or PDI bitstream generation (explicitly deferred to Phase B; interfaces remain cleanly separable).
- Removing top-level physical ports (`FPGA_TOP` port pruning). The DUT top-level port contract MUST remain unchanged in Phase A.
- Full protocol-compliant AXI/APB/AHB slave responder generation (configurable constant tie-off rules are supported, not stateful protocol BFMs).
- Rewriting SV `interface`/`modport` ports, Verilog instance arrays (`mod u_arr[0:N]`), or macro-expanded instantiations (`` `INST_MACRO(...) ``). In Phase A, `analyzer.py`/`validator.py` explicitly detect these constructs on targeted paths and return structured `UNSUPPORTED_CONSTRUCT` diagnostics rather than silently generating invalid RTL (real ASIC projects provide dedicated Dummy usage specs at project kickoff).
- Modifying `SOC1` or `SOC2` source files or testbenches.

### Anti-Goals
- **No project-specific hardcoding**: No references to `SOC1`, `SOC2`, `soc1_top`, `soc2_top`, `sig_*`, `uart_port`, `dma_chan`, or `DUMMY_MASK` inside core engine code (`rtl_engine/`).
- **No regex-only RTL parsing**: Never rely on regexes to extract hierarchy, evaluate `` `ifdef ``, or expand `generate for` loops. All elaboration comes from `pyslang`.
- **No silent conflict resolution**: Never silently ignore a contradictory config such as `dummy: ["a.b"]` + `keep: ["a.b.c"]`.
- **No breaking existing Resource Pool**: Existing `/api/devices`, `/api/images`, `/api/jobs`, `/api/logs`, and `tests/test_fpga_backend.py` / `tests/test_server.py` must remain 100% passing.

---

## 3. Environment & Runtime Constraints

- **Python Runtime**: `/usr/bin/python3.8` (where `pyslang` is installed in user site-packages). All code must remain Python 3.8 compatible (`from __future__ import annotations`, no Python 3.10+ runtime union syntax or `match`/`case`, no external pip dependencies beyond `pyslang`).
- **Verilator Toolchain**: `/data/tools/VPS-2026.2/verilator/bin/verilator` (Verilator 5.054), compiled with `/opt/gcc/11.4.0/bin` (`g++` 11.4.0) and `-CFLAGS "-std=c++20 -fcoroutines"` for `--binary --timing`. Paths must be discoverable via environment overrides (`VERILATOR_BIN`, `VERILATOR_CXX_DIR`) with automatic fallback to known host locations and `PATH`.
- **Server Architecture**: Continue using Python stdlib `ThreadingHTTPServer` in `server.py` and single-file vanilla JS/HTML/CSS in `static/index.html` matching the existing aesthetic.

---

## 4. Approaches Considered

### Approach 1 (Selected): `pyslang` Elaboration + Path-Specialized Cloning + AST Rewriting + Parameterized Generate Dispatch
- Use `pyslang.Driver` to preprocess and elaborate the original `.f`/`.F` filelist faithfully.
- Generate standalone Dummy Wrapper modules (`<mod>__fpga_dummy[_<hash>].sv`) preserving original parameter/port signatures and driving tie-offs, leaving original module definitions untouched in their original source files.
- Perform bottom-up tree specialization: rewrite direct instantiation sites to the target module type; clone parent modules only along paths that differ from untouched sibling instantiations of the same parent module; for `generate for` loops where different iterations have different Keep/Dummy outcomes, generate a lightweight parameterized dispatch wrapper (`__fpga_sel_<mod>_<id>`) selected by a constant `genvar` ternary expression.
- **Why selected**: Produces 100% standard, synthesizable IEEE 1800 SystemVerilog compatible with Verilator, VCS, Vivado, and RedComp; handles shared source files, repeated instances, parameterized modules, and `generate for` loops without unrolling explosion or hierarchy-path distortion; aligns directly with the team's proven previous-generation Dummy Wrapper methodology while eliminating manual `` `ifdef `` pre-instrumentation.

### Approach 2 (Rejected): IEEE 1800 SystemVerilog `config` (`instance <path> use <lib>.<cell>`)
- Leave parent RTL untouched and bind dummied instances via a generated `config` block.
- **Why rejected**: Verilator lacks full support for SV `config` instance-level binding, and synthesis tools (Vivado / RedComp) have severe limitations on indexed generate paths (`gen_dma[1].u_chan`), blocking both Phase A Verilator verification and Phase B FPGA synthesis.

### Approach 3 (Rejected): Flattened Netlist Synthesis & Verilog Re-export
- Elaborate/flatten the design via synthesis/netlist tools, delete sub-hierarchies, and write back netlist Verilog.
- **Why rejected**: Destroys RTL readability, parameter structure, vendor IP blackboxes, and synthesis attributes, making it unsuitable for real ASIC FPGA prototyping.

---

## 5. System Architecture & Module Boundaries

Create a clean Python package `rtl_engine/` alongside existing `fpga_backend.py` and `server.py`:

```text
fpga_center/
├── fpga_backend.py          # Existing Sheet 03 live VP1902 pool (unchanged API)
├── server.py                # Existing HTTP server + new /api/rtl/* routes
├── rtl_backend.py           # Stateful RTL project/run/job service layer for Web API
├── rtl_engine/
│   ├── __init__.py
│   ├── models.py            # Dataclasses: FilelistPlan, InstanceNode, ModuleDef, TransformConfig, ValidationResult, TransformResult, VerifyResult
│   ├── filelist.py          # Recursive .f/.F parser, env/macro/incdir/lib resolver, relocated rtl.f writer
│   ├── analyzer.py          # pyslang Driver/Compilation elaborator -> hierarchy tree + module/AST metadata
│   ├── validator.py         # Path existence, top protection, parent-child conflict & redundancy validation
│   ├── dummy_gen.py         # Standalone Dummy Wrapper & Parameterized Generate Dispatch Wrapper code generator
│   ├── transformer.py       # Bottom-up path specialization, AST byte-span rewriter, workspace materializer
│   ├── verifier.py          # Post-gen pyslang structural verifier + pluggable VerilatorBackend / VcsBackend
│   └── regression.py        # Generic batch runner (loads any JSON case list like cases.json, runs generate + verify)
├── static/index.html        # Existing Sheet 03–06 + wired Sheet 01 (RTL Projects) & Sheet 02 (Keep/Dummy & Verify)
└── tests/
    ├── test_fpga_backend.py # Existing (must stay green)
    ├── test_server.py       # Existing (must stay green)
    ├── test_rtl_engine.py   # Unit tests: filelist, analyzer, validator, dummy_gen, transformer, multi-parent cloning
    ├── test_rtl_soc_regression.py # End-to-end SOC1 & SOC2 cases.json verification via Verilator (auto-skip if soc_proj absent)
    └── test_rtl_api.py      # HTTP API integration tests for /api/rtl/*
```

---

## 6. Core Engine Design Details

### 6.1 Filelist Parser (`rtl_engine/filelist.py`)
Supports standard Synopsys/VCS/RedComp/Verilator `.f` and `.F` syntax:
- Strips `//` line comments, `/* ... */` block comments, and `#` comments; ignores blank lines.
- Expands `$VAR` and `${VAR}` against process environment (plus optional per-project env map).
- Recursively expands:
  - `-f <file>`: resolves `<file>` and its internal relative paths relative to `project_root` (base cwd).
  - `-F <file>`: resolves `<file>` relative to current context and its internal relative paths relative to `<file>`'s parent directory.
  - Detects and rejects circular filelist includes.
- Parses options preserving order:
  - `+incdir+<d1>[+<d2>...]` → list of canonical absolute directories
  - `+define+<NAME>[=<VAL>]` → ordered list of `(name, value_or_None)`
  - `-y <dir>` → library search dirs (canonical absolute)
  - `-v <file>` → library files (canonical absolute)
  - `+libext+<e1>[+<e2>...]` → library extensions
  - Positional source files (`.v`, `.sv`, `.vh`, `.svh`, etc.) → ordered list of canonical absolute paths (deduplicated while preserving first occurrence order).
  - Unknown tool flags are recorded in `passthrough_flags` without crashing.
- **Relocated Output Writer**: Emits a self-contained `rtl.f` where every path (`+incdir+`, `-y`, `-v`, source files) is absolute, original file ordering (packages before modules) is preserved, and generated RTL files are placed in deterministic compilation order.

### 6.2 `pyslang` Analyzer (`rtl_engine/analyzer.py`)
- Invokes `pyslang.Driver` using `FilelistPlan` arguments (`+incdir+`, `+define+`, `-y`, `-v`, `+libext+`, source files, and optional `--top <top_module>`).
- **Top detection**: If `top_module` is omitted:
  - If `comp.getRoot().topInstances` has exactly 1 instance, select it automatically.
  - If 0 or >1 top instances exist, return candidate top module names in an actionable error so the caller/UI can pick one.
- **Hierarchy Walk**:
  - Recursively visits `SymbolKind.Instance`, `SymbolKind.GenerateBlockArray`, and instantiated `SymbolKind.GenerateBlock` (skipping `isUninstantiated == True` so inactive `` `ifdef `` / `if (0)` branches are excluded).
  - Canonical path format:
    - Top instance: `<top_module>`
    - Direct child: `<parent_path>.<inst_name>`
    - Generate array element: `<parent_path>.<block_name>[<arrayIndex>].<inst_name>`
    - Named generate block (e.g. `if (...) begin : g_blk`): `<parent_path>.<block_name>.<inst_name>`
  - For each `InstanceNode`, captures:
    - `path`, `instance_name`, `module_name`, `parent_path`, `depth`, `is_leaf`
    - `def_file`, `def_line` (where `module_name` is defined)
    - `inst_file`, `inst_line` (where this instance is instantiated in its parent)
    - `parameters`: list of `{name, value, type_str}` (from `SymbolKind.Parameter` in `sym.body`)
    - `ports`: list of `{name, direction, type_str, is_signed, width_bits}` (from `sym.body.portList`)
    - `gen_frames`: ordered list of enclosing `generate for` frames `[{block_name, genvar_name, index_value}]` (from `LoopGenerateSyntax.identifier.valueText` and `entry.arrayIndex`)
    - `inst_syntax_key`: unique identifier `(parent_def_file, instantiation_byte_start, instantiation_byte_end, hier_inst_index)` linking the elaborated instance back to its exact AST node in the parent module source!
- **Module Definition Index**:
  - For every elaborated module definition `M`, captures its `ModuleDeclarationSyntax` source file, exact byte span in the file, leading file-level directives (`` `include ``, `` `timescale ``, `import`), header style (ANSI vs non-ANSI), parameter declarations, port declarations, and whether other modules share the same source file (`shared_file: bool`).
- **Diagnostics**: Hard elaboration errors (excluding benign warnings) abort analysis and surface line/file/message details to the user/UI.

### 6.3 Configuration & Conflict Validator (`rtl_engine/validator.py`)
Input: `TransformConfig`:
- `dummy: list[str]` — instance paths to replace with Dummy
- `keep: list[str]` — optional explicit instance paths to keep (unlisted instances implicitly default to Keep)
- `conflict_policy: str = "reject"` — `"reject"` (default, strict)
- `tie_off_rules: list[TieOffRule]` — *(design call)* optional ordered `[{port_pattern: str, value: str, instance_pattern: str = "*"}]` where `instance_pattern` is a glob/regex matched against the canonical instance path (default `"*"` applies globally) and `port_pattern` is a regex matched against port name; first matching rule wins, with fallback `output -> "'0"`, `inout -> "'z"`. This keeps simple 2-field global rules effortless while supporting per-instance overrides (e.g., XSPI `PREADY=0` vs other APB `PREADY=1` as documented in the previous-generation Dummy spec).

Validation rules (evaluated in order):
1. **Path existence**: Every path in `dummy` and `keep` must exist in the elaborated `InstanceNode` index; unknown paths produce a structured `UNKNOWN_PATH` error.
2. **Unsupported construct check (Phase A boundary)**: If a targeted dummy instance (or any ancestor needing rewrite) uses SV `interface`/`modport`/`ref` ports, `SymbolKind.InstanceArray`, or a macro-expanded instantiation whose syntax range is not directly editable in its source file, emit a clear `UNSUPPORTED_CONSTRUCT` error detailing the instance path and construct kind.
3. **Top protection**: Top module path itself cannot be in `dummy` (`TOP_CANNOT_BE_DUMMY` error), preserving the DUT top port contract.
4. **Direct contradiction**: Same path in both `dummy` and `keep` → `DIRECT_CONFLICT` error.
5. **Parent-child conflict**: If path `A` is in `dummy` and strict descendant `D` (where `D` starts with `A + "."`) is in `keep` → `PARENT_CHILD_CONFLICT` error detailing `(ancestor=A, descendant=D)`.
6. **Valid mixed parent-child**: `A` in `keep` and descendant `D` in `dummy` is **valid** (parent container stays alive while child is dummied).
7. **Redundant descendant dummy**: If both `A` and descendant `D` are in `dummy`, normalize by keeping `A` as the effective dummy boundary and emit a non-fatal `REDUNDANT_DUMMY` warning noting `D` is subsumed by `A`.

If any error exists, `validate()` returns `valid=False` and `generate()` refuses to run.

### 6.4 Dummy & Dispatch Wrapper Generation (`rtl_engine/dummy_gen.py`)
1. **Standalone Dummy Wrapper (`<mod>__fpga_dummy[_<rulehash>].sv`)**:
   - Keyed by `(module_name, tie_off_fingerprint)` so identical tie-off assignments share one Dummy Wrapper (`<mod>__fpga_dummy`), while per-instance `tie_off_rules` overrides produce deterministic distinct variants (`<mod>__fpga_dummy_<8hex>`).
   - Header preservation:
     - Copies any file-scope `` `include `` / `` `timescale `` / `import` directives from `<mod>`'s original source file so macros (e.g. `` `SOC2_PCIE_SIG ``) and package types remain in scope.
     - For **ANSI-style** module headers (vast majority of SystemVerilog): extracts the exact parameter port list (`#(...)`) and ANSI port list (`(...)`) from `pyslang`'s `ModuleHeaderSyntax` byte span, renaming only the module identifier.
     - For **non-ANSI** Verilog-1995 module headers: reconstructs a clean ANSI parameter & port list from `pyslang`'s resolved `ParameterSymbol` and `PortSymbol` definitions.
   - Body:
     - Wrapped in `` `ifndef FPGA_CENTER_NO_DUMMY_TIE `` ... `` `endif ``.
     - Emits `assign <port_name> = <tie_value>;` for every `Out` port (resolved via `tie_off_rules` or default `'0`) and `assign <port_name> = 'z;` for `InOut` ports (unless overridden).
     - Contains zero `always`, `initial`, memories, or sub-instances.
2. **Parameterized Generate Dispatch Wrapper (`__fpga_sel_<mod>_<id>.sv`)**:
   - Generated **only** when a single `HierarchyInstantiationSyntax` inside one or more `generate for` loops elaborates to **multiple different target modules** across loop iterations (e.g., `gen_dma[0].u_chan -> dma_chan` and `gen_dma[1].u_chan -> dma_chan__fpga_dummy`).
   - Declares `parameter int FPGA_SEL = 0` prepended to `<mod>`'s exact parameter list, and `<mod>`'s exact port list.
   - Body uses `generate` `if (FPGA_SEL == 0) begin : g_v0 <target_0> #(<passthrough_params>) u_impl (<passthrough_ports>); end else if (FPGA_SEL == 1) begin : g_v1 ... end` mapping each distinct target variant cleanly.
   - Wait — **important subtlety for `output` ports inside `generate` branches**: In SystemVerilog, instantiating a submodule inside `generate if` connected directly to wrapper output ports is 100% legal and synthesizable across Verilator, VCS, Vivado, and RedComp! And for `u_impl`, passing all original parameter overrides (`.P(P)`) and port connections (`.port(port)`) guarantees 100% parameter & width fidelity.
   - At the parent `for`-loop instantiation site, the rewriter replaces `<mod>` with `__fpga_sel_<mod>_<id>` and injects `.FPGA_SEL(<cond_expr>)` into the `#(...)` parameter assignment list (creating `#(.FPGA_SEL(<cond_expr>))` if none existed), where `<cond_expr>` is a constant ternary tree built from the `genvar` names and indices (e.g. `(i == 1) ? 1 : 0`, or nested `((i == 1) && (j == 0)) ? 1 : 0`).
   - **Important**: If the original instantiation used **positional** parameter overrides (`dma_chan #(CH_ID, CH_STEP)`), convert or prepend cleanly (note: SystemVerilog does not mix positional and named params in `#(...)` — so if original params are positional, convert them to named `.PARAM(expr)` using `pyslang`'s parameter order, or put `FPGA_SEL` as the final parameter with a default or pass positionally!). Using named parameters (converting positional overrides via `pyslang`'s resolved parameter list order when injecting `FPGA_SEL`) guarantees clean, unambiguous SV syntax!

### 6.5 Bottom-Up Path Specialization & AST Rewriting (`rtl_engine/transformer.py`)
1. **Effective Action Resolution**:
   - Mark effective `DUMMY` boundary nodes (top-most dummied ancestors after validation).
   - Traverse bottom-up from leaves to `top_module`:
     - Leaf or subtree with zero dummied descendants: `effective_module = original module_name` (untouched!).
     - Node marked `DUMMY`: `effective_module = <mod>__fpga_dummy` (registers dummy module for generation).
     - `KEEP` node with at least one changed descendant: compute a canonical `variant_key = (module_name, sorted((inst_syntax_key, gen_index_tuple, child_effective_module)...))`:
       - If this node is `top_module`: target rewritten module name stays `top_module` (placed in `rtl_gen/modified/<top_module>.sv`).
       - Otherwise: assign a deduplicated clone name `<module_name>__fpga_v<N>` keyed by `variant_key` (placed in `rtl_gen/modified/<module_name>__fpga_v<N>.sv`). Original `<module_name>` stays untouched in its original source file so untouched sibling branches continue using it!
2. **AST Byte-Span Rewriting**:
   - Operates on the original source text of `module_name` (within its `ModuleDeclarationSyntax` span, plus file-scope directives).
   - Handles both single-instance statements (`uart_port #(...) u_uart1 (...);`) and multi-instance comma-separated statements (`uart_port u0 (...), u1 (...);` — splits into separate statements when only one instance changes).
   - Applies non-overlapping byte-span edits in reverse offset order:
     - Renames module declaration header to `<clone_name>` (unless it is `top_module`).
     - Rewrites only targeted instantiation sites (direct replacement or dispatch wrapper + `FPGA_SEL` injection) and prepends audit comment `// [FPGA Center] ...`.
   - **Shared source files** (multiple modules in one `.sv` file, e.g. `serial_blocks.sv`):
     - Non-top clones & dummy modules are always written to **new standalone files** under `rtl_gen/`, leaving the shared source file untouched in `rtl.f`.
     - If the **top module itself** happens to share a file with helper modules, copy the file to `rtl_gen/modified/` and rewrite ONLY the top module's byte span while preserving the sibling modules in that copied file, then substitute that file entry in `rtl.f`.
3. **Isolated Workspace Materialization**:
   - Creates `data/workspaces/<project_id>/<run_id>/`:
     - `rtl_gen/dummy/*.sv`
     - `rtl_gen/wrappers/*.sv`
     - `rtl_gen/modified/*.sv`
     - `rtl.f` (ordering: options/incdirs/defines/libext/libdirs → original source files with top-file substituted if modified → generated dummy/wrapper/modified files placed **before** any module that instantiates them, or cleanly: packages first, then original untouched files, then `dummy/`, `wrappers/`, `modified/` — note: in SV compilation units, modules can appear in any order relative to each other as long as packages precede modules, and placing `dummy/` + `wrappers/` + `modified/` right before the modified top file guarantees clean order across VCS, Verilator, Vivado, and RedComp!)
     - `manifest.json` (complete provenance, config, per-instance mapping, warnings, file list)

### 6.6 Post-Generation Structural Check & Verification (`rtl_engine/verifier.py`)
1. **Fast Structural Self-Check (runs automatically on every `generate()`)**:
   - Re-elaborates the generated `rtl.f` with `pyslang.Driver` and `--top <top_module>`.
   - Verifies:
     - Zero elaboration errors.
     - Top module port names, directions, and types match the original top module 100%.
     - Every requested `DUMMY` boundary path exists in the new hierarchy and is bound to its generated `*__fpga_dummy` module (or dispatch wrapper selecting dummy).
     - Every requested/implicit `KEEP` leaf instance (not under a dummied parent) retains its original module implementation and identical resolved parameter values!
2. **Pluggable Simulator Verification (`verify()`)**:
   - `SimulatorBackend` protocol with `VerilatorBackend` (active default) and `VcsBackend` (ready when `vcs` is on `PATH`).
   - Two modes:
     - `elab`: runs `pyslang` structural check + `verilator --lint-only -Wno-TIMESCALEMOD -Wno-fatal -f rtl.f --top-module <top>`.
     - `sim`: requires `sim_tb_files` and `sim_top`; builds generated `rtl.f` + TB into `<run_dir>/sim_build/` using Verilator (`--binary --timing -CFLAGS "-std=c++20 -fcoroutines" -Wno-TIMESCALEMOD -Wno-fatal`), executes `simv` with configured `plusargs` (e.g. `["+DUMMY_MASK=20"]`), captures full `compile.log` and `sim.log`, and returns structured `{passed, exit_code, compile_ok, sim_ok, duration_s, summary_line, compile_log_tail, sim_log_tail}`.
   - Timeout protection (configurable, default 120s compile, 30s sim) so runaway TBs never hang the server.

---

## 7. Persistence, HTTP API, and Web UI

### 7.1 Backend Service (`rtl_backend.py`)
- Persists registered projects and run metadata in `data/rtl_state.json` (separate from Sheet 03's `data/state.json`, using the same atomic write + `RLock` pattern).
- Runs long verification builds asynchronously in background threads (same `job_id` polling model as `fpga_backend.py`) and also appends concise summary entries to the shared activity log when appropriate.
- Security/safety guardrails:
  - Never modifies or deletes files inside any registered `project_root`.
  - Validates `run_id` / `project_id` identifiers (`[A-Za-z0-9_-]+`) and ensures file preview endpoints strictly stay inside `data/workspaces/`.

### 7.2 REST API (`/api/rtl/*` in `server.py`)
| Method & Path | Purpose |
|---|---|
| `GET /api/rtl/tools` | Report detected tool availability (`pyslang`, `verilator`, `g++ 11+`, `vcs`) |
| `GET /api/rtl/projects` | List registered RTL projects |
| `POST /api/rtl/projects` | Register & scan project `{name, project_root, filelist, top_module?, sim_tb_files?, sim_top?}` |
| `DELETE /api/rtl/projects/<id>` | Unregister project (metadata only; source untouched) |
| `POST /api/rtl/projects/<id>/rescan` | Re-run `pyslang` elaboration on project |
| `GET /api/rtl/projects/<id>/hierarchy` | Return full elaborated instance tree + module/port/parameter metadata + filelist summary |
| `POST /api/rtl/projects/<id>/validate` | Real-time validation of `{dummy, keep, conflict_policy?, tie_off_rules?}` |
| `POST /api/rtl/projects/<id>/generate` | Run Keep/Dummy transformation into isolated workspace + `pyslang` post-check |
| `GET /api/rtl/runs` | List generated runs (optionally filtered by `?project_id=...`) |
| `GET /api/rtl/runs/<run_id>` | Return run metadata, manifest, generated file paths, latest verification result |
| `GET /api/rtl/runs/<run_id>/file?path=...` | Read a generated file inside that run's workspace (`rtl.f`, `manifest.json`, `rtl_gen/...`) for Web preview |
| `POST /api/rtl/runs/<run_id>/verify` | Start async Verilator/VCS verification job `{mode: "elab"\|"sim", simulator?, sim_tb_files?, sim_top?, plusargs?}` |
| `GET /api/rtl/jobs/<job_id>` | Poll verification job progress, logs, and PASS/FAIL outcome |

### 7.3 Web UI (`static/index.html`)
- Preserves existing visual design system (warm paper editorial panels + dark instrument console, monospace technical badges) and keeps Sheets 03–06 completely functional.
- **Navigation updates**:
  - Sheet 01 (`data-view="requirements"` → relabeled **RTL Projects**): Register any RTL project via form (project name, root directory path, RTL filelist path, optional top module, optional TB file & sim top), show tool health badges (`pyslang`, `Verilator 5.054`, `VCS`), list registered projects with module/instance counts and actions (**Open Hierarchy**, **Rescan**, **Remove**).
  - Sheet 02 (`data-view="build"` → relabeled **Keep / Dummy & Verify**):
    - Project selector bar at top.
    - **Left panel — Elaborated Instance Hierarchy Tree**: Searchable, collapsible tree showing instance path, module name, resolved parameter tags (`ID=1`, `INVERT=0`), port count, source file, and explicit per-instance state selector (**Default/Keep** · **Explicit Keep** · **Dummy**) so users can also deliberately test parent-child conflicts from the UI! Conflict rows highlight inline with diagnostic message.
    - **Right dark instrument console**:
      - `01 · Selection & Conflict Check`: Kept/Dummy counts, live validation badge (`VALID` / `CONFLICT`), optional custom Tie-off rule editor (Port regex, Tie value, optional Instance scope defaulting to `*`).
      - `02 · Generate Workspace`: Trigger generation; displays isolated workspace path, post-gen `pyslang` structural check badge, and clickable file preview drawer (`rtl.f`, `manifest.json`, generated `*_dummy.sv` / modified RTL).
      - `03 · Verify (Verilator / VCS)`: Mode toggle (`Elab Check` vs `Simulation`), editable TB/Sim Top/Plusargs (e.g. `+DUMMY_MASK=20`), live progress bar, PASS/FAIL badge, and expandable compile/simulation log output.
    - **Bottom panel — Workspace Runs History**: Table of previous generation runs with status, dummy count, verification result, and quick inspect/re-verify actions.

---

## 8. What's Left to the Builder

- Exact CSS class naming and DOM structure within Sheets 01 & 02 (must match existing editorial paper + dark console theme).
- Exact byte-span edit implementation details using `pyslang` token/syntax range APIs (including helper utilities for non-ANSI headers and positional-to-named parameter rewriting).
- Exact directory naming convention for `run_id` timestamps and log truncation limits.
- Optional CLI entrypoint (`python3.8 -m rtl_engine.regression ...`) for headless CI regression of any project + `cases.json`.
