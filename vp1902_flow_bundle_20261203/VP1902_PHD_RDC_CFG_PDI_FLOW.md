# VP1902 PHD、RDC、CFG、PDI 与 FPGA 槽位完整流程

## 1. 目的与适用范围

本文说明 Siemens Veloce proFPGA CS / RedComp 环境中，VP1902 设计从硬件描述、RTL 端口约束、RedComp 前端、Vivado SPnR、PDI 生成到 redrun 下载的完整流程，并重点回答：

1. `hardware.phd`、RDC、CFG 和 PDI 各自负责什么。
2. RTL 顶层端口如何映射到 FPGA 封装引脚。
3. `RA0_MB0_FA1`、FA1/FB1/FB2、`fpga_id` 和 `job_id` 有什么关系。
4. 如何通过修改 RDC 改变 IO 位置并重新生成 PDI。
5. 每个阶段需要哪些输入、产生哪些输出、应检查什么。

本文依据当前服务器上的实际文件和日志整理，不把推测当作已验证事实。

## 2. 参考目录

ETH 参考工程：

```text
ETH_PROJ=/home/yang.su/.kimi-code/task-runs/vp1902_xgmac_mirror_20261112_01/work/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback_20260923_203801
ETH_RUN=$ETH_PROJ/run
```

当前 PCIe 实现目录：

```text
PCIE_RUN=/run_db.nobkup/RV9200V100/netflow/ysu/PCIE/pcie_vp1902_pdi_build/run_eth_min_pcie_20261201/pdi_run_retry05
```

PCIe PHY 原始交付包：

```text
PHY_PKG=/home/yang.su/F_104/PCIE_PRJ/pipe_adapter
```

注意：

- ETH 参考工程保持只读。
- 修改 RDC 或 RTL 时应在新的隔离工作区执行，不覆盖已验收的 PDI 和日志。
- 下文中的 `$ETH_RUN`、`$PCIE_RUN` 是文档缩写；执行命令前先设置相应环境变量或替换为完整路径。

## 3. 核心概念

| 名称 | 作用 | 使用阶段 |
|---|---|---|
| `board.tcl` | 定义 Rack、Motherboard、FPGA 槽位和扩展板 | BoardGen 输入 |
| `hardware.phd` | 完整硬件数据库：模块、器件、连接器、协议、引脚和电压 | RedComp 编译期 |
| `*.fpga_syn.f` | RTL/IP/filelist 编译清单 | redanalyze |
| `rv9200.rdc` | 顶层端口、时钟、复位到硬件资源的约束 | RedComp 编译期 |
| `redcomp.tcl` | RedComp 主设置：顶层、PHD、RDC、任务和 hook | RedComp 全阶段 |
| `wrap_settings.tcl` | 注册 Vivado pre-link/post-link Tcl 和后端 XDC | wrap/SPnR |
| XDC | Vivado 物理位置、IO、时钟和时序例外 | Vivado 后端 |
| DCP | 已综合/实现的 IP 或设计检查点 | link_design/SPnR |
| MEM | GT Quad 等 IP 的初始化数据 | DCP/link/PDI |
| `*.red22.cfg` | redrun 运行配置：槽位、PDI、电压、时钟、扩展板 | configure/download |
| PDI | VP1902 用户 FPGA 配置镜像 | download |
| `job_id` | 运行时预约/会话标识 | redrun/scheduler |

最重要的区分：

```text
PHD/RDC 决定“RTL 信号接到哪个物理引脚”。
CFG/location 决定“PDI 下载到哪一块 FPGA”。
PDI 文件名不决定实际下载槽位。
fpga_id/job_id 不等于 VP1902 器件型号。
```

## 4. 端到端流程图

