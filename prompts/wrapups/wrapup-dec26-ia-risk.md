# IA-RISK fresh risk and power of three frozen R1 arms

## Context

The synthetic K20 study fixes the identity anchor, diagonal and shrunk-full R1 arms, with Gaussian and GARCH-t7 as known source families. Each has a separate clean FIT and complete null trajectories under CLEAN and the sustained day-126 QUARTER_X2 schedule. Fresh seed 2026122620 keys 2,048 CAL_NULL, 4,096 HOLD_FINAL and 256 ALT_FINAL bases per source and stratum. Each arm uses the maximum of the two strict stratum CAL cutoffs within its source. Nominal 5% is primary and 2.5% is secondary. ALT uses the same strong sparse RAW_FIXED shift across arms, averaging its two signs within each base. The GARCH-t7 information number is a Gaussian reference.

## Validated Results

QUARTER_X2 bound all 12 cutoffs. At 5% nominal the largest observed HOLD rate was 225/4,096 (5.49%) for Gaussian QUARTER_X2 full, with Wilson interval [4.84%, 6.23%]. The tables report HOLD and ALT prealarms separately. Entries with two counts are ordered HOLD prealarms and ALT prealarms. ALT has 512 signed paths per cell.

| Source | Stratum | Arm | HOLD alarms / 4,096 | Prealarms HOLD / ALT | Useful recall | Capped loss (days) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Gaussian | CLEAN | Anchor | 103 | 13 / 2 | 88.48% | 80.56 |
| Gaussian | CLEAN | Diagonal | 126 | 17 / 2 | 89.65% | 78.32 |
| Gaussian | CLEAN | Full | 163 | 23 / 2 | 90.04% | 76.84 |
| Gaussian | QUARTER_X2 | Anchor | 197 | 13 / 2 | 76.17% | 87.00 |
| Gaussian | QUARTER_X2 | Diagonal | 206 | 17 / 2 | 77.15% | 87.54 |
| Gaussian | QUARTER_X2 | Full | 225 | 23 / 2 | 78.91% | 87.75 |
| GARCH-t7 | CLEAN | Anchor | 160 | 23 / 0 | 60.94% | 101.89 |
| GARCH-t7 | CLEAN | Diagonal | 142 | 20 / 2 | 83.79% | 87.39 |
| GARCH-t7 | CLEAN | Full | 169 | 18 / 0 | 86.33% | 84.78 |
| GARCH-t7 | QUARTER_X2 | Anchor | 184 | 23 / 0 | 43.55% | 107.39 |
| GARCH-t7 | QUARTER_X2 | Diagonal | 181 | 20 / 2 | 65.04% | 97.39 |
| GARCH-t7 | QUARTER_X2 | Full | 209 | 18 / 0 | 72.85% | 94.70 |

In GARCH-t7 QUARTER_X2 at 5% nominal, full-minus-diagonal useful recall is +7.81 points [5.16, 10.46], capped loss −2.69 days [−4.46, −0.91] and HOLD risk +0.68 points [0.10, 1.27]. At 2.5%, full versus diagonal has 103 versus 90 HOLD alarms, ten versus eight HOLD prealarms and zero ALT prealarms each. Recall is 63.09% versus 55.66% and capped loss 101.13 versus 104.37 days. The paired differences are +7.42 recall points [4.59, 10.25], −3.24 days [−4.71, −1.77] and +0.32 HOLD points [−0.07, 0.70]. These two attained risk-power readings retain their original cutoffs.

The GARCH-t7 diagonal-minus-anchor contrast at 5% nominal in CLEAN is +22.85 recall points [18.99, 26.72] and −14.50 days [−16.23, −12.78]. Under QUARTER_X2 it is +21.48 points [17.91, 25.06] and −10.01 days [−11.91, −8.10]. The associated HOLD risk differences are −0.44 points [−1.02, 0.14] and −0.07 [−0.70, 0.55], respectively. In Gaussian QUARTER_X2 at 5%, the full-minus-diagonal loss interval spans zero and the full has higher observed HOLD. Both recall and loss intervals span zero at 2.5%, where both arms recorded 104/4,096 HOLD alarms, four HOLD prealarms and zero ALT prealarms. Their respective useful recall and capped loss were 70.12% versus 69.34% and 96.23 versus 95.37 days.

I01–I04, I16–I18 remain descriptive comparisons across their realized fits and cutoffs. I02 found higher GARCH-t7 QUARTER_X2 recall for full with fewer false alarms than diagonal, and I04 extended the selected question to K97. This new K20 run retains the recall direction and has higher observed false alarms for full. I16 found that its resolved 5% gains coincided with higher achieved HOLD risk. I17 suggests predictable filtering can materially change performance, and I18 shows Gaussian nuisance schedules where diagonal had lower capped loss. These designs did not select the current arms or thresholds on HOLD or ALT.

| File | SHA-256 |
| --- | --- |
| `DESIGN.json` | `98f6719a0bb74bd8d9d603032425242adaccafa33bd1528202f8f0330337caba` |
| `DEV_PROFILE.csv` | `2dec6b7493f9c509defb0f75905e788dada2be73acc532117abad0cce708f10e` |
| `PROFILE.csv` | `689493413ecaedfa7d7dcf4f9c9439f2e88020edcbe913aa8bd217d06f84794a` |
| `CALIBRATION.csv` | `cc1da9154097192de264d076c549879eec2132b2f4795ca652f4a561545f946c` |
| `HOLD.csv` | `8caaf911c56d79b0bb7a59dc6e8e58e9f778f7d2a59f51dfdbeb76047a712663` |
| `OUTCOMES.csv` | `0acec1f37393037a8fddd487b0a715beb71207986c5663d1af1c6b6e5bd56368` |
| `PAIRED.csv` | `899f8a0569cb2273fb23c8fefd0a382883d4cc858cba0d1ebbbe395d49af761d` |

## Errors and Dead Ends

The unchanged two-file delivery from effective Claude Code `claude-opus-5-6` at requested high effort passed 13 focused tests. DEV-only and final-role workers exited successfully. The DEV-only projection was 516.02 seconds, and the same gate at final start projected 516.93 seconds under the 900-second ceiling. Observed final run time was about 506 seconds.

## Current State

The source patch SHA-256 is `aa41b795e39638dba5f01e29439489fd531ccedb502c885dead6218177e83382`. Both workers used source manifest `bc0eeb4fe259b34a5ff782a8cda41b96ba50806f41e8846cb63067957b10a49c`. The 12 CAL and 24 HOLD rows were verified before 24 ALT and 144 paired rows. Row-level counts, Wilson intervals, prealarms, role sizes and paired means reconcile.

## Vigilance Points

The risk and power intervals are pointwise conditional on a synthetic population and each source's realized FIT and CAL. The two nominal levels trace only two frozen readings. They have no interpolation, holdout retuning or risk-equivalence test. Family is known. The nuisance label is withheld from the score. The source and stratum results are reported separately.

## Recommendations

Retain the diagonal and full readings with their separate attained risk and power as evidence for synthesis. The next amended question is the scope of the market residual outside a stationary covariance prefix.
