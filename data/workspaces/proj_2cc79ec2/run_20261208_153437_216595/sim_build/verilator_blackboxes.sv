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

module GTECH_ADD_AB (
  input wire A,
  input wire B,
  input wire COUT,
  input wire S
);
endmodule

module GTECH_ADD_ABC (
  input wire A,
  input wire B,
  input wire C,
  input wire COUT,
  input wire S
);
endmodule

module GTECH_AND2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_AND3 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_AND4 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_AND5 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire Z
);
endmodule

module GTECH_AND8 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire F,
  input wire G,
  input wire H,
  input wire Z
);
endmodule

module GTECH_AND_NOT (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_AO21 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_AO22 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_AOI21 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_AOI22 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_AOI222 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire F,
  input wire Z
);
endmodule

module GTECH_AOI2N2 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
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

module GTECH_MAJ23 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_MUX2 (
  input wire A,
  input wire B,
  input wire S,
  input wire Z
);
endmodule

module GTECH_MUX4 (
  input wire D0,
  input wire D1,
  input wire D2,
  input wire D3,
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_MUXI2 (
  input wire A,
  input wire B,
  input wire S,
  input wire Z
);
endmodule

module GTECH_NAND2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_NAND3 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_NAND4 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_NAND5 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire Z
);
endmodule

module GTECH_NAND8 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire F,
  input wire G,
  input wire H,
  input wire Z
);
endmodule

module GTECH_NOR2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_NOR3 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_NOR4 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_NOR5 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire Z
);
endmodule

module GTECH_NOR8 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire F,
  input wire G,
  input wire H,
  input wire Z
);
endmodule

module GTECH_NOT (
  input wire A,
  input wire Z
);
endmodule

module GTECH_OA21 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_OA22 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_OAI21 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_OAI22 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_OAI2N2 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_ONE (
  input wire Z
);
endmodule

module GTECH_OR2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_OR3 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_OR4 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire Z
);
endmodule

module GTECH_OR5 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire Z
);
endmodule

module GTECH_OR8 (
  input wire A,
  input wire B,
  input wire C,
  input wire D,
  input wire E,
  input wire F,
  input wire G,
  input wire H,
  input wire Z
);
endmodule

module GTECH_OR_NOT (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_XNOR2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_XNOR3 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_XOR2 (
  input wire A,
  input wire B,
  input wire Z
);
endmodule

module GTECH_XOR3 (
  input wire A,
  input wire B,
  input wire C,
  input wire Z
);
endmodule

module GTECH_ZERO (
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
