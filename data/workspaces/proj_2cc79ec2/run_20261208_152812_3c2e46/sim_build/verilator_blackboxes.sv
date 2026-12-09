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

module DWC_ddr_umctl2_assomem #(parameter DATAW = 0, parameter IDW = 0, parameter NUMID = 0, parameter OCCAP_EN = 0) (
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire d,
  input wire rd,
  input wire par_en,
  input wire full,
  input wire empty,
  input wire q,
  input wire par_err,
  input wire wr_id,
  input wire rd_id
);
endmodule

module DWC_ddr_umctl2_bcm07 #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter EARLY_POP_STAT = 0, parameter EARLY_PUSH_STAT = 0, parameter ERR_MODE = 0, parameter POP_AE_LVL = 0, parameter POP_AF_LVL = 0, parameter POP_SYNC = 0, parameter PUSH_AE_LVL = 0, parameter PUSH_AF_LVL = 0, parameter PUSH_SYNC = 0, parameter TST_MODE = 0) (
  input wire clk_push,
  input wire rst_push_n,
  input wire init_push_n,
  input wire push_req_n,
  input wire clk_pop,
  input wire rst_pop_n,
  input wire init_pop_n,
  input wire pop_req_n,
  input wire push_empty,
  input wire push_ae,
  input wire push_hf,
  input wire push_af,
  input wire push_full,
  input wire push_error,
  input wire push_word_count,
  input wire we_n,
  input wire wr_addr,
  input wire pop_empty,
  input wire pop_ae,
  input wire pop_hf,
  input wire pop_af,
  input wire pop_full,
  input wire pop_error,
  input wire pop_word_count,
  input wire rd_addr,
  input wire test
);
endmodule

module DWC_ddr_umctl2_bcm66 #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter ERR_MODE = 0, parameter POP_AE_LVL = 0, parameter POP_AF_LVL = 0, parameter POP_SYNC = 0, parameter PUSH_AE_LVL = 0, parameter PUSH_AF_LVL = 0, parameter PUSH_SYNC = 0, parameter RST_MODE = 0, parameter TST_MODE = 0, parameter WIDTH = 0) (
  input wire clk_push,
  input wire rst_push_n,
  input wire push_req_n,
  input wire data_in,
  input wire push_full,
  input wire push_empty,
  input wire init_push_n,
  input wire push_ae,
  input wire push_hf,
  input wire push_af,
  input wire push_error,
  input wire push_word_count,
  input wire clk_pop,
  input wire rst_pop_n,
  input wire pop_req_n,
  input wire pop_empty,
  input wire data_out,
  input wire init_pop_n,
  input wire pop_ae,
  input wire pop_hf,
  input wire pop_af,
  input wire pop_full,
  input wire pop_error,
  input wire pop_word_count,
  input wire test
);
endmodule

module DWC_ddr_umctl2_bcm_wrap_mem_array #(parameter ADDR_WIDTH = 0, parameter DATA_WIDTH = 0, parameter DEPTH = 0, parameter MEM_MODE = 0, parameter OCCAP_EN = 0) (
  input wire data_out,
  input wire par_err,
  input wire clk,
  input wire rst_n,
  input wire init_n,
  input wire wr_n,
  input wire data_in,
  input wire wr_addr,
  input wire rd_addr,
  input wire par_en
);
endmodule

module DWC_ddr_umctl2_bitsync #(parameter BCM_SYNC_TYPE = 0, parameter BCM_TST_MODE = 0, parameter BCM_VERIF_EN = 0) (
  input wire clk_d,
  input wire rst_d_n,
  input wire data_s,
  input wire async_bcm_test,
  input wire data_d
);
endmodule

module DWC_ddr_umctl2_gafifo #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter EARLY_POP_STAT = 0, parameter EARLY_PUSH_STAT = 0, parameter OCCAP_EN = 0, parameter POP_SYNC = 0, parameter PUSH_SYNC = 0, parameter WIDTH = 0) (
  input wire wclk,
  input wire wrst_n,
  input wire wr,
  input wire d,
  input wire rclk,
  input wire rrst_n,
  input wire rd,
  input wire par_en,
  input wire ff,
  input wire push_wcount,
  input wire pop_wcount,
  input wire q,
  input wire push_fe,
  input wire pop_fe,
  input wire par_err
);
endmodule

module DWC_ddr_umctl2_gafifo_split #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter EARLY_POP_STAT = 0, parameter EARLY_PUSH_STAT = 0, parameter OCCAP_EN = 0, parameter POP_SYNC = 0, parameter PUSH_SYNC = 0, parameter SPLIT = 0, parameter WIDTH = 0, parameter WIDTH_SPLIT = 0) (
  input wire wclk,
  input wire wrst_n,
  input wire wr,
  input wire d,
  input wire rclk,
  input wire rrst_n,
  input wire rd,
  input wire par_en,
  input wire poison_en,
  input wire ff,
  input wire matched,
  input wire push_wcount,
  input wire pop_wcount,
  input wire q,
  input wire push_fe,
  input wire pop_fe,
  input wire par_err
);
endmodule

module DWC_ddr_umctl2_gfifo #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter OCCAP_EN = 0, parameter WIDTH = 0) (
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire d,
  input wire rd,
  input wire par_en,
  input wire init_n,
  input wire ff,
  input wire wcount,
  input wire q,
  input wire fe,
  input wire par_err
);
endmodule

module DWC_ddr_umctl2_gfifo_split #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter OCCAP_EN = 0, parameter SPLIT = 0, parameter WIDTH = 0, parameter WIDTH_SPLIT = 0) (
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire d,
  input wire rd,
  input wire par_en,
  input wire poison_en,
  input wire ff,
  input wire matched,
  input wire wcount,
  input wire q,
  input wire fe,
  input wire par_err
);
endmodule

module DWC_ddr_umctl2_grfifo_s #(parameter ADDR_WIDTH = 0, parameter COUNT_WIDTH = 0, parameter DEPTH = 0, parameter OCCAP_EN = 0, parameter WIDTH = 0) (
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire d,
  input wire rd,
  input wire par_en,
  input wire ff,
  input wire wcount,
  input wire q,
  input wire fe,
  input wire par_err
);
endmodule

module DWC_ddr_umctl2_ocpar_calc #(parameter CALC = 0, parameter DW = 0, parameter PAR_DW = 0, parameter SL_W = 0) (
  input wire data_in,
  input wire parity_en,
  input wire parity_type,
  input wire parity_in,
  input wire mask_in,
  input wire parity_out
);
endmodule

module DWC_ddr_umctl2_pa_priocomp #(parameter NPORTS = 0, parameter PRIORITYW = 0) (
  input wire port_mask,
  input wire port_priority,
  input wire req
);
endmodule

