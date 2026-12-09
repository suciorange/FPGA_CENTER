################################################################################
##                                                                            ##
##                   Unpublished work. Copyright 2025 Siemens                 ##
##              This material contains trade secrets or otherwise             ##
##      confidential information owned by Siemens Industry Software Inc.      ##
##         or its affiliates (collectively, "SISW"), or its licensors.        ##
##        Access to and use of this information is strictly limited as        ##
##        set forth in the Customer's applicable agreements with SISW.        ##
##                                                                            ##
################################################################################

# read all strategies / transitions
global env
source /home/xutao.qiang/RV9200V100/latest/design/fpga/impl_strategies/VP1902/versal/redfpga__strategies.tcl
source $::env(RED_HOME)/partitioner/systems/fpga/xilinx/common/redfpga/redfpga__events.tcl

#define strategies list to be used
foreach strategy $REDFPGA_BUNDLE_EXPLORE_2 {
    set_strategy $strategy -exec "${RED_HOME}/partitioner/systems/fpga/xilinx/common/redfpga/redfpga__strategies_exec.sh"
}

#keep all strategy dirs. cleaned by default
#keep_strategy_dirs

# run the strategies
start $REDFPGA_BUNDLE_EXPLORE_2

