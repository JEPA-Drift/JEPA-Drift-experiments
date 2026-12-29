# MI04-R: does the direction law change the value of a weighted prior?

The primary interaction was fixed before scoring. The fresh replication and both exploratory blocks are documented in [the frozen design](mi04_replication/DESIGN.json).

## Question and conditions

Two Gaussian-mixture scans watch the same 26-coordinate path. Both spend a prior trace of .25. The weighted scan places .8 of it on the first eight coordinates; the isotropic scan spreads it evenly, which leaves 8/26 there. We ask whether the weighted scan's advantage in detection loss depends on where the shift points.

The answer is limited to this synthetic law:

- Ticks are independent N(0, I₂₆) with known centre and scale. Nothing is fitted, so estimated covariance and native data are outside the claim.
- Each path has 180 ticks. Scores count from tick 65, and a shift of norm .5 is added at ticks 81 to 144.
- Under the first-eight law the direction is uniform on the unit sphere of the first eight coordinates. Under the full-sphere law it is uniform on the unit sphere in all 26. The two directions of a base are independent of each other and of its noise.
- Access to the first eight coordinates is a design prior, not something a detector learned.
- Each scan takes the maximum over windows of 16, 32, 64 and 128 ticks, current tick included. That maximum is a calibrated scan statistic, not a likelihood ratio.
- Each path has one first alarm, strictly above a frozen cutoff, with no restart.

## Effect definitions

For a first alarm T, L64 equals T − 80 when T lies in 81 to 144 and 64 otherwise. Early alarms, late alarms and misses therefore all cost 64, the same as an alarm on the last target tick. L125 keeps the delay inside the target and charges 125 otherwise. Useful probability is the chance that T lies in the target. None of these is a conditional delay or an average run length.

Within each base and law we first average the plus and minus paths, then form

> D(law) = loss of the weighted scan − loss of the isotropic scan.

The only primary estimand is the L64 interaction, formed within base:

> D(full sphere) − D(first eight).

A negative D favours the weighted scan. A positive interaction means that the weighted scan does relatively worse under the full-sphere law than under the first-eight law. It does not say which scan is better under either law, so both components are reported. For useful probability the signs reverse.

The interval is a pointwise 95% paired t interval with one value per independent base. Signs, laws and calibration draws reuse bases and do not add to the sample size.

## Calibration and false alarms

Each cutoff is the order statistic of rank n + 1 − ⌊.05(n + 1)⌋ among n independent null-path maxima. This bounds the false-alarm probability by ⌊.05(n + 1)⌋/(n + 1), averaged over calibration draws, separately for each scan. It is not a guarantee for one realized cutoff or for several scans together.

CAL_A is primary. CAL_B repeats the calibration with fresh paths and reuses the same HOLD and ALT paths. It shows sensitivity to one other calibration draw; it is not an independent replication and is never pooled. All HOLD and ALT intervals are conditional on the cutoffs used.

On 16,384 common HOLD paths, CAL_A gave 4.468% risk for the weighted scan and 5.164% for the isotropic scan. Their paired difference was −0.696 percentage points, with 95% Tango interval [−1.074, −0.320] and 90% interval [−1.013, −0.380]. The counts were 294 both, 438 weighted only, 552 isotropic only and 15,100 neither. Equivalence remains unestablished because the 90% interval extends beyond the −1-point margin. CAL_B gave 4.517% and 4.865% risk, with a paired 90% interval of [−0.661, −0.035] points inside both margins. The two readings had adequate discordance under the declared threshold. CAL_A retains primary status. See the [paired risk table](mi04_replication/PRIMARY_HOLD_CONTRASTS.csv).

## Primary result

The preferred tier used 16,384 bases per CAL draw, 16,384 common HOLD bases and 1,024 common ALT bases.

