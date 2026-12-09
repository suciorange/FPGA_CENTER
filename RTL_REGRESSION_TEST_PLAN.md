# FPGA Control Center RTL 回归测试计划

日期 2026-12-09（Asia/Shanghai）。计划覆盖本次已执行的 SOC1/SOC2、合成夹具和模拟执行器，以及后续在有许可的 EDA 环境中补齐的验证。问题索引使用 [RTL_REVIEW_REPORT.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_REVIEW_REPORT.md) 的 R/L/U 编号。

## 执行入口与审查证据

在 FPGA Control Center 根目录执行下列命令。使用指定的 Python 入口以加载本地 pyslang。命名空间内启用 loopback 供临时 HTTP 测试使用。

```bash
unshare -Urn bash -c 'ip link set lo up && exec env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tests /usr/bin/python3.8 -B -m unittest -v test_rtl_engine test_rtl_api test_rtl_constraints test_vps_flow test_fpga_backend test_server'
unshare -Urn bash -c 'ip link set lo up && exec env PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3.8 -B -m unittest discover -s tests -p test_rtl_soc_regression.py -v'
```

已执行的独立复现脚本和日志仍在本机审查临时目录。脚本输出至同目录内的临时夹具目录。可用下列命令重跑结构差异、RTL 反例和模拟 VPS 状态机。真实前端以单独命令或 [SOC2 准备脚本](/tmp/fpga-rtl-review.JfBoLL/real-vps-smoke.py) 重跑，置于有适当许可的本机测试环境中。

```bash
review_dir=/tmp/fpga-rtl-review.JfBoLL
for script in soc-hierarchy-diff.py rtl-probes.py flow-probes.py reset-probe.py interface-keep.py vps-race.py; do
  unshare -Urn env "PYTHONPATH=$PWD" PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3.8 -B "$review_dir/$script"
done
```

本次反例脚本记录当前缺陷的实际行为，形成等价生产回归时应断言下文的「通过条件」。行为反例使用 `$fatal` 捕捉错误数据。入口反例以阶段调用次数检查构建门禁。具体原始脚本和输出见 [rtl-probes.py](/tmp/fpga-rtl-review.JfBoLL/rtl-probes.py)、[flow-probes.py](/tmp/fpga-rtl-review.JfBoLL/flow-probes.py)、[全树比较](/tmp/fpga-rtl-review.JfBoLL/soc-hierarchy-diff.log)、[模拟 VPS 证据](/tmp/fpga-rtl-review.JfBoLL/flow-probes.log) 和 [并发证据](/tmp/fpga-rtl-review.JfBoLL/vps-race.log)。

## 比较协议

1. 为每案冻结源文件、递归 filelist、header、依赖库、top、override、宏、编译单元、工具版本和输入摘要。原始与生成件使用各工具相同的有效编译配置。源路径改名、宏或参数变体变化须另建 profile。
2. 严格 elaboration 原始与生成设计，保存诊断与完整树。对每个节点记录结构化身份、声明 identity、实例类型、值/type 参数、参与尺寸/连接的 localparam、端口范围/符号/类型、连接对象以及时钟/复位角色。有预期变更时保存显式映射。
3. 根据独立的预期清单计算允许改变的 Dummy 边界和可删除的 proper descendants。先比对逻辑路径集合，再检查每个 Keep、Dummy 和重写祖先的契约。dispatch 可归一化时检查 wrapper 正好有预期的唯一 active 实现，同时单独检查真实 SystemVerilog/XDC 引用。宽松符号、未知或截断子树的任何 PASS 只能证明对应的近似检查。
4. 用同一 TB 或等价断言同时运行原版与生成版，驱动能区分 sibling 的刺激，覆盖高位、符号、复位 release、事件时序、协议、边界 tie 值。对批准的 cut 使用预期输出，对其它观测点比较原版。各案分别记录 compile exit、sim exit、oracle 日志、断言覆盖和关键行动/层级。设置一个错误 mask/错误 RTL 的负向控制。
5. 对约束在工具 link 后检查对象解析、逐位 IO 覆盖、求值后的有效时钟/时序例外和未约束路径。对 PDI 校验当前 attempt 的分区、策略、CFG 引用、尺寸、摘要、报告与完整工具阶段。失败、取消、部分阶段和 dry run 都有独立的预期状态。

## T00 · 现有 SOC 和扩展正对照

