# L4 overnight continuation, 2026-12-26: changes to the evidence matrix

This note records what changes in the [masked-feature evidence matrix](../masked_night_l4_resume_20261225T181147Z/REPORT.md) of the previous continuation, which is closed and left as published. Same synthetic MTAB world 0. Nothing here uses BAF or financial data.

## The finding that changes the earlier reading

The earlier comparisons read every neural encoder as the mean of its column latents. A second fixed linear readout of the same latents, 8 principal components fitted on PRETRAIN, changes several of them ([A3](A3.md), post hoc). Every encoder of the earlier matrix that is named below is such a mean.

## Updated and new rows

| Claim | Evidence | Status on world 0 |
| --- | --- | --- |
| Local-score information of JEPA depends on the checkpoint | [CK2](CK2.md): 0.190 and 0.185 at epoch 4, 0.546 and 0.509 at epoch 40; epoch-40 shuffled control 0.223 and 0.205. This replaces the matrix entry "Not measured at epoch 40" for local-score information only. | Measured post hoc, without uncertainty, not confirmed on an unused world. |
| Trained JEPA keeps more of the conditional-drift score than reconstruction or linear encoders | [CK2](CK2.md): epoch-40 JEPA is below reconstruction, PCA and masked ridge in both cells. | Not supported. |
| The local-score diagnostic measures what training added | [A3](A3.md): with the second readout the frozen random encoder keeps 0.596 and 0.566, and every trained encoder lies between 0.562 and 0.623. | Not supported. The low ratios belong to mean pooling. |
| EMA-JEPA at epoch 4 beats reconstruction under private-scale covariance | [A3](A3.md): with `TOKEN_PCA` it is slower than reconstruction by 57 and 41 ticks. | Holds for mean pooling only. |
| Trained JEPA at epoch 40 beats its shuffled control | [CK1](../masked_night_l4_resume_20261225T181147Z/CK1.md) with `MEAN`, [A3](A3.md) with `TOKEN_PCA`: faster under all four drifts in both cells at alpha 0.05. | Holds under both readouts, post hoc, not confirmed on an unused world. |
| Trained JEPA beats matched reconstruction | [A3](A3.md): with `TOKEN_PCA`, epoch-40 JEPA is slower than reconstruction under private-scale covariance by 53 and 27 ticks; the other drifts differ in sign between drifts and cells. | Not established. |
| Mean pooling is an adequate readout | [A3](A3.md): reconstruction gains 20 to 62 ticks on covariance drifts with `TOKEN_PCA`; the early JEPA and shuffled encoders lose 20 to 51 on private-scale covariance. | Depends on the encoder. No readout rule has been fixed or confirmed. |
| JEPA training improves label efficiency on held-out smooth tasks over an untrained encoder | [T0](T0.md): epoch-40 JEPA has the lower loss with `MEAN` and, by 3 to 5 thousandths, with a logistic head; with `TOKEN_PCA` and the nonlinear head, the setting with the lowest neural losses, it is 12 to 19 thousandths above the untrained encoder. | Depends on readout and head. Not established. |
| 8-dimensional codes need fewer labels than the raw 64 columns | [T0](T0.md): with the nonlinear head the untrained encoder read by `TOKEN_PCA` is below RAW at 512 labels on all six tasks; RAW is far below every code at 8192. | Holds at the smallest budget only, without encoder training. |
| The `TOKEN_PCA` advantage of reconstruction survives absent columns | [S1](S1.md): with 16 of 64 columns absent its covariance losses rise by 22 to 60 ticks at alpha 0.05 in both cells. | Not supported for this pattern. |
| Training on column masks makes an encoder tolerate absent columns better | [S1](S1.md): neither readout separates epoch-40 JEPA from reconstruction consistently; no paired test compares two losses; the untrained and shuffled encoders are often at the cap already. | Not supported on one fixed pattern. |
| Trained JEPA at epoch 40 beats its shuffled control with absent columns | [S1](S1.md): with `MEAN` it is faster under all four drifts in both cells at alpha 0.05; with `TOKEN_PCA` not under private-scale covariance. | Holds with `MEAN` at alpha 0.05, post hoc. |
| Predictor outputs of epoch-40 JEPA beat the linear masked forecast | [A3B](A3B.md): faster than the masked ridge under all four drifts in both cells, by 13 to 38 ticks, at three alpha levels; the epoch-4 predictor detects neither clean drift; reconstruction with `TOKEN_PCA` is faster than both in the linear cell. | Holds on world 0, post hoc. A hypothesis for an unused world. |
| A prediction-error view carries these drifts | [A3B](A3B.md): no residual view has a capped loss below 106 ticks. The drifts move along the loadings, which a predictor forecasts. | Not supported for the drifts of this world. |

Conditional-drift detection delay and the private endpoint at epoch 40 remain unmeasured: Y2 and S0 used selected checkpoints only.

## Closure

Nothing was run on an unused world, on BAF or on financial data, and `main` is untouched. The CK1 confirmation rule failed and is not revised.

Not run: the AR(1) dependence stress of S1; the REG against noREG contrast of A3, which needs new fits; conditional-drift delay and private endpoint at epoch 40; F0.

### Proposed confirmation, not run

One result of this continuation is specific enough to test on an unused world.

- Arm: EMA-JEPA of the CK1 recipe at its final epoch (40), read through 8 principal components of its predictor outputs under the four training-geometry masks, fitted on PRETRAIN.
- Comparator: the masked ridge forecast, 8 components.
- Rule, to be fixed before the world is drawn: at alpha 0.05 and KL 0.22314, the paired 95 % interval of the capped-loss difference, JEPA minus ridge, lies below 0 under each of the four drifts in both cells. Any other outcome is a failure.
- Reported without a rule: reconstruction read with `PREDICTOR` and with `TOKEN_PCA`. On world 0 JEPA is not ahead of these everywhere, so success would not make it the best representation.
