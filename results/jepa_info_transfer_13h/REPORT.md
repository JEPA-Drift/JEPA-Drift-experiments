# JEPA information and transfer

**EXPLORATORY_NOT_CONFIRMATORY** · Campaign deadline 2026-12-20 10:43 UTC.

The branch starts at L4 commit a4ba735d5ff1c868dc3f5fe2acf759948be55b4d. The public recording and score modules, their tests, and the transfer note come from IA commit 9eaafdd95cc3788d701523cb360339d9a8f39c6f. Existing score dependencies are identical at both pins. See the [transfer note](../pca_ia_real_next/TRANSFER_JEPA.md) for licence, cohort assignments, channels, epoch rules and annotation conventions.

## L0 HAPT

UCI HAPT DOI 10.24432/C54G7M (CC BY 4.0, Reyes-Ortiz et al.) was downloaded directly. The ZIP is 79,596,192 bytes with SHA-256 `4ac4ae064227c07045a99551876b54d204837e995e298b6488559e209b3deb09`.

The bridge applies the IA mixture and causal two-window mean to FIT-whitened inputs. It compares ALIGNED with SHUFFLED, SCRATCH, a future signed-and-energy moments predictor, raw lag PCA and raw instantaneous PCA or random axes at dimensions two and four. Raw FULL at six is an additional reference. The three trained encoders share initialization, batch indices and 300 Adam updates per dimension. ALIGNED predicts a frozen random embedding of a nonoverlapping future window. SHUFFLED uses the same FIT target rows under a single fixed permutation across FIT windows. MOMENT predicts the future per-axis means and mean squared values at the same target width. The pilot uses seed zero and has no DEV selection.

