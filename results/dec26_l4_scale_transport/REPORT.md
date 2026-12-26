# L17 private-scale nuisance transport

At nominal alpha 0.05, the independently fitted composite lowered attained HOLD alarms and useful ALT recall in all 12 comparisons under the two new ×3 conditions. Mean capped loss increased in each comparison. Under all-private ×3, JEPA's old threshold alarmed on 256/256 null paths and gave 64/64 useful ALT first hits. The new threshold gave 11/256 null alarms and 15/64 useful ALT first hits. Its paired mean-loss change was +82.969 ticks with a conditional 95% interval of [+76.452, +89.486].

The pilot uses linear world 101, initialization 0, and fixed L05/L13 representation states verified through L12. Both rules use the original NORM reference, the same mean-bank scores and the same transport HOLD and ALT paths. The old rule uses the published L05 composite of CLEAN and all-private ×2. The new rule uses the maximum of four component cutoffs from 128 independent CAL bases covering those legacy conditions, all-private ×3 and ×3 on the eight even-indexed private columns. Scaling begins at tick 126. Each condition has 256 HOLD bases and 64 strong mean ALT bases. RAW64 is dimension-unmatched.

| View | ×3 HOLD alarms old → new / 256 | ×3 useful ALT old → new / 64 | ×3-even HOLD alarms old → new / 256 | ×3-even useful ALT old → new / 64 |
|---|---:|---:|---:|---:|
| JEPA8 | 256 → 11 | 64 → 15 | 40 → 0 | 48 → 0 |
| Shuffled JEPA8 | 70 → 14 | 45 → 22 | 23 → 0 | 23 → 5 |
| Reconstruction8 | 224 → 10 | 63 → 16 | 10 → 0 | 14 → 0 |
| Frozen random8 | 120 → 16 | 23 → 1 | 4 → 0 | 3 → 0 |
| Raw-input PCA8 | 252 → 19 | 55 → 3 | 62 → 0 | 8 → 0 |
| RAW64 | 254 → 12 | 62 → 5 | 87 → 0 | 24 → 1 |

At nominal alpha 0.05, all-private ×3 binds the new composite for every view. The independently calibrated ×3 HOLD risks range from 10/256 to 19/256. At nominal alpha 0.01 and 0.025, the new rule lowers the HOLD alarm count in 11 of the 12 transport comparisons, with one tie at each alpha. Each pair uses the same base paths. Prealarms retain the full loss cap of 125 ticks. The comparison conditions on one linear world and the fitted thresholds.

The [aggregate](W101_LINEAR.csv) contains all nominal levels, cutoffs, condition and cohort digests, first-hit counts, both attained HOLD risks and paired intervals. The [producer](../../experiments/dec26_l4_l17.py) imports the original L05 cutoffs and seals both procedures before drawing HOLD and ALT.
