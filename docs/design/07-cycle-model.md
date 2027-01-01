# Stage 7: Cycle model (optional)

**Not started.** If I run out of time, this is the first thing to drop.

The whole project is built on the idea that reading weights is the slow part, but right now my simulation has a perfect one-cycle memory, so it can't show that. This stage is a small formula to fill the gap:

`cycles ≈ loading weights + computing + scaling + overhead`

Each piece should come from the RTL, not from fitting it to the measurements.

## To do

- [ ] Write the model
- [ ] Compare it with the measured cycles for A and B
- [ ] Check it on a tile size I didn't build it around
- [ ] Explain any gap

The risk is making it too detailed, so those four terms and that's it.
