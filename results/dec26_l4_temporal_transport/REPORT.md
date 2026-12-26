# L18 transport under temporal dependence

The historical L05 thresholds produced higher attained HOLD risk under both dependent backgrounds for every view at nominal alpha 0.05. JEPA's null alarms rose from 1/256 under IID to 255/256 under AR and 214/256 under predictable volatility. Its useful ALT first hits increased from 7/64 to 19/64 and 34/64, alongside 45/64 and 18/64 prealarms under AR and volatility respectively. The paired mean capped losses were 116.563 ticks for IID, 99.766 for AR and 84.609 for volatility. These losses accompany materially different false-alarm risks.

The pilot uses linear world 101, initialization 0, with fixed L05/L13 representation states verified through L12. It uses the original NORM reference, original L05 composite thresholds and mean bank for all three backgrounds. The AR coefficient is 0.6 with innovation scaling that preserves marginal covariance. Predictable shared volatility uses the first shared null innovation with a fixed recurrence for the variance factor. Both transformations are causal. The strong mean shift is added unchanged at tick 126 on each background. Its IID design KL is a reference for the two dependent conditions.

| View | IID HOLD / 256 | AR HOLD / 256 | VOL HOLD / 256 | IID useful ALT / 64 | AR useful ALT / 64 | VOL useful ALT / 64 |
|---|---:|---:|---:|---:|---:|---:|
| JEPA8 | 1 | 255 | 214 | 7 | 19 | 34 |
| Shuffled JEPA8 | 1 | 256 | 36 | 4 | 3 | 9 |
| Reconstruction8 | 0 | 212 | 144 | 0 | 34 | 17 |
| Frozen random8 | 0 | 252 | 1 | 0 | 27 | 0 |
| Raw-input PCA8 | 0 | 42 | 3 | 0 | 11 | 0 |
| RAW64 | 2 | 256 | 40 | 8 | 3 | 11 |

Each condition uses the same base innovations within a role, and contrasts pair conditions by base. Standard errors condition on this world, frozen fits and thresholds and use one observation per independent path with design effect 1. Prealarms consume the full loss cap of 125 ticks. RAW64 is dimension-unmatched. The analysis measures transport of calibration established on the original synthetic conditions.

The [aggregate](W101_LINEAR.csv) contains all nominal levels, first-hit counts, risks, paired outcomes, role and shift digests. The [producer](../../experiments/dec26_l4_l18.py) verifies the historical cutoffs and seals them before drawing HOLD and ALT.
