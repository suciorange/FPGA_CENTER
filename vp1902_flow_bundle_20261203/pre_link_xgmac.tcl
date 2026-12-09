set gt_dir [file normalize [file dirname [info script]]]
set dcp_abs /home/yang.su/F_104/PCIE_PRJ/pipe_adapter/release/pcie_phy_236_1.dcp
set mem_abs /home/yang.su/F_104/PCIE_PRJ/pipe_adapter/release/fb1_pipe_phy_gt_quad_0_0.mem
if {![file isfile $dcp_abs]} {
    error "PCIE_DCP_MISSING $dcp_abs"
}
if {![file isfile $mem_abs]} {
    error "PCIE_FIRMWARE_MISSING $mem_abs"
}
read_checkpoint $dcp_abs
puts "PCIE_PRE_LINK_DCP_READY $dcp_abs"
if {[llength [get_files -all -quiet $mem_abs]] == 0} {
    add_files -norecurse $mem_abs
}
set f [get_files -all -quiet $mem_abs]
if {[llength $f] != 1} {
    error "PCIE_FIRMWARE_FILE_COUNT [llength $f]"
}
set_property FILE_TYPE {STATIC MEMORY FILE} $f
set_property SCOPED_TO_REF fb1_pipe_phy_gt_quad_0_0 $f
set_property SCOPED_TO_CELLS {inst/quad_inst} $f
set_property USED_IN {synthesis implementation simulation} $f
if {![get_property USED_IN_IMPLEMENTATION $f]} {
    error "PCIE_FIRMWARE_NOT_USED_IN_IMPLEMENTATION"
}
report_property $f
puts "PCIE_PRE_LINK_FIRMWARE_READY $mem_abs"
