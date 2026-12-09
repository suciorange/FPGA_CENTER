# FPGA Control Center RTL 处理架构

审查日期 2026-12-09（Asia/Shanghai）。本文件以工作区当前实现为准。线上入口的只读 HTTP 检查确认首页与本地 `static/index.html` 的 SHA-256 一致，`GET /api/rtl/projects` 返回 SOC2、a9soc 和 a9soc_fpga。SOC1 和 SOC2 验证夹具位于同级目录 `../soc_proj/`。

## 端到端数据流

```mermaid
flowchart LR
    A["项目目录、入口 .f/.F、顶层、扫描选项"] --> B["FilelistPlan<br/>绝对路径、宏、库"]
    B --> C["pyslang Driver<br/>预处理、解析、elaboration"]
    C --> D["DesignAnalysis<br/>实例树、模块定义、源码范围"]
    D --> E["Keep / Dummy 与 tie-off 验证"]
    E --> F["从叶向根特化<br/>Dummy、父模块克隆、generate 分派"]
    F --> G["Run 工作区<br/>rtl.f、rtl_gen、manifest、RDC、XDC"]
    G --> H["pyslang 结构检查"]
    G --> I["可选 Verilator 或 VCS<br/>elab 或 TB 仿真"]
    G --> J["VPS 准备<br/>PHD、RDC、XDC、Tcl"]
    J --> K["RedAnalyze / RedComp<br/>前端、分区、wrap"]
    K --> L["Vivado SPnR"]
    L --> M["PDI、CFG、报告<br/>package / collect"]
    M --> N["手动归档和 Image Repository"]
```

### Web、状态与接口

| 操作 | 页面、HTTP 与后端入口 | 状态和输出 |
| --- | --- | --- |
| 注册和 rescan | [static/index.html:2096](/home/rvsilicon.cn/yang.su/fpga_center/static/index.html:2096)，[server.py:288](/home/rvsilicon.cn/yang.su/fpga_center/server.py:288)，`POST /api/rtl/projects` 和 `/projects/<id>/rescan`。[`RTLManager.register_project`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:303) 和 [`rescan_project`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:387) | 项目元数据和扫描选项写入 `data/rtl_state.json`。以项目 ID 缓存内存分析。 |
| 实例树、选择与验证 | `GET /api/rtl/projects/<id>/hierarchy`，[server.py:145](/home/rvsilicon.cn/yang.su/fpga_center/server.py:145)。前端 [`currentRtlConfig`](/home/rvsilicon.cn/yang.su/fpga_center/static/index.html:1804) 提交路径数组和规则。`POST /projects/<id>/validate` 调用 [`validate_project_config`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:708) | `DesignAnalysis.to_dict()` 给 UI 提供根树、模块和警告。验证结果包含 `effective_dummy`、显式 Keep、错误与警告。 |
| 生成工作区 | `POST /projects/<id>/generate`，[server.py:312](/home/rvsilicon.cn/yang.su/fpga_center/server.py:312)，[`RTLManager.generate_workspace`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:718) | 输出到 `data/workspaces/<project-id>/<run-id>/`。API 返回 201，Run 记录中包含 `post_check`、文件预览和验证/产物状态。 |
| 预览与约束编辑 | `GET /runs/<id>/dossier`、`/file?path=`，[server.py:157](/home/rvsilicon.cn/yang.su/fpga_center/server.py:157)。项目及 Run 级约束 `GET/POST` 及 `constraints/auto-detect`，[server.py:294](/home/rvsilicon.cn/yang.su/fpga_center/server.py:294) | Dossier 聚合清单、模块、顶层端口、约束、验证结果和产物。保存 Run 约束改写快照，也可保存为项目默认值。 |
| Verify 与 VPS | `POST /runs/<id>/verify`、`/vps/build`、`/vps/push-image`，[server.py:341](/home/rvsilicon.cn/yang.su/fpga_center/server.py:341)。客户端通过 `/api/rtl/jobs/<id>` 或 `/api/rtl/vps/jobs/<id>` 轮询。 | Verify 和 VPS 各由后台线程运行。进度在内存，摘要写入 Run，VPS 另写 `vps_build/build_state.json`。 |

