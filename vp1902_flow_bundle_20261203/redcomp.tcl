
####Jeffrey created on 3/10/2022 
#modified on 3/31/2022 to take in 2021.12_2 version update
#modified on 7/2/2022 to suite 2022.6 version
#Jeffrey modified on 12/26/2022 to follow 2022.12 version
####template file

############## Redcomp Settings ##############

#############pathbrowser and probelless debug########################
#enable_path_browser
#enable_probeless_debug
#enable_reconstruction
#probeless debug, see redcomp.out/outputs/debug_probeless_template.tcl
#./wrap/generate/outputs/debug_probeless_template.tcl
#####################
#set_rcm_group_master_clock_frequency -group grp1  -freq 240.000 -force_unaligned true
#set_message_severity suppress -ids wrap-45103
###########general###############
#enable_tbx
set_rtlc_options -enable_red_param_dsp -allow_ISL
set_rtlc_options -allow_4ST
set_rtlc_options -allow_CVD
set_rtlc_options -allow_GSD
set_rtlc_options -allow_IAD
set_rtlc_options -allow_mdr_on_reg
set_rtlc_options -allow_UFO
set_rtlc_options -allow_ISL
set_rtlc_options -allow_IVM

#set_rtlc_options -allow_4ST_for_mod nic400_ib_apb_group0_ib_downsize_wr_mux_sys
#set_veloce_settings comp_settings.tcl
#import Veloce setting

set_task_verbosity 2 -tasks [get_tasks condition]
#1 is default, 2 is high
############################################


#allow_probe_on_clock_pin u0_DUT.u0_rvsilicon_p470.u_P470_CoreIPSubsystem.debug_systemjtag_jtag_TCK
#allow_probe_on_clock_pin u0_DUT.u0_cpu_ss.u0_rvsilicon_p470mc8.u_RVsilicon_P470_CoreIPSubsystem.debug_systemjtag_jtag_TCK
allow_probe_on_clock_pin u0_cpu_ss.u0_c920_top_wrapper.u_c920_top.pll_cpu_clk
allow_probe_on_clock_pin u0_cpu_ss.u0_c920_top_wrapper.u_c920_top.sys_apb_clk
allow_probe_on_clock_pin u0_cpu_ss.u0_c920_top_wrapper.u_c920_top.pic_clk
allow_probe_on_clock_pin u0_cpu_ss.u0_c920_top_wrapper.u_c920_top.x_tdt_dmi_top.pad_tdt_dtm_tclk
allow_probe_on_clock_pin u0_cpu_ss.u0_c920_top_wrapper.u_c920_top.x_tdt_dmi_top.x_tdt_dmi.x_tdt_dmi_dtm_top.x_tdt_dmi_dtm_chain.tclk
allow_probe_on_clock_pin u0_nic400_periph.m_apb4_groupclk
allow_probe_on_clock_pin u0_nic400_periph.s_axi4_periphclk
allow_probe_on_clock_pin u0_nic400_periph.m_axi4_romclk
set_remove_probe_on_clock_pin true
#############rtlc steps###################
#add_force_file force.tcl
add_tie_net_file tie.tcl
add_debug_file probe.tcl
set_preserve_unused_sdc_clock FPGA_XGMAC_FREERUN_200M
#adding RTL probe
#add_force_file force.tcl

#set_optimization_mode performance
#opt mode could be capacity, performance or none

#set_top_module RV9200V100
set_top_module FPGA_TOP
###############################################


##################condition########################
#fix_multidriver_nets -enable -mode wor
#fix_multidriver_nets -enable -mode veloce -report normal

#set_message_severity suppress -ds condition-31031
#####################################################


################qualify###########################
#set_message_severity suppress -ids qualify-31291
#allow_probe_clock_pin
################################################


#source part_cable_assignments.tcl


