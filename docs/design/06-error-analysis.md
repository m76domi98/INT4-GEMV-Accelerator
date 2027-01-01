# Stage 6: Error Analysis

**Status:** Done 2027-01-01 · **Weeks:** 8 · **Depends on:** Stage 4 (results table); Stage 5 optional for the area side
**Exit criterion:** Plots and written breakdown complete, including at least one explained surprise.

## Goal

Explain where quantization error concentrates: by row, by magnitude, and by outlier channel. PRD G3, §10.

## Inputs

- Per-row error output from the Stage 1 golden model and Stage 4 runs
- Activation and weight statistics from the export script

## Design

Design written 2027-01-01, before any Stage 6 script. The original five bullets are kept at the end of this section.

### What was already known, and what that does to the claims

- Every vector here was measured in Stages 1 and 4. Any metric or threshold chosen now is **post hoc**. Nothing in this stage is a pre-registered test.
- A throwaway probe (not committed) gave four leads before this design was written: the four-term split and its RMS values, a doubt about the saturation explanation, a row count of 817 against the logged 447, and input channels 247, 371 and 308 as the largest activations. No number from that probe is quoted in the docs. The script reproduces each one first.
- Each expectation below is tagged **[seen]** if the probe already showed the answer, or **[blind]** if it was written from reasoning before any script ran. Blind expectations can still fail. A failed one is reported as a failed expectation.
- Scope: variants A (`pc`) and B (`iso`) only. Both use `q_pc` and `s_r_pc`. The joint `pt` scheme is not in any Stage 6 table or figure.

### The four-term split

With `xh = x_int·s_x`, `wh = q·s_r`, `acc = x_int @ q.T`, `raw = (acc·M + 2^14) >> 15` and `y = clip(raw, −128, 127)`, the signed error `e = y·s_out − x @ w.T` is the sum of:

| Term | Formula | Depends on variant |
| --- | --- | --- |
| Weight rounding | `xh @ (wh − w).T` | no |
| Activation rounding | `(xh − x) @ w.T` | no |
| Requant rounding | `raw·s_out − acc·s_x·s_r` (includes the `M_r` rounding) | yes |
| Clipping | `(y − raw)·s_out` | yes |

The first two are the **linear part** `L`. It is the same array for A and B. The last two are the **output stage** `N`. So `RMSE(L)` is a shared floor, and A and B can differ only through `N`.

Two ways to size a term are reported, because they answer different questions:
- **RMS of the term.** How big the term is on its own.
- **Share of MSE**, `Σ term·e / Σ e²`. The four shares add to exactly 1. A share can be negative, which means the term cancels error more than it adds.

The split of the bilinear cross term is a choice (`xh` with the weight term, `w` with the activation term). The script also prints the RMS of the cross term `(xh − x) @ (wh − w).T`, so the reader can see the choice does not move the result.

### Checks the script asserts

The script stops if any of these fail:
1. The four terms add to `e` within 1e-9 on every output, both variants, both splits.
2. `|e|` equals `evaluate()`'s `err` array, so max error and RMSE match Stage 4 exactly. The saturation count (outputs with `raw` outside [−128, 127]) equals `evaluate()`'s `sats`.
3. Weight and activation terms are the same arrays for A and B.
4. The MSE shares add to 1.
5. On calibration, clipping never increases `|e|` on any output, for either variant. (See expectation E1.)

### Figures

Four figures. A is blue and B is orange in every one. Anything that is the same for both variants is drawn in gray. Cal and test are separate panels and are never pooled, because the output scales were fitted on cal.

**F1. Error by source** (`stage6_source.png`)
- Question: which rounding step makes the error, and what does the output scale change?
- Data: share of MSE for each of the four terms, per variant and split. The table next to it also gives the RMS of each term.
- Axes: x = term (4 groups), y = share of MSE. Two bars per group (A, B). Two panels (cal, test). Values labeled, since the small bars are not readable from the axis.
- Explanation under test: INT4 weight rounding dominates both variants. The output scale only trades requant rounding (larger in B) against clipping (A only).
- Supports it: weight share is the largest in all four cases [seen]. Requant RMS matches plain uniform rounding, `sqrt(mean(s_out_r²)/12)`, within 5% for both variants [blind]. A's RMSE sits below the shared floor `RMSE(L)` on cal and above it on test, while B sits slightly above the floor on both [blind for the floor, derived from seen numbers].
- Contradicts it: the shares differ a lot from the squared-RMS ratios. That would mean the terms are correlated, and a "dominant term" story is too simple.
- **E1 [blind].** On calibration the clipping share is zero or negative in both variants. Reason: `s_out` is set from the calibration max, so the float answer is always inside the INT8 range on cal. A clipped output is moved toward the range the true value is in, so every cal clip lowers the error. This would make the 1084 calibration saturations a symptom of error and not a source of it. On test the float answer can be outside the range, so the share can be positive.

