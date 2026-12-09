# Verilog/EDA `.f` Filelist 格式、语法与使用说明

## 1. 目的

`.f` 文件通常称为 **filelist、选项文件或命令文件**。它把一次 RTL 编译需要的源文件路径和编译选项集中保存，供 VCS、RedComp/redanalyze 等工具通过 `-f` 或 `-F` 读取。

它不是 IEEE Verilog/SystemVerilog 标准定义的语法文件，也不是可直接执行的 shell 脚本。具体支持的选项和路径规则由读取它的 EDA 工具决定。

在当前 VP1902 项目中，filelist 用于：

1. 保存 RTL、SystemVerilog、IP stub/model 的文件清单。
2. 控制文件读取顺序。
3. 设置 Verilog 宏定义。
4. 设置 include 搜索路径。
5. 设置模块库目录和库文件扩展名。
6. 嵌套其它 filelist，复用 full-chip、FPGA model、vendor library 和 testbench 清单。
7. 区分 FPGA 综合/实现与 VCS 仿真的输入集合。

## 2. 当前工程中的使用位置

### 2.1 RedComp 综合前端

```bash
redanalyze -work work -sv -mfcu \
  -f ../filelist/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f
```

随后由 RedComp 的 `rtlc → condition → qualify → part → ... → wrap → spnr` 使用展开后的设计。

### 2.2 VCS 仿真

当前 retry08 的仿真入口清单包括：

```text
retry08.test_top.f
retry08.tb_uvm_smoke.f
retry08.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_sim.f
```

典型 VCS 命令形式为：

```bash
vcs -sverilog -f test_top.f -f tb_uvm_smoke.f <其它编译选项>
```

实际构建必须使用 retry08 的 `env.sh`、Makefile/脚本和完整选项，不能只凭上述简化命令重建当前结果。

## 3. 文件基本结构

filelist 是按文本解析的参数集合。常见形式为每行一个参数：

```text
+define+G_FPGA
+define+SYNTHESIS
+incdir+$DESIGN_HOME/rtl/include
+libext+.v+.sv
-y /tool/vendor/library
-f $DESIGN_HOME/filelist/full_chip.fpga_syn.f
$DESIGN_HOME/fpga/rtl/FPGA_TOP.v
$DESIGN_HOME/fpga/rtl/FPGA_SUBMODULE.v
```

空行用于提高可读性。当前工程使用 `//` 注释：

```text
// 这是注释
//-f /path/to/disabled_filelist.f
```

被注释的行不会成为编译输入。其它工具可能还支持 `#`，但不能在没有确认工具规则时混用。

路径中最好避免空格、制表符和特殊字符。引号或反斜杠能否保护空格取决于具体工具，不应假定所有工具一致。

## 4. 常用语法

### 4.1 宏定义：`+define+`

```text
+define+G_FPGA
+define+SYNTHESIS
+define+VP1902_PCIE
+define+U0_OSR_PQC_DUMMY
```

作用相当于 Verilog 预处理指令：

```verilog
`define G_FPGA
`define SYNTHESIS
`define VP1902_PCIE
```

带值宏的常见形式为：

```text
+define+DATA_WIDTH=32
```

对应：

```verilog
`define DATA_WIDTH 32
```

宏会影响 `ifdef/ifndef` 和条件编译，可能改变实际设计内容。不能为了消除编译错误而随意增加 dummy 宏。

### 4.2 Include 目录：`+incdir+`

```text
+incdir+$DESIGN_HOME/rtl/include
+incdir+/tool/Synopsys/SYN/U-2022.12/dw/sim_ver/
```

用于查找：

```verilog
`include "definitions.vh"
```

多个目录可分行书写。部分工具也接受：

```text
+incdir+dir1+dir2
```

但当前工程主要采用每个 `+incdir+` 一个目录的形式。

`+incdir+` 只增加搜索目录，不会自动编译该目录下的所有文件。

### 4.3 直接源文件

```text
$DESIGN_HOME/fpga/rtl/FPGA_TOP.v
$DESIGN_HOME/fpga/rtl/FPGA_SUBMODULE.v
/path/to/ip_model.sv
```

这些文件会作为编译输入被读取。

通常：

- `.v`：Verilog 源文件。
- `.sv`：SystemVerilog 源文件。
- `.vh/.svh`：include 头文件，通常通过 `+incdir+` 和 `` `include `` 使用，而不是无条件单独编译。
- IP stub：仅提供模块接口；不能替代最终实现 DCP。

### 4.4 库扩展名：`+libext+`

```text
+libext+.v
+libext+.v+.sv+.vlib+.vgp
```

它与 `-y` 模块库目录配合使用，定义按模块名搜索文件时使用的扩展名。

### 4.5 模块库目录：`-y`

```text
-y /tool/Synopsys/SYN/U-2022.12/dw/sim_ver/
-y /tool/Xilinx/2025.1/2025.1_REL2/data/verilog/src/xeclib
```

当设计引用了尚未解析的模块时，工具可在这些目录中按模块名和 `+libext+` 规则查找定义。

