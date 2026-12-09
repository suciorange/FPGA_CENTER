/* Auto-generated blackbox shims for Verilator elab/lint of lenient-elab designs */
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNDRIVEN */
/* verilator lint_off PINCONNECTEMPTY */
/* verilator lint_off WIDTHEXPAND */
/* verilator lint_off WIDTHTRUNC */
/* verilator lint_off MULTIDRIVEN */
/* verilator lint_off DECLFILENAME */

module DLY_UNIT (
  input wire A,
  input wire Y
);
endmodule

module Dmac (
  input wire HREADYOUT,
  input wire HRESP,
  input wire HRDATA,
  input wire HBUSREQDMACM1,
  input wire HBUSREQDMACM2,
  input wire HLOCKDMACM1,
  input wire HLOCKDMACM2,
  input wire HTRANSM1,
  input wire HTRANSM2,
  input wire HADDRM1,
  input wire HADDRM2,
  input wire HSIZEM1,
  input wire HSIZEM2,
  input wire HBURSTM1,
  input wire HBURSTM2,
  input wire HPROTM1,
  input wire HPROTM2,
  input wire HWRITEM1,
  input wire HWRITEM2,
  input wire HWDATAM1,
  input wire HWDATAM2,
  input wire DMACCLR,
  input wire DMACTC,
  input wire DMACINTERR,
  input wire DMACINTTC,
  input wire DMACINTR,
  input wire SCANOUTHCLK,
  input wire HCLK,
  input wire HRESETn,
  input wire HSELDMAC,
  input wire HWRITE,
  input wire HTRANS,
  input wire HADDR,
  input wire HSIZE,
  input wire HREADYIN,
  input wire HWDATA,
  input wire HGRANTDMACM1,
  input wire HGRANTDMACM2,
  input wire HREADYINM1,
  input wire HREADYINM2,
  input wire HRESPM1,
  input wire HRESPM2,
  input wire HRDATAM1,
  input wire HRDATAM2,
  input wire DMACBREQ,
  input wire DMACLBREQ,
  input wire DMACSREQ,
  input wire DMACLSREQ,
  input wire SCANINHCLK,
  input wire SCANENABLE
);
endmodule

module GTECH_FD2 (
  input wire D,
  input wire CP,
  input wire CD,
  input wire Q,
  input wire QN
);
endmodule

module GTECH_FD4 (
  input wire D,
  input wire CP,
  input wire SD,
  input wire Q,
  input wire QN
);
endmodule

module GTECH_NOR2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_NOT (
  input wire A,
  input wire Z
);
endmodule

module bc_2 (
  input wire capture_clk,
  input wire update_clk,
  input wire capture_en,
  input wire update_en,
  input wire shift_dr,
  input wire mode,
  input wire si,
  input wire data_in,
  input wire data_out,
  input wire so
);
endmodule

module cdns_async_fifo;
endmodule

module cdns_qspi_flash_ctrl_blk (
  input wire n_preset,
  input wire pclk,
  input wire n_hreset,
  input wire hclk,
  input wire ref_clk,
  input wire n_ref_rst,
  input wire interrupt,
  input wire psel,
  input wire penable,
  input wire pwrite,
  input wire paddr,
  input wire pwdata,
  input wire prdata,
  input wire pready,
  input wire pslverr,
  input wire hready_in,
  input wire hsel,
  input wire htrans,
  input wire haddr,
  input wire hwrite,
  input wire hsize,
  input wire hburst,
  input wire hwdata,
  input wire hrdata,
  input wire hresp,
  input wire hready_out,
  input wire indrd_drtype,
  input wire indrd_drlast,
  input wire indrd_drvalid,
  input wire indrd_drready,
  input wire indrd_datype,
  input wire indrd_davalid,
  input wire indrd_daready,
  input wire indwr_drtype,
  input wire indwr_drlast,
  input wire indwr_drvalid,
  input wire indwr_drready,
  input wire indwr_datype,
  input wire indwr_davalid,
  input wire indwr_daready,
  input wire sclk_out_div,
  input wire mi0,
  input wire mo0,
  input wire mi1,
  input wire mo1,
  input wire mi2,
  input wire mo2_wpn,
  input wire mi3,
  input wire mo3_hold,
  input wire n_mo_en,
  input wire n_ss_out,
  input wire sclk_dlyd_i,
  input wire sram_cs,
  input wire sram_we,
  input wire sram_re,
  input wire sram_add,
  input wire sram_do,
  input wire sram_di
);
endmodule

