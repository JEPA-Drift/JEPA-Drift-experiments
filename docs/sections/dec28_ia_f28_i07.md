# F28-I07 | Conditional symmetry boundary and Odd Page response

At capital 20, the unfiltered AR stream produced 418 HOLD alarms in 1,024 epochs, the frozen estimated-center arm produced 83, and the true-center arm produced 41. Epoch calibration brought the corresponding capital readings to 53, 57 and 50 alarms. The matched martingale-difference stream and correctly filtered AR gave identical decisions on the shared innovations.

## Matched model and scope

The martingale-difference stream and stationary AR have the same daily Gaussian marginal covariance after the declared calendar scale. The AR coefficient is 0.4 and its innovation gain is the square root of 0.84. Its independent initial state has the stationary law and is disclosed before the first monitored day. The true predictor uses the previous normalized row. The fitted predictor freezes the coordinatewise intercepts 0.04180 and 0.00242 and slopes 0.35838 and 0.37055 from an independent clean 375-pair FIT. Both filtered AR arms use the declared innovation gain.

The signed pulse shifts the standardized innovations by ±(0.4, 0.4) on days 126–250. In both processes the conditional Gaussian KL is 0.106667 nats/day inside the pulse and zero outside that window. The common initial law contributes zero, giving 13.333333 nats over each full path. The raw AR observation retains a response after the pulse. Per coordinate its normalized mean response is 0.36661 on day 126, 0.61101 on day 250 and 0.24440 on day 251. Correctly filtered responses recover the shared innovations.

All arms use the unchanged F28-I06 odd feature, predictable stake, complete start/sign capital and bilateral working-score Page. Only the correctly centered martingale-difference and AR arms have the lifetime bound at capital ≥ 20. The same numerical crossing on raw or fitted-center AR is descriptive. Independent strict epoch calibration targets one exchangeable 375-day epoch at nominal 0.05, with rank 488 on each arm's 512 CAL bases. No run-length claim is evaluated.

The finite reflected-innovation AR witness has a mean-one factor at the correct center. At raw zero the conditional factor means straddle one across pasts, and the complete two-sided capital mean is 1.003799 in that witness. The mean-zero asymmetric witness gives factor means 0.810403 and 1.189597 across signs. These exact witnesses separate marginal and conditional symmetry and the stronger requirements of the factor.

## Attained risk and detection

Each cell has 1,024 HOLD epochs and 128 ALT bases per sign. The pooled ALT denominator of 256 reuses the same 128 bases across signs. A useful alarm is the first alarm on days 126–250. A first alarm on days 65–125 is a prealarm. Capped loss is inclusive delay on a useful alarm and 125 days otherwise.

| Input and reading | HOLD alarms | HOLD prealarms | ALT useful / 256 | ALT prealarms / 256 | Mean capped loss, days |
|---|---:|---:|---:|---:|---:|
| Correct innovations, capital ≥ 20 | 41 | 3 | 248 | 0 | 60.47 |
| Correct innovations, epoch capital | 50 | 4 | 249 | 0 | 58.75 |
| Correct innovations, epoch Page | 59 | 3 | 244 | 2 | 54.42 |
| Unfiltered AR, capital ≥ 20 descriptive | 418 | 50 | 250 | 6 | 38.15 |
| Unfiltered AR, epoch capital | 53 | 1 | 253 | 0 | 61.83 |
| Unfiltered AR, epoch Page | 51 | 1 | 251 | 2 | 57.63 |
| Frozen estimated center, capital ≥ 20 descriptive | 83 | 4 | 248 | 0 | 56.90 |
| Frozen estimated center, epoch capital | 57 | 2 | 247 | 0 | 60.30 |
| Frozen estimated center, epoch Page | 58 | 3 | 248 | 2 | 58.09 |

The two correctly centered arms share one row in the report because their paired decisions are identical. The archived tables preserve both arms and both signs. The initial-value atom of the capital maximum appeared in 2 CAL and 10 HOLD paths for each correct arm, 2 and 8 for the fitted arm, and zero in both roles for raw AR. The Page maxima had zero initial-value atoms.

At the calibrated epoch boundary, raw AR versus true-center AR increased capped loss by 3.09 days for capital (paired 95% interval 1.75 to 4.42) and by 3.21 days for Page (2.05 to 4.36). Raw AR had more useful hits for both, with useful hits later on the paths detected by both procedures. The attained risks are separate observed operating points. At capital 20, the faster raw response comes with 377 additional HOLD alarms. The fitted-center calibration also changes the risk and delay, conditional on its one independent FIT. The scope and power results support keeping this bounded control without expansion.

[Runner](../../experiments/dec28_ia_f28_i07.py) · [F28-I06 kernel and valid-null benchmark](dec28_ia_f28_i06.md) · [DEV profile](../../results/dec28_ia/f28_i07_conditional_boundary_profile/) · [Pilot tables](../../results/dec28_ia/f28_i07_conditional_boundary_pilot/)
