# Teacher target-readout diagnostic

One new synthetic cell compared two JEPA training arms. It carries world ID 151 with fresh seed 19099152 and a nonlinear generator, and is separate from the earlier W151 cells.

The intervention changes only the effective teacher target branch. FULL_ROW uses full-row latents indexed by targets, and TARGET_ONLY uses target-only latents. Masks, initialization, batch schedule, optimizer, budget and PRETRAIN normalization are shared. Both arms still perform the auxiliary full-row forward. Each arm received 1,280 updates.

PRETRAIN, HEAD_TRAIN and HEAD_DEV each contain 8,192 rows, and PRE_DEV contains 2,048. Per-column affine ridge heads (ridge 0.0001) were fitted only on HEAD_TRAIN. Covering masks hide the scored column. Scoring covered 524,288 observed targets in HEAD_DEV, with no held-out rows excluded. Recorded device fit time was 74.50 seconds.

| Readout | HEAD_DEV MSE, standardized squared units |
|---|---:|
| TARGET_ONLY | 0.480791 |
| FULL_ROW | 0.481361 |
| CONSTANT | 0.983388 |

TARGET_ONLY minus FULL_ROW was −0.000570 (standard error 0.000330), with a pointwise 95% normal interval of [−0.001218, 0.000077]. Row-average MSE was paired across HEAD_DEV rows with design effect 1. The interval includes zero, so the direction is unresolved. It does not establish equivalence.

The interval is conditional on this single fixed cell, both complete final-epoch fits and their heads. It excludes variation across worlds, training draws and initializations. Attention geometry and later EMA paths can differ between arms as consequences of the intervention. The diagnostic measures prediction only. It does not assess detectors, matched risk, delay or generalization.