The five-bin inputs end at the current 5 Hz observation. The common support excludes the first four incomplete inputs per contiguous segment and applies the 19-bin burn in each IA clock epoch. The score resets on the IA 10-second grid. CAL quiet blocks set separate thresholds, HOLD quiet blocks estimate observed risk by subject, and EVAL measures scheduled postural-transition onsets at 2, 5 and 10 seconds. Event outputs include eligible recall, coverage-aware recall counting ineligible onsets as misses, and matching against all annotations for precision and unmatched alarms per full and scored hour. Qualifying results from the original full-exposure IA baseline are contextual evidence.

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
.venv/bin/python -m experiments.pca_ia_hapt_bridge data/raw/hapt/hapt.zip /tmp/hapt-bridge --steps 300 --seed 0
```

The pilot ran in 22.72 seconds on CPU. Common EVAL exposure was 3,991.6 of 6,505.76 seconds (61.35%) across 19 recordings and nine subjects. Of 108 annotated onsets, 89 qualified at 2 seconds and all 108 qualified at 5 and 10 seconds. CAL comprised 106 quiet blocks across five subjects. HOLD comprised 87 such blocks across four subjects.

Selected 5-second results for the two-window mean at the predeclared 5% CAL setting are below. Unmatched rates use scored EVAL time. The complete grid includes all comparators, both scores and three CAL settings.

| Representation | d | Quiet HOLD blocks with alarm | Onsets matched | Unmatched per scored hour | Capped delay (s) |
|---|---:|---:|---:|---:|---:|
| ALIGNED | 2 | 2/87 | 73/108 | 354.4 | 3.28 |
| SHUFFLED | 2 | 2/87 | 61/108 | 199.3 | 3.82 |
| RAW_SPREAD | 2 | 0/87 | 104/108 | 263.4 | 1.89 |
| RAW_TAIL | 2 | 2/87 | 106/108 | 318.4 | 1.76 |
| ALIGNED | 4 | 4/87 | 63/108 | 290.4 | 3.55 |
| SHUFFLED | 4 | 0/87 | 84/108 | 342.7 | 3.00 |
| MOMENT | 4 | 1/87 | 73/108 | 269.7 | 3.27 |
| RAW_TAIL | 4 | 1/87 | 97/108 | 317.5 | 2.24 |
| RAW_FULL | 6 | 2/87 | 97/108 | 328.3 | 2.40 |

ALIGNED lowered the frozen-target DEV MSE to 0.484 and 0.453 at dimensions two and four. SHUFFLED scored 0.971 and 0.956 on that same aligned DEV objective. The improvement in the pretext objective did not carry to a better event/risk frontier. At dimension two RAW_SPREAD led ALIGNED in recall, delay, quiet HOLD risk and unmatched alarms across all three ALIGNED CAL settings at 5 seconds. At dimension four MOMENT led ALIGNED on those four endpoints at the nominal 5% setting. The matched-dimension ALIGNED mixture found zero of 108 onsets at both dimensions at that setting, with 2/87 quiet HOLD blocks affected in both cases.

These are observed differences on one exploratory subject split. Quiet HOLD risk uses annotation-buffered sustained activity blocks, which can share a recording or subject. Scheduled transition hits coexist with high numbers of unmatched alarms, including for the raw controls. The five-second HAPT result does not justify expanding the ALIGNED sweep. The next contrast is L1 with fixed coordinate identities and equal-supervision linear selection.

[Event results](hapt_bridge_events.csv) · [Risk and exposure](hapt_bridge_risk.csv) · [Training diagnostics](hapt_bridge_training.csv)

## L1 predictable fixed-frame selector

The pilot scores four active axes per day in each of two frozen TRAIN frames, raw PC2–PC20 and the 16 PCA-whitened odd-response coordinates of the existing ALIGNED pretext encoder. Both frames and the raw FULL and PC1 guards start on day 32 of a 375-day epoch. Day 126 is the injection onset. The capped loss charges 125 days for a miss or prealarm, and zero lag for an alarm on the onset day.

The shared trailing input summarizes standardized innovations through the previous day in a 16-day window. Ridge, a one-layer MLP and a constant analytic prior use the same DEV squared signed-pair response targets. Independent DEV holds out complete bases for choosing the ridge penalty and MLP configuration. Fixed spread, preceding-window top-k and a predictable random mask are additional controls. Every exact-rank mask feeds the same observed-count scan. The guard bank combines each selection scan with identical raw FULL and PC1 guards through normal VALID scales and whole-bank CAL. The optional privileged oracle is a separate raw-frame diagnostic.

The pilot ran in 360.05 seconds using a read-only checkpoint. It used 256 CAL and 256 HOLD F3 paths, 64 ALT bases per support with both signs on each base, and 128 separate normal VALID backgrounds for guard scales. At the nominal 5% CAL setting, observed HOLD risk was 4.30% for raw MLP alone, 3.52% for raw ridge alone, 6.25% for the raw MLP bank, 5.86% for the raw ridge bank, and 4.69% for raw FULL. The latent MLP and ridge banks reached 5.86% and 4.69%, respectively.

| F3 alternative | Raw MLP bank minus raw ridge bank | Raw MLP bank minus raw past-top-k bank | Raw MLP bank minus raw FULL |
|---|---:|---:|---:|
| HEAD, .125 | −1.66 [−2.81, −0.51] | +0.07 [−1.05, +1.19] | +4.44 [+2.75, +6.13] |
| TAIL, .125 | −1.62 [−2.89, −0.35] | +2.40 [+0.79, +4.01] | +9.20 [+5.20, +13.20] |
| Diffuse, .125 | −1.90 [−3.61, −0.18] | +0.96 [+0.29, +1.63] | +3.32 [+1.10, +5.54] |
| TAIL, .050 | −0.06 [−0.13, +0.00] | +0.62 [−0.22, +1.45] | +1.38 [−0.17, +2.94] |
| Random residual, .125 | −1.50 [−2.00, −1.00] | +0.40 [−0.32, +1.11] | +4.66 [+3.10, +6.21] |

Differences are in capped days, averaged over signs within a base, with conditional 95% intervals. The raw top-k bank reached 6.64% observed HOLD risk. The intervals describe variation between paired bases, while the achieved risks differ across arms. The raw MLP alone was 7.92 days slower than past-top-k on strong TAIL (interval +4.58 to +11.26) at observed risks of 4.30% and 4.69%. The latent MLP alone was slower than its fixed DEV prior on strong HEAD, TAIL and diffuse. Its bank gains against ridge on strong HEAD and TAIL still left it 6.13 and 10.85 days behind raw FULL, respectively.

In the full ALT diagnostics across the five alternatives, selection supplied 18 of 583 first alarms in the raw MLP bank and 31 of 577 in the latent MLP bank. Over the detection window the MLP replaced 22.8–26.0% of selected raw coordinates per step and 11.8–12.7% of selected latent coordinates. The privileged raw support masks illustrate remaining information when the support is known in advance. Their results are kept separate from deployable comparisons.

The pilot does not justify scaling the MLP grid on this F3 law. Its guarded gains over ridge did not extend to past-top-k or raw FULL. Check the continuous law and nuisance-selective location next. An independent selector transfer remains contingent on a viable representation/control contrast outside this panel.

[Metrics](l1_metrics.csv) · [Paired contrasts](l1_paired.csv) · [DEV recipes](l1_dev_selection.csv) · [Mask and alarm diagnostics](l1_diagnostics.csv) · [Privileged oracle](l1_oracles.csv)

## L2 continuous covariance

The third Claude mission returned API 429 at 22:50:42 UTC and no usable L2 patch. The CLI reports a quota reset at 23:20 UTC. The campaign deadline remains 10:43 UTC.

The independent local baseline pilot defines one 20-axis law with two stationary continuous AR(1) drivers at persistence .98 and .72. Bounded group log-volatilities and a lagged rotation act through fixed orthogonal loadings with a covariance ridge of 0.0001. The first pilot uses Gaussian innovations. An elliptical t7 option preserves unit innovation covariance and uses the same Gaussian draw before radial scaling. The pilot separates TRAIN, DEV, REF, CAL, HOLD and ALT. Its location strength is a Gaussian reference proxy in the TRAIN frame.

The pilot compares STATIC, grouped and shrinkage full EWMA, grouped HAR-like 1/5/22-day predictors and a TRAIN-fit two-state HMM with full emissions. All five forecasts use the same target-specific location, scale and correlation scores after a 32-day burn on the 375-day clock. One clean CAL threshold per score separates HOLD risk from the paired location, scale and rotation alternatives. All target changes start on day 126. Paired loss uses 64 bases per target and the strongest dynamic reference by DEV QML. The causal implementation passed six focused tests and pyflakes.

The Gaussian baseline completed in 41.89 seconds. The two-state HMM had the lowest DEV QML (11.780), ahead of grouped HAR (11.834) and grouped EWMA (11.896), and the same ordering on HOLD. The realized REF location proxy was .1224 for the TRAIN target of .125.

| Target | Forecast | Capped days | Achieved HOLD risk |
|---|---|---:|---:|
| Location | HMM full emissions | 115.76 | 1.17% |
| Location | HAR grouped | 117.45 | 2.73% |
| Location | STATIC | 122.84 | 1.56% |
| Scale | HMM full emissions | 69.67 | 4.69% |
| Scale | EWMA full | 98.86 | 3.52% |
| Scale | STATIC | 104.89 | 3.52% |
| Rotation | HAR grouped | 112.61 | 6.64% |
| Rotation | HMM full emissions | 117.06 | 2.34% |

The scale score with HMM full emissions gained 35.22 capped days versus STATIC (paired interval 27.80 to 42.64) and 29.19 versus shrinkage full EWMA (22.12 to 36.25). The location risks were 0.78–2.73% across all five forecasts, below the nominal 5%; the location differences are descriptive at those observed risks. Rotation was harder to detect. The apparent HAR gain over HMM came with higher HOLD risk. On covariance-only alternatives the HMM location channel alerted on 15.63% of variance-increase paths and 7.81% of rotation paths over the full epoch. All those first alarms fell outside the 125-day target window. These results refer to the declared intervention strengths and this continuous law.

The two-state model remains a strong empirical reference under continuous dynamics. A matched learned comparison needs the same score and a new evaluation cohort. The L3 location nuisance experiment uses a separately declared F3 intervention panel.

[Forecast quality](l2_continuous_forecasts.csv) · [Target and off-target metrics](l2_continuous_metrics.csv) · [Paired loss](l2_continuous_paired.csv)

### Learned continuous-law pilot

The post-reset Claude mission delivered the learned extension. The encoder inputs now use unit variance from the same raw TRAIN anchor. Forecasts are transformed back to raw units before the unchanged score and QML comparisons. All learned arms share the same spectral covariance head and initialization. ALIGNED, SHUFFLED and MOMENT_CROSS each use 400 pretext updates followed by 400 QML updates. Scratch TEMP controls use 400 updates, 800 updates, or a wall budget set to the observed end-to-end ALIGNED training time. Realized times and step counts are recorded.

The new namespace 2026121964 refreshes CAL, HOLD and ALT while retaining the pilot law and the original TRAIN, DEV and REF. The same five statistical controls were scored on these new paths. The dynamic reference was selected among them on DEV QML. The learned fit uses its final snapshot. Fourteen focused tests and pyflakes passed. The pilot ran in 118.13 seconds. ALIGNED took 6.839 seconds end to end. TEMP under its measured wall budget took 6.837 seconds and completed 1,020 QML updates.

| Forecast | HOLD QML | Location loss (days) | Location HOLD risk | Scale loss (days) | Scale HOLD risk |
|---|---:|---:|---:|---:|---:|
| HMM full emissions | 11.7272 | 104.87 | 5.08% | 60.55 | 1.95% |
| TEMP, 400 QML updates | 11.8345 | 115.30 | 3.52% | 76.17 | 1.95% |
| ALIGNED | 11.8313 | 115.17 | 3.52% | 73.05 | 4.30% |
| SHUFFLED | 11.8309 | 115.23 | 3.13% | 74.89 | 2.34% |
| MOMENT_CROSS | 11.8300 | 115.37 | 3.52% | 75.84 | 1.56% |
| TEMP, equal total updates | 11.8303 | 113.48 | 4.30% | 77.88 | 5.08% |
| TEMP, measured wall budget | 11.8318 | 113.73 | 3.52% | 73.28 | 3.52% |

ALIGNED was 10.30 days slower than the HMM on location (paired interval 7.52 to 13.09). At identical observed 3.52% HOLD risk, it was 1.44 days slower than wall-budget TEMP (0.63 to 2.25). Its differences versus 400-update TEMP and SHUFFLED on location were small, with intervals spanning zero. For scale, the difference between ALIGNED and wall-budget TEMP was −0.23 days (−4.67 to +4.20). The HMM's scale loss was lower at a lower achieved risk. On correlation rotation, ALIGNED lost 115.02 capped days versus 112.69 for the HMM at 3.52% and 3.91% HOLD risk, respectively. The paired interval for that difference spans zero. The Gaussian pilot gives no reason for a wider learned sweep. Elliptical t7 remains a generator option.

[Learned and statistical forecasts](l2_learned_forecasts.csv) · [Target and off-target metrics](l2_learned_metrics.csv) · [Paired loss](l2_learned_paired.csv) · [Training clocks](l2_learned_training.csv)

## L3 nuisance-selective location

The new F3 pilot uses a different panel and seed namespace from the preceding campaign. Clean trajectories, a variance increase, a variance decrease, cross-coordinate reflection and a gradual rotation define independent strata of CAL and HOLD. The location-only arms use both clean-only and composite CAL. The composite threshold is the largest of the five stratum thresholds. The reported worst nuisance risk is the largest achieved risk on independent HOLD strata.

The references are Gaussian location scores using STATIC and the full-emission HMM. One bounded score clips HMM-standardized directional innovations; one uses signs in the fixed TRAIN directions. Both scan two directions of the same eight-coordinate bank. The 375-day clock starts scoring after day 32 and measures capped delay over 125 days from injection on day 126. Signed HEAD and TAIL paths use paired ALT bases, including a combined TAIL and rotation case. The HMM and signed location scores also feed distinct all-change banks with common raw scale and correlation anchors. The all-change banks use clean CAL and report covariance alerts as detections.

The pilot used 256 clean and 128 per nuisance CAL/HOLD paths, 128 normal VALID backgrounds and 64 ALT bases. Seven focused tests and pyflakes passed. The pilot ran in 17.89 seconds.

| Location arm | CAL | Clean HOLD | Worst nuisance HOLD | HEAD loss (days) | TAIL loss (days) | TAIL + rotation loss (days) |
|---|---|---:|---:|---:|---:|---:|
| STATIC Gaussian | Clean | 5.47% | 90.63% | 115.72 | 96.14 | 87.68 |
| HMM Gaussian | Clean | 3.52% | 97.66% | 77.52 | 65.90 | 73.93 |
| HMM clipped | Clean | 6.64% | 56.25% | 99.54 | 80.92 | 106.91 |
| STATIC sign | Clean | 3.91% | 6.25% | 107.58 | 99.09 | 118.68 |
| HMM Gaussian | Composite | 0.00% | 1.56% | 125.00 | 124.44 | 125.00 |
| HMM clipped | Composite | 0.00% | 3.13% | 123.27 | 115.69 | 124.71 |
| STATIC sign | Composite | 1.95% | 2.34% | 114.25 | 105.48 | 121.96 |

With clean CAL, HMM Gaussian and STATIC sign had similar clean HOLD risks. HMM Gaussian was faster on pure HEAD and TAIL by 30.05 and 33.19 capped days. The sign score held worst nuisance risk to 6.25%, versus 97.66% for HMM Gaussian. With composite CAL, Gaussian nuisance risk fell to 1.56%, at a cost of 47.48 and 58.54 capped days for HEAD and TAIL relative to its clean calibration. The sign score retained an 18.95-day TAIL advantage over Gaussian with composite CAL, at different achieved risks. Clipping alone reduced worst nuisance risk to 56.25% under clean CAL, leaving substantial covariance sensitivity.

With separate any-change endpoints, the HMM/raw and sign/raw hybrids each detected 95.31% of reflection cases and 99.22% of rotation cases in the target window. Their shared raw covariance anchors let both detect those interventions. The HMM hybrid detected 75.00% of HEAD and 85.16% of TAIL translations, versus 22.66% and 45.31% for the sign hybrid. The location-only and any-change estimands are separate.

[Location and nuisance metrics](l3_location.csv) · [Any-change metrics](l3_joint.csv) · [CAL thresholds](l3_calibration.csv) · [Paired loss](l3_paired.csv)

A single larger F3 follow-up uses evaluation namespace 2026121976 with the same TRAIN and VALID frames and the same location and any-change decision rules. Its independent cohorts include 2,048 clean paths each for CAL and HOLD, 1,024 paths per covariance stratum and role, and 512 signed ALT base pairs. This measures the sampling variability of the observed nuisance-risk and delay trade-off.

| Follow-up location arm | CAL | Clean HOLD | Worst nuisance HOLD | HEAD loss (days) | TAIL loss (days) |
|---|---|---:|---:|---:|---:|
| HMM Gaussian | Clean | 5.13% | 98.34% | 88.86 | 62.42 |
| HMM clipped | Clean | 4.15% | 51.86% | 103.90 | 77.89 |
| STATIC sign | Clean | 5.96% | 5.66% | 112.87 | 93.21 |
| HMM Gaussian | Composite | 0.00% | 5.57% | 124.98 | 122.66 |
| HMM clipped | Composite | 0.00% | 4.98% | 123.34 | 110.54 |
| STATIC sign | Composite | 4.49% | 4.39% | 114.61 | 96.14 |

The follow-up ran in 112.36 seconds. Under clean CAL the signed TAIL loss exceeded the Gaussian HMM by 30.79 days (paired interval 28.94 to 32.63), alongside a reduction in worst covariance-nuisance risk from 98.34% to 5.66%. Under composite CAL the signed score retained a 26.52-day TAIL advantage (24.76 to 28.27), with worst nuisance risks of 4.39% for signed and 5.57% for Gaussian HMM. Clean risk under the same composite settings was 4.49% and 0.00%, respectively. The loss comparisons under composite calibration are descriptive at these differing achieved risks. With the clean-calibrated any-change endpoint, the HMM/raw and sign/raw hybrids detected rotation in 95.90% of the target windows and pure TAIL in 86.43% and 52.15%, respectively.

[Follow-up location metrics](l3_followup_location.csv) · [Follow-up any-change metrics](l3_followup_joint.csv) · [Follow-up CAL thresholds](l3_followup_calibration.csv) · [Follow-up paired loss](l3_followup_paired.csv)

## L4 fixed-frame sensitivity

The diagnostic uses 128 independent F3 REF windows with a frozen 31-day history and perturbs only the final raw innovation. It loads the four previous pre-QML encoders read-only, with their original TRAIN transform. Symmetric differences with step .001 in reference-whitened input units estimate per-window Jacobians in each fixed TRAIN-whitened feature frame. The report retains the singular spectrum and the response to HEAD, TAIL and diffuse shifts at J proxies .05 and .125.

The raw linear arms also use the exact projected KL formula for an equal-covariance Gaussian reference. For other arms the response measure is half the cross-product of two independent signed mean-response draws. It retains negative estimates and reports the spread across independent pairs. The pilot also fits a rank-matched linear ridge reconstruction anchor on TRAIN raw innovation plus ALIGNED features, with raw innovation plus a causal history mean as the equal-width control. There is no refit of the encoders. This diagnostic estimates local sensitivity and response retention. It has no alarm threshold, risk estimate or detection loss. Three targeted tests and pyflakes passed.

The diagnostic completed in 3.90 seconds. The median numerical rank of the full ALIGNED Jacobian was 16, with median extreme singular values 2.091 and 0.241. At rank eight its signed response proxy was 0.03932 on strong HEAD and 0.01993 on strong TAIL, compared with SHUFFLED at 0.04496 and 0.02107. ALIGNED's conditional REF intervals were [0.03693, 0.04171] and [0.01925, 0.02061]. The raw rank-eight HEAD and TAIL maps retained 97.51% and 98.49% of the Gaussian reference KL on their respective supports. Their signed response proxies were 0.12140 and 0.12536 under TRAIN whitening. The target J was 0.125 in both cases.

The rank-eight ALIGNED anchor increased the HEAD proxy to 0.12199, close to the equal-width raw-history anchor at 0.12137 and raw HEAD at 0.12140. It reduced the TAIL proxy to 0.00050, close to the history anchor at 0.00044. This TRAIN target restores leading raw directions while leaving the TAIL contrast weak. The full local rank and the response to a specific drift direction describe different properties. The pilot does not support a further anchoring grid on this panel.

[Sensitivity and retention](l4_retention.csv) · [Jacobian spectrum](l4_jacobian_spectrum.csv)

## L5 PAMAP2 transfer

The pilot uses the revised IA public evaluator and coverage adapter from beac51922d7d1fd5aa4572646e6ef07edb8a1dd5. Public PAMAP2 Protocol recordings use the UCI CC BY 4.0 release by Attila Reiss. The pinned subject roles are unchanged. The two input policies use complete 27-axis bins and a FIT-selected nine-axis subset with at least 80% of samples available per axis within each causal bin.

The HAPT training recipe is reused at a common output dimension of four, with a predeclared 200 updates per trained arm, plus native full-width references. Within either input policy ALIGNED, SHUFFLED and MOMENT share initialization, schedule, architecture and target width. Cross-policy model capacity varies with the input width. The revised IA continuous mixture and causal two-window mean use common exposure and separately calibrated strict CAL cutoffs. The event evaluator charges censored annotations the entire delay horizon. Native exposure is reported separately for each input policy. The report retains quiet block occupancy, emitted alarms, matched and annotated counts, and full and supported time.

Sixteen targeted tests and pyflakes passed. The public nested archive is 688,167,640 bytes with SHA-256 `6c2282b5b52775cd0588d450d10a315260c94fa3228b9fe453f48c47fda106f4`. The first launcher failed before analysis because of malformed shell continuations. The corrected acquisition and the single scientific pilot completed, with 42.45 seconds for training and evaluation.

The FIT availability rule selected the three acceleration triads. Across the two EVAL subjects, the reduced input scored 3,695.8 of 4,165.08 seconds on its own support, versus 1,641.8 seconds for 27 complete axes. Shared exposure was 1,641.8 seconds. At five seconds, 12 of 15 annotations had complete follow-up on native reduced support, versus 7 of 15 on common support. On common support, the continuous two-window mean matched no covered onsets in any arm. At dimension four the mixture matched 0/7 for ALIGNED in both input policies and 1/7 for SHUFFLED in each policy. The 27-axis native-width reference matched 2/7 with its mixture. The quiet HOLD occupancies for the ALIGNED mixture were 20/341 and 3/341 in the complete and reduced policies, respectively. Their unmatched rates were 0 and 2.19 per scored hour.

ALIGNED reduced aligned-target DEV MSE from the shuffled controls' 1.007 and .990 to .650 and .585 for complete and reduced inputs. The improved pretext fit did not improve five-second event recall. The reduced policy improved input availability. With seven covered events on shared support and dependent quiet blocks from two HOLD subjects, the pilot provides coverage evidence and no positive detection attribution.

[Event results](l5_pamap2_events.csv) · [Quiet risk and exposure](l5_pamap2_risk.csv) · [Training diagnostics](l5_pamap2_training.csv) · [FIT channel selection](l5_pamap2_fit_channels.csv)

### L5 HAI 22.04 extension

The ten public CC BY 4.0 HAI files were acquired directly at ETRI release pin 2a814cebc9a66b06c9e5cd545e2d72e65d383737. The SHA-256 of their ordered checksum manifest using file basenames is `54b315c1ba2e7924323a795010a51f17f902ed9fb11c71542880c7b7e3af8a49`. All 19 configured channels passed ingestion checks. The fixed run roles are train1–2 FIT, train3 DEV, train4 CAL, train5–6 HOLD and test1–4 EVAL.

The HAI pilot reuses the d=4 representation comparison and the continuous IA score on a shared native support. The score starts after a five-row input history and 59 subsequent burn rows at 1 Hz. It uses 30-second two-window means and a mixture with a 120-row memory. Matching at 30, 60 and 120 seconds uses offline control-system event annotations. The files make a retrospective transfer check. Seventeen focused tests and pyflakes passed. The 150-update pilot completed in 33.12 seconds.

All 58 annotated events had complete follow-up at 30, 60 and 120 seconds. Every arm scored 360,948 of 361,200 EVAL seconds across four files. The 719 CAL quiet blocks came from one file. The 4,136 HOLD quiet blocks came from two files.

| 60-second comparison | d | Quiet HOLD blocks above cutoff | Covered events matched | Unmatched per scored hour | Capped delay (s) |
|---|---:|---:|---:|---:|---:|
| ALIGNED, two-window mean | 4 | 119/4,136 | 17/58 | 2.543 | 52.97 |
| SHUFFLED, two-window mean | 4 | 33/4,136 | 10/58 | 0.928 | 57.45 |
| RAW_HEAD, two-window mean | 4 | 108/4,136 | 20/58 | 2.304 | 50.71 |
| LAG_PCA, two-window mean | 4 | 112/4,136 | 20/58 | 2.434 | 51.22 |
| RAW_FULL, two-window mean | 19 | 141/4,136 | 15/58 | 0.828 | 55.22 |
| ALIGNED, mixture | 4 | 444/4,136 | 4/58 | 0.239 | 59.12 |
| RAW_TAIL, mixture | 4 | 4/4,136 | 4/58 | 0.000 | 58.34 |

ALIGNED achieved DEV aligned-target MSE of .616 versus 2.146 for SHUFFLED. Its higher two-window recall over SHUFFLED came with higher HOLD occupancy and unmatched alarms. Raw head and lag PCA had lower observed risk, fewer unmatched alarms, and shorter delay than ALIGNED at the matched dimension. The mixture gave the same 60-second event count for every arm despite large differences in quiet occupancy. Occupancy is conditional on the quiet annotations, and the HOLD blocks are dependent within each file.

[HAI event results](l5_hai_events.csv) · [HAI quiet risk](l5_hai_risk.csv) · [HAI training diagnostics](l5_hai_training.csv)

### L5 public-parameter financial transfer

The pilot uses the revised IA financial evaluator and diagonal scale transport pinned at beac51922d7d1fd5aa4572646e6ef07edb8a1dd5. The public four-axis D1 FIT geometry uses complete rows from 2008–2012. A GARCH(1,1)-t7 background with coefficients .05 and .93 provides the F1-like source. A stationary whole-vector bootstrap with expected block length 21 over the public FIT panel provides the F2-style source. Both use a new namespace, 2026121975, with independent role draws. The bootstrap inference is conditional on the public FIT history.

The pilot fits d=2 temporal representations from normal TRAIN paths specific to each background. ALIGNED, SHUFFLED and MOMENT use the same training schedule. RAW_HEAD, RAW_TAIL and LAG_PCA share the d=2 mixture score, with a separate native-width FIT PCA reference. Each arm also receives the same past-only scale transport and clipping. The common 375-day clock starts scoring on day 5 and uses onset day 126 and horizons 60, 125 and 250. Separate strict CAL thresholds use 256 paths per background. HOLD uses 256 new paths and the six predeclared location contrasts use 64 signed ALT base pairs. Covariance-only alarms remain separate nuisance outputs. Five targeted tests and pyflakes passed. The CPU pilot ran in 261.99 seconds.

| Public synthetic background | d=2 arm and target | Achieved HOLD risk | Strong-shift loss at 125 days |
|---|---|---:|---:|
| F1-like | Adaptive clipped ALIGNED, TAIL | 5.08% | 125.00 |
| F1-like | Adaptive clipped raw PCA tail, TAIL | 5.08% | 62.55 |
| F2-style | Adaptive clipped ALIGNED, TAIL | 3.52% | 124.72 |
| F2-style | Adaptive clipped raw PCA tail, TAIL | 4.69% | 44.61 |
| F1-like | Adaptive clipped ALIGNED, HEAD | 5.08% | 124.36 |
| F1-like | Adaptive clipped raw lag PCA, HEAD | 6.25% | 70.40 |
| F2-style | Adaptive clipped ALIGNED, HEAD | 3.52% | 124.66 |
| F2-style | Adaptive clipped raw PCA head, HEAD | 5.47% | 55.56 |

Under the fixed FIT scale, ALIGNED beat SHUFFLED by 2.29–3.11 capped days over the three strong F1-like supports, with 4.69% versus 6.64% HOLD risk. The F1-like losses were still near 120 days out of 125, compared with about 81–83 days for native-width PCA FULL at the same observed HOLD risk as ALIGNED. The F2-style ALIGNED losses were 0.68–0.78 days higher than SHUFFLED across those supports. On both backgrounds the adaptive clipped rank-two raw controls retained much stronger location sensitivity. The reported risks are arm-specific estimates at separately fitted cutoffs. The bootstrap backgrounds are conditional on the public FIT panel.

[Financial metrics](l5_finance_metrics.csv) · [Matched rank-two comparisons](l5_finance_comparisons.csv) · [Training diagnostics](l5_finance_training.csv)

[Revised IA evaluator guide](../pca_ia_risk_next_13h/TRANSFER_JEPA.md) · [Status](STATUS.md) · [Queue](NEXT.csv)

## Campaign disposition

The scientific queue completed on 2026-12-19 at 23:40:35 UTC. The ten completed scientific units recorded 1,014.50 seconds of execution. This sum excludes archive acquisition, lock waits, code review and publication. Three of four read-only Claude missions delivered patches. The third mission hit API 429 and the L2 work resumed after the reported 23:20 UTC reset. The first PAMAP2 download command failed before analysis and was corrected before the sole pilot. The combined verification ran 60 targeted tests successfully. The seven warnings concern pandas deprecation of the repository's round-trip parsing argument.

Scientific admissions end with these pilots. The elliptical t7 stress, a second learned-selector law and private financial panels remain deferred. The clearest next experiment is an independent location-only comparison of signed and Gaussian scores on a changed covariance law, using preset nuisance calibration and reporting both clean and nuisance HOLD risk. An eventual claim of a pretext advantage would require an aligned encoder to improve on raw and matched shuffled controls with comparable achieved risk on fresh data.

| Result | Producer | Run revision |
|---|---|---|
| L0 HAPT | [Matched public bridge](../../experiments/pca_ia_hapt_bridge.py) | `74fc79f9175a56f6278de568102403f7c97720ed` |
| L1 F3 selector | [Stable-frame runner](../../experiments/jepa_cond/next_l1_selector.py) | `3edecdbf6a236233cfe680174cc7881505c36121` |
| L2 statistical controls | [Continuous-law runner](../../experiments/jepa_cond/next_l2_continuous.py) | `04bd178e77587c7c245704aaf097ed47a3b2c9a8` |
| L2 learned forecasts | [Continuous-law runner](../../experiments/jepa_cond/next_l2_continuous.py) | `4d07f247a4c8ec8b000ee7c2a95e9d52b9d115d7` |
| L3 pilot and follow-up | [Nuisance runner](../../experiments/jepa_cond/next_l3_nuisance.py) | `454a41541b02b048c9271144069034c4e1c6820e` and `c9f2fafa9480d355d88a8633373b23263d9a5dbf` |
| L4 retention | [Fixed-frame diagnostic](../../experiments/jepa_cond/next_l4_retention.py) | `752c42c84b8ca1430bad90aa2d3ecd333666e076` |
| L5 PAMAP2 and HAI | [Event transfer runner](../../experiments/pca_ia_pamap2_jepa.py) | `9c9f15f729869404062a287888c46b0b3a7d794e` and `e976b90867ca2c2f5f27253985bb670bda399d74` |
| L5 public financial | [Matched financial runner](../../experiments/pca_ia_jepa_finance.py) | `90d437c730da81831fed33435b85192dfb1ce91f` |
