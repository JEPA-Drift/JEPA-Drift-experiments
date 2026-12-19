# F3 transfer under faster switching and weaker regime contrast

Every deployable forecast is fitted or selected on standard F3 in namespace `2026121913`, panel 0 and seed 101. The fresh evaluation namespace `2026121936` has three laws. Standard keeps daily state persistence at 0.97 and state variance multipliers at 0.25/1.75. Fast lowers persistence to 0.80 with the same multipliers. Weak keeps persistence at 0.97 and applies 40% of the original contrast, giving multipliers 0.70/1.30. The stationary covariance stays the same. Each law uses its own REF directions and thresholds calibrated on 2,048 CAL paths. HOLD uses 2,048 paths and the 125-day loss uses 512 paired ALT bases with signed alternatives. The privileged comparator knows the deployment law.

| Forecast | Standard HOLD QML | Fast HOLD QML | Weak HOLD QML | Standard FPR | Fast FPR | Weak FPR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STATIC | 6.975 | 6.976 | 6.975 | 5.96% | 4.59% | 4.74% |
| Grouped EWMA | 5.264 | 6.872 | 6.795 | 5.57% | 4.93% | 4.00% |
| Grouped HMM | 4.195 | 6.922 | 8.888 | 5.42% | 4.98% | 5.22% |
| Full-emission HMM | 3.543 | 7.153 | 9.827 | 5.03% | 4.79% | 4.74% |
| ALIGNED | 4.591 | 7.184 | 7.861 | 4.93% | 4.49% | 5.62% |
| SHUFFLED | 4.600 | 7.229 | 7.747 | 4.93% | 4.35% | 5.71% |
| Known filter (privileged) | 3.538 | 5.848 | 6.623 | 5.18% | 4.88% | 5.18% |

| Deployment law | Contrast | HEAD days | TAIL days | Diffuse days |
| --- | --- | ---: | ---: | ---: |
| Standard | Full minus grouped HMM | −4.355 | −3.464 | −4.562 |
| Fast | Full minus grouped HMM | −0.454 | −1.140 | +0.219 |
| Weak | Full minus grouped HMM | +0.516 | −0.023 | +0.029 |
| Standard | Full HMM minus ALIGNED | −8.263 | −7.321 | −9.406 |
| Fast | Full HMM minus ALIGNED | −5.511 | −1.331 | −1.259 |
| Weak | Full HMM minus ALIGNED | −4.632 | +1.844 | +1.039 |

All contrasts in the table meet the observed-risk rule at nominal 5%. The full-emission HMM leads ALIGNED on all supports in the matched and fast laws. Under weak contrast, it leads on HEAD, loses on TAIL, and its diffuse interval includes zero. Against the grouped HMM, its supported gain under fast switching is confined to TAIL, and all three weak-law intervals include zero. On the weak law the full-emission HMM has worse HOLD QML than STATIC and both temporal forecasts, while retaining a detection gain on HEAD. ALIGNED beats SHUFFLED on fast-law HEAD and weak-law TAIL and loses on standard-law TAIL.

The three L4 phases took 246.72, 246.28 and 246.04 seconds. Receipt `3034f275-6406-4eb2-8c91-4fb86fd14d99`. [Standard metrics](F3_TRANSFER_STANDARD.csv) · [Standard contrasts](F3_TRANSFER_STANDARD_PAIRED.csv) · [Standard diagnostics](F3_TRANSFER_STANDARD_DIAGNOSTICS.csv) · [Fast metrics](F3_TRANSFER_FAST.csv) · [Fast contrasts](F3_TRANSFER_FAST_PAIRED.csv) · [Fast diagnostics](F3_TRANSFER_FAST_DIAGNOSTICS.csv) · [Weak metrics](F3_TRANSFER_WEAK.csv) · [Weak contrasts](F3_TRANSFER_WEAK_PAIRED.csv) · [Weak diagnostics](F3_TRANSFER_WEAK_DIAGNOSTICS.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
for profile in standard fast weak; do
  run="logs/jepa_next_23h/f3-transfer-example/$profile"
  mkdir -p "$run"
  /usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
    .venv/bin/python -m experiments.jepa_cond.next_transfer --profile "$profile" --fixed-run "$fixed" \
    --root "$run/artifacts" --output "$run/tables"
  .venv/bin/python -m experiments.jepa_cond.next_transfer --profile "$profile" \
    --publish-run "$run" --output results/jepa_next_23h
done
```
