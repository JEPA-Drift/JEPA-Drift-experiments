# R29-I01 | Noncommuting covariance after causal RMS

In the noncommuting frame, the full LR-JS metric reduced mean 125-tick capped loss for the low-variance direction in both FITs. The estimates were −1.566 and −1.949 days relative to diagonal LR-JS, and both pointwise 95% intervals were below zero. For the high-variance direction both intervals included zero. These comparisons condition on each frozen FIT and its calibrated cutoffs. [Paired contrasts](../../results/r29_ia/i01/PAIRED.csv)

## Geometry and design

The synthetic K20 reference had unequal covariance eigenvalues. The stress covariance from day 126 was \(\Sigma_0^{1/2} C_1 \Sigma_0^{1/2}\), with unit diagonal and four off-diagonal correlation pairs in \(C_1\). The normalized raw commutator was 0.0527. On separate DEV-null histories, the off-diagonal component had 94.2% and 96.1% of the Frobenius norm of the mean conditional covariance change after strictly lagged RMS and the FIT map. Its norm was 37.1% and 38.3% of the respective reference covariance norm. Both FITs cleared the preregistered 75% and 10% limits before calibration. [Design](../../results/r29_ia/i01/DESIGN.json) [Geometry](../../results/r29_ia/i01/GEOMETRY.csv) [Gate](../../results/r29_ia/i01/GATE.json)

The two positive-orientation mean shifts each delivered 14.2812 nats of generator KL over days 126–189 relative to their own frame's null. Generator covariance, frame, direction and onset enter the generator and offline diagnostics. The scores use frozen FIT parameters and causal rows. Each FIT, frame and metric used its own strict rank-488 cutoff from 512 CAL maxima, 1,024 HOLD bases and 256 ALT bases per direction. The two FITs are reported separately. [Generator information](../../results/r29_ia/i01/INFORMATION.csv) [CAL thresholds](../../results/r29_ia/i01/CALIBRATION.csv)

## Outcomes at attained risk

| FIT | Direction | Useful hits, diagonal / full out of 256 | Full minus diagonal 125-tick loss, days | Pointwise 95% paired interval |
|---|---|---:|---:|---:|
| 1 | Low variance | 10 / 14 | −1.566 | [−2.957, −0.175] |
| 2 | Low variance | 8 / 11 | −1.949 | [−3.474, −0.425] |
| 1 | High variance | 156 / 147 | −0.051 | [−2.319, +2.218] |
| 2 | High variance | 175 / 176 | −1.719 | [−4.096, +0.658] |

The useful window ends on day 189. The legacy loss also credits first alarms on days 190–250. With the 64-tick loss, the high-variance contrasts were −1.133 days [−1.952, −0.313] and −1.852 days [−2.640, −1.063]. In FIT 1, high-variance useful recall fell by 3.52 percentage points with the full metric despite its lower 64-tick loss. Diagonal and full HOLD crossings were 50 and 34 out of 1,024 in FIT 1, and 36 each in FIT 2. These are attained operating points at the same nominal level. [HOLD](../../results/r29_ia/i01/HOLD.csv) [First hits and losses](../../results/r29_ia/i01/OUTCOMES.csv) [Paired contrasts](../../results/r29_ia/i01/PAIRED.csv)

The audit matched 10 artifact and 29 source hashes, checked the CAL → HOLD → ALT sequence, and reconciled 24 ALT cells and 162 paired rows with their denominators and marginal means. A direct score-kernel comparison on eight sampled ALT bases checked strict crossings and both caps over 24 score paths. The pilot ran for 179.31 seconds with peak RSS of 220.06 MiB. [Status and artifact hashes](../../results/r29_ia/i01/STATUS.json) [Measured cost](../../results/r29_ia/i01/COST.csv) [Runner](../../experiments/r29_ia_i01.py)
