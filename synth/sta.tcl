# OpenSTA on the Yosys netlist. Pre-layout: no placement, no extracted wires. Run from the repo root: make sta
read_liberty synth/pdk/NangateOpenCellLibrary_typical.lib
read_liberty synth/pdk/fakeram45_1024x32.lib
read_verilog synth/out/layer_ctrl.v
link_design layer_ctrl

# one clock, CLK_PERIOD ns from make. IO delays are 0, so testbench-port paths (like out_raddr -> out_rdata) count too
set period $::env(CLK_PERIOD)
create_clock -name clk -period $period [get_ports clk]
set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]
puts "clock_period_ns: $period"

# ---- all paths ----
# this one is dominated by the nets that fan out to all 108 macros (about 1,730 pins, ~10 pF on one cell).
# they need buffer trees, and this OpenROAD only builds those after placement, so the number here is not an fmax
puts "---- all paths ----"
report_checks -path_delay max -digits 3
report_worst_slack -max -digits 3

# ---- core: memory interface left out ----
# drop every path through a net that drives a macro input pin (addr, data, mask, ce, we).
# what's left is the tile, requant, the m_mem read mux, the FSM, and macro output -> bank mux -> tile. That's the fmax quoted for now
set rams    [get_cells -hierarchical -filter "ref_name == fakeram45_1024x32"]
# clk pins out, only the data side. Done in tcl since this OpenSTA's -filter ignores anything after &&
set ram_in  {}
foreach pin [get_pins -of_objects $rams -filter "direction == input"] {
    if {[get_property $pin lib_pin_name] ne "clk"} { lappend ram_in $pin }
}
puts "macros: [llength $rams] input_pins: [llength $ram_in]"
set_false_path -through [get_nets -of_objects $ram_in]

puts "---- core ----"
report_checks -path_delay max -digits 3
report_worst_slack -max -digits 3
