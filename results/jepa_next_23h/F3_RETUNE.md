# Normal deployment shrinkage after F3 regime changes

The four learned forecasts retain their standard F3 TRAIN fits from [the frozen transfer design](F3_TRANSFER.md). They receive the same additional normal deployment VALID sample of 32 paths with 512 days for each law. The common weight grid is 0, 0.10, 0.25, 0.50 and 1 for the convex blend of TRAIN STATIC and the frozen covariance forecast. Selection minimizes normal QML. The EWMA reference keeps its original standard-law VALID tuning. All evaluation roles use independent draws in namespace `2026121939`, with 2,048 CAL, 2,048 HOLD and 512 paired ALT bases with signed alternatives. Every arm uses SPREAD8 and 125-day capped loss.

| Deployment law | Selected weight for all four candidates | Grouped HMM selected HOLD QML | Full HMM selected HOLD QML | ALIGNED selected HOLD QML | SHUFFLED selected HOLD QML |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast | 0.50 | 6.083 | 5.916 | 6.407 | 6.409 |
| Weak | 0.25 | 6.771 | 6.735 | 6.870 | 6.866 |

| Law | Capped-loss contrast | HEAD days | TAIL days | Diffuse days |
| --- | --- | ---: | ---: | ---: |
| Fast | Tuned full HMM minus frozen full HMM | −2.911 | −1.108 | −1.761 |
| Weak | Tuned full HMM minus frozen full HMM | −2.651 | −1.229 | −1.293 |
| Fast | Tuned full HMM minus tuned ALIGNED | −2.940 | −0.125 | −1.484 |
| Weak | Tuned full HMM minus tuned ALIGNED | −2.750 | +0.344 | −0.698 |
| Fast | Tuned full HMM minus grouped EWMA | −5.775 | −2.114 | −2.590 |
| Weak | Tuned full HMM minus grouped EWMA | −0.664 | −0.093 | −0.156 |

At nominal 5%, the paired risks are comparable. All six tuned-minus-frozen loss intervals for the full HMM favor tuning. Its intervals against tuned ALIGNED favor the HMM on HEAD and diffuse in both laws and include zero on TAIL. Against grouped EWMA, the fast-law intervals favor the tuned HMM and the weak-law intervals include zero. Tuned ALIGNED improves on its own frozen HEAD loss in both laws and worsens its weak-law TAIL loss by 2.334 days [1.335, 3.333]. The normal deployment sample enables a weight choice, while the paired results show where that QML choice transfers to detection.

The L4 phases took 401.24 and 400.74 seconds. Receipt `5417f49c-ba8f-4f60-83ac-d0ca3b6be090`. [Fast metrics](F3_TRANSFER_FAST_RETUNE.csv) · [Fast contrasts](F3_TRANSFER_FAST_RETUNE_PAIRED.csv) · [Fast diagnostics](F3_TRANSFER_FAST_RETUNE_DIAGNOSTICS.csv) · [Weak metrics](F3_TRANSFER_WEAK_RETUNE.csv) · [Weak contrasts](F3_TRANSFER_WEAK_RETUNE_PAIRED.csv) · [Weak diagnostics](F3_TRANSFER_WEAK_RETUNE_DIAGNOSTICS.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
for profile in fast weak; do
  run="logs/jepa_next_23h/f3-retune-example/$profile"
  mkdir -p "$run"
  /usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
    .venv/bin/python -m experiments.jepa_cond.next_transfer --profile "$profile" --retune \
    --fixed-run "$fixed" --root "$run/artifacts" --output "$run/tables"
  .venv/bin/python -m experiments.jepa_cond.next_transfer --profile "$profile" --retune \
    --publish-run "$run" --output results/jepa_next_23h
done
```
