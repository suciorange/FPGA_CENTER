# FPGA Control Center RTL 技术审查报告

**当前版本适合隔离实验和已覆盖的 SOC1/SOC2 演示，尚不具备真实 SoC FPGA 原型构建、PDI 发布和板卡交付的可靠性。** 实例选择、类型转发、未知 IP 替换及 PDI 归属均存在可复现的错误。部分反例在结构校验和 Verilator 编译同时通过时，仍产生了错误输出或改变了额外实例。

审查日为 2026-12-09（Asia/Shanghai）。审查开始时通过文件校验值记录基线。交付时本地 Git 显示基线为 `086440c`，跟踪文件工作树干净。使用 24 个应用源码/测试文件及 39 个 SOC1/SOC2 文件的审查前后 SHA-256 核对，已比对一致。线上只读取指定站点的首页和项目列表。新夹具、日志、仿真和 VPS 工作区位于本机临时目录，EDA 执行在仅有 loopback 的网络命名空间。所列源码分析与本地证据均在授权环境内完成。

## 执行证据

| 验证 | 结果 | 证据边界 |
| --- | --- | --- |
| Python 和本地工具 | Python 3.8.0、pyslang 8.1.0、Verilator 5.054、GCC 11.4.0、VPS 2026.2、Vivado 2024.2。当前工具探测的 VCS 为 unavailable。 | Verilator 的行为样例主要覆盖 2-state 仿真。 |
| 仓库现有测试 | **79 项 unittest 全通过**，含 59 项 RTL 引擎/API/约束/VPS 测试、2 项 SOC 回归测试和 18 项设备/HTTP 测试。SOC 内含 12 个仿真行为用例、SOC1 错误掩码负向对照、SOC2 父子冲突拒绝。 | 设备及 VPS unit/API 使用测试替身。 |
| 原始与生成设计全树比对 | 12 个正向用例全通过路径集合、各节点端口类型/方向/位宽、可覆盖值参数、选中 Dummy 和未选中模块身份检查。SOC1 每案原始/归一化树均 7 节点，SOC2 均 17 节点。SOC2 `dma1_only`、`dma0_and_uart1` 的生成原始树为 19 节点，新增 2 个分派实例，按唯一 active branch 映射后为 17 个逻辑路径。 | 独立递归比对脚本使用 pyslang 结果和各案例原始 `cases.json`，同时核对没有额外路径消失或变成 Dummy。 |
| 扩展正向控制 | 嵌套双层 generate、同名模块重复实例、包类型、头部 localparam、`+define+RTL_ON` 和共享源，目标 `top.u_d.g[1].h[1].u` 的输出 `1a → 00`，对照输出保持 `1a/1a/1a/05`。接口正对照中，克隆含 modport 端口的祖先，只替换其普通叶子，输出从 `(1,1)` 变为 `(1,0)`。 | 基于 Verilator 的仿真断言，并取得严格 slang post-check PASS。 |
| 新鲜 VPS 前端尝试 | 用 SOC2 的 `uart1_only` 生成新工作区。pyslang post-check PASS，实际 `redanalyze` 返回 0，`redcomp -task rdc` 返回 1，报 `redcomp-10222` 与 `fpsynthesis` 许可检出失败。 | 该尝试在断外网的命名空间内止于 RDC，后续阶段采用历史资料及独立模拟执行器查证。 |
| 历史 PDI 实物 | SOC2 `run_20261207_155237_4852e9` 已保存 `RA0_MB0_FA1.pdi`（15,233,392 B），本次重算 SHA-256 与记录匹配，CFG 存在。历史 WNS **+0.066 ns**、WHS **+0.016 ns**，归档元数据 5,801,417 B。该次状态记录从 `spnr` 续跑至 `package/collect`。 | 同工作区有既往前端日志。该 Run 缺独立 `last_verify` 记录。当前运行、其他 SoC 和板上行为仍需验证。 |

复现脚本与日志位于 [本机审查临时目录](/tmp/fpga-rtl-review.JfBoLL)。其中 [RTL 反例日志](/tmp/fpga-rtl-review.JfBoLL/rtl-probes.log)、[约束及 VPS 反例日志](/tmp/fpga-rtl-review.JfBoLL/flow-probes.log)、[复位依赖仿真](/tmp/fpga-rtl-review.JfBoLL/reset-probe.log)、[全树对比日志](/tmp/fpga-rtl-review.JfBoLL/soc-hierarchy-diff.log)、[已有用例日志](/tmp/fpga-rtl-review.JfBoLL/soc-unittest.log)、[引擎和 API 测试日志](/tmp/fpga-rtl-review.JfBoLL/rtl-unittest.log)、[interface 保留仿真](/tmp/fpga-rtl-review.JfBoLL/interface-keep.log)、[设备和 HTTP 测试](/tmp/fpga-rtl-review.JfBoLL/board-api-unittest.log)、[实际 RDC 许可日志](/tmp/fpga-rtl-review.JfBoLL/real-vps-soc2/vps_build/logs/02_rdc_check.log:30) 均在本机。关键输入及断言可按 [RTL_REGRESSION_TEST_PLAN.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_REGRESSION_TEST_PLAN.md) 重建。

