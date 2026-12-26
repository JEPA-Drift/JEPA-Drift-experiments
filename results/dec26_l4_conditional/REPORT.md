# L4 frozen conditional-drift pilot

Both transformations use world 101 and initialization 0. All seven frozen representations and readouts in each cell match the [L03 pilot](../dec26_l4_pilot/REPORT.md). The three trained neural arms use 40 epochs and 1,280 updates. The Y2 label law changes at conditional KL target 0.02. NORM uses replicate 2. CAL, HOLD and ALT use base indices starting at 10,000, so the monitoring paths are fresh relative to L03. The ALT null and alternative twins have identical observed X and identical labels before onset. The separately computed X-only scores agree on every twin. `FIXED_SHARED` uses the RAW head for each representation. `JOINT` fits each arm's head separately with the same 8,192 training labels and 2,048 development labels. The unavailable tree head is retained in both tables.

## Positive and negative controls

At nominal alpha 0.05, each cell uses 256 HOLD bases and 64 paired ALT bases. The privileged oracle accumulates from the first tick with access to the true conditional probabilities. Useful recall counts first hits in the useful window. The loss includes premature, late and missed first hits. The tables retain all first-hit categories at the three declared nominal levels.

| Transformation | Control | Useful recall | Capped loss, ticks | Attained HOLD risk |
|---|---|---:|---:|---:|
| Linear | Privileged oracle | 43.75% | 103.72 | 3.91% |
| Linear | X-only | 1.56% | 123.20 | 3.52% |
| Nonlinear | Privileged oracle | 40.63% | 107.33 | 3.13% |
| Nonlinear | X-only | 1.56% | 123.20 | 3.13% |

The predeclared pilot gate passed in both cells. Oracle-minus-X-only loss is −19.48 ticks for linear and −15.88 for nonlinear. The corresponding useful-recall differences are +42.19 and +39.06 percentage points. The X-only arm can alarm by chance at its calibrated threshold, although its paired scores coincide exactly when only the conditional label law changes.

## Fitted JEPA heads

The ranges below retain both fitted head families within each wiring at nominal alpha 0.05. Every range covers the logistic and nonlinear head at the same training budget.

| Transformation | Wiring | Useful recall | Capped loss, ticks | Attained HOLD risk |
|---|---|---:|---:|---:|
| Linear | FIXED_SHARED | 3.13% | 123.36 | 5.47–5.86% |
| Linear | JOINT | 1.56% | 123.42 | 5.86% |
| Nonlinear | FIXED_SHARED | 4.69% | 120.67 | 5.86–6.25% |
| Nonlinear | JOINT | 3.13% | 122.27 | 5.47–5.86% |

The oracle result establishes a detectable conditional change for the privileged comparator. The observed performance of the fitted JEPA residual arms remains close to the loss cap, with higher attained HOLD risk than the X-only control. The two transformations share one world and one initialization. This pilot supports conclusions about these frozen fits and these operating points.

## Traceability

The [producer](../../experiments/dec26_l4_l06.py) emits 1,675 rows per cell, including seven `FIT` rows, 24 `HEAD` rows, 774 `ARM` rows and 870 paired `CONTRAST` rows. The paired oracle comparisons use `record=CONTRAST`, `form=ORACLE`, `reference_form=X_ONLY` and the selected endpoint. The table values above use `record=ARM`, `role=ALT`, the stated forms and alpha 0.05. `hold_risk` is measured on the distinct HOLD cohort.

| Aggregate | SHA-256 |
|---|---|
| [Linear](W101_I0_LINEAR.csv) | `6eada21869411574cf595f1862c293c583a4a3157eb243a725f2d6ca093e0ae4` |
| [Nonlinear](W101_I0_NONLINEAR.csv) | `57101c5ffed5ce03d1d72198b2e75941aa7cf4b9cc1f5e66c0ba7661717084eb` |
