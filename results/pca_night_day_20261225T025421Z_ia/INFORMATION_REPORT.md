# Finite-prior information and access ladder

## Information after 125 post-change observations

| Cell | Expected directional KL | Mixture KL estimate | Index information estimate | Estimated sum ± Monte-Carlo SE |
| --- | ---: | ---: | ---: | ---: |
| K97 weak | 6.25 | 3.01 | 3.52 | 6.53 ± 0.51 |
| K97 strong | 27.89 | 24.32 | 4.16 | 28.48 ± 1.08 |
| K20 weak | 6.25 | 3.25 | 3.65 | 6.90 ± 0.35 |

The 64-direction prior has entropy 4.159 nats. In K97 weak, the estimated index information remains larger than the mixture KL after 125 observations. In K97 strong the index information is near the entropy, and about 87% of the expected directional KL is observed in the mixture estimate. These are Monte-Carlo estimates conditional on the specified finite dictionary. [Information](i1_finite_prior/INFORMATION.csv)

The maximum absolute sample-level residual in the log-likelihood identity was 1.78 × 10⁻¹⁴. Fourteen of 15 pointwise normal intervals based on the paired sample variance contained nJ. The K20 weak estimate at horizon 33 was 2.150 with SE 0.234, against nJ = 1.65. As a secondary simultaneous audit of the 15 declared rows, the correctly specified Gaussian model gives the sum an exact Monte-Carlo SE of sqrt(2 nJ / 64). The maximum standardized error was 2.201, below the two-sided Bonferroni 95% critical value of 2.935. Dependence across horizons does not invalidate this simultaneous check. [Information](i1_finite_prior/INFORMATION.csv)

## Observed operating points at nominal 5%

| Cell | Known onset, prior mixture | Known onset, direction oracle | Unknown onset, prior scan | Unknown onset, direction-known Page |
| --- | ---: | ---: | ---: | ---: |
| K97 weak | 42/64, HOLD 10/256 | 58/64, HOLD 3/256 | 31/64, HOLD 15/256 | 50/64, HOLD 10/256 |
| K97 strong | 64/64, HOLD 11/256 | 64/64, HOLD 3/256 | 64/64, HOLD 10/256 | 64/64, HOLD 6/256 |
| K20 weak | 50/64, HOLD 7/256 | 64/64, HOLD 14/256 | 27/64, HOLD 8/256 | 60/64, HOLD 17/256 |

Known-onset columns give rejection at one look after 125 post-change observations. The two online columns give first alarms in the useful window, with HOLD risk measured across the complete scored epoch. Each method uses a separately fitted strict CAL threshold. Their coverage and attained risks differ. In K97 weak, the scan's capped loss was 104.92 days and the direction-known Page's was 79.67 days. In K97 strong both online methods detected every ALT base, with capped losses of 42.84 and 24.59 days, respectively. [Outcomes](i1_finite_prior/OUTCOMES.csv) [Calibration](i1_finite_prior/CALIBRATION.csv)

## Scope

The Gaussian identity model uses 128 independent CAL, 256 HOLD, and 64 ALT bases per cell. Each ALT base draws one index using the declared prior weights, with separate noise and index random streams. An independent dummy label gives the direction oracle comparable access under the null. The scan receives the fixed dictionary, weights and J. It searches up to 125 days back and has no access to the true onset or realized direction. The fixed-look mixture is an empirical reference to the optimal average-power test on this specific prior. The results characterize that prior and the declared information privileges. [Design](i1_finite_prior/DESIGN.json) [Runner](../../experiments/ia_day_information_run.py)
