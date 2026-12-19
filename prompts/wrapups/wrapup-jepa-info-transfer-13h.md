# JEPA information and transfer scientific completion

## Context

New exploratory L4 campaign with a hard deadline of 2026-12-20 10:43 UTC. The previous campaign was closed before this work began.

## Validated Results

Both pinned commits resolved. The HAPT archive hash is 4ac4ae064227c07045a99551876b54d204837e995e298b6488559e209b3deb09. The new idle-thread completion route resumed the owner from a sealed probe. Common and native FULL score formulas agreed on one HAPT EVAL epoch for dimensions two, four and six. Thirteen focused tests and pyflakes passed for the new bridge. The 22.72-second pilot retained 3,991.6/6,505.76 EVAL seconds and 108 eligible onsets at five seconds. At d=2 and the nominal 5% CAL setting, ALIGNED matched 73/108 with 2/87 quiet HOLD blocks affected and 354.4 unmatched alarms per scored hour. RAW_SPREAD matched 104/108 with 0/87 and 263.4 per hour.

- `hapt_bridge_events.csv` SHA-256 `cf5ac9a0a265148495bff43b8d7f07be2792769848c3eb7dc9769374e86263b2`
- `hapt_bridge_risk.csv` SHA-256 `ca4987328aa539e655af463e2a847cf0123849d493fae0b02846f98ed9078be2`
- `hapt_bridge_training.csv` SHA-256 `bcf7751af0d335e403048303d9118ebd3f7455da8bd76985a80cdc47b23a7b95`

Eight focused L1 and predecessor tests and pyflakes passed. They check exact cardinality, predictive prefixes, cross-path isolation, observed counts, paired DEV labels and the read-only checkpoint boundary.

The L1 pilot ran for 360.05 seconds. At the nominal .05 setting, raw MLP bank versus raw ridge bank differences on strong HEAD and TAIL were −1.66 and −1.62 capped days. Raw FULL led the raw MLP bank by 4.44 and 9.20 days on the same supports. Their HOLD risks were 6.25% for raw MLP bank, 5.86% for raw ridge bank and 4.69% for raw FULL.

- `l1_metrics.csv` SHA-256 `8c4de9397cc451eb749405b94571c102edbbee49e653510a372881893643a296`
- `l1_paired.csv` SHA-256 `2341cc3f16bce47011be5d69bc817a74f41a9603cc5b0ba405e04c9585d52bf1`
- `l1_dev_selection.csv` SHA-256 `9138d96cc5502f0cf9bd74983a0ec5838759da4e798906530c9a5f24d89c1d44`
- `l1_diagnostics.csv` SHA-256 `0e807cdaaa071d72dfed6a19c272c627cbd00a8585c4eeba59b97b2b230f19a1`
- `l1_oracles.csv` SHA-256 `3f54ba0433621de48a194aa16972d7096643dfaa1e7ca758541b562bc35c8bc6`

Six focused L2 and related HMM/channel tests and pyflakes passed. The new draw and score tests cover role isolation, paired interventions, positive covariance and predictable forecast prefixes.

The L2 Gaussian statistical baseline ran in 41.89 seconds. HMM full emissions led on DEV and HOLD QML (11.77998 and 11.71308) and scale loss (69.67 capped days at 4.69% HOLD versus STATIC 104.89 at 3.52%). Location risks were all below 3%.

- `l2_continuous_forecasts.csv` SHA-256 `39d27307decf5575fac81e49c60c7e83217d7b755f61d0c68bcc181887faabc6`
- `l2_continuous_metrics.csv` SHA-256 `db198b3c335c8aede554968596f327592a7809c2bf79fb354409674120bf01c9`
- `l2_continuous_paired.csv` SHA-256 `de6b9b3dc0c0cae6663a1317c480bcaa179b543355419ec1b620510e70ffbe64`

Seven focused L3 and predecessor tests and pyflakes passed. They cover causal prefixes, signed pairing under nuisance interventions, sign invariance to positive rescaling and the location-only composite CAL rule.

The L3 pilot ran in 17.89 seconds. On clean CAL the HMM Gaussian and STATIC sign location scores reached 3.52% and 3.91% clean HOLD risk, with 97.66% and 6.25% worst nuisance risk. Their pure TAIL losses were 65.90 and 99.09 capped days. Composite CAL raised HMM TAIL loss to 124.44 days.

