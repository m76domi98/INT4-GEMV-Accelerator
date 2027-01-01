# Stage 5: Synthesis

**Status:** Done 2026-12-31, partial: core fmax only, post-place fmax still to do · **Weeks:** 7 · **Depends on:** Stage 4 (both variants bit-exact)
**Exit criterion:** Area and fmax reported for both variants, from scripts, with logs linked.

## Goal

Measure area and fmax for each variant. PRD G4, FR9.

## Inputs

- Stage 4 RTL for both variants
- Synthesis target (open question, PRD §15)

## Design

### Synthesis target: recommendation

Use **Yosys + OpenROAD**. Both are open-source and scriptable, so the flow runs from a clean checkout (PRD §9). Vivado is fine if it is already installed. Record the final choice in the decision log.

- Constraints file with one target clock. The PRD allows relaxing it if timing fails; report the achieved fmax, not the target.
- Area: cell count and, where the flow reports it, post-place area. State which one.
- Run each variant with the same script and the same constraints.

### One run covers both variants

A and B are the same RTL. `m_mem` is a RAM that the testbench fills at run time, so the loaded values never reach the netlist (decision log, 2026-10-14). One synthesis run is reported for both variants. The script has no variant parameter, because one would change nothing.

### Cell library

Nangate45 (`NangateOpenCellLibrary_typical.lib`) for standard cells. `make synth-pdk` fetches it from OpenROAD-flow-scripts at a pinned commit into `synth/pdk/` (gitignored).

### Weight memory: banked SRAM macros

`w_mem` holds 221,184 × 16 bits (3.5 Mbit). As flip-flops that is meaningless, so it becomes SRAM macros:

- Macro: `fakeram45_1024x32` from the same ORFS platform. It is a 1RW synchronous SRAM stub: a `.lib` with timing (clk→q 0.309 ns, setup 0.05 ns) and a `.lef` with size (16,406 µm²). It is the densest Nangate45 stub, at about 0.50 µm²/bit. These are generated stubs, not a silicon-characterized memory compiler, so the memory numbers are estimates.
- Packing: two 16-bit words per 32-bit row. Word `a` goes to row `a >> 1`, half `a[0]`. Writes use the bit mask to touch one half.
- Banks: 110,592 rows / 1,024 = **108 macros**. Bank = `row[16:10]`, macro address = `row[9:0]`.
- 1RW is enough: `w_mem` is written only in LOAD and read only after it.
- Cycle behavior is unchanged. The SRAM's output register takes the place of `w_pipe[0]`. A 108:1 bank mux and a half select, driven by the registered bank and half, sit after it and feed the tile on the same edge as before. That mux is a real cost of banking and is counted in the area and the timing path.
- Simulation uses a behavioral model with the same name and ports (`rtl/fakeram45_1024x32.sv`). Synthesis does not read it. It reads the `.lib`, so each macro is a black box with timing.

### Other memories

`m_mem` (1,536 × 16), `out_mem` (1,536 × 8) and `x_mem` (576 × 8) stay as RTL arrays, so they synthesize to flip-flops (41,472 bits). `m_mem` and `out_mem` are read combinationally, and a synchronous macro would shift the REQUANT timing. They are arrays inside `layer_ctrl`, so `stat` counts them in `layer_ctrl`'s own area, together with the FSM and counters. The results table says so, and it gives their bit count next to that area.

### Flow

- Yosys: read the Nangate45 and macro `.lib` files as cell libraries, synthesize `layer_ctrl` with hierarchy kept, map flops and logic to Nangate45, then run `stat` so area is reported per module.
- OpenSTA: one clock on `clk`, input and output delays of 0 against that clock, and no wire model beyond the library default. fmax = 1 / (period − WNS). This is **pre-layout** timing.
- Area is reported in two lines: macros (108 × 16,406 µm²) and standard cells, which is the Yosys total minus the macros.
- Timing is reported twice: all paths, and reg-to-reg only. The combinational testbench ports (`out_raddr` → `out_rdata`, a 1536:1 mux) are in the first but not the second. The reg-to-reg number is the fmax quoted.
- `abc` gets `-constr` (driver `BUF_X1`, load 3.898 fF, as in ORFS) so that it buffers and sizes. Without that, the nets fanning out to 108 macros have no buffers and fmax is far too low. There is no placement yet, so there is no utilization and no post-place area.

### Post-place timing (proposed 2027-01-01)

Goal: one fmax with the memory paths included and no false paths, to replace the core-only number. New script `synth/place.tcl`, run by `make place` in OpenROAD on the `make synth` netlist. No RTL change.

**Floorplan.** The macro is 152.19 × 107.8 µm, and every signal pin is on its left edge. That decides the layout:

- A grid of 10 columns × 14 rows has 140 slots. Leaving out a centered 4 × 8 block leaves exactly 108, so the macros form a ring around one hole for the logic.
- Columns go in pairs, with the left one mirrored (`MY`), so two pin edges face each other across a shared channel. With this pairing, the columns beside the hole also have their pins facing it.
- Gaps: 20.14 µm in the pin channels (buffers go there), 5.7 µm between macro backs, 5.6 µm between rows. All are whole sites or rows, so the macros sit on the placement grid. These gaps replace a separate halo setting.
- Core is about 1,651 × 1,588 µm (2.62 mm²), 81% utilized by macros and cells before buffers. The hole is about 681 × 913 µm, 55% full if all 0.342 mm² of standard cells land in it.