```text
board.tcl
   │ BoardGen
   ├── hardware.phd
   ├── profpga_cs_project.cfg
   └── boardgen logs
          │
          ▼
RTL/filelist + redcomp.tcl + rv9200.rdc + hardware.phd
          │
          ├── redlib/redmap/redanalyze
          ├── rtlc/rtldbgen/condition/visualizer
          ├── qualify/part/split/tbuild/route/edit/wrap
          │
          ▼
生成的 SPnR Tcl、wrapper、XDC、IP/DCP/MEM 输入
          │
          ├── pre-link / link_design / post-link audit
          ├── opt_design / place_design / route_design
          ├── STA / DRC / IO / GT / MEM 检查
          │
          ▼
        PDI
          │
          ├── redcomp package outputs
          ├── hardware.red22.cfg
          ├── minimal_hardware.red22.cfg
          └── alt_FA2/FA3/FB1/FB2/FB3...cfg
                     │
                     ▼
        redrun configure -cfg ... -location ...
                     │
                     ├── 选择物理槽位
                     ├── 申请 reservation
                     └── 生成 redrun_profpga_temp.cfg
                                  │
                                  ▼
                         download → run/debug
```

## 5. 所需文件清单

### 5.1 设计和流程输入

| 文件 | 当前示例 | 是否必需 | 作用 |
|---|---|---|---|
| RTL 顶层及子模块 | `$ETH_PROJ/rtl/` 或当前 PCIe RTL 树 | 必需 | 用户设计 |
| 综合 filelist | `$ETH_PROJ/filelist/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f` | 必需 | redanalyze 的源文件顺序、include 和 define |
| `board.tcl` | `$PCIE_RUN/board.tcl` | 必需 | 定义 RA0/MB0/FA1 和扩展板 |
| `hardware.phd` | `$PCIE_RUN/hardware.phd` | 必需 | RedComp 查询硬件资源 |
| `rv9200.rdc` | `$PCIE_RUN/rv9200.rdc` | 必需 | RTL 端口到 PHD 协议引脚映射 |
| `redcomp.tcl` | `$PCIE_RUN/redcomp.tcl` | 必需 | 主流程设置 |
| `wrap_settings.tcl` | `$PCIE_RUN/wrap_settings.tcl` | 按流程必需 | 注册后端 Tcl/XDC hook |
| `Makefile` | `$PCIE_RUN/Makefile` | 推荐 | 已验证的阶段入口 |
| `probe.tcl` | `$PCIE_RUN/probe.tcl` | 可选 | RedComp 调试探针 |
| `force.tcl` / `tie.tcl` | `$PCIE_RUN/` | 可选 | 强制值或 tie-off；需严格审核 |
| `pnr_settings.tcl` | `$PCIE_RUN/` | 项目相关 | 后端实现设置 |
| `comp_settings.tcl` | `$PCIE_RUN/` | 项目相关 | 编译设置 |

`redcomp.tcl` 中的关键关联：

```tcl
set_top_module FPGA_TOP
set_phd_file ./hardware.phd
set_rdc_file rv9200.rdc
source wrap_settings.tcl
```

证据：`redcomp.tcl:62,99,105,146`。

### 5.2 PCIe PHY 相关输入

| 文件 | 作用 |
|---|---|
| `$PHY_PKG/pcie_phy_236_1.v` | PHY wrapper/集成 RTL |
| `$PHY_PKG/release/pcie_phy_236_1.dcp` | 实际实现用 PHY 检查点 |
| `$PHY_PKG/release/pcie_phy_236_1_stub.v` | 前端黑盒声明，不能代替实现 DCP |
| `$PHY_PKG/release/fb1_pipe_phy_gt_quad_0_0.mem` | GT Quad 初始化数据 |
| `$PHY_PKG/fb1_pipe_phy_gt.xdc` | GT/REFCLK 等物理约束 |
| PHY pre-link/post-link Tcl | DCP 重插、MEM 绑定和实现后审计 |

必须检查最终生成的 `RA0_MB0_FA1.spnr.tcl` 实际读取了哪些 Tcl、DCP、XDC 和 MEM。不能仅凭源目录中存在某个文件就认定它进入了 PDI。