module dwc_mipi (
  input wire TESTCLK,
  input wire TESTCLR,
  input wire TESTDIN,
  input wire TESTDOUT,
  input wire TESTEN,
  input wire bytes_en,
  input wire clk_data,
  input wire csi2_resetn,
  input wire csi_data,
  input wire data_en,
  input wire data_type,
  input wire dphy_rstz,
  input wire dvalid,
  input wire ecc,
  input wire end_frame,
  input wire erresc_0,
  input wire erresc_1,
  input wire erresc_2,
  input wire erresc_3,
  input wire errsoths_0,
  input wire errsoths_1,
  input wire errsoths_2,
  input wire errsoths_3,
  input wire errsotsynchs_0,
  input wire errsotsynchs_1,
  input wire errsotsynchs_2,
  input wire errsotsynchs_3,
  input wire fpclk,
  input wire header_en,
  input wire hsync,
  input wire hvalid,
  input wire interrupt,
  input wire ipi_embedded,
  input wire ipi_halt,
  input wire ipi_raddr,
  input wire ipi_rclk,
  input wire ipi_rdata,
  input wire ipi_ren,
  input wire ipi_waddr,
  input wire ipi_wclk,
  input wire ipi_wdata,
  input wire ipi_wen,
  input wire odd_line,
  input wire odd_pixel,
  input wire paddr,
  input wire pclk,
  input wire penable,
  input wire phy_enable,
  input wire phy_shutdownz,
  input wire pixclk,
  input wire pixdata,
  input wire pixen,
  input wire prdata,
  input wire presetn,
  input wire psel,
  input wire pwdata,
  input wire pwrite,
  input wire rxbyteclkhs,
  input wire rxclkactivehs,
  input wire rxdatahs_0,
  input wire rxdatahs_1,
  input wire rxdatahs_2,
  input wire rxdatahs_3,
  input wire rxskewcalhs,
  input wire rxulpsclknot,
  input wire rxulpsesc_0,
  input wire rxulpsesc_1,
  input wire rxulpsesc_2,
  input wire rxulpsesc_3,
  input wire rxvalidhs_0,
  input wire rxvalidhs_1,
  input wire rxvalidhs_2,
  input wire rxvalidhs_3,
  input wire scan_mode,
  input wire stopstateclk,
  input wire stopstatedata_0,
  input wire stopstatedata_1,
  input wire stopstatedata_2,
  input wire stopstatedata_3,
  input wire virtual_channel,
  input wire vsync,
  input wire vvalid,
  input wire word_count
);
endmodule

module dwc_sdmmc (
  input wire SD_CLK_oen,
  input wire SD_CMD_oen,
  input wire SD_DAT_oen,
  input wire SD_RESETN_oen,
  input wire card_detect_n,
  input wire card_int_n,
  input wire card_volt_a,
  input wire card_volt_b,
  input wire card_write_prt,
  input wire cclk_in,
  input wire cclk_out,
  input wire ccmd_in,
  input wire ccmd_out,
  input wire cdata_in,
  input wire cdata_out,
  input wire clk,
  input wire haddr,
  input wire hburst,
  input wire hrdata,
  input wire hready,
  input wire hready_resp,
  input wire hresp,
  input wire hsel,
  input wire hsize,
  input wire htrans,
  input wire hwdata,
  input wire hwrite,
  input wire interrupt,
  input wire m_haddr,
  input wire m_hburst,
  input wire m_hgrant,
  input wire m_hrdata,
  input wire m_hready,
  input wire m_hreq,
  input wire m_hresp,
  input wire m_hsize,
  input wire m_htrans,
  input wire m_hwdata,
  input wire m_hwrite,
  input wire reset_n,
  input wire rst_n,
  input wire scan_mode
);
endmodule

