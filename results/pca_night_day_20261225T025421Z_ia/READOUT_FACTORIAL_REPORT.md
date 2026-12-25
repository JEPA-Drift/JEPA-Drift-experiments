# Representation and readout factorial at K20

The synthetic pilot crossed the full 20-axis identity with the eight-axis FIT PCA and seeded random projections. Each representation used a mean scan, a scan of FIT-standardized squared norms and a causal directional score. The directional score also uses a different accumulation rule. The location shift and covariance interventions act on the same residual support and share base noise at equal full-space Gaussian KL of 0.22314 nats per day. Each target has 256 bases with two interventions per base. A cutoff from 256 independent CAL paths serves both targets and the independent 512-path HOLD cohort at each arm and nominal level. Scoring starts on day 65, with target onset on day 126 and useful alarms through day 250. [Design](b1_readout_factorial_k20/DESIGN.json) [Calibration](b1_readout_factorial_k20/CALIBRATION.csv)

## Nominal 5% operating points

| Representation | Readout | HOLD alarms / 512 | Location useful / 512 | Location capped loss, days | Covariance useful / 512 | Covariance capped loss, days |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Identity | Mean | 37 | 502 | 81.26 | 6 | 124.73 |
| Identity | Energy | 40 | 38 | 120.59 | 466 | 64.49 |
| Identity | Directional | 20 | 489 | 67.93 | 14 | 123.79 |
| PCA | Mean | 47 | 348 | 96.46 | 15 | 123.35 |
| PCA | Energy | 14 | 10 | 123.99 | 227 | 104.32 |
| PCA | Directional | 27 | 261 | 99.39 | 16 | 122.72 |
| Random | Mean | 36 | 360 | 95.53 | 17 | 123.87 |
| Random | Energy | 23 | 22 | 122.60 | 240 | 100.55 |
| Random | Directional | 40 | 322 | 92.94 | 26 | 122.56 |

For identity, switching from mean to energy changed capped loss by +39.33 days for location [36.83, 41.83] and −60.25 days for covariance [−61.93, −58.56]. HOLD alarms rose from 37 to 40. Switching to energy also improved the covariance endpoint within PCA by 19.04 days and within random projection by 23.32 days, with distinct achieved HOLD risks. Intervals are pointwise over paired bases, with the two interventions averaged per base. [HOLD](b1_readout_factorial_k20/HOLD.csv) [Location](b1_readout_factorial_k20/LOC.csv) [Covariance](b1_readout_factorial_k20/SHAPE.csv) [Paired location contrasts](b1_readout_factorial_k20/PAIRED_LOC.csv) [Paired covariance contrasts](b1_readout_factorial_k20/PAIRED_SHAPE.csv)

## Matched dimension and retained information

The full map conserved both Gaussian KLs. At eight axes, PCA and the seeded random map retained mean location shares of 37.68% and 37.17%, respectively. For covariance inflation and deflation, the corresponding shares were 36.42% and 36.10% for PCA, and 27.29% and 24.84% for the random map. Despite the higher retained covariance KL, PCA with energy had 3.76 days higher capped loss than random with energy [0.99, 6.54], at 14 versus 23 HOLD alarms. The two energy scores had close population-centered diagnostics for this covariance intervention. Those offline moments omit the offset from estimating the FIT center. The operating comparisons use the actual FIT-centered scores. The result is conditional on one FIT draw and one random projection. [Analytical baseline](b1_readout_factorial_k20/BASELINE.csv) [Paired covariance contrasts](b1_readout_factorial_k20/PAIRED_SHAPE.csv)
