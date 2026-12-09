+define+PWP_G_FPGA
+incdir+$DESIGN_HOME/sim_model/cdns_ddr4_hsphy/rtl/pi
+incdir+$DESIGN_HOME/sim_model/cdns_ddr4_hsphy/rtl/phy
+libext+.v+.sv+.vlib+.vgp
//+define+FPGA
+define+SINGLE_FPGA
+define+MAIN_MIG
+define+MM_WRAP
+define+VPS_FLOW
+define+mgc_n25q512a
/tool/Mentor/VPS/2022.12.2/partitioner/hdl/red_vip/axi_slave/axi4_slave_sm.sv
$DESIGN_HOME/fpga/model/axi2sram/axi2sram128lite.v
$DESIGN_HOME/fpga/model/model_vivado_prj/DYNAMIC_MMCM/rgmii_txclk_stub.v
//dynamic phase
$DESIGN_HOME/fpga/model/model_vivado_prj/DYNAMIC_MMCM/rx/mmcm_drp_controller.v
//XGMAC
$DESIGN_HOME/fpga/model/xgmac/clk_wiz_for_xgmac_stub.v
$DESIGN_HOME/fpga/model/xgmac/xgmac_serdes_bank220_wrapper_stub.v

//mem,io,pll fpga models
-f /library/TSMC/T12FFC/mem_cell/mem_fpga_flist.f
/library/TSMC/T12FFC/io/FPGA/io_fpga_model.v
/library/TSMC/T12FFC/ip/PLLTS12FFCLAFRACF/verilog/PLLTS12FFCLAFRACF_model/PLLTS12FFCLAFRACF_fpga_model.v
//Virtual UART
$RED_HOME/partitioner/hdl/red_vip/vuart/RED_VUART.v

//VP1902 XGMAC SERDES 
///home/yang.su/hs_xgmac_bak/VP1902_IP/XGMAC_4LANE_0718/XGMAC_4LANE_ex/XGMAC_4LANE_ex.ip_user_files/ip/XGMAC_4LANE/XGMAC_4LANE_stub.v

//VP1902 MMCM PHASE SHIFT
$DESIGN_HOME/fpga/model/model_vivado_prj/VP1902_DYNAMIC_MMCM/clk_wizard_1/clk_wizard_1_stub.v
$DESIGN_HOME/fpga/model/model_vivado_prj/VP1902_DYNAMIC_MMCM/top_phase_step.v
$DESIGN_HOME/fpga/model/model_vivado_prj/VP1902_DYNAMIC_MMCM/phase_step_controller.v

//VU19P PCIE SERDES
$DESIGN_HOME/fpga/model/model_vivado_prj/pciex1_serdes/managed_ip_project.gen/sources_1/ip/pcie_phy_236_1/pcie_phy_236_1_stub.v

//VP1902 1000M RGMII PHASE SHIFT
$DESIGN_HOME/fpga/model/vp1902_1000m_rgmii/vp1902_1000m_rgmii/vp1902_1000m_rgmii.gen/sources_1/ip/rgmii_1000m_phase_shift/rgmii_1000m_phase_shift_stub.v

//VP1902 PCIE RC
+incdir+/home/xutao.qiang/RV9200V100/DE0.8.2/design/fpga/single_vp1902_per_p5_1core_pciex1rc_2rgmii/vivado/project/pipe_fb1_sim.gen/sources_1/bd/fb1_pipe_phy/synth/
/home/xutao.qiang/RV9200V100/DE0.8.2/design/fpga/single_vp1902_per_p5_1core_pciex1rc_2rgmii/vivado/project/pipe_fb1_sim.gen/sources_1/bd/fb1_pipe_phy/synth/fb1_pipe_phy.v
