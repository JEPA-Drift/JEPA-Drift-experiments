# C12 exact K239 R1 pilot

The pilot used the original I04 identity, diagonal-of-shrunk-R1 and dense shrunk-full operations. The two GARCH-t7 strata were CLEAN and QUARTER_X2, with a strong sparse RAW_FIXED shift starting on day 126. QUARTER_X2 activates its nuisance on that same day. The seed fixed one independent clean FIT and disjoint CAL, HOLD and ALT roles. The Gaussian-reference information is 0.22314 nats per day. Both signs share each ALT base and each arm sees the same observations.

CAL used 256 null bases per stratum. At each level, the larger of the two strict stratum cutoffs applied to both strata. The corresponding independent HOLD role used 512 bases per stratum. Risk and endpoints below are evaluated at nominal 5%. Differences and intervals are shrunk-full minus diagonal. Each sign column has denominator 128 and each paired ALT interval uses 128 base averages.

| Stratum | Useful hits, full + / − | Useful hits, diagonal + / − | HOLD alarms, full vs diagonal, out of 512 | Useful recall difference in points, 95% interval | Capped loss difference in days, 95% interval |
|---|---:|---:|---:|---:|---:|
| CLEAN | 17 / 13 | 11 / 11 | 10 vs 18 | +3.13 [−1.32, 7.57] | +0.73 [−1.04, 2.49] |
| QUARTER_X2 | 15 / 13 | 12 / 9 | 16 vs 22 | +2.73 [−2.16, 7.63] | +1.77 [−0.88, 4.41] |

ALT prealarms were zero for all three arms in both strata at this level. Full and diagonal recorded zero and two HOLD prealarms respectively in each stratum. Full-versus-diagonal late first hits increased by 85/256 in CLEAN and 76/256 in QUARTER_X2. The point estimates favor full on useful recall and diagonal on capped loss. Both paired intervals include zero in both strata. The K239 pilot therefore leaves the K97 useful-recall effect unresolved at the larger dimension. Observed HOLD risk differs across the arms and the evidence conditions on this FIT and CAL.

The measured run took 28 min 59.70 s and peaked at 1,149,616 KiB, under the 40-minute independent job bound. The exact operations used the [locked runner](../../experiments/dec26_ia_c12_pilot.py), with the [DEV profile](dec27_ia_c12_profile.md) as the gate. The [aggregates](../../results/dec27_ia/c12_k239_pilot/) retain all three nominal levels, signed and pooled counts and the measured resources.
