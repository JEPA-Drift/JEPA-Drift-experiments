# J04 scientific reception of the Gaussian JEPA pilot

**Technical reception `PASS`. Scientific reception `DESCRIPTIVE_ONLY_UNDER_NULL_INCONCLUSIVE`.** The frozen primary JEPA fit shows weak representation diagnostics and slower detection than `PCA_COMMON8_FULL` in three of the four families under their separately calibrated thresholds. The tail-residual family shows weak detection for both methods. This is a negative descriptive result for one fit. HOLD does not establish comparable FPR, and the pilot supports no confirmatory gain claim. Work stops before C90 integration.

## Design and execution

The signed C00 GO SHA-256 is `fb607548160f6e9b188c5fad479ca0490f90ac52b18b58e0b6549ce90336fa1b` and binds design `9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba`, base `754a14c37831f7ef380fe45fd7506236e5fb60ab`, the qualified 46-file source manifest and the measured profile. The signed bytes matched the C00 copy. Runtime used one pinned logical CPU and conda-forge Torch 2.14.1 CPU. The signed GO sets `alt_on_null_failed=false`. [Frozen design and qualification](../../logs/jepa_gaussian/READY_FOR_JEPA_GO.md)

The data were synthetic Gaussian observations in 239 dimensions. The primary network used fit 0, seed 1 and latent dimension 8. The no-coupling arm supplied diagnostic controls only. Preprocessing and comparators used 1,000 REP_TRAIN rows. Epoch selection used 500 REP_VALID rows and normalization used 1,000 independent READOUT_FIT rows. At monitoring horizon 250, 200 null and 80 shifted DEV paths, 199 CAL paths, 399 HOLD paths and 200 ALT paths used disjoint role keys. The seven cells reused the same paths and shifts within each cohort. ALT used 50 paths per family, a step at day 1 and 0.25 nat of Gaussian KL per observation in returns. The latent likelihood score is a working score with a common prior of `0.0034068772765664954` per coordinate.

| Resource | Projected | Observed | Signed cap |
|---|---:|---:|---:|
| CPU seconds | 17,470.27 | 5,519.32 charged, 5,519.99 cgroup | 26,206 |
| Wall seconds | 17,544.76 | 5,547.59 | 26,318 |
| RAM bytes | 1,886,323,936 | 1,518,727,168 | 2,829,485,904 |
| Scientific stage disk bytes | 8,705,079.168 | 4,845,568 at close | 13,057,619 |
| CPU jobs | 1 | 1 | 1 |
| GPUs | 0 | 0 | 0 |

The frozen projection covered 541,000 extracted day-views and budgeted up to 200 epochs per arm. The two arms stopped after 21 and 31 epochs. The single session closed cleanly, drained canonical FD9 and recorded all seven original phase digests. Auto-resume was enabled for a transient interruption with matching original seals and positive residual budget. That branch was never exercised at pilot scale. [Job receipt](../../logs/jepa_gaussian/j03.NiffWX8s/job.receipt.json) · [Charged resource ledger](../../logs/jepa_gaussian/budgets/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba.json) · [Cgroup counters](../../logs/jepa_gaussian/j03.NiffWX8s/cgroup.final)

## Pretext learning and readout

Latent losses are MSE in each arm's own frozen EMA-target units. Gain is `1 − model/constant` within the same arm. Ridge uses standardized observations as its response.

| Arm | Epochs run / selected | Validation MSE epoch 1 | Selected model MSE | Constant MSE | ID4-only MSE | Gain over constant | Ridge MSE / R² |
|---|---:|---:|---:|---:|---:|---:|---:|
| Primary | 21 / 11 | 0.921275 | 2.03678e-4 | 5.12821e-5 | 3.85883e-5 | −2.97171 | 0.24314 / 0.75514 |
| No coupling | 31 / 21 | 0.875818 | 7.19905e-5 | 4.76920e-5 | 3.89265e-5 | −0.50949 | 0.89149 / 0.11148 |

Both arms predict worse than the constant. The primary model MSE is 3.97 times its constant baseline and ID4-only also improves on that constant. The primary validation MSE falls about 4,523-fold while its variance penalty stays close to the zero-variance value of 0.99 for `var_eps=1e-4`. Its train pretext MSE at the selected epoch is `2.43423e-4` and its variance penalty is `0.989957`. The no-coupling values are `7.34205e-5` and `0.989889`. The observation ridge has appreciably higher R² in the primary arm, where coupling is present. The latent gain does not improve with coupling, so the prespecified flag is `coupling_readable=false`. The low loss, near-saturated variance penalty and weak readout support a diagnosis of scale shrinkage and effective dimensional collapse in this fit. They do not identify the cause of the training failure by themselves. [Training and controls](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/training_metrics.csv)

