# B11 type-blind joint bank

The W101 joint statistic is the maximum of the B03 diagonal LR-JS Page location score and the B05 historical Frobenius second-moment score after separate positive rescaling. The members retain their original windows and first scored tick 65. The locked scale is each member's mean of four DEV_NULL base maxima, taken over both reflected signs and all eligible ticks. The score uses no change-type input. The planned calibration uses one joint cutoff per frozen view.

| Frozen view | Location scale | Second-moment scale |
|---|---:|---:|
| JEPA8 | 4.988799 | 2.482668 |
| Reconstruction8 | 3.443556 | 2.602891 |
| Shuffled JEPA8 | 4.583099 | 1.885395 |
| PCA8 | 2.827185 | 1.944575 |

The real CPU freeze completed in 2.94 seconds. The 12 checks covered finiteness, the initial score clock, prefix causality and persistent failure. Independent calculation matched both accepted members and the joint score bit for bit. Four DEV bases provide a bounded scale fit. Independent CAL fixes the alarm cutoff. [Locked DEV scales](SCALES.json), [score implementation](../../experiments/dec27_l4_b11.py), [focused tests](../../tests/test_dec27_l4_b11.py).