module DWC_ddr_umctl2_pa_priocomphi #(parameter NPORTS = 0, parameter PRIORITYW = 0) (
  input wire port_mask,
  input wire port_priority,
  input wire req
);
endmodule

module DWC_ddr_umctl2_par_reg #(parameter DW = 0, parameter OCCAP = 0, parameter REG_EN = 0, parameter SL_W = 0) (
  input wire clk,
  input wire rst_n,
  input wire data_in,
  input wire reg_set,
  input wire parity_en,
  input wire poison_en,
  input wire data_out,
  input wire parity_err
);
endmodule

module DWC_ddr_umctl2_retime #(parameter OCCAP_EN = 0, parameter SIZE = 0) (
  input wire clk,
  input wire rst_n,
  input wire d,
  input wire wr,
  input wire rd,
  input wire par_en,
  input wire q,
  input wire fe,
  input wire ff,
  input wire par_err
);
endmodule

module DWC_ddr_umctl2_retime_a #(parameter _BB_P0 = 0) (
  input wire q,
  input wire fe,
  input wire ff,
  input wire clk,
  input wire rst_n,
  input wire d,
  input wire wr,
  input wire rd
);
endmodule

module DWC_ddr_umctl2_xpi_acc #(parameter AXI_MAXSIZE = 0, parameter DW_IN = 0, parameter DW_OUT = 0, parameter INFOW = 0, parameter IN_MAXSIZE = 0, parameter IN_SIZEW = 0, parameter OUT_MAXSIZE = 0, parameter OUT_SIZEW = 0) (
  input wire clk,
  input wire rst_n,
  input wire data_in,
  input wire wr,
  input wire rd,
  input wire last,
  input wire info,
  input wire empty,
  input wire full,
  input wire data_out
);
endmodule

module DWC_ddr_umctl2_xpi_ad #(parameter AXI_ADDRW = 0, parameter AXI_DATAW = 0, parameter AXI_LENW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter ENIF_DATAW = 0, parameter ENIF_LENW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter INFOW = 0, parameter WR = 0, parameter WRAP_LENW = 0) (
  input wire empty,
  input wire full,
  input wire addr_down,
  input wire alen_down,
  input wire asize_down,
  input wire sq_wr,
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire skip,
  input wire split,
  input wire rd,
  input wire addr,
  input wire alen,
  input wire asize,
  input wire sq_full,
  input wire info
);
endmodule

module DWC_ddr_umctl2_xpi_au_wrapper #(parameter AXI_ADDRW = 0, parameter AXI_DATAW = 0, parameter AXI_LENW = 0, parameter AXI_LOCKW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter CMP_REG = 0, parameter ENIF_DATAW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter INFOW = 0, parameter OCCAP_EN = 0, parameter WR = 0, parameter WRAP_LENW = 0) (
  input wire empty,
  input wire full,
  input wire addr_up,
  input wire alen_up,
  input wire asize_up,
  input wire alock_up,
  input wire sq_wr,
  input wire info,
  input wire au_cmp_error,
  input wire au_cmp_error_full,
  input wire au_cmp_error_seq,
  input wire au_cmp_poison_complete,
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire skip,
  input wire split,
  input wire short_wrap,
  input wire hold_first_beat,
  input wire rd,
  input wire addr,
  input wire alen,
  input wire asize,
  input wire alock,
  input wire sq_full,
  input wire au_cmp_en,
  input wire au_cmp_poison,
  input wire au_cmp_poison_full
);
endmodule

module DWC_ddr_umctl2_xpi_ch_map #(parameter DOWN_SIZE = 0, parameter IDW = 0, parameter ID_MAPW = 0, parameter NCH = 0, parameter NCH_LG2 = 0) (
  input wire bypass_reorder,
  input wire ch_num,
  input wire clk,
  input wire rst_n,
  input wire id,
  input wire reg_arb_bypass_reorder,
  input wire reg_arb_id_mask,
  input wire reg_arb_id_value
);
endmodule

module DWC_ddr_umctl2_xpi_dch_arb #(parameter INFOW = 0, parameter NUM_CHANNELS = 0, parameter OCCAP_EN = 0) (
  input wire clk,
  input wire rst_n,
  input wire reg_ddrc_occap_en,
  input wire avalid_blue_dca_in,
  input wire avalid_blue_dcb_in,
  input wire avalid_red_dca_in,
  input wire avalid_red_dcb_in,
  input wire aready_blue_dca_in,
  input wire aready_blue_dcb_in,
  input wire aready_red_dca_in,
  input wire aready_red_dcb_in,
  input wire data_channel_blue,
  input wire data_channel_red,
  input wire info_dca_in,
  input wire info_dcb_in,
  input wire occap_xpi_dch_rar_err,
  input wire avalid_blue_dca_out,
  input wire avalid_blue_dcb_out,
  input wire avalid_red_dca_out,
  input wire avalid_red_dcb_out,
  input wire aready_blue_dca_out,
  input wire aready_blue_dcb_out,
  input wire aready_red_dca_out,
  input wire aready_red_dcb_out,
  input wire info_dca_out,
  input wire info_dcb_out
);
endmodule

module DWC_ddr_umctl2_xpi_dcm #(parameter AXI_IDW = 0, parameter NTOKENS = 0, parameter NTOKENS_LG2 = 0, parameter NUM_VIR_CH = 0, parameter NUM_VIR_CH_LG2 = 0, parameter OCCAP_EN = 0) (
  input wire channel,
  input wire dcm_token,
  input wire dcm_dch,
  input wire empty,
  input wire occap_xpi_dcm_par_err,
  input wire red_queue,
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire token,
  input wire dch,
  input wire release_token,
  input wire rtoken,
  input wire arid,
  input wire vtq_empty,
  input wire reg_ddrc_occap_en
);
endmodule

