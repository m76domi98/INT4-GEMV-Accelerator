# Stage 5 synthesis results

Nangate45 typical, Yosys + OpenSTA + OpenROAD placement. One run covers variants A and B (same RTL).
Made by `synth/report.py` from [stage5_stat.txt](stage5_stat.txt), [stage5_sta.log](stage5_sta.log) and [stage5_place.log](stage5_place.log).

## Area, from synthesis

| Part | What | Area (µm²) | Share |
| --- | --- | ---: | ---: |
| SRAM macros, w_mem | 108 × fakeram45_1024x32 | 1,771,857 | 83.8% |
| layer_ctrl own cells | m_mem + out_mem + x_mem as flops, FSM, counters | 333,950 | 15.8% |
| w_store logic | 108:1 bank mux, address split | 3,735 | 0.2% |
| requant | one unit, 21×16 multiply | 2,593 | 0.1% |
| PEs + tile counter | 4 × pe + pe_tile | 1,990 | 0.1% |
| **Total** | | **2,114,126** | |

Standard cells alone: 342,269 µm². The macro area comes from the stub's .lib, not a memory compiler.

After placement and buffering: 2,197,644 µm², so buffers and upsizing add 83,518 µm².

## Timing, post-placement

Target clock 2.0 ns, ideal clock, wires estimated from placement, no false paths. **Quote the reg-to-reg row.**

| Paths | WNS (ns) | fmax (MHz) |
| --- | ---: | ---: |
| **Reg-to-reg, flops and macros** | -1.519 | 284 |
| Only those ending at a macro input | -1.345 | 299 |
| All paths, with the testbench ports | -1.519 | 284 |

Slew and capacitance violators left after legalization: 13.

## Timing, pre-layout

Target clock 2.0 ns. Kept for comparison, replaced by the table above.

| Paths | WNS (ns) | fmax (MHz) |
| --- | ---: | ---: |
| Core, memory-interface nets left out | -1.153 | 317 |
| All paths | -1212.108 | not meaningful |

The all-paths number is set by nets that fan out to all macros and have no buffer tree before placement.
