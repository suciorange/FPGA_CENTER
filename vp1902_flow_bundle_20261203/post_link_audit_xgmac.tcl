set gt_dir [file normalize [file dirname [info script]]]
set mem_abs /home/yang.su/F_104/PCIE_PRJ/pipe_adapter/release/fb1_pipe_phy_gt_quad_0_0.mem
set f [get_files -all -quiet $mem_abs]
if {[llength $f] != 1} {
    error "PCIE_POST_LINK_FIRMWARE_FILE_COUNT [llength $f]"
}
foreach {property expected} {
    FILE_TYPE {STATIC MEMORY FILE}
    USED_IN_IMPLEMENTATION 1
    SCOPED_TO_REF fb1_pipe_phy_gt_quad_0_0
    SCOPED_TO_CELLS inst/quad_inst
} {
    set actual [get_property $property $f]
    if {$actual ne $expected} {
        error "PCIE_POST_LINK_$property=$actual EXPECTED=$expected"
    }
}
foreach phase {synthesis implementation simulation} {
    if {[lsearch -exact [get_property USED_IN $f] $phase] < 0} {
        error "PCIE_POST_LINK_USED_IN_MISSING $phase"
    }
}
set sim_device_cell [get_cells -quiet {part/u0_DUT/u0_hsio_ss/u0_cdns_torrent_phy_x4_pcs/bufg_gt_sysclk}]
if {[llength $sim_device_cell] != 1} {
    error "PCIE_POST_LINK_SIM_DEVICE_CELL_COUNT [llength $sim_device_cell]"
}
set sim_device [get_property SIM_DEVICE $sim_device_cell]
if {$sim_device ne "VERSAL_PREMIUM"} {
    error "PCIE_POST_LINK_SIM_DEVICE $sim_device EXPECTED VERSAL_PREMIUM"
}
set phy_path part/u0_DUT/u0_hsio_ss/u0_cdns_torrent_phy_x4_pcs/u_pcie_phy_236_1
set quads [get_cells -hier -quiet -filter "REF_NAME == GTYP_QUAD && NAME =~ $phy_path/*"]
if {[llength $quads] != 1} {
    error "PCIE_POST_LINK_USER_QUAD_COUNT [llength $quads]"
}
set quad [lindex $quads 0]
set memory_init [get_property MEMORY_INIT_FILE $quad]
if {[file tail $memory_init] ne [file tail $mem_abs]} {
    error "PCIE_POST_LINK_MEMORY_INIT_FILE $memory_init EXPECTED $mem_abs"
}
set loc [get_property LOC $quad]
if {$loc ne "GTYP_QUAD_S2X0Y1"} {
    error "PCIE_POST_LINK_GTYP_LOC $loc EXPECTED GTYP_QUAD_S2X0Y1"
}
set ltssm_pins [get_pins -quiet $phy_path/ltssm_state_pclk*]
if {[llength $ltssm_pins] != 6} {
    error "PCIE_POST_LINK_LTSSM_PIN_COUNT [llength $ltssm_pins]"
}
set ltssm_sources {}
foreach pin [lsort $ltssm_pins] {
    set sources [all_fanin -flat -startpoints_only $pin]
    if {[llength $sources] == 0} {
        error "PCIE_POST_LINK_LTSSM_NO_DRIVER $pin"
    }
    lappend ltssm_sources "$pin <= $sources"
}
file mkdir [file join $gt_dir outputs]
set strategy [file tail [file normalize [pwd]]]
set report [open [file join $gt_dir outputs post_link_firmware_${strategy}.rpt] w]
puts $report "MEM=$mem_abs"
puts $report "GT=$quad"
puts $report "LOC=$loc"
puts $report "MEMORY_INIT_FILE=$memory_init"
puts $report "SIM_DEVICE=$sim_device"
puts $report "LTSSM_PIN_COUNT=[llength $ltssm_pins]"
foreach source $ltssm_sources {
    puts $report "LTSSM_CONNECTION=$source"
}
foreach property {FILE_TYPE USED_IN USED_IN_IMPLEMENTATION SCOPED_TO_REF SCOPED_TO_CELLS} {
    puts $report "$property=[get_property $property $f]"
}
close $report
puts "PCIE_POST_LINK_FIRMWARE_AUDIT_PASS $quad"
