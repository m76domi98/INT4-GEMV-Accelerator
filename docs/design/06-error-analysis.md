# Stage 6: Where the error comes from

**Done 2027-01-01.** `make results` rebuilds everything here. All the tables are in [stage6_error.md](../../results/stage6_error.md) and the log is [stage6_error.log](../../results/stage6_error.log).

**Keep in mind:** this is one layer, one model and 12 short prompts. Tokens from the same prompt are related, so I really have a lot fewer than 175 independent samples. I'd also already seen these results before picking what to measure here, so none of it is a clean test. I'm describing what happened, not proving which version is better.

## The short version

- Rounding the weights to 4 bits is 84% to 94% of the squared error, for A and B.
- The output scale only swaps one small error for another: B rounds more, A clips.
- Three input channels carry about 30% of the error.
- My old explanation for the clipping was wrong.

## How I split it up

The total error is exactly the sum of four parts, and the script checks that they add up:

1. **Weight rounding**, from squeezing the weights to 4 bits
2. **Activation rounding**, from squeezing the inputs to 8 bits
3. **Requant rounding**, from rounding the output to 8 bits
4. **Clipping**, when an output doesn't fit

The first two are identical for A and B. Only the last two can be different.

## Which part is biggest

![Error by source](../../results/stage6_source.png)

| Version | Data | Weights | Activations | Requant | Clipping |
| --- | --- | ---: | ---: | ---: | ---: |
| A | calibration | 93.88% | 6.09% | 0.15% | -0.11% |
| A | test | 83.93% | 5.06% | 0.11% | 10.90% |
| B | calibration | 92.30% | 6.00% | 1.70% | 0.00% |
| B | test | 92.82% | 5.63% | 1.55% | 0.00% |

Clipping is *negative* for A on calibration. That's not a typo. The true output always fits on calibration data, so if something goes over the limit it's because of error, and clipping pushes it back toward the right answer.

On test data the true output can be out of range, and then clipping hurts. That's why A wins on calibration and B wins on test.

## Why outputs clip

In Stage 1 I blamed activation rounding. I tested it by only quantizing one thing at a time, for A on calibration:

| What's quantized | Clipped outputs |
| --- | ---: |
| Nothing | 0 |
| Only the weights | 1,039 |
| Only the activations | 543 |
| Both | 1,085 |

So it's mostly the weights. On the outputs that really clipped, weight error was 93% of the push (median).

The root cause is that A has no headroom. 693 of the 1,536 rows clip on the exact vector that set their scale.

On test data it's a different story. 1,056 of the 1,266 clipped outputs (83%) were already out of range before any quantization. Part of that is just how it goes when you set a limit from 118 samples: a new one should beat it about 0.84% of the time. I got 1.46%, and I don't know where the extra comes from.

**447 or 817 rows?** Both are right. 447 rows go over the top limit, and 817 go over either one.

## Which rows

![Error by row](../../results/stage6_rows.png)

Rows with a bigger max weight have more error, because their rounding steps are bigger. The blue dots floating above everything in the test max-error plot are A clipping.

**I can't explain the right column.** I expected B to lose most on rows with small outputs, and it doesn't (correlation 0.037 on calibration, -0.121 on test). Which rows B loses on looks like luck in how its rounding lines up with the weight error.

## Big and small values

![Error by magnitude](../../results/stage6_magnitude.png)

Bigger inputs mean more error, pretty much in a straight line.

12 vectors are tiny compared to the rest. I think they're the first token of each prompt, but the export doesn't save that, so it's a guess. A does a bit better on those because B's steps are too coarse for them.

## The three loud channels

![Outlier channels](../../results/stage6_channels.png)

Channels 247, 371 and 308 have way bigger activations than the rest, so any weight error there gets multiplied by a big number. They have 33% of the activation energy and about 30% of the error.

To check that it's really them, I gave just those three columns exact weights. RMSE dropped by 16% to 18%. Doing the same to 200 random sets of three channels never got past about 1.2%.

They also set the input scale for everyone, which costs the other channels about one bit. Fixing that only improves RMSE by about 2% though, so it's not the real problem.

## My predictions

| Prediction | What happened |
| --- | --- |
| **P1:** A has lower max error than B | **Wrong.** Even without clipping A doesn't beat B. The biggest errors are mostly weight rounding, and they share that |
| **P2:** error is close to the typical estimate and below the worst case | **Right**, for each part separately too |
| **P3:** sums fit in 18 bits | **Right, but not for the reason I gave.** I said positives and negatives would cancel out. It turns out the numbers are small enough to fit even if nothing cancels |

Before running anything I also wrote down some smaller guesses. Three didn't hold up:

- The per-row gap between A and B doesn't follow the output scale (the one above I can't explain).
- I thought weights that round to zero would have less error than the rest. They don't.
- I expected rows with the same max weight to differ by 2x or more. It was 1.85x to 2.10x, so only one case out of four made it.

The full plan with all the guesses, from before I ran it, is in commit `1140889`.

## Rerunning it

Two runs on the same computer give identical files. The plots might not match byte for byte on a different one. I made these on Windows with NumPy 2.4.3 and Matplotlib 3.10.8, which are newer than what's pinned. I haven't tried it in WSL or from a fresh clone yet.
