if {[catch {reset -assert RST} r1]} { puts "WEB_RESET_ERROR_317236a7:$r1"; return -code error $r1 }
set s1 [get_reset_state -reset RST]
puts "WEB_RESET_ASSERT=$s1"
if {[catch {reset -deassert RST} r2]} { puts "WEB_RESET_ERROR_317236a7:$r2"; return -code error $r2 }
set s2 [get_reset_state -reset RST]
puts "WEB_RESET_DEASSERT=$s2"
if {$s2 ne "De-assert"} { puts "WEB_RESET_ERROR_317236a7:state=$s2"; return -code error "RST state=$s2" }
puts "WEB_RESET_COMPLETE_317236a7"
