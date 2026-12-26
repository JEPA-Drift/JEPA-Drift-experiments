# I15 estimated Schur market residual

## Context

The synthetic K20 pilot fixes the leading market direction and fits a Ledoit–Wolf covariance on days 1–64. It compares the standardized marginal market score with the fitted conditional market residual, alone and in a bank with the same raw residual channels. The two backgrounds are CLEAN and stationary quarter-variance ×2. Seed 2026122615 keys separate CAL, HOLD and ALT roles with 256, 512 and 128 bases per cell, respectively. CAL uses a strict threshold on epoch maxima, taking the larger threshold across the two null strata for each arm.

## Validated Results

At nominal 5%, HOLD market-only alarms were 23/512 marginal and 19/512 conditional in CLEAN, and 16/512 and 5/512 under nuisance. The corresponding bank counts were 1/512 and 1/512 in CLEAN, and 18/512 and 17/512 under nuisance. Comparisons are at the common nominal level. Attained risks vary by arm and stratum.

Under nuisance for the MARKET alternative, the market-only conditional-minus-marginal capped loss was −19.47 days (paired 95% interval [−21.74, −17.20]) and useful recall rose 26.95 percentage points ([22.23, 31.68]). The bank contrast was −2.68 days ([−3.57, −1.79]) and +19.14 points ([14.39, 23.89]). Under CLEAN, market-only capped loss rose 4.32 days ([3.76, 4.87]) and the useful-recall interval included zero. Both CLEAN bank intervals included zero. Sparse residual bank outcomes were identical within each stratum.

Mean fitted conditional-to-marginal variance shares were 0.99754 in CLEAN and 0.55562 under nuisance. For the nuisance MARKET shift, the population marginal market information was 0.14184 nats per day, the exact conditional increment was 0.39031, and the fitted direction averaged 0.33449. Population full information was 0.39075, including 0.00045 in the residual block. The maximal relative error of the population Schur split across the four target–stratum cells was 1.52e−15.

| File | SHA-256 |
| --- | --- |
| `DESIGN.json` | `6c497f1cf0f4becc26eef2decfd55aa273ded3a809d6180775249421738e036f` |
| `CALIBRATION.csv` | `077210baf48454b0b767dfcdc121cc5c5276bdc98966112daac194beb230f4df` |
| `HOLD.csv` | `af6dcb1658ad7c62bff439d2dcbc53543f644c6d2ccf440e36ee441bd497c1d6` |
| `SCHUR.csv` | `b5d0de9704555e0f0e33aa0fba1b3de6a4228c881fd82cff3c6ce57dbc67fc65` |
| `OUTCOMES.csv` | `8dd0ce28ee81e93164c9773940d5f7369c01bf4dd3c9b20d420784885835560e` |
| `PAIRED.csv` | `4efa0605e35afa4663e90ca988efd176ddd99ae7fe61e309a11af47a25173f4e` |

## Errors and Dead Ends

An initial test demanded a strict variance reduction for a fixture that gave complete shrinkage, where equality is valid. The first proposed repair was archived because it included an inline comment outside the project convention. The second Opus repair changed one test line. The production runner SHA-256 stayed `ca158ed64aff7e28ac2de0c74d13fce63f3071b2a474b100ced3739fd005ebfb`, and all 12 scoped tests passed before compute admission.

## Current State

The accepted implementation and test repair came from effective `claude-opus-5-6`. The K20 worker exited successfully. CAL ranks, HOLD counts and intervals were checked before the Schur, first-hit and paired outcome tables.

## Vigilance Points

The offline population Schur split uses known covariance and drift. The causal deployed direction uses only the observed prefix. The gain is specific to the tested nuisance, target and calibration. The CLEAN capped-loss cost limits the case for switching the default market coordinate.

## Recommendations

Continue with I16 to test variance-aware scoring under paired factor-rank and eigengap changes. Keep the marginal market coordinate as a comparison arm for any later study of this nuisance.