**F2. Error by row** (`stage6_rows.png`)
- Question: which rows carry the error, does the row's weight step predict it, and on which rows do A and B differ?
- Data: per-row RMSE and per-row max abs error over the vectors of a split, A and B. Per-row gap `MSE_B − MSE_A`.
- Axes: 2 rows of panels (cal, test) × 3 columns.
  - Column 1: x = `max|w_r|` (log), y = row RMSE (log). Gray line: the spec's RMS form for that row, from `rms_form()`.
  - Column 2: same x, y = row max abs error (log).
  - Column 3: x = A's row output scale `s_out_A,r` (log), y = `MSE_B − MSE_A` (zero line drawn). Gray curve: `(s_out_B² − s_out_A,r²)/12`, with the same `s_out_A,r` as the x axis. It is the gap that requant rounding alone would give.
- Supports "row error is set by the row's weight step": row RMSE rises with `max|w_r|` along the RMS-form line. Rank correlation and the median of measured/RMS-form are printed.
- Contradicts it: weak rank correlation (below about 0.5), or a consistent offset from the line.
- **E2 [blind].** The spread around the line is wide, a factor of 2 or more between rows with the same `max|w_r|`. Reason: if a few input channels hold most of the activation energy, a row's error depends on the rounding of a few weights and does not average over 576. The script prints the effective channel count `(Σ E[x_i²])² / Σ E[x_i²]²` to test the reason.
- **E3 [blind].** On cal, column 3 follows the gray curve: B loses most on rows with a small output range. This is P1's mechanism, located in the output range and not in `max|w_r|`. On test, rows that clip under A fall below the curve. The script reprints the Stage 1 gap correlation (−0.001) and the correlation between `s_out_A,r` and `max|w_r|`.
- The gap in column 3 is a post hoc metric.

**F3. Error by magnitude** (`stage6_magnitude.png`)
- Question: does error grow with activation size, and which weight sizes carry the weight-rounding error?
- Panel a, activation magnitude. One point per vector: x = `rms(xh)` of the vector, y = RMSE over the 1536 rows. A and B, cal and test side by side. Gray line: the RMS form averaged over rows.
  - Supports "error scales with activation size" (the `E_w` formula): points rise along the line.
  - Contradicts it: flat or scattered points.
- Panel b, weight magnitude. x = `|q|` code, 0 to 8. Two bars per code: share of the 884,736 weights at that code, and share of the weight-rounding MSE from those weights. Gray, since A and B have the same weights. Cal only is drawn, test is in the table.
  - Supports uniform rounding (the `s_r²/12` assumption in the RMS form): the two bars match at every code, and the RMS rounding error in units of `s_r` is near 0.289 for every code.
  - Contradicts it: code 0 has an RMS rounding error more than 10% away from 0.289.
  - **E4 [blind].** Most weights are at codes 0 and 1, because each row's step is set by its single largest weight. Code-0 weights have a rounding error below 0.289 `s_r`, so the RMS form overestimates the weight term.

**F4. Outlier channels** (`stage6_channels.png`)
- Question: how much of the error enters through each input channel, and is it concentrated in channels 247, 371 and 308?
- Data: channel `i`'s part of the linear error is `c_i = xh_i·(wh − w)_i + (xh − x)_i·w_i`. These add to `L` exactly. Channel share = `Σ c_i·e / Σ e²`. The channel shares plus the requant and clipping shares add to 1.
- Axes:
  - Panel a: channels sorted by calibration `max|x_i|`, y = INT8 levels used, `max|x_i| / s_x` (log). Gray, the activations are shared. Shows what the outliers cost the other channels in resolution.
  - Panel b: x = channel RMS activation (log), y = channel share of MSE (log), 576 points per variant, the three channels labeled. Gray line: predicted share `E[xh_i²] / Σ_j E[xh_j²]`.
  - Panel c: cumulative share against number of channels, sorted by share. Gray diagonal: every channel equal.
