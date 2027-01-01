# Stage 6 error analysis: tables

Written by `model/error_analysis.py` (`make results`). Log with the checks and versions: `results/stage6_error.log`.

**Read this first.** One layer of one model, 12 short prompts (8 calibration, 4 test). Each vector is one token, and tokens from the same prompt are correlated, so there are far fewer independent samples than 118 and 57. These vectors were already measured in Stages 1 and 4, so every metric chosen here is post hoc. There are no intervals or significance tests in this file. Differences between A and B are described, not tested.

Variant A = per-channel output scale (`pc`). Variant B = per-tensor output scale (`iso`). Same INT4 weights in both.

### Four-term split: RMS of each term, and its share of MSE

| Variant | Split | RMSE | RMS weight rounding | RMS activation rounding | RMS requant rounding | RMS clipping | Share weight | Share act | Share requant | Share clip |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0.0972 | 0.0945 | 0.0241 | 0.0038 | 0.0071 | 93.88% | 6.09% | 0.15% | -0.11% |
| A per-channel | test | 0.1043 | 0.0963 | 0.0238 | 0.0038 | 0.0365 | 83.93% | 5.06% | 0.11% | 10.90% |
| B per-tensor out | cal | 0.0984 | 0.0945 | 0.0241 | 0.0126 | 0.0002 | 92.30% | 6.00% | 1.70% | -0.00% |
| B per-tensor out | test | 0.0999 | 0.0963 | 0.0238 | 0.0126 | 0.0000 | 92.82% | 5.63% | 1.55% | 0.00% |

Share of MSE is `sum(term * e) / sum(e^2)`. The four shares add to 1. A negative share means the term removes error.

### Shared floor: RMSE with a perfect output stage (weight + activation terms only)

| Split | Floor RMSE(L) | A RMSE | B RMSE | RMS of cross term |
| --- | --- | --- | --- | --- |
| cal | 0.0975 | 0.0972 | 0.0984 | 0.00361 |
| test | 0.0991 | 0.1043 | 0.0999 | 0.00363 |

### Requant rounding against plain uniform rounding, sqrt(mean(s_out^2)/12)

| Variant | Split | Measured RMS | Uniform | Ratio |
| --- | --- | --- | --- | --- |
| A per-channel | cal | 0.00378 | 0.00379 | 0.999 |
| A per-channel | test | 0.00379 | 0.00379 | 1.000 |
| B per-tensor out | cal | 0.01258 | 0.01260 | 0.999 |
| B per-tensor out | test | 0.01257 | 0.01260 | 0.998 |

### Saturation cause, 2x2 ablation: outputs outside [-128, 127]

| Variant | Split | Nothing quantized | INT4 weights only | INT8 activations only | Both (float path) | Golden |
| --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0 | 1039 | 543 | 1085 | 1084 |
| A per-channel | test | 1225 | 1259 | 1213 | 1266 | 1266 |
| B per-tensor out | cal | 0 | 1 | 0 | 1 | 1 |
| B per-tensor out | test | 0 | 0 | 0 | 0 | 0 |

Float path: ideal multiplier `s_x*s_r/s_out`, not the integer `M_r`. 'Nothing quantized' on test counts float outputs that are already outside the calibrated range.

Test float outputs larger than their row's calibration max: 1275 of 87552 (1.46%). If the 118 calibration vectors and the test vectors were exchangeable, a new value would beat the max of 118 with probability 1/119 = 0.84%.

### Variant A, on the saturated outputs: what pushed them past the limit (LSB, signed toward the limit)

| Split | Saturated | Float already outside | Median room | Median weight push | Median activation push | Median requant push | Median weight share of push | Weight push larger than activation push | Max overshoot |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cal | 1084 | 0 | 1.00 | 7.33 | 0.66 | 0.02 | 93% | 89% | 50.0 |
| test | 1266 | 1056 | -14.26 | 3.00 | 0.22 | 0.01 | 93% | 86% | 144.0 |

Decision rule (fixed in the design doc): weights-only count 1039 vs. activations-only count 543 on A cal, median weight share of the push 93%. Both conditions hold, so the 2026-10-09 explanation (activation quantization error) is superseded.

### Variant A, calibration: does a row saturate on the vector that set its own output scale?

| Sign of the row's calibration max | Rows | Saturate on that vector | Fraction |
| --- | --- | --- | --- |
| positive (limit +127) | 758 | 361 | 48% |
| negative (limit -128) | 778 | 332 | 43% |
| all | 1536 | 693 | 45% |

### Variant A, calibration: rows with at least one overshoot, by definition (the 2026-10-09 log says 447 rows, up to 50 LSB)

| Definition | Rows | Outputs | Max overshoot past 127 (LSB) |
| --- | --- | --- | --- |
| golden raw outside [-128, 127], either side (a saturation) | 817 | 1084 | 50.0 |
| golden raw > 127 (positive side only) | 447 | 570 | 50.0 |
| golden raw < -128 (negative side only) | 402 | 514 | 41.0 |
| golden |raw| > 127 (counts -128 as past the limit) | 871 | 1173 | 50.0 |
| golden |raw| >= 129 (at least 2 LSB past 127) | 763 | 1001 | 50.0 |
| before rounding, |xh @ wh / s_out| > 127 | 913 | 1242 | 50.4 |
| quantized activations, float weights, |xh @ w / s_out| > 127 | 825 | 879 | 10.5 |
| float activations, quantized weights, |x @ wh / s_out| > 127 | 905 | 1206 | 48.9 |

