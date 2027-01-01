# Stage 5: Synthesis

**Done 2027-01-01.** How big is it and how fast can it go? A and B are the same hardware, so one run covers both.

## Results

| | |
| --- | --- |
| Area after synthesis | **2.11 mm²** |
| Area after placement | 2.20 mm² |
| Speed after placement | **about 284 MHz** |

Where the area goes:

| Part | Share |
| --- | ---: |
| Weight memory (108 SRAM blocks) | 83.8% |
| The other memories, as flip-flops, plus the controller | 15.8% |
| Weight memory muxing | 0.2% |
| The actual math | 0.2% |

So the design is basically a memory with a tiny calculator attached.

The slowest path is REQUANT, which reads `M_r`, multiplies, rounds, clamps and writes, all in one cycle. Splitting that up is the obvious fix, but the weight memory path is right behind it at about 299 MHz, so you'd have to fix both to gain much.

Full tables: [stage5_synth.md](../../results/stage5_synth.md).

**What the speed number leaves out:** there's no clock tree, the wires are estimated and not routed, and hold timing and power aren't checked. 13 small capacitance violations are left and I didn't fix them. The SRAM blocks are free stand-ins and not real silicon, so treat the memory numbers as estimates.

## How it's set up

- **Tools:** Yosys, OpenSTA and OpenROAD with the free Nangate45 library. `make synth-pdk` downloads the library at a fixed version.
- **Weight memory:** 3.5 Mbit as flip-flops would be silly, so it's split into 108 `fakeram45_1024x32` SRAM blocks. The SRAM's own output register replaces one I already had, so the cycle count didn't change.
- **Other memories** stay as flip-flops. Two of them get read in the same cycle they're used, and an SRAM would change the timing.

### Post-place timing

- The 108 blocks sit in a ring with the logic in the middle. They're in mirrored pairs so their pins face each other, which leaves a channel for the buffers.
- Placement density is 0.6. At 0.8 it failed, and at 0.45 it was clearly slower.
- Wire resistance and capacitance come from OpenROAD's own settings. The library file has values too, but about half the capacitance, which would make the design look faster than it is.

I ran the whole flow twice and got identical results. Placement takes about 7 minutes.

## What surprised me

- **Before placement the timing was a joke: 1,214 ns.** A few signals go to all 108 memory blocks (about 1,730 pins) with no buffers. The tools only add those once things have positions. That's why I first quoted 317 MHz with those paths left out. The 284 MHz number includes them and replaces it.
- **The timing tool ignored the SRAM's signal slew limit.** About 1,000 pins were way over and nothing said so. Setting the limit by hand fixed it and made those paths faster too.
- WSL couldn't reach GitHub to download the library, so I got it from Windows.
