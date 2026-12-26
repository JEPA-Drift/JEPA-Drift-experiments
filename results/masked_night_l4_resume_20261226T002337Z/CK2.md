# CK2: local-score information of the CK1 encoders

Post hoc diagnostic on the already screened synthetic world 0, declared after [CK1](../masked_night_l4_resume_20261225T181147Z/CK1.md) showed that the selected JEPA checkpoint is epoch 4 and that the epoch-40 encoder monitors very differently. It repeats the offline I0 measurement of the [earlier matrix](../masked_night_l4_20261225T023500Z/REPORT.md) on the frozen CK1 encoders: the share of the local score of the conditional drift (`P(Y|X)` along the logit path) kept by `(Z, Y)`, on 8,192 DIAG rows per cell, with five held-out folds and a label-specific quadratic ridge. It does not concern the mean or covariance drifts of X that CK1 monitored, and it is not a detection delay.

Producer: [`masked_night_checkpoint_information.py`](../../experiments/masked_night_checkpoint_information.py). Tables: `CK2_LINEAR.csv` (`c8a7aaf0b35f0397bb7b8183fa31f1de19177f3f52fc4a7d28ae05e6f543844e`), `CK2_NONLINEAR.csv` (`aa9d601f3e8809274a06f2205600ce485a9e673f5b1c54617274400717ecaccc`).

Integrity: in both cells the control rows and the `SELECTED` and `NO_SELECTION` arm rows equal the published I0 rows exactly (state digests, DIAG and fold digests, full information, explained score, selected ridges). The epoch-40 rows differ from I0 by the encoder only.

## Retained share of the local score

`explained_score` divided by the full Fisher information, which is 0.0388 (SEM 0.0006) in the linear cell and 0.0474 (SEM 0.0006) in the nonlinear cell.

| Encoder | Checkpoint | Linear | Nonlinear |
| --- | --- | --- | --- |
| JEPA | selected, epoch 4 | 0.190 | 0.185 |
| JEPA | epoch 40 | 0.546 | 0.509 |
| Shuffled JEPA | selected, epoch 5 | 0.197 | 0.195 |
| Shuffled JEPA | epoch 40 | 0.223 | 0.205 |
| Reconstruction | selected, epoch 40 | 0.592 | 0.532 |
| Frozen random | none | 0.198 | 0.177 |
| PCA | none | 0.569 | 0.549 |
| Masked ridge | none | 0.593 | 0.577 |
| RAW, 64 columns | none | 0.730 | 0.817 |
| Outcome only, no feature | analytic | 0.111 | 0.107 |

All encoders except RAW are 8-dimensional. The `(X, Y)` identity control gives 1.006 in both cells, its expectation being 1.

## Paired differences in retained share

Same rows, labels and folds. No standard error is available for fitted rows.

| Difference | Linear | Nonlinear |
| --- | --- | --- |
| JEPA, epoch 40 minus selected | +0.357 | +0.324 |
| Shuffled JEPA, epoch 40 minus selected | +0.026 | +0.010 |
| Selected JEPA minus selected shuffled | -0.008 | -0.010 |
| Epoch-40 JEPA minus epoch-40 shuffled | +0.323 | +0.304 |
| Selected JEPA minus reconstruction | -0.402 | -0.347 |
| Epoch-40 JEPA minus reconstruction | -0.046 | -0.023 |

## Reading

- The early JEPA checkpoint keeps about as much of this score as an untrained encoder: 0.190 and 0.185 against 0.198 and 0.177 for frozen random. The low JEPA ratio reported by I0 belongs to epoch 4.
- At epoch 40 JEPA keeps about half of the score. The shuffled control, trained as long, stays near 0.2, so training length alone does not explain the gain. The embedding of that control collapses to an effective rank near 1 ([CK1](../masked_night_l4_resume_20261225T181147Z/CK1.md)), so this contrast does not separate correct pairing from avoided collapse.
- Epoch-40 JEPA stays below reconstruction and below the two linear 8-dimensional encoders, PCA and masked ridge, in both cells. For this drift no JEPA advantage appears at either checkpoint.

**Later result, [A3](A3.md):** under a second fixed readout of the same column latents, every neural encoder, the frozen random one included, keeps 0.56 to 0.62. The low ratios above belong to mean pooling, not to the column latents.

## Limits

- One synthetic world, already screened, and one fit per arm. Only two checkpoints were measured.
- No uncertainty on fitted rows or differences, because the training folds overlap. The gaps of a few hundredths between epoch-40 JEPA and reconstruction or PCA have no measured precision.
- Values are conditional on the quadratic ridge class: a low value can mean a poor readout rather than lost information. The selected JEPA and both shuffled encoders take the smallest ridge of the grid in every fold in both cells, and RAW takes the largest one in the linear cell, so the grid bounds those fits.
- CK2 shares its DIAG rows, labels and folds with I0. The two tables are not independent evidence.
