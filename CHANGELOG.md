# Changelog

What got done, newest first. The details are in each stage's page in [docs/design/](docs/design/).

## Unreleased

- **Docs:** rewrote the README, the guide and the stage pages to be a lot shorter.
- **Stage 6, error analysis:** 4-bit weight rounding is 84% to 94% of the error in both versions. My old explanation for the clipping was wrong and got replaced. `make results` works now.
- **Stage 5, placement:** about 284 MHz and 2.20 mm² after placement. Replaces the earlier 317 MHz number, which left out the memory paths.
- **Stage 5, synthesis:** 2.11 mm² in Nangate45, 84% of it SRAM. The weight memory is now 108 SRAM blocks, with no change in cycles.
- **Full run:** all 175 vectors match on both versions, about 1 h 50 min each. This had been waiting since Stage 3.
- **Stage 4, A vs. B:** both run on the same RTL with the same cycle count. B has the lower max error and barely clips. RMSE is a split.
- **Stage 3, control and memory:** the full layer runs and matches Python on two vectors, with an error flag for missing `clr`.
- **Stage 2, tile:** one multiply unit and a 4-row tile, both matching exactly.
- **Stage 1, spec and Python model:** always inside the error bound. P2 and P3 passed. P1 looked like a pass at first, but the comparison was unfair, and it failed once I fixed that.
- **Stage 0, setup:** the repo, the plan and the decision log.
