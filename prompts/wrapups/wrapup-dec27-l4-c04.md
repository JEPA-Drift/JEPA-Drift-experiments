# C04 frozen-view memory comparison wrap-up

## Context

This secondary comparison uses the fixed W101 width-eight views and accepted B02 geometry. It keeps C04's additional reference budget explicit, tests a zero-extra-row prefix control, and isolates matched widths, common availability and bounded accumulation. The primary B03 results and seal remain the historical reference.

## Validated Results

The effective Opus 5.6 score-adapter patch SHA-256 is `c7e4526deaf162519e0b3d70a056daf5727413a0001969f981de6ec3455b8928`. Recounting applied all 208 implementation and 280 test lines. Pyflakes and 126 focused tests passed. The two window score arms matched the pinned IA C04 functions bit for bit from tick 128 on all four actual frozen DEV views, with the first 64 prechange rows of distinct DEV trajectories serving as a fixture reference. The seven score arms took 0.066–0.067 seconds per four-base view on the pinned CPU environment.

The tests cover the original Page score, common clock initialization, matched widths, bounded suffixes and causal availability. The bounded arm and common-clock matched arm agree through tick 191. The bounded arm uses at most 64 contiguous increments, each fitted from the preceding 64 rows.

The effective Opus 5.6 reference-cache patch SHA-256 is `1ba8498261db0e942e2b649e5f0d83e844cfad744c523e6a02b115273443456c`. Both declared hunk counts are exact. Pyflakes and 129 focused tests passed. The real W101 manifest preflight checked the four DEV bases and both 512-base CAL conditions without opening monitor arrays. The reservoir reuses one DIAG draw per underlying base, encodes the two exact raw reflections and verifies stored array digests and raw replay. The CLI admits DEV and CAL only.

The W101 DEV and CAL reservoirs were encoded and replayed in 21.05 seconds. The true DEV reservoir exercised all seven arms on all four views in 0.066–0.067 seconds per four-base view, before the outcome runner was committed.

The effective Opus 5.6 outcome-runner patch SHA-256 is `ba455283e346d62475ee4a121290a5c5e2cea8fb4dd49bf05d5abd7dac1033c0`. It applies all 537 implementation and 401 test lines. Pyflakes and 127 focused tests passed. The locked grid has 27 cutoffs, 39 arm cells and 28 contrast definitions. The tests cover the strict first crossing, one CAL maximum per base, substantive seal and HOLD validation before role opening, risk links and paired arithmetic.

Production scientific CAL completed in 39.59 seconds. A separate sorted-rank replay with 16-base chunks reproduced all 36 arm/condition calculations and the 27 final cutoffs exactly. Every cutoff used 512 paired CAL bases and strict rank 25, for a rank level of 25/513. The 12 reference-access cutoffs bind on PRIVATE_SCALE_X2. The 15 matched-memory cutoffs use CLEAN only. The [CAL seal](../../results/dec27_l4_c04/SEAL.json) has content digest `2999be237a9ed4400bb32f886361107f59bbdda21439e5ef5c9b0e820c755cf9` and file SHA-256 `b3059bddedcf357b46756c80b950583fa315604be9a73f6ebf78a0995fd246c1`.

## Errors and Dead Ends

The first application used the declared hunk lengths, which omitted the final two added lines in each file. Recounting the original delivered patch restored the complete source and tests without changing their content.

The focused outcome suite reported 55 Pandas warnings for the repository's required `float_precision="round_trip"` setting.

## Current State

Scientific CAL is verified. Next is the HOLD reference cache and outcome stage, authorized by the published seal. ALT also requires the published HOLD aggregate.

## Vigilance Points

Independent references use 64 extra unshifted rows and share one draw per paired base and nuisance conditions. The prefix control uses existing observations and zero extra rows. Report attained risk with both clock and reference budget. Keep scientific final roles closed before each new CAL seal.

Reference-cache verification replays all raw rows and checks code digests. It relies on the encoder's checked frozen view identities for the raw-to-code mapping. Any final-stage caller must verify the published gate artifacts before calling the reserved HOLD or ALT writer.