module DWC_ddr_umctl2_xpi_dcr #(parameter NTOKENS = 0, parameter NTOKENS_LG2 = 0, parameter NUM_CH = 0, parameter NUM_CHANNELS = 0, parameter NUM_CH_LG2 = 0, parameter NUM_VIR_CH = 0, parameter NUM_VIR_CH_LG2 = 0, parameter OCCAP_EN = 0, parameter RRB_NTOKENS = 0, parameter RRB_NTOKENS_LG2 = 0, parameter STATIC_VIR_CH = 0) (
  input wire clk,
  input wire rst_n,
  input wire gen_token,
  input wire atoken,
  input wire ch_num,
  input wire rrb_rd_dca,
  input wire rrb_last_dca,
  input wire rrb_ch_num_dca,
  input wire rrb_rd_dcb,
  input wire rrb_last_dcb,
  input wire rrb_ch_num_dcb,
  input wire rd,
  input wire rrb_vdcq_rd_dca,
  input wire rrb_vdcq_rd_dcb,
  input wire rrb_rvalid_dca,
  input wire rrb_rd_last_dca,
  input wire rrb_rt_ch_num_dca,
  input wire rrb_rtoken_dca,
  input wire rrb_rvalid_dcb,
  input wire rrb_rd_last_dcb,
  input wire rrb_rt_ch_num_dcb,
  input wire rrb_rtoken_dcb,
  input wire abypass_reorder,
  input wire reg_ddrc_occap_en,
  input wire valid_dca,
  input wire valid_dcb,
  input wire release_token_dca,
  input wire rtoken_dca,
  input wire release_token_dcb,
  input wire rtoken_dcb,
  input wire empty,
  input wire dch_sel,
  input wire occap_xpi_dcr_par_err
);
endmodule

module DWC_ddr_umctl2_xpi_deacc #(parameter DW_IN = 0, parameter DW_OUT = 0, parameter INFOW = 0, parameter IN_MAXSIZE = 0, parameter OUT_LENW = 0, parameter OUT_MAXSIZE = 0, parameter SW_IN = 0, parameter SW_OUT = 0, parameter WRDATA_CYCLES = 0) (
  input wire clk,
  input wire rst_n,
  input wire data_in,
  input wire strobe_in,
  input wire parity_in,
  input wire parity_err_in,
  input wire wr,
  input wire rd,
  input wire last,
  input wire last_pkt,
  input wire info,
  input wire data_out,
  input wire strobe_out,
  input wire parity_out,
  input wire parity_err_out,
  input wire last_out,
  input wire last_pkt_out,
  input wire full,
  input wire empty
);
endmodule

module DWC_ddr_umctl2_xpi_iecc_info #(parameter BRW = 0, parameter ECC_H3_WIDTH = 0, parameter ECC_RM_WIDTH = 0, parameter M_ADDRW = 0, parameter REG_ID_WIDTH = 0) (
  input wire addr_in,
  input wire ecc_region_map,
  input wire reg_xpi_burst_rdwr,
  input wire h3_iecc_col_mask,
  input wire ecc_en,
  input wire ecc_blk_valid,
  input wire ecc_blk_end
);
endmodule

module DWC_ddr_umctl2_xpi_rd_q #(parameter ACC_INFOW = 0, parameter ARINFOW = 0, parameter ASYNC_FIFO_EARLY_POP_STAT = 0, parameter ASYNC_FIFO_EARLY_PUSH_STAT = 0, parameter ASYNC_FIFO_N_SYNC = 0, parameter AU_INFOW = 0, parameter AU_INFOW_L = 0, parameter AXI_ADDRW = 0, parameter AXI_ADDR_BOUNDARY = 0, parameter AXI_DATAW = 0, parameter AXI_IDW = 0, parameter AXI_LENW = 0, parameter AXI_LOCKW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_QOSW = 0, parameter AXI_RAQD = 0, parameter AXI_RAQD_LG2 = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter AXI_SYNC = 0, parameter AXI_USERW = 0, parameter BCM_TST_MODE = 0, parameter BCM_VERIF_EN = 0, parameter BEAT_INFOW = 0, parameter DOWN_SIZE = 0, parameter DUAL_CHANNEL_INTERLEAVE = 0, parameter DUAL_CHANNEL_INTERLEAVE_LP = 0, parameter ENIF_DATAW = 0, parameter ENIF_HDATAW = 0, parameter ENIF_HLENW = 0, parameter ENIF_HMAXSIZE = 0, parameter ENIF_HSIZEW = 0, parameter ENIF_HSTRBW = 0, parameter ENIF_LENW = 0, parameter ENIF_LOCKW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter ERR_MODE = 0, parameter EXA_ACC_SUPPORT = 0, parameter EXA_MAX_ADDRW = 0, parameter EXA_MAX_LENW = 0, parameter EXA_MAX_SIZEW = 0, parameter EXA_PYLD_W = 0, parameter INTLVMODEW = 0, parameter MAXSIZE = 0, parameter MEMC_BURST_LENGTH = 0, parameter M_ADDRW = 0, parameter M_DW = 0, parameter M_DW_INT = 0, parameter NAB = 0, parameter NBEATS = 0, parameter NBEATS_LG2 = 0, parameter NUM_VIR_CH_LG2 = 0, parameter OCCAP_CMP_CC = 0, parameter OCCAP_EN = 0, parameter ORDER_TOKENW = 0, parameter POP_AE_LVL = 0, parameter POP_AF_LVL = 0, parameter PUSH_AE_LVL = 0, parameter PUSH_AF_LVL = 0, parameter RAQ_SIZEW = 0, parameter RARW = 0, parameter RAR_DEPTH = 0, parameter RPINFOW = 0, parameter RQOS_RW = 0, parameter RQOS_TW = 0, parameter UP_SIZE = 0, parameter USE2RAQ = 0, parameter USE_RAQ = 0, parameter USE_RAR = 0, parameter VPRW = 0, parameter VPRW_PUSH_SYNC_DEPTH = 0, parameter VPR_EN = 0, parameter XPI_BRW = 0) (
  input wire aclk,
  input wire aresetn,
  input wire e_clk,
  input wire e_rst_n,
  input wire siu_bl16,
  input wire siu_bl8,
  input wire siu_bl4,
  input wire reg_burst_rdwr,
  input wire addr,
  input wire alen,
  input wire asize,
  input wire split,
  input wire short_burst,
  input wire lock,
  input wire skip,
  input wire wr,
  input wire raq_pre_arb_order_token,
  input wire raq_bypass_reorder,
  input wire raq_ch_num,
  input wire raq_qos,
  input wire raq_poison,
  input wire raq_ocpar_err,
  input wire raq_id,
  input wire raq_info,
  input wire raq_user,
  input wire read_qos_priority,
  input wire rqos_map_timeout,
  input wire pagematch_addrmap_mask,
  input wire pagematch_en,
  input wire data_channel_addrmap_mask,
  input wire e_arready,
  input wire reg_ddrc_occap_en,
  input wire reg_arb_occap_arb_raq_poison_en,
  input wire reg_ddrc_occap_arb_cmp_poison_seq,
  input wire reg_ddrc_occap_arb_cmp_poison_parallel,
  input wire full,
  input wire empty,
  input wire id_match,
  input wire beat_info,
  input wire xpi_read_order_token,
  input wire xpi_read_ch_num,
  input wire xpi_read_bypass_reorder,
  input wire e_exa_acc,
  input wire e_exa_acc_instr,
  input wire e_poison,
  input wire e_ocpar_err,
  input wire e_user,
  input wire e_exa_pyld,
  input wire e_split,
  input wire e_araddr,
  input wire e_arid,
  input wire e_arqos,
  input wire e_rqos_priority,
  input wire e_rqos_timeout,
  input wire e_vpr_expired,
  input wire occap_xpi_read_par_err,
  input wire e_arpagematch,
  input wire e_arlast,
  input wire e_arinfo,
  input wire e_arvalid,
  input wire e_dch,
  input wire raq_wcount,
  input wire raq_pop,
  input wire raq_push,
  input wire occap_cmp_error,
  input wire occap_cmp_error_full,
  input wire occap_cmp_error_seq,
  input wire occap_cmp_poison_complete
);
endmodule

