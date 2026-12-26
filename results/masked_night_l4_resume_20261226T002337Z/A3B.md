# A3, second half: predictor-token views

Post hoc diagnostic on the already screened synthetic world 0, declared after [A3](A3.md) and [S1](S1.md). [A3](A3.md) read encoder latents only; its brief also asked for predictor-token views. Their form was fixed before any of their results: two views, no other variant. It is not a confirmation. Nothing is trained; the frozen [CK1](../masked_night_l4_resume_20261225T181147Z/CK1.md) models are used.

Producer: [`masked_night_predictor_view.py`](../../experiments/masked_night_predictor_view.py). Tables: `A3B_LINEAR.csv` (`27c281c48d04363c128ca42d75f4aae3132508f90186acaa6a2f7086ac63ada0`), `A3B_NONLINEAR.csv` (`f235f04a0ad9d0ad4ced819028d088491b2a56f43d5a88605e50f713316ce393`), `A3B_HELDOUT_LINEAR.csv` (`49d3afb49e40e8a88f19061d0de0248352487f8ca5e1d0d7eddce3c7c2bee3eb`), `A3B_HELDOUT_NONLINEAR.csv` (`9b3d1b55dc624f1b18604a1d3fa9d20154e9d3cb3d42264a0a8d106db091ce69`).

## Views and arms

- Four fixed masks with the training geometry (two whole views and four private columns as targets) together target every column. Each column is read under the first mask that targets it.
- `PREDICTOR`: the predictor output of every column, 8 values each. `RESIDUAL`: that output minus the training target (EMA teacher latent for the JEPA arms, normalized value after the value head for reconstruction).
- Each view is reduced to 8 principal components fitted on unlabelled PRETRAIN rows, the rule of `TOKEN_PCA`.
- Controls: shuffled-target JEPA; an untrained JEPA whose encoder equals the frozen random one; reconstruction; the masked ridge, whose forecast and forecast error cover the 48 grouped columns.

Integrity: in both cells the `MEAN` and `TOKEN_PCA` rows equal A3 textually (12 information rows and 864 held-out `ARM` rows), `setup_sha256` aside.

## Retained share of the local score of the conditional drift

A constant feature scores 0.111 (linear) and 0.107 (nonlinear). No standard error is available.

| Arm | Linear, `TOKEN_PCA` | Linear, `PREDICTOR` | Linear, `RESIDUAL` | Nonlinear, `TOKEN_PCA` | Nonlinear, `PREDICTOR` | Nonlinear, `RESIDUAL` |
| --- | --- | --- | --- | --- | --- | --- |
| JEPA, epoch 4 | 0.591 | 0.248 | 0.599 | 0.563 | 0.235 | 0.568 |
| JEPA, epoch 40 | 0.623 | 0.619 | 0.152 | 0.593 | 0.589 | 0.143 |
| Shuffled, epoch 5 | 0.591 | 0.257 | 0.598 | 0.562 | 0.243 | 0.568 |
| Shuffled, epoch 40 | 0.598 | 0.147 | 0.606 | 0.570 | 0.133 | 0.582 |
| Reconstruction | 0.623 | 0.596 | 0.107 | 0.590 | 0.575 | 0.103 |
| Untrained | 0.596 | 0.297 | 0.599 | 0.566 | 0.290 | 0.569 |
| Masked ridge | none | 0.593 | 0.106 | none | 0.577 | 0.102 |

## Detection with `PREDICTOR` at alpha 0.05

`useful alarms of 64 | HOLD alarms of 256 | capped mean loss in ticks` (125 is the cap), observed Gaussian KL 0.22314, matched bank. The last two rows of each table are the A3 encoder readouts.

Linear cell:

