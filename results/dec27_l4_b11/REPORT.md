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

## Paired performance by change type

The same fixed type-blind cutoff trades powers across the two targets. Under PRIVATE_SCALE_X2, the joint rule repeats the MEAN outcome of the matched location reference for all three learned views. For PCA8 it repeats the COVARIANCE outcome of the matched second-moment reference. The other target generally loses useful detections. In all 16 cells, the matched-type reference reproduces its published B03 or B05 ALT counts, loss and attained risks.

Each cell gives **useful signed first hits out of 256 / mean capped loss in ticks** for PRIVATE_SCALE_X2. The corresponding attained risks are in the preceding table. Comparisons pair the 128 underlying bases and retain both signs.

| Frozen view | MEAN joint | MEAN reference | COVARIANCE joint | COVARIANCE reference |
|---|---:|---:|---:|---:|
| JEPA8 | 14 / 124.68 | 14 / 124.68 | 1 / 124.99 | 31 / 118.20 |
| Reconstruction8 | 81 / 120.46 | 81 / 120.46 | 0 / 125.00 | 94 / 100.80 |
| Shuffled JEPA8 | 122 / 113.50 | 122 / 113.50 | 0 / 125.00 | 21 / 120.77 |
| PCA8 | 12 / 122.16 | 228 / 75.13 | 28 / 118.45 | 28 / 118.45 |

Under nuisance, paired joint-minus-reference loss was +24.20 ticks [18.84, 29.56] for reconstruction8 COVARIANCE, with 44 versus 48 HOLD alarms per 1,024. For PCA8 MEAN it was +47.04 [40.82, 53.26], with 33 versus 41 HOLD alarms. CLEAN PCA8 MEAN fell from 250 to zero useful signed hits and incurred +53.95 ticks [49.31, 58.60]. Both CLEAN PCA8 rules had zero observed HOLD alarms. CLEAN JEPA8 COVARIANCE fell from 37 to zero useful hits, with zero versus 40 observed HOLD alarms.

At the locked nuisance cutoff, every eventual joint COVARIANCE alarm for the three learned views crossed first through the location member alone. Those counts include late alarms across the complete horizon. PCA8 COVARIANCE crossed through the second-moment member in all 28 joint alarms. The member accounting describes these paths at the fixed scaling and cutoffs. The matched-type references receive privileged change-type information. The observed risks and conditional paired intervals apply to this finite synthetic comparison. [ALT outcomes](ALT.csv).