### 5.3 生成文件，不应当作源文件随意修改

```text
run/boardgen/outputs/
run/redcomp.out/
run/redcomp.out/redcomp/input_settings/rv9200.rdc
run/redcomp.out/part/outputs/part_assignments.rdc
run/redcomp.out/spnr/.../RA0_MB0_FA1.spnr.tcl
run/redcomp.out/outputs/*.red22.cfg
run/redcomp.out/outputs/generated_bitstreams/*.pdi
redrt.out/redsm/outputs/redrun_profpga_temp.cfg
```

修改应优先回到源 `board.tcl`、源 RDC、源 Tcl 或源 XDC，再重新生成。

## 6. 阶段 0：准备工具环境

参考环境为：

- Siemens VPS/RedComp：2025.3_1，build 5859307。
- 后端 Vivado：2025.1 REL2。
- PCIe PHY 可使用 Vivado 2024.2 预生成，再以后端兼容的 DCP 集成。
- 使用项目批准的 tcsh 环境和许可证设置，不替换用户 shell 启动文件。

参考环境文件：

```text
$ETH_PROJ/env.csh
```

执行前确认：

```bash
which redboardgen
which redanalyze
which redcomp
which redrun
which vivado
```

版本和许可证必须与实际日志一致；不要因为本机存在多个 Vivado/VPS 版本而混用未经验证的组合。

## 7. 阶段 1：BoardGen 生成 PHD

### 7.1 输入

`board.tcl` 当前定义：

```tcl
add_rack -index 0
add_motherboard -rack 0 -index 0
add_fpga -rack 0 -mb 0 -name FA1 -rev 2

add_eb -rack 0 -mb 0 -fpga FA1 -name DDR4_1 \
  -model EB-V0-XCVP-DDR4-SODIMM-L-R1 -connector TH2V0
add_eb -rack 0 -mb 0 -fpga FA1 -name DEBUG \
  -model EB-V0-DEBUG-R1 -connector TB1V0
add_eb -rack 0 -mb 0 -fpga FA1 -name SERDES \
  -model EB-V0-SERDES-R1 -connector TB2V0
```

含义：

```text
RA0       = Rack 0
MB0       = Motherboard 0
FA1       = 逻辑 FPGA 槽位
TH2V0     = DDR4 扩展板连接器
TB1V0     = DEBUG 扩展板连接器
TB2V0     = SERDES 扩展板连接器
```

### 7.2 执行

参考 BoardGen 日志记录的工具为 `redboardgen`，在 `run` 目录读取默认 `board.tcl`：

```bash
cd "$PCIE_RUN"
redboardgen
```

如当前工具版本的默认输入规则不同，应先查看 `redboardgen -help` 和项目原流程，不要猜测参数。

### 7.3 输出和检查

```text
boardgen/outputs/hardware.phd
boardgen/outputs/profpga_cs_project/profpga_cs_project.cfg
boardgen/outputs/profpga_cs_project/profpga_cs_project.bpr
boardgen/outputs/profpga_cs_project.tcl
boardgen/reports/boardgen.log
```

参考 `boardgen.log:16-19` 显示：

```text
Tcl → profpga_cs_project.cfg → hardware.phd
PHD hierarchy validation succeeded
PHD custom rules validation succeeded
```

PHD 中的 VP1902 身份：

```xml
<instance name="FA1">
  <moduleRef name="FM-CS-XCVP1902-R2"/>
  ...
</instance>
```

见 `hardware.phd:3837-3848`；封装引用 `XCVP1902VSVA6865` 见 `hardware.phd:713-714`。

## 8. 阶段 2：RTL analyze

在 `run` 目录执行：

```bash
redlib work
redmap work work
redanalyze -work work -sv -mfcu \
  -f ../filelist/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f
```

作用：