| 夹具 | 用例 | 本次行为结果 | 本次全树结果 |
| --- | --- | --- | --- |
| SOC1 | `baseline`、`uart_only`、`ddr_and_spi`、`all_leaves` | 4/4 TB 标记 PASS，baseline 加错 `+DUMMY_MASK=4` 则失败。 | 每案逻辑节点 7，Dummy 数分别为 0、1、2、6。 |
| SOC2 | `baseline`、`uart1_only`、`uart0_only`、`dma1_only`、`dma0_and_uart1`、`usb_only_same_source_file`、`pcs_only`、`all_leaves` | 8/8 TB 标记 PASS。 | 每案逻辑节点 17，Dummy 数为 0、1、1、1、2、1、1、11。两个部分 DMA 案原始生成树 19 节点，均有 2 个 dispatcher，归一化后 17。 |
| SOC2 | `parent_child_conflict` | 校验拒绝，`PARENT_CHILD_CONFLICT`。 | 目标生成阶段被拦截。 |
| 合成 `interface_keep` | modport 作为被特化父模块的接口端口，选择其一个普通叶子。 | 原始 `(1,1)`，生成 `(1,0)`。 | 原/生成均严格 elaboration，实际顶层对照路径和分支端口仍生效。 |
| 合成 `nested_positive` | 双层 generate，两个相同 bank，包类型、ANSI 头部 localparam、`+define+RTL_ON` 和共享源。 | 原 `k00/k11/d00/d11/shared` 为 `1a/1a/1a/1a/05`，生成 `1a/1a/1a/00/05`。 | 仅 `top.u_d.g[1].h[1].u` 生效为 Dummy。对照分支保持端口及功能。 |

用例定义与 TB 位于 `../soc_proj/SOC{1,2}/{expected/cases.json,tb/}`。运行方式见 [test_rtl_soc_regression.py](/home/rvsilicon.cn/yang.su/fpga_center/tests/test_rtl_soc_regression.py:24)。新增正向控制还应包含 `generate case`、无标签 generate 分支、只 Dummy 内部非叶子且被覆盖子树严格消失、另一 sibling 子系统的端口/行为保持。

## T01–T03 · 三个编译成功但功能出错的最小用例

### T01 · 转义标识符的身份唯一性（R01）

```systemverilog
module leaf(output wire y);
  assign y = 1'b1;
endmodule

module branch(output wire y);
  leaf v(y);
endmodule

module top(output wire nested_y, escaped_y);
  branch u(nested_y);
  leaf \u.v (escaped_y);
endmodule
```

原版断言 `(nested_y,escaped_y)==(1,1)`。生成版每次只选一个目标，分别要求 `(0,1)` 和 `(1,0)`，真实树两路径均存在且 API ID 唯一。本次以 `top.u.v` 选嵌套路径得到 `(0,0)`。加入端口与实例名中的转义括号、同名模块跨层次和持久化往返。

### T02 · Generate 中的 type parameter forwarding（R02）

```systemverilog
module leaf #(parameter type T = logic [3:0])
  (input T a, output T y);
  assign y = a;
endmodule

module top(input logic [7:0] a, output wire [7:0] y0, y1);
  typedef logic [7:0] wide_t;
  wire [7:0] ys[2];
  for (genvar i=0; i<2; ++i) begin : g
    leaf #(.T(wide_t)) u(a, ys[i]);
  end
  assign y0=ys[0];
  assign y1=ys[1];
endmodule
```

驱动 `8'haf`，原始输出 `(af,af)`。只 Dummy `top.g[1].u` 后，Keep 与 Dummy 外部/有效实现宽度均应为 8，预期 `(af,00)`，本次得到 `(0f,00)`。扩展为 package typedef、packed struct、positional type/value 混排和不同宽度的迭代覆盖。

### T03 · Non-ANSI + parameter/localparam 宽度（R03）

```systemverilog
module leaf(a, y);
  parameter W = 4;
  localparam X = W;
  input [X-1:0] a;
  output [X-1:0] y;
  assign y = a;
endmodule

module top(input [3:0] a4, input [7:0] a8,
           output [3:0] y4, output [7:0] y8);
  leaf #(.W(4)) u_keep(a4,y4);
  leaf #(.W(8)) u_dummy(a8,y8);
endmodule
```

驱动 `a4=4'h9, a8=8'ha5`。原始应为 `(9,a5)`，只 Dummy `top.u_dummy` 且 `y='1` 时应为 `(9,ff)`，本次得到 `(9,0f)`。加入 W=8 实例先出现、不同 index 范围和 signed/unsigned、不同比特排列、多维数组、named/positional 与 `defparam`（也参见 T18）。

## T04–T16 · 可执行缺陷矩阵

