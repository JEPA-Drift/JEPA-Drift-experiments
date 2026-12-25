# R0: conditional moments of the LR-JS working increment under the population law (synthetic K20)

Exploratory, synthetic only, seed 2026122531, HOLD 1024 and ALT 512 bases. Tables and `DESIGN.json`: `r0_score_risk_k20/`. Source: `experiments/ia_day_score_risk.py`; tests: `tests/test_ia_day_score_risk.py`. No cutoff, calibration or detection result.

## Quantity
Increment l = a'Y - |a|^2/2, with a from one window of the LR-JS bank and Y the G0 map of the canonical rows (static, or after the causal 32-day RMS). Given the past, Gaussian rows make Y Gaussian, so log E[exp(l) | past] is exact: a centre term plus a covariance term (the "null correction", zero when centre and geometry are known and no nuisance or RMS acts), plus a shift term on alternative days. A working score is not an exact likelihood.

## Validity checks
- The 20 exact identities of the known, static, clean case hold (largest gap 2.1e-15).
- Innovation checks average to zero over the PRE_ONSET, USEFUL and LATE blocks. On the single day 142, half of the 64 rows miss zero (largest |z| 3.95); these rows share bases and noise and are strongly correlated. One diagnostic draw with seed 2026122599 (`diagnostic_seed_2026122599/`) gives 1.2 % of all rows outside 1.96 and none on day 142. This is consistent with a fluctuation of the first draw; it does not replicate the primary numbers.

## Fitted against known geometry, null days before onset
Null correction in nats per day, HOLD, days 65 to 125. The two strata coincide there because the scale nuisance starts at day 126.

| Arm | Geometry | W16 | W32 | W64 | W128 |
|---|---|---|---|---|---|
| static | fitted | 0.0016 | 0.0013 | 0.0011 | 0.0011 |
| static | known | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| dynamic | fitted | 0.0091 | 0.0039 | 0.0026 | 0.0022 |
| dynamic | known | 0.0066 | 0.0020 | 0.0010 | 0.0008 |

At W64 the fitted geometry adds 0.0011 nat (static) and 0.0015 nat (dynamic) over the known one; the half squared norm of the direction is about 0.010 and 0.015. The fitted working score is therefore not a supermartingale.

## Scaled null after day 126 (not part of the frozen primary reading)
HOLD, days 126 to 250, one quarter of the coordinates with doubled scale. Null correction, fitted geometry: static 0.805 (W16) and 0.250 (W64); dynamic 0.028 and 0.0049. The known-geometry values are close (0.783, 0.238; 0.025, 0.0031), so this gap comes from the scale change under the static map, not from the FIT estimate. Conditional mean increments stay negative in both arms (static -0.267 and -0.078, dynamic -0.078 and -0.019).

## Alternative days
ALT, days 126 to 250, W64, conditional mean increment: clean strata 0.087 (static) and 0.086 (dynamic) with the fitted geometry, against a generator J of 0.223. With the scaled quarter the static arm falls to 0.031 and the dynamic arm to 0.059 (J 0.184); at W16 both are lower, and the static value is negative (-0.135 against -0.023).

## GARCH-t7 cell
One clean cell, conditional mean and variance only, with a privileged volatility state. No mgf, supermartingale or e-process statement: the Student innovations have no finite exponential moment. Values are in `STUDENT_MOMENTS.csv`.

## Limits
Means of daily conditional quantities are not the log mgf of a summed, Page or bank-maximum score. One frame, one FIT per background; intervals over bases, no multiplicity correction. Not run: K97, weak or equal J, G1 arms, other nuisances, native data.