1. 建立 RedComp work library。
2. 映射 work library。
3. 按 filelist 顺序读取 RTL、include、宏和 IP 声明。
4. 检查语法和基础展开问题。

filelist 必须指向当前设计，而不是误用旧 ETH 或旧 VCS filelist。

## 9. 阶段 3：RedComp 前端任务

参考流程按顺序执行，任何一步失败都应先停止并检查日志：

```bash
redcomp -task rtlc       -settings redcomp.tcl
redcomp -task rtldbgen   -settings redcomp.tcl
redcomp -task condition  -settings redcomp.tcl
redcomp -task visualizer -settings redcomp.tcl
redcomp -task qualify    -settings redcomp.tcl
redcomp -task part       -settings redcomp.tcl
redcomp -task split      -settings redcomp.tcl
redcomp -task tbuild     -settings redcomp.tcl
redcomp -task route      -settings redcomp.tcl
redcomp -task edit       -settings redcomp.tcl
redcomp -task wrap       -settings redcomp.tcl
```

各阶段作用：

| 阶段 | 作用 | 重点检查 |
|---|---|---|
| `rtlc` | RTL 编译和展开 | 顶层、黑盒、未解析模块、多驱动 |
| `rtldbgen` | 生成 RTL 数据库 | 数据库是否成功生成 |
| `condition` | 设计条件处理和优化 | 常量、时钟、复位和连接转换 |
| `visualizer` | 生成可视化/连接数据库 | 只作辅助，不替代连接检查 |
| `qualify` | 可综合性、时钟、端口和约束检查 | PHD/RDC 路径、时钟定义、探针 |
| `part` | 分区和 FPGA 资源分配 | 是否分配到预期 RA0_MB0_FA1 |
| `split` | 拆分和路径/探针分配 | 端口、debug 和跨区连接 |
| `tbuild` | 生成后续构建输入 | false-path、构建数据完整性 |
| `route` | RedComp 前端 route 数据 | 不是 Vivado 最终布线 |
| `edit` | 生成/编辑 wrapper 数据 | 用户设计与基础设施边界 |
| `wrap` | 生成 FPGA wrapper 和 SPnR 输入 | 实际 Tcl/XDC/DCP/MEM 清单 |

可单独检查 RDC 解析：

```bash
redcomp -task rdc -settings redcomp.tcl
```

但该命令不能替代完整 PDI 重建。

## 10. PHD 与 RDC 的 IO 映射机制

### 10.1 RDC 标准格式

```tcl
set_port_assignment [get_ports <RTL顶层端口>] \
  -protocol_instance_pin [get_hw_protocol_instance_pins \
  {<FPGA逻辑名>/<协议实例层级>/<协议引脚>}] \
  -iostandard <电平标准>
```

完整映射链：

```text
RTL顶层端口
  ↓ RDC set_port_assignment
PHD协议实例/协议引脚
  ↓ protocolInstanceMapping
INTERNAL索引
  ↓ connectorPort
FPGA PACKAGE_PIN
```

不要在 RDC 中直接写：

```tcl
# 不推荐，不是当前 RedComp RDC 的端口映射方式
set_property PACKAGE_PIN E55 [get_ports PAD_GP_IO0]
```

### 10.2 当前 PCIe GPIO 示例

当前 `$PCIE_RUN/rv9200.rdc:99-102`：

| RTL端口 | 协议引脚 | PHD索引 | FPGA引脚 | 板级功能 |
|---|---|---:|---|---|
| `PAD_GP_IO0` | `pcie1_pwren` | 213 | E55 | PWREN |
| `PAD_GP_IO1` | `pcie1_perst` | 243 | C54 | PERST_N |
| `PAD_GP_IO2` | `pcie1_prsnt2` | 252 | D54 | PRSNT_N |
| `PAD_GP_IO3` | `pcie1_clkreq` | 242 | D55 | CLKREQ_N |

例如：

