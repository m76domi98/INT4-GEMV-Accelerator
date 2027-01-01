# Project guide

This is the walkthrough for anyone who wants to understand the project without reading all the code. If you only want the results, the [README](../README.md) has them.

## The problem

When an LLM generates text, it works one token at a time. In each layer that means taking one vector of numbers and multiplying it by a big weight matrix. That's a GEMV, a matrix-vector multiply.

If you had lots of vectors at once you could load a weight and reuse it. With one vector, each weight gets used once and then you need the next one. So if the weights come from slow memory, reading them is what holds you back, even if you have plenty of multipliers.

I picked one real layer, `model.layers.15.mlp.up_proj` from SmolLM2-135M. It takes 576 numbers in and gives 1,536 out. It's small enough to simulate the whole thing, and the inputs come from running the actual model on real prompts.

The question is: **what changes if every output row gets its own scale, compared to all of them sharing one?**

## A tiny example

Each row of the matrix makes one output. Multiply every weight by its matching input and add it all up.

```text
x     = [ 2, -1, 3 ]
row 0 = [ 1, -2, 3 ]   →   2×1 + (-1)×(-2) + 3×3 = 13
row 1 = [-1,  2, 0 ]   →   2×(-1) + (-1)×2 + 3×0 = -4
```

In hardware, each row gets its own processing element (PE). It multiplies, adds to a running sum, and keeps that sum in a register. Both PEs see the same input at the same time.

| Step | Input | Weights | `clr` | Sums after |
| --- | ---: | --- | ---: | --- |
| 0 | 2 | 1, -1 | 1 | 2, -2 |
| 1 | -1 | -2, 2 | 0 | 4, -4 |
| 2 | 3 | 3, 0 | 0 | 13, -4 |

`clr` means "start a new sum". It matters a lot, more on that below.

The real design has four PEs and 576 steps per group of rows. The sums stay put the whole time, which is called output-stationary.

## Turning real numbers into small integers

Quantizing just means picking a step size (the scale) and storing how many steps a number is. Smaller steps are more precise, but you run out of range sooner.

| What | Stored as | How the scale is picked |
| --- | --- | --- |
| Weights | 4-bit | one per row, from that row's biggest weight |
| Inputs | 8-bit | one for the whole layer, from the biggest calibration input |
| Outputs | 8-bit | this is the part I'm comparing |

The scales come from 8 calibration prompts (118 tokens). Then I test on 4 different prompts (57 tokens) without changing anything.

**Why a 21-bit sum?** The biggest product is 127 × 8 = 1,016. If all 576 were that big with the same sign you'd get 585,216, which needs 21 bits. The biggest sum I actually saw was 2,518, but I sized it for the worst case.

**Getting back to 8 bits.** All the scales get folded into one integer per row, `M`, and the hardware does this:

```text
y = clamp((acc × M + 2^14) >> 15, -128, 127)
```

The `2^14` makes it round instead of chop. If the answer doesn't fit in 8 bits it gets clipped, and the hardware counts it.

| | A, one scale per row | B, one scale for everything |
| --- | --- | --- |
| Scale comes from | each row's own biggest output | the biggest output anywhere |
| Good | finer steps | lots of headroom |
| Bad | no headroom, so it clips | coarser steps for small rows |

Only the `M` table changes between them. The hardware is the same.

## What the hardware does

![Module map](img/module_map.svg)

| File | Job |
| --- | --- |
| [`pe.sv`](../rtl/pe.sv) | one multiply and a running sum |
| [`pe_tile.sv`](../rtl/pe_tile.sv) | four PEs side by side, says `done` after 576 terms |
| [`requant.sv`](../rtl/requant.sv) | scales back to 8 bits and counts clipping |
| [`w_store.sv`](../rtl/w_store.sv) | the weight memory, split into 108 SRAM blocks |
| [`layer_ctrl.sv`](../rtl/layer_ctrl.sv) | runs everything |

The controller goes `IDLE → LOAD → COMPUTE → REQUANT → DONE`, and repeats the COMPUTE and REQUANT part for all 384 groups of four rows.

Each group takes 576 cycles for the terms, 2 to finish up, and 4 to scale the four outputs. So 384 × 582 = **223,488 cycles** per vector.

That number assumes memory answers in one cycle, so it's not a real decode time.

**The bug I worried about most:** if `clr` goes missing, a PE keeps adding on top of the last group's sum. Nothing crashes, you just get wrong numbers. So the controller keeps its own count, and if the tile disagrees it raises an error flag that stays on until reset. There's a test that breaks the controller on purpose to make sure the flag works.

## How it came together

1. **Picked one layer and one question.** I thought about comparing dataflows or sum widths, but output scales let me look at the error row by row.
2. **Wrote the math down before any hardware.** The spec and the Python model came first, so every block had something exact to match.
3. **Got one PE working, then four, then the full layer.**
4. **Had to fix my own comparison.** My first version changed the weight scales and the output scales at the same time, so it couldn't tell me which one mattered, and my prediction looked right. Once I only changed the output scale, it failed. I kept both results.

## What came out of it

- The RTL matches Python on every row of all 175 vectors, for A and B.
- A has the higher max error on test data (1.38 vs. 0.76), mostly because of clipping.
- Rounding the weights to 4 bits makes 84% to 94% of the squared error, and that part is the same for both.
- It's 2.11 mm², nearly all memory, at about 284 MHz after placement.

There's more in the [error analysis](design/06-error-analysis.md) and [synthesis](design/05-synthesis.md) pages.

## Where to start reading

1. [`model/golden.py`](../model/golden.py). It's 42 lines and it's the whole calculation.
2. [`rtl/pe.sv`](../rtl/pe.sv) with [`tb/test_pe.py`](../tb/test_pe.py). `make test-pe` runs without downloading anything, and there's a [waveform](img/pe_waveform.png) too.
3. [`rtl/pe_tile.sv`](../rtl/pe_tile.sv), then [`rtl/layer_ctrl.sv`](../rtl/layer_ctrl.sv).
4. The [commands](../README.md#commands) if you want to run it yourself.
