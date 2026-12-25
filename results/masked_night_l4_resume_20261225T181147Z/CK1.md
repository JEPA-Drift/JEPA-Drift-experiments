# CK1: epoch-40 encoders against the selected checkpoints

Post hoc diagnostic on the already screened synthetic world 0, with one fit per arm. [A2](A2.md) showed that the checkpoint rule, smallest raw PRE_DEV MSE, picks early epochs for JEPA-type fits. Here each JEPA and shuffled fit yields two encoders: `SELECTED`, the published rule, and `FINAL_EPOCH`, the state after the complete budget of 1,280 updates with no selection. The alternative was fixed before any downstream result of the epoch-40 encoders existed. The E0 predictor is used. Reconstruction's selected checkpoint is already epoch 40. Every encoder is screened on one set of R0 cohorts with `deff=1` paired contrasts.

Producer: [`masked_night_checkpoint_ablation.py`](../../experiments/masked_night_checkpoint_ablation.py). Tables: `CK1_HELDOUT_LINEAR.csv` (`39986f37a184c9e469b1e96dbd3e07a562d86c3e8a09d719562f7fe3ab95aca7`), `CK1_HELDOUT_NONLINEAR.csv` (`a08ea275a54212740f8e65f4e3289e500548d36b45ff81f509a9ac6b6533a867`), `CK1_PREDEV_LINEAR.csv` (`fa119c8e5f1c5da511a5533fcac77cb32a464efda379ccd1cb51a51f6d59e374`), `CK1_PREDEV_NONLINEAR.csv` (`9421bcb05e727249745a06644252786ed3e0c3df225dae196f0279fcf315a2f6`).

Integrity: in both cells the `SELECTED` and control fits reproduce the E0 state digests, all 504 `SELECTED` and control `ARM` rows equal the published R0 rows, and the epoch-40 PRE_DEV MSE and target variance equal E0's last-epoch values.

## Confirmation rule

Fixed before the run: a confirmation on an unused world only if the epoch-40 JEPA has lower capped loss than both the selected JEPA and the epoch-40 shuffled control, under private-scale covariance at KL 0.22314 and alpha 0.05, with a paired 95 % interval excluding zero, in both cells.

**Not met. No unused-world run.**

| Cell | Epoch-40 JEPA minus selected JEPA | Epoch-40 JEPA minus epoch-40 shuffled |
| --- | --- | --- |
| Linear | +27.36 [17.69, 37.03] | -17.69 [-27.47, -7.90] |
| Nonlinear | +32.55 [23.65, 41.44] | -16.67 [-25.04, -8.31] |

## PRE_DEV diagnostics

| Cell | Arm | Checkpoint | Epoch | Skill | Mean embedding variance | Effective rank of 8 |
| --- | --- | --- | --- | --- | --- | --- |
| Linear | JEPA | Selected | 4 | -0.254 | 0.0011 | 2.00 |
| Linear | JEPA | Final | 40 | +0.665 | 0.3176 | 4.00 |
| Linear | Shuffled JEPA | Selected | 5 | -0.122 | 0.0010 | 1.92 |
| Linear | Shuffled JEPA | Final | 40 | +0.032 | 0.1579 | 1.07 |
| Linear | Reconstruction | Selected | 40 | +0.583 | 0.2202 | 2.88 |
| Nonlinear | JEPA | Selected | 4 | -0.248 | 0.0010 | 2.02 |
| Nonlinear | JEPA | Final | 40 | +0.673 | 0.3664 | 4.08 |
| Nonlinear | Shuffled JEPA | Selected | 5 | -0.120 | 0.0009 | 1.99 |
| Nonlinear | Shuffled JEPA | Final | 40 | +0.031 | 0.1716 | 1.09 |
| Nonlinear | Reconstruction | Selected | 40 | +0.583 | 0.1121 | 2.69 |

## Operating points at alpha 0.05

`useful alarms of 64 | HOLD alarms of 256 | capped mean loss in ticks` (125 is the cap), observed Gaussian KL 0.22314, matched bank.

