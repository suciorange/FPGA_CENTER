#map_reset -reset [list {RST}] -generator RCM_CD -index 0 -type STROBE1
#set_profpga_sync_events {{RST 0} {sleep 10} {RST 1}}
#set_profpga_config_file $env(CFG_PY)
#generate_vivado_report -task pnr -phase post_link -report drc -disable 
#generate_vivado_report -task pnr -phase pre_opt -report drc -disable
#generate_vivado_report -task pnr -phase post_opt -report drc  -disable
#generate_vivado_report -task pnr -phase post_place -report drc -disable
#generate_vivado_report -task synthesis -report drc -disable
#
#generate_vivado_report -task pnr -phase post_link -report utilization -disable 
#generate_vivado_report -task pnr -phase pre_opt -report utilization -disable
#generate_vivado_report -task pnr -phase post_opt -report utilization  -disable
#generate_vivado_report -task pnr -phase post_place -report utilization -disable
#generate_vivado_report -task synthesis -report utilization -disable
#
#generate_vivado_report -task pnr -phase post_link -report timing -disable 
#generate_vivado_report -task pnr -phase pre_opt -report timing -disable
#generate_vivado_report -task pnr -phase post_opt -report timing  -disable
#generate_vivado_report -task pnr -phase post_place -report timing -disable
#generate_vivado_report -task synthesis -report timing -disable
#
#generate_vivado_report -task pnr -phase post_link -report io -disable 
#generate_vivado_report -task pnr -phase pre_opt -report io -disable
#generate_vivado_report -task pnr -phase post_opt -report io  -disable
#generate_vivado_report -task pnr -phase post_place -report io -disable
#generate_vivado_report -task synthesis -report io -disable
#
#generate_vivado_report -task pnr -phase post_link -report ram -disable 
#generate_vivado_report -task pnr -phase pre_opt -report ram -disable
#generate_vivado_report -task pnr -phase post_opt -report ram  -disable
#generate_vivado_report -task pnr -phase post_place -report ram -disable
#
#generate_vivado_report -task pnr -phase post_link -report  clock -disable 
#generate_vivado_report -task pnr -phase pre_opt -report    clock -disable
#generate_vivado_report -task pnr -phase post_opt -report   clock  -disable
#generate_vivado_report -task pnr -phase post_place -report clock -disable
#
#generate_vivado_dcp -task pnr -phase post_link -disable 
#generate_vivado_dcp -task pnr -phase pre_opt -disable
#generate_vivado_dcp -task pnr -phase post_opt -disable
#generate_vivado_dcp -task pnr -phase post_place -disable
#generate_vivado_dcp -task synthesis  -disable
#generate_vivado_dcp -task pnr -phase post_route -disable
#disable_quartus_intermediate_snapshots true

set gt_xgmac_dir [file normalize [file join [file dirname [info script]] .. gt_xgmac]]
add_vivado_command_files -task pnr -phase pre-link \
    -file [file join $gt_xgmac_dir pre_link_xgmac.tcl] -fpga RA0_MB0_FA1
add_vivado_command_files -task pnr -phase post-link \
    -file [file join $gt_xgmac_dir post_link_audit_xgmac.tcl] -fpga RA0_MB0_FA1
add_backend_constraint_files -task pnr \
    -file [file join $gt_xgmac_dir xgmac_physical.xdc] -fpga RA0_MB0_FA1