```tcl
set_port_assignment [get_ports PAD_GP_IO0] \
  -protocol_instance_pin [get_hw_protocol_instance_pins \
  {RA0_MB0_FA1/RA0_RA0_MB0_FA1_SERDES_EB-V0-SERDES-R1_PCIE1/pcie1_pwren}] \
  -iostandard LVCMOS12
```

PHD 证据：

- `pcie1_pwren → INTERNAL 213`：`hardware.phd:7260-7263`。
- `INTERNAL 213 → E55`：`hardware.phd:2119`。
- `TB2V0` 连接器定义：`hardware.phd:1991`。

因此：

```text
PAD_GP_IO0 → pcie1_pwren → INTERNAL 213 → TB2V0/E55
```

### 10.3 PCIe GT 和 REFCLK

当前 RDC 的 GT 资源映射位于 `rv9200.rdc:144-152`：

```text
PAD_X4_PMA0_CLK_P/N → MGT_REFCLK/mgt_refclk_0_p/n
PAD_X4_TXP/N_LN1    → PCIE1/pcie1_txp0/n0
PAD_X4_RXP/N_LN1    → PCIE1/pcie1_rxp0/n0
```

未使用的 lane 可明确 `-disconnect`，但必须与 RTL 和 Gen1 x1 配置一致。

GT Quad 的 `GTYP_QUAD_S2X0Y1` LOC 属于 PHY/XDC 后端约束，不能用普通 LVCMOS IO 的方式处理。

### 10.4 复位示例

当前参考 RDC 使用：

```tcl
create_reset -name RST -clock PAD_OSC_XIN [get_ports PAD_RSTN] -active low
```

复位定义与 IO 位置分配是不同操作；不要为了修改引脚而随意改变现有复位架构。

## 11. 如何通过 RDC 修改 IO 位置

### 步骤 1：确认目标引脚在 PHD 中有合法资源

查清目标引脚的：

- 协议实例名；
- 协议引脚名；
- INTERNAL 索引；
- 连接器；
- 电压和 IOSTANDARD；
- 是否已被其它顶层端口占用。

如果目标引脚没有 PHD 协议资源，应回到 BoardGen/硬件描述处理，不能在 RDC 中凭空创建物理引脚。

### 步骤 2：修改源 RDC

仅演示语法：若将 `PAD_GP_IO0` 从 E55 改到 C54，可将协议引脚改为：

```tcl
set_port_assignment [get_ports PAD_GP_IO0] \
  -protocol_instance_pin [get_hw_protocol_instance_pins \
  {RA0_MB0_FA1/RA0_RA0_MB0_FA1_SERDES_EB-V0-SERDES-R1_PCIE1/pcie1_perst}] \
  -iostandard LVCMOS12
```

这不是建议的 NVMe 功能映射，因为 C54 原本是 PERST_N。

### 步骤 3：解决旧资源占用

原占用 C54 的 `PAD_GP_IO1` 必须：

- 移到其它合法资源；
- 或明确 `-disconnect`；
- 或按真实板级功能重新规划。

禁止两个顶层端口同时占用同一个 PHD 物理资源。

### 步骤 4：检查 RDC

```bash
redcomp -task rdc -settings redcomp.tcl
```

检查：

```text
redcomp.out/redcomp/input_settings/rv9200.rdc
redcomp.out/part/outputs/part_assignments.rdc
RedComp日志中的资源冲突、无效路径和IO电压错误
```

### 步骤 5：重新执行受影响的前端和 SPnR

已有 PDI 不会随文本修改自动变化。应重新执行受影响的 RedComp 前端、wrap 和 SPnR，生成新的 PDI。

### 步骤 6：最终 Vivado 验证

```tcl
report_io -file reports/io.rpt
get_property PACKAGE_PIN [get_ports {PAD_GP_IO0}]
get_property IOSTANDARD  [get_ports {PAD_GP_IO0}]
```

同时检查最终 DRC、时序、未约束端口和实际 PDI 哈希。

