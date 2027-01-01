# Stage 4: Comparing A and B

**Done 2026-10-14. All 175 vectors passed on both 2026-12-31.**

- **A:** every output row gets its own scale.
- **B:** all the rows share one scale.

The only thing that changes is the `M_r` table the testbench loads (`VARIANT=pc` or `iso`). Same RTL, same weights, same inputs, so any difference really does come from the output scale.

## Results

| Version | Data | Compute cycles | Max error | RMSE | Clipped |
| --- | --- | ---: | ---: | ---: | ---: |
| A | calibration | 223,488 | 0.8116 | 0.0972 | 1,084 |
| A | test | 223,488 | 1.3758 | 0.1043 | 1,266 |
| B | calibration | 223,488 | 0.8003 | 0.0984 | 1 |
| B | test | 223,488 | 0.7639 | 0.0999 | 0 |

The table comes from `model/compare_variants.py` and is saved in [stage4_variants.md](../../results/stage4_variants.md).

- B has the lower max error on test data, mostly because A clips and B doesn't.
- On calibration the max errors are too close to call.
- RMSE is a split: A wins on calibration, B on test, both within about 5%. [Stage 6](06-error-analysis.md) explains why.
- Cycles are always the same, since the schedule doesn't look at the values.

The errors are computed in Python, not read from the simulation. That's fine because the RTL gives the exact same outputs on all 175 vectors.

## What surprised me

I thought B wouldn't need the `M_r` table, since it only has one output scale. Wrong. `M_r` also has each row's weight scale in it, so B still needs all 1,536 entries, and it saves no area.
