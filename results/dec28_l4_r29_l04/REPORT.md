# R29-L04 odd Page and raw C08

W101 I0 was evaluated with the fixed operational FIT1024 center, three frozen views, the positive orientation, and 64-tick location and shared-covariance episodes at ticks 126–189. Each view has Page on odd codes and C08 on raw codes. The joint rule ranks the complete-path maximum in tail units at alpha 0.05. The allocation rule takes the union of complete-path events with separate member cuts at alpha 0.025. Each standalone member uses alpha 0.05. All cuts use the larger of the CLEAN and X2 ranks, with strict crossing on a continuous clock. The tail map uses 128 independent SCORE_FIT bases in each condition. Each C08 fit uses 128 rows, including 48 reference rows, and its warm-up uses 15 rows.

## Attained risk and useful detection

Useful counts are location / shared covariance out of 128 independent ALT bases per condition. HOLD counts are false alarms out of 1,024 bases in the stated condition. The X2 worst-target loss is the greater of the two target means, with a cap of 125 ticks per base.

| View | Rule | CLEAN useful | CLEAN HOLD | X2 useful | X2 HOLD | X2 worst loss |
|---|---|---:|---:|---:|---:|---:|
| JEPA8 | Odd Page | 102 / 1 | 48 | 110 / 2 | 58 | 123.42 |
| JEPA8 | Raw C08 | 13 / 2 | 30 | 27 / 12 | 49 | 116.41 |
| JEPA8 | Joint tail maximum | 97 / 3 | 40 | 104 / 7 | 54 | 119.68 |
| JEPA8 | Alpha-allocation union | 97 / 3 | 40 | 104 / 8 | 58 | 119.06 |
| Reconstruction8 | Odd Page | 67 / 0 | 9 | 68 / 3 | 70 | 122.61 |
| Reconstruction8 | Raw C08 | 1 / 0 | 0 | 19 / 10 | 58 | 118.24 |
| Reconstruction8 | Joint tail maximum | 28 / 0 | 1 | 37 / 4 | 22 | 122.13 |
| Reconstruction8 | Alpha-allocation union | 43 / 0 | 4 | 52 / 7 | 56 | 120.30 |
| PCA8 | Odd Page | 80 / 0 | 3 | 59 / 6 | 58 | 119.95 |
| PCA8 | Raw C08 | 0 / 0 | 0 | 3 / 2 | 67 | 123.91 |
| PCA8 | Joint tail maximum | 69 / 0 | 3 | 55 / 5 | 65 | 120.84 |
| PCA8 | Alpha-allocation union | 52 / 0 | 2 | 39 / 4 | 62 | 121.69 |

For the JEPA8 joint rule under X2, the triggering tick is Page only, C08 only and simultaneous for 97, 5 and 2 of the 104 useful location detections. For the seven covariance detections the corresponding counts are one, six and zero. Against the allocation union, the joint rule has a paired X2 location useful-loss difference of −0.53 ticks [−1.47, 0.41] and a covariance difference of +0.62 [−0.55, 1.78], with pointwise paired 95% intervals. Its X2 worst-target loss is 0.62 ticks higher. In CLEAN both combinations have 40 HOLD alarms, and the joint rule's worst-target loss is 122.74 versus 122.73 for allocation.

Reconstruction's joint rule trades lower observed X2 risk for fewer detections than allocation on both targets. The joint PCA8 rule improves location loss over allocation in CLEAN and X2. At the observed X2 operating points, standalone odd PCA8 Page has higher useful recall for both targets, lower HOLD risk, and lower cost than joint PCA8. The joint rule reaches an attainable cut for all views. The screen closes expansion of the joint rule. The JEPA8 attribution is evidence of distinct member contributions at the realized operating point. An equal-risk comparison remains unresolved.

## Cost and audit

For JEPA8, the measured per-path times are 9.289 ms for Page, 23.869 ms for C08, 28.972 ms for the joint maximum and 28.940 ms for the union. Those times include code generation and score calculation in the measured batch. The final job took 316.23 seconds wall time and reached 1,096,452 KiB peak process RSS. All 15 cuts, 24 HOLD arms, 48 ALT arm partitions and per-member attribution identities passed the audit. An independent replay of the first JEPA X2 covariance ALT base matched all eight first-hit columns. The three SCORE_FIT maps and artifact digests were verified. Private path values remain on L4.

Source commit `d3cb7287c85b5e7ec22522eacb4f6f108aef180a`. [Protocol lock](LOCK.json), [cost profile](PROFILE_RUN.json), [FIT record](FIT.json), [CAL cuts](CAL.json), [HOLD table](HOLD.csv), [ALT table](ALT.csv), [run receipt](RUN.json).