## 12. 阶段 4：wrap、Vivado link 和 SPnR

### 12.1 wrap 的作用

`wrap_settings.tcl` 可注册：

```tcl
add_vivado_command_files -task pnr -phase pre-link ...
add_vivado_command_files -task pnr -phase post-link ...
add_backend_constraint_files -task pnr ...
```

这些输入用于：

1. 读取真实 IP/DCP/XDC/MEM。
2. 执行用户 IP OOC 或 DCP 重插。
3. 完成顶层 `link_design`。
4. 检查黑盒、GT 实例、MEM scope 和接口连接。
5. 加入用户物理和时序约束。

文件名可能保留历史名称，例如 `pre_link_xgmac.tcl`；实际功能必须看文件内容和生成的 SPnR Tcl，不能仅凭文件名判断。

### 12.2 SPnR

```bash
redcomp -task spnr -settings redcomp.tcl
```

SPnR 生成的 Vivado 流程包括：

```text
pre-link
→ link_design
→ post-link audit
→ opt_design
→ place_design
→ 必要的 phys_opt_design
→ route_design
→ post-route STA/DRC/IO/GT/MEM 检查
→ write_device_image / PDI
```

当前 PCIe 成功策略目录：

```text
$PCIE_RUN/redcomp.out/spnr/RA0_MB0_FA1/tag_spnr/strategy_route_x2/
```

最终 PDI：

```text
$PCIE_RUN/redcomp.out/spnr/RA0_MB0_FA1/tag_spnr/strategy_route_x2/RA0_MB0_FA1.pdi
```

必须检查实际报告，不能只用 `redcomp` 或 Vivado exit=0 判断成功。

## 13. 阶段 5：输出收集和打包

标准打包：

```bash
redcomp -package outputs
```

如果已完成实现但 outputs 尚未生成，可先执行：

```bash
redcomp -update_outputs
redcomp -package outputs
```

主要输出：

```text
redcomp.out/outputs/generated_bitstreams/RA0_MB0_FA1.pdi
redcomp.out/outputs/hardware.red22.cfg
redcomp.out/outputs/minimal_hardware.red22.cfg
redcomp.out/outputs/nobitstream.minimal_hardware.red22.cfg
redcomp.out/outputs/alt_FA2_minimal_hardware.red22.cfg
redcomp.out/outputs/alt_FA3_minimal_hardware.red22.cfg
redcomp.out/outputs/alt_FB1_minimal_hardware.red22.cfg
redcomp.out/outputs/alt_FB2_minimal_hardware.red22.cfg
redcomp.out/outputs/alt_FB3_minimal_hardware.red22.cfg
redcomp.out/outputs/system.vfe
redcomp.out/outputs/clock_info_runtime.dat
redcomp.out/outputs/metadata/
```

用途：

- `hardware.red22.cfg`：完整硬件配置。
- `minimal_hardware.red22.cfg`：精简运行配置。
- `nobitstream...cfg`：不包含用户 bitstream 的配置。
- `alt_<slot>...cfg`：将同一实现结果重定向到其它兼容 FPGA 槽位。
- `system.vfe`：debug 工程。
- `clock_info_runtime.dat`：运行时时钟信息。

## 14. CFG 与 FPGA 槽位/编号

### 14.1 默认槽位编号

当前 MB-CS-6M-R1 输出 CFG 中的默认值：

| 物理槽位 | CFG字段 | 默认 `fpga_id` |
|---|---|---:|
| FA1 | `fpga_module_fa1` | 1 |
| FA2 | `fpga_module_fa2` | 2 |
| FA3 | `fpga_module_fa3` | 3 |
| FB1 | `fpga_module_fb1` | 4 |
| FB2 | `fpga_module_fb2` | 5 |
| FB3 | `fpga_module_fb3` | 6 |

这些是当前平台生成的默认值，不是 AMD VP1902 的通用编号规则。

### 14.2 为什么 FB2 CFG 仍引用 FA1 PDI