## 审查项索引

| ID | 严重度 | 状态 | 问题 |
| --- | --- | --- | --- |
| R01 | Critical | 确认缺陷 | 转义标识符与多级路径碰撞，一条 Dummy 改写两个实例 |
| R02 | Critical | 确认缺陷 | generate 分派丢失 type parameter，静默截断 Keep 实例 |
| R03 | High | 确认缺陷 | non-ANSI Dummy 固化首实例位宽，覆盖值保留但接口收窄 |
| R04 | High | 确认缺陷 | 结构校验漏验，失败的 Run 和无效约束仍被 VPS 接收 |
| R05 | Critical | 确认缺陷 | 宽松扫描及自动黑盒进入验证和 VPS 合成入口 |
| R06 | High | 确认缺陷 | 扫描和后端编译配置不同，选择了错误 generate 配置 |
| R07 | High | 确认缺陷 | 生成文件移位丢失 include 上下文和局部宏 |
| R08 | Medium | 确认缺陷 | 重定位清单丢引号并保留已替换的 `-v` 定义 |
| R09 | High | 确认缺陷 | 可选剪枝删除仍被 Keep 实例数组引用的源 |
| R10 | High | 确认缺陷 | 项目分析缓存和 Run 未绑定到同一版输入 |
| R11 | High | 确认缺陷 | Clock/reset 自动约束、Dummy 识别和依赖防护不足 |
| R12 | High | 确认缺陷 | XDC/RDC 校验接受错误的位选或时序对象 |
| R13 | Critical | 确认缺陷 | 失败续跑保留旧 PDI 状态，收集未绑定逻辑分区 |
| R14 | High | 确认缺陷 | 嵌套同名 genvar 的选择式选错作用域 |
| R15 | Medium | 确认缺陷 | Tie-off 接受后可能无实际驱动或引用丢失 |
| R16 | High | 确认缺陷 | 同一 Run 并发启动两个 VPS 工作线程，共用输出目录 |
| L01 | Medium | 已确认不支持 | Interface/ref 端口、instance array、宏/include 中的直接改写 |
| L02 | High | 已确认不支持 | Keep 实例 XMR 在 generate wrapper 后失效 |
| U01 | Medium | 未验证假设 | VCS 与 slang/Verilator 的同配置、4-state 和运行判定 |
| U02 | High | 未验证假设 | 完整的当前版本 RedComp/Vivado 时序和板上验证 |
| U03 | Medium | 疑似风险 | Verify 重入可能污染同一个仿真目录和结果 |

## 已确认缺陷

### R01 · 转义实例名和路径重名 · Critical

- **位置** [analyzer.py:607](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:607)、[analyzer.py:684](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:684)、[transformer.py:307](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:307)。
- **问题及根因** `sym.name` 作为文本路径段直接用点拼接。顶层的转义实例 `\u.v ` 和子树 `u.v` 同为 `top.u.v`，字典后写覆盖，树遍历仍访问两个节点。按该字符串应用 Dummy 时两者同时被命中，verifier 按字典计数。
- **复现** `escaped_identity`。顶层有 `branch u(nested_y)`（内部 `leaf v`）和 `leaf \u.v (escaped_y)`，两份 leaf 原始均输出 1。配置只选择嵌套实例。
- **证据** 原树有 4 个节点，路径索引仅 3 项。生成树两处都绑定 `leaf__fpga_dummy`，post-check 报一处 Dummy 且 PASS，Verilator elab/compile PASS。原始输出 `(1,1)`，生成 `(0,0)`，正确预期 `(0,1)`。
- **影响** UI 与审计清单错误地报告仅一处修改。同名路径可静默禁用其他 RTL 子系统。
- **建议** 使用结构化实例 ID，记录类型化路径段、转义语义和数组范围，对重复 ID fail closed。API 显示路径与持久化 ID 分开，迁移时拒绝歧义规则。
- **回归** T01 检查两个反向选择、Keep 冲突、每个逻辑路径唯一、两路可观察输出及 JSON 往返。

### R02 · Generate wrapper 漏转发类型参数 · Critical