### Error by row: row RMSE against max|w_r| and against the spec's RMS form

| Variant | Split | Rank corr. with max\|w_r\| | Median measured / RMS form | 5th pct | 95th pct | 95th / 5th | Effective input channels (of 576) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0.665 | 0.929 | 0.728 | 1.360 | 1.87 | 16.5 |
| B per-tensor out | cal | 0.664 | 0.938 | 0.735 | 1.359 | 1.85 | 16.5 |
| A per-channel | test | 0.606 | 0.965 | 0.715 | 1.502 | 2.10 | 18.1 |
| B per-tensor out | test | 0.663 | 0.931 | 0.704 | 1.358 | 1.93 | 18.1 |

### Per-row gap MSE_B - MSE_A (post hoc metric) against the requant-only prediction (s_out_B^2 - s_out_A,r^2)/12

| Split | Corr. gap vs. prediction | Corr. output-stage-only gap vs. prediction | Rank corr. gap vs. s_out_A,r | Rows where B is worse | Mean gap | Mean prediction | SD of prediction across rows | SD of cross term across rows |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cal | 0.037 | 0.070 | -0.086 | 82% | 0.000228 | 0.000144 | 0.000011 | 0.000383 |
| test | -0.121 | -0.114 | 0.173 | 54% | -0.000897 | 0.000144 | 0.000011 | 0.001625 |

Gap = output-stage-only part `mean(N_B^2) - mean(N_A^2)` + cross term `2*mean(L*(N_B - N_A))`, where L is the shared weight + activation error and N is a variant's requant + clipping error.

Stage 1 gap correlation (mean abs error gap vs. max|w_r|, all vectors): -0.001. Rank correlation of A's row output scale s_out_A,r with max|w_r|: 0.207. s_out_B = 0.04365; s_out_A,r min / median / max = 0.00471 / 0.01187 / 0.04365.

### Error by activation magnitude: per-vector RMSE against the vector's rms(xh)

| Variant | Split | Vectors | Min rms(xh) | Median | Max | Rank corr. RMSE vs. rms(xh) | Median measured / RMS form |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 118 | 0.018 | 0.140 | 0.165 | 0.926 | 0.983 |
| B per-tensor out | cal | 118 | 0.018 | 0.140 | 0.165 | 0.928 | 0.987 |
| A per-channel | test | 57 | 0.018 | 0.139 | 0.163 | 0.927 | 1.033 |
| B per-tensor out | test | 57 | 0.018 | 0.139 | 0.163 | 0.962 | 0.994 |

Vectors with rms(xh) under half the median: cal [0, 10, 23, 38, 54, 71, 88, 105], test [0, 13, 25, 44]. That is 8 and 4 vectors, the same as the number of prompts (8 and 4), and cal starts at index 0, so these look like the first token of each prompt. The export does not store prompt ids, so this is an inference.

RMSE on those low-activation vectors: A per-channel cal 0.0243, B per-tensor out cal 0.0270, A per-channel test 0.0239, B per-tensor out test 0.0268. Shared floor (weight + activation terms) on them: cal 0.0240, test 0.0236.

### Error by weight magnitude: INT4 code |q|, its share of the weights and of the weight-rounding MSE

| \|q\| | Share of weights | RMS rounding error / s_r | Share of weight MSE, cal | Share of weight MSE, test | Share of sum(s_r^2) | Share of sum(s_r^2 * channel energy), cal |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 21.31% | 0.286 | 31.71% | 31.19% | 24.85% | 34.94% |
| 1 | 35.03% | 0.288 | 39.34% | 39.60% | 35.68% | 36.44% |
| 2 | 22.68% | 0.290 | 16.21% | 16.41% | 21.24% | 15.88% |
| 3 | 12.15% | 0.289 | 7.50% | 7.46% | 10.80% | 7.42% |
| 4 | 5.58% | 0.296 | 3.43% | 3.45% | 4.76% | 3.21% |
| 5 | 2.17% | 0.292 | 1.09% | 1.18% | 1.78% | 1.12% |
| 6 | 0.76% | 0.295 | 0.61% | 0.59% | 0.60% | 0.52% |
| 7 | 0.33% | 0.211 | 0.11% | 0.10% | 0.29% | 0.48% |

Uniform rounding would give 0.289 (1/sqrt(12)) at every code. All weights together: 0.289. Codes run -7..7.

### Largest input channels by max |x|

| Channel | Max \|x\| cal | Max \|x\| test | RMS x cal | Levels used cal (of 127) |
| --- | --- | --- | --- | --- |
| 247 | 2.295 | 2.204 | 1.563 | 127 |
| 371 | 2.015 | 2.121 | 0.638 | 111 |
| 308 | 1.662 | 1.473 | 0.808 | 92 |
| 230 | 1.242 | 1.165 | 0.452 | 69 |
| 248 | 1.193 | 1.131 | 0.285 | 66 |
| 157 | 1.186 | 0.900 | 0.302 | 66 |

