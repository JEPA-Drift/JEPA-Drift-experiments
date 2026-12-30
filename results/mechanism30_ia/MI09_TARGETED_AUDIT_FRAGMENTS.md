# MI09 targeted audit fragments for the paper

These paragraphs supplement the [published MI04-R fragment](MI04_R_ARTICLE_FRAGMENT.md). They report post hoc audits of completed experiments. No threshold was changed, and all intervals are pointwise and conditional on the published cuts.

## Methods: direction contrasts within each scan

We ask how much each scan's L64 loss changes when the shift direction is drawn from the full 26-coordinate sphere instead of the sphere of the first eight coordinates. In MI04-R, L64 equals T − 80 for a first alarm T in ticks 81 to 144, and 64 otherwise. For each base we average the plus and minus paths, then subtract the first-eight loss from the full-sphere loss of the same scan. A positive contrast means a higher loss under the full-sphere law. Intervals are 95% paired t intervals with one value per base.

These within-scan contrasts are post hoc. They differ from the MI04-R primary estimand, which was fixed before scoring: the CAL_A interaction, defined as the full-sphere minus first-eight change in the weighted-minus-isotropic loss. The interaction equals the weighted contrast minus the isotropic contrast. The original MI04, CAL_A and CAL_B are reported separately and never pooled. CAL_A and CAL_B share the same ALT bases, so their agreement is not independent replication.

## Methods: why the isotropic scan is a reference

With known centre, identity covariance and an isotropic prior, each window score depends on the window sum only through its norm. Applying one orthogonal rotation to the whole path, noise and shift together, preserves every window norm. It therefore preserves the whole scan and its strict first alarm at any fixed cut.

Independent isotropic Gaussian noise has the same law after rotation. Two shifts of equal norm and equal timing therefore give the isotropic scan the same alarm law, whatever their directions. Its expected L64 contrast between the two direction laws is zero.

The equality is distributional. Adding different shifts to the same unrotated noise pairs the paths by base and can produce different alarm ticks. Rotations that mix the first eight coordinates with the others can change the weighted score. See the [score derivation and coupling](MI04_ISOTROPIC_PROOF.md).

## Results: direction contrasts

| L64 ticks, full sphere − first eight (95% CI) | Bases | Weighted scan | Isotropic scan | Weighted − isotropic |
|---|---:|---:|---:|---:|
| Original MI04 | 256 | +5.969 [+5.118, +6.820] | −0.051 [−0.614, +0.512] | +6.020 [+4.977, +7.062] |
| MI04-R, CAL_A | 1,024 | +6.587 [+6.155, +7.019] | +0.060 [−0.228, +0.347] | +6.527 [+6.067, +6.987] |
| MI04-R, CAL_B sensitivity | 1,024 | +6.598 [+6.167, +7.029] | +0.038 [−0.255, +0.330] | +6.560 [+6.099, +7.021] |

At the CAL_A cut, the weighted scan's mean loss was 6.587 ticks higher under the full-sphere law than under the first-eight law. The three isotropic intervals each included zero. The [audit table](mi04_replay_audit/LAW_COST.csv) places the estimated interaction almost entirely in the weighted scan. The CAL_A value in the last column is the predeclared primary result.

The weighted contrast measures dependence on direction within one scan. It does not show which scan is better under either law; the published fragment reports those comparisons. Access to the first eight coordinates is a design prior that matches the first-eight law. It was not learned by the detector.

## Results: paired false-alarm risk in MI04 and MI04-R

Risk differences are weighted minus isotropic, with asymptotic, pointwise Tango intervals and a ±1-point equivalence margin. At the CAL_A cuts, the [published paired counts](mi04_replay_audit/PUBLISHED_HOLD_CONTRASTS.csv) give −0.696 percentage points, with 90% interval [−1.013, −0.380]. The interval crosses the −1-point margin. Risk equivalence remains unestablished.

The CAL_B difference was −0.348 points [−0.661, −0.035], inside the margins. This is a sensitivity reading on the same HOLD paths, and it does not replace the CAL_A result. The original MI04 difference was −0.220 points [−0.847, +0.406], also inside the margins, in a separate exploratory analysis.

## Results: paired risk estimates for MI05 and MI02

Two further audits estimate differences in HOLD alarm risk at the published cuts. Each uses its own set of 16,384 independent bases and a 95% paired t interval. In MI05, marginal past-RMS normalization minus no normalization gave +0.372 percentage points, with 95% interval [+0.238, +0.506]. Each base contributes one paired value averaged over the two strata. See the [MI05 estimate](paired_risk_audit/MI05_ESTIMATE.csv).

In MI02, the interaction is the change in radial-scan risk from width 8 to width 20 minus the same change for the JS scan. It was −0.970 percentage points, with 95% interval [−1.462, −0.479]. The audit uses the published paired histogram for that interaction. See the [MI02 estimate](paired_risk_audit/MI02_ESTIMATE.csv).

The MI05 and MI02 tables also contain 90% bands. These are descriptive, and equivalence was not assessed in either audit.

The findings are limited to these experiments and their published cuts. They do not address native data.