module DWC_ddr_umctl2_xpi_rdd #(parameter AXI_DATAW = 0, parameter AXI_IDW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter ENIF_DATAW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter INFOW = 0) (
  input wire data_down,
  input wire parity_down,
  input wire error_down,
  input wire last_down,
  input wire empty,
  input wire full,
  input wire clk,
  input wire rst_n,
  input wire id,
  input wire wr,
  input wire rd,
  input wire data,
  input wire parity,
  input wire error,
  input wire last,
  input wire info
);
endmodule

module DWC_ddr_umctl2_xpi_rdu #(parameter AXI_DATAW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter ENIF_DATAW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter INFOW = 0) (
  input wire data_up,
  input wire parity_up,
  input wire last_up,
  input wire empty,
  input wire full,
  input wire rerror_up,
  input wire rexa_acc_instr_up,
  input wire rpoison_up,
  input wire ocpar_err_up,
  input wire clk,
  input wire rst_n,
  input wire rst_dly,
  input wire wr,
  input wire rd,
  input wire data,
  input wire parity,
  input wire parity_type,
  input wire last,
  input wire rerror,
  input wire rexa_acc_instr,
  input wire rpoison,
  input wire ocpar_err,
  input wire info
);
endmodule

module DWC_ddr_umctl2_xpi_rdwr_post_arb #(parameter ORDER_TOKENW = 0) (
  input wire post_arb_arready_blue,
  input wire post_arb_arready_red,
  input wire post_arb_awready,
  input wire post_arb_awvalid,
  input wire post_arb_arvalid_blue,
  input wire post_arb_arvalid_red,
  input wire clk,
  input wire rst_n,
  input wire rdwr_ordered,
  input wire xpi_read_avalid_blue,
  input wire xpi_read_avalid_red,
  input wire xpi_read_alast_blue,
  input wire xpi_read_alast_red,
  input wire xpi_read_order_token_blue,
  input wire xpi_read_order_token_red,
  input wire xpi_write_avalid,
  input wire xpi_write_alast,
  input wire xpi_write_order_token,
  input wire e_awready,
  input wire e_arready_blue,
  input wire e_arready_red
);
endmodule

module DWC_ddr_umctl2_xpi_rdwr_pre_arb #(parameter ORDER_TOKENW = 0) (
  input wire arready,
  input wire xpi_arvalid,
  input wire awready,
  input wire xpi_awvalid,
  input wire xpi_read_order_token,
  input wire xpi_write_order_token,
  input wire aclk,
  input wire aresetn,
  input wire rdwr_ordered,
  input wire arvalid,
  input wire xpi_arready,
  input wire awvalid,
  input wire xpi_awready
);
endmodule

module DWC_ddr_umctl2_xpi_rmw #(parameter ADDRW = 0, parameter AXI_USERW = 0, parameter CMD_LEN_BITS = 0, parameter DATAW = 0, parameter DEACC_INFOW = 0, parameter EXA_PYLD_W = 0, parameter IDW = 0, parameter MEMC_BURST_LENGTH = 0, parameter M_ECC = 0, parameter M_INLINE_ECC = 0, parameter NAB = 0, parameter NBEATS = 0, parameter NBEATS_LG2 = 0, parameter OCCAP_EN = 0, parameter ORDER_TOKENW = 0, parameter QOSW = 0, parameter STRBW = 0, parameter VPRW = 0, parameter VPW_EN = 0, parameter WARD = 0, parameter WDQD = 0, parameter WQOS_RW = 0, parameter WQOS_TW = 0) (
  input wire rmw_awready,
  input wire rmw_wready,
  input wire rmw_awaddr,
  input wire rmw_awdata_channel,
  input wire rmw_awlast,
  input wire rmw_split,
  input wire rmw_short_burst,
  input wire rmw_awrmw,
  input wire rmw_wdata_mask_full,
  input wire rmw_awid,
  input wire rmw_awqos,
  input wire rmw_awuser,
  input wire rmw_wpoison,
  input wire rmw_ocpar_err,
  input wire rmw_awpagematch,
  input wire rmw_awvalid,
  input wire rmw_write_order_token,
  input wire rmw_wdata,
  input wire rmw_wdata_channel,
  input wire rmw_deacc_info,
  input wire rmw_wstrb,
  input wire rmw_wlast,
  input wire rmw_wvalid,
  input wire rmw_wpar_err,
  input wire rmw_wparity,
  input wire rmw_wlast_pkt,
  input wire rmw_wexa_acc,
  input wire rmw_wexa_pyld,
  input wire rmw_wexa_acc_lock,
  input wire rmw_wqos_priority,
  input wire rmw_wqos_timeout,
  input wire rmw_vpw_expired,
  input wire rmw_awvalid_iecc,
  input wire rmw_awlast_iecc,
  input wire rmw_occap_par_err,
  input wire clk,
  input wire rst_n,
  input wire reg_xpi_dm_dis,
  input wire reg_xpi_rmw_mode,
  input wire reg_ddrc_occap_en,
  input wire xpi_wr_awaddr,
  input wire xpi_wr_awdata_channel,
  input wire xpi_wr_awlast,
  input wire xpi_wr_split,
  input wire xpi_wr_short_burst,
  input wire xpi_wr_awid,
  input wire xpi_wr_awqos,
  input wire xpi_wr_awuser,
  input wire xpi_wr_wpoison,
  input wire xpi_wr_ocpar_err,
  input wire xpi_wr_awpagematch,
  input wire xpi_wr_awvalid,
  input wire xpi_wr_write_order_token,
  input wire xpi_wr_wdata,
  input wire xpi_wr_wdata_channel,
  input wire xpi_wr_deacc_info,
  input wire xpi_wr_wstrb,
  input wire xpi_wr_wlast,
  input wire xpi_wr_wvalid,
  input wire xpi_wr_wpar_err,
  input wire xpi_wr_wparity,
  input wire xpi_wr_wlast_pkt,
  input wire xpi_short_write,
  input wire xpi_wr_beat_count,
  input wire hif_awready,
  input wire hif_wready,
  input wire xpi_wr_exa_acc,
  input wire xpi_wr_exa_pyld,
  input wire xpi_wr_exa_acc_lock,
  input wire xpi_wr_wqos_timeout,
  input wire xpi_wr_vpw_expired,
  input wire xpi_wr_wqos_priority,
  input wire xpi_wr_awvalid_iecc,
  input wire xpi_wr_awlast_iecc
);
endmodule