| READOUT_FIT channel | Raw numerical rank | RankMe | Sample SD range | Off-diagonal covariance energy fraction |
|---|---:|---:|---:|---:|
| JEPA odd | 8 | 1.685 | 1.1751e-4–1.4515e-3 | 0.8040 |
| JEPA even | 8 | 1.262 | 1.2337e-4–3.4958e-3 | 0.8084 |
| PCA common 8 | 8 | 7.907 | 2.7201–3.9728 | 0.0169 |
| Random residual 8 | 8 | 7.656 | 0.7369–1.0581 | 0.2230 |
| PCA historical 20 | 20 | 19.889 | 0.9449–1.0789 | 0.0393 |

The frozen degeneracy gate passes. The odd-head minimum SD exceeds `1e-8`, the min/max SD ratio is 0.0810 and the centered standardized readout has rank 8 at `1e-6 × sigma_max`. Raw RankMe below 4 is diagnostic. The joint raw RankMe of 1.011 is dominated by the separate market channel, whose SD is 7.351. The odd-head covariance concentration and the relatively high FULL threshold (10.5986 versus 2.7524 for PCA common FULL) suggest a mismatch with the diagonal working score. The pilot isolates neither that mechanism nor the effect of using the same prior across dimensions. [Readout diagnostics](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/representation_diagnostics.csv)

## CAL, HOLD and ALT

CAL used the 199-path rank allowance `r=9`. Each cell used GE at `nextafter` above the order statistic at zero-based index 189. Nine CAL maxima exceed the cut in each cell. The independent HOLD gates use one-sided 95% Clopper–Pearson bounds against FPR 0.06. The two columns below give the lower and upper one-sided bounds, as percentages.

| Cell | Alarms / 399 | FPR % | CP lower–upper % | Status |
|---|---:|---:|---:|---|
| JEPA_ODD8_FULL | 24 | 6.02 | 4.18–8.36 | Inconclusive |
| JEPA_ODD8_INFO | 24 | 6.02 | 4.18–8.36 | Inconclusive |
| PCA_COMMON8_FULL | 25 | 6.27 | 4.39–8.64 | Inconclusive |
| PCA_COMMON8_INFO | 19 | 4.76 | 3.14–6.91 | Inconclusive |
| RANDOM_RES8_FULL | 19 | 4.76 | 3.14–6.91 | Inconclusive |
| PCA_HIST20_INFO | 14 | 3.51 | 2.13–5.43 | Validated |
| PCA_HIST20_FULL | 9 | 2.26 | 1.18–3.90 | Validated |

HOLD validates at ≤15 alarms and fails at ≥33. Five cells are inconclusive and two are validated. The aggregate gate therefore allowed ALT only for descriptive analysis. Equal point counts for JEPA INFO and FULL include four discordances in each direction. With 399 paths at fixed conditional FPR 0.05, single-cell validation probability is 0.153, and the paired cells do not supply independent validation trials. [Calibration](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/calibration.csv) · [HOLD counts and intervals](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/null_checks.csv) · [HOLD pairs and Tango intervals](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/null_pairs.csv)

| ALT family | JEPA FULL hits / censored | JEPA FULL RMST (days) | PCA common FULL hits / censored | PCA common FULL RMST (days) |
|---|---:|---:|---:|---:|
| F0 diffuse residual | 9 / 41 | 238.52 | 49 / 1 | 119.34 |
| F1 tail residual | 4 / 46 | 244.72 | 3 / 47 | 243.02 |
| F2 structured residual | 3 / 47 | 248.30 | 50 / 0 | 101.52 |
| F_HEAD residual | 9 / 41 | 234.80 | 50 / 0 | 66.02 |

RMST uses all 50 paths and assigns 250 days to a path censored at the horizon. An alarm on day 250 also contributes 250 and counts as a hit. Paired contrasts below use left minus right in days. A positive estimate means a longer RMST for the left method. Intervals are nominal paired 95% normal intervals, conditional on this fit and calibration.

| Family | JEPA FULL − PCA common FULL | JEPA INFO − FULL | PCA common INFO − FULL | PCA historical INFO − FULL |
|---|---:|---:|---:|---:|
| F0 | +119.18 [103.85, 134.51] | +2.14 [−2.15, 6.43] | +13.12 [5.71, 20.53] | +4.90 [1.17, 8.63] |
| F1 | +1.70 [−8.05, 11.45] | −2.28 [−10.39, 5.83] | +0.64 [−5.46, 6.74] | −11.12 [−14.20, −8.04] |
| F2 | +146.78 [138.65, 154.91] | +0.88 [−0.69, 2.45] | +7.02 [2.52, 11.52] | −0.24 [−3.05, 2.57] |
| F_HEAD | +168.78 [157.82, 179.74] | +1.26 [−2.51, 5.03] | +0.18 [−1.24, 1.60] | −8.24 [−11.11, −5.37] |

