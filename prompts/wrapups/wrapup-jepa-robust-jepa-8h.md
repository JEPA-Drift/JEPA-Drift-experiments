# L4 robust monitoring and EMA campaign closeout

## Context

Exploratory mandate from L4 `4e95c82e9a50b843db44ea9953d1a4e9c192fb6c` and IA `beac51922d7d1fd5aa4572646e6ef07edb8a1dd5`. Admissions close on 2026-12-20 at 10:10 UTC. Deadline 10:46 UTC. The prior L4 deadline timer is scoped to its earlier campaign.

## Validated Results

The new idle callback reached the owning thread. The signed betting module and its L3 predecessor passed nine focused tests with warnings treated as errors. Tests cover fair-path wealth, predictable suffix and cross-trajectory isolation, shape and numeric behavior. R2 completed a 447.92-second CPU pilot. At nominal 5% and Gaussian intensity proxy .125, the Gaussian-fit HMM gave 103.59 capped days at 5.86% clean HOLD risk. The t7-fit HMM gave 117.50 days at 5.08%. Worst covariance-only risks were 34.38% and 31.25%. Both used the same t7 CAL/HOLD/ALT trajectories and clock. The report states the achieved risks and quasi-likelihood interpretation.

- `r2_metrics.csv` SHA-256 `63822880dae88d77a3b6951be56e4dbd77e25535eebe970a533f5bfdf8095803`
- `r2_pairs.csv` SHA-256 `9d5c8d76167d636db6565d2583999e240f86a5ec424e61a153d332d551d51e09`

R0 is complete. On fresh F3 TAIL with rotation, fixed soft `.30` lost 107.06 days versus 119.72 for sign CUSUM. The paired difference was −12.66 [−13.96, −11.37]. Clean HOLD risks were 3.42% and 3.91% and worst nuisance risks were 3.81% and 4.20%. Pure TAIL improved by 3.97 paired days. The one independent expansion met its recorded gate. The t7 pilot also showed a 13.36-day advantage for TAIL with rotation. The benefit belongs to the statistical score on raw innovations. Seven focused signed and predictive mask checks passed for the prepared R3 comparison.

- `r0_f3_metrics.csv` SHA-256 `f103adca14d1811e667a4b65aee09bde50007e9d70b24846781c3974a2885ef5`
- `r0_f3_pairs.csv` SHA-256 `d1f4a31a956dec7396259d5393f09939ecdbdaa26fa444d3a72d5c42e512463a`
- `r0_t7_metrics.csv` SHA-256 `8bc6e9dd8ea025652610380f0e7af63f07a2c1b39e637df2abe6bbfba1464547`
- `r0_t7_pairs.csv` SHA-256 `5b2827465937a1e70de32e2729b611681ed9fa7647e01b6236a4af606b027b78`
- `r0_f3_fresh_metrics.csv` SHA-256 `2ca4924d5ca3dc0f4d802abdbc7ffe423dbef5cc8caaba69b738bee1f030b72d`
- `r0_f3_fresh_pairs.csv` SHA-256 `4c6b29c782fc5013c60ef3f8866b0c4f93179d5ec7dd6fd0e0339cee079199b3`

R1 and R3 are complete. On HAPT an aligned target moved 41.73% and retained numerical rank four. Each aligned encoder matched 47/108 transitions versus 98/108 for raw spread. All three had zero quiet HOLD blocks with emitted alarms, and the online encoder had fewer unmatched alarms per scored hour. On t7 the aligned EMA energy loss exceeded the raw residual loss by 5.19 days on strong TAIL plus rotation at clean risks of 6.64% and 5.86%. The R3 normal-only EMA policy had 124.92 capped days versus 124.32 for the raw MLP, with near risks on TAIL plus rotation. The DEV-specified comparison contained small effects against raw MLP. Shuffled and frozen heads reached similar losses to the aligned teacher arm. The TUI callback triggered a new turn and was consumed once on the same thread.

