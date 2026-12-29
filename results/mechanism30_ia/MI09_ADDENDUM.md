# MI09 addendum: post-reference evidence

This synthesis extends the [reference stage](../../docs/sections/mechanism30_ia_statistics.md). The evidence is synthetic, and each comparison is exploratory.

## Reading rules

L64 is T−80 for a first alarm at ticks 81–144 and 64 otherwise, so an alarm at tick 144 ties with a miss. Positive loss differences favor the second arm. L64 intervals are paired, pointwise 95%. Risk equivalence means that the pointwise 90% score interval for the risk difference lies strictly inside ±1 percentage point (pp). HOLD and ALT results condition on the frozen cuts and any fit.

## Width and prior

- **Reference.** PCA20 minus PCA8 gave L64 +5.312 [4.657, 5.967], with a 90% risk interval of [−0.370, 0.346] pp at fixed cuts. [ALT](mi02_reference/ALT_CONTRASTS.csv) · [HOLD](mi02_reference/HOLD_CONTRASTS.csv)
- **MI02 factorial, distinct CAL draw.** Ordinary-mean width contrasts met risk equivalence, with L64 differences of +5.34 to +5.40. Neither James–Stein (JS) width contrast established equivalence. All six interaction intervals included zero, which does not show that interaction is absent. Sources: [ALT](mi02_cross/ALT_CONTRASTS.csv), [HOLD](mi02_cross/HOLD_CONTRASTS.csv).
- **MI04.** Weighted minus isotropic mixture gave L64 −5.29 [−6.37, −4.22] for first-eight shifts, but +0.73 [−0.23, 1.69] for full-sphere shifts. Risk equivalence was established only for the prior comparison, not for the width comparisons. Sources: [ALT](mi04/ALT_CONTRASTS.csv), [HOLD](mi04/HOLD_CONTRASTS.csv).

## Calibration and nuisance

- **MI05.** Nuisance HOLD risk was 29.340% at the clean cut, 9.576% at the mixture cut and 5.060% at the composite cut. The nuisance stratum binds. The mixture cut targets average risk under the mixture; the composite cut targets each stratum. The single-stratum Beta law does not apply to the composite cut. Sources: [bounds](mi05/POLICY_BOUNDS.csv), [HOLD](mi05/HOLD_RISK.csv).
- **MI07.** Two disjoint CAL draws gave risks of 5.005% and 4.321% on the same HOLD paths. This shows dependence on the cutoff draw; it is not another independent ALT replication. Sources: [HOLD](mi07/HOLD_RISK.csv), [theory](mi07/THEORY.csv).
- **MI08.** Fitted minus exact revealed-state scale gave a 90% risk interval of [−0.010, 0.419] pp, within the margin, and L64 +0.574 [0.256, 0.892]. Both are conditional on one FIT and one CAL draw. The rank guarantee is marginal over CAL given FIT. [Note](mi08/NOTE.md) · [ALT](mi08/ALT_CONTRASTS.csv) · [HOLD](mi08/HOLD_CONTRAST.csv)

## Theory and diagnostics

- **MI01** derives [theoretical Gaussian power and loss bounds](../../docs/sections/mechanism30_ia_theory.md).
- **MI03** found a covariant score gap of at most 2.14e−13, with shared-CAL results unchanged on the tested paths. These are [measured diagnostics](mi03/ALARM_CONTRASTS.csv) only.
- **MI06** concerns local linear access. Under true-center symmetry, reflection can increase access to an odd location score. It maps a purely even code aligned with a log-scale score to zero. Sequential outcomes require separate evaluation. [Note](mi06/NOTE.md)

## Challenge to the key claim

The candidate claim is that added width delays useful alarms at matched risk. The endpoint supports only higher capped loss, not longer delay among detections. Matched risk holds only pointwise, for the reference and ordinary-mean contrasts, and not for the later JS or MI04 width contrasts. The reference shift lies on the first axis, inside both nested widths, so the 12 extra coordinates carry no signal; shifts outside the narrow subspace could reverse the ordering. No native exposure was tested. The defensible claim is therefore a width cost for these retained-direction synthetic shifts.

## Adverse reading

The JS width contrasts lack established risk equivalence. The weighted prior's gain was not established on the full sphere. The clean-only cutoff exceeded the nominal target in the nuisance stratum. A change of CAL draw moved attained risk by 0.684 pp, and fitting the scale increased loss within the risk-equivalence margin.

## Not measured

Omitted are the MI02 dedicated radial sequential and estimated-covariance comparisons, the MI04 one-coordinate law, the MI05 RMS and oracle extensions, the MI07 training-size comparison, and native evidence. No universal claim about JEPA or width follows.
