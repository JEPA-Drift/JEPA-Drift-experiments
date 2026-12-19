# JEPA-Cond NIGHT

`JEPA_COND_NIGHT_20261219` · `EXPLORATORY_NOT_CONFIRMATORY` · `FINAL_GO_ABSENT`

The fresh aligned fits had lower point estimates of fixed-checkpoint TAIL capped loss than STATIC on all eight F1/F2 panel–seed readings, while the paired contrasts against the shuffled and MOMENT pretexts changed sign. Grouped EWMA had lower HOLD QML than aligned JEPA in all eight readings and lower TAIL capped loss on both F1 panels at both seeds. The nested control reproduced a penalty from limiting neural optimization to 16×256 observations at the shared TRAIN anchor.

BANK3 reduced STATIC loss against FULL_INPUT on HEAD and TAIL at J = .125 on all four panels. FULL_INPUT had lower loss on all four random residual panels. On F3, the parameter-known filter from observed history lowered both normal QML and calibrated detection loss. Grouped EWMA lowered HOLD QML by 1.73–1.76 against STATIC, more than aligned or MOMENT on both panels.

## N1A retrospective

The 12 new fits used the archived V2 design, 16 TRAIN trajectories of 256 days and network seed 101. All arms in a panel were scored on the same 32 fresh normal trajectories of 256 days using V2 namespace 2026121822, role P3_HOLD and cell 91. For F2 the validation draws used the V2 evaluation donor, independent of the fit donor. Static and archived neural checkpoints were evaluated again on this cohort. None of the archived V2 exports were used to select an arm. The QML endpoint averages .5(log det C + e'C⁻¹e) from day 33 onward.

| Generator | Panel | STATIC | TEMP 800 | V2 TEMP 1600 | TEMP restart | V2 aligned | Shuffled | V2 time-matched TEMP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F1 | 0 | 6.3138 | 6.6923 | 7.0116 | 7.0315 | 6.6555 | 6.6489 | 7.1611 |
| F1 | 1 | 7.1441 | 7.6993 | 8.1731 | 8.1274 | 7.5895 | 7.5633 | 8.3653 |
| F2 | 0 | 6.3447 | 6.7746 | 7.2208 | 7.1467 | 6.7396 | 6.7538 | 7.4703 |
| F2 | 1 | 6.0578 | 6.4748 | 6.9487 | 6.8488 | 6.4500 | 6.4539 | 7.1867 |

STATIC had the lowest fixed-snapshot validation QML on every panel. Shuffled and aligned differed by 0.004–0.026 QML in absolute value, with two panels favoring each. All shuffled fits used the inter-trajectory within-batch permutation, preserving the future-window multiset. The 800-update direct fit beat the V2 longer direct fit and the restart fit on all four panels. The restart warm-up stream was distinct from the last 800 updates, so the archived 1,600-update V2 fit is a historical reference for this block. Early-stop QML from cell 91 in TRAINING.csv describes the same validation cohort that chose the stopping step. The table uses fixed fits to keep that selection out of the comparison.

The optional retrospective TAIL reading in N1A_DETECTION used new CAL and HOLD draws at cell 100 and ALT draws at cell 101 under the archived V2 design. All seven arms used the same archived TRAIN fit and SPREAD8 basis with fixed checkpoints. The V2 aligned-minus-shuffled TAIL loss differences were +0.71, −0.18, +0.65 and +0.60 days across the four panels in table order. Three conditional intervals lay above zero. The same contrasts against TEMP_800 ranged from −1.40 to +1.21 days. All 24 aligned comparisons with the six reference arms met the descriptive risk filter. STATIC also had lower QML than the aligned arm on these independent HOLD paths, by 0.31–0.45.

## Fresh design and endpoints

The technical profile on a separate synthetic stream ran a 375-day batch of 64 paths in 0.11 s across the six static bases, 0.31 s for one dynamic width-eight basis and 2.01 s for a dynamic full-width basis. The fixed scan agreed with the registered constant-information scan to 5.8e-15. The technical timings supported retaining the planned CAL and HOLD counts of 2,048 and ALT and VOL counts of 512.

The fresh F1 and F2 panels use namespace 2026121901. Every panel has 64 TRAIN trajectories and 32 VALID trajectories, each 512 days long. F2 uses distinct 65,536-row donors for TRAIN, VALID, REF and EVAL. EVAL is shared by CAL, HOLD, ALT and VOL within a panel, with distinct path draws per role. Standardization, the covariance anchor and the F2 ridge VAR are fit on TRAIN. VALID alone informs stopping and shrinkage.

The temporal forecast is p20 with a 32-day history and state dimension 16. The main scanner uses the TRAIN-normalized eight-direction SPREAD8 basis. FULL_INPUT retains all 20 coordinates. HEAD8, SPREAD8 and BOTTOM8 exclude TRAIN PC1. Location J is a Gaussian proxy built on the independent REF covariance for F1 and F2, and on the stationary marginal covariance for F3. F3 takes its shift directions from panel-specific REF trajectories and rescales magnitudes under that stationary covariance.

The scanner uses the registered Gaussian mixture prior and strict threshold crossings. Each threshold is a rank boundary on 375-day CAL maxima. Its rank bound is marginal over CAL draws under exchangeability conditional on fitted objects and the donor bank. FPR is the observed rate of any first alarm on a separate 375-day HOLD trajectory. The matched null incidence counts HOLD first alarms during days 126–250. Location recall uses the same window and starts with lag zero on day 126. Capped loss charges 125 days to all paths without a first alarm in the window. VOL multiplies post-onset variance by 1.5 and uses its own nuisance-alert incidence.

Location comparisons average the two signs within each simulated base. Paired Wald intervals condition on the fit, realized calibration and panel, with the donor held fixed for F2. Seeds within a panel share evaluation paths. The risk flag at nominal 5% requires both observed marginal FPRs in [3%, 7%] and a gap of at most two percentage points. QML averages .5(log det C + e'C⁻¹e) from day 33 onward. With a misspecified fixed mean, its conditional optimum forecasts the residual second moment E[(X−m)(X−m)' | past].

## N1B fresh training and detection

At seed 101 the five core schedules improved fixed-checkpoint VALID QML relative to STATIC on all four panels. The aligned arm improved QML by 0.122–0.126 on F1 and 0.048–0.075 on F2. Its absolute difference from the shuffled arm was below 0.001 across the four panels. The shorter direct fit was also close to the aligned arm. In the archived fit design in N1A, STATIC led on every panel. The nested control uses the same fit, validation and evaluation setting to study the neural optimization sample size.

TEMP_800 uses the final 800-update QML stream shared by every primary arm. TEMP_1600 and TEMP_RESTART first use a distinct warm-up stream. Only TEMP_RESTART resets AdamW between the two QML phases. The aligned and shuffled JEPA arms share context draws, updates and initialization. The shuffled arm permutes future windows across trajectories. MOMENT uses a trainable linear state-to-p20 predictor for the fixed, TRAIN-standardized log average of five future whitened squared innovations. The learned JEPA pretext uses an EMA teacher, VICReg and a state-dimensional prediction head. All neural arms use the same initialized downstream head, batch size 128, learning rate .0003 and AdamW weight decay .01.

TAIL J = .125 at the fixed snapshots, nominal 5%. Differences are JEPA aligned minus each reference in capped days.

| Generator | Panel | Seed | STATIC | TEMP 800 | TEMP 1600 | TEMP restart | Shuffled | MOMENT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| F1 | 0 | 101 | −2.158 | −0.115 | −0.174 | −0.155 | −0.043 | −0.088 |
| F1 | 0 | 102 | −2.203 | −0.455 | +0.370 | +0.276 | −0.364 | −0.040 |
| F1 | 1 | 101 | −3.266 | −0.041 | −0.173 | −0.183 | +0.044 | +0.229 |
| F1 | 1 | 102 | −3.340 | −0.325 | +0.378 | +0.248 | +0.240 | +0.291 |
| F2 | 0 | 101 | −0.556 | −0.316 | −0.327 | −0.328 | −0.271 | −0.106 |
| F2 | 0 | 102 | −0.729 | −0.041 | −0.312 | −0.294 | +0.031 | −0.246 |
| F2 | 1 | 101 | −0.062 | −0.199 | −0.361 | −0.393 | +0.039 | −0.216 |
| F2 | 1 | 102 | −0.144 | −0.075 | −0.057 | −0.088 | +0.043 | −0.232 |

All 48 comparisons meet the descriptive risk filter. The four F1 intervals and one F2 interval against STATIC lie below zero. Aligned has lower point loss than TEMP_800 in all eight readings, by 0.04–0.46 days. The aligned-minus-shuffled HOLD QML gap is about 0.001 or less in magnitude and the TAIL loss contrast takes both signs. The contrast with MOMENT has a conditional interval wholly below zero in one reading and wholly above zero in another. Restart and the longer direct reference also change the loss ordering across readings. The early-stop rows use independent VALID QML and share the evaluation cohort with the fixed-checkpoint readings.

The operating curves show location recall against matched normal incidence at nominal CAL levels 3%, 5% and 7%. [Seed-101 operating curves](COURVES.png)

## N1C nested optimization sample

The seed-101 fits on panel 0 of each generator used 16 leading trajectories and 256 leading days for neural optimization. The full-sample CommonFit, TRAIN axes, STATIC anchor, VALID draws, CAL draws and evaluation paths were shared with N1B. The STATIC path maxima and first hits matched exactly across the 12 shared archive stages. The fixed schedules held their update counts and changed the pool of eligible neural windows from 30,720 to 3,584 for QML.

| Generator | Schedule | Nested minus full HOLD QML | Nested minus full TAIL capped loss |
|---|---|---:|---:|
| F1 | JEPA aligned | +0.456 | +1.55 [0.69, 2.41] |
| F1 | TEMP 800 | +0.499 | +2.17 [1.25, 3.09] |
| F1 | TEMP 1600 | +0.882 | +2.15 [1.26, 3.04] |
| F2 | JEPA aligned | +0.495 | +2.16 [1.40, 2.93] |
| F2 | TEMP 800 | +0.512 | +2.25 [1.53, 2.97] |
| F2 | TEMP 1600 | +0.968 | +2.06 [1.02, 3.11] |

All six fixed contrasts meet the descriptive risk filter. The reduction in optimization data worsened both normal HOLD QML and TAIL capped loss in this controlled setting. The magnitude refers to the neural optimization subset at a common anchor and two declared panels.

## N2 static geometry

BANK3 used the maximum of the HEAD8, SPREAD8 and BOTTOM8 scores each day. Its threshold came from the maximum over days and members on each CAL trajectory. This lifted the threshold above every individual member threshold on all four panels. Compared with FULL_INPUT at the nominal 5% horizon risk, BANK3 reduced capped loss on every TAIL and HEAD panel at J = .125. It increased capped loss on the random residual scenario on all four panels and on three of four fixed DIFFUSE panels. The BANK3–FULL_INPUT comparisons met the descriptive HOLD risk filter on all four panels.

| Generator | Panel | BANK3 FPR | FULL_INPUT FPR | Δ TAIL loss | Δ HEAD loss | Δ fixed DIFFUSE loss | Δ random residual loss |
|---|---:|---:|---:|---:|---:|---:|---:|
| F1 | 0 | 5.32% | 5.62% | −7.03 | −7.70 | +1.24 | +3.43 |
| F1 | 1 | 6.45% | 6.40% | −9.35 | −8.85 | −0.36 | +2.69 |
| F2 | 0 | 5.03% | 4.83% | −8.15 | −5.11 | +1.54 | +1.62 |
| F2 | 1 | 4.83% | 4.69% | −6.80 | −4.85 | +3.46 | +2.65 |

Differences are BANK3 minus FULL_INPUT in capped days. BOTTOM8 and HEAD8 individually gave higher recall than BANK3 on their matching TAIL and HEAD alternatives across the four panels. Those are direction-specific readings. RANDOM_RESIDUAL draws one independent direction per base in the whitened REF residual space and shares it between the two signs.

With the same BANK3 geometry, aligned JEPA reduced TAIL .125 loss against STATIC by 7.85 and 6.07 days on F1 and by 1.33 and 2.45 days on F2 at seed 101. The aligned-minus-TEMP_800 differences on the corresponding panels were −0.23, +0.22, +0.10 and +0.25 days. The risk flag passed for both references in all 20 location comparisons. Eighteen conditional intervals for aligned versus STATIC fell below zero. Against TEMP_800, one fell below zero and eight lay above it. The comparison uses a joint cutoff for each covariance arm on the same recorded CAL paths.

The optional four-draw random bank used four preassigned TRAIN maps and one joint cutoff. On random residual shifts it reduced capped loss by 0.68–3.55 days relative to BANK3. Against FULL_INPUT on those shifts its differences ranged from −0.11 to +1.00 days. BANK3 retained the advantage against the random bank on every HEAD and TAIL panel. In the separate FACTOR experiment, PC1 reduced capped loss against FULL_INPUT by 24.79–39.30 days, a reading specific to the predeclared market-direction shift. The BANK3, random-bank and PC1 pairs described here meet the nominal-5% descriptive risk filter.

The maximum member projection of the true onset direction in the STATIC metric was 99.0–99.6% for BANK3 on HEAD and TAIL. On random residual directions the average per-base member maximum was 56.5–58.1% for BANK3 and 58.5–59.3% for the random bank. These projections use the evaluator's injected direction. The deployed statistic takes the maximum of the member scores.

## N3 conditional baselines

The shrinkage grid uses λ in {0, .1, .25, .5, 1} and the tuned EWMA families use decay in {.90, .97, .99}. Choices minimize normal VALID QML. The evaluation retains the unshrunk and fixed-.25 comparisons. The unshrunk fixed neural and STATIC scores come from the same N1B draws and checkpoints. The grouped EWMA smooths two groups defined by the TRAIN covariance eigensystem.

On F1 seed 101, VALID selects decay .90 and λ = .5 for grouped EWMA in both panels. HOLD QML is 6.409 and 6.259 for grouped EWMA versus 6.475 and 6.319 for aligned JEPA. On TAIL J = .125 the aligned-minus-grouped capped loss differences are +0.88 days [0.32, 1.44] and +1.28 days [0.61, 1.95]. Both comparisons meet the descriptive risk filter.

On F2 seed 101, grouped EWMA again has lower HOLD QML, at 6.285 and 6.319 versus 6.324 and 6.361 for aligned JEPA. The aligned-minus-grouped TAIL loss difference is +0.21 days [−0.42, 0.83] on panel 0 and −0.51 days [−0.96, −0.06] on panel 1. The aligned-minus-scalar differences are +0.37 and −0.17 days, with intervals covering zero. The change in covariance QML therefore gives a different ordering from detection loss on F2 panel 1. VALID retains λ = 1 for the fixed aligned forecasts on every seed-101 panel. The historical EWMA selects λ = .1 on all four. For the aligned forecasts, the RMS change of relative eigenvalues from STATIC ranges from 0.134 to 0.181 on VALID.

Seed 102 yields aligned-minus-grouped TAIL contrasts of +0.83 days [0.26, 1.40] and +1.20 days [0.50, 1.91] on F1, and +0.03 days [−0.59, 0.66] and −0.59 days [−1.07, −0.12] on F2. Both seeds use the same test paths within each panel. Across the eight readings, grouped EWMA lowers HOLD QML relative to aligned by 0.039–0.066. VALID retains λ = 1 for the aligned forecast in seven readings and chooses .5 in one.

### F1 parameter-known observed filter

The optional F1 filter plugs in the stationary variance means and updates the known simulator GJR and residual-scale recursions using past observed returns. After an intervention it takes those same observed returns as input. On the two HOLD panels it gives QML 6.120 and 5.971 versus 6.409 and 6.259 for grouped EWMA. At TAIL J = .125 the filter reduces capped loss against grouped EWMA by 0.83 and 1.93 days, and against STATIC by 3.87 and 6.47 days. These pairs meet the descriptive risk filter. The result measures headroom from observed paths with privileged parameters and a stationary plug-in initialization.

### F2 mean ablation

The zero-mean STATIC arm used the same TRAIN scale, STATIC covariance and SPREAD8 basis as the VAR arm. Both arms used the same CAL, HOLD and alternatives, with an independently calibrated boundary per arm. Zero mean increased HOLD QML by 0.196 and 0.192 on the two panels. Its capped TAIL loss increased by 0.75 days [0.42, 1.07] and 1.15 days [0.76, 1.55], and its VOL nuisance-alert incidence fell by 1.56 and 1.76 percentage points. All these pairs met the descriptive HOLD risk filter. The VAR reduced the squared steady innovation shift to about .75 of the onset value for TAIL in the STATIC metric. Retaining the VAR still improved location detection under the fixed covariance in this comparison.

## F3 normal VALID diagnostic

F3 is a zero-mean Gaussian switching model with two latent states, stationary initial weights .5/.5 and persistence .97. A panel-specific orthogonal frame carries the 20 geometrically spaced marginal eigenvalues from 4 to .25. The two states apply multipliers .25 and 1.75 to the two groups of ten, reversing the multipliers across states. The additive intervention leaves the hidden state evolution intact. The observed filter continues to update from the shifted observations as they arrive. [Source and filter](../../../experiments/jepa_cond/night_source.py)

| Panel | STATIC | VALID-selected grouped EWMA | Observed-history HMM filter | Hidden-state oracle |
|---|---:|---:|---:|---:|
| 0 | 6.8333 | 5.0454 | 3.3917 | 2.6898 |
| 1 | 7.0265 | 5.4224 | 3.6739 | 2.9002 |

The exact H0 filter uses true simulator parameters and reconstructs the predictive state distribution from past observations. The state oracle receives the true current state. The observed-history QML improvement demonstrates that F3 has covariance predictability accessible from its observed history under the simulator model. The grouped EWMA uses only the TRAIN covariance eigenvectors and a VALID-selected decay and weight. On F3 it chose decay .90 and weight 1 on both panels.

### F3 held-out results

| Panel | STATIC HOLD QML | Grouped EWMA | JEPA aligned | MOMENT | Observed filter | Hidden state |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 6.808 | 5.049 | 6.262 | 6.259 | 3.370 | 2.664 |
| 1 | 7.047 | 5.320 | 6.498 | 6.496 | 3.614 | 2.911 |

| Panel | Scenario | STATIC capped loss | Grouped EWMA | JEPA aligned | Observed filter | Hidden state |
|---|---|---:|---:|---:|---:|---:|
| 0 | TAIL .125 | 120.12 | 116.09 | 119.91 | 108.80 | 103.56 |
| 1 | TAIL .125 | 117.70 | 108.93 | 115.23 | 92.61 | 86.69 |
| 0 | HEAD .125 | 118.85 | 107.27 | 115.90 | 91.40 | 85.88 |
| 1 | HEAD .125 | 113.57 | 101.16 | 108.48 | 81.92 | 75.43 |

The observed filter reduces capped loss against STATIC by 11.32 and 25.09 days on TAIL, and by 27.45 and 31.66 days on HEAD. It meets the descriptive risk filter against STATIC on both panels. Grouped EWMA has lower HOLD QML than either aligned JEPA or MOMENT and a lower capped loss than aligned JEPA on both HEAD and TAIL panels. The larger filter improvement is available from observed history under known simulator parameters. Its QML optimum is a forecasting property under H0. Detection is measured with the calibrated scanner applied to the actual observations.

The independent review of the seed-101 results identified a limit on the attribution of the F3 results. The temporal head caps the marginal log-variance adjustments at ±.5 and uses five fixed correction axes, while a regime changes the variances of two ten-dimensional groups. The fits leave the relative importance of encoder information and forecast-head capacity unresolved.

## Reproduction

The runs used Python 3.12.9, NumPy 2.4.4, pandas 3.1.2, SciPy 1.17.1 and PyTorch 2.6.0+cu124 on the NVIDIA L4. CPU numerical libraries used one thread per process. Calibration maxima, first-hit arrays and training snapshots were retained in the local run directory.

The NIGHT runner defines the registered blocks, seed and cohort keys, estimands, and CSV export. Its `report` command writes the generated paired digest to the local run directory. N1A training owns the retrospective QML fits. The zero-mean and retrospective detection commands use the same paired summaries and rank calibration. [NIGHT runner](../../../experiments/jepa_cond/night_run.py) · [N1A training](../../../experiments/jepa_cond/night_train.py) · [F2 mean ablation](../../../experiments/jepa_cond/night_mean_ablation.py) · [N1A detection](../../../experiments/jepa_cond/night_retro_eval.py)

## Execution and limits

The numerical jobs ended at 05:31 UTC on 19 December 2026. They allocated 4.402 L4-hours and used 5.199 measured CPU core-hours, with separate short checks for testing, plotting and export. The 78 new fits comprise 12 retrospective fits, 48 full-sample F1/F2 fits, six nested fits and 12 F3 fits. All official cohorts kept the standard sample sizes.

The published tables contain 9,058 deployable metric rows, 138 privileged diagnostic metric rows, 32,964 paired contrasts, 390 training rows and 454 geometry rows. The eligible location effects and conditional intervals are recorded by generator, panel, seed and snapshot. Across both seeds, 840 unshrunk N3 metric rows matched the identical N1B rows exactly. The final data checks covered keys, cohort sizes, sign aggregation, rank bounds, the paired risk rule and the shared nested reference paths. The additional review of the late exports ended before a written assessment.

The fresh schedules use shared QML streams, update budgets and the restart control. Clock-matched TEMP appears as an archived V2 reference in the retrospective blocks. A fresh clock-matched replay, a cross-product MOMENT extension and a new F3 head architecture were deferred. The campaign uses synthetic panels and the published evidence carries the exploratory label.
