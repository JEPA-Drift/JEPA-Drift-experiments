# L04 mechanistic readout factorial

World 101, initialization 0, contributes one synthetic replicate with two paired cell transformations. Each encoder was fitted once per cell. MEAN and TOKEN_PCA read the same frozen encoder and normalization state. TOKEN_PCA was fitted on unlabeled PRETRAIN. All four refitted encoder digests in each cell match the corresponding [L03 pilot](../dec26_l4_pilot/REPORT.md). The cohorts also match L03. The two FIT rows for each neural encoder describe one fit.

| Cell | Aggregate | SHA-256 |
|---|---|---|
| LINEAR_SHARED | [W101_I0_LINEAR.csv](W101_I0_LINEAR.csv) | `15af4e3e67537ac48ef8a7aec28048ce0890805dc174a1babddaaaf06db8223f` |
| NONLINEAR_SHARED | [W101_I0_NONLINEAR.csv](W101_I0_NONLINEAR.csv) | `86235557a44ab05e37660a082a88cb02cfa459ab12402fdbaa0be4acac44a713` |

Both tables have 2,051 complete rows, with 11 FIT, 792 ARM and 1,248 CONTRAST rows each. Each of the eight declared contrasts has 156 rows per cell. Both banks, both strata, four target/strength combinations and all three nominal alpha levels are preserved. The [runner](../../experiments/dec26_l4_l03.py) uses `--factorial` for this study.

## TOKEN_PCA minus MEAN at nominal alpha 0.05

Each row spans 16 ALT scenarios made up of the two banks, four targets and two strata. Loss is capped first-hit loss in ticks. Each HOLD risk range covers the corresponding bank and stratum settings.

| Cell | Encoder | Lower / equal / higher loss | Loss difference, ticks | Useful recall difference, pp | TOKEN_PCA HOLD risk, % | MEAN HOLD risk, % |
|---|---|---:|---:|---:|---:|---:|
| LINEAR_SHARED | JEPA | 14 / 2 / 0 | −41.33 to 0.00 | 0.00 to 57.81 | 0.00 to 7.03 | 0.78 to 5.47 |
| LINEAR_SHARED | SHUFFLED_JEPA | 4 / 6 / 6 | −12.17 to 31.25 | −43.75 to 17.19 | 0.00 to 8.59 | 0.00 to 5.47 |
| LINEAR_SHARED | RECONSTRUCTION | 6 / 7 / 3 | −18.97 to 5.17 | −6.25 to 32.81 | 0.00 to 5.47 | 0.78 to 3.12 |
| LINEAR_SHARED | FROZEN_RANDOM | 0 / 8 / 8 | 0.00 to 8.73 | −12.50 to 3.12 | 0.00 to 9.77 | 0.00 to 7.42 |
| NONLINEAR_SHARED | JEPA | 16 / 0 / 0 | −59.48 to −0.14 | 0.00 to 71.88 | 0.78 to 8.20 | 2.73 to 7.03 |
| NONLINEAR_SHARED | SHUFFLED_JEPA | 1 / 7 / 8 | −4.55 to 35.33 | −50.00 to 7.81 | 0.00 to 7.81 | 0.00 to 5.47 |
| NONLINEAR_SHARED | RECONSTRUCTION | 13 / 2 / 1 | −38.58 to 4.38 | −6.25 to 64.06 | 0.00 to 3.12 | 0.39 to 5.47 |
| NONLINEAR_SHARED | FROZEN_RANDOM | 1 / 7 / 8 | −1.00 to 7.38 | −7.81 to 1.56 | 0.00 to 6.64 | 0.00 to 7.42 |

JEPA shows the most consistent lower loss under TOKEN_PCA in this pilot. Reconstruction also benefits in many nonlinear scenarios. The frozen random and shuffled encoders show mixed or unfavorable loss differences. The operating point can move when the readout changes, so the loss differences are interpreted with the corresponding HOLD risks.

## Objective contrasts at a fixed readout

At nominal alpha 0.05, under MEAN, JEPA has lower loss than SHUFFLED_JEPA in 2 of 16 linear scenarios and 5 of 16 nonlinear scenarios. Against reconstruction, these counts are 4 and 8. Under TOKEN_PCA, the corresponding counts are 13 and 16 versus SHUFFLED_JEPA and 11 and 13 versus reconstruction. The [L03 report](../dec26_l4_pilot/REPORT.md) gives the TOKEN_PCA loss, recall and attained-risk ranges. The L04 CSVs record both sides' attained risks at every objective contrast, including MEAN. These comparisons describe one paired world. They preserve the L01 primary readout and belong to mechanistic pilot scope.

The within-encoder table uses `CONTRAST` rows with `role=ALT`, `alpha=0.05`, equal arm names, `readout=TOKEN_PCA` and `reference_readout=MEAN`. Use `delta` in the `LOSS` and `USEFUL` rows, `hold_risk` and `reference_hold_risk` for operating risk. For objective comparisons, require equal readout names, JEPA as arm and the named comparison as reference arm.