`alt_FB2_minimal_hardware.red22.cfg:40-62` 同时包含：

```text
fpga_module_fb2
fpga_id = 5
bitstream = "./generated_bitstreams/RA0_MB0_FA1.pdi"
```

含义：

- `fpga_module_fb2`：目标物理槽位为 FB2。
- `RA0_MB0_FA1.pdi`：编译时逻辑 FPGA 设计的产物名称。

PDI 文件名中的 FA1 不阻止其下载到 FB2，但目标 FPGA 模块、封装和实际板级硬件必须兼容。

### 14.3 静态 ID 与运行时 ID

需要区分：

1. 槽位名：FA1/FB1/FB2，决定物理位置。
2. CFG 默认 `fpga_id`：配置文件中的初始标识。
3. 运行时 `job_id/fpga_id`：configure 和 reservation 后实际使用的标识。

`job_id` 是预约/会话信息，不是另一个 FPGA 槽位名。不要通过简单修改 CFG 默认 `fpga_id` 来修复预约冲突。

## 15. 阶段 6：redrun configure、download 和 run

### 15.1 FA1 示例

进入 redrun 后：

```tcl
configure -cfg redcomp.out/outputs/hardware.red22.cfg \
  -system system0 -location RA0_MB0_FA1
download -v -t 900 -init_timeout 180
run
```

### 15.2 FB2 示例

```tcl
configure -cfg redcomp.out/outputs/alt_FB2_minimal_hardware.red22.cfg \
  -system system0 -location RA0_MB0_FB2
download -v -t 900 -init_timeout 180
run
```

这只是命令格式示例。真实下载前必须确认：

- 当前用户拥有目标槽位预约。
- 没有其它任务占用相同硬件。
- 目标槽位的扩展板、电压和时钟与 CFG 匹配。
- PDI 路径和 SHA256 与待测试产物一致。

### 15.3 configure 的实际作用

```text
用户CFG + -location
       ↓
选择物理FPGA槽位
       ↓
scheduler/reservation
       ↓
生成 redrt.out/redsm/outputs/redrun_profpga_temp.cfg
       ↓
download 读取生成的运行时CFG
```

实际 FB2 日志：

```text
configure ... -location RA0_MB0_FB2
Program user fpga 'rack_0.motherboard_0.Fb2'
with bitstream .../RA0_MB0_FA1.pdi
```

见 `fb2_pcie_deploy_retry03.console.log:89,178`。

同一次运行还出现：

```text
jobId 5
Update IDs (job_id = 5 motherboard_id = 0 fpga_id = 4)
for FPGA module 'rack_0.motherboard_0.Fb2'
```

见该日志 `105-106,182`。这证明运行时 ID 应以 configure 后生成的 CFG 和实际日志为准，不能只看原始 alt CFG。

## 16. 修改 RDC 后的完整检查清单

### 输入检查

- [ ] 修改的是源 `rv9200.rdc`，不是生成副本。
- [ ] 顶层端口名、方向和位宽正确。
- [ ] 协议实例路径与 PHD 完全一致。
- [ ] 目标资源未被其它端口重复占用。
- [ ] IOSTANDARD 与 PHD、连接器和板级电压一致。
- [ ] 未意外修改时钟、复位、JTAG、GT 或其它外设。

### RedComp 检查

- [ ] RDC task 无无效协议路径和资源冲突。
- [ ] qualify/part/split/wrap 全部完成。
- [ ] `input_settings/rv9200.rdc` 是预期版本。
- [ ] `part_assignments.rdc` 分配到预期 FPGA。
- [ ] 生成的 SPnR Tcl 读取了预期 Tcl/XDC/DCP/MEM。

### Vivado 检查

- [ ] `link_design` 无未解析单元和意外黑盒。
- [ ] `report_io` 中 PACKAGE_PIN/IOSTANDARD 正确。
- [ ] setup/hold、unconstrained paths 和 DRC 已检查。
- [ ] GT Quad 位置、REFCLK 和 MEM 绑定保持正确。
- [ ] route 完成，无 unrouted/conflict net。

