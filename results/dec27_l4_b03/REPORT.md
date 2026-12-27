# B03 representation by accumulator

## Locked calibration

The three detector families share four frozen L24 views on linear MTAB world 101/init 0 and the fixed B02 NORM diagonal transforms. The historical two-window mean bank uses windows 16, 32 and 64. The identity and predictable diagonal R1 Page arms use windows 16, 32, 64 and 128 from the pinned IA source. Their increments are Gaussian working scores on neural codes.

The CAL seal uses 512 independent bases shared across CLEAN and PRIVATE_SCALE_X2. The two sign paths are paired within base. The maximum over signs, ticks and detector windows is reduced to one null reading per base before selecting each strict cutoff. At nominal 0.05 and 0.025 the rank levels are 25/513 and 12/513. The composite cutoff for each view and detector is the larger of the two stratum-specific cutoffs. The rank level concerns base-any false alarms. The sign-averaged risk is reported separately.

The [seal](SEAL.json) has digest `5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe`. Audit verified all 24 cutoffs, the exact source identities and shared base keys, the component maxima and binding strata, and independently reproduced rank selection for all three JEPA detectors in both strata. The seal completed in 22.46 seconds with 753,048 KiB peak host RSS. All 107 focused tests and all 24 real DEV checks passed. The [runner](../../experiments/dec27_l4_b03.py) and [R1 adapter](../../experiments/dec27_l4_b03_scores.py) were delivered by verified Opus 5.6. HOLD and ALT are evaluated in distinct subsequent stages.

## Attained null risk

The two HOLD strata share 1,024 fresh base keys and retain both signs within base. All 48 arm rows and 24 paired contrasts are complete. At nominal 5%, CLEAN produced 0–1 base-any alarms out of 1,024 across the 12 pipelines, and PRIVATE_SCALE_X2 produced 28–54. At 2.5%, the respective ranges were 0–1 and 10–27. Both absolute risk readings are retained in the [HOLD aggregate](HOLD.csv). The 5% rows below report the near-term primary JEPA versus reconstruction context. Each cell gives base-any alarms out of 1,024 and the total sign alarms out of 2,048.

| View | Detector | CLEAN base-any / sign alarms | PRIVATE_SCALE_X2 base-any / sign alarms |
|---|---|---:|---:|
| JEPA | Two-window | 1 / 1 | 44 / 56 |
| JEPA | Identity Page | 0 / 0 | 47 / 67 |
| JEPA | Diagonal Page | 0 / 0 | 37 / 51 |
| Reconstruction | Two-window | 0 / 0 | 42 / 54 |
| Reconstruction | Identity Page | 0 / 0 | 46 / 50 |
| Reconstruction | Diagonal Page | 0 / 0 | 44 / 54 |

Audit matched every row to its sealed cutoff, source cohort, sign count and paired risk difference. The HOLD aggregate SHA-256 is `b8d6549148d02e17f1e3a2f06c15aac20edc03190e8e0e7bdcdff295e9fdb641`. The run took 42.39 seconds and used 1,009,596 KiB peak host RSS. These risks are published before scoring the predeclared persistent strong-MEAN ALT. Population-risk equality remains unestablished.

## Persistent strong-mean alternative

The evaluation uses 128 independent ALT bases shared across CLEAN and PRIVATE_SCALE_X2, with two signs per base. The declared mean starts on tick 126. Its generator KL setting is 0.22314 nats. The following operating points are at nominal 0.05. Each useful count has denominator 256 paths. Each HOLD count is the base-any reading out of the 1,024 independent null bases. The aggregate also contains both nominal levels, first-hit counts, sign-averaged risks and paired intervals.

| View | Detector | CLEAN useful | CLEAN loss, ticks | CLEAN HOLD | PRIVATE_SCALE_X2 useful | PRIVATE_SCALE_X2 loss, ticks | PRIVATE_SCALE_X2 HOLD |
|---|---|---:|---:|---:|---:|---:|---:|
| JEPA | Two-window | 20 | 119.36 | 1 | 129 | 89.55 | 44 |
| JEPA | Identity Page | 0 | 125.00 | 0 | 31 | 123.54 | 47 |
| JEPA | Diagonal Page | 0 | 125.00 | 0 | 14 | 124.68 | 37 |
| Reconstruction | Two-window | 0 | 125.00 | 0 | 31 | 117.55 | 42 |
| Reconstruction | Identity Page | 0 | 125.00 | 0 | 60 | 121.92 | 46 |
| Reconstruction | Diagonal Page | 0 | 125.00 | 0 | 81 | 120.46 | 44 |
| Shuffled JEPA | Two-window | 11 | 122.11 | 1 | 60 | 108.76 | 51 |
| Shuffled JEPA | Identity Page | 15 | 124.24 | 0 | 115 | 114.25 | 43 |
| Shuffled JEPA | Diagonal Page | 36 | 122.67 | 0 | 122 | 113.50 | 40 |
| PCA8 | Two-window | 0 | 125.00 | 0 | 10 | 123.27 | 54 |
| PCA8 | Identity Page | 74 | 118.55 | 0 | 80 | 114.94 | 28 |
| PCA8 | Diagonal Page | 250 | 71.05 | 0 | 228 | 75.13 | 41 |

The JEPA-minus-reconstruction loss contrast under nuisance is −28.00 ticks [−33.24, −22.76] with two-window, +1.63 [+0.83, +2.42] with identity Page and +4.22 [+2.70, +5.75] with diagonal Page. CLEAN gives −5.64 [−9.02, −2.26] with two-window and zero paired loss difference for both Page arms. PCA8 shows the largest observed reduction in loss with diagonal Page in these four fixed views. The comparisons are conditional on this one world, fitted maps and CAL. The attained risks differ across pipelines. The paired representation-by-detector interaction is a separate B07 estimate.

All 84 [ALT aggregate rows](ALT.csv) passed the independent first-hit, operational scope, seal, HOLD and pairing audit. ALT SHA-256 is `823da5029bda8730f386e151a250d3bf03d71c401a4e65eb71d448da32026f0d`. All 12,288 local first hits reproduced the aggregates and conditional intervals. The local base table SHA-256 is `bebd9ad4370205da2480110b4d5038c0c938a90ff2e7cea3005e0efbaf6c9e67`. The local base table and all code arrays remain on L4.

## Independent memory evidence

The IA C04 K8 Gaussian pilot reported 205 useful hits out of 256 and 33/1,024 HOLD crossings for the identity Page statistic at nominal 2.5%. Adjacent windows at 5% had 14/256 useful hits and 37/1,024 HOLD crossings. The independent-reference arm received 64 extra unshifted vectors per path. Width and availability differed between banks. These operating points motivate a separately calibrated reference and memory check on the frozen views after the primary factorial. [C04 report](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/faed89a0e53939a13029956a45b5012331be9d26/docs/sections/dec27_ia_c04.md)