- **位置** [analyzer.py:164](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:164)、[dummy_gen.py:195](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:195)、[verifier.py:220](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:220)。
- **问题及根因** 只提取 `SymbolKind.Parameter`。ANSI wrapper 复制了 `parameter type T` 声明并接收实际类型，向 `u_impl` 转发时只用值参数列表。内层实现回退为默认 T，Keep 比较又使用同一份缺失类型参数的模型。
- **复现** `typeparam`。leaf 的默认 T 为 4 位，两个 generate 槽位覆盖 T 为 8 位，Dummy `top.g[1].u`，以 `8'haf` 驱动。
- **证据** 原始 `(af,af)`，生成 `(0f,00)`，预期 `(af,00)`。有效实现端口由 8 位降到 4 位。slang post-check PASS，Verilator lint/编译成功并给出 WIDTHTRUNC，TB 断言 FAIL。
- **影响** 共享总线、地址、struct 或接口宽度可在 Keep 分支中截断，错误可能延伸到综合产物。
- **建议** 分开表示 value、type、localparam，转发可覆盖 type/value，比较 resolved 型别和端口签名。未支持类型转发的目标应在生成前拒绝。
- **回归** T02 覆盖 named/positional 类型覆盖、package typedef、packed struct、多个实例宽度和保留分支的高位行为。

### R03 · Non-ANSI 参数化端口固化 · High

- **位置** [analyzer.py:612](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:612)、[dummy_gen.py:126](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:126)、[transformer.py:309](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:309)。
- **问题及根因** 生成器以先遇到的 elaborated 实例端口重建 non-ANSI 头。参数覆盖仍在调用处，端口区间已变成数值常量。Dummy 定义复用 key 依赖模块和 tie-off，缺少实际边界签名。
- **复现** `nonansi`。leaf 定义 `parameter W=4; localparam X=W; output [X-1:0] y;`，先保留 W=4 实例，再 Dummy W=8 实例，设置 `y='1`。
- **证据** 原接口和实例 W 均为 8。生成实例的解析 W 仍为 8，端口却是 `logic[3:0]`。原始 `y8=a5`，生成 `y8=0f`，正确值 `ff`。Keep 输出为 `9`。结构检查、lint 和编译通过，功能断言失败。
- **影响** Legacy IP 可能发生截断、符号/零扩展错误、切口信号的 idle 编码错误。
- **建议** 保留原符号化形参和端口声明，或者按完整 elaborated 边界/默认值生成独立且严格匹配的 variant。修改后的每个实例必须比较端口宽度、范围、符号、打包维度。
- **回归** T03 检查 W=4/8、反序实例、named/positional override、由 localparam 派生的宽度、signed/unpacked 类型和 `'0/'1` 两种 tie。

### R04 · 结构校验与构建准入存在缺口 · High

- **位置** [verifier.py:178](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:178)、[verifier.py:203](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:203)、[rtl_backend.py:788](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:788)、[rtl_backend.py:1207](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1207)。
- **问题及根因** verifier 核对顶层端口、目标模块名和普通 Keep 叶子的值参数。仍需覆盖完整路径集合、Dummy/clone/内部节点端口与连接、type/localparam、预期消失子树和 tie 的可观察值。Run 生成失败检查时仍保存记录并返回 201。VPS 启动也缺对 post-check、约束校验和输入身份的强制判定。
- **复现** `weak_vps_gate`。配置 Dummy 的 `y=UNDECLARED_VALUE`，并为不存在的 clock port 提交频率 0。用模拟执行器观察 VPS 是否收到阶段调用。
- **证据** post-check FAIL，约束报 `UNKNOWN_CLOCK_PORT`、`INVALID_CLOCK_FREQ`，没有 `last_verify`。VPS 仍调用 `analyze` 与 `rdc_check`。模拟阶段返回 0 后 job 为 `completed`。R01–R03、R11、R15 提供 PASS 漏验的功能例证。
- **影响** 有缺陷的工作区可被后端和 operator 视作可构建。失败被发现的时间后移，或被宽松编译/业务流程覆盖。
- **建议** 用全树逻辑路径契约、端口/参数及连接比较，语义不确定的设计进入受限草稿。VPS 生产构建和发布以本次输入的严格结构、约束、黑盒和必要行为验证作为门禁。
- **回归** T04 注入缺路径、额外替换、错误 Dummy 位宽、错误 tie、无效 clock 配置，检查阶段执行器调用次数为 0 并返回可定位原因。

### R05 · 黑盒自生成 shim 可进入 VPS · Critical

- **位置** [analyzer.py:411](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:411)、[verifier.py:537](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:537)、[verifier.py:724](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:724)、[vps_flow.py:640](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:640)。
- **问题及根因** 宽松 elaboration 跳过 diagnostics，未知定义可按普通 Keep 叶通过结构校验。shim 只从调用推导名称/有限位宽，把端口全写成 input，模块无实际实现。VPS 自动把这类定义加到 `rtl_vps.f`。
- **复现** `blackbox_shim`。构造 `missing_soc_ip u_unknown(.a(a),.y(y))`，`y` 为顶层输出。宽松注册后生成全 Keep Run，运行 Verilator elab 和 VPS 准备。
- **证据** 严格 slang 报 unknown module，宽松分析 0 diagnostics、1 个 blackbox，post-check 通过。Verilator 返回 `passed (shimmed 1 blackbox(es))`。实际 VPS 清单改到 `rtl_vps.f` 并附入 `input wire y` 的空 shim。未把这份 shim 交给后续实际 SPnR。现有项目登记信息中 a9soc_fpga 有 73 个黑盒、a9soc 有 15 个黑盒，均使用宽松扫描，表明此路径会接触真实项目配置。
- **影响** 缺失 SRAM、时钟门控、PHY 或其他 Keep IP 时，报表可能反映被替换/优化掉的逻辑。无模型的端口和时序无法形成有意义的 SoC 等价性证据。
- **建议** 区分扫描可见、近似 lint、严格生产构建。严格模式保留完整诊断和输入闭包，VPS 对未解析 Keep IP 失败退出。允许经审批的 stub/checkpoint 前应验证契约、供应来源、工具兼容性和阶段用途。
- **回归** T05 用缺文件、真实模型、合成 blackbox 加 DCP、非法 all-input stub、加密与不存在 IP 逐项检查各阶段证据和可发布状态。