- `l3_calibration.csv` SHA-256 `55594908781cf1832052f5affbc34fafe32868feb369f7bc59b9ef1ad1b701d7`
- `l3_joint.csv` SHA-256 `1eeed1e70285aacb525185e9edf7d2bd7f1f48b44efd2fb60d035a26f1f058df`
- `l3_location.csv` SHA-256 `31d93f752883e5ef8b472981e2bf391f4f8182af0f101c77a59dd5760726b6ab`
- `l3_paired.csv` SHA-256 `257c4f6013f4510bdf916b34b3ca0dcbd68a8a34265a11e236650e272f93e16d`

Three focused L4 and predecessor tests and pyflakes passed. The checks cover final-row perturbation, projected Gaussian algebra and negative signed-proxy estimates.

On 128 independent REF windows the 3.90-second L4 diagnostic gave strong rank-eight ALIGNED response proxies 0.03932 HEAD and 0.01993 TAIL, versus 0.04496 and 0.02107 for SHUFFLED. The ALIGNED and raw-history anchors both approach the raw HEAD response and remove most of the TAIL response.

- `l4_jacobian_spectrum.csv` SHA-256 `f02a03b8a9355f7ecf13bed4be81d67003498f1b6d6d08467a7a052340e1b131`
- `l4_retention.csv` SHA-256 `2b1c7b1cf49bbcba7fb44ce09fb451ddac32cc73e3ea490dd5f1078bc22f6741`

Sixteen focused public transfer tests and pyflakes passed. The PAMAP2 bridge supports nine and 27 input axes with the same d=4 output on common scored timestamps. The revised public IA evaluator, its direct dependency and tests are byte-identical to their source at beac51922d7d1fd5aa4572646e6ef07edb8a1dd5.

The PAMAP2 nested archive hash is 6c2282b5b52775cd0588d450d10a315260c94fa3228b9fe453f48c47fda106f4. The 42.45-second pilot scored 3,695.8 native reduced seconds versus 1,641.8 complete-axis or common seconds. The common support covered 7 of 15 annotated onsets at five seconds. ALIGNED matched 0/7 using either score on both input policies.

- `l5_pamap2_events.csv` SHA-256 `9cffdb9a12ea7ce609b35fbcd6e6771fe1dc6fb19e2e59b9b7a1798a933809e6`
- `l5_pamap2_risk.csv` SHA-256 `beed7a402655ff487aace9051aa5aa3a4ad1510da935faef540f977813169758`
- `l5_pamap2_training.csv` SHA-256 `73b2967402a60b0fff0b74bf50de79e99f3c90f7dcc18c3ddeb4996217e393f8`
- `l5_pamap2_fit_channels.csv` SHA-256 `f644c8362459384ada22732ce51f229767e7d97ec2038ea51d30958b63d7ef34`

HAI 22.04 was fetched at publisher pin 2a814cebc9a66b06c9e5cd545e2d72e65d383737. All ten file checksums verify. The checksum manifest using basenames has SHA-256 54b315c1ba2e7924323a795010a51f17f902ed9fb11c71542880c7b7e3af8a49. Seventeen tests and pyflakes passed for the shared event-transfer runner, including the HAI scoring clock.

The HAI pilot ran for 33.12 seconds. At 60 seconds all 58 events were covered over 360,948 scored seconds. ALIGNED two-window mean matched 17/58 with 119/4,136 HOLD quiet blocks above cutoff and 2.543 unmatched alarms/scored hour. RAW_HEAD matched 20/58 with 108/4,136 and 2.304/hour.

- `l5_hai_events.csv` SHA-256 `1e8d936e0209e2404d16e750c269c97848658ee5e026831e040557e1cd8c6a3e`
- `l5_hai_risk.csv` SHA-256 `db9d5adf30186cfd00b2c9eec079c467aa6a244e73ba91bc286dab0f5603a13b`
- `l5_hai_training.csv` SHA-256 `8183e5a3784c72143807eb0a2ddc51907be37ee9d8bcfe89d011ef2599c63fcb`

Five focused public financial tests and pyflakes passed. The runner uses new synthetic role seeds, common onset and horizons, past-only scores, and the revised IA strict CAL evaluation. The public FIT input is the tracked D1 panel with date array SHA-256 c4449ec694055d472c09e31ac2cf65c973abe400f5d75c6e7d3f40d85d3804c9 and return array SHA-256 a2a2730a5fff70392d89c444743aac078a448afdaa9691f167721f804e1d7bb1.

The portable financial pilot completed in 261.99 seconds. For strong TAIL shifts at d=2 and horizon 125, adaptive clipped raw tail PCA scored 62.55 and 44.61 capped days on F1-like and F2-style, versus 125.00 and 124.72 for adaptive clipped ALIGNED. HOLD risks were 5.08% for both arms on F1-like and 4.69% raw tail versus 3.52% ALIGNED on F2-style.

