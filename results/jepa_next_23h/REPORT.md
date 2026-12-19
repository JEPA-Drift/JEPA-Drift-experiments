# JEPA-NEXT L4 exploratory campaign

`CLOSED` after the second P2 panel. Admissions stopped at 2026-12-19 18:55:03 UTC, ahead of the fixed 2026-12-20 12:04:14 UTC deadline. The work is on `explore/jepa-next-20261219-130414-l4` from NIGHT base `c353c2955995efded7272e8c9140a3867d55a10a`. All results have status `EXPLORATORY_NOT_CONFIRMATORY`. [Session budget](SESSION.json) · [Block status](STATUS.md)

## Comparative evidence

| Question | Strongest controlled evidence | Limit and next discriminating test | Status |
| --- | --- | --- | --- |
| Covariance head capacity | At fixed F3 EWMA state, the spectral head leads the historical rank-five readout. Its QML advantage spans all six frozen states, and its detection gains survive a 30-degree regime-axis rotation. | Direct grouped EWMA leads both fitted readouts on rotated F3. With the same two full emissions, the predictive HMM leads the ALIGNED gate on the three standard F3 supports. [A1/A2](A1_A2.md) · [A3](A3.md) · [F3 rotation](E4.md) · [P0 gate pilot](P0_CODEBOOK.md) | SUPPORTED_EXPLORATORILY |
| State information and HMM baseline | On matched F3 paths, the TRAIN-fitted grouped HMM beats the frozen temporal forecasts. Full emissions with fixed transitions lower capped loss by 2.49–6.84 days against grouped emissions across the tested standard and rotated laws. | Weak deployment contrast reverses the full HMM's TAIL advantage against ALIGNED. Normal deployment VALID shrinkage lowers full-HMM loss, and its weak-law gain against grouped EWMA remains uncertain. The 32-observation result concerns the privileged known filter. [A4 matched](A4_MATCHED.md) · [A5](A5.md) · [Full emissions](F3_EMISSION.md) · [Transfer](F3_TRANSFER.md) · [Retuning](F3_RETUNE.md) | SUPPORTED_EXPLORATORILY |
| Reliable contribution of aligned pretraining | The F3 equal-clock comparison selected on VALID favors ALIGNED by 3.47 days on HEAD. On fresh F1/F2, ALIGNED beats the final equal-clock TEMP snapshots at their matched budgets. | After VALID selection none of the six F1/F2 intervals favors ALIGNED, and F3 TAIL favors TEMP by 1.43 days. The same-emission gate also shows uncertain standard F3 contrasts against TEMP pre-QML. [B](B.md) · [Frozen probes](B3.md) · [F1/F2](E3.md) · [Equal-clock selection](B_CLOCK_VALID.md) · [IID controls](E_IID.md) · [P0 gate pilot](P0_CODEBOOK.md) | NOT_SUPPORTED |
| Information selection vs PCA | Fixed PCA BANK3 leads FULL on HEAD and TAIL across four financial-synthetic panels. On F3, the rank-eight predictable selector leads a fixed spread selector by 6.11 days on strong TAIL under STATIC, and by 2.08 days with identical guards. | The selector raises loss on diffuse and random residual shifts. FULL leads both three-channel banks on all five F3 alternatives. Findings concern a PCA coordinate selector. [C1](C1.md) · [C1 replication](C1_FRESH.md) · [C3 HMM](C3_HMM.md) · [Bank scaling](C3_BANK_Q95.md) · [P1 selection](P1_SELECTOR.md) | SUPPORT_SPECIFIC |
| Current-innovation representation | With fixed STATIC, rank eight and a common scan, ALIGNED improves on TEMP by 3.82 days on HEAD and 2.12 days on random residual shifts. DEV supervision improves ALIGNED on HEAD by 4.49 days against its normal-only projection on fresh paths. | Under normal-only fitting, SHUFFLED leads ALIGNED on HEAD. The equal-supervision linear prior leads the ALIGNED readout on TAIL and diffuse, and raw FULL leads it on all five alternatives. [P1 representation](P1_INNOVATION.md) · [P1 DEV projection](P1_DEV_PROJECTION.md) | SUPPORT_SPECIFIC |
| Joint location and covariance targets | Across two standard F3 panels, the hybrid leads the STATIC bank on all six translation contrasts by 5.56–31.46 capped days. It leads the all-HMM bank on all four scale contrasts by 19.14–25.84 days. | Relative to the HMM location-only rule, the joint bank adds 5.25–7.32 days on translations. Location-only HMM alarms on 95.31% and 96.48% of trajectories with correlation reflection over full exposure. [P2 target channels](P2_TARGET_CHANNELS.md) · [Second panel](P2_TARGET_CHANNELS_REPLICATION.md) | REPLICATED_EXPLORATORILY |
| Real-data readiness | The campaign used synthetic F1, synthetic-donor F2, F3 and IID controls. | The public IA adapter branch was absent at the final natural checkpoint. Transfer requires a public adapter and declared causal splits. | NOT_RUN |

