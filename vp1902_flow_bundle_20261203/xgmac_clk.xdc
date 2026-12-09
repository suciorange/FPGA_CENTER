set pcie_phy part/u0_DUT/u0_hsio_ss/u0_cdns_torrent_phy_x4_pcs/u_pcie_phy_236_1

set pclk_pin [get_pins -quiet $pcie_phy/phy_pclk]
if {[llength $pclk_pin] != 1} {
    error "PCIE_PCLK_PIN_COUNT [llength $pclk_pin]"
}
create_clock -name pcie_pclk_backend -period 8.0 $pclk_pin

set userclk_pin [get_pins -quiet $pcie_phy/phy_userclk]
if {[llength $userclk_pin] != 1} {
    error "PCIE_USERCLK_PIN_COUNT [llength $userclk_pin]"
}
create_clock -name pcie_userclk_backend -period 16.0 $userclk_pin

set_clock_groups -group [get_clocks PAD_OSC_XIN -include_generated_clocks] \
                 -group [get_clocks u0_pll_cpu_FPGA_REF_CLK -include_generated_clocks] \
                 -group [get_clocks u0_pll_sys_FPGA_REF_CLK -include_generated_clocks] \
                 -group [get_clocks PAD_JTAG_TCK -include_generated_clocks] \
                 -group [get_clocks PAD_RGMII0_RXC -include_generated_clocks] \
                 -group [get_clocks PAD_RGMII1_RXC -include_generated_clocks] \
                 -group [get_clocks clk_rgmii_drp -include_generated_clocks] \
                 -group [get_clocks PAD_X4_PMA0_CLK_P -include_generated_clocks] \
                 -group [get_clocks pcie_pclk_backend -include_generated_clocks] \
                 -group [get_clocks pcie_userclk_backend -include_generated_clocks] \
                 -group [get_clocks FPGA_SEC_10M -include_generated_clocks] \
                 -group [get_clocks FPGA_XGMAC_FREERUN_200M -include_generated_clocks] \
                 -asynchronous
