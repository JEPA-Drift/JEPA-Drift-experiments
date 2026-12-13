# JR04 receipt

**Scientific disposition** `NO_ELIGIBLE_CHECKPOINT` at `SCREEN`, carried through `EXPORT`. The W_C review returned `PASS` with `OPEN_FINDINGS=NONE` on this scientific stop. The campaign ended at `SCREEN` before recipe selection. JR05 remained unopened.

## Authority and sealed chain

- Design and descriptor SHA-256 `66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc`
- Registered JR04 GO SHA-256 `323f80fb34d86d75468cc7270bb78dfccc7eece6005f335a319af3151a9a9528`
- Debited matrix SHA-256 `29a864ef7a2f6ef9ef09e72ed0096b8260ce15ee7aadd5ad05de67c00089597c`
- Seed registry SHA-256 `af141afcebcf113f7c9e9bffd43c3b895115ee15003d253bde8d89782b4e4bfb`. Root `2026121003`. SCREEN fit `100` and network seeds `11–15` for each of L0, T1, G1 and G2.
- Scientific artifact root `results/jr_gaussian/66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc`

| Phase | Manifest SHA-256 |
| --- | --- |
| PRE_SCREEN | `f1ce1a62fa7b8d153c13c260d438014763b5623724cd8b5ce24fc39967731d2c` |
| SCREEN | `2b2d439ca8425b7638903c00ee9ef4dc3917bd182254761e22f19b2443c88a5e` |
| EXPORT | `d7c486754654f373cd7d1975260cae1f2942710d8c3bda6363202d2e0a7a1869` |

`EXPORT` binds `PRE_SCREEN` and `SCREEN` and records `terminal_phase=SCREEN`. It includes `candidate_selection.csv`, `gradient_diagnostics.csv`, `health_gates.csv`, `issues.csv`, `representation_diagnostics.csv`, `target_diagnostics.csv`, `training_metrics.csv`. The manifest and `issues.csv` record `NO_ELIGIBLE_CHECKPOINT` for the omitted tables `probe_metrics.csv`, `readout_comparisons.csv`, `shift_sensitivity.csv`. `ABLACTIONS`, `FREEZE_RECIPE`, `REPLICATION`, `DEV_READOUT` and `FROZEN_JR_EVAL` were skipped.

## Results and seed inventory

Five L0 legacy reference fits completed, with G0 limited to bridge finiteness and identity checks. All 15 T1, G1 and G2 fits ended without an admissible checkpoint. T1 and G2 recorded zero G2 passes. G1 passed G2 in 566 epochs and failed G3 in each of those epochs. The recorded G3 verdicts support the scientific stop within the signed design. The geometry failure mechanism remains unidentified.

The sealed `health_gates.csv` contains 12,350 verdicts. The table below reports the last-epoch diagnostic G2 score when present, separate from the terminal selection score. The EPOCH score in `candidate_selection.csv` is an epoch index. Representation diagnostics for the 15 rejected fits use the raw-MSE reference checkpoint for diagnostics.

The terminal sidecars and epoch headers are in `logs/jepa-gaussian-repair/jr04-checkpoints/66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc/SCREEN`. Sidecars use `<recipe>-<fit>-<seed>.json`. Epoch headers are under the corresponding fit directory.

