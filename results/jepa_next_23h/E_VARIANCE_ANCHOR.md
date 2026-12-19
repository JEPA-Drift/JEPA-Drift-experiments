# Determinant anchoring on the F3 variance task

The anchored arms preserve the current covariance shape and multiply it by a positive scalar to match the TRAIN STATIC determinant. They reuse the frozen grouped EWMA, grouped HMM and ALIGNED forecasts. Both the native and anchored arms use the two-direction covariance-scale CUSUM from [the separate variance task](E_VARIANCE.md). Joint thresholds are recalibrated per arm.

The experiment uses F3 panel 0, seed 101, TRAIN/VALID namespace `2026121913` and fresh evaluation namespace `2026121938`. There are 2,048 CAL, 2,048 HOLD and 512 paired ALT paths per variance ratio. Each alternative acts on every return channel at day 126. Loss uses the 125-day cap.

| Forecast | Native HOLD FPR | Anchored HOLD FPR | Native increase loss | Anchored increase loss | Native decrease loss | Anchored decrease loss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STATIC | 5.42% | | 14.31 | | 16.46 | |
| Grouped EWMA | 4.00% | 4.39% | 116.11 | 122.74 | 124.11 | 56.94 |
| Grouped HMM | 4.10% | 4.74% | 23.66 | 125.00 | 30.46 | 75.57 |
| ALIGNED | 5.22% | 5.13% | 22.80 | 121.94 | 67.42 | 75.95 |

At nominal 5%, all anchored-minus-native pairs meet the observed-risk rule. On the increase, anchoring raises capped loss by 6.62 days for grouped EWMA, 101.34 days for the HMM and 99.13 days for ALIGNED. HMM recall falls to zero. On the decrease, anchoring reduces grouped EWMA loss by 67.17 days [−68.74, −65.60] and raises HMM and ALIGNED loss by 45.11 and 8.53 days. The decrease recall of anchored grouped EWMA and HMM reaches 100%, with longer detection losses than STATIC. Every anchored-minus-native and anchored-minus-STATIC capped-loss interval excludes zero at this level. STATIC retains the lowest capped loss on both variance targets.

Normal HOLD QML changes from 5.271 to 5.413 for grouped EWMA, from 4.205 to 4.549 for the HMM, and from 4.601 to 4.858 for ALIGNED. Holding the determinant fixed preserves relative shape. It leaves large directional differences in sequential detection.

The L4 run took 47.36 seconds. Receipt `42979e1a-79a3-4114-b3b3-7636d8553ca0`. [Metrics](E_VARIANCE_ANCHOR.csv) · [Paired contrasts](E_VARIANCE_ANCHOR_PAIRED.csv) · [Privileged diagnostics](E_VARIANCE_ANCHOR_DIAGNOSTICS.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/variance-anchor-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_variance --fixed-run "$fixed" --with-anchor \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_variance --with-anchor --publish-run "$run" \
  --output results/jepa_next_23h
```
