# One entry point per stage. Run from the repo root.
# Simulator: icarus (default) or verilator. Set on the command line: make test SIM=verilator

SIM ?= icarus
TOPLEVEL_LANG := verilog
TOPLEVEL := smoke_top
MODULE := test_smoke
VERILOG_SOURCES := $(wildcard rtl/*.sv)
export PYTHONPATH := $(CURDIR)/tb:$(CURDIR)/model:$(PYTHONPATH)

ifeq ($(SIM),icarus)
COMPILE_ARGS += -g2012
endif

# -include so make synth/sta still work in the EDA env where cocotb isn't installed
-include $(shell cocotb-config --makefiles 2>/dev/null)/Makefile.sim

.PHONY: synth-pdk synth sta place test test-pe test-tile test-requant test-layer test-layer-full test-layer-iso test-layer-sticky export golden results

EXPORT_NPZ := export/out/layer15_up_proj.npz

test: sim

# Per-module targets. Each one overrides the toplevel, test module, and sources for that module.
test-pe:
	$(MAKE) sim TOPLEVEL=pe MODULE=test_pe VERILOG_SOURCES=rtl/pe.sv SIM_BUILD=sim_build/pe

# Tile size and K are parameters. Icarus only for now: it does not work under Verilator yet (Verilator needs -G, not -P). Override: make test-tile TILE_ROWS=2
TILE_ROWS ?= 4
TILE_K ?= 576
test-tile:
	TILE_ROWS=$(TILE_ROWS) TILE_K=$(TILE_K) COMPILE_ARGS="-Ppe_tile.TILE_ROWS=$(TILE_ROWS) -Ppe_tile.K=$(TILE_K)" $(MAKE) sim TOPLEVEL=pe_tile MODULE=test_tile VERILOG_SOURCES="rtl/pe.sv rtl/pe_tile.sv" SIM_BUILD=sim_build/pe_tile

# everything under layer_ctrl. fakeram45_1024x32.sv is the sim model of the SRAM macro, synthesis links the .lib instead
CORE_SOURCES  := rtl/pe.sv rtl/pe_tile.sv rtl/requant.sv rtl/w_store.sv rtl/fakeram45_1024x32.sv
LAYER_SOURCES := rtl/layer_ctrl.sv $(CORE_SOURCES)

test-requant:
	rm -rf sim_build/requant
	$(MAKE) sim TOPLEVEL=requant MODULE=test_requant VERILOG_SOURCES=rtl/requant.sv SIM_BUILD=sim_build/requant

# Routine: two vectors plus a repeat from reset. Slow, log the runtime in results.
# one build folder per variant, so A and B can run at the same time without wiping each other's build
LAYER_BUILD = sim_build/layer_$(or $(VARIANT),pc)

test-layer:
	rm -rf $(LAYER_BUILD)
	$(MAKE) sim TOPLEVEL=layer_ctrl MODULE=test_layer VERILOG_SOURCES="$(LAYER_SOURCES)" SIM_BUILD=$(LAYER_BUILD)

# Variant B (Stage 4): same RTL, per-tensor output scale. Only the M_r values loaded into m_mem change.
test-layer-iso:
	VARIANT=iso $(MAKE) test-layer

# All 175 vectors, run once and logged. Hours under Icarus, not part of routine regression.
test-layer-full:
	FULL=1 $(MAKE) test-layer

# Broken copy: drops clr on term 0 of group 1. The sed must change the copy, or the test would pass on a good design.
test-layer-sticky:
	mkdir -p sim_build/broken
	sed 's/clr_pipe\[0\][ ]*<=[ ]*issue_clr;/clr_pipe[0] <= issue_clr \&\& (grp != 1);/' rtl/layer_ctrl.sv > sim_build/broken/layer_ctrl.sv
	grep -q 'grp != 1' sim_build/broken/layer_ctrl.sv
	rm -rf sim_build/layer_sticky
	$(MAKE) sim TOPLEVEL=layer_ctrl MODULE=test_layer_sticky VERILOG_SOURCES="sim_build/broken/layer_ctrl.sv $(CORE_SOURCES)" SIM_BUILD=sim_build/layer_sticky

# Second mutant: the real control with the sticky flag disabled. The sticky test must fail on its err_sticky assertion.
test-layer-noflag:
	mkdir -p sim_build/broken
	sed 's/err_sticky[ ]*<=[ ]*1.b1;.*/; \/\/ mutant: flag disabled/' rtl/layer_ctrl.sv > sim_build/broken/layer_ctrl_noflag.sv
	grep -q 'mutant: flag disabled' sim_build/broken/layer_ctrl_noflag.sv
	rm -rf sim_build/layer_noflag
	$(MAKE) sim TOPLEVEL=layer_ctrl MODULE=test_layer_sticky VERILOG_SOURCES="sim_build/broken/layer_ctrl_noflag.sv $(CORE_SOURCES)" SIM_BUILD=sim_build/layer_noflag

$(EXPORT_NPZ): export/export_layer.py
	python3 export/export_layer.py

export: $(EXPORT_NPZ)

golden: $(EXPORT_NPZ)
	python3 model/check_golden.py | tee results/stage1_golden.log

# Stage 4 table + Stage 6 error analysis, about 1 min. Reads the committed sim logs for cycles, reruns no simulation or synthesis.
# Exports only if the npz is missing. A plain prerequisite would also re-export (and need torch) whenever export_layer.py has a newer timestamp
results:
	test -f $(EXPORT_NPZ) || $(MAKE) export
	python3 model/compare_variants.py
	python3 model/error_analysis.py

# ---- Stage 5: synthesis (Yosys + OpenSTA, Nangate45). Needs yosys, sta and openroad on PATH ----
YOSYS ?= yosys
STA   ?= sta
OPENROAD ?= openroad
# target clock in ns (make can't take a comment on the same line, it'd end up in the value). The report gives achieved fmax, not this
CLK_PERIOD ?= 2.0

synth-pdk:
	bash synth/fetch_pdk.sh

synth: synth-pdk
	mkdir -p synth/out
	$(YOSYS) -q -l results/stage5_synth.log -s synth/synth.ys

sta:
	CLK_PERIOD=$(CLK_PERIOD) $(STA) -exit synth/sta.tcl > results/stage5_sta.log  # no tee, so a failed sta fails make
	grep -E 'worst slack|^---- ' results/stage5_sta.log
	python3 synth/report.py

# floorplan + place + buffer, about 7 min. Needs the make synth netlist. This is where the quoted fmax comes from
place: synth-pdk
	CLK_PERIOD=$(CLK_PERIOD) $(OPENROAD) -exit synth/place.tcl > results/stage5_place.log
	grep -E 'worst slack|^---- ' results/stage5_place.log
	python3 synth/report.py