### PDI 与硬件检查

- [ ] 新 PDI 来自本次修改后的最终 routed DCP。
- [ ] 保存 PDI 路径、大小和 SHA256。
- [ ] 使用与目标槽位匹配的 CFG。
- [ ] `configure -location` 指向预期 FA/FB 槽位。
- [ ] 检查 reservation 和运行时生成的 CFG。
- [ ] 不把 FPGA configuration successful 等同于 SoC/JTAG/PCIe 功能通过。

## 17. 常见错误和处理

| 现象 | 可能原因 | 正确处理 |
|---|---|---|
| RDC 找不到协议引脚 | 协议实例路径或端口名与 PHD 不一致 | 从 PHD 复制实际层级和名称 |
| 两个端口分配到同一引脚 | 旧 assignment 未移除 | 移动或 disconnect 旧端口 |
| 修改 RDC 后 PDI 引脚没变 | 只改了文本，没有重建 | 重跑受影响的前端和 SPnR |
| 想直接设置任意 PACKAGE_PIN | 引脚没有 PHD 协议资源 | 回到 BoardGen/硬件描述处理 |
| PDI 文件名是 FA1，但目标是 FB2 | 混淆编译名与运行槽位 | 使用 alt_FB2 CFG 和 `location RA0_MB0_FB2` |
| jobID 冲突 | reservation/scheduler 占用 | 处理预约，不随意增加 CFG 默认 fpga_id |
| 下载后出现 MIG/DDR feedback error | DDR 时钟、复位、校准或运行配置问题 | 按实际 feedback 调试，不归因于 PDI 文件名 |
| SPnR exit=0 | 只说明命令结束 | 继续检查 STA/DRC/IO/GT/MEM/PDI |
| 源目录存在 MEM | 不证明 MEM 已进入 PDI | 检查 DCP 属性、scope、实现数据库和最终镜像证据 |

## 18. 关键证据位置

| 内容 | 文件 |
|---|---|
| BoardGen 输入 | `$PCIE_RUN/board.tcl` |
| BoardGen 日志 | `$ETH_RUN/boardgen/reports/boardgen.log` |
| PHD | `$PCIE_RUN/hardware.phd` |
| RedComp 主设置 | `$PCIE_RUN/redcomp.tcl` |
| PCIe RDC | `$PCIE_RUN/rv9200.rdc` |
| RedComp 命令入口 | `$PCIE_RUN/Makefile` |
| 实际 SPnR Tcl | `$PCIE_RUN/redcomp.out/spnr/RA0_MB0_FA1/tag_spnr/strategy_route_x2/RA0_MB0_FA1.spnr.tcl` |
| 最终 PCIe PDI | `$PCIE_RUN/redcomp.out/spnr/RA0_MB0_FA1/tag_spnr/strategy_route_x2/RA0_MB0_FA1.pdi` |
| 运行 CFG | `redcomp.out/outputs/*.red22.cfg` |
| FB2 下载日志 | `/home/yang.su/.kimi-code/task-runs/eth_min_pcie_20261201_01/fb2_pcie_deploy_retry03.console.log` |

## 19. 最终原则

1. **BoardGen/PHD 定义硬件，RDC 选择硬件资源，Vivado 将选择固化到 PDI。**
2. **修改 IO 位置必须修改协议资源映射并重新实现，不是修改 PDI 文件名或 CFG 编号。**
3. **CFG 和 `configure -location` 决定运行槽位；静态 ID、运行时 ID 和预约 ID 必须分别理解。**
4. **同一个 PDI 能否跨槽位使用取决于 FPGA 模块和板级兼容性，而不是文件名。**
5. **最终验收必须基于实际消费文件、实现报告和运行日志，不能只凭文件存在或命令 exit=0。**
