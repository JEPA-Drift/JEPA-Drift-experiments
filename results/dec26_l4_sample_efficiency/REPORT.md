# L4 label efficiency by task family

The linear pilot uses world 101 and initialization 0. Two fixed seeded tasks depend on shared factors and two depend on observed private columns. Five representations match their frozen L03 fits. The four token-PCA heads have eight inputs and nine coefficients, including the intercept. RAW has 64 inputs and 65 coefficients. Every representation uses the same logistic candidate grid and the same nested training-label prefixes for each task. An independent set of 2,048 development labels selects the logistic candidate at each budget. Evaluation uses expected proper scores on a separate bank of 8,192 DIAG observations with no sampled evaluation labels.

For shared tasks the observed-X benchmark integrates the Gaussian factor posterior. A separate privileged comparator uses the true latent factor values. For private tasks the observed-X comparator is the known logistic rule on the observed private coordinates. All fitted-head excess risks use the observed-X reference.

## Mean excess log loss over observed-X Bayes risk

Values are nats, averaged over the two tasks in each family. Budgets count training labels.

| Family | Representation | 512 | 2,048 | 8,192 |
|---|---|---:|---:|---:|
| Shared factors | JEPA | 0.018404 | 0.010781 | 0.008322 |
| Shared factors | Reconstruction | 0.011394 | 0.003928 | 0.001399 |
| Shared factors | Shuffled JEPA | 0.011854 | 0.005588 | 0.003601 |
| Shared factors | Frozen random | 0.008645 | 0.003107 | 0.001096 |
| Shared factors | RAW | 0.015090 | 0.004068 | 0.002041 |
| Observed private columns | JEPA | 0.166000 | 0.165550 | 0.165005 |
| Observed private columns | Reconstruction | 0.161065 | 0.158455 | 0.156336 |
| Observed private columns | Shuffled JEPA | 0.126622 | 0.122375 | 0.119466 |
| Observed private columns | Frozen random | 0.130954 | 0.128625 | 0.125816 |
| Observed private columns | RAW | 0.033717 | 0.016641 | 0.003765 |

All four compressed representations have higher excess loss on private tasks than on shared tasks at each budget. JEPA has higher mean log loss than each of its three matched compressed controls at all three budgets in both families. The 18 family-level paired conditional intervals exclude zero in that direction. They condition on this world, task bank, labels and fitted heads and share evaluation rows. RAW's private-task result uses a wider representation and a larger head. Its dimension remains visible in the aggregate.

## Traceability

The [producer](../../experiments/dec26_l4_l11.py) writes five FIT, eight benchmark, 90 HEAD and 108 paired CONTRAST rows. The [aggregate](W101_LINEAR.csv) retains the task and role digests, distinct benchmark access, Brier scores, fitted parameter counts and conditional intervals. Eighteen focused L11/L10 tests and a 53-row CPU smoke passed. Aggregate SHA-256 `86320955bf4a9604fd27b09610b883058da1c9ff1a6bf7c01641ba887e776cda`.
