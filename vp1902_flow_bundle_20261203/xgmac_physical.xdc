set pcie_phy part/u0_DUT/u0_hsio_ss/u0_cdns_torrent_phy_x4_pcs/u_pcie_phy_236_1
set quad [get_cells -hier -quiet -filter "REF_NAME == GTYP_QUAD && NAME =~ $pcie_phy/*"]
if {[llength $quad] != 1} {
    error "PCIE_USER_QUAD_COUNT [llength $quad]"
}
set_property LOC GTYP_QUAD_S2X0Y1 $quad
puts "PCIE_PHYSICAL_LOC_PASS $quad"
