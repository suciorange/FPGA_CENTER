# FPGA Control Center RTL 改进路线图

2026-12-09 技术评审稿。目标是让每个可发布 FPGA 镜像能追溯至唯一 RTL/约束快照，并有证据证明改写命中准确、Keep 逻辑符合契约、时钟/复位和约束有效。实现以评审通过后的开发迭代为单位。本次交付为审查与回归设计。

## 优先级与交付依赖

| 阶段 | 主要工作及建议负责面 | 关闭条件 |
| --- | --- | --- |
| A · 正式构建准入 | 后端和 VPS。阻断假 PASS、未解析 IP、旧工件与错误槽位发布。 | 失败、宽松、过期、无产物或不匹配分区均拒绝正式构建/发布。 |
| B · 变换正确性 | RTL 引擎。修正实例 identity、形参类型和尺寸关系、generate 与真实层级引用。 | 已知行为反例均得到正确结果或在生成前被有诊断地拒绝。 |
| C · 可再现输入与约束 | RTL 引擎、约束和构建。统一 profile、依赖闭包、逐位约束、时序和复位检查。 | 原始与生成比较同一输入和有效编译配置，VPS 使用经审核的实际约束对象。 |
| D · EDA 与板上签核 | 验证和原型团队。执行目标 VCS、VPS/Vivado、新鲜 PDI 和代表性板级回归。 | 用新的 PDI/CFG 对和独立可追溯测试记录通过真实项目准入。 |

A 和 B 可并行推进。C 提供 B 的完整输入模型和 D 的可重放环境。正式发布依赖四阶段出口和项目签核。

## A · 正式构建准入

1. **区分扫描、近似 lint、严格校验、生产构建和发布。** 将带错误诊断、黑盒、未知输入闭包、截断树、缺端口契约或失败约束的 Run 标为仅可诊断。把输出权限绑定到输入摘要上的严格结论。VPS 默认消费实际 RTL 与已确认的实现模型，实验 lint shim 明确标记用途。涉及 R04、R05、R09、R10。验收使用 T04、T05、T09、T10。
2. **为每个 VPS attempt 记录输入、工具、起始阶段和前置产物。** 每次 attempt 使用独立目录，原子登记同一 Run 的活动 job。只有阶段签名全同才允许复用明确指定的前置产物。构建失败、取消、部分阶段或 dry run 按各自状态处理。涉及 R13、R16。验收使用 T13、T16。
3. **建立 PDI 集合与发布门槛。** 按本尝试的逻辑分区及策略生成 PDI/CFG/报告清单。核对 CFG 引用、物理重定向板型、PDI 摘要和项目 timing/DRC 结果后才标记可发布。历史成功构建以独立 ID 显示，保存新约束后明确显示本次尚待重建。处理手动 attach、tarball 和 `push-image` 三个入口。涉及 R04、R13。验收用 T13 及 D 阶段真实打包。

## B · 保持实例边界和 RTL 语义

1. **统一结构化实例身份。** 从 elaborator 保留每个有效作用域、generate/array index、转义段、声明 identity 和稳定句柄。UI 可显示可读路径。持久化和 API 验证使用无歧义 ID，同时识别旧规则的多义性。涉及 R01、R14。验收用 T01、T14。
2. **将接口契约从第一份模块元数据提升到每个 elaborated instance。** 值形参、类型形参、localparam 依赖、packed/unpacked 形状、signedness、方向、interface/modport 和连接关系都有具体语义。non-ANSI 使用符号化头或按有效接口专门化，生成 wrapper 要转发值和类型。涉及 R02、R03、R15、L01。验收用 T02、T03、T15、T17。
3. **按 elaborated instance 的语义决定改写目标。** 清楚处理嵌套或同名 genvar、同语句多实例、package/宏及共享 RTL 源。建立跨层引用清单。无法保证 bind、XMR、defparam 和外部约束实际名称的改写需有诊断地拒绝。涉及 R07、R14、L02。验收用 T07、T14、T18。
4. **完整对比逻辑树和真实层级。** 重新 elaboration 原始与生成设计，自预期清单推导允许差异。核对所有路径、实际变体、消失的后代、端口/参数、连接、Dummy tie 与 CDC/reset cut。对关键 Keep 路径运用差分仿真或等价性质。涉及 R01–R04、R11、R15。验收用 T00–T04、T11、T15。

## C · 编译输入和约束一致性

- **单一编译 profile。** 规范化 source/library/include/define、tool-specific option、编译单元、top 参数和 cwd。为 slang、Verilator、VCS、RedAnalyze 生成工具专用命令并记录实际生效配置。源映射保留引用文件与预处理来源，必要时禁用 rewrite。涉及 R06–R08。验收用 T06–T08、T19。
- **可校验的源依赖闭包。** 解析嵌套清单、已命中 header、共享包、库、黑盒模型和约束 hook。使用不可变副本、内容寻址或可追溯只读快照，核验每阶段 digest。剪枝以后再次做严格全深度分析和功能 diff。涉及 R05、R07、R09、R10。验收用 T05、T07、T09、T10。
- **时序和 IO 签核。** 明确项目批准的 clock relation、reset 域、开始/释放行为和允许的替代信号。基于真实 packed range 校验各 bit，检查 generated clock 和 I/O delay 的有效对象。对 RedComp 转换和 Vivado link 后的 clocks、pin assignments、timing exceptions 与未约束路径生成清单。涉及 R11、R12。验收用 T11、T12、T20。
- **让验证结果属于目标作业。** 每个 lint/sim 有唯一目录、命令、输入和日志，Dossier 按 ID 汇总。保存重试与取消的独立状态。涉及 U03。验收用 T21。

## D · EDA 与板上准入

1. **参考夹具。** 准确复现现有 SOC1/SOC2、扩展正负控制和对应的层级差异。以目标 VCS 版本验证类型、库、编译单元、四态、接口与 assert 行为。完成 U01/T19。
2. **全流程执行。** 使用空的 attempt 目录重新生成 SOC2 的至少一份单目标 Dummy 设计和一个含多分区的代表性设计。真实 RedAnalyze/RedComp/Vivado 从头运行到 PDI/CFG 和报告。以工具数据库检查有效时钟、被约束的物理 IO、时序/DRC 和真实层级。完成 U02/T20。
3. **板上证据。** 按经项目批准的 bitstream/CFG 映射，在隔离板卡窗口验证配置、时钟、复位、boot 和 Keep 侧协议。板卡选择和版本与发布记录一致。结果附带可复现的运行输入和日志。
4. **受控上线。** 逐项目发布支持矩阵，默认生产路径只覆盖通过 T17/T18 的组合。历史宽松项目继续提供有明确边界的探索性视图。按报告的 Critical 和 High 缺陷验证关闭证据，使用项目批准的 waiver 处理剩余可解释限制。

验收证据索引见 [RTL_REGRESSION_TEST_PLAN.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_REGRESSION_TEST_PLAN.md)，数据流参考 [RTL_PROCESSING_ARCHITECTURE.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_PROCESSING_ARCHITECTURE.md)，复现和影响见 [RTL_REVIEW_REPORT.md](/home/rvsilicon.cn/yang.su/fpga_center/RTL_REVIEW_REPORT.md)。
