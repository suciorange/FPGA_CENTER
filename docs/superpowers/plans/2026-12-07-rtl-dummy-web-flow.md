# Generic Instance-Hierarchy RTL Keep/Dummy Engine & Web Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a generic, project-agnostic SystemVerilog instance-hierarchy Keep/Dummy transformation and verification engine powered by `pyslang` and Verilator 5.054, wired into FPGA Center's HTTP server and Web UI (Sheets 01 & 02) and verified end-to-end against `SOC1` and `SOC2` regression fixtures.

**Architecture:** A modular Python 3.8 package (`rtl_engine/`) handles `.f`/`.F` filelist expansion, `pyslang` elaboration, conflict/construct validation, standalone Dummy Wrapper & parameterized generate-dispatch code generation, bottom-up path-specialized AST rewriting into isolated workspaces, and post-generation `pyslang` + Verilator/VCS verification. A stateful service (`rtl_backend.py`) persists projects/runs and runs async verification jobs, exposed via `/api/rtl/*` in `server.py` and wired into `static/index.html` Sheets 01 & 02 without disturbing Sheet 03 (Resource Pool).

**Tech Stack:** Python 3.8 stdlib (`ThreadingHTTPServer`, `dataclasses`, `subprocess`, `threading`, `unittest`), `pyslang` (SystemVerilog frontend/elaborator), Verilator 5.054 + GCC 11.4.0 (`-std=c++20 -fcoroutines`), vanilla HTML/CSS/JS.

