# F28-L10 calibration in channel tail units

The [design](DESIGN.json) fixes the historical B11 scales, the empirical epoch-tail transform and the member-wise union calibration. The raw and known-zero odd comparisons share the same covariance channel within each frozen view. The center is privileged for the odd arm.

The [FIT table](FIT.csv) and [receipt](FIT.json) bind 12 scale rows and 12 channel-map rows. SCORE_FIT used 1,024 independent bases, alternating 512 CLEAN and 512 X2. The map uses the maximum over both signs in each base. Verification reconstructed all four map digests from their private arrays and checked the pinned B11 scale lineage. Historical mean scaling and the tail map retain their distinct fitting budgets. FIT file SHA-256 `7325abd9370d99a9964f4495bc8898a32b0fa90aaef4a0b4c08047db664b501f`.

The [DEV table](DEV.csv) records 24 passing checks across four views, two regimes and three target cells. The checks cover matching causal prefixes, bounded nondecreasing units, base pairing and the historical raw score anchor. The [DEV receipt](DEV.json) binds the approved FIT digest and the 31-row table, which includes timing and workload projections. This stage computed no cutoff and drew no final CAL, HOLD or ALT cohort. DEV file SHA-256 `21781f8e69719d5587ceb5fcfd1be17178e0d6b2eadb3e0c250691884ce76c9e`.

The [CAL seal](CAL.json) records 36 complete arm-by-view entries over 512 bases per regime. The audit regenerated both raw cohorts, reconstructed all ranks and reproduced the first two bases per cell from saved scores. The member records preserve the shared joint cutoffs, separate union cutoffs, rank ties and tail saturation. The raw JEPA8 tail cutoff binds under X2, and the known-zero odd JEPA8 tail cutoff binds under CLEAN. The sealed thresholds determine subsequent HOLD and ALT readings. CAL file SHA-256 `1628ec4749146d13d0024de85b47b1e6e79a6861ddff6360fdb9e8a22a969db8`.

The [HOLD table](HOLD.csv) contains 72 empirical risk rows and 152 paired risk contrasts over 1,024 independent bases per regime. Every risk row is complete. Under X2, raw and known-zero odd JEPA8 alarm on 48 and 54 bases with four-DEV mean scaling, 37 and 38 with the tail map, and 27 and 37 with the member union. Report these attained risks with the ALT losses. The [HOLD seal](HOLD.json) binds the approved CAL file and the member-hit digest. HOLD file SHA-256 `6615c2f98354e9086cbfbfeec274009e3240c0924c47d120d63c1ae22240bf39`.

## Alternative outcomes

The [ALT table](ALT.csv) contains 848 complete rows across 128 bases per target and regime. Replay regenerated all four inputs, rebuilt the paired contrasts from the saved member ticks and reproduced alarms for the first two bases per cell from saved scores. The [ALT seal](ALT.json) binds the frozen CAL and HOLD readings.

| X2 JEPA8 bank | Location loss, raw / odd | Covariance loss, raw / odd | HOLD alarms, raw / odd (of 1,024) |
|---|---:|---:|---:|
| Four-DEV mean | 124.11 / 45.34 | 124.74 / 120.01 | 48 / 54 |
| Tail units | 109.60 / 48.59 | 115.18 / 112.21 | 37 / 38 |
| Member union | 110.07 / 48.28 | 115.27 / 113.96 | 27 / 37 |

Covariance remains JEPA8's worst target across the six X2 banks. Against four-DEV mean scaling, the tail map lowers that loss by 9.56 ticks on raw JEPA8 (pointwise paired 95% interval [−13.13, −6.00] for tail minus historical) and 7.80 on odd JEPA8 ([−12.19, −3.40]). The loss on the odd location target rises by 3.25 ticks ([0.93, 5.57]). The union reaches nearby worst-target losses at different attained risks. Under X2, tail units also lower worst-target loss for reconstruction8, shuffled JEPA8 and PCA8. The size of that change varies across views. These results concern the attained operating points and keep the different fitting budgets explicit. The aggregate table also preserves the adverse or zero CLEAN contrasts and the privileged single-target controls.
