# IA-SCHUR — market conditioning around a covariance step

## Context

One synthetic Gaussian K20 frame, one independent clean FIT and four nuisance schedules (`CLEAN`, `START` at day 1, `BEFORE` at day 96, `AFTER` at day 158). A fixed raw-return shift begins on day 126. The market, sparse residual and mixed targets have equal clean daily information. Fixed and rolling Schur scores share a day-64 scoring centre. Rolling estimates use exactly the previous 64 observations. The same residual branch enters all three banks. Each bank uses one threshold on its maximum.

## Validated Results

Each schedule used 2,048 CAL bases, 4,096 independent HOLD bases and 256 independent ALT bases, with both signs on each ALT base. Strict CAL ranks were 1,947 and 1,998 at 5% and 2.5%. The largest schedule cutoff was taken for each arm and level. `BEFORE` bound the three market-only arms and `START` bound the three banks at both levels. The final DEV gate projected 189.87 seconds, and actual wall time was 184.46 seconds with peak RSS 239,980 KiB.

At nominal 5%, the table gives rolling or fixed bank recall minus the stated reference in percentage points. Paired intervals are pointwise 95% over ALT bases after averaging signs. HOLD counts are per arm on the 4,096 shared null bases.

| Target | Schedule | Bank contrast | Useful recall difference | HOLD events |
|---|---|---|---:|---:|
| Market | START | Joint fixed minus marginal | +25.00 [21.84, 28.16] | 220 vs 221 |
| Market | START | Joint rolling minus joint fixed | −5.47 [−8.83, −2.10] | 220 vs 220 |
| Market | BEFORE | Joint rolling minus joint fixed | +5.66 [3.64, 7.68] | 209 vs 197 |
| Market | AFTER | Joint rolling minus joint fixed | +2.15 [0.69, 3.61] | 154 vs 148 |
| Mixed | START | Joint fixed minus marginal | +3.71 [2.10, 5.32] | 220 vs 221 |
| Mixed | BEFORE | Joint rolling minus joint fixed | +1.76 [0.63, 2.89] | 209 vs 197 |

For the market START shift, adding fixed conditioning reduced capped loss by 4.33 days [−5.07, −3.58]. The marginal, joint fixed and joint rolling banks had useful recall of 9.18%, 34.18% and 28.71%, respectively, with zero ALT prealarms. Their delays conditional on useful hits were 103.53, 106.58 and 106.78 days. The three banks reached 138/4,096 (3.37%) START HOLD false alarms at 2.5% nominal. At 5%, the rolling bank had higher observed HOLD risk than the fixed bank in CLEAN (+0.12 points), BEFORE (+0.29) and AFTER (+0.15). For the sparse residual target, both joint banks had slightly lower useful recall and higher capped loss than the marginal bank across the four schedules at 5%.

The maximum relative gap in the offline Gaussian Schur identity was `1.74e-15`. Under the pure market BEFORE shift, the fixed and shifted-history rolling directions carried 17.66 and 40.97 path nats, with a true conditional increment of 48.83 nats. The mixed target's rolling path information with shifted history was below the same unshifted-history direction by 0.450 nats [−0.464, −0.435] in START and 0.422 [−0.436, −0.408] in BEFORE. In START its projected uncancelled share was 0.935 with the shift and 0.942 with the same unshifted history. This diagnostic uses generator truth and characterizes the deployed directions. The detection results use the calibrated monitors.

Aggregates are in `results/dec26_ia/ia_schur_final_k20/`.

| File | SHA-256 |
|---|---|
| `DESIGN.json` | `ede5ecbf0568d7bb12dc3952eb8eb752efa269ecf655c8c7ffd08e5afdc1f175` |
| `DEV_PROFILE.csv` | `9eb5623e07c133499c1a2e81d6929d0424ed0382420a3631750a6b6146488bcb` |
| `PROFILE.csv` | `61a37971312005492f87389962b3f0750948a0564832859e29aa259f477fa6be` |
| `CALIBRATION.csv` | `b32f3f5c1153013e3f7ee95a4b6c7e17c37d13d15e72edd1eb6d88aea9405298` |
| `HOLD.csv` | `3ae5f5112a00c322982c5b8d546f456f301e663c928196bd9638a0f212e35017` |
| `INFORMATION.csv` | `18926ec5d21a110098a3edb9a941d62913eda34336e721f6f1e432623f95a58b` |
| `OUTCOMES.csv` | `3dfd95063b5bca9a10d388497f2d9d029684ed28e948cff7551caf79e76077c2` |
| `PAIRED.csv` | `f0801a4ba55df7ef9c9af0de66f276581787b4764ad9d27627b410658074e5f6` |

## Errors and Dead Ends

The first DEV snapshot omitted a transitive import and exited before drawing data. A code-only snapshot from the recorded parent and the two unchanged implementation files passed the pinned-interpreter import check, then completed the DEV profile and final run.

## Current State

The frozen run completed. The implementation and tests are the verified Claude Code Opus 5.6 delivery. The 22 focused IA-SCHUR and I15 tests passed.

## Vigilance Points

Comparisons share nominal thresholds and use one Gaussian frame, one FIT and the derived cutoffs. Observed HOLD risk differs across arms and schedules. Pointwise intervals condition on this design and have no multiplicity correction.

## Recommendations

Retain the schedule-dependent results and observed HOLD risk in the synthesis. Continue with the fixed-direction IA-CENTER question.