| Recipe | Fit | Seed | Epochs | Status | G2 passes | G3 failures after G2 | Last G2 score | Terminal sidecar SHA-256 | Epoch header SHA-256 |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- | --- |
| L0 | 100 | 11 | 49 | PASS | NA | NA | NA | `63c6ff42aa88d5f83952744a40dcacb2cde0832fff6c3821a052bc715b73cc3c` | `10a82536537058facadff098078f6e30d9b8c3c347a3066b2d30e99a9eea872a` |
| L0 | 100 | 12 | 111 | PASS | NA | NA | NA | `95310e8728694419aee73dd017aa62556d49c95a14f3673401235a582b6866de` | `6aa5e8953b006b88b1d57386c3b00170d6132874c69a793a20a0f20356bc7854` |
| L0 | 100 | 13 | 32 | PASS | NA | NA | NA | `d9b4ebfe50486c4646c944e5e2225381b25b290ed9b9a942f1821d086836a3de` | `48217f9ab3fd203344e43cbb029515244deff4b59f57941858328babb44f8e70` |
| L0 | 100 | 14 | 95 | PASS | NA | NA | NA | `89b905d1fa777ed66085ac75aa71e29fea85b1f28456034eb28085c0a8851c96` | `56b3007dd1c7c1c71784f16a8c9f5b3e867bf7d7046c27ff267918b02ee87f96` |
| L0 | 100 | 15 | 63 | PASS | NA | NA | NA | `82f49f3c733db3add1c9ec195f3bbc0eae2e970e8cf7f1c3745c190b5c446bf4` | `c73eae8e13187369d9b3346da4d0317c79128d30f07b44f1ef3d2e914ace6f89` |
| T1 | 100 | 11 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -0.003186 | `bd4cc7da170f91f1900cc88ea189c0ec5ffdc6a327223bc209fcb44ed7bfacef` | `0c3d23b032510016f9ff958f6bba52bb89e62917caab1cd57242ae13e797635c` |
| T1 | 100 | 12 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -0.007875 | `5b6ea6056e7a590b8f926df1482d3bd75251e9543ceb980162b545c23493297b` | `1004c10581645b412c607d544034d6dc3eb7422c2be7480adac329983407a4db` |
| T1 | 100 | 13 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -0.003198 | `38317a46c4f28f41f16245a5a2c5014a635d379db217095be53f9e574ad3a25d` | `fa1468c157801dc39c430af05d48a90f7351ff36e99e91ff15032e731f4169f7` |
| T1 | 100 | 14 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -0.000675 | `5cfdb837beb8d55fdec1e29e37b85447f3c4d4f8e12c1fc085a7d0c324d21a43` | `d0bf5e8eb91358b408516a70a5a55cdb9a96199dfaccebd3d9d527b5a6a30653` |
| T1 | 100 | 15 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -0.003709 | `415c7b9ffcb23a11bf6855c853179e10d4ab9f0d427e40cf79ebf5ccdfcc60f3` | `7a7e77f47bcd1efb7211f40c135bcefe0d5b1f6716c98af1bf9a3c59ceb9392d` |
| G1 | 100 | 11 | 200 | NO_ELIGIBLE_CHECKPOINT | 127 | 127 | 0.421619 | `1aed980b3b92630d8eed79ef445881925640a0e1581bb1bef3ff5fe1c952bd73` | `738e7d2cfcf289462740a48c9d55ac8fdb8d3e33f94ee3534de8c9e78f8805be` |
| G1 | 100 | 12 | 200 | NO_ELIGIBLE_CHECKPOINT | 111 | 111 | 0.324053 | `e4175043039e31ddfb18c51ec1459ad6d41854bbb808eaab6f0757a294d3dd1b` | `3dad9201c829c9df885f394dbd062668322c13efc2145ef22ece13afe3c2b861` |
| G1 | 100 | 13 | 200 | NO_ELIGIBLE_CHECKPOINT | 89 | 89 | 0.323937 | `182b77c41760578612c412d182769acb1bca5253d2eb716f7ede33e53a3c8848` | `a5164a5b031e6f794d52b3a4b5c59ddf1f7f8f4a2e9c637ae41b0f2588ed9dfa` |
| G1 | 100 | 14 | 200 | NO_ELIGIBLE_CHECKPOINT | 127 | 127 | 0.501947 | `fd4c852ffcb5035174422f7b239b33b48101907604db3feced7365aae601e0b3` | `dc74f4e6b9a1843bb134705f120bea05f66075d0102e889bd5f10acda769b229` |
| G1 | 100 | 15 | 200 | NO_ELIGIBLE_CHECKPOINT | 112 | 112 | 0.438476 | `a8b46b2b1a44e347e146fc6a42388a015655c7423520b1be2e8387ad818e001d` | `55b0dc9d31e9fd181271e6448e3c968d14835921d161dbd610172c3470ef0f7c` |
| G2 | 100 | 11 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -2.961357 | `c5fbebb81b765b2ec5de7c2c7e2ee7bbb5c0c399682e933ae2538c9a748953f3` | `12cfb29dec58f9f602ce216dd588c84d0efac006fb567ebe028d6d2b8b8de186` |
| G2 | 100 | 12 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -1.726561 | `20fbc2fe89f5ac82f727293fa73184a423de7067901bced18c5273ec4e3ade48` | `f62e3d8054abf5b05469f73ff4e9d17249601189ae4394e7bf8cb2c52374da51` |
| G2 | 100 | 13 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -1.415889 | `7f0b82ec14968bfb3436cce269637c88e58b7c6e210b7118c550f2516c35f5b2` | `64c6b55b8f9663cbf37c2c92520605fe00756763ba2e94317047e8d0694ed008` |
| G2 | 100 | 14 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -4.545164 | `f9215984a0db32f3ca2f2b3022a166eabbc9e1d86cf35d8f18260e4e30cdb364` | `428992374ac6b4045cf0b266039f8d7cf7f8b4eff7eb532dc36c31781600d25a` |
| G2 | 100 | 15 | 200 | NO_ELIGIBLE_CHECKPOINT | 0 | 0 | -1.129771 | `343f05ae64a2812a8aa298a97be1c16266d62ddd991c625ca578586388ad33ae` | `3942bde144baecee4acfc8956635ebb36b1074f66a17e6423140ba36ea38b537` |

