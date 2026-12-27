# C15 | RMS and fixed Schur interaction

The four banks cross strictly lagged physical RMS with the addition of a fixed Schur market channel. All share frozen FIT centring and static geometry. Within either RMS setting, the Schur-on bank adds one score to the two unchanged marginal and residual components. The Gaussian K20 design uses quarter-scale nuisance from day 96, 126 or 158 and a mean shift from day 126. Each cutoff is the highest of three strict 5% CAL cutoffs based on 512 bases per schedule. BEFORE binds both RMS-off cutoffs at 23.81128. AFTER binds both RMS-on cutoffs at 7.39264. [Design](../../results/dec27_ia/c15_rms_schur_pilot/DESIGN.json) [Calibration](../../results/dec27_ia/c15_rms_schur_pilot/CALIBRATION.csv)

| Nuisance start | HOLD crossings / 1,024 RMS off, Schur off | RMS off, Schur on | RMS on, Schur off | RMS on, Schur on |
|---|---:|---:|---:|---:|
| Day 96 | 61 | 61 | 48 | 49 |
| Day 126 | 53 | 53 | 46 | 47 |
| Day 158 | 47 | 47 | 56 | 57 |

With the earlier nuisance, HOLD prealarms were 1, 1, 13 and 13 in table order. The Schur-by-RMS difference of differences in any HOLD crossing was +1/1,024 in each schedule. [HOLD](../../results/dec27_ia/c15_rms_schur_pilot/HOLD.csv) [Paired HOLD contrasts](../../results/dec27_ia/c15_rms_schur_pilot/HOLD_CONTRASTS.csv)

| Target and nuisance start | Useful hits / 256 RMS off, Schur off | RMS off, Schur on | RMS on, Schur off | RMS on, Schur on |
|---|---:|---:|---:|---:|
| MARKET, day 96 | 78 | 80 | 243 | 243 |
| MARKET, day 126 | 68 | 71 | 256 | 256 |
| MARKET, day 158 | 69 | 71 | 255 | 255 |
| MIXED, day 96 | 15 | 15 | 236 | 236 |
| MIXED, day 126 | 10 | 10 | 246 | 246 |
| MIXED, day 158 | 7 | 7 | 244 | 245 |

Each ALT cell has 128 bases and two signed paths per base. In the day-96 schedule both RMS-on arms had 12 ALT prealarms per target. The remaining arms and schedules had zero. RMS yielded the largest useful-recall differences among these complete pipelines. Its day-158 HOLD risk was higher than in the RMS-off arms. [Signed and pooled outcomes](../../results/dec27_ia/c15_rms_schur_pilot/OUTCOMES.csv)

The interaction is the Schur-on minus Schur-off change with RMS, minus the same change without RMS. All six pointwise recall intervals include zero. The largest estimated recall interaction in magnitude is −1.17 percentage points for synchronous MARKET, with interval [−2.49, 0.14]. For MIXED with day-158 nuisance, the capped-loss interaction is −0.098 days, with interval [−0.185, −0.011]. The other five capped-loss intervals include zero. The intervals condition on the realized FIT and CAL and average signs within each base. These factorial comparisons describe synthetic pipelines at a common nominal level and the attained risks listed above. [Paired ALT contrasts](../../results/dec27_ia/c15_rms_schur_pilot/ALT_CONTRASTS.csv)
