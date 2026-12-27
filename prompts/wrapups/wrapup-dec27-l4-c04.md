# C04 frozen-view memory comparison wrap-up

## Context

This secondary comparison uses the fixed W101 width-eight views and accepted B02 geometry. It keeps C04's additional reference budget explicit, tests a zero-extra-row prefix control, and isolates matched widths, common availability and bounded accumulation. The primary B03 results and seal remain the historical reference.

## Validated Results

The effective Opus 5.6 score-adapter patch SHA-256 is `c7e4526deaf162519e0b3d70a056daf5727413a0001969f981de6ec3455b8928`. Recounting applied all 208 implementation and 280 test lines. Pyflakes and 126 focused tests passed. The two window score arms matched the pinned IA C04 functions bit for bit from tick 128 on all four actual frozen DEV views, with the first 64 prechange rows of distinct DEV trajectories serving as a fixture reference. The seven score arms took 0.066–0.067 seconds per four-base view on the pinned CPU environment.

The tests cover the original Page score, common clock initialization, matched widths, bounded suffixes and causal availability. The bounded arm and common-clock matched arm agree through tick 191. The bounded arm uses at most 64 contiguous increments, each fitted from the preceding 64 rows.

## Errors and Dead Ends

The first application used the declared hunk lengths, which omitted the final two added lines in each file. Recounting the original delivered patch restored the complete source and tests without changing their content.

## Current State

The source and DEV trial are qualified. The independent W101 reservoir cache and the separate scientific CAL and outcome stages remain pending.

## Vigilance Points

Independent references use 64 extra unshifted rows and share one draw per paired base and nuisance conditions. The prefix control uses existing observations and zero extra rows. Report attained risk with both clock and reference budget. Keep scientific final roles closed before each new CAL seal.
