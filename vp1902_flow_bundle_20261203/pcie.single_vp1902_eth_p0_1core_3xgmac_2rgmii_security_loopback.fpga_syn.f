+define+U0_VSI_NPU_DUMMY
+define+U0_MACSEC_DUMMY
+define+U0_OSR_CE_DUMMY
+define+U0_OSR_PKE_DUMMY
+define+U0_OSR_PQC_DUMMY
+define+U0_CDNS_PCIEX2_DUMMY
+define+U0_CDNS_USBSSP_DUMMY
+define+U0_DWC_AHSATA_DUMMY
+define+U0_CDNS_SDEMMC_TOP_DUMMY
+define+U0_CDNS_XSPI_TOP_DUMMY
+define+U1_CDNS_USBSSP_DUMMY
+define+U2_CDNS_USBSSP_DUMMY
+define+G_FPGA
+define+PWP_G_FPGA
+define+G_FPGA_CPU_1_CORE
+define+VP1902_PCIE
+define+G_FPGA_RGMII
+define+SYNTHESIS 
+incdir+/tool/Synopsys/SYN/U-2022.12/dw/sim_ver/
+libext+.v
-y /tool/Synopsys/SYN/U-2022.12/dw/sim_ver/


$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/FPGA_TOP.v

+incdir+/run_db.nobkup/RV9200V100/netflow/ysu/PCIE/pcie_vp1902_pdi_build/run_eth_min_pcie_20261201/rtl_include
+incdir+$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/
//dummy file path
-F $DESIGN_HOME/rtl/itg/verilog/dummy/dummy_module.F

//efuse include file path
$DESIGN_HOME/rtl/ip/efuse_ctrl/efuse_cell/FPGA/TEF12FCLL128X32HD18_PHRM.v

-f $DESIGN_HOME/filelist/full_chip.fpga_syn.f
-f $DESIGN_HOME/fpga/model/fpga_model.fpga_syn.f
//modified by xutao.qiang 260911
/home/yang.su/.kimi-code/task-runs/vp1902_xgmac_mirror_20261112_01/work/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback_20260923_203801/gt_xgmac/outputs/XGMAC_4LANE_1_stub.v





//add by xutao.qiang 260731
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/gem_tx_decode.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/gem_tx_ts.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/pcsr_x_top.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/edma_csum.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/gem_rx_hsmac.v

//add by xutao.qiang,use 260817 macsec version
//-F $DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/macsec_260817/flist.fpga_syn.F

//use latest hnpa code
//-F /home/jingsi.li/projct/design_9200/rtl/ip/hnpa/flist.fpga_syn.F



//add by xutao.qiang,260818
//$DESIGN_HOME/fpga/model/vp1902_xgmac/gem_gxl_wrap_clk_gen.v

//add by xutao.qiang 260829 for rgmii delay
/home/xutao.qiang/RV9200V100/DE0.8.2/design/fpga/single_vp1902_per_p7_2core_rgmii_npu_phase_shift/rtl/MMCM_Global_buffer/Global_buffer/Global_buffer.gen/sources_1/ip/clk_wizard_1/clk_wizard_1_stub.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/RGMII/pwp_stdlib_dly_chain.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/RGMII/top_phase_step.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/RGMII/phase_step_controller.v

//XGMAC
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/XGMAC_4LANE_bufg_gt.v
//modified by xutao.qiang 260911
/home/yang.su/.kimi-code/task-runs/vp1902_xgmac_mirror_20261112_01/work/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback_20260923_203801/rtl/loopback/freq_meter.v
/run_db.nobkup/RV9200V100/netflow/ysu/PCIE/pcie_vp1902_pdi_build/run_eth_min_pcie_20261201/rtl/loopback/cdns_torrent_phy_x4_pcs_wrap.v
+incdir+$DESIGN_HOME/fpga/model/pciex1_fpga/rtl
$DESIGN_HOME/fpga/model/pciex1_fpga/fpga/pcie_gen3_xpcs_if.v
/home/yang.su/F_104/PCIE_PRJ/pipe_adapter/release/pcie_phy_236_1_stub.v
/home/yang.su/.kimi-code/task-runs/vp1902_xgmac_mirror_20261112_01/work/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback_20260923_203801/rtl/loopback/loopback_reset_gen.v
/home/yang.su/.kimi-code/task-runs/vp1902_xgmac_mirror_20261112_01/work/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback_20260923_203801/rtl/loopback/XGMAC_4LANE_example_top.v













