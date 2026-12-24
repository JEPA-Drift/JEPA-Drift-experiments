# L4-G1 — Gaussian geometry and scale nuisance

## Geometry

The simulation places the correlation break on residual axes 1–19 and supplies axis 0 as structural metadata. The Gaussian null is isotropic. The greatest-eigenvalue direction of the full FIT covariance is an arbitrary sample direction in this law. The structural diagonal and residual ZCA arms retain that residual block without eigenrotation. Residual PCA whitens the entire 19-axis block. The historical arm whitens all 20 axes and removes its first fitted axis. The population identity arm is a diagnostic. The all-20 fitted diagonal arm scans 190 pairs, compared with 171 for the residual-only arms.

The invertible maps preserved full Gaussian KL. The three fitted structural residual arms preserved it after projection. For one pair at 0.6, the two 19-axis whitening maps differed in the coordinates presenting the change to a pair scan despite retaining the same Gaussian KL. The historical projection removed a median 11.61% of full KL in that cell, reaching 45.86% over the sampled bases. [Geometry aggregates](GEOMETRY.csv)

| Arm | Retained KL, nats | Max absolute off-diagonal change | Off-diagonal squared energy | Diagonal squared energy |
| --- | ---: | ---: | ---: | ---: |
| FIT diagonal | 0.22314 | 0.592 | 0.700 | 0.0000 |
| Residual ZCA | 0.22314 | 0.610 | 0.753 | 0.0006 |
| Residual PCA | 0.22314 | 0.163 | 0.677 | 0.0733 |
| Historical full PCA, then drop | 0.19723 | 0.159 | 0.648 | 0.0644 |
| Population identity | 0.22314 | 0.600 | 0.720 | 0.0000 |

The table gives medians over 64 alternative bases, with the two break signs averaged within each base. The covariance energies sum both off-diagonal triangles. The full KL was 0.047155 nats at one pair and 0.3. Eight disjoint pairs at magnitude 0.23293 each matched the one-pair KL of 0.223144 nats at magnitude 0.6. Historical projection removed medians of 9.87% and 10.07% in those two cells. The residual ZCA and residual PCA null covariance condition numbers were both about 1.93. [Geometry aggregates](GEOMETRY.csv)

## CLEAN-only calibration

The angular LR CUSUM was sensitive to the location of the signal in the score coordinates. Moving from residual ZCA to residual PCA preserved the full Gaussian KL while useful recall fell from 75.78% to 2.34% for the strong sparse break. The fitted diagonal arm reached 85.16% recall. Both the weak and equal-KL eight-pair cells had low recall across these arms. The fitted diagonal raw-product rolling bank reached 6.25% recall on the strong sparse cell with 4.69% HOLD risk. [CLEAN aggregates](CLEAN.csv)

| Angular LR CUSUM arm | HOLD risk | ONE/.3 recall | ONE/.6 recall | ONE/.6 capped days | EIGHT/.6 recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| FIT diagonal | 4.69% | 4.69% | 85.16% | 83.45 | 8.59% |
| Residual ZCA | 5.86% | 7.03% | 75.78% | 87.35 | 7.81% |
| Residual PCA | 2.73% | 1.56% | 2.34% | 123.25 | 1.56% |
| Historical full PCA, then drop | 2.73% | 0.00% | 0.78% | 124.77 | 2.34% |
| Population identity diagnostic | 3.12% | 4.69% | 83.59% | 84.41 | 8.59% |
| FIT diagonal, all 20 | 4.69% | 2.34% | 84.38% | 85.54 | 8.59% |

The policy uses the strict CAL path-maximum rank boundary and nominal alpha 0.05. These comparisons are `COMMON_NOMINAL_ONLY`. A FIT sample has 600 rows, CAL 128 independent bases and HOLD 256 independent bases. Each alternative cell has 64 independent bases and two signed versions per base. Cohort roles have distinct seeds. Arms share draws within roles, and the two ONE amplitudes share bases. Scoring starts at day 65, the intervention starts at day 126, useful first hits run through day 250, and HOLD risk runs through day 375. The capped loss is 125 days for a first hit outside the useful interval or an absent first hit. The CLEAN run took 185 seconds. [CLEAN aggregates](CLEAN.csv)

## Composite calibration

The composite rule takes the larger of the CLEAN CAL cutoff and the cutoff after doubling the last population residual coordinate from day 126. Each policy has its own risk reading. The outputs retain both individual cutoffs and identify ties. The nuisance more than doubled the historical PCA angular cutoff and raised the residual PCA cutoff by 89%. It left the fitted diagonal and residual ZCA angular cutoffs at their CLEAN values. The structural diagonal angular bank retained useful recall on the sparse break under both strata. Under composite calibration the rotated arms recorded zero useful hits for that break. [Composite aggregates](COMPOSITE.csv)

| Angular LR CUSUM arm | CLEAN cutoff | Composite cutoff | Binding stratum | HOLD risk CLEAN / scale | ONE/.6 recall CLEAN / scale | ONE/.6 capped days CLEAN / scale |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| FIT diagonal | 11.4504 | 11.4504 | Both | 4.69% / 4.30% | 85.16% / 82.81% | 83.45 / 86.22 |
| Residual ZCA | 12.1969 | 12.1969 | CLEAN | 5.86% / 5.86% | 75.78% / 75.00% | 87.35 / 89.56 |
| Residual PCA | 12.0302 | 22.7892 | Scale | 0.00% / 2.73% | 0.00% / 0.00% | 125.00 / 125.00 |
| Historical full PCA, then drop | 11.8231 | 26.3581 | Scale | 0.00% / 2.34% | 0.00% / 0.00% | 125.00 / 125.00 |
| Population identity diagnostic | 11.6350 | 11.6350 | Both | 3.12% / 3.12% | 83.59% / 78.91% | 84.41 / 87.26 |

The raw rolling product baseline incurred a higher composite cutoff even in FIT diagonal coordinates, from 6.8325 to 8.8477, and obtained zero CLEAN useful hits on the strong sparse break under that policy. Low rotated CLEAN power under CLEAN-only calibration points to signal dispersion before the composite penalty. The scale experiment quantifies the additional penalty for the same fitted maps. The composite run took 348 seconds. [Composite aggregates](COMPOSITE.csv)