`-y` 不等于无条件编译目录下的全部文件。

### 4.6 嵌套 filelist：`-f` 与 `-F`

```text
-f $DESIGN_HOME/filelist/full_chip.fpga_syn.f
-f $DESIGN_HOME/fpga/model/fpga_model.fpga_syn.f
-F $DESIGN_HOME/rtl/itg/verilog/dummy/dummy_module.F
```

两者都用于读取另一个 filelist。

在常见 Synopsys 风格工具中，主要差异是嵌套文件内相对路径的解析基准：

- `-f`：通常按当前工作目录或工具既定上下文解析。
- `-F`：通常将嵌套清单中的相对路径重定位到该清单所在目录。

RedComp/redanalyze 的具体行为应以当前版本手册为准。不要互换 `-f` 和 `-F`，除非已经验证所有嵌套路径仍然指向同一文件。

当前清单多数嵌套目标使用绝对路径，因此 `-f/-F` 对这些目标本身没有路径差异，但目标文件内部的相对路径仍可能受影响。

### 4.7 环境变量

```text
$DESIGN_HOME/fpga/model/fpga_model.fpga_syn.f
$SMOKE_HOME/filelists/test_top.f
$RED_HOME/partitioner/hdl/red_vip/vuart/RED_VUART.v
```

当前参考配置：

```text
DESIGN_HOME=/home/xutao.qiang/RV9200V100/DE0.8.2/design
```

证据：`meta/build_env.mk:1`。

环境变量必须在工具读取 filelist 前正确设置。打包 filelist 不等于打包其引用的 RTL。

## 5. 文件顺序和作用域

文件顺序可能影响：

- SystemVerilog package 在导入前是否已编译；
- typedef、parameter、macro 和 include 的可见性；
- 模块解析和重复定义报告；
- 编译单元内的声明可见性。

`redanalyze` 命令中的 `-mfcu`、VCS 的编译单元选项以及宏的作用范围均由工具规则决定。不要假设宏永远只在下一个文件中有效，也不要假设它一定跨所有文件有效；应以编译日志和预处理结果为准。

顶层模块不是由 `.f` 中“第一个文件”自动可靠决定的。当前 RedComp 流程明确使用：

```tcl
set_top_module FPGA_TOP
```

## 6. 综合与仿真 filelist 的区别

### `fpga_syn.f`

用于综合/实现前端，通常包含：

- `SYNTHESIS`、`G_FPGA` 等宏；
- FPGA 顶层和生产 RTL；
- IP 前端 stub；
- 可综合 FPGA model；
- 平台所需的库声明。

### `fpga_sim.f`

用于功能仿真，通常包含：

- `FPGA_SIM` 等仿真宏；
- 行为级 IP 和 vendor simulation model；
- Xilinx XPM、glbl、VIP 等模型；
- 与 testbench 连接所需的设计文件。

### testbench filelist

例如：

- `test_top.f`：仿真顶层、全局宏、assertion 和 checker。
- `tb_uvm.f`：UVM 环境和 vendor VIP。
- `tb_uvm_smoke.f`：在 UVM 环境上增加 Link-Up smoke monitor。
- `vp1902_sim_sources.f`：VP1902 PHY 的实际仿真模型和依赖。

仿真清单不能未经审核直接用于 PDI 综合；综合 stub 也不能代替功能仿真模型。

## 7. 当前 PCIe 与 ETH filelist 的实际差异示例

### ETH 综合入口

`eth.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f` 使用：

```text
+define+VP1902_XGMAC
+define+U0_CDNS_PCIEX1_DUMMY
```

并引用 XGMAC/ETH 相关 wrapper。

### PCIe 综合入口

`pcie.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f` 使用：

```text
+define+VP1902_PCIE
```

不再定义 `U0_CDNS_PCIEX1_DUMMY`，并加入：

```text
/run_db.../rtl/loopback/cdns_torrent_phy_x4_pcs_wrap.v
+incdir+$DESIGN_HOME/fpga/model/pciex1_fpga/rtl
$DESIGN_HOME/fpga/model/pciex1_fpga/fpga/pcie_gen3_xpcs_if.v
/home/yang.su/F_104/PCIE_PRJ/pipe_adapter/release/pcie_phy_236_1_stub.v
```

因此，ETH 与 PCIe 两个同名 filelist 不能互相覆盖。本包用 `eth.` 和 `pcie.` 前缀区分。

## 8. 当前打包的依赖关系

### 8.1 综合主链

```text
pcie.single...fpga_syn.f
  ├── dummy_module.F
  ├── full_chip.fpga_syn.f                 # 原始 DESIGN_HOME 版本
  ├── fpga_model.fpga_syn.f
  │     └── mem_fpga_flist.f
  └── PCIe/ETH wrapper及IP stub源文件

eth.single...fpga_syn.f
  ├── dummy_module.F
  ├── full_chip.fpga_syn.f
  └── fpga_model.fpga_syn.f
        └── mem_fpga_flist.f
```

