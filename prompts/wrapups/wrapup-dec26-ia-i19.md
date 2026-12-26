# I19 detection before the end of a mean-shift episode

## Context

The paired K20 pilot uses synthetic GARCH-t7, CLEAN and QUARTER_X2, the strong raw-fixed shift and unchanged I02 anchor, diagonal and full arms. Seed 2026122619 keys 256 CAL, 512 HOLD and 128 ALT bases per cell. Both signs share one ALT base. Durations 32, 64 and 125 share noise, amplitude, start at day 126 and arm-specific composite cutoffs. Their last active days are 157, 189 and 250. Historical useful hits run through day 250. Prealarms count as recall misses and take capped loss 125.

## Validated Results

At nominal 5%, epoch HOLD counts per 512 for full and diagonal were 23 and 22 in CLEAN, and 27 and 27 in QUARTER_X2. Their early HOLD counts were 3 and 2 in each stratum. Within the first 32 signal days, the corresponding shift-free first-hit counts were 1 and 4 in CLEAN, and 6 and 10 in QUARTER_X2. Similar epoch counts are estimates of each arm's risk and do not establish risk equivalence.

At nominal 5%, first hits by the offset and after the offset through day 250 are shown as counts out of 256 signed ALT paths. Capped loss is in days. Full and diagonal ALT prealarms were zero and two, respectively, in every row of this table.

| Stratum | Duration | Full by / after | Diagonal by / after | Full / diagonal capped loss |
| --- | ---: | ---: | ---: | ---: |
| CLEAN | 32 | 12 / 9 | 10 / 9 | 117.81 / 118.73 |
| CLEAN | 64 | 75 / 8 | 61 / 9 | 100.04 / 104.13 |
| CLEAN | 125 | 222 / 0 | 210 / 0 | 83.27 / 87.81 |
| QUARTER_X2 | 32 | 12 / 7 | 8 / 7 | 118.18 / 120.00 |
| QUARTER_X2 | 64 | 45 / 10 | 41 / 10 | 108.45 / 110.66 |
| QUARTER_X2 | 125 | 188 / 0 | 170 / 0 | 94.67 / 98.51 |

All 32-day full-minus-diagonal intervals at 5% included zero. For 64 days in CLEAN, the full arm increased before-offset recall by 5.47 percentage points [1.23, 9.71] and historical useful recall by 5.08 points [0.62, 9.54], with capped loss −4.09 days [−7.40, −0.77]. All 64-day QUARTER_X2 intervals included zero. At 125 days in QUARTER_X2, full-minus-diagonal before-offset and historical recall were both +7.03 points [2.72, 11.34], with capped loss −3.84 days [−6.51, −1.16]. These are pointwise intervals over paired bases under common nominal levels and the stated realized risks. The historically useful hits after day 157 for the 32-day episodes fall after the economic endpoint.

| File | SHA-256 |
| --- | --- |
| `DESIGN.json` | `2fed253da7fecc2c1f542410e4303ac9026ed86613aeb58f77bc30d8206d2e50` |
| `CALIBRATION.csv` | `0a08f5807ae3d7b9f9f7d9e149cd240d851cebb9eb1d0453291e8a6fff06cde0` |
| `HOLD.csv` | `8c5b120093bfb02129b25ca1f6e2ef979364ffe290676711e084c6f7fc11c99b` |
| `OUTCOMES.csv` | `82f2492a2be25ab239884169b1a97a87100e6e32f7c8b3c980de02a2cea5aa54` |
| `PAIRED.csv` | `95eb191a8f77ee0c4636c61dc28c2c3c774185ee278baed07b7d271153336435` |

## Errors and Dead Ends

The original shared test fixture omitted Pandas round-trip CSV parsing. Effective Opus 5.6 supplied the test-only correction `8b208464c08bf9c7ceb798da686cd5dc090eb4a505ac9f49b75425b8b5ff9a95`. The production runner was byte-identical across the correction and 39 scoped tests passed. Codex usage limits interrupted receipt consumption after those tests and on the subsequent redelivery. The intake of amendment `JEPA_AUDIT_UPDATE_20261226` reconciled the correction without replay.

## Current State

Both source deliveries came from effective `claude-opus-5-6`. The K20 worker ran once with frozen manifest `4c09b689f6e0909daa790aa5783f7a903cca056cf3afc175fb204fd044d20dad`. Nine CAL and 18 HOLD rows were reconciled before the 54 ALT and 126 paired rows. All first-hit classes, risk joins and paired means reconcile.

## Vigilance Points

The GARCH-t7 information number is a Gaussian reference. The cohort has one synthetic population, FIT and calibration draw. Common nominal levels can yield different observed risks. Before-offset comparisons across arms use the same deadline. Duration contrasts use the fixed historical endpoint.

## Recommendations

Use the before-offset endpoint for short-signal comparisons. The amended IA-RISK study will draw new calibration, HOLD and ALT cohorts for the frozen finalist scores.
