# F15-R exploratory synthetic pilot

## Decision

The prespecified EWMA contrast missed both continuation gates. At baseline correlation 0.4, weak conditional Gaussian KL, and a twofold scale increase on axis 2, EWMA reduced capped loss by 2.754 days and increased useful recall by 6.25 percentage points relative to ANGULAR_FIT. The improvement gates were 5 days or 10 percentage points. The attained HOLD risk difference was 2.148 points, with a paired 90% interval of [1.319, 3.481] points. The four paired intervals for this comparison each extend beyond the ±1 point comparability margin. The interpretation is `COMMON_NOMINAL_ONLY`. Reevaluation and D1 follow-up were not admitted.

## Primary comparison

| Arm | HOLD risk, days 65–375 | Useful recall | Mean capped loss, days | Mean useful delay, days |
|---|---:|---:|---:|---:|
| ANGULAR_FIT | 6/512 (1.17%) | 33/256 (12.89%) | 119.77 | 84.45 |
| SIGN_FIT | 12/512 (2.34%) | 46/256 (17.97%) | 116.72 | 78.91 |
| ANGULAR_EWMA | 17/512 (3.32%) | 49/256 (19.14%) | 117.02 | 83.31 |
| KENDALL64 | 27/512 (5.27%) | 106/256 (41.41%) | 112.31 | 94.35 |

The 256 ALT trajectories are two directions on each of 128 independent bases. Paired inference averages the directions within base. The approximate 95% interval for EWMA minus angular FIT capped loss is [−4.071, −1.437] days. The corresponding recall interval is [+2.81, +9.69] points. Kendall has the highest useful recall in this cell alongside the highest attained HOLD risk among the four deployable arms. The maximum deployable HOLD rate across both baselines and all strata was 5.66%, below the 7% alert. `ORACLE_STATE` is a privileged diagnostic.

## Calibration and clock

Distinct marginal GARCH states generate bivariate Gaussian paths. The target changes the conditional innovation correlation on day 126. Nuisances act after generation. FIT, DEV, NORM, CAL, HOLD and ALT use distinct random keys. CAL uses 256 maxima per stratum and the strict rank-245 cutoff. The composite threshold is the largest of the four stratum cutoffs. The negative offset binds both primary-arm cutoffs at baseline correlation 0.4. The score starts on day 65. Useful first alarms fall on days 126–250. Prealarms, late alarms and absent alarms incur the full 125-day loss.

The DEV run passed 27 of 27 checks. The synthetic pilot completed at 00:01:29 UTC on 2026-12-21, using namespace `202612202248252`, seed `20261220` and FIT ID `2`. Its recorded service runtime was 20.695 seconds. The first runner SHA-256 is `ac3911e56efe608eb7e907236cbd85bd1c3ecec740734d0f53dfd41b78529dce`.

## Replay and release scope

The corrected runner replayed the same FIT and cohorts at 03:05:57 UTC, preserving all first hits, paired contrasts and shared aggregate values exactly. Its SHA-256 is `856ca988bbf1d87467cda6438407bc2f10a7c36e979fb170d5575452685fe608`. The replay added category counts, conditional delays and the binding CAL stratum. Tied binding strata are listed, with the first declared stratum recorded as the primary binding stratum. The corrected [RISK.csv](RISK.csv) and [OUTCOMES.csv](OUTCOMES.csv) include these fields. [PAIRED.csv](PAIRED.csv) and [DESIGN.json](DESIGN.json) are byte-identical across runs. [COST.csv](COST.csv) records the first run.

The authorized follow-on correction treats D1 `sessions` and `complete_observations` as post-embargo counts. The metadata-only validator accepted the pinned public inventory and returned an identical CSV. It confirmed 438 complete HOLD sessions, one disjoint epoch and 64 overlapping starts, with no reads of the date array or return panel. The final source change was confined to this inventory check and its tests. The synthetic decision stands. The native and donor-conditional gates did not admit runs.
