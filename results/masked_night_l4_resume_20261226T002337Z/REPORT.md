# L4 overnight continuation, 2026-12-26: changes to the evidence matrix

This note records what changes in the [masked-feature evidence matrix](../masked_night_l4_resume_20261225T181147Z/REPORT.md) of the previous continuation, which is closed and left as published. Same synthetic MTAB world 0. Nothing here uses BAF or financial data.

## Updated and new rows

| Claim | Evidence | Status on world 0 |
| --- | --- | --- |
| Local-score information of JEPA depends on the checkpoint | [CK2](CK2.md): 0.190 and 0.185 at epoch 4, 0.546 and 0.509 at epoch 40; epoch-40 shuffled control 0.223 and 0.205. This replaces the matrix entry "Not measured at epoch 40" for local-score information only. | Measured post hoc, without uncertainty, not confirmed on an unused world. |
| Trained JEPA keeps more of the conditional-drift score than reconstruction or linear encoders | [CK2](CK2.md): epoch-40 JEPA is below reconstruction, PCA and masked ridge in both cells. | Not supported. |

Conditional-drift detection delay and the private endpoint at epoch 40 remain unmeasured: Y2 and S0 used selected checkpoints only.
