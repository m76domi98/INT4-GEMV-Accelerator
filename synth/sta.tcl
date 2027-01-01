# OpenSTA on the Yosys netlist. Pre-layout: no placement, no extracted wires. Run from the repo root: make sta
read_liberty synth/pdk/NangateOpenCellLibrary_typical.lib
read_liberty synth/pdk/fakeram45_1024x32.lib
read_verilog synth/out/layer_ctrl.v
link_design layer_ctrl

# one clock, CLK_PERIOD ns from make. IO delays are 0, so testbench-port paths (like out_raddr -> out_rdata) still count,
# that's why reg-to-reg is reported on its own below
set period $::env(CLK_PERIOD)
create_clock -name clk -period $period [get_ports clk]
set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]

puts "clock_period_ns: $period"
report_checks -path_delay max -group_count 5 -digits 3
report_worst_slack -max -digits 3

# the core's own timing, with the testbench ports left out. This is the fmax that means something
puts "---- reg to reg ----"
report_checks -path_delay max -from [all_registers] -to [all_registers] -digits 3
report_tns -digits 3
