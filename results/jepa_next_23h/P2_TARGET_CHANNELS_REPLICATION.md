# P2 second-panel replication

The F3 panel-1 pilot holds the three bank definitions, stable location axes, scale ratios, asset-pair score, and calibration procedure fixed from [the first panel](P2_TARGET_CHANNELS.md). TRAIN, normal VALID and all evaluation paths are fresh for panel 1. The 256-path normalization cohort remains separate from CAL and HOLD. The saved CAL maxima equal the maximum over the three normalized channels in all banks.

| F3 alternative | Hybrid minus STATIC bank | Hybrid minus HMM bank | Hybrid minus HMM location |
| --- | ---: | ---: | ---: |
| HEAD, J .125 | −31.462 [−34.057, −28.867] | −1.526 [−2.137, −0.915] | +6.054 [+5.230, +6.877] |
| TAIL, J .125 | −21.372 [−23.596, −19.148] | −0.735 [−1.465, −0.006] | +5.824 [+5.019, +6.630] |
| Diffuse, J .125 | −22.890 [−24.418, −21.362] | −1.011 [−1.908, −0.113] | +7.321 [+6.283, +8.360] |
| Variance up, 1.50 | +0.199 [+0.119, +0.280] | −19.135 [−20.667, −17.602] | −101.555 [−103.740, −99.370] |
| Variance down, 2/3 | +0.594 [−0.199, +1.386] | −21.334 [−22.845, −19.823] | −105.854 [−107.023, −104.684] |
| Correlation reflection | −0.225 [−0.484, +0.035] | −1.787 [−3.339, −0.235] | −41.221 [−44.525, −37.917] |

These are paired capped-day differences and conditional 95% intervals at nominal 5%. All displayed pairs meet the observed-risk rule. HOLD FPR is 4.49% for the hybrid, 4.93% for the STATIC bank, 3.91% for the HMM bank and 4.93% for HMM location alone. Hybrid minus HMM bank is +0.59 percentage points [−0.31, +1.48]. HOLD QML is 3.446 for the HMM and 6.867 for STATIC.

Across both panels the hybrid leads the STATIC bank on each translation and the all-HMM bank on both scale changes. In panel 1 the hybrid gives up 0.20 days on the variance increase against the STATIC bank. Relative to HMM location alone, the hybrid pays 5.82–7.32 days on the three translations while covering the declared covariance targets.

For a location-only declaration, the correlation reflection is nuisance. HMM location alone alarms on 96.48% of those paths over the full exposure and on 82.42% in the detection window. STATIC location alone alarms on 87.50% and 58.79%, respectively. For variance increase the full-exposure location alarm rates are 40.82% and 33.01%. For variance decrease they are 1.37% and 1.56%. The reflected coordinates keep their marginal squares by construction. The two panels supply exploratory evidence within the same F3 family.

Namespace 2026121947, panel 1. CAL and HOLD use 2,048 paths each. ALT uses 512 independent bases per scenario with paired signs for translations and one path per covariance base. The L4 evaluation took 85.78 seconds excluding shared lock wait. Receipt `8ef0a737-7ae2-43fb-8faa-d0df00567985`.

[Metrics](P2_TARGET_CHANNELS_REPLICATION.csv) · [Paired contrasts](P2_TARGET_CHANNELS_REPLICATION_PAIRED.csv) · [Loss figure](../../figures/jepa_next_23h/P2_TARGET_CHANNELS_REPLICATION_LOSS.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
run=logs/jepa_next_23h/p2-target-channels-replication-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_joint --replication --device cuda \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_joint --replication --publish-run "$run" \
  --output results/jepa_next_23h --figures figures/jepa_next_23h
```
