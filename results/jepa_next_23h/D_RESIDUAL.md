# Residual covariance correction on fixed grouped EWMA

F1 and F2 use panel 0, seed 101 and independent cohorts from namespace `2026121928`. All three learned arms use the same causal grouped EWMA with decay 0.90 and dynamic weight 0.50. The trainable rank-five correction starts at identity and adds a 0.05 penalty on the mean squared norm of the bounded log corrections. Each arm uses 800 final QML updates. ALIGNED and SHUFFLED each add 800 pretext updates. Normal VALID QML chooses the convex blend weight from 0, 0.10, 0.25, 0.50 and 1. The raw correction and the identity anchor are retained as controls.

All arms use SPREAD8 with 1,024 CAL and 1,024 HOLD paths per generator and 256 paired ALT bases with signed alternatives. F2 keeps separate TRAIN, VALID, REF and EVAL donor banks. Loss has a 125-day cap. The table shows HOLD results at nominal 5% and the VALID-selected correction weights.

| Generator | Forecast | Weight | HOLD FPR | HOLD QML |
| --- | --- | ---: | ---: | ---: |
| F1 | STATIC | | 5.08% | 6.62715 |
| F1 | Grouped EWMA identity | 0 | 4.79% | 6.45287 |
| F1 | TEMP | 0.50 | 4.59% | 6.43119 |
| F1 | ALIGNED | 1 | 4.49% | 6.43280 |
| F1 | SHUFFLED | 1 | 4.30% | 6.43028 |
| F2 | STATIC | | 4.69% | 6.24486 |
| F2 | Grouped EWMA identity | 0 | 4.30% | 6.14258 |
| F2 | TEMP | 0.50 | 4.69% | 6.13757 |
| F2 | ALIGNED | 0.50 | 4.30% | 6.13970 |
| F2 | SHUFFLED | 0.50 | 4.30% | 6.13989 |

VALID-weighted ALIGNED minus identity yields −0.502, −0.463 and −0.088 capped days on F1 HEAD, TAIL and diffuse. On F2 the corresponding differences are −0.209, −0.016 and −0.002 days. All six intervals include zero at comparable observed risk. The F1 SHUFFLED HEAD contrast against identity is −1.064 days [−1.882, −0.247]. The F2 unshrunk ALIGNED HEAD contrast is −0.627 days [−0.993, −0.261] against identity, while the VALID-selected F2 ALIGNED weight is 0.50.

VALID-weighted ALIGNED reduces capped loss against STATIC on three F1 supports and F2 TAIL and diffuse at comparable observed risk with paired intervals below zero. Against VALID-weighted SHUFFLED it loses on F1 HEAD and TAIL and gains on F2 HEAD and TAIL. Those differences range from 0.100 to 0.562 days in absolute value. F2 diffuse also favors ALIGNED by 0.049 days at this operating point. The paired intervals condition on the fits, calibration and evaluation bank. Each generator has one panel and seed.

The complete L4 run took 313.84 seconds. Per-fit times range from 4.57 to 11.00 seconds. The receipt is `fd928f6e-f209-48bb-a6ee-bdad1af62f3b`. [Metrics](D_RESIDUAL.csv) · [Paired contrasts](D_RESIDUAL_PAIRED.csv) · [VALID weights and training times](D_RESIDUAL_TRAINING.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
run=logs/jepa_next_23h/d-residual-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_d --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_d --publish-run "$run" --output results/jepa_next_23h
```