Macros are placed by a loop in the script, not by `macro_placement`. The array is regular, and a fixed grid gives the same result every run.

**Steps**

1. Read the LEFs, the `.lib` files and the netlist. Use the same clock and zero IO delays as `sta.tcl`, with no `set_false_path`.
2. Make the floorplan, place the macros and fix them, then `place_pins` on metal5/metal6 (the ORFS layers for this platform). Pin positions are left to the tool.
3. `global_placement`, density about 0.6. It must be above 0.40, which is the cell area over all free area, channels included. Final value goes in the results.
4. `estimate_parasitics -placement`, then `repair_design` to build the buffer trees. Report WNS.
5. `repair_timing -setup`, then `detailed_placement` and `check_placement`. Re-estimate parasitics on the legal placement and report the final WNS. If `repair_timing` crashes or makes WNS worse in this 2022 build, it is dropped and logged as a surprise.

**Wire RC.** From the ORFS `setRC.tcl` for Nangate45, same pinned commit, added to `fetch_pdk.sh`. Signals use metal3. The tech LEF has RC values too, but they work out to about half the metal3 capacitance (0.05 against 0.10 fF/µm), which would make the result look too fast.

**What is reported.** Two WNS rows, neither with exclusions: reg-to-reg (flops and macros, both directions), and all paths, which adds the testbench ports. The reg-to-reg row is the fmax quoted, the same rule as above. `report.py` adds both rows, and the post-place area with buffers, to `results/stage5_synth.md`. Log: `results/stage5_place.log`.

**What this number will not cover**

- The clock is ideal: no clock tree, so no skew or insertion delay.
- Wires are estimated from placement, not routed. Congestion in the pin channels is not checked.
- No power grid, and hold is not checked.

### Board

No board is assumed. Simulation and synthesis only (PRD §13, low–medium risk). If bring-up is attempted, it is a separate, optional stage outside this plan.

## Deliverables

- [x] Synthesis script (`synth/synth.ys`). It has no variant parameter, because A and B are one RTL (see above)
- [x] Clock constraint: in `synth/sta.tcl`, `CLK_PERIOD` from make (default 2.0 ns)
- [x] Area and fmax table, one run for both variants: [results/stage5_synth.md](../../results/stage5_synth.md), made by `synth/report.py`
- [x] Logs linked from the table: `results/stage5_synth.log`, `results/stage5_stat.txt`, `results/stage5_sta.log`
- [ ] Post-place fmax from a floorplan + place + `repair_design` flow, to replace the core-only number

## Verification

- Re-run one variant twice and confirm the same numbers. Record any tool nondeterminism.
- Done 2026-12-31: a second `make synth && make sta` gave an identical stat, an identical table and a byte-identical netlist. No nondeterminism seen.
- The banked RTL passes `make test`, `test-layer`, `test-layer-iso` and `test-layer-sticky`, and `test-layer-noflag` fails on its `err_sticky` assertion as intended.
- Re-run 2027-01-01 on the committed RTL (with the `mem2reg` attribute on `bank_q`): `make test-layer && make test-layer-iso` both PASS, bit-exact on `cal0` and `test0`, repeat from reset identical. The full 175-vector run also passes on the banked RTL for both variants (see [Stage 3 results](03-control-memory.md#full-set-2026-12-31)).

## Decisions

_Log in [decision-log](../decision-log.md)._

## Risks

- Timing closure fails at target clock. Mitigation: relax the clock; report achieved fmax.

## Results

From [results/stage5_synth.md](../../results/stage5_synth.md), Nangate45 typical, pre-layout:

- **Area 2.11 mm².** The 108 SRAM macros are 1.77 mm² (83.8%). The flop memories in `layer_ctrl` (`m_mem`, `out_mem`, `x_mem`, with the FSM) are 0.33 mm² (15.8%). The arithmetic, 4 PEs plus requant, is about 4,600 µm² (0.2%). The design's area is its memory.
- **Core fmax about 317 MHz** (WNS −1.153 ns at 2.0 ns). The path runs from the `rq_r`/`grp` registers through the `m_mem` 1536:1 read mux, then requant's 21×16 multiply, rounding and clamp, into the `out_mem` write. REQUANT does that read, multiply and write in one cycle, so this path is expected. Registering the `m_mem` read or pipelining requant would be the fix, and it would change the REQUANT cycle count.
- **The all-paths WNS (−1212 ns) is not an fmax.** See Surprises.

## Surprises

- **Memory broadcast nets have no buffers before placement.** The address-select mux and the write-mask inverter each drive about 1,730 macro pins (about 10 pF). STA gives those paths 1,214 ns. `abc -constr` buffers only inside a module and cannot see macro pins. OpenROAD `repair_design` (the 2022 build) flags the violations but inserts nothing without placement. So the quoted fmax leaves out paths through nets that drive macro inputs (`set_false_path -through`), and a place-and-repair flow is the follow-up. That exclusion also drops the real address logic in front of the macros (`grp*K+term`, the LOAD/COMPUTE mux) up to macro setup, not only the unbuffered wire delay. That path is unmeasured for now, so the post-place fmax could end up set by it instead of REQUANT.
- **WSL could not reach raw.githubusercontent.com**, so `fetch_pdk.sh` hung in WSL. It fetched in 3 s from Windows, and the script skips files it already has.
