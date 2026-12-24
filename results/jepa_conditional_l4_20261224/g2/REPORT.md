# L4-G2 — Pair scans and joint covariance accumulation

## Design

The structural model uses 19 residual axes, with coordinates centered and scaled using the 600 FIT observations. Under the isotropic Gaussian null, a one-pair change at magnitude 0.6 and an eight-disjoint-pair change at magnitude 0.23293 have the same joint Gaussian KL of 0.223144 nats. The change is injected in the population frame. Each cell has 64 ALT bases with two signed versions. Cells share path draws, and the same bases are used across arms and calibration policies. CAL uses 128 bases and HOLD 256 bases with separate seed streams.

The fixed bank jointly scans windows of 16, 32 and 64 days. The two covariance norms include the diagonal contrast with the FIT second-moment reference. The spectral score takes the largest absolute eigenvalue. The correlation scores use off-diagonal standardized second moments about the FIT center. They separate correlation changes from local variance changes approximately in this setting, including windows that mix both sides of the scale intervention. MAX_PRODUCT and TOP8_PRODUCT use standardized deviations from FIT pair-product means. The Gaussian pair-window LR uses signed changes around the FIT covariance and includes the quadratic terms. It is a fitted working score. The G1 angular and sign banks share the same paths and get their own CAL thresholds.

Scoring starts on day 65. Full windows may use earlier observations, and each bank takes a strict first hit. ALT starts on day 126, useful first hits run through day 250, HOLD risk runs through day 375 and the loss cap is 125 days. CAL policy and attained risks are explicit. The nominal grid is 0.01, 0.025, 0.05 and exploratory 0.075. HOLD provides empirical risk coordinates for the frontier. The tabulated neighborhood around MAX_PRODUCT uses a fixed absolute tolerance of min(0.02, alpha/2) in each stratum. The screen uses `COMMON_NOMINAL_ONLY` labels throughout.

## CLEAN-only calibration

On the sparse break, the Gaussian working pair LR and the correlation maximum were the strongest point estimates in the observed-risk neighborhood of MAX_PRODUCT at nominal 0.05. On the equal-KL eight-pair break, the correlation Frobenius score was strongest in that neighborhood. The covariance norms and the top-eight product aggregation trailed the correlation Frobenius score in this cell. [CLEAN aggregates](CLEAN.csv)

| Score at nominal 0.05 | HOLD risk | ONE recall | ONE capped days | EIGHT recall | EIGHT capped days |
| --- | ---: | ---: | ---: | ---: | ---: |
| Max product | 5.08% | 53.12% | 98.10 | 10.16% | 119.41 |
| Covariance Frobenius | 5.47% | 4.69% | 122.37 | 4.69% | 122.35 |
| Covariance spectral | 7.42% | 7.03% | 120.86 | 7.81% | 120.97 |
| Top-eight product | 5.47% | 14.84% | 119.16 | 3.91% | 122.81 |
| Correlation Frobenius | 6.25% | 24.22% | 115.52 | 30.47% | 113.20 |
| Correlation maximum | 5.08% | 91.41% | 68.30 | 14.06% | 118.65 |
| Gaussian pair-window LR | 5.47% | 96.09% | 62.88 | 17.19% | 116.57 |
| Angular LR CUSUM | 2.34% | 84.38% | 87.91 | 8.59% | 122.15 |
| Sign LR CUSUM | 4.69% | 60.16% | 104.95 | 6.25% | 122.71 |

For the eight-pair cell at nominal 0.025, correlation Frobenius and MAX_PRODUCT both attained 3.52% HOLD risk. They recalled 22.66% and 5.47%, with losses of 117.12 and 121.16 days. Across the four CAL grid points, correlation Frobenius attained risks of 1.56%, 3.52%, 6.25% and 11.33%, with recalls of 11.72%, 22.66%, 30.47% and 39.06%. The corresponding Gaussian pair LR attained 0.78%, 3.12%, 5.47% and 5.47%, with recalls of 4.69%, 11.72%, 17.19% and 19.53%. Each pair of risk and recall coordinates was observed on independent HOLD and ALT paths at its CAL threshold. [CLEAN aggregates](CLEAN.csv)

Under an orthogonal rotation of both the fitted reference and the score coordinates, the covariance Frobenius and spectral trajectories agreed within 2.49e-14 and 4.62e-14 in absolute score on the recorded probe. The CLEAN run took 36.94 seconds. [CLEAN aggregates](CLEAN.csv)

## Composite calibration

The scale stratum raised the covariance norm cutoffs by factors of 1.85 and 2.44 at nominal 0.05. Both norms then recorded zero useful hits for the sparse break. The correlation Frobenius and correlation maximum cutoffs remained at their CLEAN values. The Gaussian pair-window LR cutoff rose from 11.70 to 11.91 and kept roughly 95% recall under scale on the sparse break. The correlation Frobenius score remained the strongest observed eight-pair point estimate on both strata at that nominal level. Each result uses its policy-specific cutoff and reports the associated HOLD risks. [Composite aggregates](COMPOSITE.csv)

| Score at nominal 0.05 | Composite cutoff | Binding stratum | HOLD risk CLEAN / scale | ONE recall CLEAN / scale | EIGHT recall CLEAN / scale |
| --- | ---: | --- | ---: | ---: | ---: |
| Max product | 9.7844 | Scale | 0.00% / 7.03% | 0.00% / 10.16% | 0.00% / 7.03% |
| Covariance Frobenius | 50.6111 | Scale | 0.00% / 4.30% | 0.00% / 0.00% | 0.00% / 0.00% |
| Covariance spectral | 46.6391 | Scale | 0.00% / 4.30% | 0.00% / 0.00% | 0.00% / 0.78% |
| Correlation Frobenius | 22.7534 | CLEAN | 6.25% / 5.47% | 24.22% / 24.22% | 30.47% / 31.25% |
| Correlation maximum | 4.5492 | Both | 5.08% / 5.08% | 91.41% / 91.41% | 14.06% / 14.06% |
| Gaussian pair-window LR | 11.9125 | Scale | 3.91% / 5.08% | 96.09% / 95.31% | 13.28% / 16.41% |
| Angular LR CUSUM | 11.9283 | Both | 2.34% / 2.34% | 84.38% / 81.25% | 8.59% / 8.59% |

