# L4 readout factorial checkpoint

2026-12-26 05:10 UTC

## Context

L04 examined the MEAN and TOKEN_PCA readouts on the same fitted encoder in both cells of the world 101/init 0 pilot. It follows the [L03 checkpoint](wrapup-dec26-l4-pilot.md) at `ba978f19aca5f19ff4e0034ecab94f0d212aad12`. The L01 primary protocol, historical CK1 disposition and ownership boundaries remain in force.

## Validated Results

- Claude Code Opus 5.6 authored the L04 runner extension and focused tests. Five L03 regression tests and five L04 tests passed, with Pyflakes and Git whitespace checks.
- [L04 report](../../results/dec26_l4_factorial/REPORT.md) records the eight contrasts, two paired 2,051-row outputs, matching L03 encoder digests and attained risks. SHA-256 values are `15af4e3e67537ac48ef8a7aec28048ce0890805dc174a1babddaaaf06db8223f` for linear and `86235557a44ab05e37660a082a88cb02cfa459ab12402fdbaa0be4acac44a713` for nonlinear.
- Within JEPA, TOKEN_PCA reduced loss in 14 of 16 linear and 16 of 16 nonlinear scenarios at nominal alpha 0.05. The risk levels differ across readouts in some settings. The frozen controls establish the limits of an encoder-independent readout claim.

## Errors and Dead Ends

The pilot retained only L03 aggregate states and digests, so L04 made one fixed-budget fit per encoder and cell, then used two readouts of that state. It reproduced the four same-cell L03 state digests. Source and held-out roles, validation and callback receipts completed normally.

## Current State

L04 is complete on the exploratory branch and L05 is next. Python 3.12.9, Torch 2.6.0+cu124, NumPy 2.4.4 and NVIDIA L4 ran the factorial. Use the existing L03 default runner for the fixed primary core and keep L04 mechanistic results separate. The scientific admission cutoff is 2026-12-27 10:40 UTC. Independent stop is 11:00 UTC and administrative recovery ends at 12:00 UTC.

## Vigilance Points

One world and one initialization support these paired readout diagnostics. Preserve the two transformed cells, the all-alpha points, and the attained risks. Callback scheduling depends on the private tmux server surviving.

## Recommendations

Give each independent world equal weight after summarizing its initializations. Preserve per-cell scenarios and both prespecified objective comparisons. Publish the primary core before reserve variants.
