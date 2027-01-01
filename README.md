# INT4 GEMV Accelerator

Hi! I'm exploring a hardware design for one calculation an LLM repeats every time it generates a token. It's a SystemVerilog accelerator for a single layer of a small open model (SmolLM2-135M), using 4-bit weights so there's less data to read.

The thing I'm comparing is how you scale the outputs back down to 8 bits: one scale per output row, or one scale for everything. I built it, checked it bit for bit against a Python model, synthesized it, and then figured out where the error comes from.

It's simulation and synthesis only, there's no board.

![Module map](docs/img/module_map.svg)

## What I found

- **The hardware matches the Python model exactly**, on all 175 test vectors, for both versions.
- **My main prediction was wrong.** I thought a scale per row would give a lower max error. It didn't.
- **The scaling choice barely matters for overall error.** 84% to 94% of the squared error comes from rounding the weights to 4 bits, and both versions share those weights.
- **Three input channels out of 576 carry about 30% of the error**, because their activations are so much bigger than the rest.
- **The chip is basically all memory.** It's 2.11 mm² in Nangate45 and 84% of that is SRAM. The actual math is about 0.2%. It runs at about 284 MHz after placement.

| Version | Data | Max error | RMSE | Clipped outputs |
| --- | --- | ---: | ---: | ---: |
| A, one scale per row | calibration | 0.8116 | 0.0972 | 1,084 |
| A, one scale per row | test | 1.3758 | 0.1043 | 1,266 |
| B, one scale for all | calibration | 0.8003 | 0.0984 | 1 |
| B, one scale for all | test | 0.7639 | 0.0999 | 0 |

Both take 223,488 compute cycles per vector. That assumes a one-cycle memory, so don't read it as real decode time.

![Share of squared error from each rounding step](results/stage6_source.png)

So why does A win on calibration and B on test? A has finer steps but no headroom, since each row's scale is set by its own biggest calibration output. On calibration data that's fine. On test data some outputs go past that range and get clipped, which ends up being about 11% of A's squared error. B has coarser steps but basically never clips.

This is one layer, one model, and 12 short prompts, so I'm not claiming either version is better in general. The full breakdown is in the [error analysis](docs/design/06-error-analysis.md).

## Why this calculation

When a model generates text one token at a time, each layer is a matrix times a single vector (GEMV). Every weight gets used once and then you need the next one, so the slow part is reading weights, not multiplying. That's the reason for 4-bit weights.

I haven't measured that bottleneck yet. It's what the cycle model in Stage 7 is for.

## How it works

Four rows are computed at a time. Each row has its own multiply-accumulate unit that keeps a running 21-bit sum, and the same input gets sent to all four. After 576 inputs the sums are done, and each one gets scaled back to 8 bits:

```
y = clamp((acc × M_r + 2^14) >> 15, -128, 127)
```

`M_r` is one 16-bit number per row with all the scales folded in. A and B only differ in which `M_r` table gets loaded, so it's the same RTL, same area and same speed.

For the longer walkthrough, with an example you can do by hand, read the [project guide](docs/project-guide.md).

## Where it's at

| Stage | What | Status |
| --- | --- | --- |
| 0 | [Setup](docs/design/00-setup.md) | Done |
| 1 | [Spec and Python model](docs/design/01-spec-golden.md) | Done |
| 2 | [Multiply units and the 4-row tile](docs/design/02-pe-array.md) | Done |
| 3 | [Control, memory and requantization](docs/design/03-control-memory.md) | Done |
| 4 | [Comparing A and B](docs/design/04-variants.md) | Done |
| 5 | [Synthesis](docs/design/05-synthesis.md) | Done |
| 6 | [Error analysis](docs/design/06-error-analysis.md) | Done |
| 7 | [Cycle model](docs/design/07-cycle-model.md) (optional) | Not started |
| 8 | [Report and demo](docs/design/08-report-demo.md) | Not started |

Everything I decided, got wrong or didn't expect is in the [decision log](docs/decision-log.md).

## Setup

You need Python 3.12 (the pinned torch has no build for 3.14) and Icarus Verilog. I run the simulations on Linux through WSL.

```bash
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
make test
```

## Commands

| Command | What it does |
| --- | --- |
| `make test` | Quick smoke test |
| `make export` | Gets the real weights and activations out of the model. Most things below need this first |
| `make golden` | Checks the Python model against the float layer |
| `make test-pe` | Tests one multiply unit |
| `make test-tile` | Tests the 4-row tile |
| `make test-requant` | Tests the scaling step |
| `make test-layer` | Full layer on two vectors, version A. About 4 minutes |
| `make test-layer-iso` | Same thing for version B |
| `make test-layer-sticky` | Breaks the controller on purpose and checks that the error flag catches it |
| `make test-layer-noflag` | Turns the flag off too. This one is supposed to fail |
| `make test-layer-full` | All 175 vectors. About 2 hours per version, add `VARIANT=iso` for B |
| `make synth`, `make sta`, `make place` | Area, timing and placement. Needs Yosys, OpenSTA and OpenROAD |
| `make results` | Rebuilds the A vs. B table and all the error analysis tables and plots. About a minute |

`make results` doesn't rerun the simulations because they're slow. It reads cycle counts from the saved logs. To redo those too, run `make test-layer` and `make test-layer-iso` first and save their output to `results/stage4_layer_pc.log` and `results/stage4_layer_iso.log`.

The tests only run on Icarus for now, except `make test`, which also works with `SIM=verilator`.

## What's in here

```
rtl/      the hardware
tb/       cocotb tests
model/    Python model and the analysis scripts
export/   pulls the real layer data out of the model
synth/    synthesis and placement scripts
results/  tables, plots and logs, all made by scripts
docs/     the guide, one page per stage, and the decision log
```

## References

1. SmolLM2-135M, Hugging Face. https://huggingface.co/HuggingFaceTB/SmolLM2-135M
2. Jacob et al. *Quantization and Training of Neural Networks for Efficient Integer-Arithmetic-Only Inference.* CVPR 2018. https://arxiv.org/abs/1712.05877
3. Krishnamoorthi. *Quantizing deep convolutional networks for efficient inference: A whitepaper.* 2018. https://arxiv.org/abs/1806.08342
4. Sze et al. *Efficient Processing of Deep Neural Networks: A Tutorial and Survey.* Proceedings of the IEEE, 2017. https://arxiv.org/abs/1703.09039

MIT licensed, see [LICENSE](LICENSE).
