puts "WEB_TCL_BEGIN_6c0a3dc0"
set _was_run [is_clock_running]
if {$_was_run eq "1"} {
    if {[catch {stop} _serr]} {
        puts "WEB_TCL_ERR_6c0a3dc0:stop failed: $_serr"
        return -code error $_serr
    }
}
if {[catch {set_period -clock clk_core -period 16 -force} _perr]} {
    if {$_was_run eq "1" && "1" eq "1"} { catch {run} }
    puts "WEB_TCL_ERR_6c0a3dc0:$_perr"
    return -code error $_perr
}
if {$_was_run eq "1" && "1" eq "1"} {
    if {[catch {run} _rerr]} {
        puts "WEB_TCL_ERR_6c0a3dc0:run failed after set_period: $_rerr"
        return -code error $_rerr
    }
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
puts "WEB_TCL_DONE_6c0a3dc0"