############## Partition Settings ##############
##FPGA utilization 0.6,0.7,0.75,0.8
#set_filling_rate -resources {lut} 0.7 -targets MB1_FA1
#set_filling_rate -resources {lut} 0.7 -targets MB1_FA2
#set_filling_rate -resources {lut} 0.9 -targets MB1_TA1
#set_filling_rate 0.0 -targets MB1_FB1
#set_filling_rate 0.0 -targets MB1_FB2
#set_partition_distrib_filling_rate -resources lut -lower_limit 0.6 -upper_limit 0.9
#set_partition_distrib_filling_rate -resources lut -upper_limit 0.9
#set_partition_distrib_mode machlist
#set_partition_distrib_intervals 10
enable_part_congestion_reporting
set_reddsp_min_dsp_input_size 4
set_partition_iterations 50
#set_phd_file /home/jchen/vps_examples/board_project/eight_19p/boardgen/outputs/hardware.phd
set_phd_file ./hardware.phd
#set_phd_file ./dual_vu19p.phd
#set_phd_file ./dual_ddr.phd

#using redboardgen -target profpga -cfg <project>.cfg

set_rdc_file rv9200.rdc




create_pinmux_config -name user_pinmux_config -type RED_XAF -differential -source_sync -serdes_width 8 -data_rate 2400 -transmission_error true -tx_data_synchronizer false -tx_pipe true -iostandard DIFF_POD12
assign_pinmux_config -name user_pinmux_config




#enable_autoconnect
#create_pinmux_config -name RED_DAF_config -type RED_DAF -data_rate 800
#create_pinmux_config -name RED_DAF8M_config -type RED_DAF8M -data_rate 1600
###modify by jzl 20240318
#create_pinmux_config -name RED_DAF8M_config -type RED_DATM -data_rate 1200
#create_pinmux_config -name {rv9300_pinmux_config} -type RED_DAF8M -data_rate 1200 -transmission_error false -tx_data_synchronizer false -tx_pipe true
#assign_pinmux_config -name {rv9300_pinmux_config}
#assign_pinmux_config -name RED_DAF8M_config
# set_pinmux_pipe_based_softmux true
# set_inter_slr_pinmux true
#set_pinmux_pipe_based_softmux true -fpgas [list MB1_FA1 MB1_FA2]
#maybe change to RED_DAF8M using ioserdes for ultrascal+ architecture
#assign_pinmux_config -name RED_DAF8M_config

#uram filling rate issue has been fixed in 2022.12, so this option should be no longer needed
#set_redmem_uram_limit 131072

###commented by johnson on 2023/11/12
#set_auto_replication
#equals to set_auto_replication -use_timing_opt

######################################################


####################route##################
#set_message_severity suppress -ids route_15365
#configure_tasks route -constraints_file route.tcl
#############################################


############wrap######################
source wrap_settings.tcl
#####################################






############## Distribution Settings ##############
#create_distrib_tags red -machine_list machine.list -distrib_flow machlist

#create_distrib_tags red -lsf_queue all.q -distrib_flow lsf -lsf_options {"-P yangjian -R 'select[mem>1] rusage[mem=32]'"}
#create_distrib_tags red -lsf_queue syn -distrib_flow lsf -lsf_options {"-R 'select[mem>1] rusage[mem=32]'"}
create_distrib_tags red -lsf_queue fpga -distrib_flow lsf -lsf_options {"-R 'select[mem>1024] rusage[mem=1024]'"}
create_distrib_tags red1 -lsf_queue fpga -distrib_flow lsf -lsf_options {"-R 'select[mem>1024] rusage[mem=15360]'"}
#create_distrib_tags red -lsf_queue normal -distrib_flow lsf -lsf_options {"-m node05 -R 'select[mem>1] rusage[mem=40960]'"}

configure_tasks [get_tasks] -distrib_tag red
configure_tasks [get_tasks -rtl_partitions_tasks] -rtl_partitions_distrib_tag red1
############## FPGA Configuration ##############
#create_spnr_tags tag_spnr -pnr_settings pnr_settings.tcl -strategy_profile ./strategies_all__start_now.tcl
#create_spnr_tags tag_spnr -pnr_settings pnr_settings.tcl
create_spnr_tags tag_spnr -pnr_settings pnr_settings.tcl -strategy_profile ./strategies_all__start_now.tcl
configure_fpgas [get_fpgas] -spnr_tags tag_spnr

