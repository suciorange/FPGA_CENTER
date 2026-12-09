# Scope this file to pcie_phy_236_1. J2 uses Bank 220, GTYP channel 0.
set fb1_pipe_quad [get_cells -hierarchical -filter {REF_NAME == GTYP_QUAD}]
if {[llength $fb1_pipe_quad] != 1} {
    error "Expected one GTYP Quad inside pcie_phy_236_1"
}
set_property LOC GTYP_QUAD_S2X0Y1 $fb1_pipe_quad
