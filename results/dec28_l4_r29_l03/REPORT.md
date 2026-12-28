# R29-L03 paired W101 normal-score baseline

The W101 I0 linear and NONLINEAR_SHARED cells share one generator world. NONLINEAR_SHARED leaves even columns unchanged and applies asinh to odd columns. Each cell has matched PRETRAIN fits, raw PCA4/8 and PRETRAIN-only normal-score PCA4/8. The inverse PCA8 uses privileged generator information and is identical to raw PCA8 in the linear cell. The neural arms use the two-pass odd map with an independently estimated input center.

The diagonal LR-JS Page detector runs continuously for 375 ticks. The fixed positive mean and shared-covariance episodes occupy ticks 126–189. At nominal 0.05, each arm uses the larger of the two strict condition-specific rank cuts from 512 CAL bases per condition. HOLD uses 1,024 and ALT uses 128 bases per condition and cell. The audit matched all 18 CAL cuts, 36 HOLD cells, 72 ALT partitions and 144 saved ALT first-hit paths. The 12 primary nonlinear useful-loss contrasts and the 3,456 saturation rows were also checked against the saved data and registered denominators.

## Nonlinear cell

Useful hits are out of 128 and HOLD alarms are out of 1,024. The counts in each cell are ordered JEPA8 / raw PCA8 / normal-score PCA8. Loss differences are in ticks, with pointwise paired 95% intervals conditional on the fitted states and CAL. A useful alarm contributes its delay from onset, and every other path contributes 125 ticks.

| Target | Condition | Useful hits | HOLD alarms | JEPA − raw | JEPA − normal score | Normal score − raw |
|---|---|---:|---:|---:|---:|---:|
| Mean | CLEAN | 74 / 60 / 51 | 36 / 3 / 1 | −9.21 [−14.67, −3.75] | −15.14 [−21.11, −9.17] | +5.93 [2.73, 9.13] |
| Mean | X2 | 78 / 56 / 48 | 39 / 62 / 47 | −11.44 [−19.39, −3.49] | −17.18 [−25.51, −8.85] | +5.74 [1.78, 9.71] |
| Covariance | CLEAN | 7 / 0 / 0 | 36 / 3 / 1 | −5.44 [−9.41, −1.46] | −5.44 [−9.41, −1.46] | 0, degenerate |
| Covariance | X2 | 7 / 10 / 9 | 39 / 62 / 47 | +2.39 [−3.59, 8.37] | +2.01 [−3.42, 7.44] | +0.38 [−3.06, 3.82] |

The fitted normal-score map increases mean-target loss relative to raw PCA8 in both conditions. The JEPA8 mean-target difference persists against this baseline at the observed risks. The CLEAN covariance comparison has no useful hits from either PCA8 arm, so their paired useful loss is constant and its interval is absent. In X2 all three covariance intervals include zero.

The shuffled-target odd arm records 76 and 79 mean useful hits in CLEAN and X2, at 21 and 55 HOLD alarms, compared with JEPA8's 74 and 78 at 36 and 39 alarms. Both width-unmatched PCA4 mean baselines record at least 108 useful hits in each condition. The privileged inverse PCA8 records 45 and 48 mean useful hits. The controls and differences in attained risk leave predictive-training attribution and equal-population-risk ordering unresolved. The result is specific to this fitted transform, generator world and operating policy.

## Paired linear cell and cost

Linear JEPA8 / raw PCA8 / normal-score PCA8 mean hits are 73 / 45 / 51 in CLEAN and 82 / 48 / 48 in X2. Their HOLD alarms are 35 / 0 / 1 and 40 / 36 / 47. The tables identify cross-cell comparisons as paired and retain the other controls, prealarms, first-hit partitions and episode-capped loss.

In the nonlinear ALT stream, 36,916 of 6,144,000 identity-coordinate entries and 34,422 of 6,144,000 asinh-coordinate entries fall strictly beyond their column's PRETRAIN range. The saturation table keeps lower and upper counts per column, role, target, condition and tick range. The median online-map times per 1,024 nonlinear rows are 22.58 ms for odd JEPA8, 0.225 ms for raw PCA8, 13.71 ms for normal-score PCA8 and 0.850 ms for inverse PCA8.

The final job took 342.11 seconds wall time and reached 1,112,032 KiB peak process RSS. All four nonlinear neural states and PCA8 match the pilot lineage. The source commit is `04a3b76989934f6474ccf0d4b8a76c3eb91a6f7a`. [Protocol lock](LOCK.json), [DEV witness](DEV_RUN.json), [CAL cuts](CAL.json), [HOLD table](HOLD.csv), [ALT table](ALT.csv), [saturation table](SATURATION.csv) and [run receipt](RUN.json).
