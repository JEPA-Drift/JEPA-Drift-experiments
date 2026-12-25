# Q1 K97 transient mean shifts and first-hit endpoints

The NORM-balanced raw joint bank detected few 32-day Gaussian market shifts before their offset, despite detecting nearly all 125-day shifts. At nominal 5%, the QUARTER_X2 market cell yielded 39/512 detections by the 32-day offset, 367/512 by the 64-day offset, and 512/512 by the 125-day offset. The historical 125-day window counted 90, 404 and 512 useful alerts respectively.

## Frozen design and endpoint definitions

The fresh K97 study used the two Q0 finalists and full raw LR-JS, with Gaussian market and GARCH-t7 sparse residual targets in CLEAN and QUARTER_X2. The same shift magnitude, latent draws, nuisance support and signs were used across durations. Shifts began on day 126 and ended after day 157, 189 or 250. The nuisance continued after offset and the monitor carried its state through day 375. The Gaussian J reported for GARCH-t7 is a covariance reference.

Each background used 128 NORM and 512 CAL bases per applicable stratum, 1,024 HOLD bases per stratum and 256 sign-paired ALT bases per cell. Each original CAL point at 1%, 2.5% and 5% was shared by all three durations within its background and arm. Its strict threshold covered both null strata.

The historical capped loss was day minus 125 for a first alert on days 126–250, and 125 for early, late or absent alerts. Detection by offset used the actual last shift day as its limit and counted early first alerts as misses. Survival used all paths from day 65. At each bin start the risk set contained paths with no earlier alarm. The phase-wise alarm burden counts days above threshold in a continuing score path.

## Nominal 5% points

Counts are out of 512 ALT paths. Each triplet is ordered by duration, 32 / 64 / 125 days.

| Target and stratum | Arm | Useful first alerts | First alerts by offset | HOLD alarms /1024 |
| --- | --- | --- | --- | ---: |
| Gaussian market, CLEAN | Full raw | 0 / 0 / 0 | 0 / 0 / 0 | 0 |
| Gaussian market, CLEAN | Balanced joint | 49 / 399 / 511 | 20 / 372 / 511 | 3 |
| Gaussian market, QUARTER_X2 | Full raw | 18 / 19 / 31 | 0 / 6 / 31 | 65 |
| Gaussian market, QUARTER_X2 | Balanced joint | 90 / 404 / 512 | 39 / 367 / 512 | 50 |
| GARCH-t7 sparse residual, CLEAN | Full raw | 0 / 0 / 0 | 0 / 0 / 0 | 0 |
| GARCH-t7 sparse residual, CLEAN | Physical RMS | 4 / 15 / 77 | 4 / 13 / 77 | 35 |
| GARCH-t7 sparse residual, QUARTER_X2 | Full raw | 8 / 8 / 11 | 0 / 6 / 11 | 46 |
| GARCH-t7 sparse residual, QUARTER_X2 | Physical RMS | 9 / 15 / 50 | 8 / 14 / 50 | 49 |

For the scaled market cell, the balanced joint reduced capped loss versus full raw by 11.67 days [9.26, 14.08], 57.61 [55.53, 59.69] and 66.55 [65.12, 67.98] at 32, 64 and 125 days. Within that joint arm, shortening the shift from 125 to 32 days added 55.58 capped days [52.91, 58.26]. Delay conditional on a useful alert was 51.41 days for duration 32 and 56.48 days for duration 125, while useful recall fell from 512 to 90 paths. In the 32-day cell, 51 of the 90 useful alerts arrived after the shift had ended.

At 32 days, physical RMS changed GARCH-t7 residual capped loss by −0.79 days [−1.73, +0.15] in CLEAN and −0.90 [−2.71, +0.90] in QUARTER_X2. At 125 days those differences were −4.42 [−5.82, −3.02] and −2.78 [−4.82, −0.75]. The two early first alerts per RMS target cell were kept at every duration. The tables expose both the detection trade-off and the observed HOLD risks.

The ALT intervals use independent bases after averaging both signs within each base, with design effect one at the base level. They are pointwise conditional on a single FIT per background. Arms are compared at common nominal points, while duration contrasts keep an arm and its cutoff fixed. The remaining arm and nominal-point combinations are in the bundle.

[Runner](../../experiments/ia_day_endpoints.py) [Design](q1_transient_k97/DESIGN.json) [Calibration](q1_transient_k97/CALIBRATION.csv) [HOLD](q1_transient_k97/HOLD.csv) [HOLD survival](q1_transient_k97/HOLD_SURVIVAL.csv) [ALT endpoints](q1_transient_k97/OUTCOMES.csv) [ALT survival](q1_transient_k97/SURVIVAL.csv) [Paired contrasts](q1_transient_k97/PAIRED.csv)
