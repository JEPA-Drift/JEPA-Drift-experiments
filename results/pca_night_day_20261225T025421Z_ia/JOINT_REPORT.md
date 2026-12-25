# C1 K97 joint market and residual pilot

Independent NORM balancing restored sensitivity to the synthetic market shift in the raw joint bank. At nominal 5%, useful market alarms rose from 0 to 128 of 128 in CLEAN and from 2 to 127 of 128 in QUARTER_X2. The corresponding residual-target counts were 0 to 0 and 5 to 4. The balanced bank retained both channels and used one cutoff for their joint path maximum across both null strata.

## Frozen design

The pilot used the Gaussian factor source, seed `2026122901`, one clean FIT and a nuisance that doubled a random physical quarter starting on day 126. Scoring began on day 65, the drift began on day 126, the useful window ended on day 250, and HOLD covered the full 375-day epoch. NORM, CAL and HOLD used 128, 128 and 256 independent bases per stratum respectively. Each ALT target used 64 independent bases with paired shift signs. The two targets and nuisance strata shared corresponding ALT draws.

NORM divided the raw scalar market Page score and raw residual LR-JS score by 9.26583 and 38.59991 respectively. Each divisor was the larger of the two nominal 5% NORM stratum cutoffs, and QUARTER_X2 bound both. CAL separately set a common strict threshold for each arm from its epoch maxima. Spatial normalization used the full radius before selecting a block. All tested monitors used the clean FIT axes.

## Nominal 5% pilot results

| Arm | HOLD CLEAN /256 | HOLD QUARTER_X2 /256 | Market CLEAN /128 | Market QUARTER_X2 /128 | Sparse residual CLEAN /128 | Sparse residual QUARTER_X2 /128 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full raw | 0 | 2 | 0 | 5 | 0 | 4 |
| Full spatial | 0 | 8 | 2 | 7 | 2 | 5 |
| Full RMS | 15 | 23 | 4 | 128 | 52 | 42 |
| Joint raw | 0 | 2 | 0 | 2 | 0 | 5 |
| Joint raw with independent balancing | 0 | 6 | 128 | 127 | 0 | 4 |
| Joint spatial | 0 | 8 | 121 | 54 | 4 | 5 |
| Joint RMS | 13 | 21 | 128 | 128 | 45 | 37 |

Relative to the same unweighted raw bank, NORM balancing reduced 125-day capped market loss by 68.68 days in CLEAN (pointwise paired 95% interval 67.41 to 69.95) and 68.72 days in QUARTER_X2 (66.65 to 70.79). Balanced-minus-unweighted sparse residual loss changed by 0.00 days in CLEAN and +0.02 in QUARTER_X2 (−0.01 to +0.04). Paired intervals use the independent base as the unit, with both signs averaged within each base and design effect one at the base level. All useful balanced alarms on market ALT crossed first on the market channel. All four useful balanced alarms on scaled residual ALT crossed first on the residual channel. This attribution describes the first threshold crossing on a known simulation target.

The two raw-fixed targets had clean full population J = 0.22314. FIT PC1 aligned with the population market direction with cosine 0.99549. Under the nuisance the realized Gaussian generator J rose to 0.93863 for market and fell to 0.18542 for sparse residual. The paired comparisons operate within each target and stratum. The table compares a common nominal level with different observed HOLD risks. Joint RMS recovered more residual hits and had 21/256 scaled HOLD alarms, or 8.20%. The balanced raw bank's scaled HOLD risk was 6/256, or 2.34%. These results motivate holding the joint decision rule fixed while testing discrimination between a fitted market axis and a known factor direction independently of the clean energy budget.

The runner, thresholds, uncertainty, costs and first-crossing counts are available with the published aggregate outputs. [Runner](../../experiments/ia_day_joint.py) [Design](c1_joint_k97/DESIGN.json) [NORM](c1_joint_k97/NORM.csv) [Calibration](c1_joint_k97/CALIBRATION.csv) [HOLD](c1_joint_k97/HOLD.csv) [ALT](c1_joint_k97/OUTCOMES.csv) [Paired contrasts](c1_joint_k97/PAIRED.csv) [Crossings](c1_joint_k97/CROSSINGS.csv) [Frame](c1_joint_k97/FRAME.csv) [Cost](c1_joint_k97/COST.csv)
