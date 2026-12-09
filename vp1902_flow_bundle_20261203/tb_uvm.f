/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/bench/global/macro.v
/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/bench/global/param.v
/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/common/itg_output/dv_code/vrfm_instance_hier.v
/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/common/itg_output/dv_code/irq_macro.v
/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/common/itg_output/dv_code/sys_memory_map.v
//script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/filelist/tb_uvm_base.f
  /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/bench/global/macro.v
  /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/bench/global/param.v
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/bfm/assert/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/bfm/assert/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/bfm/assert/clk_rstn_check.v
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/bfm/assert/prim_assert.sv
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/bfm/assert/utils_check.v
  +define+UVM_DISABLE_AUTO_ITEM_RECORDING
    +incdir+/tool/Synopsys/VCS/U-2023.03-SP2/etc/uvm/src
    /tool/Synopsys/VCS/U-2023.03-SP2/etc/uvm/src/uvm.sv
    +define+UVM_NO_DEPRECATED
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/common_ifs/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/common_ifs/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/common_ifs/common_ifs_pkg.sv
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_utils/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_utils/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_utils/stv_utils_pkg.sv
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_agt/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_agt/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_agt/stv_agt_pkg.sv
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_env/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_env/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_env/stv_env_pkg.sv
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_ral/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_ral/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_ral/stv_ral_pkg.sv
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/filelist/vip.f
      +define+UVM_PACKER_MAX_BYTES=1500000
      +define+UVM_DISABLE_AUTO_ITEM_RECORDING
      +define+SVT_AHB_DISABLE_IMPLICIT_BUS_CONNECTION
      +define+SVT_UVM_TECHNOLOGY
      +define+SVT_APB_PWDATA_WIDTH=32
      +define+SVT_APB_MAX_NUM_SLAVES_1
      +define+SVT_AXI_MAX_ID_WIDTH=20
      +incdir+/tool/Synopsys/VIP/2023.09/examples/include/sverilog
      +incdir+/tool/Synopsys/VIP/2023.09/examples/include/verilog
      +incdir+/tool/Synopsys/VIP/2023.09/examples/src/verilog/vcs
      +incdir+/tool/Synopsys/VIP/2023.09/examples/src/sverilog/vcs
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/bus_env/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/bus_env/.
    //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/bus_env/bus_agent/flist.F
      +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/bus_env/bus_agent/.
      /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/bus_env/bus_agent/bus_agent_pkg.sv
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/bus_env/bus_env_pkg.sv
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/env/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/env/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/env/chip_env_pkg.sv
//script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/filelist/tb.f
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/pcie_u0_x1_ep/filelist/flist.f
    +define+UVM_DISABLE_AUTO_ITEM_RECORDING
    //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/uvc/c/filelist/cadence_vip_common.f
      +define+DENALI_SV_VCS
      +define+VCS
      +define+DENALI_UVM
      +incdir+/tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv
      +incdir+/tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/verilog
      /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/denaliMem.sv
      +incdir+/tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/uvm/tl
      +incdir+/tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/hdl_interfaces/tl
      /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/denaliTl.sv
      /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/uvm/tl/cdnTlUvmTop.sv
    //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/pciex1_u0/env/pciex1_extra_apb_cfg/filst.F
      +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/pciex1_u0/env/pciex1_extra_apb_cfg/.
      /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/pciex1_u0/env/pciex1_extra_apb_cfg/pciex1_extra_apb_cfg_ral_pkg.sv
    //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_ral/flist.F
      +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_ral/.
      /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_ral/stv_ral_pkg.sv
    +incdir+/tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv
    /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/denaliMemSvIf.c
    /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/denaliMem.sv
    /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/denaliPcieSvIf.c
    /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/denaliPcie.sv
    +incdir+/tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/uvm/pcie
    /tool/Cadence/VIP/11.30.090/vipcat/tools/denali_64bit/ddvapi/sv/uvm/pcie/cdnPcieUvmTop.sv
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/pcie_u0_x1_ep/tb/dyn_pcie_rc_model_with_reset.v
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/pcie_u0_x1_ep/tb/dyn_pcie_monitor_with_reset.v
  +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/dpi
  +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test
  +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/test/base_test
  +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/bench/bench_top
  +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/../rtl
  +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/env/
  //script expand /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_utils/flist.F
    +incdir+/home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_utils/.
    /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/soctool/soctool/data/sim/verif-common/env/3.0/stv_utils/stv_utils_pkg.sv
  /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/project/verif/chip/bench/bench_top/bench_top.sv
  +define+G_FPGA
-f /home/yang.su/F_104/PCIE_PRJ/pcie_vp1902_smoke/staging/run/script_macro.f