JEPA FULL has a larger RMST in F0, F2 and F_HEAD, where PCA common FULL has 49–50 hits versus 3–9 for JEPA. F1 is heavily censored for both. All four JEPA INFO−FULL intervals span zero. PCA historical INFO has shorter observed RMST in F1 and F_HEAD and a longer RMST in F0. These comparisons use each cell's realized FPR. Neither the F2 alarm rate near the JEPA HOLD fraction nor a nominal interval spanning zero establishes equivalence. There is one efficacy fit, a common working prior, 50 paths per family, and 15–16 distinct realized shifts in each signed sparse family. The intervals do not include uncertainty across fits, seeds or CAL redraws. [All 28 ALT rows](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/alt_metrics.csv) · [All 24 paired contrasts](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/alt_contrasts.csv) · [Detection curves](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/detection_curves.csv)

## Independent audit and traceability

- The independent phase witnesses ran in the detached worker before CAL and ALT. PRE_CAL verified role and checkpoint ancestry, selected epochs, readout normalization and disjoint DEV paths. PRE_ALT rebuilt GE thresholds, CAL identities, GE hits, exact binomial boundary decisions and the aggregate ALT disposition. PRE_CAL SHA-256 `643751da23e4d0df017efcce089bf011143c5500a6eba3fedb0397a32714578d`. PRE_ALT SHA-256 `3e22dccd64780260221a96fb5c42a9c56bd6b34aff9f4caee5195c5cc124150d`. [PRE_CAL](../../logs/jepa_gaussian/j03.NiffWX8s/PRE_CAL.json) · [PRE_ALT](../../logs/jepa_gaussian/j03.NiffWX8s/PRE_ALT.json)
- Final W_C used read-only Opus 5.5 `xhigh`, `FD9=UNUSED`, session `b8d6d2b6-e9dc-4b1d-bf2a-7585aa88074c`. It reproduced F0 hit counts, RMST, paired contrasts and the scalar likelihood and censoring fixtures. It reported no critical integrity, gating or arithmetic blocker. Its critical scientific finding concerns representation quality in this fit. The full payloads were outside its source view and the pilot did not exercise resume. The C00 receipt SHA-256 is `3255b15bdfbbca49b28b9b8e6380391769927e2f2ec2674e03eab97a81fb1f50`. [C00 receipt](../../../JEPA-Drift-experiments/logs/.jepa-coordination-20261209/jobs/b8d6d2b6-e9dc-4b1d-bf2a-7585aa88074c/job.receipt.json) · [W_C text in sealed NDJSON](../../../JEPA-Drift-experiments/logs/.jepa-coordination-20261209/jobs/b8d6d2b6-e9dc-4b1d-bf2a-7585aa88074c/job.raw.json)
- Local reproduction verified the original phase seals against the archive and checked the identities of all 1,078 paths. It independently reduced CAL rank, CP bounds, HOLD discordances, ALT hits and censoring, 7,000 daily curve values, RMST and the 24 paired normal intervals. It resolves two wording discrepancies in W_C. The highest point FPR is 25/399 for PCA common FULL, ahead of 24/399 for JEPA. F0 JEPA INFO−FULL has 42 zero pathwise differences out of 50. The paired mean and interval in W_C are correct. PRE_CAL's `readout_sha256` hashes the source rows. The phase seal binds the actual fitted centers and scales. [Reproducible evidence snapshot](jepa_gaussian_j03_evidence.md) · [Local witness](../../logs/jepa_gaussian/j04-witness.py)
- Mapping for C90. TRAIN and READOUT metrics map to the training and representation tables. CAL and HOLD map to calibration, null checks and null pairs. ALT maps to metrics, contrasts and curves. The export manifest SHA-256 is `8f2e76ce10039134f94644992005f46414223bdc98931a5d14f6655e2e817cb6`, and the J03 job receipt SHA-256 is `548765653bf0771ede5960de39d6b9c6a23fed6b4bbc334795229b4d1855569e`. [Export audit](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/audit.json) · [Export manifest](../../results/jepa_gaussian/9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba/EXPORT/manifest.json)

The independent pre-phase gates were supplied by an operational launcher outside the frozen scientific code. They used independent calculations in the worker and reserved the read-only Claude mission for the final audit. No seed, epoch-selection rule, threshold, cohort, result, or production source was changed after the GO. This paragraph and the mapping above are the J fragments for the common editorial files.

## Follow-up `PROPOSED_NOT_RUN`

In a new design, use developmental synthetic fits to diagnose target scale shrinkage, comparing standardized or fixed targets, the existing variance penalty and the constant, ID4, ridge and no-coupling controls. Register representation acceptance criteria against those controls before any new ALT. Keep the current negative result and its frozen archive.

For confirmation, preregister independent fit and network seeds, dimensions 2, 4, 8 and 16, fixed comparison cells and prior variants. Use new paired CAL, HOLD and ALT draws. Size CAL and HOLD jointly for the intended uncertainty on the paired FPR contrast and the across-fit variance, then size each ALT family for a prespecified paired RMST precision. Treat sparse directions as repeated support patterns in the design. Run Student-t7 as a separately authorized robustness experiment after the Gaussian design is frozen, without reusing the present ALT draws or performance ranking to declare a confirmatory hypothesis.
