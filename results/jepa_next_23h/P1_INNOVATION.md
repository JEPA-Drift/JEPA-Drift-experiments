# P1 current-innovation representations

At day t, each frozen encoder sees the same preceding 31 observations in two windows, one ending at the observed innovation and the other ending at its reflection around the TRAIN mean. Half the difference of the encoder outputs is the signed current response. A fixed TRAIN projection whitens eight retained coordinates. All primary comparisons use STATIC, the same sequential scan and the same clock starting on day 32. The raw controls include PCA head and tail, two independently seeded whitened random rank-eight frames, and a PCA projection of the signed mean of the same window. The full raw and ALIGNED representations provide dimension sensitivity. Each complete score has separate CAL and HOLD draws of 512 paths. The five ALT scenarios each use 128 base pairs and the same onset at day 126.

| F3 alternative | ALIGNED minus TEMP | ALIGNED minus SHUFFLED | ALIGNED minus MOMENT CROSS | ALIGNED minus PCA HEAD | ALIGNED minus PCA TAIL |
| --- | ---: | ---: | ---: | ---: | ---: |
| HEAD, .125 | −3.82 [−6.12, −1.53] | +1.86 [+0.19, +3.53] | +0.96 [−1.52, +3.45] | +24.75 [+21.31, +28.19] | −5.47 [−7.63, −3.31] |
| TAIL, .125 | −1.46 [−3.68, +0.76] | +0.04 [−1.18, +1.27] | +0.49 [−1.37, +2.35] | −1.72 [−4.03, +0.59] | +26.08 [+22.76, +29.40] |
| Diffuse, .125 | −0.75 [−2.78, +1.29] | −0.50 [−1.79, +0.80] | +2.12 [−0.49, +4.73] | +8.43 [+4.77, +12.10] | −0.51 [−3.28, +2.26] |
| TAIL, .050 | +1.16 [−1.83, +4.16] | −0.90 [−3.05, +1.25] | −0.64 [−3.10, +1.82] | −0.30 [−2.85, +2.24] | +3.71 [+0.37, +7.06] |
| Random residual, .125 | −2.12 [−4.15, −0.09] | +0.07 [−2.31, +2.45] | +1.07 [−1.43, +3.57] | −4.69 [−7.13, −2.24] | −5.18 [−8.11, −2.26] |

Entries are paired capped-day differences and conditional 95% intervals at nominal 5%. The displayed contrasts meet the observed-risk rule. HOLD FPR is 5.08% for ALIGNED, 6.64% for TEMP, 4.69% for SHUFFLED, 4.10% for MOMENT CROSS, 5.27% for PCA HEAD and 4.10% for PCA TAIL. The ALIGNED-minus-TEMP FPR difference is −1.56 percentage points, with uncertainty in the paired table. Full ALIGNED and window-mean comparisons against ALIGNED rank eight are descriptive at their achieved risks of 2.93% and 7.23%. The comparison fixes HOLD QML at 6.970 because every arm uses the same forecast.

The independent REF proxy estimates half the inner product of two independently averaged signed mean responses in the TRAIN-whitened features. On strong HEAD, it is .039 at onset for ALIGNED rank eight, .018 for TEMP, .047 for SHUFFLED, .121 for PCA HEAD and .124 for raw full. On strong TAIL it is .020 for ALIGNED, .125 for PCA TAIL and .127 for raw full. The supplied table gives the onset and day 157 results for common-direction shifts. The randomized-direction contrast is used for detection only, because a pooled signed mean would mix distinct shift directions.

The rank-eight odd ALIGNED response leads TEMP on HEAD and random residual shifts. SHUFFLED leads it on HEAD, and every MOMENT CROSS interval includes zero. A support-matched linear PCA coordinate set retains more of the strong shift on HEAD and TAIL. This is the fixed representation comparison on one panel. It supplies no forecast or selector attribution.

Namespaces 2026121913 for the frozen inputs and TRAIN transforms and 2026121943 for evaluation. The evaluation took 9.96 seconds, excluding lock wait. Receipt `59859536-fe53-492e-b08e-a1b073f9a33d`. Six focused tests passed. A separate checkpoint smoke test checked all eleven arms, their fitted ranks and the first score day.

[Metrics](P1_INNOVATION.csv) · [Paired contrasts](P1_INNOVATION_PAIRED.csv) · [REF information proxy](P1_INNOVATION_PROXY.csv) · [Loss figure](../../figures/jepa_next_23h/P1_INNOVATION_LOSS.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/p1-innovation-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_innovation --fixed-run "$fixed" --device cuda \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_innovation --publish-run "$run" \
  --output results/jepa_next_23h --figures figures/jepa_next_23h
```
