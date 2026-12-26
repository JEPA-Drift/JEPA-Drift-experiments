# L4-TEMP temporal null calibration

Matched-path CAL repaired most of the historical threshold transport failure on the stationary Gaussian AR source. Keeping historical NORM, JEPA's HOLD alarms fell from 4,089 to 249 out of 4,096 (99.83% to 6.08%). Reconstruction fell from 3,511 to 247 and PCA8 fell from 698 to 190. Fitting NORM on the same law moved these counts to 254, 260 and 191. The AR distribution of path maxima shifted even though the one-tick marginal law matches IID. At the historical NORM, the 95th percentile of the HOLD maximum changed from 3.896 to 10.871 for JEPA, 3.970 to 12.832 for reconstruction, and 3.915 to 13.350 for PCA8.

The fixed world-101/init-0 views use the original MEAN_BANK and first-hit clock. Each fresh cutoff uses the complete maxima of 2,048 independent null paths at nominal 0.05, with attainable rank level 102/2,049. Historical CAL has 128 paths. The matched NORM fit uses 16 separate paths of 256 ticks per source. Cutoffs are sealed before the 4,096 HOLD null paths and 256 ALT innovation bases shared across sources. Source-known rules use the applicable source at calibration and deployment. The source-blind composite uses historical NORM and one cutoff per view, the maximum across the IID, AR and VOL component cutoffs.

## Attained risk and first hits

Each cell gives **HOLD alarm count / ALT prealarm count / ALT useful count / ALT mean capped loss**. HOLD has 4,096 paths and ALT has 256. Loss is in ticks and caps at 125. Both matched columns use source-known cutoffs.

| Source | View | Historical NORM and CAL | Historical NORM, matched CAL | Matched NORM and CAL | Source-blind composite |
|---|---|---|---|---|---|
| IID | JEPA | 6 / 0 / 28 / 117.754 | 203 / 2 / 98 / 98.398 | 200 / 2 / 98 / 98.430 | 0 / 0 / 0 / 125.000 |
| IID | Reconstruction | 0 / 0 / 0 / 125.000 | 235 / 3 / 94 / 99.168 | 233 / 3 / 88 / 101.109 | 0 / 0 / 0 / 125.000 |
| IID | PCA8 | 0 / 0 / 0 / 125.000 | 195 / 2 / 71 / 105.098 | 198 / 1 / 76 / 103.758 | 0 / 0 / 0 / 125.000 |
| AR | JEPA | 4,089 / 190 / 65 / 98.418 | 249 / 2 / 40 / 117.656 | 254 / 2 / 40 / 117.508 | 3 / 0 / 1 / 124.949 |
| AR | Reconstruction | 3,511 / 79 / 134 / 85.145 | 247 / 3 / 16 / 121.258 | 260 / 2 / 14 / 121.816 | 0 / 0 / 0 / 125.000 |
| AR | PCA8 | 698 / 6 / 29 / 118.125 | 190 / 2 / 8 / 123.000 | 191 / 2 / 7 / 123.438 | 190 / 2 / 8 / 123.000 |
| VOL | JEPA | 3,391 / 79 / 105 / 92.773 | 206 / 1 / 5 / 123.770 | 210 / 1 / 5 / 123.773 | 206 / 1 / 5 / 123.770 |
| VOL | Reconstruction | 2,323 / 45 / 64 / 107.934 | 215 / 1 / 3 / 123.977 | 212 / 1 / 3 / 123.973 | 215 / 1 / 3 / 123.977 |
| VOL | PCA8 | 15 / 0 / 1 / 124.547 | 210 / 2 / 6 / 123.262 | 193 / 2 / 5 / 123.426 | 8 / 0 / 1 / 124.551 |

For AR JEPA with historical NORM, the paired fresh-CAL minus historical differences are −93.75 percentage points in HOLD alarm risk [−94.49, −93.01], +19.238 ticks in capped ALT loss [+12.911, +25.565], −9.77 percentage points in useful recall [−16.74, −2.80] and −73.44 percentage points in prealarms [−78.86, −68.02]. Intervals condition on the realized calibration and use paired innovation bases. The matched AR risks span 4.64% to 6.35%. This supports the bounded source-known Gaussian AR follow-up. The composite binds on VOL for both learned views and on AR for PCA8. It produced no useful first hits on IID and one for the learned views combined on AR.

The same fixed step is applied to observed levels after the null recurrence. Over the first 125 changed ticks, the raw conditional Gaussian block information is 27.89294 nats for IID and 7.26611 nats for AR. VOL and encoded block KL are unavailable. The observed loss differences include this change in raw path information and the change in calibration. The matched VOL results remain close to the loss cap. These results concern a finite horizon, a single synthetic world and one initialization.

The [243-row FAIR aggregate](W101_LINEAR.csv) has SHA-256 `7013542603943621bedb0e60ed55fc498c601c22881ea5ecac36f79f43500bee`. It retains all rule, component, maximum-law and paired comparison records. The [producer](../../experiments/dec26_l4_temp.py) and [tests](../../tests/test_dec26_l4_temp.py) were delivered by Claude Code with effective `claude-opus-5-6`.