module DWC_ddr_umctl2_xpi_rrb #(parameter A_BLW = 0, parameter BEAT_INFOW = 0, parameter IDW = 0, parameter INFOW = 0, parameter INTLVMODEW = 0, parameter NBEATS = 0, parameter NBEATS_LG2 = 0, parameter NTOKENS = 0, parameter NTOKENS_LG2 = 0, parameter NUM_CH = 0, parameter NUM_CH_LG2 = 0, parameter NUM_VIR_CH = 0, parameter NUM_VIR_CH_LG2 = 0, parameter OCCAP_EN = 0, parameter RDATARAM_AW = 0, parameter RDATARAM_DEPTH = 0, parameter RDATARAM_DW = 0, parameter READ_DATA_INTERLEAVE_EN = 0, parameter RPINFOW = 0, parameter RRB_EXTRAM = 0, parameter STATIC_VIR_CH = 0) (
  input wire q,
  input wire infoq,
  input wire rd_last,
  input wire q_ch_num,
  input wire empty,
  input wire full,
  input wire release_token,
  input wire xpi_rrb_parity_err,
  input wire rtoken,
  input wire dcr_token,
  input wire rdataram_raddr,
  input wire rdataram_waddr,
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire rd,
  input wire d,
  input wire infod,
  input wire wr_addr,
  input wire gen_token,
  input wire atoken,
  input wire abypass_reorder,
  input wire reg_ddrc_occap_en,
  input wire ch_num,
  input wire valid_dcr,
  input wire vtq_empty,
  input wire rbypass_reorder,
  input wire a_bl
);
endmodule

module DWC_ddr_umctl2_xpi_sar #(parameter AXI_ADDRW = 0, parameter AXI_SAR_BW = 0, parameter AXI_SAR_SW = 0, parameter NSAR = 0, parameter SAR_MIN_ADDRW = 0) (
  input wire addr_out,
  input wire reg_arb_base_addr_0,
  input wire reg_arb_nblocks_0,
  input wire reg_arb_base_addr_1,
  input wire reg_arb_nblocks_1,
  input wire reg_arb_base_addr_2,
  input wire reg_arb_nblocks_2,
  input wire reg_arb_base_addr_3,
  input wire reg_arb_nblocks_3,
  input wire addr_in
);
endmodule

module DWC_ddr_umctl2_xpi_tm #(parameter NTOKENS = 0, parameter NTOKENS_LG2 = 0, parameter OCCAP_EN = 0, parameter USE2RAQ = 0) (
  input wire token,
  input wire empty_blue,
  input wire empty_red,
  input wire occap_xpi_tm_par_err,
  input wire clk,
  input wire rst_n,
  input wire gen_token_blue,
  input wire gen_token_red,
  input wire release_token,
  input wire rtoken,
  input wire reg_ddrc_occap_en
);
endmodule

module DWC_ddr_umctl2_xpi_vpt #(parameter CNT_DEPTH = 0, parameter CNT_WIDTH = 0) (
  input wire e_clk,
  input wire e_rst_n,
  input wire push,
  input wire pop,
  input wire input_timeout,
  input wire input_timeout_zero,
  input wire counters_empty,
  input wire counters_full,
  input wire output_timeout_zero,
  input wire output_timeout
);
endmodule

module DWC_ddr_umctl2_xpi_wdd #(parameter AXI_DATAW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter ENIF_DATAW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter INFOW = 0, parameter WRAP_LENW = 0) (
  input wire sq_rd,
  input wire data_down,
  input wire wstrb_down,
  input wire parity_down,
  input wire par_err_down,
  input wire wlast_down,
  input wire empty,
  input wire full,
  input wire clk,
  input wire rst_n,
  input wire wr,
  input wire rd,
  input wire data,
  input wire wstrb,
  input wire parity,
  input wire par_err,
  input wire wlast,
  input wire sq_empty,
  input wire info
);
endmodule

module DWC_ddr_umctl2_xpi_wdu #(parameter AXI_DATAW = 0, parameter AXI_MAXSIZE = 0, parameter AXI_SIZEW = 0, parameter AXI_STRBW = 0, parameter ENIF_DATAW = 0, parameter ENIF_MAXSIZE = 0, parameter ENIF_SIZEW = 0, parameter ENIF_STRBW = 0, parameter INFOW = 0, parameter WRAP_LENW = 0) (
  input wire sq_rd,
  input wire data_up,
  input wire wstrb_up,
  input wire parity_up,
  input wire par_err_up,
  input wire last_up,
  input wire empty,
  input wire full,
  input wire clk,
  input wire rst_n,
  input wire rst_dly,
  input wire wr,
  input wire rd,
  input wire data,
  input wire wstrb,
  input wire parity,
  input wire parity_type,
  input wire par_err,
  input wire last,
  input wire sq_empty,
  input wire info
);
endmodule

module DW_axi_a2x_b_buf #(parameter A2X_BSBW = 0, parameter BRESP_FIFO_DEPTH = 0, parameter BRESP_FIFO_DEPTH_LOG2 = 0) (
  input wire bvalid_o,
  input wire fifo_full,
  input wire b_pyld_o,
  input wire clk,
  input wire resetn,
  input wire wlast_i,
  input wire wvalid_i,
  input wire wready_i,
  input wire wid_i,
  input wire bready_i,
  input wire pp_rst_n,
  input wire sp_rst_n
);
endmodule