| Weighted − isotropic | L64 ticks (95% CI) | L125 ticks (95% CI) | Useful probability points (95% CI) |
|---|---:|---:|---:|
| D(first eight), CAL_A | −5.251 [−5.767, −4.736] | −19.697 [−21.276, −18.119] | +23.682 [+21.618, +25.745] |
| D(full sphere), CAL_A | +1.276 [+0.819, +1.733] | +8.871 [+7.356, +10.386] | −12.451 [−14.382, −10.521] |
| Interaction, CAL_A | +6.527 [+6.067, +6.987] | +28.568 [+26.902, +30.235] | −36.133 [−38.472, −33.794] |
| Interaction, CAL_B sensitivity | +6.560 [+6.099, +7.021] | +28.750 [+27.055, +30.445] | −36.377 [−38.762, −33.992] |

The [signed partitions](mi04_replication/PRIMARY_ALT_PARTITION.csv) record early, useful, late, missed and invalid outcomes. The interaction estimates describe the realized cutoffs under each calibration.

## Fixed window at tick 144

At tick 144 the 64-tick window covers exactly the target. If a share r of the shift's squared norm lies in the first eight coordinates, the expected score gap, weighted minus isotropic, is −2.03268435 + 3.71552975 r. The gap is zero near r = .547, equals 1.683 at r = 1 and averages −.889 under the full-sphere law, whose mean share is 8/26. These are derived values, not simulation results.

The [observed gaps](mi04_replication/PRIMARY_ALT_FIXED144_GAP.csv) were +1.683 under first-eight shifts and −0.871 under full-sphere shifts. The latter had mean realized share .3127 and a conditional expected gap of −0.871. At the CAL_A cuts, the weighted and isotropic scores exceeded their cutoffs 823 and 365 times under first-eight shifts, and 184 and 391 times under full-sphere shifts, out of 2,048 signed paths per arm and law. The [fixed-window counts](mi04_replication/PRIMARY_ALT_FIXED144.csv) include paths that had already alarmed. First-alarm loss depends on the cutoffs, all windows and the path over time.

## One shifted coordinate

A separate block moves one uniformly chosen coordinate by ±.5. It has its own calibration, HOLD and ALT streams and fixed counts of 2,048, 4,096 and 256 whatever the primary tier. It compares the two mixtures, a coordinate-maximum scan and a radial scan in 26 coordinates. The coordinate maximum is a simple reference with no optimality claim.

| L64 difference (95% CI) | All | Coordinate 1–8 | Coordinate 9–26 |
|---|---|---|---|
| Bases (realized weight) | 256 (100%) | 67 (26.17%) | 189 (73.83%) |
| Weighted − isotropic | +0.357 [−0.573, +1.287] | −5.970 [−7.975, −3.965] | +2.601 [+1.759, +3.442] |
| Coordinate maximum − radial | −6.543 [−7.809, −5.277] | −5.776 [−8.003, −3.549] | −6.815 [−8.347, −5.283] |

The strata have design weights 8/26 and 18/26. These comparisons are exploratory. The paired whole-path HOLD risk intervals were within ±1 point for both contrasts in this block. For the coordinate maximum versus radial comparison, the risks were 4.321% and 4.468% and the 90% interval for their difference was [−0.831, +0.537] points. See the [risk table](mi04_replication/COORDINATE_HOLD_CONTRASTS.csv) and [loss table](mi04_replication/COORDINATE_ALT_CONTRASTS.csv).

## Fixed first-eight shares

An exploratory stage sets r to 0, 8/26, .5, .8 and 1, with uniform block directions reused across r. On 256 fresh bases at the CAL_A cutoffs, the weighted-minus-isotropic L64 differences were +3.309, +0.969, −0.854, −3.473 and −5.785 ticks, respectively. See the [paired intervals](mi04_replication/SHARE_ALT_CONTRASTS.csv). The r = 8/26 arm fixes the share. Under the full-sphere law the share varies from base to base around that mean.

## Limits

The positive interaction is specific to the stated synthetic law, clock, priors and realized cuts. The paired risks meet the equivalence criterion for CAL_B sensitivity. The primary CAL_A reading remains unestablished. The earlier MI04 results remain a separate exploratory analysis.
