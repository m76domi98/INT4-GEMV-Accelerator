# Stage 5: Synthesis

**Status:** In progress · **Weeks:** 7 · **Depends on:** Stage 4 (both variants bit-exact)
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

### Board

No board is assumed. Simulation and synthesis only (PRD §13, low–medium risk). If bring-up is attempted, it is a separate, optional stage outside this plan.

## Deliverables

- [ ] Synthesis script that takes a variant parameter
- [ ] Clock constraint file
- [ ] Area and fmax table for both variants
- [ ] Logs for each run, linked from the table

## Verification

- Re-run one variant twice and confirm the same numbers. Record any tool nondeterminism.

## Decisions

_Log in [decision-log](../decision-log.md)._

## Risks

- Timing closure fails at target clock. Mitigation: relax the clock; report achieved fmax.

## Results

_Filled at exit._

## Surprises

_Filled as they happen._
