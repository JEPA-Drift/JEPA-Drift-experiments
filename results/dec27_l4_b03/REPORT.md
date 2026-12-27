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

## Independent memory evidence

The IA C04 K8 Gaussian pilot reported 205 useful hits out of 256 and 33/1,024 HOLD crossings for the identity Page statistic at nominal 2.5%. Adjacent windows at 5% had 14/256 useful hits and 37/1,024 HOLD crossings. The independent-reference arm received 64 extra unshifted vectors per path. Width and availability differed between banks. These operating points motivate a separately calibrated reference and memory check on the frozen views after the primary factorial. [C04 report](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/faed89a0e53939a13029956a45b5012331be9d26/docs/sections/dec27_ia_c04.md)
