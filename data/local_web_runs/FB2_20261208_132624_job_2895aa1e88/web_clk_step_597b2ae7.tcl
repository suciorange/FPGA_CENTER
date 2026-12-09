puts "WEB_TCL_BEGIN_597b2ae7"
set _was_run [is_clock_running]
if {$_was_run eq "1"} { catch {stop} }
if {[catch {step -clock clk_core -cycle 10} _err]} { puts "WEB_TCL_ERR_597b2ae7:$_err"; return -code error $_err }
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
puts "WEB_TCL_DONE_597b2ae7"