#create_spnr_tags tag_mb1_fa1 -pnr_settings pnr_settings.tcl -strategy_profile ./FA1/strategies_all__start_now.tcl
#configure_fpgas [get_fpgas MB1_FA1] -spnr_tags tag_mb1_fa1
#create_spnr_tags tag_mb1_fa2 -pnr_settings pnr_settings.tcl -strategy_profile ./FA2/strategies_all__start_now.tcl
#configure_fpgas [get_fpgas MB1_FA2] -spnr_tags tag_mb1_fa2
#create_spnr_tags tag_redfpga -pnr_settings pnr_settings.tcl -strategy_profile ./strategies_all__start_now.tcl -strategy REDFPGA_ALL_STRATEGIES 
#configure_fpgas [get_fpgas] -spnr_tags tag_redfpga

############## Veloce Settings ##############

############## Redcomp Child Tools Settings ##############


##GGCC method2 to use bufgmux
#set_ggcc_bufgmux_clock clk_mux.CLK_OUT
#set_ggcc_use_bufgmux_for_clock_mux true
#set_control ggcc_control_net u0_DUT.u0_rvsilicon_p470__debug_systemjtag_jtag_TDO_data
#set_control ggcc_control_net u0_DUT.u0_rvsilicon_p470__debug_systemjtag_jtag_TDO_driven
#

#read_backend_ip -file xxx.dcp -task pnr

#redverify -external_models TB.v
#redverify -external_top TB
#
#set_control ggcc_remove_stability_latch all
#

#to enable certus deumping in each SLR
#set_pd_forward_event true
#set input/output delay related to RGMII
add_backend_constraint_files -task pnr -file "rgmii.xdc" -synth vivado -type read_xdc
add_backend_constraint_files -task pnr -file "set_none.xdc" -synth vivado -type read_xdc
add_backend_constraint_files -task pnr -file "xgmac_clk.xdc" -synth vivado -type read_xdc
#add_backend_constraint_files -task pnr -file "./Combinatorial_Loop.xdc" -synth vivado -type read_xdc
disable_combinational_loop_detection
read_backend_ip -task pnr -file /home/xutao.qiang/RV9200V100/DE0.8.1/design/fpga/model/model_vivado_prj/rgmii_txclk_synth_1/rgmii_txclk.dcp
read_backend_ip -task pnr -file /home/xutao.qiang/RV9200V100/DE0.8.1/design/fpga/model/model_vivado_prj/rgmii_txclk_dynamic/rgmii_txclk_dynamic.gen/sources_1/ip/rgmii_txclk_dynamic/rgmii_txclk_dynamic.dcp
read_backend_ip -task pnr -file /home/xutao.qiang/RV9200V100/DE0.8.2/design/fpga/single_vp1902_per_p7_2core_rgmii_npu_phase_shift/rtl/MMCM_Global_buffer/Global_buffer/Global_buffer.srcs/sources_1/ip/clk_wizard_1/clk_wizard_1.xci

set_rtlc_options -enable_red_param_dsp
set_rtlc_options -fpga_mult_macro_size 8

set_redmem_uram_size_limit 36864
set_redmem_lutram_size_limit 1024