| Arm | View | Cov. clean | Cov. private | Mean clean | Mean private |
| --- | --- | --- | --- | --- | --- |
| JEPA, epoch 4 | `PREDICTOR` | 0\|0\|125.0 | 42\|8\|81.2 | 0\|0\|125.0 | 20\|7\|103.9 |
| JEPA, epoch 40 | `PREDICTOR` | 37\|6\|87.5 | 44\|9\|82.5 | 16\|4\|104.9 | 32\|5\|86.6 |
| Shuffled, epoch 5 | `PREDICTOR` | 0\|0\|125.0 | 27\|5\|95.3 | 0\|0\|125.0 | 14\|4\|110.0 |
| Shuffled, epoch 40 | `PREDICTOR` | 0\|0\|125.0 | 1\|8\|123.3 | 0\|0\|125.0 | 11\|16\|114.0 |
| Reconstruction | `PREDICTOR` | 11\|1\|114.2 | 42\|11\|81.5 | 6\|0\|117.0 | 41\|16\|75.9 |
| Untrained | `PREDICTOR` | 0\|0\|125.0 | 42\|25\|82.1 | 0\|0\|125.0 | 28\|18\|96.6 |
| Masked ridge | `PREDICTOR` | 19\|0\|110.8 | 28\|11\|100.2 | 6\|4\|117.6 | 6\|6\|117.6 |
| JEPA, epoch 40 | `TOKEN_PCA` (A3) | 38\|15\|83.0 | 16\|3\|108.4 | 28\|22\|89.6 | 22\|8\|96.3 |
| Reconstruction | `TOKEN_PCA` (A3) | 55\|9\|57.8 | 58\|12\|55.1 | 21\|4\|99.2 | 44\|8\|70.2 |

Nonlinear cell:

| Arm | View | Cov. clean | Cov. private | Mean clean | Mean private |
| --- | --- | --- | --- | --- | --- |
| JEPA, epoch 4 | `PREDICTOR` | 0\|0\|125.0 | 36\|5\|88.7 | 0\|0\|125.0 | 21\|10\|102.5 |
| JEPA, epoch 40 | `PREDICTOR` | 44\|13\|77.9 | 48\|17\|74.0 | 27\|10\|91.4 | 35\|15\|80.2 |
| Shuffled, epoch 5 | `PREDICTOR` | 0\|0\|125.0 | 22\|5\|103.0 | 0\|0\|125.0 | 17\|6\|106.8 |
| Shuffled, epoch 40 | `PREDICTOR` | 0\|0\|125.0 | 1\|11\|123.3 | 0\|0\|125.0 | 7\|15\|118.2 |
| Reconstruction | `PREDICTOR` | 18\|1\|107.4 | 48\|7\|72.1 | 11\|2\|112.0 | 47\|15\|65.6 |
| Untrained | `PREDICTOR` | 0\|0\|125.0 | 37\|25\|87.8 | 0\|0\|125.0 | 30\|23\|94.6 |
| Masked ridge | `PREDICTOR` | 20\|6\|106.1 | 33\|15\|99.3 | 7\|5\|116.8 | 6\|5\|117.8 |
| JEPA, epoch 40 | `TOKEN_PCA` (A3) | 42\|18\|77.8 | 21\|6\|102.2 | 28\|25\|87.8 | 22\|8\|96.8 |
| Reconstruction | `TOKEN_PCA` (A3) | 24\|0\|103.3 | 46\|7\|74.9 | 3\|0\|120.9 | 28\|18\|93.6 |

## Paired capped-loss differences at alpha 0.05

Ticks with the producer's paired 95 % interval. Negative means the first term is faster.

Epoch-40 JEPA minus a reference, both under `PREDICTOR`:

| Cell | Reference | Cov. clean | Cov. private | Mean clean | Mean private |
| --- | --- | --- | --- | --- | --- |
| Linear | Masked ridge | -23.2 [-33.4, -13.1] | -17.8 [-28.1, -7.5] | -12.7 [-20.6, -4.7] | -31.0 [-41.0, -21.1] |
| Linear | Untrained | -37.5 [-47.5, -27.4] | +0.4 [-11.0, 11.7] | -20.1 [-29.0, -11.3] | -10.1 [-20.7, 0.6] |
| Linear | Shuffled, epoch 40 | -37.5 [-47.5, -27.4] | -40.9 [-51.4, -30.3] | -20.1 [-29.0, -11.3] | -27.4 [-37.3, -17.6] |
| Linear | Reconstruction | -26.7 [-35.9, -17.5] | +1.0 [-9.8, 11.7] | -12.1 [-19.7, -4.5] | +10.7 [2.7, 18.8] |
| Nonlinear | Masked ridge | -28.2 [-37.8, -18.7] | -25.3 [-34.9, -15.7] | -25.3 [-35.0, -15.6] | -37.5 [-47.8, -27.3] |
| Nonlinear | Untrained | -47.1 [-57.0, -37.2] | -13.7 [-25.7, -1.7] | -33.6 [-43.8, -23.3] | -14.4 [-25.2, -3.6] |
| Nonlinear | Shuffled, epoch 40 | -47.1 [-57.0, -37.2] | -49.3 [-60.1, -38.5] | -33.6 [-43.8, -23.3] | -38.0 [-48.8, -27.1] |
| Nonlinear | Reconstruction | -29.5 [-40.5, -18.6] | +1.9 [-9.4, 13.2] | -20.5 [-29.6, -11.5] | +14.6 [5.8, 23.5] |

