# Stage 5 synthesis results

Nangate45 typical, Yosys + OpenSTA, pre-layout. One run covers variants A and B (same RTL).
Made by `synth/report.py` from [stage5_stat.txt](stage5_stat.txt) and [stage5_sta.log](stage5_sta.log).

## Area

| Part | What | Area (µm²) | Share |
| --- | --- | ---: | ---: |
| SRAM macros, w_mem | 108 × fakeram45_1024x32 | 1,771,857 | 83.8% |
| layer_ctrl own cells | m_mem + out_mem + x_mem as flops, FSM, counters | 333,950 | 15.8% |
| w_store logic | 108:1 bank mux, address split | 3,735 | 0.2% |
| requant | one unit, 21×16 multiply | 2,593 | 0.1% |
| PEs + tile counter | 4 × pe + pe_tile | 1,990 | 0.1% |
| **Total** | | **2,114,126** | |

Standard cells alone: 342,269 µm². The macro area comes from the stub's .lib, not a memory compiler.

## Timing

Target clock 2.0 ns.

| Paths | WNS (ns) | fmax (MHz) |
| --- | ---: | ---: |
| Core, memory-interface nets left out | -1.153 | 317 |
| All paths | -1212.108 | not meaningful |

The all-paths number is set by nets that fan out to all macros and have no buffer tree before placement.
The core fmax is the one to quote until the place-and-repair flow replaces it.