- **E5 [blind].** A channel's share follows its activation energy, because the weight rounding error is about the same size in every column. So the share of the three channels is close to their share of `Σ E[xh²]`.
- Supports "error concentrates in the outlier channels": the three are the top three shares and sit on the line. Contradicts it: the shares are flat near 1/576, or other channels lead.
- Correlation is not the claim. Two ablations back it:
  - **A1, exact weights in three columns.** Rerun with float weights in columns 247, 371, 308 only. Report the RMSE change. Control: the same for 200 random triples of channels (seeded), median and range.
  - **A2, resolution cost.** Set `s_x` from the largest of the other 573 channels and requantize those channels with it. Report the activation term RMS and total RMSE before and after. Expectation [blind, from seen RMS values]: the activation term drops a lot and total RMSE moves by under 3%, because the activation term is not what limits the error.
- Both ablations run in float with the ideal multiplier `s_x·s_r/s_out`, not the integer `M_r`. The script checks that this float path with nothing ablated matches the golden RMSE within 0.001.
- A2 is a diagnostic. A per-channel activation scale is not in this RTL and is not proposed.

### Saturation cause (table, no figure)

The spec and the log (2026-10-09) say the cause is activation quantization error. That is tested directly.

- **2×2 ablation.** Count outputs outside [−128, 127] with weights float or INT4, and activations float or INT8, per split and variant. Float path as above. The float/float cell is 0 on cal by construction. On test it counts outputs that are out of range before any quantization.
- **On the real saturated outputs.** For each one, the push past the limit in LSB, split into the weight, activation and requant terms, signed toward the limit. Report the median share from each.
- **Decision rule, fixed now.** If the weights-only count is at least the activations-only count and the weight term is more than half the median push, a new dated log row supersedes the 2026-10-09 explanation. If activations-only is larger, the old explanation stands. Both numbers are reported either way. The old row and the spec's Surprises text are not edited. A superseding note goes in a new dated section at the end of `01-spec-golden.md`.
- **E6 [blind].** Both single ablations give hundreds of saturations. Reason: under A every row's calibration max sits exactly on ±127, so any error above 0.5 LSB in the right direction saturates it. The lack of headroom is the root cause, and either error source is enough to trigger it. The script counts rows that saturate on their own calibration-max vector, split by the sign of that max (the negative side has one extra LSB). About half is expected.
- **447 vs. 817 rows.** The script counts rows with at least one calibration saturation under several definitions: either side, positive side only, overshoot of at least 1 LSB, and from the float path before rounding. If one reproduces 447, the docs say which. If none does, 447 is reported as not reproduced, and only the scripted count is quoted, with its definition.

### Predictions P1 to P3 against the measurements

| Prediction | Already measured | What Stage 6 adds |
| --- | --- | --- |
| P1: A max error ≤ B, gap largest on rows with small `max\|w\|` | FAIL on the isolated comparison (Stage 1 amendment) | A's max error with the clipping term removed, against B's. Term shares on the 100 largest errors per variant and split. The row-gap mechanism from F2 column 3. No change is made to make P1 pass |
| P2: max error below worst-case `E_r`, closer to the RMS form | PASS | Measured RMS of each term against its own RMS-form term (`rms_form()` with the other scales set to 0), and the largest `\|e\| / E_r` |
| P3: real-weight `\|acc\|` fits 18 bits, because sums grow like √K | PASS (2518) | Bits actually needed. The no-cancellation sum `Σ\|q\|·\|x_int\|` per output, to check the stated reason. If that sum also fits 18 bits, P3 passed because the operands are small, and the √K argument was not needed |
| P4 | — | Every wrong prediction or wrong reason goes in the decision log as a surprise with its explanation |

### Statistics and limits

- One layer, one model, 12 short prompts (8 cal, 4 test). Tokens from the same prompt are correlated, so the independent sample count is closer to 8 and 4 than to 118 and 57.
- The 2026-10-10 bootstrap resampled tokens. Its interval is probably too narrow. Stage 6 says so and does not reuse it.
- The export does not record which prompt a token came from, so a by-prompt resample is not possible without changing the export. Stage 6 adds **no** new intervals or significance tests. A vs. B differences are described, not tested.
- To show how few tokens drive a result, the log prints how many vectors hold half of A's clipping error on test, and on how many test vectors A's RMSE is above B's.