### R06 · 编译参数未进入同一个 elaboration 配置 · High

- **位置** [filelist.py:314](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:314)、[analyzer.py:371](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:371)、[vps_flow.py:685](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:685)。
- **问题及根因** 层次扫描只消费选定的 FilelistPlan 字段。writer 却把 `passthrough_flags` 传给下游，VPS 另外强制使用 `-mfcu`。路径所在的配置取决于参数覆盖、编译单元、库和预处理模式。
- **复现** `option_scope`。filelist 包含 Verilator 开关 `-GUSE_B=1`，top 的默认参数为 0。两个合法分支分别为 `gen_a.u`、`gen_b.u`，用户按扫描树 Dummy 分支 A。TB 将同名参数传给 DUT，运行原始和生成清单。
- **证据** slang 显示 `top.gen_a.u` 并验证该节点已变成 Dummy。Verilator 的原始和生成设计均输出 `active_scope=tb.dut.gen_b.u`、`y=1`。两次编译和仿真通过，已标记 Dummy 的分支从未在该验证配置中激活。
- **影响** elaboration 变体可能在工具间漂移，DDR/CPU 核数/外设 variant 的 Dummy 配置可被错用或未生效。
- **建议** 建立统一 elaboration profile，明确 top、参数、编译单元、宏、include、库解析和工具方言。对无法对齐的选项阻断改写，compare 时保留实际命令和输入摘要。
- **回归** T06 比较 A/B 两组合成层级和仿真观测，另覆盖 compilation-unit 共享宏、库优先级、`-f/-F` cwd、VCS 选项参数和重复宏。

### R07 · 源码迁移丢失 include / macro 环境 · High

- **位置** [analyzer.py:24](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:24)、[analyzer.py:98](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:98)、[dummy_gen.py:152](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:152)、[transformer.py:546](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:546)。
- **问题及根因** 生成文件移动到 `rtl_gen/*` 后，原件同目录的 include 语义丢失。抽取文件前缀只保留匹配的独立 `include/timescale/import` 行，`define`、条件保护、`default_nettype` 等会丢失或失去原作用域。
- **复现** `include_context` 把 `mode.svh` 和 `design.sv` 放在同一个 RTL 子目录，include 依赖源文件相对路径。另用 `include_macros` 在原文件内先 `define SZ 8`，在叶模块 ANSI 头引用 `SZ`。两案均 Dummy 该叶。
- **证据** 相对 include 案的原始 slang/Verilator 通过，TB 读取 `ab`。生成后 slang 报 `'mode.svh': No such file or directory`，Verilator 编译失败。局部宏案原始严格扫描成功，生成 Dummy 头仍引用 `SZ`，但 slang 报 unknown macro。相同名 header 解析到另一份文件的可能性仍需作为专项测试。
- **影响** SoC 常用 IP 私有 header、特殊宏状态或 include 条件。生成件可能无法编译，或者被错误的同名 header 接管。
- **建议** 保留编译单元、原文件目录和经解析的依赖图。以源管理器跟踪精确 include 目标和预处理上下文，按等效语义重写或隔离复制。遇到难以复制的状态时返回明确拒绝原因。
- **回归** T07 覆盖同名 header 顺序、相对多层 include、条件 include/undef、`default_nettype`、宏端口宽度和跨文件 package。

### R08 · Filelist 重发丢 quoting 和库角色 · Medium

- **位置** [filelist.py:396](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:396)、[filelist.py:415](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:415)、[filelist.py:428](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:428)。
- **问题及根因** parser 识别带引号 token，writer 直接输出裸路径。当前替换主要遍历 `source_files`，`-v` 条目仍原样输出，替换副本额外追加为普通源。
- **复现** `space_path` 中使用带空格的 `"top file.sv"` 原始条目并生成全 Keep。另用 `libfile_top` 从 `-v top.sv` 加载顶层，选择 Dummy 其子实例。
- **证据** 原始 quoted path 可扫描，生成清单失去引号，post-check 将路径截到 `top` 并报缺文件。`-v` 案生成清单含原 `-v top.sv` 与新 top.sv。slang post-check PASS，Verilator 返回成功并报告 `MODDUP`。
- **影响** 构建目录命名受限，跨工具库解析出现重复定义/优先级差异。现有证据确定重复声明，其他工具选中哪个定义须独立验证。
- **建议** 用有类型的有序 token 及工具专用转义输出。库角色内原位替换，重定位之后进一步诊断重复定义和重新解析问题。
- **回归** T08 加含空格、非 ASCII、带引号宏、`-v`、`-y` 顶层及共享文件。比较 token 回读、声明唯一性和语义。