module dwc_usb2_top (
  input wire haddr,
  input wire haddr_m3,
  input wire hburst,
  input wire hburst_m3,
  input wire hbusreq_m3,
  input wire hgrant_m3,
  input wire hprot_m3,
  input wire hrdata,
  input wire hrdata_s3,
  input wire hready,
  input wire hready_resp_s3,
  input wire hresp,
  input wire hresp_s3,
  input wire hsel_s3,
  input wire hsize,
  input wire hsize_m3,
  input wire htrans,
  input wire htrans_m3,
  input wire hwdata,
  input wire hwdata_m3,
  input wire hwrite,
  input wire hwrite_m3,
  input wire scan_mode,
  input wire u2_ram_clk_gated_ram0,
  input wire u2_suspend_clk,
  input wire u2_usb2phy_reset,
  input wire usb2_bist_addr,
  input wire usb2_bist_ce,
  input wire usb2_bist_din,
  input wire usb2_bist_mode,
  input wire usb2_bist_oe,
  input wire usb2_bist_wr,
  input wire usb2_dma_byte_cnt,
  input wire usb2_fladj_30mhz_reg,
  input wire usb2_hclk,
  input wire usb2_host_legacy_smi_bar_wr,
  input wire usb2_host_legacy_smi_intr,
  input wire usb2_host_legacy_smi_pci_cmd_reg_wr,
  input wire usb2_host_msi_enable,
  input wire usb2_host_num_u2_port,
  input wire usb2_host_port_power_ctrl_present,
  input wire usb2_host_u2_port_disable,
  input wire usb2_hreset_n,
  input wire usb2_hub_port_perm_attach,
  input wire usb2_hub_vbus_ctrl,
  input wire usb2_intr,
  input wire usb2_pme_en,
  input wire usb2_pme_intr,
  input wire usb2_ram0_p1_addr,
  input wire usb2_ram0_p1_ce_n,
  input wire usb2_ram0_p1_rdata,
  input wire usb2_ram0_p2_addr,
  input wire usb2_ram0_p2_ce_n,
  input wire usb2_ram0_p2_wdata,
  input wire usb2_ram0_p2_wr_n,
  input wire usb2_utmi_clk,
  input wire usb2_utmi_fsls_low_power,
  input wire usb2_utmi_fslsserialmode,
  input wire usb2_utmi_hostdisconnect,
  input wire usb2_utmi_l1_suspend_n,
  input wire usb2_utmi_linestate,
  input wire usb2_utmi_opmode,
  input wire usb2_utmi_rx_data,
  input wire usb2_utmi_rxactive,
  input wire usb2_utmi_rxerror,
  input wire usb2_utmi_rxvalid,
  input wire usb2_utmi_rxvalidh,
  input wire usb2_utmi_suspend_n,
  input wire usb2_utmi_termselect,
  input wire usb2_utmi_tx_data,
  input wire usb2_utmi_txready,
  input wire usb2_utmi_txvalid,
  input wire usb2_utmi_txvalidh,
  input wire usb2_utmi_word_if,
  input wire usb2_utmi_xcvrselect,
  input wire usb2_utmiotg_dmpulldown,
  input wire usb2_utmiotg_dppulldown,
  input wire usb2_utmiotg_vbusvalid,
  input wire usb2_utmisrp_bvalid,
  input wire usb2_xhc_bme
);
endmodule

module gis_ctg_and (
  input wire en,
  input wire clkin,
  input wire scan_test,
  input wire clkout
);
endmodule

module gis_sync2 (
  input wire CD,
  input wire CDQ,
  input wire D,
  input wire Q,
  input wire CPI,
  input wire CPQ
);
endmodule

module gis_synch_ctg_and (
  input wire en,
  input wire clkin,
  input wire scan_test,
  input wire clkout
);
endmodule

module mipi_ahbmstr (
  input wire ahb_single_support,
  input wire bium_addr,
  input wire bium_dma_burst,
  input wire bium_dma_channel,
  input wire bium_dma_count,
  input wire bium_dma_done,
  input wire bium_dma_req,
  input wire bium_wdata,
  input wire bius_soft_reset_n,
  input wire dfifo_busy,
  input wire hclk,
  input wire hreset_n,
  input wire m_haddr,
  input wire m_hbigendian,
  input wire m_hburst,
  input wire m_hbusreq,
  input wire m_hgrant,
  input wire m_hlock,
  input wire m_hprot,
  input wire m_hrdata,
  input wire m_hready,
  input wire m_hresp,
  input wire m_hsize,
  input wire m_htrans,
  input wire m_hwdata,
  input wire m_hwrite
);
endmodule

module mipi_bussync (
  input wire bus_in,
  input wire bus_out,
  input wire clk_in,
  input wire clk_in_rst_n,
  input wire clk_out,
  input wire clk_out_rst_n
);
endmodule

module mipi_misc (
  input wire dma_req,
  input wire s_pixen
);
endmodule

module mipi_ram #(parameter ADDR_WIDTH = 0, parameter DATA_WIDTH = 0) (
  input wire addr,
  input wire addr_b,
  input wire bist_addr,
  input wire bist_cen,
  input wire bist_d,
  input wire bist_mode,
  input wire bist_oen,
  input wire bist_wen,
  input wire bwen,
  input wire cen,
  input wire cen_b,
  input wire clk,
  input wire clk_b,
  input wire d,
  input wire d_b,
  input wire oen,
  input wire oen_b,
  input wire q,
  input wire wen,
  input wire wen_b
);
endmodule

module usb2_ram #(parameter ADDR_WIDTH = 0, parameter DATA_WIDTH = 0) (
  input wire addr,
  input wire addr_b,
  input wire bist_addr,
  input wire bist_cen,
  input wire bist_d,
  input wire bist_mode,
  input wire bist_oen,
  input wire bist_wen,
  input wire bwen,
  input wire cen,
  input wire cen_b,
  input wire clk,
  input wire clk_b,
  input wire d,
  input wire d_b,
  input wire oen,
  input wire oen_b,
  input wire q_b,
  input wire wen,
  input wire wen_b
);
endmodule