module DW_axi_a2x_b_nbuf #(parameter A2X_BRESP_FIFO_DEPTH = 0, parameter A2X_BRESP_FIFO_DEPTH_LOG2 = 0, parameter A2X_BRESP_ORDER = 0, parameter A2X_BSBW = 0, parameter A2X_B_PYLD_W = 0, parameter A2X_CLK_MODE = 0, parameter A2X_EQSIZED = 0, parameter A2X_LOCKED = 0, parameter A2X_NUM_UWID = 0, parameter A2X_OSW_LIMIT = 0, parameter A2X_OSW_LIMIT_LOG2 = 0, parameter A2X_PP_MODE = 0, parameter A2X_PP_SYNC_DEPTH = 0, parameter A2X_SP_SYNC_DEPTH = 0, parameter BYPASS_UBID_FIFO = 0) (
  input wire bvalid_pp,
  input wire b_pyld_pp,
  input wire bready_sp,
  input wire b_osw_fifo_full,
  input wire b_osw_fifo_valid,
  input wire b_osw_fifo_empty,
  input wire b_osw_trans,
  input wire clk_pp,
  input wire resetn_pp,
  input wire clk_sp,
  input wire resetn_sp,
  input wire awvalid_sp,
  input wire awready_sp,
  input wire awid_sp,
  input wire aw_last_sp,
  input wire aw_nbuf_sp,
  input wire wbuf_mode,
  input wire bready_pp,
  input wire bvalid_sp,
  input wire b_pyld_sp,
  input wire pp_rst_n,
  input wire sp_rst_n,
  input wire unlk_seq
);
endmodule

module DW_axi_a2x_busy #(parameter A2X_BRESP_MODE = 0, parameter A2X_CLK_MODE = 0) (
  input wire clk_pp,
  input wire resetn_pp,
  input wire bridge_sel,
  input wire aw_fifo_push_empty,
  input wire snf_fifo_push_empty,
  input wire w_fifo_push_empty,
  input wire pp_osx_wr,
  input wire pp_osx_rd,
  input wire aw_sp_active,
  input wire busy_status
);
endmodule

module DW_axi_a2x_busy_osx #(parameter CNT_WIDTH = 0) (
  input wire clk,
  input wire resetn,
  input wire inc,
  input wire dec,
  input wire osx_status
);
endmodule

module DW_axi_a2x_coh #(parameter A2X_COH_FIFO_DEPTH = 0, parameter A2X_COH_FIFO_DEPTH_LOG2 = 0) (
  input wire clk,
  input wire resetn,
  input wire pp_rst_n,
  input wire sp_rst_n,
  input wire awvalid_pp,
  input wire awready_pp,
  input wire arvalid_pp,
  input wire arready_pp,
  input wire awvalid_sp_b4coh,
  input wire awready_sp_b4coh,
  input wire arvalid_sp_b4coh,
  input wire arready_sp_b4coh,
  input wire awvalid_sp_coh,
  input wire awready_sp_coh,
  input wire arvalid_sp_coh,
  input wire arready_sp_coh
);
endmodule

module DW_axi_a2x_fifo #(parameter DATA_W = 0, parameter DEPTH = 0, parameter DUAL_CLK = 0, parameter LOG2_DEPTH = 0, parameter POP_SYNC_DEPTH = 0, parameter PUSH_SYNC_DEPTH = 0) (
  input wire clk_push_i,
  input wire resetn_push_i,
  input wire push_req_n_i,
  input wire data_i,
  input wire push_full_o,
  input wire push_empty_o,
  input wire clk_pop_i,
  input wire resetn_pop_i,
  input wire pop_req_n_i,
  input wire pop_empty_o,
  input wire data_o,
  input wire push_count,
  input wire pop_count,
  input wire push_rst_n,
  input wire pop_rst_n
);
endmodule

module DW_axi_a2x_h2x_et #(parameter A2X_DW = 0) (
  input wire data_o,
  input wire data_i,
  input wire pp_endianness,
  input wire size_i
);
endmodule

module DW_axi_a2x_h2x_lk #(parameter A2X_AW_PYLD_W = 0, parameter A2X_PP_DW = 0, parameter A2X_WSBW = 0, parameter A2X_W_PYLD_W = 0) (
  input wire locked,
  input wire aw_lk_req,
  input wire ar_lk_req,
  input wire lk_grant,
  input wire unlk_req,
  input wire unlk_grant,
  input wire unlk_grant_d,
  input wire unlk_seq,
  input wire lk_seq,
  input wire unlk_cmp,
  input wire unlk_aw_pyld,
  input wire unlk_w_pyld,
  input wire hclk,
  input wire hresetn,
  input wire hsel,
  input wire hmaster,
  input wire hmaster_dp,
  input wire htrans,
  input wire hwrite,
  input wire hmastlock,
  input wire hready,
  input wire haw_unlk_pyld,
  input wire aw_push_empty,
  input wire ar_push_empty,
  input wire w_push_empty,
  input wire w_buf_full,
  input wire lp_mode
);
endmodule

module DW_axi_a2x_lp #(parameter A2X_CLK_MODE = 0, parameter A2X_PP_MODE = 0, parameter LOWPWR_NOPX_CNT = 0, parameter LOWPWR_RST_CNT = 0) (
  input wire cactive,
  input wire csysack,
  input wire pp_rst_n,
  input wire sp_rst_n,
  input wire lp_mode,
  input wire clk_pp,
  input wire resetn_pp,
  input wire clk_sp,
  input wire resetn_sp,
  input wire active_trans,
  input wire csysreq,
  input wire awvalid,
  input wire arvalid,
  input wire wvalid,
  input wire hsel
);
endmodule

module DW_axi_a2x_pp_lk (
  input wire awready_pp_o,
  input wire arready_pp_o,
  input wire awvalid_pp_o,
  input wire arvalid_pp_o,
  input wire clk_pp,
  input wire resetn_pp,
  input wire awvalid_pp,
  input wire arvalid_pp,
  input wire arready_pp_i,
  input wire awready_pp_i,
  input wire awlock_pp,
  input wire arlock_pp,
  input wire aw_fifo_empty,
  input wire ar_fifo_empty
);
endmodule

module DW_axi_a2x_r_pk #(parameter A2X_PP_DW = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_NUM_BYTES = 0, parameter A2X_PP_NUM_BYTES_LOG2 = 0, parameter A2X_PP_PYLD_W = 0, parameter A2X_RSBW = 0, parameter A2X_RS_PYLD_W = 0, parameter A2X_RS_RATIO = 0, parameter A2X_SP_DW = 0, parameter A2X_SP_MAX_SIZE = 0, parameter A2X_SP_PYLD_W = 0) (
  input wire r_fifo_push_n,
  input wire r_pyld_o,
  input wire clk,
  input wire resetn,
  input wire rvalid_i,
  input wire rready_i,
  input wire rid_valid,
  input wire r_pyld_i,
  input wire rs_pyld_i,
  input wire rs_fifo_empty,
  input wire arlast
);
endmodule

module DW_axi_a2x_r_upk #(parameter A2X_PP_DW = 0, parameter A2X_PP_PYLD_W = 0, parameter A2X_RSBW = 0, parameter A2X_RS_RATIO = 0, parameter A2X_R_FIFO_PYLD_W = 0, parameter A2X_SP_DW = 0) (
  input wire r_pyld_o,
  input wire r_fifo_pop_n,
  input wire clk,
  input wire resetn,
  input wire rready_i,
  input wire rvalid_i,
  input wire flush,
  input wire r_fifo_empty,
  input wire r_pyld_i
);
endmodule

