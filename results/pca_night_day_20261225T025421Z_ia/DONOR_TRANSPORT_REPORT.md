# Synthetic donor dependence and RMS at K20

The pilot compared iid whole-row resampling and circular 16-day blocks from the same 4,096-day synthetic coordinatewise GARCH-t7 donor. The two rules share the same one-day distribution conditional on that donor. A separate GARCH-t7 draw supplied the common FIT mean, units and G0 map. The runs share target supports, shifts and a keyed index stream per base. Block and iid paths can differ on a given day. The strong residual shift energy is a Gaussian reference in the generating population covariance. [Design](p5_donor_transport_k20/DESIGN.json) [Sources](p5_donor_transport_k20/SOURCES.csv)

## Dependence and detection

The lag-one autocorrelation of squared latent coordinates was 0.0913 [0.0864, 0.0962] with blocks and −0.0013 [−0.0027, 0.0001] with iid rows. The block value was close to the conditional lag-one expectation of 0.0909. At lag 16 the estimates were −0.0004 and 0.0003, with both intervals including zero. The design records within-day cross-sectional quantiles for both rules and the donor. [Lag diagnostics](p5_donor_transport_k20/SQUARE_DEPENDENCE.csv) [Marginal diagnostics](p5_donor_transport_k20/CROSS_SECTION.csv)

Each rule and arm used a strict composite cutoff calculated from 256 CAL bases per stratum. The table shows dynamic minus static at fixed G0 and nominal 5%. Each contrast averages the two shift signs within each of 256 paired ALT bases. HOLD counts cover 512 independent paths per stratum. [Calibration](p5_donor_transport_k20/CALIBRATION.csv) [HOLD](p5_donor_transport_k20/HOLD.csv) [Outcomes](p5_donor_transport_k20/OUTCOMES.csv) [Paired RMS contrasts](p5_donor_transport_k20/PAIRED.csv)

| Resampling | Stratum | Capped-loss change, days (pointwise 95% interval) | HOLD alarms, static to dynamic / 512 | Useful first hits, static to dynamic / 512 |
| --- | --- | ---: | ---: | ---: |
| Blocks | Clean | −18.32 [−20.32, −16.31] | 0 to 9 | 9 to 269 |
| Blocks | Quarter ×2 | −7.80 [−9.70, −5.90] | 17 to 9 | 57 to 178 |
| IID rows | Clean | −42.78 [−45.07, −40.49] | 0 to 13 | 13 to 443 |
| IID rows | Quarter ×2 | −29.40 [−32.29, −26.51] | 24 to 19 | 74 to 371 |

With blocks, the RMS reduction in capped loss was smaller by 24.47 days [21.37, 27.57] on clean paths and 21.61 days [18.21, 25.00] under the scale nuisance. The comparison holds the donor and FIT fixed, changes the serial resampling rule and recalibrates each score. The intervals condition on this donor, FIT draw and realized CAL cutoffs. [Paired resampling contrasts](p5_donor_transport_k20/RESAMPLING.csv)
