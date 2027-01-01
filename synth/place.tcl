# Floorplan, place and buffer the Yosys netlist in OpenROAD, then time it with no false paths. Run from the repo root: make place
# Ideal clock (no CTS), wires estimated from placement, not routed. Design: docs/design/05-synthesis.md, "Post-place timing"
read_lef synth/pdk/NangateOpenCellLibrary.tech.lef
read_lef synth/pdk/NangateOpenCellLibrary.macro.lef
read_lef synth/pdk/fakeram45_1024x32.lef
read_liberty synth/pdk/NangateOpenCellLibrary_typical.lib
read_liberty synth/pdk/fakeram45_1024x32.lib
read_verilog synth/out/layer_ctrl.v
link_design layer_ctrl

# same constraints as sta.tcl, minus its set_false_path
set period $::env(CLK_PERIOD)
create_clock -name clk -period $period [get_ports clk]
set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]
puts "clock_period_ns: $period"

# ---- floorplan: 10x14 macro grid with a 4x8 hole in the middle for the logic ----
# all macro pins are on the left edge, so columns pair up (left one mirrored) and share a pin channel.
# that also leaves the columns next to the hole with their pins facing it. All gaps are whole sites / rows
set mac_w 152.19
set mac_h 107.8
set pin_gap  20.14  ;# between facing pin edges, buffers go here
set back_gap 5.7
set row_gap  5.6
set margin_x 10.07  ;# die edge to core
set margin_y 11.2
set pair_w [expr 2*$mac_w + $pin_gap + $back_gap]
set row_h  [expr $mac_h + $row_gap]
set core_x [expr $margin_x + 5*$pair_w]
set core_y [expr $margin_y + 14*$row_h]
initialize_floorplan -site FreePDK45_38x28_10R_NP_162NW_34O \
    -die_area  [list 0 0 [expr $core_x + $margin_x] [expr $core_y + $margin_y]] \
    -core_area [list $margin_x $margin_y $core_x $core_y]
make_tracks
source synth/pdk/setRC.tcl

set block [ord::get_db_block]
set dbu   [$block getDbUnitsPerMicron]
set rams {}
foreach inst [$block getInsts] { if {[$inst isBlock]} { lappend rams $inst } }
set slots {}
for {set r 0} {$r < 14} {incr r} {
    for {set c 0} {$c < 10} {incr c} {
        if {$r >= 3 && $r < 11 && $c >= 3 && $c < 7} { continue }  ;# the hole
        set x [expr $margin_x + ($c/2)*$pair_w + ($c%2)*($mac_w + $pin_gap)]
        lappend slots [list $x [expr $margin_y + $r*$row_h] [expr {$c % 2 ? "R0" : "MY"}]]
    }
}
if {[llength $rams] != [llength $slots]} { error "[llength $rams] macros but [llength $slots] slots" }
foreach inst $rams slot $slots {
    lassign $slot x y orient
    $inst setOrient $orient
    $inst setLocation [expr round($x*$dbu)] [expr round($y*$dbu)]
    $inst setPlacementStatus FIRM
}
puts "macros_placed: [llength $rams]"

