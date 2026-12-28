# R29-L06 locked W101 operating-point frontier

The two locked contrasts compare odd and tangent codes of frozen JEPA8 and reconstruction8 at operational FIT1024. The design uses one W101 I0 mean episode at ticks 126–189 and a continuous diagonal LR-JS Page clock. Selection followed the prespecified JEPA question, R29-L01 DEV geometry and F28's exploratory controls. The published R29-L02 screen supplies code and lineage. Its final outcomes did not set the arms or levels.

One fresh CAL pass uses 2,048 bases per condition. For each arm and level, the fixed cut is the larger of CLEAN and X2's strict CAL ranks. The ranks from the top are 20, 51, 102 and 204 at nominal 0.01, 0.025, 0.05 and 0.10. HOLD uses 4,096 and ALT uses 256 bases per condition. The audit verified all 16 cuts against saved CAL maxima, 32 HOLD cells, 32 ALT arm partitions and paired contrasts. Two saved paths per JEPA arm were checked at all four cuts.

## Primary and secondary levels

Counts are odd / tangent. ALT useful hits use 256 bases. HOLD columns count alarms out of 4,096 per condition. Max HOLD is the higher count across conditions for each arm. Useful loss is odd minus tangent, with pointwise paired 95% intervals in ticks and a 125-tick cap.

| Nominal level | View | ALT condition | Useful hits | Useful loss difference [95% interval] | CLEAN HOLD | X2 HOLD | Max HOLD |
|---|---|---|---:|---:|---:|---:|---:|
| **0.05 primary** | JEPA8 | CLEAN | 191 / 203 | +5.55 [1.05, 10.06] | 154 / 194 | 167 / 190 | 167 / 194 |
| **0.05 primary** | JEPA8 | X2 | 205 / 199 | −3.28 [−7.54, 0.98] | 154 / 194 | 167 / 190 | 167 / 194 |
| **0.05 primary** | Reconstruction8 | CLEAN | 110 / 150 | +14.48 [10.72, 18.24] | 19 / 44 | 178 / 228 | 178 / 228 |
| **0.05 primary** | Reconstruction8 | X2 | 115 / 135 | +8.50 [4.22, 12.77] | 19 / 44 | 178 / 228 | 178 / 228 |
| 0.025 secondary | JEPA8 | CLEAN | 164 / 181 | +6.94 [2.68, 11.19] | 68 / 108 | 88 / 99 | 88 / 108 |
| 0.025 secondary | JEPA8 | X2 | 184 / 183 | −1.60 [−5.79, 2.59] | 68 / 108 | 88 / 99 | 88 / 108 |
| 0.025 secondary | Reconstruction8 | CLEAN | 71 / 112 | +13.84 [10.38, 17.31] | 3 / 17 | 102 / 111 | 102 / 111 |
| 0.025 secondary | Reconstruction8 | X2 | 83 / 104 | +7.68 [4.21, 11.16] | 3 / 17 | 102 / 111 | 102 / 111 |

For JEPA8 at the primary level, the odd arm's observed risk is lower in both conditions. This reverses the R29-L02 risk ordering under the newly realized CAL and HOLD cohorts. The odd arm has higher useful loss in CLEAN. In X2 its useful-loss interval includes zero, while its 64-tick-capped loss contrast is −1.85 ticks [−3.57, −0.12]. The corresponding CLEAN episode-loss difference is +2.70 [0.96, 4.43]. Reconstruction's tangent has lower useful loss at a higher attained risk in both conditions at the primary and secondary levels.

At the descriptive 0.01 coordinate, JEPA8's X2 useful-loss difference is −7.14 ticks [−11.17, −3.10], with 38 versus 34 X2 HOLD alarms. At 0.10 it is −4.10 [−7.60, −0.60], with 438 versus 376 X2 HOLD alarms. Both coordinates are reported as planned. They provide no selection rule or equal-risk comparison. The locked frontier shows a condition-dependent JEPA8 trade-off and leaves equal-population-risk ordering unresolved. The historical F28-L02 promotion decisions remain separate.

## Cost and reproducibility

For a batch of 1,024 rows, five repetitions give median online-map times of 22.34 ms odd and 0.0992 ms tangent for JEPA8, and 22.61 ms odd and 0.0990 ms tangent for reconstruction8. Odd uses two GPU encoder passes including host transfers. The CPU tangent uses 512 multiply-adds per row after the Jacobian fit. The timing scope is code generation. The final job took 265.24 seconds wall time and reached 1,111,080 KiB peak process RSS.

Source commit `cdf55192a02de0aa36eca59d63b5276a0f31388a`. [Protocol lock](LOCK.json), [DEV profile](DEV_RUN.json), [CAL cuts](CAL.json), [HOLD table](HOLD.csv), [ALT table](ALT.csv), [run receipt](RUN.json).