ETH 镜像目录还保存一份 `full_chip.fpga_syn.f`，其 SHA256 与原始 DESIGN_HOME 版本不同，因此本包单独保存为：

```text
eth_mirror.full_chip.fpga_syn.f
```

### 8.2 retry08 仿真主链

```text
retry08.test_top.f
  ├── script_macro.f
  └── retry08.single...fpga_sim.f
        ├── dummy_module.F
        ├── vcs_run.full_chip_eth.fpga_sim.f
        ├── fpga_model.fpga_sim.f
        │     └── mem_fpga_flist.f
        ├── flist.fpga_syn.F
        └── vp1902_sim_sources.f

retry08.tb_uvm_smoke.f
  └── tb_uvm.f
        └── script_macro.f
```

`flist.fpga_syn.F` 原路径是指向 `flist.fpga_sim.F` 的符号链接；包中保存的是其实际文本内容。

## 9. 本包中的 filelist 清单

| 打包文件名 | 用途 |
|---|---|
| `eth.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f` | ETH 参考综合入口 |
| `eth.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_sim.f` | ETH 参考仿真入口 |
| `eth_mirror.full_chip.fpga_syn.f` | ETH 镜像目录保存的 full-chip 综合清单 |
| `pcie.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_syn.f` | 当前 PCIe 综合入口 |
| `full_chip.fpga_syn.f` | 原始 DESIGN_HOME full-chip 综合清单 |
| `full_chip.fpga_sim.f` | 原始 DESIGN_HOME full-chip 仿真清单 |
| `fpga_model.fpga_syn.f` | FPGA 综合模型清单 |
| `fpga_model.fpga_sim.f` | FPGA 仿真模型清单 |
| `dummy_module.F` | dummy 模块集合 |
| `xgmac_4lane.f` | XGMAC 四 lane 仿真模型集合 |
| `mem_fpga_flist.f` | TSMC FPGA memory model 集合 |
| `retry08.single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback.fpga_sim.f` | retry08 PCIe 仿真设计入口 |
| `retry08.tb_uvm_smoke.f` | retry08 UVM smoke 环境入口 |
| `retry08.test_top.f` | retry08 test_top/checker 入口 |
| `retry08.full_chip_eth.fpga_sim.f` | retry08 目录保存的 full-chip 仿真清单 |
| `vcs_run.full_chip_eth.fpga_sim.f` | retry08 主清单实际引用的 vcs_run full-chip 清单 |
| `flist.fpga_syn.F` | PCIEx1 FPGA model 清单，原文件为符号链接 |
| `vp1902_sim_sources.f` | VP1902 PHY 仿真源和模型集合 |
| `tb_uvm.f` | UVM/VIP 基础环境 |
| `script_macro.f` | 仿真脚本宏和公共设置 |

每个打包文件的完整原始路径见：

```text
FILELIST_SOURCES.tsv
```

## 10. 使用与修改检查清单

### 使用前

- [ ] 设置正确的 `DESIGN_HOME`、`SMOKE_HOME`、`RED_HOME` 等变量。
- [ ] 确认工具版本和命令选项与当前工程一致。
- [ ] 确认嵌套 filelist 和直接 RTL 文件均存在且可读。
- [ ] 区分综合、仿真和 testbench 清单。
- [ ] 不覆盖同名但内容不同的 ETH/PCIe filelist。

### 修改后

- [ ] 检查新增文件路径、include 和库目录。
- [ ] 检查宏是否意外 dummy 掉真实功能模块。
- [ ] 检查是否发生模块重复定义或意外黑盒。
- [ ] 重新运行 analyze/编译及后续受影响的流程。
- [ ] 保存编译日志和实际消费的 filelist。
- [ ] 修改综合 filelist 后重新执行 RedComp/SPnR，旧 PDI 不会自动更新。

## 11. 常见问题

| 问题 | 优先检查 |
|---|---|
| `Cannot open file` | 环境变量、相对路径基准、嵌套 `-f/-F`、文件权限 |
| `Include file not found` | `+incdir+` 和 include 文件名 |
| `Undefined module` | 源文件是否列入、`-y/+libext+`、是否被 dummy 宏排除 |
| `Duplicate module` | 主清单和嵌套清单是否重复包含不同版本 |
| 仿真通过了错误配置 | 宏、IP model、filelist 是否来自同一 retry |
| 修改 filelist 后结果没变 | 是否重新编译，实际构建是否读取了另一份同名文件 |
| 打包后仍无法独立构建 | 本包只收集 filelist，外部 RTL/vendor library 仍需原路径或额外打包 |

## 12. 限制说明

本包收集了当前提供及主动嵌套使用的 `.f/.F` 文件，但没有把其引用的全部 RTL、VIP、vendor library 和工具安装复制进来。因此它是 **filelist 审计包**，不是完全自包含的可重建工程。

文件内容保持原样，原始路径未被重写；这样可用于追溯实际构建，但换机器或换目录后需要重新建立路径映射。