### Script and outputs

One script, `model/error_analysis.py`. It reuses `evaluate()`, `rms_form()`, `NPZ_PATH` and `SPLITS` from `check_golden.py`. It does not import `golden.py`'s loop: the terms need `raw` before clipping, which `gemv_int` does not return, so `raw` is recomputed with NumPy integers and check 2 ties it back to the golden model.

| File | Content |
| --- | --- |
| `results/stage6_error.log` | Every number quoted in the docs, the check results, and the Python, NumPy and Matplotlib versions |
| `results/stage6_error.md` | Tables: four-term split, saturation 2×2, row-count definitions, ablations A1 and A2, predictions |
| `results/stage6_source.png`, `stage6_rows.png`, `stage6_magnitude.png`, `stage6_channels.png` | F1 to F4 |

- All files are written with LF line endings. PNGs are written without the Matplotlib version in the metadata.
- Repeat check: two runs must give identical bytes for all six files. **This holds within one environment only.** PNG bytes can differ between Matplotlib versions and between operating systems (font rendering), so a Windows run and a run in the pinned WSL venv are not expected to match byte for byte. The committed figures come from Python 3.12.10, NumPy 2.4.3 and Matplotlib 3.10.8 on Windows, which are newer than the `requirements.txt` pins. The log records the versions. Figures use Matplotlib's bundled DejaVu Sans, not a system font.

### `make results`

```make
results:
	test -f $(EXPORT_NPZ) || $(MAKE) export
	python3 model/compare_variants.py
	python3 model/error_analysis.py
```

As built. The first draft had `results: $(EXPORT_NPZ)`. That prerequisite also re-runs the export whenever `export_layer.py` has a newer timestamp than the `.npz`, which is the case in this checkout, and the export needs torch and the model. `make results` now exports only if the `.npz` is missing.

- It regenerates `stage4_variants.md` and the Stage 6 files. The Stage 4 cycle counts are read from the committed sim logs (`stage4_layer_pc.log`, `stage4_layer_iso.log`).
- It does not rerun simulation or synthesis, and it does not rewrite the Stage 1 or Stage 5 results.
- `compare_variants.py` gets `newline="\n"` on its one `open(..., "w")`, so the table is LF on Windows too. No other change to Stage 4 code.

**PRD §9 gap, proposed wording** (for this doc, the README and a decision-log row):

> `make results` regenerates the results table and the error-analysis tables and figures from the exported layer and the committed simulation logs. It does not rerun simulation. PRD §9 asks for one command that does both. Here it is two steps, because the simulations are slow: `make test-layer` and `make test-layer-iso` (about 4 minutes each) rewrite the two logs the cycle counts come from, and `make test-layer-full` (about 2 hours per variant) is the bit-exact check behind the error figures. The error numbers do not depend on a simulation run: the golden model computes them, and the RTL matches it bit for bit on all 175 vectors.

### Original design bullets (2026-10-09)

- **Error by row:** max abs and RMSE per output row, for both variants. Plot as a sorted bar or a scatter against row norm.
- **Error by magnitude:** error vs. input activation magnitude and vs. weight magnitude.
- **Outlier channels:** identify input channels with large activation magnitude and check whether error clusters there.
- **Predictions:** compare with the Week 1 predicted results, and say which predictions were wrong and why.
- All plots generated by script into `results/`.

## Deliverables

- [x] Error-by-row plot, both variants: `results/stage6_rows.png`
- [x] Error-by-magnitude plot: `results/stage6_magnitude.png`
- [x] Outlier-channel analysis: `results/stage6_channels.png`, ablations A1 and A2
- [x] Error-by-source plot (added in the design): `results/stage6_source.png`
- [x] Written breakdown, with predicted vs. measured comparison: Results below, tables in `results/stage6_error.md`
- [x] At least one explained surprise, logged in the decision log under type **surprise**: six rows dated 2027-01-01
- [x] `make results` works and repeats byte for byte

## Verification

- Every number in the text links to a script and a log file (PRD §9).
- Negative findings stay in. A variant that is worse is a result.

## Decisions

Logged in the [decision log](../decision-log.md), rows dated 2027-01-01, Stage 6.

## Risks

- Analysis stays descriptive with no explanation. Mitigation: for each plot, write one sentence on the mechanism, or mark it as unexplained.

## Results

