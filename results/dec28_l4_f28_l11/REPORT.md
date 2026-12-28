# F28-L11 nuisance dose and skewness map on W121

The [design](DESIGN.json) fixes the W121 fit and diagonal Page clock, one predesignated orientation, two private-scale doses and two centered variance-preserving skew doses alongside CLEAN. The transported policy keeps the earlier W121 composite thresholds. The matched-null diagnostic knows the condition and estimates separate thresholds on CAL. Each condition shares the same 512 CAL, 1,024 HOLD and 128 ALT base identities with the other conditions within each role. The roles are disjoint. Odd arms use the privileged true center.

| X2.5 input | Transported HOLD alarms (of 1,024) | Transported before-offset hits (of 128) | Matched-null HOLD alarms (of 1,024) | Matched-null before-offset hits (of 128) |
|---|---:|---:|---:|---:|
| Raw JEPA8 | 1,024 | 0 | 40 | 0 |
| Odd JEPA8 | 35 | 54 | 47 | 61 |
| Odd reconstruction8 | 59 | 68 | 45 | 64 |
| Affine PCA8 | 116 | 79 | 69 | 61 |

Under X2.5, all 128 raw JEPA8 ALT paths using the transported cutoff eventually alarmed, after the target episode had ended. The condition-aware diagnostic reduced its HOLD risk to 40/1,024 and still yielded zero before-offset detections. With the transported cutoff, odd JEPA8 has 12.89 ticks higher useful loss than odd reconstruction8 (pointwise paired 95% interval [5.12, 20.66]) at their different attained risks. Under the matched-null diagnostic, the difference is +5.55 ticks [−2.12, 13.23].

| Condition | Odd minus raw JEPA8 useful loss, transported | Odd minus raw JEPA8 useful loss, matched-null diagnostic |
|---|---:|---:|
| CLEAN | −46.53 [−53.62, −39.44] | +12.04 [6.29, 17.79] |
| X1.25 | −45.67 [−52.75, −38.59] | +5.28 [−0.64, 11.20] |
| X2.5 | −33.20 [−40.09, −26.30] | −37.12 [−44.04, −30.19] |
| Skew 0.10 | −47.34 [−54.44, −40.25] | +10.89 [4.77, 17.01] |
| Skew 0.20 | −48.55 [−55.62, −41.49] | +12.85 [6.82, 18.88] |

Intervals are pointwise paired 95% intervals in ticks. The transported raw cutoff produced zero HOLD alarms and zero before-offset hits in CLEAN, X1.25 and both skew conditions. Under matched-null calibration, odd JEPA8 had higher useful loss in CLEAN and both skew conditions, with differing attained risks. The known-center odd arms had zero reflection discrepancies under every dose, including both asymmetric laws. Reflection agreement within each pair leaves across-regime risk and power dependent on the underlying law and calibration policy.

The [CAL seal](CAL.json), [HOLD table](HOLD.csv), [ALT table](ALT.csv) and [ALT seal](ALT.json) preserve comparator, risk, censoring and timing details.
