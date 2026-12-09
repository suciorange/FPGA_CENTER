# FINAL Cabling Summary: 
#   Feasible cable assignment solution with Initial cost (sqrt): 2622, Final cost (sqrt): 21.2623, Total Used Cables: 3
#   USED/MAX Connectors Matrix
# +============+===================+===================+
# | Part \ Res |LVDS Connectors    |All Connectors     |
# |            |   Use/Max         |   Use/Max         |
# +------------|-------------------|-------------------+
# |MB1_FA1     |        3/10       |        3/10       |
# |            |     30.00%        |     30.00%        |
# |------------|-------------------|-------------------|
# |MB1_FA2     |        3/12       |        3/12       |
# |            |     25.00%        |     25.00%        |
# |------------|-------------------|-------------------|
# |MB1_FB1     |        0/12       |        0/12       |
# |            |     0.00%         |     0.00%         |
# |------------|-------------------|-------------------|
# |MB1_FB2     |        0/12       |        0/12       |
# |            |     0.00%         |     0.00%         |
# +------------+-------------------+-------------------+
# |    TOTAL   |        6/46       |        6/46       |
# +============+===================+===================+
#   CONNECTORS USAGE (LVDS CABLING)
# +-------------+-------------+-------------+-------------+-------------+-------------+
# | From \ To   | MB1_FA1     | MB1_FA2     | MB1_FB1     | MB1_FB2     | Interface   |
# +-------------+-------------+-------------+-------------+-------------+-------------+
# | MB1_FA1     |           0 |           3 |           0 |           0 |           0 |
# | MB1_FA2     |           3 |           0 |           0 |           0 |           0 |
# | MB1_FB1     |           0 |           0 |           0 |           0 |           0 |
# | MB1_FB2     |           0 |           0 |           0 |           0 |           0 |
# | Interface   |           0 |           0 |           0 |           0 |           0 |
# +-------------+-------------+-------------+-------------+-------------+-------------+
# |  TOTAL      |           3 |           3 |           0 |           0 |           0 |
# +-------------+-------------+-------------+-------------+-------------+-------------+
# 

# Intra-motherboard LVDS cables : Motherboard 1
add_hard_cable_assignment MB1/FA1/BA0 MB1/FA2/BB2 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/BA1 MB1/FA2/BB1 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/BA2 MB1/FA2/BB0 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/BB0 MB1/FA2/BA2 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/BB1 MB1/FA2/BA1 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/BB2 MB1/FA2/BA0 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/TA0 MB1/FA2/TB2 -cable_model IC-PDS-CABLE-R1
add_hard_cable_assignment MB1/FA1/TB1 MB1/FA2/TA1 -cable_model IC-PDS-CABLE-R1

set_autoconnect_max_cables 8 -type lvds
set_autoconnect_max_cables 0 -type mgt
