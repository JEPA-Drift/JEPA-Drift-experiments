# L4 exploratory geometry and conditional dependence

| Workstream | Main reading |
| --- | --- |
| [G1 — Geometry and nuisance](g1/REPORT.md) | Residual PCA retained the Gaussian KL of the strong sparse break while dispersing the off-diagonal change. Dropping the leading axis of the historical full PCA projected out additional KL. Scale nuisance raised both rotated angular cutoffs. |
| [G2 — Covariance accumulation](g2/REPORT.md) | The Gaussian working pair LR led the sparse CLEAN screen. Correlation Frobenius led the equal-KL eight-pair screen near observed-risk reference points and retained a diffuse advantage under aligned GARCH scale. Applying scale after an unknown rotation removed CLEAN recall at the composite operating point in the factor extension. |
| [C1 — Conditional dependence](c1/REPORT.md) | Context-only moment forecasts narrowed the nonlinear oracle gap. At 32,768 TRAIN observations, the product-moment forecast still left 10.58 capped days against the causal oracle at nearby observed risks. |
| [C2 — Conditional neural pilot](c1/REPORT.md#neural-environment) | The project-pinned conda-forge Torch prefix is absent on L4. C2 stopped at environment qualification. |

The campaign uses synthetic data and separate fit, training, development, calibration, holdout and alternative seed roles as applicable. Path-maximum cutoffs come from CAL. Every comparison uses fixed endpoints with empirical risk reported by stratum. Results are exploratory and use `COMMON_NOMINAL_ONLY` labels. The campaign starts from the published C10d-R base `d900ca245e9662e8c7ada4c8fb087cf73b4880c9` and adds new code and aggregates on the exploratory branch.