Source: `make results` on 2027-01-01. Every number below is in `results/stage6_error.log`, and the tables are in `results/stage6_error.md`. Script: `model/error_analysis.py`. Python 3.12.10, NumPy 2.4.3, Matplotlib 3.10.8. Two runs from scratch gave identical bytes for all six Stage 6 files, and `stage4_variants.md` came out unchanged.

The five checks passed: the four terms add to the error (residual 8e-16), max error, RMSE and saturation counts equal `evaluate()` for both variants and both splits, the weight and activation terms are the same arrays for A and B, the shares add to 1, and no calibration clip increases `|e|`.

**Limits, read first.** One layer of one model, 12 short prompts. Tokens from one prompt are correlated, so there are far fewer independent samples than 118 and 57. All of these vectors were measured before this stage, so every metric here is post hoc. There are no intervals or significance tests. The 2026-10-10 bootstrap resampled tokens, so its interval is probably too narrow, and it is not reused. Nothing was tuned to make a prediction pass.

### Error by source (F1)

![Error by source](../../results/stage6_source.png)

| Variant | Split | RMSE | Weight rounding | Activation rounding | Requant rounding | Clipping |
| --- | --- | --- | --- | --- | --- | --- |
| A | cal | 0.0972 | 93.88% | 6.09% | 0.15% | −0.11% |
| A | test | 0.1043 | 83.93% | 5.06% | 0.11% | 10.90% |
| B | cal | 0.0984 | 92.30% | 6.00% | 1.70% | 0.00% |
| B | test | 0.0999 | 92.82% | 5.63% | 1.55% | 0.00% |

Shares of MSE. The RMS of each term is in `stage6_error.md`.

- **Mechanism:** INT4 weight rounding makes 84% to 94% of the squared error in every case. It is the same array in A and B, so the output scale can only move the last few percent.
- The shared floor, the RMSE with a perfect output stage, is 0.0975 on cal and 0.0991 on test. B sits just above it on both splits (0.0984, 0.0999), because its one coarse output step adds 1.55% to 1.70% of rounding error. Requant rounding is plain uniform rounding: measured over predicted `sqrt(mean(s_out²)/12)` is 0.998 to 1.000.
- A's fine per-row step adds almost nothing (0.15%). What A adds is clipping, and the sign of that flips between splits.
- **E1 held.** On calibration no clip increases the error, and the clipping share is −0.11%. A's calibration RMSE (0.0972) is below the shared floor (0.0975). On test the clipping share is +10.90%.
- **This explains the mixed RMSE result from Stage 4.** A wins on cal because clipping to the calibrated range is free there. B wins on test because test outputs leave that range and A clips them. A's RMSE is above B's on 1 of 118 calibration vectors and on 44 of 57 test vectors, so within a split the direction is consistent across tokens.

### Saturation cause (table)

Outputs outside [−128, 127], with each input quantized or not:

| Variant | Split | Nothing quantized | INT4 weights only | INT8 activations only | Both | Golden |
| --- | --- | --- | --- | --- | --- | --- |
| A | cal | 0 | 1039 | 543 | 1085 | 1084 |
| A | test | 1225 | 1259 | 1213 | 1266 | 1266 |
| B | cal | 0 | 1 | 0 | 1 | 1 |
| B | test | 0 | 0 | 0 | 0 | 0 |

The float path uses the ideal multiplier, so "Both" can differ from the golden count by the `M_r` rounding (1085 against 1084).

- **The 2026-10-09 explanation is superseded.** It said activation quantization error causes the calibration saturations. By the rule fixed in the design: weights-only gives 1039 saturations against 543 for activations-only, and on the real saturated outputs the weight term is 93% of the push past the limit (median). The median push is 7.33 LSB from weights and 0.66 LSB from activations. The "up to 50 LSB" in the old note needs the weights: activations alone overshoot by at most 10.5 LSB.
- The old explanation was incomplete, not baseless. Activation error alone still saturates 543 outputs.
- **Root cause: no headroom (E6 held).** Under A every row's calibration max sits on the limit. The saturated outputs had a median of 1.00 LSB of room. 693 of 1536 rows (45%) saturate on the very vector that set their scale: 48% of rows whose max is positive and 43% of rows whose max is negative, where there is one more LSB.
- **Test saturations are mostly not quantization at all.** 1225 of the 1266 happen with nothing quantized, because the float output is outside the calibrated range. 1.46% of test float outputs are larger than their row's calibration max. A max taken over 118 samples is beaten by a new sample 1/119 = 0.84% of the time even if the samples are exchangeable, so part of this is built into min/max calibration. The measured rate is higher than that. Correlated tokens and different prompts would both do this, and which one it is was not tested.
- Saturation is spread over tokens: 109 of 118 calibration vectors and 53 of 57 test vectors have at least one. Half of A's test clipping energy is in 10 vectors.
- **447 vs. 817 rows.** Both are right, with different definitions. 817 rows have at least one saturation on either side (1084 outputs). 447 rows have one on the positive side, `raw > 127` (570 outputs). 402 rows have one on the negative side. The 2026-10-09 note said "past 127", so it counted the positive side only.

