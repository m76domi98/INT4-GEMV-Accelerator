# Stage 2: The multiply units and the tile

**Done 2026-10-09.** I built one multiply-accumulate unit (PE), then put four of them together in a tile. Both match the Python model exactly.

## What I decided

- **The sums stay in the PEs** (output-stationary). Each weight is read once no matter how you arrange it, so the real difference is whether the wide 21-bit sums have to move around. Here they don't.
- **Four rows per tile.** Small enough to debug by hand. I checked at the Week 3 gate and kept it.
- **No scaling in the tile.** It outputs the raw sums, so checking it is a plain integer comparison. Scaling comes in Stage 3.
- **Widths:** 8-bit input (-127 to 127), 4-bit weight (-8 to 7), 11-bit product, 21-bit sum.

## How it works

Every cycle that `in_valid` is high, the same input goes to all four PEs and each one multiplies it by its own weight. If `in_valid` is low, everything holds. `done` goes high for one cycle after the 576th term.

`clr` has to be high on the first term of every group, and **the tile can't tell if you forget it**. It just adds onto the last group's sum and `done` shows up at the wrong time. There's a test that pins that behaviour down, and the Stage 3 controller is what catches it.

## Results

| Test | Result |
| --- | --- |
| `make test-pe` | 84 of 84. Covers every corner case, the biggest possible sum, and random runs |
| `make test-tile` | All pass: random data, gaps between terms, missing `clr`, and real layer rows |

## What surprised me

- Passing `COMPILE_ARGS` on the make command line wipes out cocotb's own settings, including the timescale, and the build breaks. Passing the parameters through the environment fixed it.
- cocotb 1.9.2 can't name tests with `name=`, so the test generator sets the function name itself.
- After one failed build, the next one failed the same way until I deleted the build folder. I never found out what was stale.
- The tile test only works on Icarus. Verilator wants the parameters passed differently.