### R09 · 剪枝漏保留仍可达的实例数组源 · High

- **位置** [transformer.py:186](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:186)、[transformer.py:238](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:238)、[transformer.py:593](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:593)。
- **问题及根因** 可达性 walker 只深入 Instance 和 generate symbols，遗漏 InstanceArray。按文件裁剪也依赖有限语法类判断，缺少完整依赖和严格 diagnostics。异常回退依赖可能被 `max_depth` 截断的原始树。
- **复现** `pruning_array`。顶层保留由独立 `kept.sv` 定义的 `leaf kept[1:0]`，只 Dummy 另一份 `target.sv` 实例，启用剪枝。
- **证据** 原树明确存在 `top.kept[0]`、`top.kept[1]`。manifest 同时裁掉 `kept.sv` 和 `target.sv`，生成严格扫描报 `unknown module 'leaf'`。
- **影响** 特定 KEEP 层被误删。宽松黑盒路径可能进一步把缺失变成 shim。表面更小的工程可能丢功能。
- **建议** 生产默认关闭剪枝，建立同配置精确 elaboration 和源码依赖闭包后再启用。预处理、库、bind、interface、array 或 encrypted IP 证据不足时保留相应源。
- **回归** T09 核对多维实例数组、层深截断下的共享 cell、package/header 来自裁剪候选文件时的依赖保留，以及剪枝前后功能和诊断等价。

### R10 · 源码身份在注册、生成、仿真和 VPS 间漂移 · High

- **位置** [rtl_backend.py:275](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:275)、[transformer.py:409](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:409)、[filelist.py:421](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/filelist.py:421)、[transformer.py:705](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:705)。
- **问题及根因** 缓存只按项目 ID，旧 AST range 对新读取的字节应用。可重读的普通 RTL、headers、库和外部约束通过路径引用，生成后输入内容可变。manifest 记录路径，缺可比对的输入内容签名。
- **复现** `mutable_inputs`。在临时项目生成全 Keep Run，随后把临时源的 `leaf u` 改为 `leaf new_u`，保留项目 ID。重跑旧 filelist，并再次对 `top.u` 验证和生成。
- **证据** 旧 Run 的 filelist 字节一致，重 elaboration 已出现 `top.new_u`。服务仍认为 `top.u` 选择有效，保存新 Run，post-check 报 `top.u` 缺失。
- **影响** 长综合作业、多人分支、IP 更新或约束保存会导致 Dossier 与实际输入失配，旧验证无法约束新构建。
- **建议** 为原 RTL/filelist/include、工具配置、PHD/XDC/外设模型建立可追溯的闭包与 hash，基于不可变输入执行，缓存匹配签名且生成前复验。变化要求重新扫描或新 Run。
- **回归** T10 在各阶段之间修改文件、header、嵌套列表、lib cell 和约束，断言旧 Run 使用旧快照或明确失效，新 Run 从新输入确定地产出。

### R11 · 时钟、复位和切口依赖检查不足 · High

- **位置** [constraints.py:300](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:300)、[constraints.py:586](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:586)、[rtl_backend.py:617](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:617)、[dummy_gen.py:39](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:39)。
- **问题及根因** 自动建议为每个时钟生成独立异步组，并把复位绑到首个时钟。Run tracing 基于正则/启发式信号图，只按模块名后缀识别默认 Dummy，遗漏带 hash 的自定义 Dummy。顶层 pin 活动与 Dummy 输出是否驱动 Keep 顺序逻辑是不同问题，现有验证缺后者。保存 Run 约束的 lenient 查询还调用未定义的 `get_project`，捕获异常后选择 strict。
- **复现** `clocks` 在 `clk_a` 启动数据，`clk_b` 采样，`rst_b_n` 只接采样 flop。分别为采样模块生成默认和自定义 tie 的 Dummy。另用 `reset_cut` Dummy 向 Keep counter 产生有效低复位的独立模块，施加三次采样边沿。
- **证据** 生成的 RDC 将两个时钟分为异步组，并输出 `create_reset … -clock clk_a … rst_b_n`。默认 Dummy 时两路候选判 inactive，自定义 tie 时误成 active。复位用例原始计数 3，生成 0，post-check、lint/compile 均 PASS，无编译警告。
- **影响** 可能误屏蔽相关域时序，或使 Keep 逻辑停钟、持续复位或丢失释放握手。默认频率/复位域属于实验建议，实际构建需要有设计依据。
- **建议** 显式确认时钟关系与复位极性、源和域。按 manifest identity 标记 Dummy，构建切口到时钟/复位、使能和 reset release 的依赖图。任何控制信号被裁断时要求经验证的替代模型/约束。
- **回归** T11 覆盖有关系的两个时钟、内部派生/门控、复位同步释放、默认和自定义 Dummy、活动追踪深度、neg-edge reset 与异步分组审批。

