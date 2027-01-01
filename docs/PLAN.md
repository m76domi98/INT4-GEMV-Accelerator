# Project plan

The [PRD](../PRD%20Decode-Time%20INT4%20GEMV%20Accelerator%20Study.md) says what I'm building and why. This is the order I'm doing it in.

## Stages

| Stage | What | Done when | Status |
| --- | --- | --- | --- |
| [0](design/00-setup.md) | Setup | A fresh clone builds and runs | Done 2026-10-10 |
| [1](design/01-spec-golden.md) | Spec and Python model | The model is within the error bound, and the spec is written before any RTL | Done 2026-10-09 |
| [2](design/02-pe-array.md) | Multiply units and tile | Random and real data match | Done 2026-10-09 |
| [3](design/03-control-memory.md) | Control and memory | The full layer matches | Done 2026-10-11, all 175 vectors 2026-12-31 |
| [4](design/04-variants.md) | A vs. B | There's a results table for both | Done 2026-10-14 |
| [5](design/05-synthesis.md) | Synthesis | Area and speed for both | Done 2027-01-01 |
| [6](design/06-error-analysis.md) | Error analysis | Plots, and an explanation for them | Done 2027-01-01 |
| [7](design/07-cycle-model.md) | Cycle model (optional) | Predicted vs. measured cycles | Not started |
| [8](design/08-report-demo.md) | Report and demo | Submitted | Not started |

There were two checkpoints where I could have cut scope, in Week 3 (shrink the tile) and Week 6 (drop version B). I didn't need to do either.

## Rules I'm sticking to

- **Spec first.** Predictions get written down and dated before measuring, and I don't edit them after. Changes go in a new dated section.
- **Plan before code.** Each stage gets its page before its first script or RTL.
- **Log it the same day.** Decisions, surprises and things that failed all go in the [decision log](decision-log.md).
- **Scripts make every number.** If it's in a doc, there's a log behind it.
- **No scope creep.** New ideas go to future work.

## Still open

- [ ] Actual start and end dates
