# P0 frozen-state gate with common full emissions

Each state drives an affine logistic gate between the same two positive definite covariances. The covariances and predictive reference HMM use TRAIN only. Gates use scored TRAIN states for standardization and share QML batches and AdamW settings. Normal VALID selects among 0, 200 and 400 updates. All six states select 400. For each law, a common SPREAD8 monitor uses separate 512-path CAL and HOLD cohorts and 128 ALT bases per support with both signs. The F3 standard fits remain frozen under weak deployment contrast. The detector starts on day 1 and uses the campaign's day-126 onset and 125-day loss cap.

| F3 law | ALIGNED loss minus reference, days | HEAD | TAIL | Diffuse |
| --- | --- | ---: | ---: | ---: |
| Standard | TEMP pre-QML | −0.33 [−1.48, +0.81] | −0.00 [−0.69, +0.68] | −0.21 [−1.08, +0.66] |
| Standard | SHUFFLED pre-QML | −1.31 [−2.20, −0.41] | −0.08 [−0.50, +0.34] | −1.40 [−2.24, −0.56] |
| Standard | MOMENT CROSS pre-QML | +12.52 [+9.84, +15.20] | +7.05 [+4.27, +9.83] | +7.78 [+5.23, +10.32] |
| Standard | Full HMM | +20.92 [+16.40, +25.45] | +9.77 [+6.42, +13.11] | +12.73 [+9.63, +15.83] |
| Weak | TEMP pre-QML | +4.54 [+3.09, +5.99] | +0.95 [+0.13, +1.77] | +3.36 [+1.81, +4.90] |
| Weak | Full HMM | +1.65 [−0.95, +4.25] | −1.23 [−2.69, +0.24] | −1.65 [−4.46, +1.16] |

The table gives paired 95% intervals over independent ALT bases. All displayed contrasts meet the campaign's observed-risk comparability rule. In standard F3, HOLD FPR is 4.69% for ALIGNED, 4.88% for TEMP pre-QML and 5.47% for the full HMM. In weak F3 these values are 4.88%, 6.64% and 4.69%. The weak ALIGNED-minus-TEMP FPR difference is −1.76 percentage points with a paired interval of [−3.23, −0.28]. The weak TEMP loss advantage is descriptive at those achieved risks.

Standard HOLD QML is 6.265 for ALIGNED and 3.544 for the full HMM. Under weak contrast it is 6.880 and 9.818. On standard HEAD, ALIGNED recalls 37.11% at 112.17 capped days and the full HMM recalls 65.23% at 91.25 days. The result supports a localized standard-law advantage over SHUFFLED and no advantage over TEMP in this gate family. It concerns a linear gate on TRAIN-standardized states in one panel and seed. The two-prototype parameterization motivates the gate family [He et al., SC-JEPA, arXiv:2602.04643]. The current-innovation representation and selection comparisons are separate.

The L4 run took 175.38 seconds across both laws, excluding the shared lock. Namespaces 2026121940 and 2026121941. Receipt `78629560-cf54-4753-ba30-f638fcb434e8`. Five focused tests passed. A separate CPU check loaded all six actual providers and tested invariance of their day-t state to changes at t and later.

[Standard metrics](P0_CODEBOOK_STANDARD.csv) · [Standard contrasts](P0_CODEBOOK_STANDARD_PAIRED.csv) · [Weak metrics](P0_CODEBOOK_WEAK.csv) · [Weak contrasts](P0_CODEBOOK_WEAK_PAIRED.csv) · [VALID marks](P0_CODEBOOK_TRAINING.csv) · [Loss figure](../../figures/jepa_next_23h/P0_CODEBOOK_LOSS.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/p0-codebook-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_codebook --fixed-run "$fixed" --device cuda --output "$run"
for profile in standard weak; do
  ln -s ../eval.time "$run/$profile/eval.time"
done
.venv/bin/python -m experiments.jepa_cond.next_codebook --publish-run "$run" \
  --output results/jepa_next_23h --figures figures/jepa_next_23h
```