### R12 · 约束位选、覆盖和时序对象校验错误 · High

- **位置** [constraints.py:632](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:632)、[constraints.py:670](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:670)、[constraints.py:753](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/constraints.py:753)、[vps_flow.py:572](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:572)。
- **问题及根因** 位选以 `0 <= bit < width` 判断，忽略真实范围。port 使用字符串去重，整 bus 与部分 bit 未标准化。`disconnect_unassigned` 按基本端口名免除整个 bus。generated clock 的源/目的/除数及 I/O delay 的端口/clock/顺序缺有效校验。
- **复现** `pins_and_xdc`。顶层为 `bus[15:8]`，尝试 bit 15、bit 0、整 bus 加 bit、只绑定 bit 8 的 VPS auto-disconnect。添加不存在的 generated clock 源/目的、`divide_by=-1`、未知时钟的 min=4/max=1 I/O delay。
- **证据** validator 拒绝 `bus[15]`，接受 `bus[0]`，也接受整 bus 加 bit。只绑 bit 8 时 auto-disconnect 排除了整 bus，遗漏其它 7 位。非法 generated clock 和 I/O delay 仍为 valid 并写入 RDC/XDC。它们在 Vivado/RedComp 的对象集合与诊断仍需实测。
- **影响** 真实 SoC 的 IO pin coverage、generated clock 和时序例外可能失真。尤其容易漏掉向量的未约束位。
- **建议** 保存真实 packed ranges 和每位身份，处理重复引脚/重叠与逐位覆盖。对生成时钟、delay、外部 XDC 在实际 linked netlist 上做目标集合、时钟定义和覆盖检查。
- **回归** T12 检查非零起点、升序、负索引、多维 packed、整 bus 与 bit 重叠、差分对、错误/合法 generated clock、delay 顺序、空集合与 post-link 检查。

### R13 · PDI 缺少构建来源、逻辑分区和产物门槛 · Critical

- **位置** [vps_flow.py:707](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:707)、[vps_flow.py:828](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:828)、[vps_flow.py:1163](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:1163)、[rtl_backend.py:1331](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1331)、[rtl_backend.py:1514](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1514)。
- **问题及根因** 同一 Run 重用工具目录。resume 重新渲染配置，却没有检查起点的依赖签名。失败也收集产物。收集器接收 `fpga_slot`，以 mtime 选 PDI，独立选 CFG 和报告。持久化优先判断旧或当前的 PDI exists。阶段全为零返回时缺目标所需产物核验，`push-image` 还可直接归档现有 outputs。
- **复现** `vps_reuse` 先经模拟执行器生成带 PDI 的 build，再变更时钟并让 spnr 失败。测试另一个未产生 PDI 的 package-only Run。`vps_multislot` 写入两份非空模拟 PDI，让 FA2 更新，按 FA1 收集。
- **证据** 失败后的 job 状态为 `failed`，Run 产物仍为 `pdi_ready`，PDI hash 仍为旧值，RDC 已写入新时钟。未生成 PDI 的 package job 仍为 `completed`，产物 `frontend_ready`。FA1 查询返回 `RA0_MB0_FA2.pdi`。模拟文件只验证选择和状态逻辑，历史真实 PDI 独立验证了工件存在。
- **影响** 发布过期或错逻辑分区的镜像，混用不相关的 PDI、CFG、STA/IO 报告。物理槽位重定向还要求核验 CFG 指向正确的逻辑 PDI 与板卡映射。
- **建议** 每次运行使用唯一 attempt 目录，完整记录输入和前置阶段签名。按本次通过的 strategy/逻辑分区与 CFG 内容收集工件。以匹配的 PDI/CFG、必要报告、门槛和哈希完成发布。旧产物可按历史构建 ID 查询。
- **回归** T13 覆盖失败/取消重跑、dry run、缺/损坏 PDI 或 CFG、多分区/策略和时钟变更后的 resume。验证输出集合和 publish 的归属，避免以单个最新文件代表多 FPGA 镜像。

### R14 · 同名 genvar 作用域错误 · High