## Execution ledger

The researcher ordered one technical interruption for the PCA-Native FD9 handoff. The first SCREEN attempt closed with exit 75 and preserved eight terminal fits. The second attempt resumed the 12 pending fits under the same design and seed coordinates. All four receipts are closed and drained. Cgroup CPU time is counted once per attempt.

| Phase | Session | Exit | CPU jobs | CPU seconds | Wall seconds | Receipt SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| PRE_SCREEN | `42db5622-bc20-4f58-a238-2522fbd2f9a1` | 0 | 1 | 2.102318 | 0.044741 | `7ad397a047f1db2bc9dec45671c7f92b8a4783cd06290c43c3454915f838013f` |
| SCREEN attempt 1 | `957ae906-4ce9-41e2-b439-bbedcafc1ca9` | 75 | 17 | 124114.843071 | 37734.627891 | `57f3d059535bb7a4f9fbfa6312b7d5297a2e2625e63f8ebca80e4ea0f86aa0f1` |
| SCREEN attempt 2 | `019e9324-c1ee-4e20-92f5-2e087ec326f6` | 0 | 13 | 76478.158924 | 38113.942087 | `cf55628e0cf36c028fd7cc71fac3cb05e71ac16371bb8f323550ae0d171922aa` |
| EXPORT | `4b7436f0-c59c-4027-b34c-43c5516d6624` | 0 | 1 | 10.504894 | 8.515823 | `b5adc31b62e116fe49e856f3810bd262d8c5be8179968e90e3688fd6c494ea82` |

Total usage in the replacement campaign root is **32/47 CPU jobs**, 200605.609207 CPU seconds and 75857.130542 wall seconds. The replacement GO had already debited the prior design's PRE_SCREEN expenditure. The four receipts are below `logs/jepa-gaussian-repair/jr04/66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc`.

## W_C closure

Read-only review session `3cb936a0-62df-42d8-8810-cfeb1099fadd` closed with exit 0, `drained=true`, `ledger=CLOSED` and `FD9=UNUSED`. W_C reconciled the mounted fit and gate evidence. Full-file hashing, original sidecar bindings, drainage and checks against the full exports were performed outside the review sandbox.

| Review evidence | SHA-256 |
| --- | --- |
| Dispatch | `f3c40574a176dd5247b08aa9a26b4aecc19d6bac86fda99ddc8ca87bc6066f29` |
| Final job receipt | `40d913f27851e4975338f19d419196f5be038125d10c204685147b391d2c860f` |
| Raw verdict transcript | `78303c865d09530a27d6938b9f9c54f4e2c6a66253083a4c59cf073cb32c2d7f` |
| C closure document | `8acbcd1b7a0203f661229a653b3d1189563010ca35d733d130b75c90b6a66283` |