表中的缩短路径均以 `/api/rtl` 为前缀。Python 服务使用 `ThreadingHTTPServer`。[`_RTLStateStore`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:60) 持有进程内 RLock 并以临时文件替换 JSON。[`_get_or_analyze`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:275) 用项目 ID 读取缓存，rescan 以 `force=True` 重新计算。项目状态和 Run 状态共用 JSON，`data/state.json` 属于 FPGA 资源和 Image Repository 后端。

## 1. RTL 入口和 filelist

- 注册输入包括项目根路径、入口 filelist、可选顶层、TB 源与 TB 顶层。高级扫描选项支持环境变量、宏增删、库文件/目录追加、按路径覆盖和排除、忽略缺文件、宽松 elaboration、最大深度、生成后的可选剪枝。[`_normalize_analysis_options`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:180)
- [`parse_filelist`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:93) 从显式 filelist 递归解析源路径。根 `.F` 和嵌套 `-F` 以该清单所在目录定位其条目，根 `.f` 和嵌套 `-f` 的条目基于项目根。解析器去注释、逐行 shell 分词、展开环境变量、解析 `+incdir+`、`+define+`、`+libext+`、`-I`、`-D`、`-v` 和 `-y`，对各类条目保留首次出现顺序并去重。缺失、排除、覆盖记录进入 [`FilelistPlan`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/models.py:40)，余下带 `-` 或 `+` 的 token 进入 `passthrough_flags`。
- [`write_relocated_filelist`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:376) 按类型先输出 include、宏和库，再输出透传选项及原 source 顺序。顶层文件可替换为 Run 文件。Dummy、wrapper 和父模块克隆通常插在顶层源前。检测到顶层源同时包含 package 时，插在顶层源后。普通 Keep 源、header 和库由绝对路径链接到项目输入，Run 可重放性取决于这些内容是否固定。

## 2. 解析、elaboration 和实例索引

- [`analyze_project`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:739) 连接 filelist 和 [`analyze_plan`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:359)。后者用本机 Python 绑定 `pyslang.Driver` 组装 include、宏、库、libext、top 和源文件选项，执行 `processOptions → parseAllSources → createCompilation`。标准模式收集 diagnostics 并拦截 Error/Fatal。宽松模式允许未知模块及若干兼容选项，对 diagnostics 采用跳过路径。顶层可显式指定，自动发现有多个候选时要求指定。
- [`_walk_scope`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:472) 遍历实例、实例数组、激活的 generate block 及 generate array entries。路径由父路径、generate 名和索引、实例名拼接。未知模块形成黑盒节点。[`_build_instance`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:597) 关联定义/调用位置、端口、值参数与源码范围。到达 `max_depth` 时记录 `has_truncated_children`。
- [`_extract_inst_ref`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:177) 得到实例声明语句、模块名 token、参数区和同语句内实例槽位的范围。[`_extract_module_def`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:274) 记录模块范围和头部、名称和结束标签位置、有限文件前缀、共享文件等。UTF-8 字节偏移由 [`_OffsetMapper`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:27) 转为 Python 字符偏移。
- 树和路径索引提供实例级状态。每个模块名的 `ModuleDefInfo` 由先遇到的一个实例提供。[`_extract_ports`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:124) 记录方向、解析类型和位宽，标注 interface/ref。[`_extract_parameters`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:164) 保存外部可覆盖的值参数，跳过 localparam 和其他 symbol kinds。每条实例记录仍有自己的解析值，模块定义记录和实例特化记录承担不同用途。

## 3. Keep / Dummy、生成 RTL 和工作区