At nominal 0.025, correlation Frobenius attained 3.52% HOLD risk and recalled 22.66% on the eight-pair break in each stratum. At nominal 0.05, its eight-pair capped loss was 113.20 days on CLEAN and 112.69 under scale. The full attained-risk curves remain separate by stratum. The composite run took 69.94 seconds. [Composite aggregates](COMPOSITE.csv)

## Non-isotropic factor and unknown rotation

The follow-up selected the score families from the initial exploratory G2 results and kept the G2 candidate grid fixed. The population has one factor of variance 7 and residual variances spanning 0.7 to 1.3. A fixed namespace-seeded orthogonal map rotates all 20 coordinates. FIT observes only the rotated paths. The leading FIT PC has an absolute alignment of 0.99727 with the factor and a 5.05 leading eigenvalue ratio. A separate variance detector monitors the fitted factor. The other scores operate on the 19 fitted residual coordinates.

A sparse correlation of 0.8 and eight disjoint correlations of 0.34625 produce the same observed Gaussian KL of 0.510826 nats. The fitted factor projection removed a mean 0.65% and 0.43% in the sparse and diffuse cells. The CLEAN evaluation used the original cohort counts and clock with a fresh namespace. At nominal 0.05, the correlation Frobenius score recalled 50.00% of the diffuse alternatives at 3.12% HOLD risk. MAX_PRODUCT recalled 3.12% at 3.91% HOLD risk. The sparse pair LR recalled 19.53% at 5.08% HOLD risk. The factor-variance control recorded zero useful hits for both residual alternatives and 1.95% HOLD risk. The CLEAN run took 8.58 seconds. [Factor CLEAN aggregates](FACTOR_CLEAN.csv)

In the composite experiment, scaling one observed coordinate after mixing changes correlations in the fitted residual frame. The scale stratum raised every cutoff at nominal 0.05. Correlation Frobenius moved from 23.01 to 27.99 and the pair LR moved from 11.08 to 27.76. All arms recorded zero useful CLEAN hits at the composite cutoffs. Under scale, correlation Frobenius recalled 27.34% of diffuse breaks at 9.77% HOLD risk, compared with MAX_PRODUCT at 5.47% recall and 3.91% HOLD risk. This is a material mismatch in observed risk. The aligned-coordinate scale result therefore has a narrower scope than the factor extension. The factor composite run took 15.98 seconds. [Factor composite aggregates](FACTOR_COMPOSITE.csv)

## Coordinate-wise GARCH with t7 innovations

The focused continuation tests the selected correlation maximum, correlation Frobenius and Gaussian pair-window LR against MAX_PRODUCT and the angular LR CUSUM. The generator is coordinate-wise GARCH(1,1) with parameters 0.05 and 0.90, unit-variance t7 innovations and 32 burn days. The aligned-coordinate intervention acts on the observed paths. The value 0.223144 nats is the matched Gaussian covariance proxy for ONE and EIGHT. The exact GARCH KL field is empty, and the pair-window and angular likelihoods are working scores. This uses fresh source-specific streams, the common 600 FIT rows, 128 CAL bases, 256 HOLD bases, and 64 ALT bases with two versions per base. The clock is unchanged from the Gaussian screen. [GARCH CLEAN aggregates](GARCH_CLEAN.csv) · [GARCH composite aggregates](GARCH_COMPOSITE.csv)

| Composite score at nominal 0.05 | Cutoff | Binding stratum | HOLD risk CLEAN / scale | ONE recall CLEAN / scale | EIGHT recall CLEAN / scale |
| --- | ---: | --- | ---: | ---: | ---: |
| Max product | 16.9338 | Scale | 0.78% / 5.08% | 0.00% / 4.69% | 0.00% / 8.59% |
| Correlation Frobenius | 23.1087 | Scale | 4.69% / 4.69% | 10.94% / 10.16% | 18.75% / 19.53% |
| Correlation maximum | 4.6887 | Both | 2.34% / 2.73% | 82.03% / 82.03% | 11.72% / 11.72% |
| Gaussian pair-window LR | 13.5849 | Scale | 3.52% / 6.25% | 87.50% / 85.16% | 7.03% / 10.94% |
| Angular LR CUSUM | 10.5480 | CLEAN | 7.42% / 7.42% | 82.03% / 80.47% | 14.06% / 14.06% |

The sparse correlation maximum retained its CLEAN-only cutoff under the composite policy. On the diffuse break, correlation Frobenius recalled 19.53% at 4.69% risk under scale, with 113.78 capped days. MAX_PRODUCT recorded 8.59% recall at 5.08% risk with 119.41 capped days. The CLEAN-only Gaussian pair LR recalled 87.50% of sparse breaks with 6.64% risk. Under the composite policy at nominal 0.025, the correlation maximum and pair LR both attained 1.56% CLEAN risk, with sparse recall of 78.91% and 74.22%. The CLEAN and composite runs took 27.63 and 51.11 seconds of wall time respectively. [GARCH CLEAN aggregates](GARCH_CLEAN.csv) · [GARCH composite aggregates](GARCH_COMPOSITE.csv)