set_filling_rate -resources {lutram} 0.02
set_filling_rate -resources {lut} 0.85
enable_multidriver_resolution
#ROM backdoor load
set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_periph_subs.u0_axi2rom128.u_rom.u_0_0_ROM_5120X64.mem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_periph_subs.u0_axi2rom128.u_rom.u_0_0_ROM_5120X64.mem}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_periph_subs.u0_axi2rom128.u_rom.u_0_1_ROM_5120X64.mem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_periph_subs.u0_axi2rom128.u_rom.u_0_1_ROM_5120X64.mem}
#Efuse backdoor load
set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_periph_subs.u0_periph_ss0.u0_efuse_ctrl.u0_op.efuse_4k.u0_efuse.fuse_data}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_periph_subs.u0_periph_ss0.u0_efuse_ctrl.u0_op.efuse_4k.u0_efuse.fuse_data}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_ppe_buf.rx_ppe.u_rx_post_proc.checksum_inst.hnpa_checksum.ip_checksum_inst.d_addr_8d_128w_inst.ustd_reg_fifo.fifoMem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_ppe_buf.rx_ppe.u_rx_post_proc.checksum_inst.hnpa_checksum.ip_checksum_inst.d_addr_8d_128w_inst.ustd_reg_fifo.fifoMem}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.tx_top.tx_pkt_send.tx_rd_pkt.tx_pkt_parser_inst.checksum_wrap_inst.hnpa_checksum.ip_checksum_inst.d_addr_8d_128w_inst.ustd_reg_fifo.fifoMem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.tx_top.tx_pkt_send.tx_rd_pkt.tx_pkt_parser_inst.checksum_wrap_inst.hnpa_checksum.ip_checksum_inst.d_addr_8d_128w_inst.ustd_reg_fifo.fifoMem}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_mac_pre.mac_top_rx_adapter.mac_rx_sch_u0.fwft_dcfifo_mac_rx_sch_ram_wrapper_u0.com_dcfifo_mac_shared_ram_wrapper_u0.mac_shared_ram_wrapper_u0.ram_1r1w_16x16_u0.mem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_mac_pre.mac_top_rx_adapter.mac_rx_sch_u0.fwft_dcfifo_mac_rx_sch_ram_wrapper_u0.com_dcfifo_mac_shared_ram_wrapper_u0.mac_shared_ram_wrapper_u0.ram_1r1w_16x16_u0.mem}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_mac_pre.mac_top_rx_adapter.mac_rx_sch_u0.fwft_dcfifo_mac_rx_sch_ram_wrapper_u1.com_dcfifo_mac_shared_ram_wrapper_u0.mac_shared_ram_wrapper_u0.ram_1r1w_16x16_u0.mem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_mac_pre.mac_top_rx_adapter.mac_rx_sch_u0.fwft_dcfifo_mac_rx_sch_ram_wrapper_u1.com_dcfifo_mac_shared_ram_wrapper_u0.mac_shared_ram_wrapper_u0.ram_1r1w_16x16_u0.mem}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_mac_pre.mac_top_rx_adapter.mac_rx_sch_u0.fwft_dcfifo_mac_rx_sch_ram_wrapper_u8.com_dcfifo_mac_shared_ram_wrapper_u0.mac_shared_ram_wrapper_u0.ram_1r1w_16x16_u0.mem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_hnpa.rx_top.rx_mac_pre.mac_top_rx_adapter.mac_rx_sch_u0.fwft_dcfifo_mac_rx_sch_ram_wrapper_u8.com_dcfifo_mac_shared_ram_wrapper_u0.mac_shared_ram_wrapper_u0.ram_1r1w_16x16_u0.mem}

set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_cdns_pciex1.databahn_top0_mod.i_DTI_top.i_DTI_Slave_afifo.afifo_wclklog.mem}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_hsio_ss.u0_cdns_pciex1.databahn_top0_mod.i_DTI_top.i_DTI_Slave_afifo.afifo_wclklog.mem}