### Error by row (F2)

![Error by row](../../results/stage6_rows.png)

- **Mechanism, columns 1 and 2:** a row's error follows its weight step, because the weight term dominates and scales with `s_r = max|w_r|/7`. Rank correlation of row RMSE with `max|w_r|` is 0.61 to 0.67, and the median of measured over RMS form is 0.93 to 0.97.
- **E2, close but not met as written.** The 95th over 5th percentile of measured/RMS form is 1.85 to 2.10, so "a factor of 2 or more" holds in one case of four. The reason given for the spread is supported: the activation energy is spread over an effective 16.5 channels on cal and 18.1 on test, out of 576, so a row's error depends on a few weights. It is backed by ablation A1 below, not by a separate row-level ablation.
- **Mechanism, test max error under A:** the group of blue points far above the cloud in the test max-error panel is clipping. With the clipping term removed, A's test max error is 0.7789 (see P1).
- **E3 failed. Column 3 is unexplained at the row level.** The per-row gap `MSE_B − MSE_A` does not follow the requant-only curve: correlation 0.037 on cal and −0.121 on test. On average the direction is as predicted on cal (B worse on 82% of rows, mean gap 0.000228 against 0.000144 predicted). But the predicted gap barely changes from row to row (SD 0.000011), and the cross term between the output stage and the shared weight error changes 35 times more (SD 0.000383). So which rows B loses on is set by chance alignment with the weight error on cal, and by which rows clip on test. No row property was found that predicts it. The Stage 1 gap correlation with `max|w_r|` reproduces at −0.001.

### Error by magnitude (F3)

![Error by magnitude](../../results/stage6_magnitude.png)

- **Mechanism, panels 1 and 2:** error scales with activation size, as the `E_w` formula says. Rank correlation of per-vector RMSE with `rms(xh)` is 0.93 to 0.96, and the median of measured over RMS form is 0.98 to 1.03.
- **Not expected:** 8 calibration and 4 test vectors have `rms(xh)` near 0.018 against a median of 0.140. Their count matches the number of prompts and calibration index 0 is one of them, so they look like the first token of each prompt. That is an inference, since the export has no prompt ids. On these vectors the weight error is small (floor 0.0240 on cal), and B's coarse output step shows: RMSE 0.0270 for B against 0.0243 for A on cal, and 0.0268 against 0.0239 on test. This is the one place where the per-channel output scale clearly helps.
- **Mechanism, panel 3:** INT4 rounding error is uniform at every code. RMS error over `s_r` is 0.286 to 0.296 for codes 0 to 6, against 0.289 for uniform rounding. Code 7 is 0.211, because nothing lies above the row maximum, so that code is only used from one side.
- **E4, half right.** 56% of weights are at code 0 or 1. But their rounding error is not smaller than uniform (0.286 at code 0), so the RMS form does not overestimate the weight term.
- Code-0 weights are 21.3% of the weights and 31.7% of the weight-rounding MSE on cal. Weighting each weight by its row's `s_r²` and its channel's activation energy gives 34.9%, and by `s_r²` alone 24.9%. So the excess comes mostly from where those weights sit, in high-energy input channels. This is an accounting check, not an ablation.

### Outlier channels (F4)

![Outlier channels](../../results/stage6_channels.png)

