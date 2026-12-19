# P2 conditional mean and anchored covariance channels

The odd location channel accumulates signed innovations in the same fixed TRAIN SPREAD8 directions with covariance-dependent information. The even channels use a two-direction scale CUSUM and a bilateral CUSUM over the 190 fixed asset-pair cross-products, centered by the forecast correlation. STATIC uses a frozen TRAIN covariance. The dynamic reference uses the TRAIN-fitted full-emission HMM on past innovations. The hybrid bank uses the HMM location channel and the STATIC scale and cross-product channels. All procedures start before the change and preserve their state through onset. A 256-path normal VALID cohort supplies component Q95 scales. One CAL threshold per three-channel bank uses the maximum across channels and the full trajectory. The saved CAL maxima were checked against the three components for each bank.

| F3 alternative | Hybrid minus STATIC bank | Hybrid minus HMM bank | Hybrid minus HMM location |
| --- | ---: | ---: | ---: |
| HEAD, J .125 | −24.97 [−29.74, −20.20] | −3.35 [−6.06, −0.64] | +5.25 [+3.18, +7.31] |
| TAIL, J .125 | −5.56 [−7.80, −3.33] | −1.79 [−2.96, −0.61] | +5.75 [+4.04, +7.45] |
| Diffuse, J .125 | −16.20 [−19.64, −12.75] | −2.91 [−5.82, −0.00] | +6.38 [+4.52, +8.24] |
| Variance up, 1.50 | −0.62 [−3.17, +1.92] | −22.67 [−26.21, −19.13] | −100.50 [−105.76, −95.24] |
| Variance down, 2/3 | +0.80 [−1.51, +3.10] | −25.84 [−30.15, −21.54] | −104.02 [−107.39, −100.64] |
| Correlation reflection | −0.98 [−2.31, +0.36] | −2.33 [−4.95, +0.29] | −49.76 [−56.63, −42.89] |

Entries are paired capped-day differences and conditional 95% intervals at nominal 5%. Every displayed pair meets the observed-risk rule. Achieved HOLD FPR is 5.47% for the hybrid, 6.45% for the STATIC bank, 4.88% for the HMM bank and 4.10% for HMM location alone. The hybrid-minus-HMM bank risk difference is +0.59 percentage points, with uncertainty in the paired table. The bank retains the conditional location improvement over the STATIC bank and the anchored scale performance while giving up 5.25–6.38 days on translations relative to HMM location alone.

The correlation intervention reflects alternating asset coordinates from day 126 and preserves every asset's squared return. The scale channel can respond because covariance geometry changes the whitened total energy. For a location-only declaration, the correlation change is nuisance. HMM location alarms on 95.31% of those paths over the full exposure and on 75.00% in the detection window. STATIC location alarms on 76.56% and 43.75%, respectively. On the variance increase, full-exposure location alarm rates are 42.19% for HMM and 39.06% for STATIC. On the decrease both are 1.56%. This is measured cross-target sensitivity. HOLD QML is 3.552 for the HMM and 6.973 for STATIC.

F3 panel 0, namespace 2026121946. CAL and HOLD use 512 paths each. ALT uses 128 base pairs for each location shift and 128 single realizations for each covariance shift. J is a Gaussian reference proxy. Variance figures are post/pre ratios in return space. The L4 evaluation took 26.70 seconds excluding shared lock wait. Receipt `87af4c35-b235-490d-bf63-7026de2f501b`. Thirteen focused tests passed.

[Metrics](P2_TARGET_CHANNELS.csv) · [Paired contrasts](P2_TARGET_CHANNELS_PAIRED.csv) · [Loss figure](../../figures/jepa_next_23h/P2_TARGET_CHANNELS_LOSS.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
run=logs/jepa_next_23h/p2-target-channels-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_joint --device cuda --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_joint --publish-run "$run" \
  --output results/jepa_next_23h --figures figures/jepa_next_23h
```