#add security module
set_redmem_backdoor {FPGA_TOP.u0_DUT.u0_stg_ss.u0_rv_pqc.u_dsa.u_ntt.u_bu1.ctx_a}
enable_redmem_backdoor -redmem_instance {FPGA_TOP.u0_DUT.u0_stg_ss.u0_rv_pqc.u_dsa.u_ntt.u_bu1.ctx_a}
#set_rtlc_options -mem_attribs_file mem.list
#set_rtlc_options -allow_memory_annotation
#set_mux_ratio 1 -signal {cnt1[0]_redGGCC_pos_en_int}
#set_mux_ratio 1 -signal {MB1_FA1_part_u0_clkrst_root_rtlcreg_rstn_crg_r_redGGCC_TbxEn}
# set_mux_ratio 1 -signal {u0_ncore_gen_wrapper__ncore_debug_atu_config_pready}
# set_mux_ratio 1 -signal {u0_ncore_gen_wrapper__ncore_debug_atu_config_pslverr}
# set_mux_ratio 1 -signal {u0_nic400_periph__pwrite_m_apb4_periphss1}
# set_mux_ratio 1 -signal {u0_sys_crg__clk_u0_lbc_pclk_redGGcc_Orig4En}
#set_mux_ratio 1 -signal {u0_clkrst_root__rstn_bus}
#set_mux_ratio 1 -signal {u0_sys_crg__rstn_u0_ncore_gen_wrapper_debug_apb_sub_reset_n}
#set_mux_ratio 1 -signal {u0_sys_crg__rstn_u0_ncore_gen_wrapper_io_hsio_sub_reset_n}
#set_mux_ratio 1 -signal {u0_sys_crg__rstn_u0_ncore_gen_wrapper_io_stg_sub_reset_n}
#set_mux_ratio 1 -signal {u0_sys_crg__rstn_u0_ncore_gen_wrapper_sys_main_sub_reset_n}
# set_mux_ratio 1 -signal {u0_clkrst_root__rstn_crg_redGGcc_Bv}
# set_mux_ratio 1 -signal {}
# set_mux_ratio 1 -signal {}
#set_no_clock {RV9200V100.u0_sys_iomux.u0_sys_iomux_fmux.fmux_o25_sel[0]}
#set_no_clock {RV9200V100.u0_sys_iomux.u0_sys_iomux_fmux.fmux_o25_sel[1]}
#set_no_clock {RV9200V100.u0_sys_iomux.u0_sys_iomux_fmux.fmux_o25_sel[2]}
#set_no_clock {RV9200V100.u0_sys_iomux.u0_sys_iomux_fmux.fmux_o25_sel[3]}
#set_no_clock {RV9200V100.u0_sys_iomux.u0_sys_iomux_fmux.fmux_o25_sel[4]}
#set_no_clock {RV9200V100.u0_sys_iomux.u0_sys_iomux_fmux.fmux_o25_sel[5]}





set_no_clock {FPGA_TOP.u0_DUT.u0_dw_apb_iic__ic_smbsus_out_n}
set_no_clock {FPGA_TOP.u0_DUT.u0_dw_apb_uart_485__de}
set_no_clock {FPGA_TOP.u0_DUT.u0_dw_apb_spi__ss_3_n}
set_no_clock {FPGA_TOP.u0_DUT.u0_dw_apb_spi__ss_2_n}
set_no_clock {FPGA_TOP.u0_DUT.u0_dw_apb_uart_485__re}
set_no_clock {FPGA_TOP.u0_DUT.u1_dw_apb_spi__ss_2_n}
set_no_clock {FPGA_TOP.u0_DUT.u1_dw_apb_iic__ic_smbsus_out_n}
set_no_clock {FPGA_TOP.u0_DUT.u1_dw_apb_spi__ss_3_n}
set_no_clock {FPGA_TOP.u0_DUT.u1_dw_apb_uart_485__de}
set_no_clock {FPGA_TOP.u0_DUT.u2_dw_apb_iic__ic_smbsus_out_n}
set_no_clock {FPGA_TOP.u0_DUT.u1_dw_apb_uart_485__re}
set_no_clock {FPGA_TOP.u0_DUT.u2_dw_apb_uart_485__de}
set_no_clock {FPGA_TOP.u0_DUT.u3_dw_apb_iic__ic_smbsus_out_n}
set_no_clock {FPGA_TOP.u0_DUT.u2_dw_apb_uart_485__re}
set_no_clock {FPGA_TOP.u0_DUT.u3_dw_apb_uart_485__de}
set_no_clock {FPGA_TOP.u0_DUT.u3_dw_apb_uart_485__rts_n}
set_no_clock {FPGA_TOP.u0_DUT.u3_dw_apb_uart_485__re}
set_no_clock {FPGA_TOP.u0_DUT.u3_dw_apb_uart_485__sout}
set_no_clock {FPGA_TOP.u0_DUT.u6_dw_apb_iic__ic_smbsus_out_n}
set_no_clock {FPGA_TOP.u0_DUT.u0_sys_iomux.u0_sys_iomux_cfg__u0_sys_iomux_share_i_u0_p520_top_wrapper_jtag_dtm_tclk_sel}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}
#set_no_clock {}






configure_no_clocks -tristate_enable true
configure_no_clocks -mux_select true