- `r1_hapt_metrics.csv` SHA-256 `d751a69940509e5d704988c2799ad12a6beba4f6a880448373412fe62931b862`
- `r1_hapt_training.csv` SHA-256 `00ac24b4e7f5220d04b17c019fa2b3e4d2b0c2bb80aa62d9856f71f9a19f09ef`
- `r1_hapt_probes.csv` SHA-256 `85cc51bf79b07be5d31e3d71ca28b24f1202254ed5bd739fadb4b294ef329f64`
- `r1_hapt_pairs.csv` SHA-256 `2487e658c0ee270704ef67408338c4455d56a3c5279b376ebbe91e894135abc6`
- `r1_t7_metrics.csv` SHA-256 `7542b01b3e4a8c664573cdb6b389f1e8d55c974b070f30d1070f5873e0d31688`
- `r1_t7_pairs.csv` SHA-256 `466d358ed3380aeb76bd4ec7d1c7a3a35b5060739cc6a2949a7829ecc400ea51`
- `r1_t7_training.csv` SHA-256 `fa83f3b5ae5388c80f7b5a5428bdb6f83e7c64ef634efa2cd3b375a296ffa0d2`
- `r3_metrics.csv` SHA-256 `3a56939ba3dceb8a1276700c1d20ed2ef99b2aee24c2e3d990edbf3e4d22988a`
- `r3_pairs.csv` SHA-256 `fd1dcd9117a578defb211e0cc3de38e0073e36e2d19681a60d0056a694fbdb04`
- `r3_training.csv` SHA-256 `77da2d9f1bebdb2505d4352f2c8539d534b56ce68327cfac614fcec22dee881c`

R5 is complete. On independent GARCH-t and whole-vector FIT bootstrap draws, clipped FULL had 71.91 and 65.22 capped TAIL days versus 92.70 and 77.23 for the scaled soft bet. Clipped FULL had higher worst nuisance risks on each source. The normalized joint bank reached 4.30% and 7.03% clean HOLD risk with weak correlation-target recall. R0 attained-risk curves are available from the published CSVs.

- `r5_finance_metrics.csv` SHA-256 `5e9572802f10c8be2dff3c9535392c7a6c27bedb54d305bdeac232d20eb17303`
- `r5_finance_paired.csv` SHA-256 `0fecb67185102f7ae0f323f5957d43c6cbd06574a9afd307579a085048149fda`
- `r5_finance_norm.csv` SHA-256 `491d624a8394b0bf121940d9dabbc6a0f856e8c8a1bd33e90fba8d681cf2ac49`
- `r0_attained_risk.png` SHA-256 `9a5361babe51d1ab15185486181a57ad3429f017044bb5b94f07ca8efec1162a`
- `r0_attained_risk.pdf` SHA-256 `ef0739a0bd844c0ff1b902bde30f55c1674647ac131b9e9378c3d9979ed353b7`

R4 is complete. At a shared 6,431.8 seconds and 108 eligible HAPT transitions, the linear contrast matched 98 and emitted 213 unmatched alarms, versus 100 matches and 592 unmatched for raw means. Capped delay was 2.79 versus 2.07 seconds. The MLP matched 105 and emitted 447 unmatched alarms. Both contrast encoders retained rank four.

- `r4_hapt_metrics.csv` SHA-256 `08514c247d6cea5e6ce295a8afa6afa31c4b5b6be3624b781868a21a74d1fc2b`
- `r4_hapt_pairs.csv` SHA-256 `dcea9ea062f8441bb3de0a553dfc5d6eaeabb023a31402279be16f99f0e6478b`
- `r4_hapt_training.csv` SHA-256 `1e40ab6504924ffe37e390070b0d15817cbec2c6d0f13f9d78318f040a71b965`

## Errors and Dead Ends

The local evidence pack's assumed financial module was absent at the L4 base. The exact public IA file was imported and its two interfaces import under the shared interpreter. The t7-matched HMM failed to improve location loss in this pilot.

## Current State

R0 through R5 have completed. Admissions stopped at 03:52:35 UTC. The campaign timer is disarmed, twelve receipts were consumed, and the TUI resumed the same owner. The optional EEG, HAI and PAMAP2 extensions are deferred.

## Vigilance Points

The martingale reading assumes conditional central symmetry about the specified centre. Covariance-only false alarms and any-change detections have separate estimands. HAPT uses previously inspected public subjects. Finance requires independent draw keys for new roles.

## Recommendations

Retain the fixed soft-score comparison and assess the linear contrast on an independent recording cohort with the same risk and delay protocol.
