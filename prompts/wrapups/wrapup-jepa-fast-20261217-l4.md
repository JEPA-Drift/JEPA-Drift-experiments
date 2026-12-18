2026-12-18T06:45:51Z

# JEPA Fast v3.1 L4 campaign wrap-up

## 1. Context

The single v3.1 authorization covered Gaussian architecture screening followed by the two financial analogues on L4. The repository base was `61d66c471c0d20e5d6f9e09186089eb187166249`. The campaign clock started at 05:36:14 UTC. PCA Native remains a documentary reference, and all newly generated observations are synthetic. Publication targets `explore/jepa-fast-20261217-l4`.

## 2. Validated Results and Errors

Gaussian FINAL finished on two panels with 4,000 CAL, 8,000 HOLD and 512 ALT paths per family and panel. `RANDOM_WHITE20` had mean RMST250 115.37 days. L_ADD, RMLP_GATE_SIG and T_MEAN had 127.73, 129.70 and 155.23 days. The RMLP_GATE_SIG vs RANDOM_WHITE20 paired FPR intervals fit within the descriptive ±1 percentage-point margin on both panels. The sliced CF adaptation improved the parent RMLP_GATE in DEV by 5.63 days without surpassing the best control.

Financial FINAL used p20,d8, 1,600 CAL, 2,400 HOLD and 480 ALT bases per scenario, generated for each of two panels per synthetic source. Both signs share a base and the two network seeds share evaluation paths within a panel. The paired weak H125 loss differentials for RMLP_GATE_SIG were +0.078 days on F1 vs PCA_TOP and +0.127 days on F2 vs RANDOM_FULL. Their descriptive intervals were [−0.210, +0.365] and [−0.098, +0.352]. Every fitted recipe's loss differential was positive on both panels of both sources. Several FPR comparisons were flagged or inconclusive. An additional calibration cohort was not opened. Conditional exploratory ablations covered INFO/PREFIX/FULL/FIXED, EWMA continuous and signed sensors, and nested p97. EWMA reduced VOL alerts in the tested cohorts. The p97−p20 paired weak-loss increase for the dense arm was +0.35 days on F1 and +0.52 on F2. These results are `EXPLORATORY_NOT_CONFIRMATORY`.

The initial G worker returned 1 because both T_QUERY fits lost effective monitored rank under BF16 odd extraction. Archived `g-dev` records keep the failure. The corrected FP32 odd readout restored rank eight and a separate T_QUERY_FP32 retry completed in both panels. No scientific runs were repeated because of callback delivery. The dated G0 checkpoint results require the original mixed-precision extraction path, as documented in the report.

## 3. Current State

Campaign state `COMPLETE`. `g-dev` remains `PARTIAL` as a recorded initial precision failure. All subsequent scientific waves finished, including the full G and F FINAL allocations and three financial ablations. The pinned checkout `.venv/bin/python` is Python 3.12.9 with NumPy 2.4.4, SciPy 1.17.1 and Torch 2.6.0+cu124 on NVIDIA L4 driver 550.107.02. Single-thread BLAS was used. The complete F FINAL wave took 220.28 seconds. The F policy ablation took 982.15 seconds.

The systemd user bus was absent. The local pack launcher used `start_new_session=True` with bounded `timeout`, retained the private environment file and existing worker/finalizer, and produced the receipt, `.exit` and `codex queue --resume` in that order. The real microjob callback was received in this session with worker and notification exit 0. Job receipts, checkpoints, and first-hit arrays remain under the ignored `logs/jepa_fast/l4/`.

## 4. Inventory and Verification

- `experiments/jepa_fast/`
  - The delivered `benchmark.py`, `financial_core.py`, and `population.npz` match the pack byte for byte. Remaining modules implement fit, model inference, bounded orchestration, evaluation, reports and a targeted runnable smoke.
  - Pack benchmark, financial core and async tests passed. `python -m experiments.jepa_fast.smoke` and `compileall` passed. Final CSV checks covered 104 G detection rows, 1,920 F event rows, 64 F risk rows and 576 matched dimension rows.
- `results/jepa_fast/l4/`
  - `REPORT.md`, SHA-256 `15c10de2af8bd6e1930166975448a5d0067917e8794ac9952d0158a76a136ef2`.
  - `detection.csv`, SHA-256 `47ca16b36433a1901f491457ffd7c57bb78721b00458fc133e9652e28a461753`.
  - `financial/events_metrics.csv`, SHA-256 `7c4e0446dcfeb66bb7b69fd59d06873107a5abcda3c13acaf18461bfee1ea9d2`.
  - `financial/paired.csv`, SHA-256 `bf3b52586e36d06e2933032edc043b899ced300f120d03401fc89857e0f7c8f8`.
  - `financial/generator_manifest.json`, SHA-256 `50bd0d8841c603b08b61062d8229a5d502f8289211eadc600819e54e57fd04da`.
  - `COMPARAISON_GLOBALE.md`, `STATUS.json`, `decisions.json` and the fit, diagnostic, risk, prediction and resource tables cover the remaining aggregates.
- `figures/jepa_fast/l4/`
  - Gaussian RMST and financial FPR versus weak loss, PNG and PDF, rendered from the public summaries.

## 5. Vigilance Points

Historical F1 parameters remain unavailable or unauthorized. `F2_SBOOT_REAL_LOCAL_ONLY_NOT_RUN`. F2 uncertainty conditions on the synthetic donor banks. F proxy J and the latent mean proxy have no exact KL interpretation. Market drift effectiveness and the realism of the synthetic generators remain open. No natural p97, alternate d, matched F0, or temporal JEPA wave was opened.

## 6. Recommendations

The localization results do not support advancing an encoder to confirmation. If the nuisance finding is pursued, preregister an independent comparison of EWMA at fixed representations and explicit risk precision. A historical-generator comparison requires a separate authorized mandate.
