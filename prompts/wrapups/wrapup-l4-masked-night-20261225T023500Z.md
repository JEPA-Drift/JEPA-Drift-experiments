# L4 masked-feature campaign checkpoint

## Context

The campaign began at 2026-12-25 02:35:13 UTC on exploratory branch `explore/jepa-masked-night-20261225T023500Z-l4` from `d5bc30b7265a4ced3006bf90919df71f53bd56ea`. It compares compact masked-feature JEPA with matched reconstruction, shuffled, random, and linear controls on generated MTAB rows. Sequential detection and conditional drift are subsequent measurements.

## Validated Results

- D0 constructs PRETRAIN and independent evaluation roles with six eight-column observed groups and sixteen private coordinates. C0 provides raw, PCA, and masked ridge references. M0 fits normalization on PRETRAIN and initializes Torch column tokens from a local generator. J0 encodes whole rows in its stop-gradient teacher, selects targets after encoding, and updates the teacher by EMA after the optimizer step in J1.
- J1 and the matched A0 reconstruction trainer passed actual CUDA train, scoring, restore, and extraction tests. The E0 runner passed six targeted tests and is the producer of the aggregate. The separate smoke world passed all fourteen arm-role rows.
- The linear primary E0 cell ran on the NVIDIA L4. All fourteen rows and all seven arms have status `COMPLETE`. JEPA, reconstruction, and shuffled JEPA each used 1,280 updates, with PRE_DEV checkpoints from epochs 4, 40, and 5 respectively. Their NORM ranks are 8 at latent width 8. The aggregate SHA-256 is `705a0b4e7a3e6eea992c64efa0060d439e7b67eb66994ad1977b2911190e0683`; the recipe SHA-256 is `a703b892cc944c877d37d7c8b4c17d2eff79ce626d1e4f2575ae384b4f710f18`. [Linear aggregate](../../results/masked_night_l4_20261225T023500Z/E0_LINEAR.csv) · [E0 runner](../../experiments/masked_night_run.py)
- The paired nonlinear E0 cell has fourteen `COMPLETE` rows. All three trained arms spent the same 1,280-update budget, selected the same epoch numbers as in the paired linear cell, and reached NORM rank 8 at latent width 8. The recipe hash matches the linear cell. The nonlinear aggregate SHA-256 is `c75b9d03010599e0e7fc0b608e4dfcbc5bae77ab3dcac3f2d1db4a23bca0308e`. Both private checkpoint manifests were verified. [Nonlinear aggregate](../../results/masked_night_l4_20261225T023500Z/E0_NONLINEAR.csv)

## Errors and Dead Ends

Claude's first CUDA repair admission hit its five-hour limit. The durable 05:01 UTC wake resumed the owner and the exact model accepted the same repair at 05:03:43 UTC. The bounded CPU feasibility run completed in the interval. BAF remains blocked because there is no qualified FIT-only source. The aggregate BAF Parquet was left unopened.

## Current State

The nonlinear E0 cell ran from 05:27:10 through 05:28:36 UTC with the same immutable code and recipe as the linear cell. The linear checkpoint was published as `89c7fcb39c286aed98371f20dd6499e2efc94025`. R0 passed its initial isolated suite. Review identified that a late invalid observation could erase earlier valid scores, so the kernel awaits a causal prefix correction. Independent Y0 work is active. Every integrated source and test delivery used effective `claude-opus-5-6`. Runtime is Python 3.12.9, Torch 2.6.0+cu124, NumPy 2.4.4, pandas 3.1.2, and SciPy 1.17.1. The 07:51 UTC continuation wake, 10:20:13 UTC admission cutoff, and 10:35:13 UTC independent stop are registered.

## Vigilance Points

The two primary cells share source draws under an invertible coordinate transform. They are paired, and the reported ranks and objective losses are representation diagnostics. The monitored clocks, CAL thresholds, HOLD risks, and ALT outcomes will be measured by the subsequent monitor runner. Checkpoints remain private and the published CSV contains aggregate rows.

## Recommendations

Carry the same frozen representations and independent roles into the first R0 screens. Report attained HOLD risks beside useful recall and capped loss for each target and nuisance stratum.