| 用例 | 夹具、操作与当前证据 | 持续回归通过条件 |
| --- | --- | --- |
| T04 · 严格结构及准入（R04） | 用 `UNDECLARED_VALUE` tie、无效/0 MHz clock 保存临时 Run。当前 VPS 模拟器收到 `analyze` 和 `rdc_check`。额外测试篡改生成 filelist 添加无关实例、删除 Keep、变更等宽连接和切口值。 | 完整路径集合、有类型的连接和 tie 状态能解释实际差异。失败 Run 明确标记，正式构建和发布时执行器获零调用。允许的诊断检查维持诊断状态。 |
| T05 · Blackbox/IP（R05） | Keep 的未知 IP 形如 `missing_soc_ip u(.a(a), .y(y))`。对比 strict/lenient，检查 Verilator 和 VPS 清单。当前 strict unknown，lenient PASS，VPS 自动追加 all-input 空定义。 | 正式构建阻止缺失需要的定义。允许的模型按显式 port/方向/型别/阶段/摘要验证。检查仍可识别 all-input 假模型、encrypted RTL、合法 DCP、真正被 Dummy 覆盖的缺失定义。 |
| T06 · 配置与编译单元（R06） | `if (USE_B) begin:gen_b ... end else begin:gen_a ... end`，加入 `-GUSE_B=1`，扫描当前显示 A，编译运行显示 B。再并行构造多单元/单单元、跨文件 define、重复 define、命名库和 `-f/-F` 分支。 | 每个支持的 profile 用相同的活动层级做选择和验证。不同 profile 的规则不混用。未知或跨工具不可映射的选项给出可定位错误。 |
| T07 · 预处理上下文（R07） | `rtl/top.sv` include 同目录 `mode.svh`，或在第一个模块前局部定义 `SZ` 供端口使用。当前生成件分别找不到文件/宏。加入两个同名 header、条件块、先 `undef` 后重定义、`default_nettype none`。 | 对每个使用点记录实际解析文件和宏定义。原始与生成 Keep 的预处理/值/类型一致，Dummy 头部的依赖正确追踪。 |
| T08 · 文件清单 round-trip（R08） | 使用 `"top file.sv"` 和裸 `-v top.sv` 两案。当前 writer 分裂 quoted path、保持已替换的 `-v` 并得到 `MODDUP`。加入 `-y` 顶层、带空格 include/宏值、路径覆盖、多层相对路径。 | 比较输入与重新读取的每一条 token、文件角色、成员顺序和依赖。有效顶层定义唯一，slang、Verilator、VCS/RedAnalyze 的选择相符。 |
| T09 · 保守剪枝（R09） | Keep `leaf kept[1:0](a,y)`，Dummy 独立的 `u_d`，启用 `prune_unused_sources`。当前 `kept.sv` 误删。加入共享 cell、4–6 层 UI 截断、接口/包和深层活动库定义。 | 有任何合法可达路径的源/库均保留，比较全深度树、诊断和功能。语义闭包证据不足时安全保留文件。 |
| T10 · 输入快照（R10） | 注册/生成临时项目，改同路径下的 RTL 从 `u` 为 `new_u`，对旧 Run 重跑并基于旧 ID 再选 `u`。当前 filelist 字节一致但旧 Run 树变化，缓存仍认为选择有效。 | 验证、VPS、PDI 均引用同一输入摘要。改动 RTL/header/.f/库/约束触发稳定快照或明确失效。重启和 rescan 保持摘要和选择身份一致。 |
| T11 · 时钟复位（R11） | `clk_a` 发射、`clk_b` 捕获、`rst_b_n` 只接捕获端。对比默认和带 hash 的 Dummy。另将产生 `reset_n=valid` 的模块 Dummy，Keep counter 原版数 3、生成停在 0。 | 提示不自动制定异步关系或错误 reset 域。识别两种 Dummy，阻止未经确认的关键 cut 或验证替代信号。扩展 clock gen/mux、gating、跨域 reset synch、负沿、启动序列。 |
| T12 · PHD/XDC/RDC（R12） | `bus[15:8]` 的合法/非法位选、整 bus 加 bit、单 bit 显式 pin 配合 disconnect、无效 generated clock 和 I/O delay。当前好地址被拒、坏地址通过，未覆盖位未断开，非法 timing 对象被渲染。 | 所有 bit 按实际 range 唯一覆盖。重复、空集合和未知 clock 报清楚。比较 preview/backend XDC 与 RDC 转换后的有效时钟，外部 XDC/Nets 查不到时阻止签核。 |
| T13 · PDI attempt 和发布（R13） | fake runner 第一次写 PDI，改时钟后令 spnr 失败。另测 package 成功退出但无 PDI，以及 FA2 更新、FA1 请求。当前旧 hash 仍 ready、空 package completed、选择 FA2。 | 失败/取消/dry-run 或过期预依赖无 publish eligibility。PDI 和 CFG/报告通过同 attempt 与逻辑分区映射。缺/mismatch 或校验记录不足时正确失败，旧成功构建仍能明确追溯。 |
| T14 · Generate selector（R14） | `for(genvar i...) begin:g for(genvar i...) begin:h ... end end`，选择 `g[0].h[1].u`。当前谓词含同一作用域的 i==0 和 i==1，目标仍为 leaf。 | 保留正确语义作用域并检查所有 4 个槽位和输出，或在生成前明确拒绝。加入间隔索引、降序、负索引、generate case、同语句多实例和多 variant。 |
| T15 · Tie 策略（R15） | 使用 body `localparam IDLE='1` 复现引用丢失。使用 `+define+FPGA_CENTER_NO_DUMMY_TIE` 配合 `y='1` 复现 tie-off 被条件编译移除。加入默认 `'0/'z`、unpacked、regex 优先、scope、空命中、ready/credit。 | 报告实际规则、语义和值。支持的表达式在目标作用域有类型/常量证据。禁 tie 宏与期望 tie 冲突应明确提示或阻止，测试四态高阻、X 传播和竞争。 |
| T16 · 并发 VPS 入口（R16） | 两并发 start 通过 barrier 同时跨过检查点。当前返回两个 running job，共享一份目录。加入阶段同写、取消重入和服务重启。 | 同 Run 单个有效 lease/idempotency key，阶段和状态按 attempt 原子持久化。不同 Run 可独立运行，重启和取消后无混写。 |

