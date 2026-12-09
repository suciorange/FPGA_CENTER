createProject boardgen/outputs/profpga_cs_project -overwrite
openProject boardgen/outputs/profpga_cs_project/profpga_cs_project.bpr
set profpga_cs_project [getActiveProject]
set RA0 [addRack RA0]
set RA0_MB0 [addBoard MB-CS-6M-R1 -locations RA0]
setBackendInfo $RA0_MB0 -type TCP -tcp 1.2.3.4:40004
set RA0_MB0_FA1 [addBoard FM-CS-XCVP1902-R2 -locations  [getHierarchicalPath $RA0_MB0].FA1]
setBackendInfo $RA0_MB0_FA1 -type TCP -tcp 1.2.3.4:53533
set RA0_MB0_FA1_DDR4_1 [addBoard EB-V0-XCVP-DDR4-SODIMM-L-R1 -locations  [getHierarchicalPath $RA0_MB0_FA1].TH2V0]
set RA0_MB0_FA1_DEBUG [addBoard EB-V0-DEBUG-R1 -locations  [getHierarchicalPath $RA0_MB0_FA1].TB1V0]
set RA0_MB0_FA1_SERDES [addBoard EB-V0-SERDES-R1 -locations  [getHierarchicalPath $RA0_MB0_FA1].TB2V0]
closeProject boardgen/outputs/profpga_cs_project/profpga_cs_project.bpr -saveChanges yes
