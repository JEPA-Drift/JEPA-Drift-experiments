# MI09 addendum: post-reference evidence

This synthesis extends the [reference stage](../../docs/sections/mechanism30_ia_statistics.md). The evidence is synthetic, and each comparison is exploratory.

## Reading rules

L64 is T−80 for a first alarm at ticks 81–144 and 64 otherwise, so an alarm at tick 144 ties with a miss. Positive loss differences favor the second arm. L64 intervals are paired, pointwise 95%. Risk equivalence means that the pointwise 90% score interval for the risk difference lies strictly inside ±1 percentage point (pp). HOLD and ALT results condition on the frozen cuts and any fit.

The two signs are averaged within each independent ALT base before forming paired contrasts. Secondary endpoints and sensitivity analyses provide pointwise comparisons.

## Width and prior

- **Reference.** PCA20 minus PCA8 gave L64 +5.312 [4.657, 5.967], with a 90% risk interval of [−0.370, 0.346] pp at fixed cuts. [ALT](mi02_reference/ALT_CONTRASTS.csv) · [HOLD](mi02_reference/HOLD_CONTRASTS.csv)
- **MI02 factorial, distinct CAL draw.** Ordinary-mean width contrasts met risk equivalence, with L64 differences of +5.34 to +5.40. Neither James–Stein (JS) width contrast established equivalence. All six interaction intervals included zero, which does not show that interaction is absent. Sources: [ALT](mi02_cross/ALT_CONTRASTS.csv), [HOLD](mi02_cross/HOLD_CONTRASTS.csv).
- **MI04.** Weighted minus isotropic mixture gave L64 −5.29 [−6.37, −4.22] for first-eight shifts, but +0.73 [−0.23, 1.69] for full-sphere shifts. Risk equivalence was established only for the prior comparison, not for the width comparisons. Sources: [ALT](mi04/ALT_CONTRASTS.csv), [HOLD](mi04/HOLD_CONTRASTS.csv).

## Independent replication and extensions

- **MI04-R and one-coordinate control.** The within-base interaction, D(full sphere) minus D(first eight), was +6.527 [6.067, 6.987] L64 ticks, with weighted-minus-isotropic components +1.276 and −5.251. The primary CAL_A risk interval [−1.013, −0.380] pp crosses the equivalence margin. CAL_B satisfies the criterion on the same evaluation paths. In the separate one-coordinate block, the coordinate maximum minus multiscale radial contrast was −6.543 [−7.809, −5.277] at equivalent observed HOLD risk. The first-eight allocation is fixed by design. Shift norm is held constant. The fixed-tick score calculation describes one window and includes paths with prior alarms. [MI04-R evidence](MI04_R_ARTICLE_FRAGMENT.md)
- **MI02 radial64.** Width 20 minus 8 gave +4.667 [4.136, 5.199] ticks for the fixed 64-row radial statistic and +5.555 [4.931, 6.179] for diagonal JS. Both width contrasts meet pointwise HOLD equivalence. Their paired interaction is −0.888 [−1.551, −0.225] for L64. Its L125 interval covers zero. [Loss contrasts](mi02_radial64/ALT_CONTRASTS.csv) · [HOLD](mi02_radial64/HOLD_CONTRASTS.csv)
- **MI02 and MI07 covariance.** At the 769-row reference, L64 width estimates span +5.856 to +5.999 across four metrics. The four risk intervals satisfy pointwise equivalence. The 48 fitted width contrasts over eight independent TRAIN draws and nested sizes 256, 769 and 4,096 are positive and meet the same criterion. The between-fit spread is descriptive because CAL, HOLD and ALT paths are reused. [Loss contrasts](mi02_mi07_covariance/ALT_CONTRASTS.csv) · [HOLD](mi02_mi07_covariance/HOLD_CONTRASTS.csv) · [Spread](mi02_mi07_covariance/ALT_CONTRAST_SPREAD.csv)
- **MI05 RMS and stratum oracle.** RMS minus original L64 is −1.343 [−1.589, −1.097] in the equal-weight raw-shift mixture, with equivalence in the two strata separately. Under offset nuisance and frozen cuts the same contrast is +1.162 [0.838, 1.485]. The oracle lowers clean L64 by 8.909 ticks as CLEAN HOLD risk rises from 0.171% to 4.944%, a mismatch. [Loss contrasts](mi05_nuisance_controls/ALT_CONTRASTS.csv) · [HOLD](mi05_nuisance_controls/HOLD_CONTRASTS.csv)

## Calibration and nuisance

- **MI05.** Nuisance HOLD risk was 29.340% at the clean cut, 9.576% at the mixture cut and 5.060% at the composite cut. The nuisance stratum binds. The mixture cut targets average risk under the mixture; the composite cut targets each stratum. The single-stratum Beta law does not apply to the composite cut. Sources: [bounds](mi05/POLICY_BOUNDS.csv), [HOLD](mi05/HOLD_RISK.csv).
- **MI07.** Two disjoint CAL draws gave risks of 5.005% and 4.321% on the same HOLD paths. This shows dependence on the cutoff draw; it is not another independent ALT replication. Sources: [HOLD](mi07/HOLD_RISK.csv), [theory](mi07/THEORY.csv).
- **MI08.** Fitted minus exact revealed-state scale gave a 90% risk interval of [−0.010, 0.419] pp, within the margin, and L64 +0.574 [0.256, 0.892]. Both are conditional on one FIT and one CAL draw. The rank guarantee is marginal over CAL given FIT. [Note](mi08/NOTE.md) · [ALT](mi08/ALT_CONTRASTS.csv) · [HOLD](mi08/HOLD_CONTRAST.csv)

## Theory and diagnostics

- **MI01** derives [theoretical Gaussian power and loss bounds](../../docs/sections/mechanism30_ia_theory.md).
- **MI03** found a covariant score gap of at most 2.14e−13, with shared-CAL results unchanged on the tested paths. These are [measured diagnostics](mi03/ALARM_CONTRASTS.csv) only.
- **MI06** concerns local linear access. Under true-center symmetry, reflection can increase access to an odd location score. It maps a purely even code aligned with a log-scale score to zero. Sequential outcomes require separate evaluation. [Note](mi06/NOTE.md)

## Challenge to the key claim

The estimated width cost concerns capped first-alarm loss for the stipulated first-axis shift, which both widths retain. The reference width comparison and the ordinary-mean factorial contrasts meet the risk margin, as do the separate radial64 and covariance controls. Neither JS width contrast in the factorial nor the MI04 width contrasts establish equivalence. The results describe these retained-direction synthetic shifts and the realized cuts.

## Adverse reading

The MI04-R primary CAL_A comparison leaves equivalence unestablished. The clean-only cutoff exceeds the nominal target in the nuisance stratum. The stratum oracle's CLEAN gain comes with a risk mismatch, and offset nuisance raises RMS loss. A change of CAL draw moved attained risk by 0.684 pp. In the separate revealed-state design, fitting the scale increased loss within the risk-equivalence margin.

## Scope

The amended synthetic experiments are complete. The measurements in this addendum cover the stated synthetic laws, clocks and comparators. Native reruns and prospective deployment risk remain outside their scope.
