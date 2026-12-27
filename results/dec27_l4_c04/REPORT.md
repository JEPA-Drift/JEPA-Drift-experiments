# C04 reference access and matched memory on W101

The independent reference increased capped loss for JEPA and reduced it for reconstruction and PCA under composite PRIVATE_SCALE_X2. The direction depended on the frozen representation. Holding the Page and adjacent score clocks at tick 128 and matching their estimation windows left a large CLEAN advantage for Page at the attained operating points. Truncating Page to a 64-increment suffix changed capped loss by at most 0.31 ticks in this persistent-mean experiment.

The four W101 views share the B02 diagonal geometry. The reference-access comparison uses both conditions and a composite cutoff per arm. The independent arm encodes 64 additional unshifted rows per signed path, with one reservoir draw shared by the reflected pair and the two conditions. The prefix arm reuses the first 64 monitored observations. Both control for reference placement at the same tick-128 start. The matched-memory comparison uses separate CLEAN-only calibration and the three original views. All thresholds use the strict rank-25 rule on 512 CAL bases and the complete 375-tick horizon. The alternative begins at tick 126. Loss caps at 125. HOLD risk uses 1,024 independent bases and both paired signs. Useful recall averages 256 signed first-hit indicators across 128 paired ALT bases.

## Composite calibration under PRIVATE_SCALE_X2

Each cell gives mean capped loss, useful signed hits out of 256, and HOLD base-any alarms out of 1,024.

| View | Adjacent | Independent reference | Prefix reference |
|---|---:|---:|---:|
| JEPA8 | 89.55 / 129 / 44 | 102.62 / 112 / 50 | 107.65 / 93 / 40 |
| Reconstruction8 | 117.55 / 31 / 42 | 113.47 / 61 / 27 | 113.17 / 65 / 47 |
| Shuffled JEPA8 | 108.76 / 60 / 51 | 111.47 / 73 / 38 | 111.21 / 72 / 63 |
| PCA8 | 123.27 / 10 / 54 | 119.32 / 32 / 51 | 119.03 / 34 / 69 |

Paired independent-reference minus adjacent loss was +13.07 ticks [6.31, 19.83] for JEPA8, −4.08 [−8.07, −0.08] for reconstruction8, +2.71 [−2.06, 7.48] for shuffled JEPA8 and −3.95 [−7.27, −0.64] for PCA8. Shuffled JEPA had more useful hits and greater capped loss. The prefix reference also increased JEPA loss. The composite CLEAN HOLD counts were zero or one in all reference-access cells.

## CLEAN-only matched memory

Each cell gives mean capped loss and HOLD base-any alarms out of 1,024. The three arms start at tick 128 and use estimation windows of 16, 32 and 64.

| View | Adjacent | Cumulative Page | Page with 64-increment suffix |
|---|---:|---:|---:|
| JEPA8 | 98.32 / 53 | 53.73 / 44 | 54.03 / 43 |
| Reconstruction8 | 102.27 / 63 | 55.04 / 36 | 55.24 / 35 |
| PCA8 | 102.51 / 42 | 49.84 / 29 | 49.88 / 28 |

The bounded Page input covers at most 128 raw monitoring ticks. Its paired loss changes relative to cumulative Page were +0.30 [−0.01, 0.61], +0.21 [0.05, 0.37] and +0.03 [−0.01, 0.07] in table order. At the original tick-65 score clock, removing the 128-row estimation window changed loss by −0.53, −0.37 and −0.89 ticks. At the fixed 16/32/64 widths, moving the start from 65 to 128 changed loss by −1.61, −0.36 and −0.99 ticks. The tick-128 design prevents prealarms by construction for onset 126.

The intervals are paired across bases and conditional on the frozen geometry and realized calibration. The comparisons are exploratory at attained finite-horizon risks. Equal-population-risk dominance and anytime validity remain unestablished. [CAL seal](SEAL.json), [95 HOLD rows](HOLD.csv), [123 ALT rows](ALT.csv), [score implementation](../../experiments/dec27_l4_c04_scores.py), [outcome implementation](../../experiments/dec27_l4_c04_outcomes.py).
