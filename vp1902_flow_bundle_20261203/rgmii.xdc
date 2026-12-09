#Ethernet0
set_input_delay -clock [get_clocks clk_gmac0_rxc] -min 1.2 [get_ports PAD_RGMII0_RXD*]
set_input_delay -clock [get_clocks clk_gmac0_rxc] -max 5 [get_ports PAD_RGMII0_RXD*]
set_input_delay -clock [get_clocks clk_gmac0_rxc] -min 1.2 [get_ports PAD_RGMII0_RXDV]
set_input_delay -clock [get_clocks clk_gmac0_rxc] -max 5 [get_ports PAD_RGMII0_RXDV]

set_output_delay -clock [get_clocks clk_rgmii_txc] -min -0.900 [get_ports PAD_RGMII0_TXD*]
set_output_delay -clock [get_clocks clk_rgmii_txc] -max 0.900 [get_ports PAD_RGMII0_TXD*]
set_output_delay -clock [get_clocks clk_rgmii_txc] -min -0.900 [get_ports PAD_RGMII0_TXEN]
set_output_delay -clock [get_clocks clk_rgmii_txc] -max 0.900 [get_ports PAD_RGMII0_TXEN]
#Ethernet1
set_input_delay -clock [get_clocks clk_gmac1_rxc] -min 1.2 [get_ports PAD_RGMII1_RXD*]
set_input_delay -clock [get_clocks clk_gmac1_rxc] -max 5 [get_ports PAD_RGMII1_RXD*]
set_input_delay -clock [get_clocks clk_gmac1_rxc] -min 1.2 [get_ports PAD_RGMII1_RXDV]
set_input_delay -clock [get_clocks clk_gmac1_rxc] -max 5 [get_ports PAD_RGMII1_RXDV]

set_output_delay -clock [get_clocks clk_rgmii_txc] -min -0.900 [get_ports PAD_RGMII1_TXD*]
set_output_delay -clock [get_clocks clk_rgmii_txc] -max 0.900 [get_ports PAD_RGMII1_TXD*]
set_output_delay -clock [get_clocks clk_rgmii_txc] -min -0.900 [get_ports PAD_RGMII1_TXEN]
set_output_delay -clock [get_clocks clk_rgmii_txc] -max 0.900 [get_ports PAD_RGMII1_TXEN]

set_property CLOCK_DEDICATED_ROUTE BACKBONE [get_nets part/PAD_GMAC1_RXC_bufg]
set_property CLOCK_DEDICATED_ROUTE BACKBONE [get_nets part/PAD_GMAC0_RXC_bufg]

#set_property ALLOW_COMBINATORIAL_LOOPS TRUE [get_nets part/u0_DUT/u0_ncore_ace/p470/ioaiu_core_wrapper/ioaiu_core0/ioaiu_control/rtlc_int_n1091860]
#set_property ALLOW_COMBINATORIAL_LOOPS TRUE [get_nets part/u0_DUT/u0_ncore_ace/npu/ioaiu_core_wrapper/ioaiu_core0/ioaiu_control/rtlc_int_n387733]
#set_property ALLOW_COMBINATORIAL_LOOPS TRUE [get_nets part/u0_DUT/u0_ncore_gen_wrapper/p470/ioaiu_core_wrapper/ioaiu_core0/ioaiu_control/rtlc_int_n1163167]
#set_property ALLOW_COMBINATORIAL_LOOPS TRUE [get_nets part/u0_DUT/u0_ncore_gen_wrapper/p470/ioaiu_core_wrapper/ioaiu_core0/ioaiu_control/rtlc_int_n1317793]
