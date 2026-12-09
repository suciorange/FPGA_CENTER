#set red_vivado_generate_dcp
#set red_vivado_generate_report
##set red_vivado_generate_dcp_options {"-enable 1 -phase all"}
##set red_vivado_generate_report_options {"-enable 1 -phase all"}
#set red_vivado_generate_dcp_options {"-enable 1 -phase post-place"}
#set red_vivado_generate_dcp_options {"-enable 1 -phase post-route"}
#set red_vivado_generate_report_options {"-enable 1 -phase post-place"}
#set red_vivado_generate_report_options {"-enable 1 -phase post-route"}
#set red_vivado_report_difficult_modules_options "-enable 1 -run_design_analysis 1 -enable_bloat 1 -bloat_value LOW"
##set red_vivado_insert_bufg_hfn_options "enable 1 -max_bufg 6"

generate_dcp -phase "post-place"
generate_dcp -phase "post-route"

