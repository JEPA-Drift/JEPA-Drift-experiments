# TRAIN-fitted HMM and temporal forecasts under one PCA bank

The comparison uses F3 panel 0, seed 101, TRAIN/VALID namespace `2026121913` and fresh evaluation namespace `2026121931`. Every arm uses the same TRAIN PCA frame, predictable information mask and FULL and PC1 guards. The complete bank maximum over components and monitored time is calibrated per forecaster on 2,048 CAL paths. HOLD uses 2,048 null paths. The four location scenarios use 512 paired ALT bases with signed alternatives and a cap of 125 monitored days. The three temporal forecasts reuse the B spectral checkpoints at 800 QML updates.

| Bank reference | HOLD FPR | HOLD QML | HMM minus reference HEAD days | TAIL days | Diffuse days | Random residual days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STATIC | 5.62% | 6.975 | −20.03 | −20.75 | −22.43 | −19.20 |
| Grouped EWMA | 4.15% | 5.265 | −7.86 | −8.33 | −8.69 | −7.65 |
| TEMP | 4.74% | 4.585 | −2.73 | −3.08 | −2.58 | −2.91 |
| ALIGNED | 4.10% | 4.587 | −3.19 | −5.11 | −3.73 | −4.04 |
| SHUFFLED | 4.39% | 4.596 | −2.71 | −3.85 | −2.85 | −3.08 |
| TRAIN-fitted HMM | 4.05% | 4.193 | | | | |

At nominal 5%, every contrast in the table meets the observed-risk rule and its paired interval lies below zero. Under the same bank, ALIGNED also has higher loss than TEMP and SHUFFLED on each support at comparable observed risk. The HMM result concerns the causal covariance forecast fed to the common selector.

With the HMM forecast fixed, BANK minus FULL gives +12.70, +12.52, +10.45 and +14.50 capped days for HEAD, TAIL, diffuse and random residual at comparable observed risks. HOLD FPR is 4.05% for BANK and 4.44% for FULL. Before aggregation, the 95th percentiles of the HMM CAL pathwise maxima are 1.601 for INFO, 3.502 for FULL and 4.365 for PC1. PC1 supplies the raw bank maximum on 68.8% of its CAL paths. This describes the joint score's scale imbalance on this cohort. The paired intervals condition on the trained fits, calibration and bank.

The batch took 817.87 seconds. Publication verified that each arm's archived CAL bank maximum equals the maximum of its three member maxima. The receipt is `c5941b4f-183b-4c69-a087-b20c4f9a4729`. [Metrics](C3_HMM.csv) · [Paired contrasts](C3_HMM_PAIRED.csv) · [Risk curves](../../figures/jepa_next_23h/C3_HMM_CURVES.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/c3-hmm-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_c3 --fixed-run "$fixed" --with-hmm \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_c3 --with-hmm --publish-run "$run" \
  --output results/jepa_next_23h
```
