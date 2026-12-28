# F28-L14 calibration-realization sensitivity on W121

The registered comparison holds the frozen W121 fit and normalization fixed for odd JEPA8 and reconstruction8 with diagonal Page, a privileged known-zero input center and the predesignated positive orientation. The two independent calibration panels each use 512 bases per regime. Both sets of cutoffs score the same fresh 1,024 HOLD and 128 ALT bases per regime. The [design](DESIGN.json) defines the useful-loss endpoint and preserves the same scores and first-score clock across panels.

| Regime | Panel | HOLD alarms JEPA8 / reconstruction8 (of 1,024) | Before-offset hits JEPA8 / reconstruction8 (of 128) | Paired useful-loss difference, JEPA8 minus reconstruction8, ticks [95% interval] |
|---|---|---:|---:|---:|
| X2, primary | A | 37 / 46 | 41 / 54 | +10.70 [4.01, 17.40] |
| X2, primary | B | 46 / 43 | 49 / 53 | +5.34 [−1.81, 12.50] |
| CLEAN, secondary | A | 40 / 21 | 50 / 60 | +5.97 [−0.56, 12.50] |
| CLEAN, secondary | B | 60 / 21 | 54 / 56 | −0.26 [−6.48, 5.96] |

A positive loss difference favors reconstruction8 at the observed operating point. The primary X2 estimate favors reconstruction8 under both calibration panels, with a pointwise paired interval above zero for A only. The earlier W121 estimate was +7.95 ticks. The point estimate for X2 HOLD risk reverses between A and B. In CLEAN, the two loss point estimates also reverse and both intervals include zero. Shared evaluation paths make the contrasts conditional on each panel, with no independent evaluation replication across panels. The attained risks differ between arms and panels, so these results leave equal-risk ordering unresolved.

The audit replayed both calibration seals, the 12 [HOLD rows](HOLD.csv), the 24 [ALT rows](ALT.csv) and the [paired ranking table](ALT_RANKING.csv) from the frozen design, regenerated inputs and saved codes. The [ALT receipt](ALT.json) binds all three approved predecessors and the table digests.
