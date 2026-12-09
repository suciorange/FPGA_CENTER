puts "WEB_TCL_BEGIN_04c96ae9"
if {[catch {rcm set_master_clock_freq -frequency 250 -startclocks} _merr]} {
    puts "WEB_TCL_ERR_04c96ae9:$_merr"
    return -code error $_merr
}
set _running 0
catch {set _running [is_clock_running]}
puts "WEB_CLK_RUNNING=$_running"
set _clks [list]
catch {set _clks [get_clocks]}
puts "WEB_CLK_LIST=$_clks"
foreach _c $_clks {
    set _p ""
    set _pu ""
    catch {set _p [get_period -clock $_c]}
    catch {set _pu [get_period -clock $_c -powerup]}
    puts "WEB_CLK_ITEM=$_c|$_p|$_pu"
}
set _mf ""
if {[catch {set _mf [rcm get_master_clock_freq]} _merr]} {
    puts "WEB_RCM_MASTER_ERR=$_merr"
} else {
    puts "WEB_RCM_MASTER=$_mf"
}
puts "WEB_REPORT_CLOCKS_BEGIN"
catch {report clocks}
puts "WEB_REPORT_CLOCKS_END"
puts "WEB_REPORT_RCM_BEGIN"
catch {report rcm_groups}
puts "WEB_REPORT_RCM_END"
puts "WEB_TCL_DONE_04c96ae9"