module DW_axi_a2x_r_upk_dec #(parameter A2X_BLW = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_MODE = 0, parameter A2X_PP_NUM_BYTES = 0, parameter A2X_RS_PYLD_W = 0, parameter A2X_RS_RATIO = 0, parameter A2X_SP_NUM_BYTES = 0, parameter A2X_SP_NUM_BYTES_LOG2 = 0) (
  input wire r_pyld_tag,
  input wire clk,
  input wire resetn,
  input wire rvalid_i,
  input wire rready_i,
  input wire rid_valid,
  input wire rlast_i,
  input wire rs_pyld_i,
  input wire rs_fifo_empty
);
endmodule

module DW_axi_a2x_sp_add_calc #(parameter A2X_ASBW = 0, parameter A2X_AW = 0, parameter A2X_BLW = 0, parameter A2X_CHANNEL = 0, parameter A2X_DOWNSIZE = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_MODE = 0, parameter A2X_PYLD_I = 0, parameter A2X_PYLD_O = 0, parameter A2X_SP_MAX_SIZE = 0, parameter A2X_WSNF_PYLD_W = 0, parameter BLW_RS = 0, parameter BOUNDARY_W = 0) (
  input wire active,
  input wire pyld_o,
  input wire len_o,
  input wire nxt_len_o,
  input wire alast_o,
  input wire w_snf_pop_en,
  input wire clk,
  input wire resetn,
  input wire max_len,
  input wire rs_ratio,
  input wire asize_pp,
  input wire buf_mode,
  input wire a_fifo_empty,
  input wire sp_os_fifo_vld,
  input wire a_ready_i,
  input wire active_as,
  input wire pyld_i,
  input wire snf_pyld_i,
  input wire ws_fixed,
  input wire ds_fixed_len,
  input wire ds_fixed_decomp,
  input wire trans_en
);
endmodule

module DW_axi_a2x_sp_add_lk #(parameter A2X_ASBW = 0, parameter A2X_AW = 0, parameter A2X_BLW = 0, parameter A2X_CHANNEL = 0, parameter A2X_DOWNSIZE = 0, parameter A2X_PP_MODE = 0, parameter A2X_PYLD_I = 0, parameter A2X_UPSIZE = 0) (
  input wire trans_en,
  input wire lock_req_o,
  input wire unlock_req_o,
  input wire os_unlock,
  input wire alock_o,
  input wire a_pyld_o,
  input wire clk,
  input wire resetn,
  input wire a_active,
  input wire a_fifo_empty,
  input wire sp_os_fifo_valid,
  input wire lock_req_i,
  input wire lock_grant,
  input wire unlock_req_i,
  input wire unlock_grant,
  input wire lockseq_cmp,
  input wire a_ready_i,
  input wire lock_last,
  input wire a_pyld_i
);
endmodule

module DW_axi_a2x_sp_add_rs #(parameter A2X_ASBW = 0, parameter A2X_AW = 0, parameter A2X_BLW = 0, parameter A2X_CHANNEL = 0, parameter A2X_DOWNSIZE = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_MODE = 0, parameter A2X_PP_NUM_BYTES_LOG2 = 0, parameter A2X_PYLD_I = 0, parameter A2X_PYLD_O = 0, parameter A2X_RS_RATIO_LOG2 = 0, parameter A2X_SP_MAX_SIZE = 0, parameter A2X_SP_NUM_BYTES_LOG2 = 0, parameter A2X_UPSIZE = 0, parameter BLW_AS = 0, parameter BLW_RS = 0) (
  input wire pyld_o,
  input wire rs_ratio,
  input wire ds_fixed_len,
  input wire ds_fixed_decomp,
  input wire pyld_i,
  input wire onek_exceed
);
endmodule

module DW_axi_a2x_sp_add_ws #(parameter A2X_AW = 0, parameter A2X_BLW = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_MODE = 0) (
  input wire clk,
  input wire resetn,
  input wire wrap,
  input wire addr_i,
  input wire alast_ac,
  input wire a_ready_i,
  input wire a_fifo_empty,
  input wire sp_os_fifo_vld,
  input wire active_ac,
  input wire alen_i,
  input wire size_1hot,
  input wire size_i,
  input wire alast_as,
  input wire addr2,
  input wire alen2,
  input wire active_as,
  input wire second_burst,
  input wire split,
  input wire snf_wlast,
  input wire trans_en
);
endmodule

module DW_axi_a2x_sp_lk #(parameter A2X_PP_MODE = 0) (
  input wire sp_locked,
  input wire lock_grant,
  input wire unlock_grant,
  input wire lockseq_cmp,
  input wire unlock_seq,
  input wire clk_sp,
  input wire resetn_sp,
  input wire aw_lock_req,
  input wire ar_lock_req,
  input wire aw_unlock_req,
  input wire ar_unlock_req,
  input wire aw_os_unlock,
  input wire ar_os_unlock,
  input wire aw_osw_trans,
  input wire ar_osr_trans
);
endmodule

module DW_axi_a2x_w_pk #(parameter A2X_BLW = 0, parameter A2X_PP_DW = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_MODE = 0, parameter A2X_PP_NUM_BYTES = 0, parameter A2X_PP_NUM_BYTES_LOG2 = 0, parameter A2X_PP_OSAW_PYLD_W = 0, parameter A2X_PP_PYLD_W = 0, parameter A2X_PP_WSTRB_DW = 0, parameter A2X_RS_RATIO = 0, parameter A2X_SP_DW = 0, parameter A2X_SP_NUM_BYTES = 0, parameter A2X_SP_NUM_BYTES_LOG2 = 0, parameter A2X_SP_PYLD_W = 0, parameter A2X_SP_WSTRB_DW = 0) (
  input wire w_fifo_push_n,
  input wire w_pyld_o,
  input wire wrap_ub_len,
  input wire clk,
  input wire resetn,
  input wire wready_i,
  input wire wvalid_i,
  input wire w_pyld_i,
  input wire rs_pyld_i
);
endmodule

module DW_axi_a2x_w_snf #(parameter A2X_BLW = 0, parameter A2X_DOWNSIZE = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_RS_PYLD_W = 0, parameter A2X_RS_RATIO_LOG2 = 0, parameter A2X_SP_MAX_SIZE = 0, parameter A2X_UPSIZE = 0) (
  input wire snf_push_n,
  input wire clk_pp,
  input wire resetn_pp,
  input wire siu_buf_mode,
  input wire siu_snf_awlen,
  input wire wready_pp,
  input wire wvalid_pp,
  input wire wlast_pp,
  input wire rs_pyld_i,
  input wire pk_w_wb_len
);
endmodule

