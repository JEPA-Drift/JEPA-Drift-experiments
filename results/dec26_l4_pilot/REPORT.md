# L03 prospective paired pilot

The pilot used synthetic MTAB world 101, initialization 0. LINEAR_SHARED and NONLINEAR_SHARED are paired transformations of one generator world. Both runs completed with seven fits, 504 arm rows and 312 paired contrast rows each. The two tables and the [runner](../../experiments/dec26_l4_l03.py) preserve the full set of operating points.

| Cell | Aggregate | SHA-256 |
|---|---|---|
| LINEAR_SHARED | [W101_I0_LINEAR.csv](W101_I0_LINEAR.csv) | `d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78` |
| NONLINEAR_SHARED | [W101_I0_NONLINEAR.csv](W101_I0_NONLINEAR.csv) | `2e2bd5f6613fcb6aed086c3fe64e44de0d637601324cd8f071ebcd6a04b95938` |

The three trained arms completed exactly 40 epochs and 1,280 updates using 8,192 PRETRAIN and 2,048 PRE_DEV rows. PRE_DEV supplied diagnostics. TOKEN_PCA used unlabeled PRETRAIN rows. The frozen random encoder, PCA and masked ridge are eight-dimensional controls. RAW is the 64-dimensional reference. The monitor used 4,096 NORM rows, 128 CAL bases, 256 HOLD bases and 64 ALT bases per target. The two score banks, four target/strength combinations and two strata give 16 ALT scenarios at each nominal alpha. Each contrast pairs its arms on the same base paths. A prealarm is a first hit and incurs 125 ticks of capped loss.

## Contrasts at nominal alpha 0.05

Each range spans the 16 scenarios. Differences are JEPA minus the named comparison. Recall differences are in percentage points. HOLD risk ranges are percentages across the banks and strata, so achieved risks can differ between arms.

| Cell | Comparison | Lower / equal / higher loss | Loss difference, ticks | Useful recall difference, pp | JEPA HOLD risk, % | Comparison HOLD risk, % |
|---|---|---:|---:|---:|---:|---:|
| LINEAR_SHARED | SHUFFLED_JEPA | 13 / 2 / 1 | −37.50 to 0.02 | −3.12 to 53.12 | 0.00 to 7.03 | 0.00 to 8.59 |
| LINEAR_SHARED | RECONSTRUCTION | 11 / 2 / 3 | −37.50 to 14.80 | −21.88 to 53.12 | 0.00 to 7.03 | 0.00 to 5.47 |
| NONLINEAR_SHARED | SHUFFLED_JEPA | 16 / 0 / 0 | −46.78 to −2.78 | 4.69 to 53.12 | 0.78 to 8.20 | 0.00 to 7.81 |
| NONLINEAR_SHARED | RECONSTRUCTION | 13 / 0 / 3 | −22.78 to 24.11 | −31.25 to 28.12 | 0.78 to 8.20 | 0.00 to 3.12 |

The shuffled comparison shows the more consistent capped-loss reduction. The reconstruction comparison includes reversals in both cells and differing attained risk, especially in the nonlinear cell. These scenario counts are descriptive within one paired world and one initialization. The historical CK1 confirmation rule remains failed.

For each range, filter `CONTRAST` rows to `role=ALT`, `alpha=0.05` and the named `reference_arm`. Use `delta` in the `LOSS` and `USEFUL` rows, and `hold_risk` and `reference_hold_risk` for operating risk. The tables also retain the 0.01 and 0.025 readings, explicit first-hit outcomes and cohort digests.
