puts "WEB_STAGE:configure"
if {[catch {suppress -id 24486} sup_res]} { puts "WEB_WARN:suppress_24486=$sup_res" }
if {[catch {configure -cfg redcomp.out/outputs/alt_FB2_minimal_hardware.red22.cfg -system system0 -location RA0_MB0_FB2} cfg_res]} {
    puts "WEB_ERROR:configure:$cfg_res"
    return -code error $cfg_res
}
puts "WEB_STAGE:download"
if {[catch {download -v} dl_res]} {
    puts "WEB_ERROR:download:$dl_res"
    return -code error $dl_res
}
puts "WEB_STAGE:clocks_and_reset"
if {[catch {run} run_res]} {
    puts "WEB_ERROR:run:$run_res"
    return -code error $run_res
}
catch {report clocks}
set clk_rc [catch {is_clock_running} clk_val]
if {$clk_rc != 0 || $clk_val ne "1"} {
    puts "WEB_ERROR:clocks:rc=$clk_rc val=$clk_val"
    return -code error "clocks failed"
}
set rst_val "N/A"
if {[catch {reset -deassert RST} rst_res]} {
    puts "WEB_WARN:reset_deassert=$rst_res"
} else {
    catch {set rst_val [get_reset_state -reset RST]}
}
puts "WEB_PROGRAM_COMPLETE clocks=$clk_val RST=$rst_val"
