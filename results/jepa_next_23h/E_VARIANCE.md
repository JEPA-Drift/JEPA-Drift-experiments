# Separate covariance-scale detection on F3

The alternatives multiply the covariance of every raw return channel by 1.5 or 2/3 from day 126. They leave the F3 latent-state draws intact. The detector accumulates two Gaussian scale log-score CUSUMs on the squared Mahalanobis norm of the current innovation. Every forecast uses the same working scale ratios and a single threshold for the maximum over both directions and monitored days. The declared alternatives match the two working ratios. The conditional forecast stays causal and can update after onset.

The experiment uses F3 panel 0, seed 101, TRAIN/VALID namespace `2026121913` and fresh evaluation namespace `2026121935`. Each arm has 2,048 CAL, 2,048 HOLD and 512 paired ALT paths per variance ratio. Each ALT base is one path. The historical loss caps misses, late alarms and prealarms at 125 monitored days. These tests target variance changes. Location experiments continue to count global volatility increases as nuisance alerts.

| Forecast | HOLD FPR | Variance increase recall | Increase capped days | Variance decrease recall | Decrease capped days |
| --- | ---: | ---: | ---: | ---: | ---: |
| STATIC | 5.22% | 98.24% | 13.58 | 97.66% | 17.81 |
| Grouped EWMA | 5.27% | 9.38% | 115.77 | 1.37% | 124.26 |
| TRAIN-fitted grouped HMM | 6.25% | 99.02% | 23.08 | 97.07% | 32.38 |
| TEMP | 5.13% | 99.22% | 22.82 | 89.06% | 69.70 |
| ALIGNED | 4.59% | 99.41% | 22.52 | 88.09% | 69.40 |
| SHUFFLED | 4.69% | 99.41% | 22.59 | 88.09% | 70.84 |
| Known filter (privileged) | 5.86% | 99.22% | 29.81 | 97.66% | 38.89 |

At nominal 5%, the grouped HMM trails STATIC by 9.50 capped days for the increase [7.73, 11.28] and 14.57 for the decrease [12.50, 16.64]. Its loss is lower than ALIGNED by 37.02 days on the decrease [−39.88, −34.17] for HMM minus ALIGNED. Their increase interval includes zero. ALIGNED lead over SHUFFLED on the decrease is 1.44 days [−2.62, −0.27] for ALIGNED minus SHUFFLED, and both intervals versus TEMP include zero. Each of these contrasts meets the observed-risk rule. The adaptive forecasters' normal-covariance ranking yields a different ordering for detecting persistent shifts in scale.

The L4 run took 35.46 seconds. Receipt `c806164f-a820-4ffb-bf85-8299495aeb42`. [Metrics](E_VARIANCE.csv) · [Paired contrasts](E_VARIANCE_PAIRED.csv) · [Privileged diagnostics](E_VARIANCE_DIAGNOSTICS.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/variance-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_variance --fixed-run "$fixed" \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_variance --publish-run "$run" \
  --output results/jepa_next_23h
```