module DW_axi_a2x_w_upk #(parameter A2X_PP_DW = 0, parameter A2X_PP_MAX_SIZE = 0, parameter A2X_PP_MODE = 0, parameter A2X_PP_NUM_BYTES = 0, parameter A2X_PP_NUM_BYTES_LOG2 = 0, parameter A2X_PP_PYLD_W = 0, parameter A2X_PP_WSTRB_DW = 0, parameter A2X_RS_PYLD_W = 0, parameter A2X_RS_RATIO = 0, parameter A2X_SP_DW = 0, parameter A2X_SP_MAX_SIZE = 0, parameter A2X_SP_NUM_BYTES = 0, parameter A2X_SP_NUM_BYTES_LOG2 = 0, parameter A2X_SP_PYLD_W = 0, parameter A2X_SP_WSTRB_DW = 0) (
  input wire w_fifo_pop_n,
  input wire w_pyld_o,
  input wire sp_size,
  input wire clk,
  input wire resetn,
  input wire spc_strobe,
  input wire spc_pop_n_i,
  input wire w_pyld_i,
  input wire rs_pyld_i,
  input wire rs_fifo_empty,
  input wire wready_sp,
  input wire wvalid_sp,
  input wire wlast_sp,
  input wire aw_last
);
endmodule

module DW_axi_a2x_x2x_et #(parameter A2X_DW = 0, parameter A2X_PYLD_W = 0, parameter WRITE_CH = 0) (
  input wire pyld_o,
  input wire pyld_i,
  input wire size_i
);
endmodule

module DW_axi_h2x_r_ns (
  input wire r_hready_resp,
  input wire r_error_resp,
  input wire arvalid,
  input wire rready,
  input wire flush,
  input wire busy,
  input wire clk,
  input wire resetn,
  input wire hwrite,
  input wire hsel,
  input wire hready,
  input wire htrans,
  input wire hburst,
  input wire arready,
  input wire rrvalid,
  input wire rlast,
  input wire rresp_err
);
endmodule

module DW_axi_rs_tpi #(parameter PLD_W = 0, parameter TMO = 0) (
  input wire aclk_i,
  input wire aresetn_i,
  input wire valid_i,
  input wire ready_i,
  input wire payload_i,
  input wire valid_o,
  input wire ready_o,
  input wire payload_o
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

module occap_cmp #(parameter IN_WIDTH = 0, parameter NUM_INS = 0, parameter PW = 0, parameter REG_EN = 0, parameter WIDTH_ARRAY = 0, parameter WIDTH_OFFSET = 0) (
  input wire clk,
  input wire rst_n,
  input wire in0,
  input wire in1,
  input wire cmp_en,
  input wire cmp_poison,
  input wire cmp_poison_full,
  input wire cmp_err,
  input wire cmp_err_full,
  input wire cmp_err_seq,
  input wire cmp_poison_complete
);
endmodule

module ocpar_mr_unpack #(parameter CORE_DATA_WIDTH = 0, parameter CORE_DCERRBITS = 0, parameter CORE_MASK_WIDTH = 0, parameter ECC_EN = 0, parameter INLINE_ECC = 0, parameter PHY_DATA_WIDTH = 0, parameter PHY_MASK_WIDTH = 0) (
  input wire core_ddrc_core_clk,
  input wire core_ddrc_rstn,
  input wire data_in,
  input wire par_in,
  input wire mask_in,
  input wire parity_en,
  input wire parity_type,
  input wire no_ecc,
  input wire mddr_mode,
  input wire data_valid,
  input wire ddrc_cg_en,
  input wire ecc_mask,
  input wire par_err_vec,
  input wire par_err
);
endmodule

module ocpar_poison #(parameter BYTE_WIDTH = 0, parameter DATA_WIDTH = 0, parameter INLINE_ECC = 0, parameter NUM_BYTES = 0, parameter NUM_BYTES_LG2 = 0, parameter OCPAR_DW = 0, parameter PAR_WIDTH = 0) (
  input wire clk,
  input wire rst_n,
  input wire data_in,
  input wire data_valid,
  input wire parity_in,
  input wire parity_in_w,
  input wire byte_num,
  input wire poison_mode,
  input wire poison_en,
  input wire poison_ie_type,
  input wire poison_ie_clr,
  input wire pattern0,
  input wire pattern1,
  input wire parity_out,
  input wire parity_out_w
);
endmodule

module ocpar_rd_gen #(parameter CORE_DATA_WIDTH = 0, parameter DRAM_DATA_WIDTH = 0, parameter ECC_EN = 0, parameter FREQ_RATIO = 0, parameter HBUS = 0, parameter INLINE_ECC = 0, parameter OPT_TIMING_IECC = 0, parameter PAR_DW = 0, parameter PHY_DATA_WIDTH = 0, parameter QBUS = 0, parameter SECDED_LANES = 0, parameter SECDED_LW = 0, parameter SLICE_DW = 0) (
  input wire core_ddrc_core_clock,
  input wire core_ddrc_rstn,
  input wire parity_en,
  input wire parity_type,
  input wire parity_uncorr_ecc,
  input wire quarter_bw,
  input wire half_bw,
  input wire frequency_ratio,
  input wire rd_valid,
  input wire uncorr_err,
  input wire corr_err,
  input wire ecc_en,
  input wire data_in,
  input wire data_in_ecc,
  input wire parity_out,
  input wire parity_out_w
);
endmodule

module ocpar_rt #(parameter CORE_MASK_WIDTH = 0, parameter ECC_EN = 0, parameter INLINE_ECC = 0, parameter OCPAR_INFOW = 0) (
  input wire core_ddrc_core_clk,
  input wire core_ddrc_rstn,
  input wire ocpar_new_addr,
  input wire ocpar_data_end,
  input wire ocpar_data_err,
  input wire ocpar_data_err_ie,
  input wire ocpar_addr_in,
  input wire ocpar_wdata_err_vec,
  input wire reg_ddrc_ecc_mode,
  input wire reg_ddrc_mobile,
  input wire par_wdata_log_byte_loc,
  input wire par_wdata_out_err_pulse,
  input wire par_wdata_out_err_ie_pulse,
  input wire ocpar_addr_out
);
endmodule

module select_net_lite #(parameter NUM_INPUTS = 0, parameter TAG_BITS = 0) (
  input wire clk,
  input wire resetb,
  input wire tags,
  input wire vlds,
  input wire wall_next,
  input wire selected_vld,
  input wire tag_selected,
  input wire selected
);
endmodule
