# R29-L02 frozen odd and tangent screen

W101 I0 was evaluated on one 64-tick mean episode at ticks 126–189 and one continuous diagonal LR-JS Page clock. The primary endpoint is positive orientation. Each arm uses its own CLEAN NORM and one common threshold for CLEAN and PRIVATE_SCALE_X2. CAL fixed the larger of the two condition-specific strict ranks, using the 25th highest maximum of 512 bases per condition. X2 bound 10 of the 11 thresholds. The audit verified the frozen CAL–HOLD–ALT digest chain, all 11 composite cuts, all 22 HOLD risk cells, all 22 ALT partitions and four saved score paths.

## Paired outcomes at the attained risks

All hit and risk counts in the table are odd / tangent. ALT uses 128 bases per condition and HOLD uses 1,024. Loss contrasts are odd minus tangent, with pointwise paired 95% intervals in ticks. The useful loss cap is 125 ticks.

| Condition | Frozen view | Before-offset hits / 128 | Useful loss difference [95% interval] | HOLD CLEAN / 1,024 | HOLD X2 / 1,024 |
|---|---|---:|---:|---:|---:|
| CLEAN | JEPA8 | 103 / 105 | +1.93 [−2.51, 6.37] | 51 / 44 | 54 / 42 |
| X2 | JEPA8 | 108 / 104 | −4.84 [−9.41, −0.27] | 51 / 44 | 54 / 42 |
| CLEAN | Reconstruction8 | 63 / 83 | +14.17 [9.52, 18.82] | 15 / 16 | 63 / 61 |
| X2 | Reconstruction8 | 71 / 81 | +7.73 [1.93, 13.52] | 15 / 16 | 63 / 61 |
| CLEAN | Shuffled-target JEPA8 | 104 / 64 | −28.91 [−34.94, −22.87] | 30 / 4 | 84 / 57 |
| X2 | Shuffled-target JEPA8 | 104 / 64 | −26.70 [−33.77, −19.64] | 30 / 4 | 84 / 57 |

For JEPA8, the paired odd-minus-tangent recall differences are −1.56 percentage points [−6.88, 3.76] in CLEAN and +3.13 [−2.17, 8.42] in X2. The odd arm has one prealarm per condition and the tangent has zero. The 64-tick-capped loss contrast is +0.98 ticks [−1.06, 3.02] in CLEAN and −2.94 [−5.09, −0.79] in X2. The reconstruction tangent gains useful hits in both conditions. The shuffled-target odd arm gains useful hits at higher attained risks in both conditions. Its result qualifies the frozen architectural control comparison.

Raw JEPA8 has zero useful hits in each condition at 0 CLEAN and 27 X2 HOLD alarms. Raw PCA8 has 63 CLEAN and 50 X2 useful hits, with 0 and 42 HOLD alarms. Width-unmatched raw PCA4 has 108 and 109 useful hits, with 49 HOLD alarms in each condition. All counts retain their original paired bases. The aggregate tables carry each arm's first-hit partition, conditional delay and risk, and the paired comparisons include both loss caps and the historical loss definition.

The tangent JEPA8 arm achieves nearby before-offset recall at lower measured risk under this policy. The odd JEPA8 arm improves useful loss in X2 at the higher attained risk. The screen leaves a nonlinear-necessity claim unsupported and leaves equal-population-risk ordering unresolved. The fixed screen has one world and one initialization. A locked operating-point frontier can examine the trade-off at additional predeclared cuts.

## Code-generation cost

Measured medians in milliseconds for one batch of 1,024 rows, with five repetitions. Raw and odd timings use the GPU and include host transfer. The tangent timing uses NumPy on the CPU and covers the online map after Jacobian fitting. Page scoring is outside these timings.

| Frozen view | Raw, one encoder pass | Odd, two encoder passes | Tangent, 512 multiply-adds per row |
|---|---:|---:|---:|
| JEPA8 | 10.352 | 22.521 | 0.0929 |
| Reconstruction8 | 11.369 | 22.554 | 0.0923 |
| Shuffled-target JEPA8 | 11.364 | 22.930 | 0.0938 |

The final job took 119.43 seconds wall time and reached 1,094,728 KiB peak process RSS and 184,021,504 bytes peak allocated CUDA memory. Source commit `124bb8e5f8ebe2630d23ac30bf02af98089d81e7`. [Protocol lock](LOCK.json), [CAL cuts](CAL.json), [HOLD table](HOLD.csv), [ALT table](ALT.csv), [run receipt](RUN.json).