- `l5_finance_comparisons.csv` SHA-256 `b0b6dc09db7f9bb3b0dde2528d4d5baaa7bdecb8f06ac574ee2a46d8d7c4beb7`
- `l5_finance_metrics.csv` SHA-256 `91d83bbc5329c1ddd1a4cfb6795557bde0119029950fd8bf7cca366e7acc2c99`
- `l5_finance_training.csv` SHA-256 `8be0c2aa348b6968f82cb7185cf0cce616862db1282384ca6f86dbf06e63f568`

The learned L2 patch from the post-reset mission passed 14 targeted tests and pyflakes. The shared spectral head uses TRAIN standardization and converts covariance forecasts to the original score units. The test covers independent evaluation namespaces, prior-only forecasts and the measured wall-budget scratch comparator.

The learned L2 pilot ran in 118.13 seconds. HOLD QML was 11.7272 for HMM full emissions and 11.8313 for ALIGNED. Their location losses were 104.87 and 115.17 capped days at 5.08% and 3.52% HOLD risk. Wall-budget TEMP took 6.837 seconds for 1,020 QML updates versus 6.839 seconds for ALIGNED. It gained 1.44 days on location at the same observed HOLD risk.

- `l2_learned_forecasts.csv` SHA-256 `912305ee92a44762aab828629aadac51a74524664932561c36c24c4c0dcb3f02`
- `l2_learned_metrics.csv` SHA-256 `e8a7c22bcb779d48c32ca796b1b55b61c15245ef7c1f4801e3a612f03d6aeff7`
- `l2_learned_paired.csv` SHA-256 `a34ebedef0216bdf7324d9a284a2e879bced8d85dea64bb92038ec646abb1324`
- `l2_learned_training.csv` SHA-256 `9726e5e3f8799c88fc3bb04ab5e2a45dc71afdf17eaa55353e85ee095e6b6fc3`

The larger L3 follow-up finished in 112.36 seconds. Under clean CAL, worst nuisance risk was 5.66% for sign and 98.34% for HMM Gaussian. Their TAIL losses were 93.21 and 62.42 capped days. Under composite CAL, sign retained a 26.52-day TAIL advantage with different observed clean risks of 4.49% versus 0.00%.

- `l3_followup_calibration.csv` SHA-256 `d5849af54c1d744c4904e73e68ecd9c376f09ee052ba1175de45f8c53bd49e45`
- `l3_followup_joint.csv` SHA-256 `98566eb8b9037e26273e3730edf1adbf30259f640eae0aaae97ee2f3bfda3535`
- `l3_followup_location.csv` SHA-256 `139838d3eca75c30d2288edef85f8bb07e3756f9250857f9fec4d6f9ddc8543d`
- `l3_followup_paired.csv` SHA-256 `04bb04954bafbeded90566966aa9494d09b8e6dc564bf943a05d07cbe2c786bd`

The combined 60 targeted tests passed. Ten scientific units recorded 1,014.50 seconds in total.

## Errors and Dead Ends

The tests report pandas deprecation warnings about the repository's round-trip read setting. The environment is shared and uses PyTorch 2.6.0+cu124. Claude's third mission returned API 429 with a quoted reset at 2026-12-19 23:20 UTC. It delivered no usable L2 patch. The first PAMAP2 download command passed malformed arguments and failed before analysis. The corrected command verified the nested archive and enabled the single pilot.

## Current State

The branch is based on a4ba735d5ff1c868dc3f5fe2acf759948be55b4d. IA import 9eaafdd95cc3788d701523cb360339d9a8f39c6f is published in 13296a9bbb0125c8038cbd87bc6ae6f36f02ea91. The L0 bridge and HAPT results are published through a91f5f94da8d807e9a37be52d22a98fee150af56. L1 used code commit 3edecdbf6a236233cfe680174cc7881505c36121 and published results in 1ba06141262f779c5954ccc9ad17619cf23ba01f. The L2 statistical controls and aggregates are published in 894e3631ea101fa47e04b41a09ff80902891c2d6. The L3 runner uses Gaussian, clipped and signed location streams, with separate all-change metrics.

## Vigilance Points

Use achieved HOLD risks and EVAL unmatched alarms per full and scored hour. Scoreable support, annotation eligibility, and chronological exposure have separate denominators. Keep public raw archives and private receipts local.

## Recommendations

The scientific queue is complete. Keep the existing 2026-12-20 10:43 UTC deadline callback as the only pending job. A future study can test the signed location trade-off under a different, fixed nuisance law without changing the existing score or using evaluated paths for threshold selection.
