# B05 covariance lift DEV qualification

The three arms share the same frozen L24 views and B02 diagonal-conditioned codes. The historical Frobenius second-moment bank uses the original eight active columns. The two lifted arms apply the approved identity LR-JS Page score to NORM-standardized products. Diagonal lifting emits eight squared coordinates. Full symmetric lifting emits 36 upper-triangular coordinates and weights off-diagonal entries by √2 to preserve the Frobenius product before standardization.

All 24 real DEV rows passed finite-path, clock, exact-prefix and persistent-failure checks. Both lifts retained full active rank in all four views. For eight paths, observed DEV score times ranged from 0.0125 to 0.0133 seconds for the historical bank, 0.0042 to 0.0045 for the diagonal lift, and 0.0068 to 0.0072 for the full lift. These are small-batch profiling observations. The separate toy covariance control exercised all three rules. Real DEV verification used the null and mean caches and supplies no covariance detection estimate.

The [DEV aggregate](DEV.csv) has SHA-256 `d0b2a7873a502e19753a7efcddcde9cc116353e1691c54db22a042a05a6fca8a`. The [producer](../../experiments/dec27_l4_b05.py) and [tests](../../tests/test_dec27_l4_b05.py) were delivered by verified Opus 5.6. Sixty-three focused tests passed. The entire DEV run took 3.44 seconds with 551,540 KiB peak host RSS. Product means and scales use NORM only. A changed mean can shift fixed-reference second moments.

## Locked calibration and attained HOLD risk

The separate B05 [CAL seal](SEAL.json) fixes 24 composite cutoffs from 512 paired CAL bases in each of CLEAN and PRIVATE_SCALE_X2. Calibration reduces the signs to one maximum per independent base. The rank levels are 25/513 and 12/513. The seal digest is `ff73bfe50d5cf6043fc8440766d49dc5a22a5e3dd544d9a3b4b0eef1107829c7`. The audit verified all component maxima, source identities and ranks, and independently reproduced the JEPA cutoffs in both conditions. CPU runtime was 23.91 seconds with 768,708 KiB peak host RSS.

All 112 [HOLD aggregate rows](HOLD.csv) passed cutoff, role, first-hit count and paired-risk checks on 1,024 independent paired bases per condition. At nominal 0.05, counts across the 12 pipelines ranged from 0 to 40 base-any alarms in CLEAN and 17 to 58 in PRIVATE_SCALE_X2. At 0.025 the ranges were 0–24 and 11–29. Sign-averaged risk accompanies the base-any reading. The aggregate SHA-256 is `0e8a8c83ec0a6e6f4669490c4a70831d176cf4e46e86c01bc933e103e8a03633`. This stage is published before scoring the locked strong covariance alternative. The [runner](../../experiments/dec27_l4_b05_run.py) and its tests were authored by verified Opus 5.6. Forty-three targeted B05-R and B05 lift tests passed.

## Strong covariance alternative

The sealed pilot scores 128 independent ALT bases, with two signs per base and the same base IDs across conditions. At nominal 5%, the JEPA full lift reached 199/256 useful hits under nuisance, compared with 31/256 for its historical second-moment bank. The loss reduction of 29.594 ticks [25.191, 33.996] accompanies 51 versus 17 HOLD base-any alarms out of 1,024. In CLEAN the full lift lowered loss by 7.336 ticks [2.831, 11.841] with 6 versus 40 HOLD alarms. These are conditional operating points with separate attained risks.

| View | Covariance detector | CLEAN useful / 256 | CLEAN loss | CLEAN HOLD / 1,024 | PRIVATE_SCALE_X2 useful / 256 | PRIVATE_SCALE_X2 loss | PRIVATE_SCALE_X2 HOLD / 1,024 |
|---|---|---:|---:|---:|---:|---:|---:|
| JEPA | Second-moment bank | 37 | 116.30 | 40 | 31 | 118.20 | 17 |
| JEPA | Diagonal lift | 46 | 117.34 | 3 | 42 | 117.80 | 38 |
| JEPA | Full lift | 94 | 108.96 | 6 | 199 | 88.61 | 51 |
| Reconstruction | Second-moment bank | 2 | 124.21 | 0 | 94 | 100.80 | 48 |
| Reconstruction | Diagonal lift | 0 | 125.00 | 0 | 0 | 125.00 | 52 |
| Reconstruction | Full lift | 0 | 125.00 | 0 | 0 | 125.00 | 51 |
| Shuffled JEPA | Second-moment bank | 0 | 125.00 | 0 | 21 | 120.77 | 58 |
| Shuffled JEPA | Diagonal lift | 0 | 125.00 | 0 | 0 | 125.00 | 34 |
| Shuffled JEPA | Full lift | 0 | 125.00 | 0 | 0 | 125.00 | 45 |
| PCA8 | Second-moment bank | 0 | 125.00 | 0 | 28 | 118.45 | 33 |
| PCA8 | Diagonal lift | 0 | 125.00 | 0 | 0 | 125.00 | 50 |
| PCA8 | Full lift | 0 | 125.00 | 0 | 0 | 125.00 | 52 |

Both lifts missed every useful event for reconstruction, shuffled JEPA and PCA8 at nominal 5%. The full-product improvement is conditional on the fixed JEPA view, source, nuisance and calibration. This pilot leaves population-risk equality and covariance-only identification open.

All 144 [ALT aggregate rows](ALT.csv) passed scope, digest, first-hit partition, paired point-difference and HOLD linkage checks. For the JEPA arms the independent audit also reproduced the first hits, capped losses and paired standard errors at both nominal levels. The aggregate SHA-256 is `6cdfb110894b7681c962279ece0c68c42522395d463b5dfd7e3c6e55bd67208e`. Runtime was 8.96 seconds.
