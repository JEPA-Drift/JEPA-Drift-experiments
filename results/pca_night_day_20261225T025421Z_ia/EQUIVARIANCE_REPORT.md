# Transform order and equivariance at K20

This Gaussian pilot applied one fixed diagonal map with positive scales from 0.25 to 4, and one fixed orthogonal rotation, to the FIT-scaled returns and their reference mean. Each transformed frame used frozen or refitted coordinate units and refitted the same covariance estimator on its FIT rows. Every frame received the same noise and target draws. The random-quarter doubled-scale nuisance was applied in the original coordinates and carried into each frame. Invertible transforms preserved the exact Gaussian KL within each stratum. Its mean at onset was 0.22314 nats in CLEAN and 0.18082 nats in NUISANCE. [Design](f2_equivariance_k20/DESIGN.json) [FIT diagnostics](f2_equivariance_k20/FRAMES.csv) [Outcomes](f2_equivariance_k20/OUTCOMES.csv)

## Score paths

All eight declared identities held on 16 separate DEV_ALT bases with both shift signs. The maximum absolute gap was 2.06 × 10⁻¹³ at tolerance 10⁻⁹. Refitting coordinate units canceled the diagonal map in both complete pipelines. With frozen units the static pipeline was invariant to rotation under the rotation-equivariant covariance estimator and the inner-product score. For the mechanism checks, transporting the fitted map along with the physical-coordinate RMS preserved the original score paths. The held-map diagonal cancellation assumes the RMS floor is inactive. The three exact complete-pipeline contrasts also had identical useful recall, capped loss and HOLD risk in both evaluation strata. [Exact identities](f2_equivariance_k20/EXACT_IDENTITIES.csv) [Paired contrasts](f2_equivariance_k20/PAIRED.csv)

Using the original RMS divisors after whitening changed the score path by up to 29.31 units. Recomputing coordinate RMS after rotation while transporting the fitted map produced a gap up to 23.02. These diagnostics measure the effect of operation order or choice of RMS coordinates on the tested paths. [Empirical gaps](f2_equivariance_k20/EMPIRICAL_GAPS.csv)

## Dynamic arm at nominal 5% under the scaled nuisance

Each frame and arm used one strict composite cutoff calculated from 256 CAL bases per stratum. The table compares each transformed dynamic arm with the original on 256 paired ALT bases, each with two signs. The original had 374 useful first hits out of 512 and 13 HOLD alarms out of 512. Intervals are pointwise over bases conditional on the FIT draw and CAL cutoffs. [Calibration](f2_equivariance_k20/CALIBRATION.csv) [HOLD](f2_equivariance_k20/HOLD.csv) [Outcomes](f2_equivariance_k20/OUTCOMES.csv) [Paired contrasts](f2_equivariance_k20/PAIRED.csv)

| Frame | Useful first hits / 512 | HOLD alarms / 512 | Change in capped loss, days (95% interval) |
| --- | ---: | ---: | ---: |
| Diagonal, refitted units | 374 | 13 | 0.00 [0.00, 0.00] |
| Diagonal, frozen units | 77 | 17 | +31.13 [27.91, 34.35] |
| Rotation, refitted units | 90 | 16 | +30.05 [27.05, 33.06] |
| Rotation, frozen units | 115 | 20 | +27.74 [24.62, 30.86] |

The empirical complete-pipeline contrasts include the induced changes to the fitted map and scoring units. They measure performance at the same nominal level and the attained risks shown. The scope is one rotation, one diagonal map and one FIT draw.
