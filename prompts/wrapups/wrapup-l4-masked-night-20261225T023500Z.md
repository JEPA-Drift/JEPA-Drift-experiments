# L4 masked-feature campaign checkpoint

## Context

The campaign began at 2026-12-25 02:35:13 UTC on exploratory branch `explore/jepa-masked-night-20261225T023500Z-l4` from `d5bc30b7265a4ced3006bf90919df71f53bd56ea`. It compares compact masked-feature JEPA with matched reconstruction, shuffled, random, and linear controls on generated MTAB rows. This checkpoint adds the sequential location and covariance screen on the paired E0 representations.

## Validated Results

- D0 constructs PRETRAIN and independent evaluation roles with six eight-column observed groups and sixteen private coordinates. C0 provides raw, PCA, and masked ridge references. M0 fits normalization on PRETRAIN and initializes Torch column tokens from a local generator. J0 encodes whole rows in its stop-gradient teacher, selects targets after encoding, and updates the teacher by EMA after the optimizer step in J1.
- J1 and the matched A0 reconstruction trainer passed actual CUDA train, scoring, restore, and extraction tests. The E0 runner passed six targeted tests and is the producer of the aggregate. The separate smoke world passed all fourteen arm-role rows.
- The linear primary E0 cell ran on the NVIDIA L4. All fourteen rows and all seven arms have status `COMPLETE`. JEPA, reconstruction, and shuffled JEPA each used 1,280 updates, with PRE_DEV checkpoints from epochs 4, 40, and 5 respectively. Their NORM ranks are 8 at latent width 8. The aggregate SHA-256 is `705a0b4e7a3e6eea992c64efa0060d439e7b67eb66994ad1977b2911190e0683`; the recipe SHA-256 is `a703b892cc944c877d37d7c8b4c17d2eff79ce626d1e4f2575ae384b4f710f18`. [Linear aggregate](../../results/masked_night_l4_20261225T023500Z/E0_LINEAR.csv) · [E0 runner](../../experiments/masked_night_run.py)
- The paired nonlinear E0 cell has fourteen `COMPLETE` rows. All three trained arms spent the same 1,280-update budget, selected the same epoch numbers as in the paired linear cell, and reached NORM rank 8 at latent width 8. The recipe hash matches the linear cell. The nonlinear aggregate SHA-256 is `c75b9d03010599e0e7fc0b608e4dfcbc5bae77ab3dcac3f2d1db4a23bca0308e`. Both private checkpoint manifests were verified. [Nonlinear aggregate](../../results/masked_night_l4_20261225T023500Z/E0_NONLINEAR.csv)
- R0 produced 1,440 `COMPLETE` rows per cell on L4 (504 `ARM`, 936 `CONTRAST`). The shared setup SHA-256 is `4815fc901144fe8e835c8f46fffbfeb78625171384d787f321c1e1a351641deb`. The fixed budgets were NORM 4,096 rows at replicate 1, CAL 128 paths, HOLD 256 paths and ALT 64 paths per target and stratum. The composite boundary uses the stricter of the two stratum boundaries. Linear CSV SHA-256 is `6181cc8caab765298d63a3df8bee55e0aefec667b15d7c3f4718f85a6f22ea09`. Nonlinear CSV SHA-256 is `348e1ebdc2811339c810653cd206059113cb5931947df06e96fd53bbb7ffc02c`. [Runner](../../experiments/masked_night_monitor_run.py) · [Linear aggregate](../../results/masked_night_l4_20261225T023500Z/R0_LINEAR.csv) · [Nonlinear aggregate](../../results/masked_night_l4_20261225T023500Z/R0_NONLINEAR.csv)
- For the higher-strength covariance target (observed Gaussian KL 0.22314, `SECOND_MOMENT_BANK`, nominal alpha 0.05), clean linear JEPA and RAW had 0/256 HOLD alarms each and 0/64 and 4/64 useful ALT alarms, respectively. Their paired capped-loss difference (JEPA minus RAW) was +4.58 ticks, with conditional Wald 95% interval [-0.13, 9.28]. The clean nonlinear cell also had 0/256 HOLD alarms for each arm, 0/64 versus 5/64 useful ALT alarms, and a paired difference of +5.88 [0.61, 11.14].
- Under `PRIVATE_SCALE_X2` for that same target and monitor, linear JEPA and RAW had 7/256 and 6/256 HOLD alarms, and 45/64 and 40/64 useful ALT alarms. The paired capped-loss difference was -14.55 [-22.97, -6.12]. Nonlinear JEPA and RAW had 10/256 and 8/256 HOLD alarms, and 47/64 and 45/64 useful ALT alarms. Their difference was -7.80 [-15.86, 0.26]. All four intervals use 64 paired paths and design effect 1 within each cell and stratum.
- Y0 provides Bernoulli targets at DESIGN KL 0.005 and 0.02 with exactly matched null and alternative X. Y1 provides logistic and width-32 nonlinear heads over nested 512, 2,048 and 8,192 row training budgets with shared development data.

## Errors and Dead Ends

Claude's first CUDA repair admission hit its five-hour limit. The durable 05:01 UTC wake resumed the owner and the exact model accepted the same repair at 05:03:43 UTC. The bounded CPU feasibility run completed in the interval. R0 required a causal invalid-suffix correction and explicit withholding of unresolved mean delay before the primary run. The available runtime has no importable tree package for Y1. BAF remains blocked because there is no qualified FIT-only source. The aggregate BAF Parquet was left unopened.

## Current State

The two E0 cells were published through `ecdf68a650f6383e7434f30a2fdd4cd4c7a82163`. Both R0 primary runs completed and their CSVs were checked for CAL ranks, HOLD counts, ALT partitions and paired endpoints. The Y2 conditional-monitor delivery is pending review. Every integrated source and test delivery used effective `claude-opus-5-6`. Runtime is Python 3.12.9, Torch 2.6.0+cu124, NumPy 2.4.4, pandas 3.1.2, and SciPy 1.17.1. The 07:51 UTC continuation wake, 10:20:13 UTC admission cutoff, and 10:35:13 UTC independent stop are registered.

## Vigilance Points

The two primary cells share source draws under an invertible coordinate transform. The R0 intervals are conditional on fitted representations and CAL boundaries. The quoted contrasts share nominal calibration levels and have the attained HOLD counts shown above. Unequal observed HOLD counts limit the comparison, and the paired cells do not supply independent replication. Checkpoints remain private and the published CSVs contain aggregate rows.

## Recommendations

Use the frozen representations and independent roles for the conditional screen. Keep fixed shared probabilities and jointly fitted predictors explicit in the results, alongside the privileged oracle and X-only controls.