- **位置** [analyzer.py:526](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:526)、[transformer.py:69](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:69)、[transformer.py:485](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/transformer.py:485)。
- **问题及根因** 选择条件只保留 genvar 文本和 index。嵌套循环的内层 `i` 遮蔽外层 `i`，同一表达式无法用两个未限定的 `i` 表示两层作用域。
- **复现** `changed_name_nested_shadow`。使用两个同名 `genvar i` 的独立作用域，选 `top.g[0].h[1].u`，其它三个槽位 Keep。
- **证据** 两边都能由严格 slang elaboration，生成条件等价于 `i == 0 && i == 1`。目标仍绑定 `leaf`，post-check 报目标应为 Dummy，并计为 0。
- **影响** 多层 lane/CPU cluster 常用 generate，目标未替换会影响原型资源或选定配置。R04 的准入缺口使错误 Run 仍可继续。
- **建议** 使用语义作用域和参数化选择身份。严谨的 generate 重写优先，暂时无法表达的 shadowing/数组组合在验证时拒绝。
- **回归** T14 比较同名/不同名、非零/降序索引、负索引、全部 Dummy、同语句多实例与选择组合。

### R15 · Tie-off 的运行契约缺少检查 · Medium

- **位置** [validator.py:47](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/validator.py:47)、[analyzer.py:299](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:299)、[dummy_gen.py:159](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:159)。
- **问题及根因** 规则仅验证正则和非空字符串，表达式在生成模块作用域重解析。原 body localparam 可能被移掉。控制宏 `FPGA_CENTER_NO_DUMMY_TIE` 显式禁用 tie。当配置仍显示期望 tie 时，post-check 通过而缺少有效驱动信息。
- **复现** `localparam_tie` 令原 leaf body 含常量 `IDLE`，Tie `y=IDLE`。`guard` 定义禁用宏并给目标配置 `y='1`。
- **证据** 前者生成严格检查报 undeclared `IDLE`。后者生成结构检查、Verilator lint/compile PASS，TB 观察 y=0 并因预期 1 失败。在 Verilator 中 0 是这份仿真观察，4-state 无驱动值待专测。
- **影响** 复位、ready/valid、credit、多位 idle 和 inout 状态可能影响 Keep 逻辑。编译状态无法证明预期 tie 已生效。
- **建议** 对每个生效实例检查规则命中、表达式类型/依赖和展开后的驱动。明确报告禁用宏和未命中规则。默认 tie 仅用于明确接受其行为的边界，生产使用经过验证的接口契约。
- **回归** T15 覆盖头和 body localparam、package 常量、规则优先顺序、无匹配、无驱动、clock/reset 与 protocol idle、4-state inout `'z`。

### R16 · 同一 Run 的 VPS 启动竞争 · High

- **位置** [rtl_backend.py:1215](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1215)、[rtl_backend.py:1284](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1284)、[rtl_backend.py:1287](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1287)。
- **问题及根因** 检查已有活动 job 和插入新 job 分属两个临界区，中间有读取 Dossier、组装配置等工作。状态机按 Run 定位同一个 VPS 目录。
- **复现** 两线程同时调用同一 `start_vps_build`，在读取 Dossier 处设 barrier，worker 由测试桩挂起以验证提交条件。
- **证据** 两个不同 job 被接收，均为 running，`vps_dir` 相同。测试只实证 admission race。[并发复现日志](/tmp/fpga-rtl-review.JfBoLL/vps-race.log)
- **影响** 同目录的准备脚本、work lib、状态、日志和工件可能交叉写入。一方 cancel 也无法证明另一方未继续改写该目录。
- **建议** 原子地检查并登记 job，建立持久化 lease 和 attempt 专属目录，取消与重试绑定 attempt 身份。
- **回归** T16 两个请求同一 Run，仅一方获 job 或共享同一个幂等 job。不同 Run 可以并行，服务重启、取消、重复提交也应保持产物归属。

## 支持边界和待验证项

### L01 · Interface/ref、instance array、macro/include 改写 · Medium · 已确认不支持

- **位置** [analyzer.py:124](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:124)、[analyzer.py:621](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/analyzer.py:621)、[validator.py:170](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/validator.py:170)。
- **描述及根因** 当前改写器依赖父模块中可编辑的实例语句和普通端口契约。modport/ref、实例数组切片、宏扩展声明、include 文件声明和未解析定义需要语义改写或显式黑盒契约。
- **复现与证据** `interface_target` 原设计含 `bus.out` 端口，slang 识别 interface 实例和模块，选择模块回 `UNSUPPORTED_CONSTRUCT / INTERFACE_PORT`。现有 [analyzer 能力测试](/home/rvsilicon.cn/yang.su/fpga_center/tests/test_rtl_engine.py:253) 及 [validator 测试](/home/rvsilicon.cn/yang.su/fpga_center/tests/test_rtl_engine.py:363) 覆盖目标标记和拒绝规则。独立的正向案 `interface_keep` 只 Dummy 一个普通叶子，其 modport 祖先保留 interface 端口，对照输出 `(1,1) → (1,0)`。
- **影响、建议、回归** 产品应展示能力矩阵和具体路径。为 interface/ref 或 instance array 设计专用契约前保持有诊断的拒绝。T17 覆盖 interface/modport、ref、单/多维 instance array、宏 inst 和 include inst，验证无产物以及相邻未被选中的使用方式可保留。

