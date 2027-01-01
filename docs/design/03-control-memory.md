# Stage 3: Control and memory

**Done 2026-10-11, and the full run passed 2026-12-31.** This is where the tile turns into something that can run the whole layer.

**Careful with the cycle counts here.** They assume memory answers in one cycle, which hides the weight-reading bottleneck this whole project is about. They're not decode times.

## How it works

The controller goes `IDLE → LOAD → COMPUTE → REQUANT → DONE`. COMPUTE and REQUANT repeat for 384 groups of four rows.

- **LOAD:** the testbench writes in the weights, the `M_r` table and the input vector.
- **COMPUTE:** sends 576 terms to the tile, with `clr` on the first one.
- **REQUANT:** scales the four sums back to 8 bits, one per cycle, and saves them.
- **DONE:** high for one cycle, then you can read the outputs.

Read delay is a parameter, `READ_LAT`. I've only tested it at 1. It's there so Stage 7 can change it without rewriting the controller.

**Scaling** is its own module, `rtl/requant.sv`, so I could test it alone. It does the same math as `gemv_int` in Python and counts how many outputs got clipped.

**The error flag.** If a `clr` goes missing, two groups get added together and nothing looks wrong. So the controller keeps its own count and compares it with the tile's `done`. If they disagree, `err_sticky` goes high and stays high until reset. The controller moves on using its own count, so a bug can't hang the simulation.

## Ports on `layer_ctrl`

| Ports | What for |
| --- | --- |
| `clk`, `rst`, `start`, `load_done` | control |
| `w_we/w_addr/w_wdata`, `m_we/m_addr/m_wdata`, `x_we/x_addr/x_wdata` | loading, only accepted in LOAD. Weight address is group × 576 + term |
| `out_raddr`, `out_rdata` | reading the outputs |
| `layer_done`, `err_sticky`, `sat_count`, `compute_cycles`, `load_cycles` | status |
| `t_valid`, `t_clr`, `t_x`, `t_w` | probes so the test can watch every term |

## Results

| Check | Result |
| --- | --- |
| `make test-requant` | 5 of 5 |
| `make test-layer`, two vectors, every row | exact match |
| Run it twice from reset | same answer and same cycle count |
| `make test-layer-sticky`, controller broken on purpose | the flag catches it |
| `make test-layer-noflag`, flag turned off too | fails, like it should |

Cycles per vector:

- Compute: 384 × (576 + 6) = **223,488**
- Load: **223,298**

### Full set, 2026-12-31

All 175 vectors, every row, both versions. This was too slow for my laptop so I ran it on the ECE server.

| Version | Result | Time | Log |
| --- | --- | --- | --- |
| A | PASS | 1 h 48 min | [full_pc.log](../../results/full_pc.log) |
| B | PASS | 1 h 50 min | [full_iso.log](../../results/full_iso.log) |

## What surprised me

- The clip counter started out unknown because I said reset clears it and then never gave the module a reset.
- My cycle estimate missed 6 cycles per group: 2 waiting for the sums and 4 scaling them.
- I planned for reset to clear the memories, but every run overwrites them anyway, so I dropped it.
- The broken-on-purpose tests work by editing the RTL with `sed`, so **renaming `clr_pipe`, `issue_clr`, `grp` or `err_sticky` breaks them**. They fail loudly, and you fix the pattern in the Makefile.
- My first failing tests didn't prove anything, because they failed on a missing file and not on the logic. A test only counts if it fails for the reason you wrote it.