`PREDICTOR` minus `TOKEN_PCA`, same arm:

| Cell | Arm | Cov. clean | Cov. private | Mean clean | Mean private |
| --- | --- | --- | --- | --- | --- |
| Linear | JEPA, epoch 4 | 0.0 | -31.0 [-42.0, -20.0] | 0.0 | -16.7 [-25.4, -7.9] |
| Linear | JEPA, epoch 40 | +4.5 [-1.3, 10.3] | -25.9 [-34.1, -17.6] | +15.2 [8.2, 22.3] | -9.8 [-16.8, -2.8] |
| Linear | Shuffled, epoch 5 | +0.7 [-0.7, 2.1] | +3.4 [-7.2, 14.1] | 0.0 | -6.2 [-12.8, 0.4] |
| Linear | Shuffled, epoch 40 | 0.0 | -0.5 [-4.5, 3.6] | +1.2 [-1.2, 3.7] | +1.9 [-5.8, 9.7] |
| Linear | Reconstruction | +56.4 [46.5, 66.3] | +26.3 [15.9, 36.8] | +17.8 [9.4, 26.2] | +5.7 [-2.2, 13.6] |
| Linear | Untrained | 0.0 | -29.1 [-38.4, -19.9] | 0.0 | -27.4 [-35.6, -19.2] |
| Nonlinear | JEPA, epoch 4 | 0.0 | -26.8 [-38.2, -15.5] | +1.1 [-1.0, 3.1] | -15.3 [-24.5, -6.2] |
| Nonlinear | JEPA, epoch 40 | +0.2 [-3.8, 4.1] | -28.1 [-36.5, -19.8] | +3.6 [0.3, 7.0] | -16.6 [-23.6, -9.5] |
| Nonlinear | Shuffled, epoch 5 | 0.0 | -17.3 [-26.9, -7.7] | 0.0 | -14.4 [-21.9, -6.9] |
| Nonlinear | Shuffled, epoch 40 | 0.0 | +4.2 [-1.7, 10.1] | +3.5 [-0.6, 7.7] | +7.8 [-0.2, 15.7] |
| Nonlinear | Reconstruction | +4.2 [-2.6, 10.9] | -2.7 [-10.6, 5.2] | -8.9 [-14.7, -3.1] | -28.0 [-38.0, -18.1] |
| Nonlinear | Untrained | 0.0 | -28.4 [-38.1, -18.7] | 0.0 | -27.4 [-35.6, -19.2] |

## Reading

- Epoch-40 JEPA predictor outputs are faster than the masked ridge forecast under all four drifts in both cells, by 13 to 38 ticks, with every interval excluding 0 at the three alpha levels. The attained level does not explain it: JEPA at alpha 0.01 (2 or 3 HOLD alarms of 256) is still faster than the ridge at alpha 0.05 (4 to 15) in 7 of the 8 cases; in the eighth the ridge raises no HOLD alarm. This is the first view of this world in which JEPA is ahead of its matched linear analogue on every drift.
- The effect needs the final epoch. At epoch 4, the checkpoint that the PRE_DEV rule selects, the predictor view detects neither clean drift.
- It depends on the training targets: the shuffled-target predictor is slower under all four drifts in both cells, by 20 to 49 ticks. Against the untrained predictor the interval excludes 0 in 6 of the 8 cases.
- Against the reconstruction predictor the result is mixed: faster on both clean drifts, slower under private-scale mean drift, no difference under private-scale covariance.
- It is not the fastest representation in both cells. In the linear cell reconstruction with `TOKEN_PCA` is faster under all four drifts (unpaired comparison).
- Residual views detect little: none has a capped loss below 106 ticks, and those of the trained predictors keep about the local score of a constant feature. All drifts of this world move along the loadings, the part a predictor forecasts, so subtracting the forecast removes them. Drifts in how a column depends on the others were not tested.

## Limits

- Third family of readouts examined on a screened world, many contrasts, no adjustment for their number. The result is a hypothesis for an unused world, not evidence of it.
- One world, one fit per arm. The two cells share draws and are not replications.
- One mask set, one dimension, one projection rule. A predictor view costs four masked passes per row.
- The final-epoch rule comes from CK1, whose own confirmation rule failed.
