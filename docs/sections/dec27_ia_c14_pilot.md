# C14 known-family and broad calibration

C14 uses the three unchanged C02 LR-JS scores. A single independent Gaussian FIT fixes the coordinate centre and scale for both Gaussian and GARCH-t7 observations. The same scores and raw paths are evaluated under both calibration scopes. The known-family scope takes the larger strict CAL cutoff within the source family. The broad scope takes the largest of the four family-by-stratum cutoffs. The 1%, 2.5% and 5% levels were fixed before HOLD and ALT.

At nominal 5%, QUARTER_X2 fixes each family-specific cutoff. The broad cutoff comes from GARCH-t7 QUARTER_X2 for identity and diagonal, and Gaussian QUARTER_X2 for full. Consequently, the broad scope leaves full unchanged in Gaussian cases and raises its cutoff in GARCH-t7 cases.

| GARCH-t7, C02 full | Useful hits + / −, known family → broad | HOLD alarms out of 1,024 | Broad minus known-family recall, points (95% interval) | Broad minus known-family capped loss, days |
|---|---:|---:|---:|---:|
| CLEAN | 102 / 105 → 95 / 97 | 29 → 17 | −5.86 [−8.66, −3.06] | +5.16 |
| QUARTER_X2 | 94 / 95 → 84 / 81 | 58 → 41 | −9.38 [−12.77, −5.98] | +5.18 |

Each sign has denominator 128. Full had two ALT prealarms per 256 paths in both GARCH-t7 strata under both scopes, one per sign. The intervals use independent bases after averaging their signs. Identity and diagonal are unchanged under the broad scope in GARCH-t7 at nominal 5%. In Gaussian CLEAN at the same level, diagonal fell from 3/256 useful hits to zero, with HOLD crossings changing from 30 to 23 out of 1,024. Full had the highest useful recall in all 24 family-by-stratum-by-level-by-scope comparisons. Changing scope altered two orderings below full by creating ties. Comparisons use the same nominal level and retain the distinct attained HOLD risks.

The pilot took 157.19 seconds and peaked at 219,480 KiB. [Driver](../../experiments/dec27_ia_c14_calibration_scope.py) [CAL, HOLD, ALT and scope tables](../../results/dec27_ia/c14_calibration_scope_pilot/)