### Detection claims by comparator

- **STATIC.** Against STATIC, the aligned arm gains on fresh F1 HEAD, TAIL and diffuse at the same nominal level and comparable observed risk. The three fresh F2 contrasts include zero. In the separate F3 scale-change task, STATIC leads the learned HMM on both signs of the variance change. [Financial pretext controls](E3.md) · [Variance targets](E_VARIANCE.md)
- **Grouped EWMA.** Grouped EWMA leads ALIGNED in all six fresh F1/F2 location contrasts. The aligned EWMA residual reduces normal QML slightly, with all six tuned loss intervals against the identity correction including zero. HMM forecasts improve F3 location detection when trained on the matched law. [E3](E3.md) · [Residual correction](D_RESIDUAL.md) · [HMM emissions](F3_EMISSION.md)
- **Matched pretext controls.** ALIGNED has a localized advantage, including F3 HEAD at equal clock after normal VALID selection. SHUFFLED and MOMENT can match or beat it at other supports. The empirical checkpoints, not the number of CSV rows, define the training comparisons. [B](B.md) · [Equal-clock selection](B_CLOCK_VALID.md) · [F3 transfer](F3_TRANSFER.md)
- **PCA information selector.** A better forecast fed to the same bank does not identify a better selector. C3's normalization recovers 1.75–8.99 days against the raw guarded bank, and FULL retains 4.17–11.04 days of advantage at comparable observed risks. [C3 bank scaling](C3_BANK_Q95.md)
- **Separate variance target.** Anchoring the covariance determinant boosts grouped EWMA on decreases while degrading all three anchored forecasts on increases. STATIC retains the lowest loss across both targets. [Variance determinant control](E_VARIANCE_ANCHOR.md)
- **Joint targets.** The hybrid uses jointly calibrated conditional location and frozen scale/correlation channels. On both panels it preserves the translation gain over the STATIC bank and improves scale loss over the all-HMM bank. Hybrid HOLD FPR is 5.47% and 4.49%. Full-exposure location alarm rates on covariance-only trajectories quantify nuisance sensitivity. [P2 first panel](P2_TARGET_CHANNELS.md) · [P2 second panel](P2_TARGET_CHANNELS_REPLICATION.md)

### Representative operating points

Nominal false-alarm risk is 5%. Compare rows within their displayed cohort. Loss is capped days and recall is detection-window incidence. Fit time is the additional model-fitting clock when measured in the source row. The listed batch time covers every arm in its source cohort. History describes the forecast's information and state contract. Peak process memory was not measured per arm.