**Spec:** [2026-12-07-rtl-dummy-web-flow-design.md](file:///home/rvsilicon.cn/yang.su/fpga_center/docs/superpowers/specs/2026-12-07-rtl-dummy-web-flow-design.md)

## Global Constraints

- Python runtime is `/usr/bin/python3.8`; every module must start with `from __future__ import annotations` and avoid Python 3.10+ runtime syntax (`X | Y` outside annotations, `match/case`, `str.removeprefix`). Zero pip dependencies beyond `pyslang`.
- Zero project-specific hardcoding: `rtl_engine/`, `rtl_backend.py`, `server.py`, and `static/index.html` must never reference `SOC1`, `SOC2`, `soc1_top`, `soc2_top`, `sig_*`, `uart_port`, `dma_chan`, or `DUMMY_MASK`.
- Source RTL directories (`project_root`) are strictly read-only; all generated RTL, filelists, manifests, and simulation builds live under isolated per-run workspace directories (`data/workspaces/<project_id>/<run_id>/`).
- Existing `fpga_backend.py`, `server.py` (`create_server` signature & `/api/devices`, `/api/images`, `/api/jobs`, `/api/logs`), Sheet 03–06 UI, and all 13 tests in `tests/test_fpga_backend.py` and `tests/test_server.py` must remain 100% passing.
- Verilator defaults to auto-discovering `/data/tools/VPS-2026.2/verilator/bin/verilator` (overridable via `VERILATOR_BIN`) and `/opt/gcc/11.4.0/bin` (overridable via `VERILATOR_CXX_DIR`), compiling `--binary --timing` with `-CFLAGS "-std=c++20 -fcoroutines" -Wno-TIMESCALEMOD -Wno-fatal`.
- Note: `/home/rvsilicon.cn/yang.su/fpga_center` is not a git repository; verification gates replace git commits at the end of each task.

## Review Focus

1. **Nested `-F` relative-path scoping & cyclic filelist includes:** `-F sub/a.F` resolves internal paths relative to `sub/` (unlike `-f` relative to `project_root`), and circular includes must fail fast with `FilelistError` instead of recursing forever. *(Pinned in Task 1)*
2. **Unsupported Phase A SV constructs:** SV `interface`/`modport`/`ref` ports, `SymbolKind.InstanceArray` (`mod u_arr[0:3]`), and macro-expanded instantiations on targeted paths must fail validation with structured `UNSUPPORTED_CONSTRUCT` diagnostics rather than emitting broken SV. *(Pinned in Task 3)*
3. **Multi-parent reuse & shared source files:** When parent `subsys` is instantiated twice (`u_sub0`, `u_sub1`) and only `u_sub0.u_leaf` is dummied, `u_sub0` receives a cloned `subsys__fpga_v1` while `u_sub1` keeps original `subsys`; sibling modules in a shared source file remain untouched. *(Pinned in Task 5)*
4. **Comma-separated multi-instance statements & positional parameter overrides in `generate for`:** Splitting `mod u0(...), u1(...);` when only `u1` is dummied, and converting positional `#(CH_ID, CH_STEP)` to named parameter bindings when injecting `.FPGA_SEL(...)` inside a generate loop. *(Pinned in Tasks 4 & 5)*
5. **Workspace file preview path traversal & source immutability:** `/api/rtl/runs/<run_id>/file?path=../../etc/passwd` must return `400`/`403`, and no API call may write into `project_root`. *(Pinned in Task 7)*

---

## File Structure

| File | Responsibility |
|---|---|
| `rtl_engine/__init__.py` | Public package exports |
| `rtl_engine/models.py` | Dataclasses & JSON serialization for filelists, hierarchy, validation, transform, and verification |
| `rtl_engine/filelist.py` | Recursive `.f`/`.F` parser, env/macro/incdir/lib resolver, and relocated `rtl.f` writer |
| `rtl_engine/analyzer.py` | `pyslang.Driver` elaborator, hierarchy tree extractor, AST syntax-span & module-definition indexer |
| `rtl_engine/validator.py` | Path existence, unsupported-construct detection, top protection, parent-child conflict & redundancy rules |
| `rtl_engine/dummy_gen.py` | Standalone Dummy Wrapper (`<mod>__fpga_dummy[_<hash>].sv`) & Parameterized Generate Dispatch Wrapper (`__fpga_sel_<mod>_<id>.sv`) codegen |
| `rtl_engine/transformer.py` | Bottom-up path specialization, parent cloning, AST byte-span rewriter, and isolated workspace materializer |
| `rtl_engine/verifier.py` | Post-gen `pyslang` structural self-check + pluggable `VerilatorBackend` / `VcsBackend` |
| `rtl_engine/regression.py` | Generic JSON case-suite runner & CLI entrypoint (`python3.8 -m rtl_engine.regression`) |
| `rtl_backend.py` | Persistent `RTLManager` (projects, runs, async verification jobs, safe workspace file reader) |
| `server.py` | Backward-compatible `create_server(..., rtl_manager=None)` + `/api/rtl/*` routes |
| `static/index.html` | Wire Sheet 01 (`RTL Projects`) and Sheet 02 (`Keep / Dummy & Verify`) while preserving Sheets 03–06 |
| `tests/test_rtl_engine.py` | Unit tests for Tasks 1–6 (synthetic temp RTL fixtures covering every edge case) |
| `tests/test_rtl_soc_regression.py` | End-to-end `SOC1` & `SOC2` `cases.json` Verilator regression tests (auto-skip if `/home/rvsilicon.cn/yang.su/soc_proj` absent) |
| `tests/test_rtl_api.py` | HTTP API integration tests for `/api/rtl/*` and path-traversal safety |

---

### Task 1: Core Data Models & Recursive `.f`/`.F` Filelist Parser/Writer

**Files:**
- Create: `rtl_engine/__init__.py`
- Create: `rtl_engine/models.py`
- Create: `rtl_engine/filelist.py`
- Test: `tests/test_rtl_engine.py`

**Interfaces:**
- Consumes: Python 3.8 stdlib only.
- Produces:
  - `rtl_engine.models`:
    - Exceptions: `RTLEngineError`, `FilelistError`, `AnalysisError`, `ValidationError`
    - Dataclasses (all with `.to_dict() -> dict[str, Any]`):
      - `FilelistPlan(project_root: str, filelist_path: str, incdirs: list[str], defines: list[tuple[str, str | None]], libdirs: list[str], libfiles: list[str], libext: list[str], source_files: list[str], passthrough_flags: list[str])`
      - `PortInfo(name: str, direction: str, type_str: str, width_bits: int, is_interface: bool = False, is_ref: bool = False)`
      - `ParamInfo(name: str, value: str, type_str: str)`
      - `GenFrame(block_name: str, genvar_name: str, index_value: int)`
      - `InstSyntaxRef(file_path: str, stmt_start: int, stmt_end: int, type_start: int, type_end: int, hier_index: int, hier_count: int, param_start: int | None, param_end: int | None, params_are_positional: bool, in_macro_expansion: bool)`
      - `InstanceNode(path: str, instance_name: str, module_name: str, parent_path: str | None, depth: int, is_leaf: bool, def_file: str, def_line: int, inst_file: str | None, inst_line: int | None, parameters: list[ParamInfo], ports: list[PortInfo], gen_frames: list[GenFrame], inst_ref: InstSyntaxRef | None, unsupported_reasons: list[str], children: list[InstanceNode])`
      - `ModuleDefInfo(name: str, file_path: str, byte_start: int, byte_end: int, header_start: int, header_end: int, name_start: int, name_end: int, is_ansi: bool, leading_directives: list[str], shared_file: bool, sibling_modules: list[str], parameters: list[ParamInfo], ports: list[PortInfo])`
      - `DesignAnalysis(top_module: str, filelist: FilelistPlan, root: InstanceNode, instances_by_path: dict[str, InstanceNode], module_defs: dict[str, ModuleDefInfo], diagnostics: list[dict[str, Any]])`
      - `TieOffRule(port_pattern: str, value: str, instance_pattern: str = "*")`
      - `TransformConfig(dummy: list[str], keep: list[str] = ..., conflict_policy: str = "reject", tie_off_rules: list[TieOffRule] = ...)`
      - `ValidationIssue(code: str, message: str, paths: list[str], severity: str)`
      - `ValidationResult(valid: bool, errors: list[ValidationIssue], warnings: list[ValidationIssue], effective_dummy: list[str], explicit_keep: list[str])`
      - `TransformResult(run_id: str, workspace_dir: str, rtl_f: str, manifest_path: str, top_module: str, generated_files: list[str], instance_mapping: dict[str, dict[str, str]], validation: ValidationResult, post_check: dict[str, Any])`
      - `VerifyResult(mode: str, simulator: str, passed: bool, compile_ok: bool, sim_ok: bool | None, exit_code: int, duration_s: float, summary: str, compile_log: str, sim_log: str, command: list[str])`
  - `rtl_engine.filelist`:
    - `parse_filelist(filelist_path: Path | str, project_root: Path | str, env: dict[str, str] | None = None) -> FilelistPlan`
    - `write_relocated_filelist(out_path: Path, plan: FilelistPlan, extra_before_top: list[Path] | None = None, file_replacements: dict[str, str] | None = None) -> Path`

- [ ] **Step 1: Write failing unit tests in `tests/test_rtl_engine.py` for filelist parsing, `-f` vs `-F`, env expansion, comments, cycle rejection, and relocated writer**

```python
class TestFilelistParser(unittest.TestCase):
    def test_parses_options_comments_env_and_nested_f_vs_F(self):
        # Create temp tree: root/top.f (-f sub/rel_f.f, -F sub/rel_F.F, +incdir+inc1+inc2,
        # +define+FOO +define+W=8, -y libdir, +libext+.v+.sv, $MY_RTL/pkg.sv, // and # comments)
        # Assert -f resolves relative to project_root; -F resolves relative to sub/
        # Assert canonical absolute paths, preserved source order, deduplication
        ...

    def test_rejects_circular_filelist_include(self):
        # a.f -> -f b.f -> -f a.f raises FilelistError mentioning cycle
        ...

    def test_write_relocated_filelist_preserves_order_and_substitutes_files(self):
        # Assert packages stay first, extra_before_top inserted before last/replaced top file,
        # all emitted paths are absolute
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestFilelistParser -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rtl_engine'`

- [ ] **Step 3: Implement `rtl_engine/__init__.py`, `rtl_engine/models.py`, and `rtl_engine/filelist.py`**

Key implementation details:
- `parse_filelist` uses `shlex.split` per line after stripping `//`, `#`, and `/* ... */` comments; expands `$VAR` and `${VAR}` using `os.environ` overlaid with `env`; tracks an active inclusion stack of resolved paths to raise `FilelistError` on cycles.
- `+incdir+a+b` splits on `+` after `+incdir+`; `+libext+.v+.sv` splits on `+` after `+libext+`; `+define+A=1` splits on first `=`.
- `write_relocated_filelist` emits `+incdir+`, `+define+`, `+libext+`, `-y`, `-v`, then `source_files` applying `file_replacements` (mapping canonical original path → replacement path), inserting `extra_before_top` immediately before the final/top source file so package declarations always precede generated modules and generated modules precede top.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestFilelistParser -v`
Expected: PASS (3 tests)

---

### Task 2: `pyslang` Elaboration & Hierarchy/Module Analyzer

**Files:**
- Create: `rtl_engine/analyzer.py`
- Modify: `tests/test_rtl_engine.py`

**Interfaces:**
- Consumes: `rtl_engine.models.*`, `rtl_engine.filelist.parse_filelist`
- Produces:
  - `rtl_engine.analyzer.analyze_project(project_root: Path | str, filelist_path: Path | str, top_module: str | None = None, env: dict[str, str] | None = None) -> DesignAnalysis`
  - `rtl_engine.analyzer.analyze_plan(plan: FilelistPlan, top_module: str | None = None) -> DesignAnalysis`

- [ ] **Step 1: Write failing tests in `tests/test_rtl_engine.py` (`TestAnalyzer`)**

Test cases using small temporary synthetic SV projects:
- `test_elaborates_hierarchy_params_generate_ifdef_package_and_shared_file`: verifies `package`, `` `include ``, `` `ifdef `` (active vs inactive branch excluded), repeated parameterized instances, `generate for` (`gen_ch[0].u_x`, `gen_ch[1].u_x` with `GenFrame(block_name="gen_ch", genvar_name="i", index_value=0/1)`), and `shared_file=True` when two modules live in one `.sv` file.
- `test_auto_detects_single_top_and_errors_on_ambiguous_or_missing_top`: verifies `top_module=None` succeeds for single top and raises `AnalysisError` listing candidates when multiple unrelated top modules exist.
- `test_flags_unsupported_constructs_interface_instance_array_and_macro_inst`: verifies `InstanceNode.unsupported_reasons` records `"INTERFACE_PORT"`, `"INSTANCE_ARRAY"`, and `"MACRO_INSTANTIATION"` accurately.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestAnalyzer -v`
Expected: FAIL with `ModuleNotFoundError` / `ImportError`

- [ ] **Step 3: Implement `rtl_engine/analyzer.py`**

Key implementation details:
- Build `pyslang.Driver` argv list from `FilelistPlan` (`-I <incdir>`, `-D <NAME>[=<VAL>]`, `-y <dir>`, `-v <file>`, `--libext <ext>`, `<source_files>`, plus `--top <top>` when supplied), call `drv.addStandardArgs()`, `drv.parseCommandLine(...)`, `drv.processOptions()`, `drv.parseAllSources()`, `comp = drv.createCompilation()`.
- Inspect `comp.getAllDiagnostics()`: collect all diagnostics; if any has `severity >= DiagnosticSeverity.Error`, raise `AnalysisError` with formatted file/line/message.
- Walk `comp.getRoot().topInstances`:
  - `SymbolKind.Instance`: record `InstanceNode`, port list (`SymbolKind.Port`, `SymbolKind.InterfacePort` → `is_interface=True`, `ArgumentDirection.Ref` → `is_ref=True`), parameters (`SymbolKind.Parameter`), and `InstSyntaxRef` computed from `sym.syntax` (`HierarchicalInstanceSyntax`) and `sym.syntax.parent` (`HierarchyInstantiationSyntax`):
    - Use `sourceManager.isMacroLoc(loc)` to detect macro-expanded instantiations (`in_macro_expansion=True`, adding `"MACRO_INSTANTIATION"` to `unsupported_reasons`).
    - When not macro-expanded, record exact file offsets (`sourceRange.start.offset`, `sourceRange.end.offset`) for the enclosing statement, the `type` token (`parent.type`), the parameter assignment list (`parent.parameters`), whether parameter assignments are positional (`OrderedParamAssignmentSyntax`), and the index/count inside `parent.instances` (for comma-separated multi-instance splitting).
  - `SymbolKind.GenerateBlockArray`: extract `genvar_name = sym.syntax.identifier.valueText.strip()`, iterate `sym.entries`, push `GenFrame(sym.name, genvar_name, int(entry.arrayIndex))` and recurse.
  - `SymbolKind.GenerateBlock`: skip if `sym.isUninstantiated`; otherwise extend path with `.sym.name` (when non-empty) and recurse.
  - `SymbolKind.InstanceArray`: recurse into elements and mark each child `InstanceNode` with `"INSTANCE_ARRAY"` in `unsupported_reasons`.
- Index `ModuleDefInfo` for every elaborated module body (`sym.body.syntax` = `ModuleDeclarationSyntax`): file path, full byte span, header byte span, module-name token byte span, ANSI vs non-ANSI check (whether header ports are `AnsiPortListSyntax`), leading file-scope `` `include `` / `` `timescale `` / `import` lines above first module, and `shared_file`/`sibling_modules` by grouping definitions per file path.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestAnalyzer -v`
Expected: PASS (3 tests)

---

### Task 3: Keep/Dummy Configuration & Conflict/Construct Validator

**Files:**
- Create: `rtl_engine/validator.py`
- Modify: `tests/test_rtl_engine.py`

**Interfaces:**
- Consumes: `rtl_engine.models.DesignAnalysis`, `TransformConfig`, `ValidationIssue`, `ValidationResult`
- Produces:
  - `rtl_engine.validator.validate_config(analysis: DesignAnalysis, config: TransformConfig) -> ValidationResult`

- [ ] **Step 1: Write failing tests in `tests/test_rtl_engine.py` (`TestValidator`)**

Test cases:
- `test_accepts_valid_leaf_and_keep_parent_dummy_child`: `keep=["top.u_sub"]`, `dummy=["top.u_sub.u_b"]` → `valid=True`, `effective_dummy=["top.u_sub.u_b"]`.
- `test_rejects_unknown_path_top_dummy_and_direct_conflict`: checks error codes `UNKNOWN_PATH`, `TOP_CANNOT_BE_DUMMY`, `DIRECT_CONFLICT`.
- `test_rejects_parent_dummy_with_child_keep_conflict`: `dummy=["top.u_sub"]`, `keep=["top.u_sub.u_a"]` → `valid=False`, error code `PARENT_CHILD_CONFLICT` with `paths=["top.u_sub", "top.u_sub.u_a"]`.
- `test_normalizes_redundant_descendant_dummy_with_warning`: `dummy=["top.u_sub", "top.u_sub.u_a"]` → `valid=True`, `effective_dummy=["top.u_sub"]`, warning code `REDUNDANT_DUMMY`.
- `test_rejects_unsupported_constructs_on_targeted_paths_and_ancestors`: targeting an `INTERFACE_PORT`, `INSTANCE_ARRAY`, or `MACRO_INSTANTIATION` instance returns `valid=False` with `UNSUPPORTED_CONSTRUCT`, while untouched instances elsewhere in the design do not block unrelated dummy targets.
- `test_rejects_invalid_tie_off_regex`: malformed `port_pattern` or `instance_pattern` regex returns `INVALID_TIE_OFF_RULE`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestValidator -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `rtl_engine/validator.py`**

Implement `validate_config(analysis, config)` evaluating rules in the exact order specified in Spec Section 6.3:
1. Validate `conflict_policy == "reject"` and compile `tie_off_rules` regex/glob patterns.
2. Check path existence (`UNKNOWN_PATH`).
3. Check top protection (`TOP_CANNOT_BE_DUMMY`).
4. Check direct overlap (`DIRECT_CONFLICT`) and parent-child conflict (`A in dummy` & strict descendant `D in keep` → `PARENT_CHILD_CONFLICT`).
5. Normalize redundant descendant dummies (`REDUNDANT_DUMMY` warning), yielding `effective_dummy`.
6. Walk every node in `effective_dummy` and its ancestors up to top: if a targeted dummy node has `INTERFACE_PORT` or `REF_PORT`, or if any rewritten node/instantiation along the path has `INSTANCE_ARRAY` or `MACRO_INSTANTIATION`, emit `UNSUPPORTED_CONSTRUCT`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestValidator -v`
Expected: PASS (6 tests)

---

### Task 4: Standalone Dummy Wrapper & Parameterized Generate Dispatch Wrapper Generator

**Files:**
- Create: `rtl_engine/dummy_gen.py`
- Modify: `tests/test_rtl_engine.py`

**Interfaces:**
- Consumes: `rtl_engine.models.ModuleDefInfo`, `PortInfo`, `ParamInfo`, `TieOffRule`
- Produces:
  - `rtl_engine.dummy_gen.resolve_port_tie_offs(instance_path: str, ports: list[PortInfo], rules: list[TieOffRule]) -> dict[str, str]`
  - `rtl_engine.dummy_gen.compute_tie_off_fingerprint(tie_offs: dict[str, str]) -> str`
  - `rtl_engine.dummy_gen.dummy_module_name(module_name: str, tie_offs: dict[str, str], is_default_tie: bool) -> str`
  - `rtl_engine.dummy_gen.generate_dummy_module(mod_def: ModuleDefInfo, new_module_name: str, tie_offs: dict[str, str]) -> str`
  - `rtl_engine.dummy_gen.generate_dispatch_wrapper(mod_def: ModuleDefInfo, wrapper_name: str, variant_modules: list[str]) -> str`

- [ ] **Step 1: Write failing tests in `tests/test_rtl_engine.py` (`TestDummyGen`)**

Test cases:
- `test_default_and_scoped_tie_off_rules`: verifies default `Out -> "'0"`, `InOut -> "'z"`, global regex `PREADY -> 1'b1`, and `instance_pattern` override (`*u_xspi*` sets `PREADY -> 1'b0` while `*u_apb*` keeps `1'b1`), producing distinct fingerprints and module names (`apb_slave__fpga_dummy` vs `apb_slave__fpga_dummy_<8hex>`).
- `test_generates_ansi_dummy_preserving_params_includes_and_tie_guard`: verifies `#(parameter ...)` and ANSI port header are preserved verbatim from source, leading `` `include `` directives are copied, tie-offs are wrapped in `` `ifndef FPGA_CENTER_NO_DUMMY_TIE `` ... `` `endif ``, and no `always`/sub-instances exist.
- `test_generates_non_ansi_dummy_from_resolved_ports`: verifies Verilog-1995 non-ANSI module produces valid ANSI dummy module that parses cleanly with `pyslang`.
- `test_generates_dispatch_wrapper_selecting_keep_and_dummy_variants`: verifies `__fpga_sel_<mod>_<id>` prepends `parameter int FPGA_SEL = 0`, preserves all original parameters/ports, emits `generate if (FPGA_SEL == 0) ... else if (FPGA_SEL == 1) ...` forwarding all `#(.P(P))` and `.port(port)` connections, and parses/elaborates cleanly in `pyslang`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestDummyGen -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `rtl_engine/dummy_gen.py`**

Key implementation details:
- `instance_pattern` matches via `fnmatch.fnmatchcase(instance_path, pattern)` (and if pattern starts with `re:`, regex match); `port_pattern` uses `re.search`. First matching rule wins.
- For ANSI modules, slice original `ModuleHeaderSyntax` text (`header_start:header_end`) from `mod_def.file_path` and replace only the module name span (`name_start:name_end`) with `new_module_name` (or inject `parameter int FPGA_SEL = 0` at the start of `#(...)` for dispatch wrappers).
- For non-ANSI modules, emit synthesized ANSI `#(parameter ...)` and `(<dir> <type> <name>, ...)` from `mod_def.parameters` and `mod_def.ports`.
- Emit `assign <port> = <val>;` inside `` `ifndef FPGA_CENTER_NO_DUMMY_TIE `` for all `Out` and `InOut` ports.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestDummyGen -v`
Expected: PASS (4 tests)

---

### Task 5: Bottom-Up Path-Specialized AST Transformer & Isolated Workspace Materializer

**Files:**
- Create: `rtl_engine/transformer.py`
- Modify: `tests/test_rtl_engine.py`

**Interfaces:**
- Consumes: `rtl_engine.models.*`, `rtl_engine.filelist.write_relocated_filelist`, `rtl_engine.validator.validate_config`, `rtl_engine.dummy_gen.*`
- Produces:
  - `rtl_engine.transformer.transform_design(analysis: DesignAnalysis, config: TransformConfig, workspace_dir: Path | str, run_id: str | None = None) -> TransformResult`
    *(Note: `post_check` in `TransformResult` is populated with `{}` by default or via optional `post_checker` callback wired in Task 6, keeping Task 5 independently testable.)*

- [ ] **Step 1: Write failing tests in `tests/test_rtl_engine.py` (`TestTransformer`)**

Test cases (each re-elaborating the generated `rtl.f` with `pyslang` to prove valid SV and exact hierarchy!):
- `test_repeated_instance_and_shared_source_file_isolation`: dummying `top.u_periph.u_uart1` leaves `u_uart0` and `u_usb` (same file) untouched; original source directory mtimes/contents are byte-identical before and after.
- `test_generate_for_partial_dummy_uses_dispatch_wrapper_and_preserves_paths`: dummying only `top.u_comp.gen_dma[1].u_chan` creates dispatch wrapper with `.FPGA_SEL((i == 1) ? 1 : 0)`, preserves `gen_dma[0].u_chan` (kept `dma_chan`) and `gen_dma[1].u_chan` (dummy via wrapper), and handles positional `#(CH_ID, CH_STEP)` by converting to named overrides cleanly.
- `test_multi_parent_cloning_isolates_sibling_subsystems`: `top` instantiates `subsys u_s0` and `subsys u_s1`; dummying only `top.u_s0.u_leaf` clones `subsys` into `subsys__fpga_v1` for `u_s0` while `u_s1` remains original `subsys` with untouched `u_leaf`.
- `test_comma_separated_multi_instance_split`: `leaf u0(.a(a0), .y(y0)), u1(.a(a1), .y(y1));` with only `u1` dummied splits into two clean statements (`leaf u0(...);` and `leaf__fpga_dummy u1(...);`).
- `test_top_module_in_shared_file_preserves_sibling_module`: when `top` and helper `aux` share one `.sv` file, rewriting `top` keeps `aux` intact in the copied file.
- `test_validation_failure_raises_validation_error_without_creating_workspace`: conflicting config raises `ValidationError` and leaves no workspace artifacts.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestTransformer -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `rtl_engine/transformer.py`**

Key algorithm:
1. Run `validate_config(analysis, config)`; raise `ValidationError` if not `valid`.
2. Bottom-up pass (`_resolve_node(node)`):
   - If `node.path` in `effective_dummy`: resolve tie-offs, register dummy module in `dummy_specs[(mod, fp)]`, return `dummy_mod_name`.
   - Else recurse on children. Group children by `inst_ref` statement span (`stmt_start, stmt_end`):
     - If no child changed, return original `node.module_name`.
     - Build canonical `variant_key` from `(node.module_name, child_rewrite_plan)`.
     - If `node.path == analysis.top_module`: keep `target_mod = node.module_name` (mark top file modified).
     - Else assign/reuse deterministic clone name `f"{node.module_name}__fpga_v{n}"` keyed by `variant_key`.
3. For each statement group inside a rewritten module:
   - **Direct non-loop**:
     - If `hier_count == 1` and child changed: replace `type_start:type_end` with `target_mod` and prepend `// [FPGA Center] ...`.
     - If `hier_count > 1` (comma-separated) and any child changed: reconstruct one statement per instance using each `HierarchicalInstanceSyntax`'s source slice and original `#(...)` parameter slice, substituting module type only for changed instances.
   - **Inside `generate for` loop(s)**:
     - Collect distinct target modules across all elaborated iterations of that syntax site.
     - If all iterations map to one module `T`: rewrite type token to `T`.
     - If iterations map to multiple modules `[T0, T1, ...]`: register dispatch wrapper `__fpga_sel_<orig>_<n>`, build constant SV ternary selector expression over each `GenFrame` (`((i == 1) && (j == 0)) ? 1 : ... : 0`), replace module type with wrapper name, and inject `.FPGA_SEL(<expr>)` into `#(...)` (converting positional params to named `.P(arg)` using `child_mod_def.parameters` order when `params_are_positional=True`).
4. Materialize `workspace_dir`: write `rtl_gen/dummy/*.sv`, `rtl_gen/wrappers/*.sv`, `rtl_gen/modified/*.sv`, write relocated `rtl.f` via `write_relocated_filelist`, and write `manifest.json`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestTransformer -v`
Expected: PASS (6 tests)

---

### Task 6: Post-Gen Structural Verifier, Pluggable Verilator/VCS Runner & SOC1/SOC2 Full Regression

**Files:**
- Create: `rtl_engine/verifier.py`
- Create: `rtl_engine/regression.py`
- Modify: `rtl_engine/transformer.py` (hook optional automatic `run_post_check` into `transform_design`)
- Modify: `rtl_engine/__init__.py`
- Modify: `tests/test_rtl_engine.py`
- Create: `tests/test_rtl_soc_regression.py`

**Interfaces:**
- Consumes: `rtl_engine.models.*`, `rtl_engine.analyzer.analyze_plan`, `rtl_engine.filelist.parse_filelist`, `rtl_engine.transformer.transform_design`
- Produces:
  - `rtl_engine.verifier.detect_tools() -> dict[str, Any]` (reports `pyslang`, `verilator`, `cxx`, `vcs` availability and paths/versions)
  - `rtl_engine.verifier.verify_structural(original: DesignAnalysis, result: TransformResult) -> dict[str, Any]` (re-elaborates generated `rtl.f` via `pyslang`, verifies zero errors, top port contract identical, every `effective_dummy` bound to dummy/dispatch-dummy, every kept leaf retains original module & resolved parameter values)
  - `rtl_engine.verifier.SimulatorBackend` protocol + `VerilatorBackend` + `VcsBackend`
  - `rtl_engine.verifier.verify_workspace(rtl_f: Path | str, top_module: str, mode: str = "elab", simulator: str = "verilator", sim_tb_files: list[str] | None = None, sim_top: str | None = None, plusargs: list[str] | None = None, work_dir: Path | None = None, timeout_s: int = 120) -> VerifyResult`
  - `rtl_engine.regression.run_case_suite(project_root: Path | str, filelist: str, cases_json: Path | str, out_root: Path | str, sim_tb_files: list[str] | None = None, sim_top: str | None = None, top_module: str | None = None, simulator: str = "verilator", plusarg_template: str | None = None) -> list[dict[str, Any]]`

- [ ] **Step 1: Write failing tests in `tests/test_rtl_engine.py` (`TestVerifier`) and `tests/test_rtl_soc_regression.py`**

`TestVerifier` (synthetic unit tests):
- `test_detect_tools_finds_pyslang_and_verilator_and_cxx`
- `test_verify_structural_confirms_top_ports_and_kept_params`
- `test_verilator_elab_and_sim_pass_and_detect_failure`

`tests/test_rtl_soc_regression.py` (integration tests, `@unittest.skipUnless(SOC_PROJ_ROOT.is_dir(), ...)`):
- `test_soc1_all_cases_via_verilator`: runs all 4 cases in `/home/rvsilicon.cn/yang.su/soc_proj/SOC1/expected/cases.json` (`baseline`, `uart_only`, `ddr_and_spi`, `all_leaves`) with `+DUMMY_MASK=<mask>` and asserts `passed=True` + `"PASS: soc1_top signatures and kept behaviors"` in `sim_log` + negative control (running unmodified baseline with `+DUMMY_MASK=4` fails!).
- `test_soc2_all_cases_and_parent_child_conflict_via_verilator`: runs all 8 simulation cases in `/home/rvsilicon.cn/yang.su/soc_proj/SOC2/expected/cases.json` (`baseline`, `uart1_only`, `uart0_only`, `dma1_only`, `dma0_and_uart1`, `usb_only_same_source_file`, `pcs_only`, `all_leaves`) with `+DUMMY_MASK=<mask>` asserting `passed=True`, AND verifies `parent_child_conflict` is rejected with `PARENT_CHILD_CONFLICT`, AND verifies `SOC1`/`SOC2` directories contain zero newly created/modified files.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3.8 -m unittest tests.test_rtl_engine.TestVerifier tests.test_rtl_soc_regression -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rtl_engine.verifier'`

- [ ] **Step 3: Implement `rtl_engine/verifier.py`, `rtl_engine/regression.py`, and wire `verify_structural` into `transform_design`**

Key implementation details:
- `VerilatorBackend`:
  - Resolves `verilator` binary from `os.environ.get("VERILATOR_BIN")`, `/data/tools/VPS-2026.2/verilator/bin/verilator`, or `shutil.which("verilator")`.
  - Resolves GCC 11+ dir from `os.environ.get("VERILATOR_CXX_DIR")`, `/opt/gcc/11.4.0/bin`, or `PATH`, prepending `<dir>` to `PATH` and `<dir>/../lib64` to `LD_LIBRARY_PATH` in subprocess env.
  - `mode == "elab"`: runs `verilator --lint-only -Wno-TIMESCALEMOD -Wno-fatal -f <rtl_f> --top-module <top_module>`.
  - `mode == "sim"`: builds into `<work_dir>/sim_build/` with `verilator --binary --timing -CFLAGS "-std=c++20 -fcoroutines" -Wno-TIMESCALEMOD -Wno-fatal -f <rtl_f> <sim_tb_files...> --top-module <sim_top> --Mdir <sim_build> -o <sim_build>/simv`, then runs `<sim_build>/simv <plusargs...>`.
  - Captures compile and sim logs to files (`compile.log`, `sim.log`) inside `<work_dir>/sim_build/` and returns full `VerifyResult`.
- `VcsBackend`: implements identical `SimulatorBackend` interface invoking `vcs -full64 -sverilog -timescale=1ns/1ps -f <rtl_f> <tb...> -top <sim_top>` when `vcs` is available.
- `regression.py`: completely generic — accepts any JSON array of `{name, dummy, keep?, mask?, plusargs?, expected?}`; if `plusarg_template` (e.g. `"+DUMMY_MASK={mask_hex}"`) is passed by the caller/test, formats case plusargs without hardcoding any fixture-specific plusarg names inside `rtl_engine/`.

- [ ] **Step 4: Run unit tests AND full SOC1 + SOC2 Verilator regression tests**

Run: `python3.8 -m unittest tests.test_rtl_engine tests.test_rtl_soc_regression -v`
Expected: ALL PASS (every SOC1 case, every SOC2 case including `dma1_only`, `dma0_and_uart1`, `uart1_only`, `usb_only_same_source_file`, `all_leaves`, and `parent_child_conflict` rejection!)

---

### Task 7: Stateful RTL Backend Service & HTTP REST API Integration

**Files:**
- Create: `rtl_backend.py`
- Modify: `server.py`
- Create: `tests/test_rtl_api.py`

**Interfaces:**
- Consumes: `rtl_engine.*`, `fpga_backend.BackendError`, `BadRequestError`, `NotFoundError`, `ConflictError`, `StateStore` (or matching atomic JSON store)
- Produces:
  - `rtl_backend.RTLManager(state_path: Path | None = None, workspaces_dir: Path | None = None, log_sink=None)`:
    - `get_tools() -> dict[str, Any]`
    - `list_projects() -> list[dict[str, Any]]`
    - `register_project(payload: dict[str, Any]) -> dict[str, Any]`
    - `delete_project(project_id: str) -> dict[str, Any]`
    - `rescan_project(project_id: str) -> dict[str, Any]`
    - `get_hierarchy(project_id: str) -> dict[str, Any]`
    - `validate_project_config(project_id: str, payload: dict[str, Any]) -> dict[str, Any]`
    - `generate_workspace(project_id: str, payload: dict[str, Any]) -> dict[str, Any]`
    - `list_runs(project_id: str | None = None) -> list[dict[str, Any]]`
    - `get_run(run_id: str) -> dict[str, Any]`
    - `read_run_file(run_id: str, rel_path: str) -> dict[str, Any]`
    - `start_verify(run_id: str, payload: dict[str, Any]) -> dict[str, Any]`
    - `get_job(job_id: str) -> dict[str, Any] | None`
  - `server.create_server(host: str, port: int, manager: FPGAManager | None = None, static_dir: Path | None = None, rtl_manager: RTLManager | None = None) -> _FPGAServer`
  - All 13 `/api/rtl/*` routes listed in Spec Section 7.2.

- [ ] **Step 1: Write failing tests in `tests/test_rtl_api.py`**

Test cases (using real HTTP calls via `create_server("127.0.0.1", 0, ...)` against temporary synthetic RTL project):
- `test_tools_and_project_register_rescan_hierarchy_delete_lifecycle`
- `test_validate_conflict_returns_errors_and_generate_rejects_conflict_with_400`
- `test_generate_read_file_and_async_verify_elab_and_sim_lifecycle`
- `test_read_run_file_blocks_path_traversal_with_400` (`../../etc/passwd`, absolute path `/etc/passwd`)
- `test_existing_resource_pool_endpoints_remain_intact`

- [ ] **Step 2: Run test to verify it fails**

Run: `python3.8 -m unittest tests.test_rtl_api -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'rtl_backend'`

- [ ] **Step 3: Implement `rtl_backend.py` and wire `/api/rtl/*` routes in `server.py`**

Key implementation details:
- Persist state in `data/rtl_state.json` using atomic write (`.tmp` → `replace`) and `threading.RLock`.
- Validate `project_id` and `run_id` strictly against `^[A-Za-z0-9_-]+$`.
- In `read_run_file`, resolve `(run_dir / rel_path).resolve()` and enforce `resolved.parent` / `str(resolved).startswith(str(run_dir.resolve()) + os.sep)` (Python 3.8 compatible — note `Path.is_relative_to` was added in Python 3.9, so use `os.path.commonpath([str(run_dir.resolve()), str(resolved)]) == str(run_dir.resolve())`! Also check `server.py:119` — wait: check if `server.py` already used `is_relative_to` and keep `server.py` Python 3.8 safe!).
- Support `do_DELETE` in `FPGAHandler` for `DELETE /api/rtl/projects/<id>`.
- In `start_verify`, launch background daemon thread updating job progress stages (`queued` → `compiling` → `simulating` → `completed`/`failed`), persisting the final `VerifyResult` onto the run record in `data/rtl_state.json`.

- [ ] **Step 4: Run all backend & server tests (new + existing)**

Run: `python3.8 -m unittest tests.test_fpga_backend tests.test_server tests.test_rtl_api -v`
Expected: ALL PASS (existing 13 tests + all new `/api/rtl/*` tests)

---

### Task 8: Web UI Integration (Sheets 01 & 02 in `static/index.html`) & Live End-to-End Verification

**Files:**
- Modify: `static/index.html`
- Modify: `tests/test_rtl_api.py` (add smoke assertions verifying HTML contains Sheet 01/02 UI anchors and zero hardcoded SOC1/SOC2 names)

**Interfaces:**
- Consumes: All `/api/rtl/*` endpoints from Task 7 + existing Sheet 03–06 endpoints.
- Produces: Complete interactive Web UI for:
  - **Sheet 01 (`RTL Projects`)**: Tool health bar (`pyslang`, `Verilator`, `VCS`), project registration form (`name`, `project_root`, `filelist`, optional `top_module`, optional `sim_tb_files`, optional `sim_top`), registered projects table with module/instance/leaf counts and **Inspect Hierarchy / Rescan / Remove** actions.
  - **Sheet 02 (`Keep / Dummy & Verify`)**:
    - Project selector dropdown & quick jump from Sheet 01.
    - Interactive searchable, collapsible **Instance Hierarchy Tree** displaying instance path, module name, resolved parameter chips, port count, source file, and 3-state selector (**Default (Keep)** · **Keep** · **Dummy**) + live inline conflict highlighting.
    - Right dark instrument console:
      - `01 · Selection & Conflict Check`: live Kept/Dummy counts, `VALID` / `CONFLICT` badge, error/warning messages, optional Tie-off Rules editor (`port_pattern`, `value`, `instance_pattern` default `*`).
      - `02 · Generate Workspace`: button → calls `POST /api/rtl/projects/<id>/generate`, displays isolated workspace path, `pyslang` post-check status badge, and clickable generated file viewer modal/drawer (`rtl.f`, `manifest.json`, `rtl_gen/...`).
      - `03 · Verify (Verilator / VCS)`: mode selector (`Elab Check` / `Simulation`), editable `sim_tb_files`, `sim_top`, `plusargs`, **Run Verification** button, live progress bar, PASS/FAIL badge, and compile/simulation log viewer.
    - Bottom **Generated Runs** history panel allowing switching/re-inspecting any previous run.

- [ ] **Step 1: Write failing UI smoke test in `tests/test_rtl_api.py`**

Verify `GET /` serves the real `static/index.html` containing Sheet 01 (`RTL Projects`) and Sheet 02 (`Keep / Dummy & Verify`) controls, existing Sheet 03 Resource Pool anchors, valid inline JS syntax check (`node --check` if available or JS structural assertions), and zero hardcoded `soc1_top` / `soc2_top` strings.

- [ ] **Step 2: Implement Sheet 01 & Sheet 02 markup, styles, and JS controllers in `static/index.html`**

Match existing editorial warm-paper + dark console CSS variables (`--paper`, `--card`, `--ink`, `--signal`, `--deck`, `--mono`), keep Sheet 03 (`dashboard`), Sheet 04 (`repository`), Sheet 05 (`activity`), Sheet 06 (`settings`) completely intact, and gracefully handle disconnected/offline hardware bridge on Sheet 03 so Sheets 01 & 02 work completely independently of `fpga-118`.

- [ ] **Step 3: Run full automated test suite (all unit + API + SOC1/SOC2 regression tests)**

Run: `python3.8 -m unittest discover -s tests -v`
Expected: ALL PASS with zero failures or errors.

- [ ] **Step 4: Live end-to-end verification against running `server.py` with `SOC1` & `SOC2`**

Start `server.py` transiently on a local port using `python3.8`, exercise real HTTP flow registering `SOC1` and `SOC2`, fetching hierarchies, testing `parent_child_conflict` rejection, generating `uart1_only` / `dma1_only` / `dma0_and_uart1` workspaces, triggering live Verilator simulation via `/api/rtl/runs/<id>/verify`, confirming `PASS` via `/api/rtl/jobs/<id>`, and verifying `SOC1`/`SOC2` source trees remain completely unmodified.