| Cell | Drift | JEPA selected | JEPA epoch 40 | Shuffled selected | Shuffled epoch 40 | Reconstruction | Frozen random |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Linear | Cov. clean | 0\|0\|125.0 | 15\|16\|108.4 | 0\|0\|125.0 | 0\|0\|125.0 | 6\|8\|119.5 | 0\|0\|125.0 |
| Linear | Cov. private | 45\|7\|76.9 | 18\|5\|104.3 | 47\|11\|72.0 | 2\|5\|122.0 | 14\|10\|113.2 | 4\|4\|120.1 |
| Linear | Mean clean | 0\|0\|125.0 | 14\|9\|107.4 | 0\|0\|125.0 | 1\|0\|123.9 | 14\|10\|109.2 | 0\|0\|125.0 |
| Linear | Mean private | 19\|19\|105.1 | 23\|7\|98.1 | 18\|18\|106.3 | 3\|10\|122.3 | 22\|9\|100.2 | 7\|16\|117.9 |
| Nonlinear | Cov. clean | 0\|0\|125.0 | 17\|18\|105.7 | 0\|0\|125.0 | 0\|0\|125.0 | 2\|4\|122.8 | 0\|0\|125.0 |
| Nonlinear | Cov. private | 47\|10\|74.4 | 16\|6\|106.9 | 49\|10\|69.1 | 1\|10\|123.6 | 17\|12\|109.2 | 3\|5\|121.8 |
| Nonlinear | Mean clean | 0\|0\|125.0 | 16\|6\|105.3 | 0\|0\|125.0 | 1\|2\|123.8 | 16\|7\|104.4 | 0\|0\|125.0 |
| Nonlinear | Mean private | 21\|20\|102.9 | 18\|2\|103.6 | 18\|21\|105.8 | 4\|9\|121.0 | 35\|14\|81.6 | 4\|10\|121.1 |

## Epoch 40 minus selected, capped loss

Ticks with the producer's paired 95 % interval. Positive means the epoch-40 encoder is slower.

| Drift | Arm | Lin. 0.05 | Lin. 0.025 | Lin. 0.01 | Nonlin. 0.05 | Nonlin. 0.025 | Nonlin. 0.01 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cov. clean | JEPA | -16.61 [-24.87, -8.35] | -9.69 [-16.08, -3.29] | -1.75 [-5.09, 1.59] | -19.31 [-28.38, -10.25] | -14.47 [-22.58, -6.35] | -7.94 [-14.21, -1.66] |
| Cov. private | JEPA | +27.36 [17.69, 37.03] | +26.30 [17.44, 35.15] | +27.78 [18.73, 36.83] | +32.55 [23.65, 41.44] | +33.94 [24.34, 43.54] | +20.50 [12.27, 28.73] |
| Cov. private | Shuffled JEPA | +50.00 [39.76, 60.24] | +45.17 [36.22, 54.13] | +35.70 [26.64, 44.77] | +54.47 [45.24, 63.69] | +46.03 [36.75, 55.31] | +33.45 [23.94, 42.96] |
| Mean clean | JEPA | -17.61 [-26.04, -9.18] | -8.95 [-14.88, -3.03] | -2.94 [-6.22, 0.35] | -19.67 [-28.34, -11.01] | -13.83 [-21.53, -6.12] | -3.89 [-7.62, -0.16] |
| Mean private | JEPA | -7.00 [-16.42, 2.42] | -3.58 [-12.66, 5.51] | -6.11 [-11.57, -0.65] | +0.77 [-9.11, 10.64] | -0.47 [-9.62, 8.68] | -4.67 [-9.55, 0.21] |
| Mean private | Shuffled JEPA | +16.06 [7.64, 24.48] | +11.09 [3.49, 18.70] | +0.97 [-0.93, 2.87] | +15.17 [6.04, 24.30] | +15.03 [6.73, 23.33] | +0.98 [-0.94, 2.91] |

## JEPA minus shuffled JEPA at each checkpoint

Positive means JEPA is slower than its shuffled control.

| Drift | Checkpoint | Lin. 0.05 | Lin. 0.025 | Lin. 0.01 | Nonlin. 0.05 | Nonlin. 0.025 | Nonlin. 0.01 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cov. clean | Final | -16.61 [-24.87, -8.35] | -9.69 [-16.08, -3.29] | -1.75 [-5.09, 1.59] | -19.31 [-28.38, -10.25] | -14.47 [-22.58, -6.35] | -7.94 [-14.21, -1.66] |
| Cov. private | Selected | +4.95 [2.28, 7.62] | +7.45 [3.08, 11.82] | +4.16 [0.61, 7.70] | +5.25 [2.32, 8.18] | -0.06 [-0.47, 0.34] | +6.45 [1.99, 10.91] |
| Cov. private | Final | -17.69 [-27.47, -7.90] | -11.42 [-18.74, -4.10] | -3.77 [-9.65, 2.12] | -16.67 [-25.04, -8.31] | -12.16 [-19.85, -4.46] | -6.50 [-12.19, -0.81] |
| Mean clean | Final | -16.55 [-25.36, -7.73] | -7.91 [-14.27, -1.54] | -2.94 [-6.22, 0.35] | -18.47 [-27.61, -9.33] | -12.66 [-20.82, -4.49] | -3.89 [-7.62, -0.16] |
| Mean private | Selected | -1.22 [-3.16, 0.73] | -0.09 [-0.26, 0.07] | -0.02 [-0.05, 0.01] | -2.95 [-5.95, 0.05] | +0.98 [-0.88, 2.85] | -0.03 [-0.09, 0.03] |
| Mean private | Final | -24.28 [-34.17, -14.40] | -14.77 [-22.88, -6.65] | -7.09 [-12.12, -2.07] | -17.36 [-27.20, -7.52] | -14.52 [-23.00, -6.04] | -5.69 [-10.06, -1.31] |