### L02 · 真实程序层级引用和 wrapper 的兼容性 · High · 已确认不支持

- **位置** [dummy_gen.py:199](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/dummy_gen.py:199)、[verifier.py:117](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:117)。
- **描述及根因** 插入 `g_vN.u_impl` 改变真实层级。软件查找函数可以沿内部 wrapper 归一化用于审计的路径，外部 SystemVerilog 层级引用仍按实际路径解析。
- **复现与证据** `generated_xmr` 原设计中 `assign y=g[0].u.observed` 引到 Keep 实例内网。Dummy `g[1].u` 触发 wrapper，生成 slang 抛 `could not resolve hierarchical path name 'observed'`。关联的 bind、defparam、force、断言和 XDC hierarchy selector 需专项验证。
- **影响、建议、回归** 增量调试、DFT、约束、TB 和级联 IP 可能依赖真实路径。改写前建立引用索引，拒绝未处理的跨边界引用，或在保留层级的改写与受控参考迁移之间明确可验证的合同。T18 覆盖 RTL XMR、TB bind/force、defparam 和 XDC `get_cells/get_pins`。

### U01 · VCS 兼容性与四态行为 · Medium · 未验证假设

- **位置** [verifier.py:886](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:886)、[verifier.py:914](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:914)。
- **描述及原因** 源码构建 VCS 一步编译/elab 及可选 simv，依赖本机 `VCS_BIN` 或 PATH 和有效许可。同一 profile 下 VCS 的库和编译单元、警告政策、4-state X/Z、断言和退出码尚缺实测。
- **复现与证据** 用 [工具探测](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:63) 核对 VCS，审查主机返回 unavailable。现有验证由 pyslang 和 Verilator 完成，VCS 结论限于源码所示命令。
- **影响、建议、回归** 签核需要目标版本的真实 VCS 编译/elab、全树和功能对照。T19 在有授权的本机工具环境跑 SOC1/SOC2、X/Z/reset、mixed library、`defparam/bind`、超时和 TB fail 的负向对照。

### U02 · 当前版本的完整 VPS/Vivado 与板上签核 · High · 未验证假设

- **位置** [vps_flow.py:364](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:364)、[vps_flow.py:1280](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/vps_flow.py:1280)、[fpga_backend.py:1764](/home/rvsilicon.cn/yang.su/fpga_center/fpga_backend.py:1764)。
- **描述及原因** 当前版编译到新 PDI 的证据停在前端，历史 PDI 和报告覆盖一份特定 SOC2 续跑构建。报告 hook 使用 `catch`，还需以映射后的设计、IO、时钟、报告完整性验证时序和硬件适配。
- **复现与证据** 新建 SOC2 Run 用当前 `redanalyze/redcomp` 跑至 RDC。analyze 通过，license checkout 失败。历史 PDI/CFG 实物与记录一致。该次审查以本地历史和命名空间隔离实验为证据范围。
- **影响、建议、回归** 每个 release attempt 应有完整阶段链、约束对象检查/STA/DRC、可追溯 CFG 与板卡验证记录。T20 跑无旧目录的单槽/多槽新鲜构建，对代表性板卡/外设使用经过授权的 smoke 和功能脚本。

### U03 · Verify 并发隔离 · Medium · 疑似风险

- **位置** [rtl_backend.py:1100](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1100)、[rtl_backend.py:1146](/home/rvsilicon.cn/yang.su/fpga_center/rtl_backend.py:1146)、[verifier.py:753](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:753)、[verifier.py:908](/home/rvsilicon.cn/yang.su/fpga_center/rtl_engine/verifier.py:908)。
- **描述及原因** 后端可为同一 Run 启动多个 Verify job，并传入同一个 work directory。Verilator 模式可重建 `sim_build`，VCS 使用固定 `vcs_build`，Run 记录仅保存最后写入的结果。
- **复现与证据** 代码明确显示目录共用和删除操作。实际交错需要 T21 并发两个不同 TB 或 elab/sim，分别在生成 filelist、编译和读取日志位置设 barrier。R16 的执行证据只覆盖 VPS。
- **影响、建议、回归** 可能发生错配日志、过期可执行文件和最后写入覆盖。为每个 job 分配隔离目录、绑定 input digest 与 result ID，检验两次输出和状态均可追溯。

## 覆盖判断

当前正向证据适用于明确的普通模块、共享 RTL 文件、命名实例和标准 generate 组合。已覆盖的值参数、头部 localparam、package/typedef、宏条件、正常 sibling Keep 的组合见 T00。真 SoC 进入发布门槛前，仍需丰富位宽/类型/端口校验、预处理依赖、移植性和 CDC/RDC 约束验证。实施优先级和释放条件见 [RTL_IMPROVEMENT_ROADMAP.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_IMPROVEMENT_ROADMAP.md)。