| Cohort / support | Forecast or detector | Capped days | Recall | HOLD FPR | HOLD QML | History | Fit s | Batch s |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| F3 standard / HEAD | STATIC | 114.56 | 31.74% | 5.96% | 6.975 | Fixed TRAIN covariance | | 246.72 |
| F3 standard / HEAD | Grouped EWMA | 101.14 | 54.98% | 5.57% | 5.264 | Two recursive group energies | | 246.72 |
| F3 standard / HEAD | Full-emission HMM | 86.02 | 74.02% | 5.03% | 3.543 | Two predictive weights over the past prefix | 0.390 | 246.72 |
| F3 standard / HEAD | ALIGNED | 94.28 | 64.36% | 4.93% | 4.591 | 32 observations and 16 latent coordinates | 10.611 | 246.72 |
| F3 weak / TAIL | Full-emission HMM | 119.60 | 14.06% | 4.74% | 9.827 | Two predictive weights over the past prefix | 0.387 | 246.04 |
| F3 weak / TAIL | ALIGNED | 117.76 | 18.46% | 5.62% | 7.861 | 32 observations and 16 latent coordinates | 10.611 | 246.04 |
| F1 fresh / TAIL | Grouped EWMA | 111.98 | 40.62% | 4.74% | 6.552 | Two recursive group energies | | 300.92 |
| F1 fresh / TAIL | ALIGNED | 113.63 | 35.55% | 3.96% | 6.629 | 32 observations and 16 latent coordinates | 10.448 | 300.92 |
| F1 fresh / TAIL | Endpoint TEMP_CLOCK | 115.16 | 31.25% | 4.35% | 6.706 | 32 observations and 16 latent coordinates | 10.441 | 300.92 |
| F3 Q95 / TAIL | Grouped HMM + FULL | 87.45 | 86.04% | 5.52% | 4.195 | HMM weights and full sequential score | 0.326 | 279.65 |
| F3 Q95 / TAIL | Grouped HMM + raw bank | 100.36 | 71.58% | 4.98% | 4.195 | HMM weights and three bank scores | 0.326 | 279.65 |
| F3 Q95 / TAIL | Grouped HMM + scaled bank | 91.63 | 79.79% | 4.83% | 4.195 | HMM weights and three scored components | 0.326 | 279.65 |
| F3 variance / decrease | STATIC | 16.46 | 98.24% | 5.42% | 6.977 | Fixed covariance and two CUSUM states | | 47.36 |
| F3 variance / decrease | Grouped HMM | 30.46 | 99.02% | 4.10% | 4.205 | HMM weights and two CUSUM states | 0.327 | 47.36 |
| F3 variance / decrease | Anchored grouped EWMA | 56.94 | 100.00% | 4.39% | 5.413 | Group energies and two CUSUM states | | 47.36 |

[Standard F3 CSV](F3_TRANSFER_STANDARD.csv) · [Weak F3 CSV](F3_TRANSFER_WEAK.csv) · [Fresh F1 CSV](B_F1_NIGHT.csv) · [F3 bank CSV](C3_BANK_Q95.csv) · [Anchored variance CSV](E_VARIANCE_ANCHOR.csv)

## Scientific protocol and scope

Deployable forecasts are past-only and use normal TRAIN or VALID fits. Known simulator filters are privileged diagnostics. CAL and HOLD are distinct, and the complete bank or CUSUM maximum receives its own threshold. The F2 synthetic donor construction keeps TRAIN, VALID, REF and EVAL donors separate. Location intervals pair signs within an ALT base and condition on the trained fits, the calibration sample and the tested panel. F1, F2 and F3 are generator designations. In this campaign location J is a Gaussian reference proxy. The variance task uses explicit post/pre covariance ratios. The event procedure monitors from the start, scores lag from the day-126 onset and charges 125 days for a prealarm, miss or late first alarm.

A logistic gate between common full TRAIN emissions leaves the three standard F3 ALIGNED-versus-TEMP pre-QML loss intervals compatible with zero. MOMENT CROSS and the full HMM lead on every standard support. On weak F3 the three HMM contrasts include zero. TEMP pre-QML has lower observed loss with a higher HOLD false-alarm rate. Current-innovation representation and selection remain separate attribution questions. [P0 gate pilot](P0_CODEBOOK.md)

## Execution and reproducibility

The campaign consumed 39 successful receipts across 31 scientific jobs, six read-only missions and two probes. The resumed work contributed six timed science phases and 409.65 seconds. Across both owners, 40 science phases total 8,025.44 seconds, excluding shared lock waits, development checks and review time. Across six missions, the Claude CLI reports 2,118.014 seconds and a nominal model-price estimate of USD 7.758510, of which USD 1.590259 comes from the resumed session. Account charges and quota balance are unavailable.

The branch contains block reports with runnable commands, paired CSVs and figures computed from them. See [P0 gate pilot](P0_CODEBOOK.md), [P1 selection](P1_SELECTOR.md), [P1 representation](P1_INNOVATION.md), [P1 DEV projection](P1_DEV_PROJECTION.md), [P2 first panel](P2_TARGET_CHANNELS.md) and [P2 second panel](P2_TARGET_CHANNELS_REPLICATION.md). The worktree retains the private state, checkpoint inputs, sealed inputs and receipts.

The closing check passed 23 targeted tests and Pyflakes on the changed Python modules. All 18 new CSV hashes matched the handover and the links in eight reports resolved. Timings exclude the two earlier geometry qualification checks.

## Deferred work

The neural selector on a frozen learned coordinate frame remains open. The matched rank-eight representation comparisons and DEV follow-up support localized effects, with stronger linear comparators across the tested supports. P3's non-HMM law and public-data transfer are deferred. The reproduced gain supports the hybrid as a simple comparator for transfer, with covariance-only nuisance measured separately when the declared target is location.
