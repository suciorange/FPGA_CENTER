add_rack -index 0
add_motherboard -rack 0 -index 0
add_fpga -rack 0 -mb 0 -name FA1 -rev 2

add_eb -rack 0 -mb 0 -fpga FA1 -name DDR4_1 -model EB-V0-XCVP-DDR4-SODIMM-L-R1 -connector TH2V0
add_eb -rack 0 -mb 0 -fpga FA1 -name DEBUG -model EB-V0-DEBUG-R1 -connector TB1V0
add_eb -rack 0 -mb 0 -fpga FA1 -name SERDES -model EB-V0-SERDES-R1 -connector TB2V0
