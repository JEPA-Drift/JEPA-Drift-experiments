# T1 K20 prediction and physical RMS

At nominal 5% and AR coefficient 0.3, the RMS loss reduction under QUARTER_X2 was larger after fitted residualization than on observed rows. The paired interaction was −16.48 days for Gaussian innovations and −6.63 days for GARCH-t7. These estimates use thresholds fitted to the perturbed null of each arm. Applying the CLEAN thresholds to the perturbed null gave a separate, large false-alarm difference between static and RMS preprocessing.

## Frozen design and access

The pilot crossed Gaussian and GARCH-t7 innovations with AR coefficients 0 and 0.3. Physical scale doubled a random quarter of noise coordinates from day 126. ALT added a raw-fixed innovation mean shift after its AR propagation, so the scale intervention affected covariance only. The mean direction, nuisance support and latent draws were shared across arms. The working arms crossed observed versus FIT-residual rows with RMS off versus on. Within each type of row, the RMS contrast shared the units, centering and G0 whitener.

Two offline oracle arms used the generator AR coefficient as their only extra input. Their maps were fitted on the clean FIT rows. They used the same observed-scale series, including the transition from an unscaled lagged row on the first perturbed day. Exact Gaussian J was 0.22314 in CLEAN and averaged 0.18198 conditional on the true scale under QUARTER_X2 in this cohort. The GARCH-t7 J values are Gaussian references.

Every background, coefficient and stratum had 128 independent CAL and 256 HOLD bases, with 64 sign-paired ALT bases per target cell. CAL estimated separate strict thresholds for each arm and stratum. ALT used its own stratum's threshold. The CLEAN threshold transfer to QUARTER_X2 was measured on HOLD. A cutoff specific to QUARTER_X2 presumes access to the stratum label.

## Nominal 5% at AR coefficient 0.3

Loss changes below are in days for the 125-day capped outcome. Each interval is pointwise 95%, calculated over independent bases after averaging both signs within a base, with design effect one at the base level.

| Innovations | Stratum | RMS on observed rows | RMS after fitted residualization | RMS-by-residualization interaction |
| --- | --- | --- | --- | --- |
| Gaussian | CLEAN | +2.45 [−0.93, +5.84] | −3.66 [−6.52, −0.79] | −6.11 [−9.97, −2.25] |
| Gaussian | QUARTER_X2 | −25.09 [−30.44, −19.74] | −41.57 [−47.49, −35.65] | −16.48 [−23.04, −9.93] |
| GARCH-t7 | CLEAN | −3.62 [−7.47, +0.22] | −5.36 [−9.54, −1.18] | −1.73 [−5.09, +1.62] |
| GARCH-t7 | QUARTER_X2 | −11.70 [−15.56, −7.83] | −18.33 [−23.27, −13.39] | −6.63 [−9.68, −3.59] |

| Innovations under QUARTER_X2 | Input | Matched HOLD alarms /256, off → on | CLEAN-cutoff HOLD alarms /256, off → on | Useful ALT alerts /128, off → on |
| --- | --- | --- | --- | --- |
| Gaussian | Observed | 5 → 5 | 171 → 5 | 13 → 82 |
| Gaussian | Fitted residual | 12 → 15 | 253 → 19 | 21 → 107 |
| GARCH-t7 | Observed | 8 → 1 | 106 → 4 | 7 → 48 |
| GARCH-t7 | Fitted residual | 8 → 11 | 177 → 12 | 7 → 59 |

In the perturbed worlds the fitted-minus-oracle capped-loss estimates were between 0 and +0.01 days across the two normalizers and backgrounds. The fitted coefficients were 0.30304 for Gaussian and 0.30063 for GARCH-t7. At AR zero, the oracle and observed arms coincided at every stored level. The small oracle comparison applies to this FIT and generator. Under scale, the matched HOLD risks for fitted residuals rose when RMS was turned on, while the CLEAN-cutoff transfer risks fell sharply. Each comparison retains its observed risk. T0 used a different FIT and whitening convention, so its contrast is a separate result.

[Runner](../../experiments/ia_day_innovation_run.py) [Design](t1_innovation_rms_k20/DESIGN.json) [FIT](t1_innovation_rms_k20/FITS.csv) [Calibration](t1_innovation_rms_k20/CALIBRATION.csv) [HOLD](t1_innovation_rms_k20/HOLD.csv) [ALT](t1_innovation_rms_k20/OUTCOMES.csv) [Working contrasts](t1_innovation_rms_k20/PAIRED.csv) [Oracle contrasts](t1_innovation_rms_k20/ORACLE_DIAGNOSTIC.csv)