# WNS for three path sets, no exclusions: between registers (flops and macros), the part of those ending at a macro, and everything
proc worst {label args} {
    set path [lindex [find_timing_paths {*}$args] 0]
    puts [format "%s worst slack %.3f" $label [get_property $path slack]]
}
proc report_wns_all {stage} {
    set from [all_registers -clock_pins]
    set ram_pins {}
    foreach inst $::rams { lappend ram_pins {*}[get_pins [$inst getName]/*_in*] }
    puts "---- $stage ----"
    worst "reg2reg"     -from $from -to [all_registers -data_pins]
    worst "into_macros" -from $from -to $ram_pins
    worst "all_paths"
    report_design_area
}

# ---- place ----
set_dont_use {AOI211_X1 OAI211_X1}  ;# same as ORFS
place_pins -hor_layers metal5 -ver_layers metal6
global_placement -density 0.6  ;# 0.45 fills the channels and is slower, 0.8 leaves no room to legalize the buffers
# again now that the cells have positions. The first place_pins runs blind and piles nearly all the ports on one edge
place_pins -hor_layers metal5 -ver_layers metal6
global_placement -density 0.6
estimate_parasitics -placement
report_wns_all "global_placement"

# ---- buffer trees for the nets that hit all 108 macros ----
buffer_ports -inputs -outputs
# the macro lib's default_max_transition, set here because this STA doesn't apply it to the macro pins by itself.
# without it ~1,000 macro pins end up slow (up to 0.98 ns) and nothing flags them
set_max_transition 0.227 [current_design]
repair_design
estimate_parasitics -placement  ;# again, so repair_timing sees the new trees and not the old nets
report_wns_all "repair_design"
repair_timing -setup

# legal positions, then the numbers that get quoted
detailed_placement
check_placement -verbose
estimate_parasitics -placement
report_wns_all "final"
puts "---- final worst paths: reg2reg, then into macros ----"
report_checks -path_delay max -digits 3 -fields {fanout cap slew} -from [all_registers -clock_pins] -to [all_registers -data_pins]
report_checks -path_delay max -digits 3 -fields {fanout cap slew} -to [get_cells -hierarchical -filter "ref_name == fakeram45_1024x32"]
puts "---- final slew / cap violators ----"
report_check_types -violators -max_slew -max_capacitance

# ---- sanity: how full the pin channels got, and where the ports and the logic ended up ----
# one bin per channel per macro row, skipping the stretches that are open to the hole
set hole_x0 [expr $margin_x + $pair_w + $mac_w]
set hole_x1 [expr $margin_x + 3*$pair_w + $mac_w + $pin_gap]
set hole_y0 [expr $margin_y + 3*$row_h]
set hole_y1 [expr $margin_y + 11*$row_h]
array set fill {}
for {set p 0} {$p < 5} {incr p} {
    for {set r 0} {$r < 14} {incr r} { if {$p == 0 || $p == 4 || $r < 3 || $r >= 11} { set fill($p,$r) 0.0 } }
}
set area_all 0.0
set area_hole 0.0
foreach inst [$block getInsts] {
    if {[$inst isBlock]} { continue }
    set box [$inst getBBox]
    set x [expr ([$box xMin] + [$box xMax]) / 2.0 / $dbu]
    set y [expr ([$box yMin] + [$box yMax]) / 2.0 / $dbu]
    set a [expr double([$box xMax] - [$box xMin]) * ([$box yMax] - [$box yMin]) / $dbu / $dbu]
    set area_all [expr $area_all + $a]
    if {$x > $hole_x0 && $x < $hole_x1 && $y > $hole_y0 && $y < $hole_y1} { set area_hole [expr $area_hole + $a]; continue }
    set p  [expr int(($x - $margin_x) / $pair_w)]
    set dx [expr $x - $margin_x - $p*$pair_w - $mac_w]
    set key "$p,[expr int(($y - $margin_y) / $row_h)]"
    if {$dx > 0 && $dx < $pin_gap && [info exists fill($key)]} { set fill($key) [expr $fill($key) + $a] }
}
set bins {}
foreach key [array names fill] { lappend bins [expr 100.0 * $fill($key) / ($pin_gap * $row_h)] }
set bins [lsort -real $bins]
puts [format "channel_fill_pct: median %.1f max %.1f over %d bins" [lindex $bins [expr [llength $bins]/2]] [lindex $bins end] [llength $bins]]
puts [format "std_cell_area_in_hole_pct: %.1f" [expr 100.0 * $area_hole / $area_all]]
array set side {left 0 right 0 bottom 0 top 0}
foreach term [$block getBTerms] {
    set box [$term getBBox]
    set x [expr ([$box xMin] + [$box xMax]) / 2.0 / $dbu]
    set y [expr ([$box yMin] + [$box yMax]) / 2.0 / $dbu]
    if {$x < $margin_x} { incr side(left) } elseif {$x > $core_x} { incr side(right) } elseif {$y < $margin_y} { incr side(bottom) } else { incr side(top) }
}
puts "ports_per_side: [array get side]"
write_db synth/out/placed.db
