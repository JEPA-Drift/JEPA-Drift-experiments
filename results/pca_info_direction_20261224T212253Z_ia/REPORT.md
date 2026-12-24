# Information concentration and predictable adaptive direction

Status `EXPLORATORY_NOT_CONFIRMATORY`. The campaign studies mean changes in monitored observations. The first experiment uses a known iid Gaussian null. Transfer to a fitted covariance model measures finite-epoch risk and first-hit delay for working scores.

## Information and the score

In the identity-covariance model with post-change mean θ, the full daily KL is J = ‖θ‖²/2. For an estimate a measurable before the observation, the increment is a′Y − ‖a‖²/2. The Gaussian moment-generating function gives conditional expectation one for its exponential under the null. Its post-change conditional mean is J − ‖a−θ‖²/2. An estimate can point in a useful direction and still lose evidence through its magnitude error. The squared cosine with θ measures J retained by projection onto that unit direction when the estimate is nonzero. Its value describes a different quantity from the realized increment.

Page accumulation resets at zero. The epoch threshold is fitted to maxima over the scored days in an independent CAL cohort. A different conditional distribution or a fitted whitening frame changes the likelihood interpretation. The window-limited CUSUM literature motivates updating from past observations. This pilot calibrates a finite epoch, using a distinct clock and banks of estimators. [Xie, Moustakides and Xie, 2023](https://doi.org/10.1109/TIT.2023.3274646).

## M1 Gaussian pilot at K=20

At J=0.22314 and nominal 0.05, LR-JS reduced the mean capped loss for unknown sparse shifts from 91.72 to 68.83 days relative to historical INFO. The paired loss difference was −22.89 days with an exploratory 95% interval [−27.09, −18.70]. HOLD alarms were 15/256 and 16/256, respectively. At nominal 0.025 the losses were 76.54 and 99.68 days, with 5/256 and 6/256 HOLD alarms. Each pair of risk estimates describes two operating points. [K=20 power](gaussian_k20/OUTCOMES.csv), [paired contrasts](gaussian_k20/PAIRED.csv), [HOLD risk](gaussian_k20/HOLD.csv).

| Unknown sparse, K=20, J=0.22314, nominal 0.05 | HOLD alarms | Useful hits / 128 | Capped loss, days | Useful-hit delay, days |
|---|---:|---:|---:|---:|
| LR-JS bank | 15/256 | 121 | 68.83 | 65.58 |
| Unshrunk LR bank | 23/256 | 116 | 72.57 | 67.15 |
| INFO-MIX-W128 | 16/256 | 119 | 91.72 | 89.20 |
| PREFIX-MIX-W128 | 21/256 | 121 | 82.19 | 79.71 |
| FULL-MIX | 23/256 | 125 | 77.67 | 76.54 |
| Head/tail bank | 24/256 | 112 | 92.24 | 87.56 |
| Direction-and-magnitude oracle | 8/256 | 124 | 33.60 | 30.65 |

At J=0.05, LR-JS recalled 21/128 unknown sparse shifts against 5/128 for INFO, with losses of 116.18 and 124.37 days. In the corresponding weak HEAD and TAIL cells, the head/tail bank recalled 30/128 and 39/128 at 24/256 HOLD alarms. Fixed head and tail masks receive partial or full support overlap by design when tested on their matching family. Their joint maximum pays one calibration cutoff for the four fixed masks. The oracle uses the true direction up to sign and the true magnitude. Its two signs share one cutoff. [K=20 power](gaussian_k20/OUTCOMES.csv), [cutoffs](gaussian_k20/CUTOFFS.csv), [HOLD risk](gaussian_k20/HOLD.csv).

In the stronger unknown sparse cell with a 64-day window, LR-JS and unshrunk LR both retained about 0.596 of projected directional information on day 190. The expected increment was 0.122 nats/day for LR-JS and 0.066 for unshrunk LR. The difference comes from amplitude shrinkage. On day 126, when the estimate still uses the pre-break history, the respective gains were −0.009 and −0.151 nats/day. The diagnostics use the true shift offline. [Direction diagnostics](gaussian_k20/DIAGNOSTICS.csv).

Each width uses 128 CAL and 256 HOLD epochs, and 64 independent ALT bases per drift and J with two signed shifts on the same background. The cohorts are disjoint by seed. Warm-up days 1–64 enter the estimates, the first score is day 65, and the change starts day 126 without an onset reset. First hits on days 126–250 are useful. The loss is day minus 125 for useful hits and 125 for early, late and missed first hits. Paired intervals use averages over the two signs within each base. The four-window LR-JS bank took 0.75 ms per ALT path in the K=20 run. INFO-MIX-W128 took 16.74 ms per path with the existing all-starts scan. These are implementation timings for the scored suites. [Design](gaussian_k20/DESIGN.json), [cost](gaussian_k20/COST.csv).

## M1 Gaussian pilot at K=97

For stronger unknown sparse shifts, LR-JS returned 102.63 days of capped loss at nominal 0.05, compared with 117.86 for FULL-MIX at similar observed HOLD counts, 12/256 and 11/256. The difference versus INFO was −19.55 days with a pointwise paired 95% interval [−26.05, −13.05], alongside 12/256 versus 5/256 HOLD alarms. At nominal 0.025 the losses were 107.70 and 123.02 days with 5/256 and 3/256 HOLD alarms. The attained-risk differences limit the comparisons to their observed operating points. [K=97 power](gaussian_k97/OUTCOMES.csv), [paired contrasts](gaussian_k97/PAIRED.csv), [HOLD risk](gaussian_k97/HOLD.csv).

| Unknown sparse, K=97, J=0.22314, nominal 0.05 | HOLD alarms | Useful hits / 128 | Capped loss, days | Useful-hit delay, days |
|---|---:|---:|---:|---:|
| LR-JS bank | 12/256 | 59 | 102.63 | 76.46 |
| Unshrunk LR bank | 19/256 | 28 | 112.97 | 70.00 |
| INFO-MIX-W128 | 5/256 | 15 | 122.17 | 100.87 |
| PREFIX-MIX-W128 | 9/256 | 42 | 119.25 | 107.48 |
| FULL-MIX | 11/256 | 48 | 117.86 | 105.96 |
| Head/tail bank | 16/256 | 2 | 124.94 | 121.00 |
| Direction-and-magnitude oracle | 17/256 | 124 | 28.98 | 25.89 |

Weak unknown sparse shifts yielded 3/128 useful hits for LR-JS, none for INFO and 96/128 for the direction-and-magnitude oracle at nominal 0.05. LR-JS minus INFO loss was −1.06 days [−2.54, 0.41]. For strong diffuse shifts the FULL mixture recalled 61/128 and LR-JS recalled 59/128, with 117.52 and 110.34 days of loss. Useful-hit delay is conditional on which paths alarm and can fall when recall falls. [K=97 power](gaussian_k97/OUTCOMES.csv), [paired contrasts](gaussian_k97/PAIRED.csv).

For the stronger unknown sparse shift at day 190 with a 64-day window, LR-JS retained 0.224 of the injected Gaussian information along its estimated direction at K=97, compared with 0.596 at K=20. At K=97 its mean expected increment was 0.034 nats/day, versus −0.557 for the unshrunk estimator with projected fraction 0.229. Shrinkage reduced amplitude error. Directional retention fell at the larger width. In this implementation the K=97 LR-JS bank spent 2.50 ms per ALT path and INFO-MIX-W128 spent 64.40 ms per path. [K=97 diagnostics](gaussian_k97/DIAGNOSTICS.csv), [K=20 diagnostics](gaussian_k20/DIAGNOSTICS.csv), [K=97 cost](gaussian_k97/COST.csv).

The transfer uses LR-JS as the single finalist. The selection was frozen from the base-averaged DEV loss, with equal weight on all 16 cells across both widths, two KL values and four support families. LR-JS averaged 108.87 days, followed by capped full mean at 110.66. The selection compares the jointly calibrated window banks at a nominal DEV level of 0.05. The reported HOLD and ALT operating points use separate frozen CAL cutoffs. The pilot omitted Huber and multiscale controls. [Selection receipt](M2_SELECTION.json), [K=20 DEV](gaussian_k20/DEV.csv), [K=97 DEV](gaussian_k97/DEV.csv).

The figures show attained risk against capped loss, paired differences against INFO and PREFIX, and the offline trade-off between direction retention and increment gain. The risk figure shows pointwise intervals on each axis. [Risk and loss](../../figures/pca_info_direction_20261224T212253Z_ia/m1/m1_risk_loss.pdf), [paired loss contrasts](../../figures/pca_info_direction_20261224T212253Z_ia/m1/m1_paired_loss.pdf), [direction learning](../../figures/pca_info_direction_20261224T212253Z_ia/m1/m1_direction_gain.pdf).

## M2 factor geometry and clean transfer

For a fixed fitted map A, the retained daily Gaussian KL is `0.5 (Aδ)ᵀ (AΣAᵀ)⁻¹ (Aδ)`. The calculation uses the population covariance in the fitted frame, including its off-diagonal entries. The fitted PC1 accounts for 33.20% of population variance and retains 99.998% of the KL of a market shift. The first eight fitted axes account for 52.93% of variance and retain 7.53% of the average residual-shift KL. All 96 axes after removing PC1 retain 99.97% of residual-shift KL and 2.58% of market-shift KL. The invertible full map retains the full KL of both shifts. [Gaussian geometry](transfer_gaussian/GEOMETRY.csv), [fitted covariance](transfer_gaussian/COVARIANCE.csv), [variance and information figure](../../figures/pca_info_direction_20261224T212253Z_ia/m2_gaussian/m2_geometry.pdf).

At J=0.05, the market proxy `I/M(d,γ)` is 0.04262 at d=1 and 0.01252 at d=97. It peaks at d=1 over the tested market prefixes and at the full available width for each residual-shift geometry. The fixed γ=7,500 specifies the evidence cost. The proxy describes information concentration with a dimension penalty. The measured operating points use CAL cutoffs and first-hit outcomes. [Gaussian geometry](transfer_gaussian/GEOMETRY.csv), [transfer design](transfer_gaussian/DESIGN.json).

| CLEAN Gaussian, CLEAN cutoff, J=0.22314, nominal 0.05 | HOLD alarms | Market useful hits / 128 | Market capped loss, days | Residual useful hits / 128 | Residual capped loss, days |
|---|---:|---:|---:|---:|---:|
| Full PCA, LR-JS | 10/256 | 50 | 108.51 | 62 | 107.28 |
| Residual PCA, LR-JS | 9/256 | 0 | 125.00 | 59 | 108.30 |
| Full PCA, INFO | 15/256 | 80 | 111.74 | 17 | 122.93 |
| Full PCA, PREFIX | 10/256 | 10 | 123.60 | 12 | 123.42 |
| Full PCA, FULL-MIX | 10/256 | 16 | 122.88 | 20 | 122.72 |
| Full PCA, Huber mixture | 9/256 | 16 | 122.86 | 30 | 121.83 |

In the stronger clean residual cell, full-frame LR-JS minus FULL-MIX loss was −15.44 days [−20.02, −10.85] at the same observed count of 10/256 alarms. Dropping PC1 within LR-JS changed residual loss by +1.02 days [−0.24, 2.27] and market loss by +16.49 days [11.18, 21.81]. The pointwise paired intervals average both signs within base. For the weaker clean target, full-frame LR-JS had four useful market hits and three useful residual hits. Under the composite cutoff every clean alternative cell had zero useful hits at both nominal levels. In the stronger scaled cells, full-frame LR-JS gave 12/128 market hits and 10/128 residual hits with 17/256 HOLD alarms in the scale stratum and 0/256 in CLEAN. [Gaussian power](transfer_gaussian/POWER.csv), [paired contrasts](transfer_gaussian/PAIRED.csv), [Gaussian risk](transfer_gaussian/RISK.csv).

Full-frame LR-JS spent 2.46 ms per ALT path in the fitted Gaussian run, versus 66.46 ms for INFO-MIX-W128 and 64.96 ms for FULL-MIX. The path scorers ran single-threaded. These timings describe the current NumPy implementations and include the four window lengths for LR-JS. [Gaussian cost](transfer_gaussian/COST.csv).

## M2 scale stress on the fitted factor spectrum

At nominal 0.05, CLEAN-only calibration allowed the scale step to trigger false alarms on 244/256 GARCH-t7 epochs and 185/256 block-bootstrap epochs for the full-frame LR-JS arm. FULL-MIX triggered on all 256 null epochs in both stress worlds. The clipped Huber mixture still triggered on 242/256 and 227/256. These are null epochs for a location detector. Composite calibration reduced attained worst-stratum risk substantially and also removed most useful detection of the weak shifts. [GARCH-t7 risk](transfer_garch_t7/RISK.csv), [bootstrap risk](transfer_block_boot_t7/RISK.csv).

| LR-JS full PCA, nominal 0.05 | CLEAN-only alarms, clean / scale ×2 | Composite alarms, clean / scale ×2 | Scale ×2 residual ALT hits, CLEAN-only → composite | Composite capped loss, days |
|---|---:|---:|---:|---:|
| GARCH-t7 | 10/256, 244/256 | 0/256, 11/256 | 108/128 → 4/128 | 123.85 |
| Whole-vector bootstrap | 9/256, 185/256 | 0/256, 9/256 | 39/128 → 0/128 | 125.00 |

With composite cutoffs, every arm and projection missed the useful window for both targets in the bootstrap. Every arm and projection also missed the useful window on the clean GARCH-t7 alternatives. In scaled GARCH-t7, the full-frame LR-JS arm recalled 3/128 market shifts and 4/128 residual shifts. At day 190 for the weak residual target, fitted-score squared direction error rose from 0.124 to 1.020 under the scale step in GARCH-t7 and from 0.176 to 1.026 in the bootstrap. The post-scale covariance would reduce the Gaussian reference J from 0.05 to 0.0125 with the same raw shift. This reference sets the shift for both stress generators. [GARCH-t7 power](transfer_garch_t7/POWER.csv), [bootstrap power](transfer_block_boot_t7/POWER.csv), [GARCH-t7 alignment](transfer_garch_t7/ALIGNMENT.csv), [bootstrap alignment](transfer_block_boot_t7/ALIGNMENT.csv).

Each background uses one independent 4,096-day FIT draw, Ledoit–Wolf whitening, 128 CAL and 256 HOLD bases, and 64 ALT bases per target with paired signs. The bootstrap draws circular blocks of 16 complete vectors from one centered synthetic donor independent of FIT. Inference for that background is conditional on the donor and FIT. GARCH-t7 innovations have independent latent coordinate volatility processes. The nuisance doubles the centered returns from day 126 before the fixed raw shift is added. The composite cutoff is the larger of the two per-stratum CAL cutoffs. The Huber mixture clips fitted scores and applies fixed FIT moments before the same full mixture scan. [GARCH-t7 design](transfer_garch_t7/DESIGN.json), [bootstrap design](transfer_block_boot_t7/DESIGN.json).

The GARCH-t7 figure pairs the maximum attained risk across the two null strata with the corresponding capped loss on scaled alternatives. Its vertical axis focuses on the neighborhood of the 125-day loss cap. The intervals are pointwise approximations. [Composite risk versus capped loss](../../figures/pca_info_direction_20261224T212253Z_ia/m2_stress/m2_transfer_garch_t7.pdf).

## Decision table

| Question | Existing evidence | IA decision and limit |
|---|---|---|
| Information conservation | Stream 32 Gaussian estimated an INFO−FULL F2 RMST difference of −1.009 days at comparable attained FPR on its frozen N239 fit. The preregistered HEAD comparison passed its geometry gate. [Gaussian audit](../../prompts/AUDIT-stream-32-full-gaussian-20261122.md) | Preserve the market factor as a separate channel when market location is a target. Explained variance failed to track the residual-shift information in the leading prefixes. |
| Dimension cost | The same Gaussian study reported −4.679 days against PREFIX on F2 under its RMST protocol. The Student-t7 full study reported 28 qualified and 59 inconclusive HOLD cells with zero confirmatory contrasts. [Gaussian audit](../../prompts/AUDIT-stream-32-full-gaussian-20261122.md), [t7 wrapup](../../prompts/wrapups/wrapup-32-t7.md) | LR-JS reduced amplitude error and lowered capped loss for stronger clean Gaussian shifts. The loss is an epoch-specific first-hit measure. The dimension proxy is descriptive. |
| Unknown support | F3's 97-dimensional bootstrap gave 34/96 useful HEAD shifts for HEAD4 and 45/96 useful TAIL shifts for TAIL4. FULL had zero in those targets. Worst HOLD counts were 1/192, 3/192 and 6/192 respectively. [F3](../pca_robust_next_8h/REPORT.md#f3-financial-support-and-dimension) | Strong unknown sparse shifts benefited from causal estimation. Weak K=97 shifts remained difficult, despite high oracle recall. Matching HEAD/TAIL masks have privileged support in their corresponding families. |
| Nuisance | F6's standardized-direction mixture reduced loss versus the raw-direction mixture under a scale switch, with source-dependent comparisons against the fixed bank. F15-R's EWMA contrast missed both continuation gates. The IA-R1/R2/P1 follow-up retained direct Kendall as a dependence reference and found no stable multivariate improvement. [F6](../pca_robust_next_8h/REPORT.md#f6-l4-past-direction-under-a-scale-switch), [F15-R](../pca_audit_claude_only_20261220T224825Z/REPORT.md), [IA robust sensors](../pca_robust_sensors_20261224T184854Z_ia/REPORT.md) | Calibration that included the scale step sharply lowered null alarms and left little weak-location power. Direct Kendall stays the dependence reference. The present conclusions concern the mean of P(X). |
| Native risk | Reduced D6 HOLD risk was 9.15% for INFO, 31.30% for PREFIX and 89.90% for FULL under its transported cutoffs. The released decision was `NULL_FAILED_NO_GAIN_CLAIM`. The separate D1 inventory recorded one disjoint 375-session HOLD epoch. [D6 wrapup](../../prompts/wrapups/wrapup-32-d6.md), [D1 exposure inventory](../pca_audit_next_20261220T215208Z/EXPOSURE.csv) | The new risk figures describe simulated epochs conditional on FIT and CAL. A native alarm count measures exposure and burden when the true change history is unknown. |

## Source gate

The D2 and ordinary D3 loaders materialize the full panel, and the D2 build contract extends through June 2025. The existing bounded D3 value reader requires an authenticated read-only VI.2 fixture mount. The mount was absent on IA. The campaign therefore selected the synthetic factor-spectrum fallback for transfer. The historical comparison uses published reports and aggregates. The access decision used loader source and mount metadata only. [D2 loader](../../jepadrift/data_loader/articleB.py), [D3 bounded reader](../../experiments/pca_info_online_native.py).
