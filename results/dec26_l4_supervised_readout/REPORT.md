# L13 supervised projection on frozen tokens

The supervised projection lowered expected log loss for all four encoders on the private-column task. The reduction ranged from 0.012591 nats for JEPA to 0.128899 for frozen random features. Frozen random features had the lowest supervised excess risk on this task. On the shared-latent task, the JEPA contrast interval included zero, and the other three supervised projections had slightly higher expected loss.

The pilot uses linear world 101, initialization 0, and task 0 of each of the two L11 families. Both readouts project the same 512 frozen tokens to eight dimensions with 4,096 loadings and nine logistic head coefficients. TOKEN_PCA fits all eight directions on PRETRAIN. SUPERVISED_TOKEN estimates one direction from the covariance of centered HEAD_TRAIN tokens with their labels and fits the other seven directions on PRETRAIN residuals orthogonal to that direction. The projection and head reuse the same 2,048 training labels. Both readouts use 2,048 independent HEAD_DEV labels for head selection, for 4,096 unique supervised labels per task. The supervised projection adapts its first direction to the task.

| Task family | Encoder | TOKEN_PCA excess log loss | Supervised excess log loss | Paired change (95% interval) |
|---|---|---:|---:|---:|
| Shared latent | JEPA | 0.013611 | 0.013590 | −0.000021 [−0.000116, +0.000074] |
| Shared latent | Shuffled JEPA | 0.006879 | 0.007183 | +0.000304 [+0.000271, +0.000337] |
| Shared latent | Reconstruction | 0.005104 | 0.005308 | +0.000204 [+0.000179, +0.000228] |
| Shared latent | Frozen random | 0.003591 | 0.003632 | +0.000041 [+0.000020, +0.000062] |
| Private columns | JEPA | 0.165904 | 0.153312 | −0.012591 [−0.014158, −0.011024] |
| Private columns | Shuffled JEPA | 0.120916 | 0.033390 | −0.087527 [−0.090331, −0.084722] |
| Private columns | Reconstruction | 0.153575 | 0.028579 | −0.124996 [−0.128612, −0.121380] |
| Private columns | Frozen random | 0.139413 | 0.010514 | −0.128899 [−0.132228, −0.125570] |

Excess log loss is measured in nats above the task-specific observed-input Bayes risk. Changes are supervised minus TOKEN_PCA on 8,192 paired independent DIAG rows with design effect 1. The intervals condition on the fixed world, tasks, fitted encoders, labels and heads. They quantify DIAG sampling variability. The scope is one linear world and one task per family.

The [40-row aggregate](W101_LINEAR.csv) includes expected Brier risks, Bayes and privileged comparisons and full-precision paired intervals. The [producer](../../experiments/dec26_l4_l13.py) reproduced the [L11 benchmark and unsupervised head risks](../dec26_l4_sample_efficiency/W101_LINEAR.csv). The four encoder states matched the [L05 source fits](../dec26_l4_pilot/W101_I0_LINEAR.csv) and [L04 normalizer hashes](../dec26_l4_factorial/W101_I0_LINEAR.csv) after local reload.