## JEPA minus reconstruction at each checkpoint

Positive means JEPA is slower than reconstruction.

| Drift | Checkpoint | Lin. 0.05 | Lin. 0.025 | Lin. 0.01 | Nonlin. 0.05 | Nonlin. 0.025 | Nonlin. 0.01 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cov. clean | Selected | +5.45 [0.91, 10.00] | +4.62 [0.32, 8.93] | +3.84 [-0.23, 7.92] | +2.19 [-1.00, 5.37] | +1.47 [-1.41, 4.35] | +0.00 [nan, nan] |
| Cov. clean | Final | -11.16 [-20.86, -1.45] | -5.06 [-13.12, 2.99] | +2.09 [-3.25, 7.44] | -17.12 [-26.81, -7.44] | -13.00 [-21.76, -4.24] | -7.94 [-14.21, -1.66] |
| Cov. private | Selected | -36.27 [-47.07, -25.47] | -31.12 [-41.76, -20.49] | -28.59 [-38.86, -18.33] | -34.80 [-44.75, -24.85] | -38.42 [-47.90, -28.95] | -27.00 [-36.28, -17.72] |
| Cov. private | Final | -8.91 [-19.61, 1.80] | -4.83 [-14.09, 4.43] | -0.81 [-6.30, 4.68] | -2.25 [-12.14, 7.64] | -4.48 [-13.81, 4.84] | -6.50 [-12.19, -0.81] |
| Mean clean | Selected | +15.77 [8.20, 23.33] | +6.77 [1.44, 12.09] | +3.08 [-0.38, 6.53] | +20.61 [11.60, 29.62] | +14.81 [7.04, 22.59] | +4.22 [0.17, 8.27] |
| Mean clean | Final | -1.84 [-7.89, 4.20] | -2.19 [-8.24, 3.86] | +0.14 [-2.47, 2.75] | +0.94 [-5.80, 7.67] | +0.98 [-6.65, 8.62] | +0.33 [-2.29, 2.95] |
| Mean private | Selected | +4.86 [-4.35, 14.07] | +1.22 [-6.06, 8.50] | +10.67 [4.45, 16.89] | +21.27 [11.35, 31.18] | +20.38 [11.25, 29.50] | +17.23 [9.35, 25.12] |
| Mean private | Final | -2.14 [-12.01, 7.73] | -2.36 [-9.66, 4.95] | +4.56 [-2.03, 11.16] | +22.03 [13.04, 31.02] | +19.91 [11.38, 28.44] | +12.56 [5.73, 19.40] |

## Reading

- The selected checkpoint did not handicap JEPA under private-scale covariance. The epoch-40 encoder is slower there by 20 to 34 ticks at all three levels in both cells, although its PRE_DEV skill is 0.67 against -0.25.
- On clean strata the epoch-40 encoder is faster at 0.05 by 17 to 20 ticks, where the selected one was at the cap; its HOLD alarms rise from 0 to between 6 and 18 of 256.
- The advantage of EMA-JEPA over reconstruction under private-scale covariance, reported by the earlier screens, belongs to the early checkpoint. At epoch 40 the two are not distinguished at 0.05 in either cell. The shuffled control matches or beats the early checkpoint, so that advantage is not evidence of learned cross-column prediction.
- At epoch 40 JEPA is faster than its shuffled control under all four drifts at 0.05 in both cells, by 17 to 24 ticks. Under private scale it has more useful alarms with no more HOLD alarms than that control; the control itself loses 50 and 54 ticks on covariance between epoch 5 and epoch 40.
- The early checkpoint is not equivalent to a random encoder: on private-scale covariance frozen random raises 4 and 3 useful alarms of 64 against 45 and 47.
- PRE_DEV latent skill does not order these encoders by monitoring performance.

## Limits

One synthetic world, already screened, and one fit per arm. The diagnostic is post hoc and compares one alternative rule; intermediate epochs were not screened. It does not choose a checkpoint rule, and no rule may be chosen from HOLD or ALT. Intervals are conditional on the fitted encoders and CAL boundaries and are not adjusted for the number of rows. Arms are compared at equal nominal level with different attained HOLD counts, in particular on clean strata. KL 0.05 targets stay in the tables.