- [`_parse_config_payload`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:95) 接受 `dummy`、`keep`、`tie_off_rules` 和 `conflict_policy`。[`validate_config`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/validator.py:32) 检查路径、拒绝顶层 Dummy 和互斥选择、拒绝 Dummy 父实例下的显式 Keep，并合并已被父边界覆盖的 Dummy 子实例。默认动作是 Keep，同一路径上的规则通过 scope 和端口名匹配。
- [`transform_design`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:254) 逐实例从叶向根算 effective module。Dummy 边界映射到 `<module>__fpga_dummy[_<tie-hash>]`，其后代标记 `subsumed_by_dummy`。祖先在子改写集合不同的情况下生成 `<module>__fpga_v<N>` 克隆，顶层保留模块名并写出完整源文件副本以保留同文件其它声明。
- [`transformer.py:437`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:437) 按父声明区间和语句槽位修改模块类型。多实例语句拆开后保留原参数和连接切片。generate-for 的同一语句若需要多个 variant，则由 `__fpga_sel_<module>_<N>` 依据 `FPGA_SEL` 选择 (实际层级新增 `g_v<N>.u_impl`）。选择表达式根据 genvar 文本名称和迭代值生成。位置参数在该路径转换成命名参数。
- [`_build_renamed_header`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:91) 对 ANSI 头复制源码，对 non-ANSI 使用解析后的值参数和端口重建 ANSI 头。[`generate_dummy_module`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:146) 按规则生成连续赋值，默认 output 为 `'0`、inout 为 `'z`，unpacked 端口用 default assignment pattern。`FPGA_CENTER_NO_DUMMY_TIE` 可条件编译掉赋值。[`generate_dispatch_wrapper`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:175) 生成 active variant 并转接参数和端口。
- Run 写出 `rtl_gen/{dummy,wrappers,modified}`、`rtl.f`、`constraints/`、`manifest.json`。启用剪枝时，[`_collect_unreachable_sources_full_depth`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:140) 尝试对未剪枝的生成设计做全深度实例文件可达性计算。异常路径回退到原扫描树的 Keep/Dummy 文件集合差。清单记录配置、实例映射、生成文件、裁剪列表、顶层端口、约束和 post-check，[transformer.py:689](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:689)。

## 4. Verification 与 VCS

| 检查路径 | 命令或比较对象 | PASS 的含义 |
| --- | --- | --- |
| 生成时结构检查 | [`verify_structural`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:157) 重新 elaboration 生成 `rtl.f`，继承原分析的宽松选项和深度，查询时穿透 dispatcher。比较顶层端口名/方向/类型、目标的 Dummy 模块名和无子实例、普通 Keep 叶子的模块名和值参数。 | 上述检查项通过。结构检查目前覆盖这些选定字段，参见 R01–R04。 |
| Verilator elab | [`VerilatorBackend.run`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:589) 创建 `sim_build/verilator.f`，转译部分 VCS 开关、滤除识别为二进制的加密输入，运行 `--lint-only`。缺模块时最多两轮自动 shim 重试。 | Verilator 返回 0。若产生 shim 或跳过输入，摘要和日志带说明。 |
| Verilator sim | `--binary --timing` 加 TB、TB 顶层、G++ 11 工具链、plusargs，运行 `sim_build/simv`。 | 编译成功且仿真进程返回 0。行为判定取决于 TB 断言和覆盖。 |
| VCS elab / sim | [`VcsBackend.run`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:883) 取 `VCS_BIN` 或 PATH，`vcs -full64 -sverilog -timescale=1ns/1ps -f <rtl.f> [-TB inputs] -top <top> -Mdir=<csrc> -o <simv> -l <log>` 在 `vcs_build` 运行。sim 再运行 `simv` 加 plusargs。 | elab 看编译进程 exit code，sim 看编译及仿真进程。当前本地审查未发现可执行 VCS，命令链来自源码。 |

[`start_verify`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1065) 和 [`_run_verify_job`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1134) 将 Run 的 `rtl.f`、顶层及 TB 配置传给 `verify_workspace`，保存结果为 `last_verify`。SOC1/SOC2 回归另由 [`run_case_suite`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/regression.py:24) 串联独立工作区、结构检查和仿真。

## 5. PHD、RDC 和 XDC

1. [`parse_phd`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/phd_parser.py:18) 读取硬件 profile、可用 FPGA、板卡 protocol pin 和物理 pin。前端支持该映射或直接 XDC 引脚。项目注册以 [`suggest_initial_constraints`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:623) 给出默认时钟/复位。Run 自动检测可用 [`_trace_run_port_activity`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:188) 做启发式活动追踪。
2. [`validate_constraints`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:647) 生成 clocks/resets/pins 的 validation 和覆盖摘要。[`materialize_constraints`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:951) 生成 `<top>.rdc`、`<top>_backend.xdc` 和 `constraints.json`。Run 保存逻辑会更新 manifest 和约束摘要。
3. [`render_rdc`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:777) 生成 RedComp clocks、generated clocks、async 分组、resets、PHD protocol pin、disconnect 及 partition target。[`render_xdc`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:900) 生成独立预览中的普通 clocks、分组、direct PACKAGE_PIN/IOSTANDARD/PULLUP、I/O delay 和自定义 XDC。
4. [`prepare_vps_workspace`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:525) 按 Run 约束与 VPS 选项重新生成实际构建输入，解析 PHD/slot 覆盖、链接 `hardware.phd`、追加外部 RDC `source`，根据 port policy 生成断开规则。[`_render_backend_only_xdc`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:375) 去掉 preview XDC 的 `clocks` 部分，让 RedComp 的 RDC 路径承担 clocks。[`_render_wrap_settings_tcl`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:384) 通过 `add_backend_constraint_files` 加载 backend XDC/外部 XDC，并注册 Vivado pre-link、post-link 和 post-route hook。

## 6. FPGA 项目准备、VPS 构建和 PDI

- Web 的 FPGA 构建入口为 [`start_vps_build`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1207)。核心工程交付物是 `vps_build/` 中的 PHD、RDC、`redcomp.tcl`、`wrap_settings.tcl`、`pnr_settings.tcl`、`strategy_profile.tcl`、`vps_env.sh`、报告 hook、Makefile 和 `build_config.json`。平台工具包括本机 VPS 2026.2、proFPGA CS、Vivado 2024.2、硬件 PHD 与许可配置。构建选项包括 local/LSF、目标/起始阶段、分区槽位、策略、外部 backend IP、原始 Tcl 和诊断抑制。独立 Vivado 项目由 VPS wrap/SPnR 链路产生，Web 入口以这些脚本和工作区驱动构建。
- [`prepare_vps_workspace`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:640) 可调用 `synthesize_blackbox_stubs`，在找到未知定义时附加 `vps_blackboxes.sv` 并将入口切为 `rtl_vps.f`。[`_stage_shell_command`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:685) 执行 `redlib/redmap` 和 `redanalyze -work work -sv -mfcu -f`，随后执行 `redcomp -task <stage> -settings redcomp.tcl` 的 `rdc → rtlc → rtldbgen → condition → qualify → part → split → tbuild → route → edit → wrap → spnr`。packaging 通过 `redcomp -package outputs`。当前命令按 outputs 目录是否存在决定是否先尝试 `-update_outputs`。
- [`run_vps_flow`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:1075) 每次重写控制文件并支持以既有中间文件续跑。[`collect_vps_artifacts`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:805) 由 packaged 路径或 SPnR 目录查找 PDI，查找 CFG、timing、utilization、I/O、DRC，并把报告副本放在 Run 的 `reports/`。[`inspect_pdi_file`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/report_parser.py:243) 计算尺寸、SHA-256、mtime。[`_persist_run_vps_summary`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1305) 将状态和可用报告回写 Dossier。
- [`package_run_to_image_repo`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1514) 调用 [`package_vps_outputs_tarball`](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:934)，优先使用官方包，或将 `redcomp.out/outputs` 打成解引用符号链接的 tar.gz。再调用 [`FPGAManager.upload_image`](/home/rvsilicon.cn/yang.su/fpga_center/fpga_backend.py:1670) 写入镜像仓库。设备 programming / redrun 由独立的 [`start_program`](/home/rvsilicon.cn/yang.su/fpga_center/fpga_backend.py:1764) 接管。逻辑分区名、PDI 文件名和物理槽位重定向的本地参考为 [VP1902 流程说明](/home/rvsilicon.cn/yang.su/fpga_center/vp1902_flow_bundle_20261203/VP1902_PHD_RDC_CFG_PDI_FLOW.md:576)。

实测结论及欠缺的契约见 [RTL_REVIEW_REPORT.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_REVIEW_REPORT.md)，后续证据门槛见 [RTL_REGRESSION_TEST_PLAN.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_REGRESSION_TEST_PLAN.md)。
