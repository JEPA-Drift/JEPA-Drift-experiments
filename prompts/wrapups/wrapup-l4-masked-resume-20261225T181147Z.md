# L4 masked-feature continuation checkpoint

## Context

Continuation of campaign `l4-masked-night-20261225T023500Z` under a new researcher authorization of 25 December 2026, on branch `explore/jepa-masked-resume-20261225T181147Z-l4` from `c9fcc279711c5d5f3cea584cc7f68fc2fad4a134`. Admission ends at 21:40 UTC and the hard stop is 22:00 UTC. The original campaign clock is not extended. Orchestration is Claude Code `claude-sonnet-5-6`; all source is authored by `claude-opus-5-6`.

## Validated Results

- The A1 mask-geometry delivery, admitted in the previous campaign at 10:18:08 UTC and recovered after its deadline, is integrated unchanged as `experiments/masked_night_mask_ablation.py` and `tests/test_masked_night_mask_ablation.py`. Patch SHA-256 `a4cca68f641701205f5b1aaa4a8d8886dff88cbf9d63b03aa2b6d1f78085acb5`. Its eight focused tests passed on CPU and Pyflakes passed.
- The common-dimension readout of published R0 and I0 aggregates is in `results/masked_night_l4_resume_20261225T181147Z/COMMON_DIMENSION.md`; its 112 quoted values match the source tables. Under private scale the shuffled control matches or exceeds EMA-JEPA (JEPA minus shuffled capped loss +4.95 and +5.25 ticks), a negative result for attributing the advantage over reconstruction to predictive structure.
- The A1 runner from effective `claude-opus-5-6` (patch SHA-256 `39553d14d1632f261a4be5a221e5a608b640399dd3453f8e14e6ce2336543573`) is applied unchanged: shuffled arm, command line, private checkpoints and a held-out R0 screen of both mask modes. The only change to an existing module is an optional `pairs` argument of the R0 contrast builder, default behaviour unchanged. 349 masked-night tests and Pyflakes passed; a CUDA smoke on the smoke world completed all arms.
- GPU job `a1-gpu` ran both cells from 18:53:32 to 19:01:04 UTC with return code 0. Whole-group fits reproduce the E0 state digests and whole-group and mask-free rows equal the published R0 rows. 172 values quoted in `A1.md` match the tables. Negative: observed-group masks give JEPA no advantage over random columns, the shuffled control moves as much, and no JEPA or shuffled fit has positive PRE_DEV skill.
- The A2 predictor ablation from effective `claude-opus-5-6` (patch SHA-256 `2ee5d39cd8788a2f48758361697948578eceb0069b4d9f1ec01b55f5bcbfe9e6`) is applied unchanged: one fixed, untrained diagonal attention bias of 10 in the JEPA and shuffled predictors, reconstruction and mask-free controls unchanged. It adapts Costa et al. 2026, arXiv:2610.02344, and does not reproduce it. Changes to existing modules are two optional parameters with unchanged default behaviour. 363 masked-night tests and Pyflakes passed. In the CUDA smoke (8 updates) both biased fits are `NO_VIABLE_CHECKPOINT`; this is not a result, and the variance floor is not relaxed for the full run.
- GPU job `a2-gpu` ran both cells from 19:22:44 to 19:29:20 UTC with return code 0. `BASE` and control fits reproduce the E0 digests and their `ARM` rows equal the published R0 rows; 420 values quoted in `A2.md` match the tables. All biased fits are viable. No consistent gain: under private-scale covariance the bias speeds JEPA in the linear cell at 0.05 and slows it in the nonlinear cell, and it slows the shuffled control in both.
- Checkpoint selection by raw PRE_DEV MSE picks early epochs for JEPA-type fits, because their target variance changes between epochs. In E0, JEPA skill is -0.25 at the selected epoch 4 and +0.67 at epoch 40, against +0.03 for the shuffled control. Every downstream JEPA and shuffled number so far uses the early checkpoints.
- The CK1 runner from effective `claude-opus-5-6` (patch SHA-256 `dc8a4da6928c399da15745579df817256e3325c2562ba7fd03eaad9555ac4ed6`) is applied unchanged: one `on_final` hook with no effect by default, and `SELECTED` and `FINAL_EPOCH` encoders taken from one fit. 375 masked-night tests, Pyflakes and a CUDA smoke passed. CK1 is post hoc and was declared before any downstream result of the epoch-40 encoders. An unused-world confirmation runs only if the epoch-40 JEPA has lower capped loss than both the selected JEPA and the epoch-40 shuffled control under private-scale covariance (KL 0.22314, alpha 0.05, paired interval excluding zero) in both cells.
- GPU job `ck1-gpu` ran both cells from 20:04:20 to 20:08:51 UTC with return code 0. `SELECTED` and control fits reproduce E0 and R0; epoch-40 PRE_DEV values equal E0's last-epoch values; 212 cells of `CK1.md` match the tables. The confirmation rule is not met: the epoch-40 JEPA is slower than the selected one under private-scale covariance (+27.4 and +32.6 ticks), so no unused world was run. At epoch 40 JEPA is faster than its shuffled control under all four drifts and not distinguished from reconstruction under private-scale covariance. The earlier private-scale advantage over reconstruction belongs to the early checkpoint, which the shuffled control matches.
- `REPORT.md` of this continuation is the evidence matrix that qualifies the earlier campaign's JEPA rows; its 48 operating points match the CK1 tables.

## Errors and Dead Ends

The recovered delivery had no command-line runner or export and omitted the shuffled arm; the second delivery adds them. A held-out failure would leave checkpoints without the top-level manifest, so a rerun needs new paths.

## Current State

The Claude owner transport was qualified at 18:40:26 UTC by an adapter-delivered turn and durable ACK. A1 and A2 are complete and published with their reports.

Closed on 2026-12-26 at 00:23:02 UTC (`CLOSED_PARTIAL`), after the 22:00 UTC hard stop had run on 25 December. The CK2 mission was refused by the five-hour limit at 20:13:21 UTC and delivered no diff. Transport defect: a quota reset later than the deadline left pending events with no scheduled retry.

## Vigilance Points

The mask comparison selects each neural fit on PRE_DEV masks of its own mode, so selected reconstruction errors do not compare modes. World 0 is the screened source world and is exploratory. The ridge control keeps an 8-target, 56-context split, unlike the neural 20/44 split.

## Recommendations

Report every JEPA downstream number with its checkpoint epoch. A checkpoint rule that is comparable across epochs has to be fixed on PRE_DEV alone and tested on an unused world before any headline; no rule may be chosen from HOLD or ALT. Confirm any positive effect on an unused world. No mask selection from HOLD or ALT.