- Channels 247, 371 and 308 have the largest activations on both splits: max |x| of 2.295, 2.015 and 1.662 on cal, against a median channel max of 0.284. Channel 247 sets `s_x`.
- **Mechanism, panel 1:** because three channels set the step, the median channel uses 15.7 of the 127 INT8 levels, and 310 of 576 channels use fewer than 16.
- **Mechanism, panels 2 and 3 (E5 held):** a channel's share of the error follows its share of activation energy, because weight rounding error is the same size in every column and is multiplied by the activation. Correlation of log share with log energy share is 0.92 to 0.94. The three channels hold 33.1% of the activation energy on cal and carry 30.7% (A) and 30.2% (B) of the MSE. 54 channels carry half of the channel-borne error on cal.
- **Ablation A1 (causal).** With exact float weights in those three columns only, RMSE drops by 15.7% to 17.5% across the four cases. For 200 random triples of other channels the largest drop is about 1.2%.
- **Ablation A2.** If the other 573 channels set the activation step, it would be 1.85 times finer. The activation term falls from 0.0241 to 0.0131 on cal, and total RMSE falls by 1.7% to 2.2%. So the outliers cost every other channel about one bit of activation resolution, and that bit is not what limits the error. Diagnostic only. A per-channel activation scale is not in the RTL.

### Predictions against measurements

| Prediction | Verdict | Stage 6 finding |
| --- | --- | --- |
| P1: A max error ≤ B | FAIL, unchanged | With clipping removed, A's max error is 0.8116 (cal) and 0.7789 (test), against 0.8003 and 0.7639 for B. So clipping is why A's test max is 1.3758, but A does not go below B without it either. The 100 largest errors are 97% to 98% weight rounding in every case except A on test, where 87 of 100 are saturated and 89% of their squared error is clipping |
| P1: gap largest on rows with small `max\|w\|` | Not supported | Correlation −0.001. The row-level gap is not predicted by the output scale either (E3) |
| P2: below worst case, closer to RMS form | PASS, now per term | Measured over RMS form is 0.99 to 1.00 for weights, 0.97 to 0.98 for activations and 1.00 for requant. The largest `\|e\| / E_r` is 0.135 to 0.138, and 0.418 for A on test (clipped outputs) |
| P3: `\|acc\|` fits 18 bits, because sums grow like √K | PASS, for a different reason | Max `\|acc\|` is 2518 (cal) and 2220 (test), which needs 13 signed bits. With no cancellation at all the largest sum is 7716 and 7722, which needs 14 bits. So 18 bits would hold even if every product had the same sign. The operands are small. Cancellation saves about one more bit |

- **Why P1 failed.** The prediction assumed the output scale matters for max error. It mostly does not: the largest errors are weight rounding, which A and B share. What the output scale does change is clipping, and that goes against A on data it was not calibrated on.
- The remaining A minus B difference in max error without clipping is 0.011 on cal and 0.015 on test. That is less than half of B's output step (`s_out_B` = 0.0437). It is one output in each case and is not explained further.

### What was not verified

- The script was run on Windows only, with NumPy 2.4.3 and Matplotlib 3.10.8. It was not run in the pinned WSL venv (NumPy 2.1.3, Matplotlib 3.9.2). The tables print 2 to 4 significant digits and should not change. The PNG bytes may.
- `make results` was run with MSYS2 `make` on Windows. It was not run from a clean checkout, and the export step inside it was not exercised, since the `.npz` was already there.
- No RTL or simulation was run in this stage. The link from these numbers to the RTL is the 2026-12-31 bit-exact run.
- The first-token reading of the 12 low-activation vectors is an inference from their count and position.

## Surprises

All logged in the [decision log](../decision-log.md) on 2027-01-01.

- **Calibration saturations are mainly INT4 weight rounding, not activation error.** Supersedes the 2026-10-09 explanation. Explained: weights-only gives 1039 saturations against 543, and the weight term is 93% of the push. The root cause is zero headroom.
- **Test saturations are mostly a calibration-range effect.** 1225 of 1266 happen with nothing quantized. Partly explained by the order statistics of a max over 118 samples. The excess over 0.84% is not explained.
- **Clipping lowers the error on calibration.** A's calibration RMSE is below the shared floor. Explained by construction, and asserted in the script. This is what made the Stage 4 RMSE result mixed.
- **447 rows was the positive side only.** Either side is 817 rows. Explained: two definitions.
- **Three input channels carry about 30% of the error.** Explained by activation energy, and backed by ablation A1.
- **P3 passed for a different reason than the one written.** The operands are small, and the √K argument was not needed.
- **Failed expectations, kept:** E3 (the per-row A vs. B gap follows the output scale) failed and is unexplained at the row level. E4's second half (code-0 weights round better than uniform) failed. E2's "factor of 2" held in one case of four.