## T17–T21 · 扩展支持和签核

| 用例 | 验证工作 | 通过条件 |
| --- | --- | --- |
| T17 · 支持边界（L01） | interface/modport、parameterized interface、ref、instance array、`include` 和宏实例作为目标，然后把这些结构留在邻近的 Keep 路径。 | 未支持的目标/祖先在校验阶段给出精确路径和构造，已声称支持的 Keep 组合保持端口、连接和行为。覆盖单维/多维数组和负索引。 |
| T18 · 真实层级引用（L02） | 复现 `g[0].u.observed` 路径失效，扩展 bind target、defparam、TB XMR/force、调试 probe、XDC `get_cells/get_pins`。 | 有引用的改写保持有效实际路径，或提供受控迁移并在各工具重查解析对象。其余情况从验证入口拒绝。 |
| T19 · VCS 独立验证（U01） | 使用获授权的目标 VCS 版本复跑 T00、T01–T03、T05–T08、T11、T14、T15、T17、T18，加入 4-state X/Z、双向总线争用、reset release、强/弱 pull 和 SV 断言。 | 同一 profile 的 RTL 输入、层级/连接契约、负向失败和功能断言符合预期。保留编译/elab、simv、diagnostics 和退出值。 |
| T20 · 真实 VPS/Vivado/PDI 和板测（U02） | 在本地合法许可环境，用空 attempt 目录从 prepare 到 package，构建 SOC2 的 baseline、DMA 单实例 Dummy 和一个代表性多分区项目。再准备受控板级 smoke。 | 所有阶段和约束覆盖齐全，报告与最新逻辑分区匹配，按批准的板型/槽位验证启动/reset、时钟、IO 与 Keep 功能。需项目自定 timing/DRC 门槛及 PDI/CFG 归档证据。 |
| T21 · 并发 Verify（U03） | 同 Run 同时发起不同 TB 的 Verilator 仿真与 lint，及两个 VCS 作业。设 barrier 强制作业交错，尝试 timeout 和取消。 | 作业目录、命令、可执行文件、日志和结果均只属于对应验证输入和 job ID。Dossier 可定位历史结果，稳定解释当前状态。 |

## 运行层次与签核记录

- 日常本地层运行现有 79 项和所有可用的 T00–T18 合成夹具，保留 exact-path 树 diff 与行为结果。工具回归对诊断使用有理由的 allowlist，每个会改变行为的负向用例要求明确阻止或断言失败。
- 目标 EDA 层使用 T19、T20 锁定经授权的本机工具和版本。签核数据至少包含输入摘要、选中实例集合、编译/仿真配置、已批准的边界行为、RDC/XDC 对象覆盖、报告摘要和 PDI/CFG 映射。
- 代表性项目须至少有重复的 CPU 或 DMA 实例、参数化总线、interface/package、加密库或受控替代模型、跨域复位以及实际 FPGA IO 约束。规模用例应量测峰值内存、分析/生成时间、深度完整性及故障诊断，项目验收阈值由真实目标确定。