Top three on test: [247, 371, 308]. Median channel: max |x| 0.284 on cal, 15.7 levels used. Channels using under 16 levels (4 bits): 310 of 576. Under 32 levels: 563.

### Outlier channels [247, 371, 308]: share of MSE against share of activation energy

| Variant | Split | MSE share of the three | Their share of activation energy | Top three by MSE share | Channels for 50% of the channel-borne MSE | Channels for 90% | Channels with share <= 0 | Corr. log share vs. log energy share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 30.7% | 33.1% | [247, 308, 371] | 54 | 419 | 0 | 0.920 |
| A per-channel | test | 28.8% | 35.0% | [247, 371, 308] | 50 | 408 | 0 | 0.931 |
| B per-tensor out | cal | 30.2% | 33.1% | [247, 308, 371] | 54 | 419 | 1 | 0.941 |
| B per-tensor out | test | 31.9% | 35.0% | [247, 371, 308] | 50 | 408 | 0 | 0.935 |

### Ablation A1: exact (float) weights in columns [247, 371, 308] only. Control: 200 random triples of other channels

| Variant | Split | RMSE, float path | RMSE, three exact | Change | Control median | Control range |
| --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0.0972 | 0.0810 | -16.7% | 0.0971 | 0.0961..0.0972 |
| A per-channel | test | 0.1043 | 0.0879 | -15.7% | 0.1042 | 0.1031..0.1043 |
| B per-tensor out | cal | 0.0984 | 0.0822 | -16.5% | 0.0982 | 0.0972..0.0983 |
| B per-tensor out | test | 0.0999 | 0.0824 | -17.5% | 0.0998 | 0.0987..0.0999 |

### Ablation A2: activation step set by the other 573 channels (diagnostic only, not in the RTL)

| Variant | Split | Activation term RMS | After | RMSE, float path | RMSE after | Change |
| --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0.0241 | 0.0131 | 0.0972 | 0.0951 | -2.2% |
| A per-channel | test | 0.0238 | 0.0132 | 0.1043 | 0.1025 | -1.7% |
| B per-tensor out | cal | 0.0241 | 0.0131 | 0.0984 | 0.0963 | -2.2% |
| B per-tensor out | test | 0.0238 | 0.0132 | 0.0999 | 0.0980 | -1.9% |

A2 step: s_x 0.01807 becomes 0.00978 (1.85x finer) for the 573 channels. The three outlier channels keep the original step.

### P1: max abs error with and without the clipping term, and what the 100 largest errors are made of

| Variant | Split | Max abs error | Max with clipping removed | Top 100 saturated | Top-100 share weight | Top-100 share act | Top-100 share requant | Top-100 share clip |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0.8116 | 0.8116 | 0% | 98% | 2% | 0% | 0% |
| A per-channel | test | 1.3758 | 0.7789 | 87% | 11% | -0% | -0% | 89% |
| B per-tensor out | cal | 0.8003 | 0.8003 | 0% | 97% | 2% | 1% | 0% |
| B per-tensor out | test | 0.7639 | 0.7639 | 0% | 97% | 2% | 0% | 0% |

### P2: each term against its own RMS-form term, and the worst-case bound

| Variant | Split | Weight RMS | RMS form | Ratio | Activation RMS | RMS form | Ratio | Requant RMS | RMS form | Ratio | Largest \|e\| / E_r |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A per-channel | cal | 0.0945 | 0.0954 | 0.99 | 0.0241 | 0.0246 | 0.98 | 0.0038 | 0.0038 | 1.00 | 0.135 |
| A per-channel | test | 0.0963 | 0.0967 | 1.00 | 0.0238 | 0.0246 | 0.97 | 0.0038 | 0.0038 | 1.00 | 0.418 |
| B per-tensor out | cal | 0.0945 | 0.0954 | 0.99 | 0.0241 | 0.0246 | 0.98 | 0.0126 | 0.0126 | 1.00 | 0.138 |
| B per-tensor out | test | 0.0963 | 0.0967 | 1.00 | 0.0238 | 0.0246 | 0.97 | 0.0126 | 0.0126 | 1.00 | 0.135 |

### P3: accumulator size on the real layer

| Split | Max \|acc\| | Signed bits needed | Max sum of \|q\|*\|x_int\| (no cancellation) | Signed bits needed | Max \|acc\| / no-cancellation | 18-bit limit |
| --- | --- | --- | --- | --- | --- | --- |
| cal | 2518 | 13 | 7716 | 14 | 0.326 | 131072 |
| test | 2220 | 13 | 7722 | 14 | 0.287 | 131072 |

### How few tokens drive the A vs. B difference

| Split | Vectors | Vectors with a saturation under A | Vectors holding half of A's clipping energy | Vectors where A's RMSE is above B's |
| --- | --- | --- | --- | --- |
| cal | 118 | 109 | 24 | 1 |
| test | 57 | 53 | 10 | 44 |
