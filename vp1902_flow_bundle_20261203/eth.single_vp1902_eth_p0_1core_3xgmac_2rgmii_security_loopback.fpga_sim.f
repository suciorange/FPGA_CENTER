+define+U0_VSI_NPU_DUMMY
+define+U0_CDNS_PCIEX1_DUMMY
+define+U0_CDNS_PCIEX2_DUMMY
+define+U0_CDNS_USBSSP_DUMMY
+define+U0_DWC_AHSATA_DUMMY
+define+U0_CDNS_SDEMMC_TOP_DUMMY
+define+U0_CDNS_XSPI_TOP_DUMMY
+define+U1_CDNS_USBSSP_DUMMY
+define+U2_CDNS_USBSSP_DUMMY
+define+U0_DW_GMAC_MTL_DUMMY
+define+U0_DW_RGMII_MTL_DMA_DUMMY
+define+G_FPGA
+define+PWP_G_FPGA
+define+FPGA_SIM
+define+G_FPGA_CPU_1_CORE
+incdir+/tool/Synopsys/SYN/U-2022.12/dw/sim_ver/
+define+VP1902_XGMAC
+libext+.v
-y /tool/Synopsys/SYN/U-2022.12/dw/sim_ver/
+incdir+$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/
//dummy file path
-F $DESIGN_HOME/rtl/itg/verilog/dummy/dummy_module.F

//efuse include file path
$DESIGN_HOME/rtl/ip/efuse_ctrl/efuse_cell/FPGA/TEF12FCLL128X32HD18_PHRM.v

//pvt_sensor  include file path
+incdir+$DESIGN_HOME/rtl/ip/moortec_pvt_controller/rtl/moortec_ip/mr74143/model/verilog
+incdir+$DESIGN_HOME/rtl/ip/moortec_pvt_controller/rtl/moortec_ip/mr74144/model/verilog
+incdir+$DESIGN_HOME/rtl/ip/moortec_pvt_controller/rtl/moortec_ip/mr74145/model/verilog

+incdir+$DESIGN_HOME/fpga/model

-f $DESIGN_HOME/filelist/full_chip.fpga_sim.f
-f $DESIGN_HOME/fpga/model/fpga_model.fpga_sim.f




//add by xutao.qiang 260731
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/gem_tx_decode.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/gem_tx_ts.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/pcsr_x_top.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/edma_csum.v
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/gem_rx_hsmac.v


$DESIGN_HOME/fpga/model/vp1902_xgmac/gem_gxl_wrap_clk_gen.v

//VP1902 XGMAC Serdes
/tool/Xilinx/2025.1/2025.1_REL2/data/ip/xpm/xpm_cdc/hdl/xpm_cdc.sv
-f $DESIGN_HOME/fpga/model/vp1902_xgmac/xgmac_4lane.f
-y /tool/Xilinx/2025.1/2025.1_REL2/data/verilog/src/xeclib
$DESIGN_HOME/fpga/single_vp1902_eth_p0_1core_3xgmac_2rgmii_security_loopback/rtl/XGMAC_4LANE_bufg_gt.v

















