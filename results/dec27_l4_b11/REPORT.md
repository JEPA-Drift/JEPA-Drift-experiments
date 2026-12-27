# B11 type-blind joint bank

The W101 joint statistic is the maximum of the B03 diagonal LR-JS Page location score and the B05 historical Frobenius second-moment score after separate positive rescaling. The members retain their original windows and first scored tick 65. The locked scale is each member's mean of four DEV_NULL base maxima, taken over both reflected signs and all eligible ticks. The score uses no change-type input. The planned calibration uses one joint cutoff per frozen view.

| Frozen view | Location scale | Second-moment scale |
|---|---:|---:|
| JEPA8 | 4.988799 | 2.482668 |
| Reconstruction8 | 3.443556 | 2.602891 |
| Shuffled JEPA8 | 4.583099 | 1.885395 |
| PCA8 | 2.827185 | 1.944575 |

The real CPU freeze completed in 2.94 seconds. The 12 checks covered finiteness, the initial score clock, prefix causality and persistent failure. Independent calculation matched both accepted members and the joint score bit for bit. Four DEV bases provide a bounded scale fit. Independent CAL fixes the alarm cutoff. [Locked DEV scales](SCALES.json), [score implementation](../../experiments/dec27_l4_b11.py), [focused tests](../../tests/test_dec27_l4_b11.py).

## Joint calibration

Each joint cutoff uses one maximum over the two scaled members, the eligible clock and the paired signs. The strict rank is 25 on 512 independent bases per condition. For all four views, PRIVATE_SCALE_X2 binds the composite cutoff. The joint thresholds are 11.2244 for JEPA8, 11.3408 for reconstruction8, 5.1012 for shuffled JEPA8 and 15.3023 for PCA8. The original, separately calibrated B03 and B05 cutoffs are retained for the type-aware references. The joint calibration does not use either reference's cutoff. [CAL seal](SEAL.json), [staged outcome runner](../../experiments/dec27_l4_b11_run.py).

## Attained HOLD risks

The joint statistic recorded zero base-any alarms on 1,024 CLEAN bases per view. Under PRIVATE_SCALE_X2 the counts below use 1,024 paired bases. A base counts once if either sign alarms.

| Frozen view | Type-blind joint | Location reference | Second-moment reference |
|---|---:|---:|---:|
| JEPA8 | 37 | 37 | 17 |
| Reconstruction8 | 44 | 44 | 48 |
| Shuffled JEPA8 | 40 | 40 | 58 |
| PCA8 | 33 | 41 | 33 |

The two reference columns reproduce their exact published B03 and B05 risks. The [HOLD aggregate](HOLD.csv) includes both conditions, sign-mean risk and all paired risk contrasts.
