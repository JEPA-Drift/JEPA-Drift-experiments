# F28-L13 lagged RMS and odd projection

The W101 Gaussian comparison crosses frozen JEPA8, reconstruction8 and PCA8 with 32-tick strictly lagged physical RMS and odd projection. RMS or odd projection uses the known zero center. No arm uses the nuisance label, target direction, onset or offset. The location shift and X2 private-scale nuisance start at tick 126. The location episode ends at tick 189. Diagonal LR-JS scores ticks 65–375 without restart, with mean windows of 16, 32, 64 and 128 ticks and a 64-tick variance window. The prespecified positive orientation is the single-path endpoint.

Each arm has independent NORM and 512 CAL bases per regime. The stricter CLEAN or X2 cutoff serves both regimes, at nominal 5%. X2 binds all 12 cutoffs. The 1,024 HOLD and 128 ALT bases are independent across roles and paired across arms and nuisance conditions within a role.

## Outcomes under the X2 nuisance

The loss is capped at 125 ticks. Delay is the mean among the listed before-offset hits, counting the alarm tick. CLEAN risk uses the same fixed composite cutoff. The full tables retain both regimes, interval estimates and all four attained risks in each factorial contrast.

| View | RMS | Code | CLEAN HOLD alarms / 1,024 | X2 HOLD alarms / 1,024 | X2 before-offset hits / 128 | X2 prealarms / 128 | X2 delay | X2 capped loss |
|---|---|---|---:|---:|---:|---:|---:|---:|
| JEPA8 | Off | Raw | 0 | 54 | 0 | 0 | — | 125.00 |
| JEPA8 | Off | Odd | 50 | 53 | 99 | 1 | 38.39 | 58.02 |
| JEPA8 | On | Raw | 54 | 55 | 89 | 1 | 37.93 | 64.46 |
| JEPA8 | On | Odd | 46 | 49 | 83 | 1 | 39.88 | 69.80 |
| Reconstruction8 | Off | Raw | 0 | 38 | 0 | 0 | — | 125.00 |
| Reconstruction8 | Off | Odd | 11 | 59 | 57 | 0 | 41.09 | 87.63 |
| Reconstruction8 | On | Raw | 41 | 71 | 97 | 2 | 35.57 | 57.23 |
| Reconstruction8 | On | Odd | 53 | 69 | 76 | 3 | 40.59 | 74.88 |
| PCA8 | Off | Raw | 4 | 62 | 65 | 0 | 39.98 | 81.83 |
| PCA8 | Off | Odd | 2 | 63 | 62 | 0 | 39.79 | 83.73 |
| PCA8 | On | Raw | 34 | 59 | 81 | 1 | 39.94 | 71.17 |
| PCA8 | On | Odd | 28 | 56 | 78 | 1 | 40.74 | 73.66 |

Both individual changes lower X2 capped loss in the neural views relative to the raw arm without RMS. Combining them raises loss relative to the better individual change in both neural views. The paired interaction, the odd-minus-raw contrast with RMS minus the same contrast without RMS, is +72.33 ticks for JEPA8 (95% interval [64.09, 80.57]), +55.02 for reconstruction8 ([46.49, 63.55]) and +0.59 for PCA8 ([−2.08, 3.26]). CLEAN interactions are +56.01, +45.36 and +1.13 ticks, respectively. These comparisons are conditional on one synthetic world and the frozen fits and cutoffs. The attained risks differ across arms. The interaction does not establish a causal or equal-risk effect.

## Signal and cost

On the paired ALT and null twins, RMS gives mean aligned signal fractions of 0.995 over the first 32 episode ticks and 0.957 over the last 32. The mean norm of the transformed ALT–twin difference remains 0.139 of the applied shift norm over the first 32 post-offset ticks, with mean signed alignment close to zero. This residual includes the change to the RMS history. Odd encoding requires two encoder passes. The measured two-pass encoder time on CAL was 2.04 times the single-pass time for both neural encoders and 2.09 times for PCA.

The bounded comparison is complete. A larger grid is unwarranted under this brief.
