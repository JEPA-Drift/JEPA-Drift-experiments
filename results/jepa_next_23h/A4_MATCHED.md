# F3 HMM and frozen temporal forecasts on the same NIGHT-size paths

F3 panel 0 uses TRAIN/VALID namespace `2026121913` and fresh evaluation namespace `2026121925` with seed 101. Each arm uses the same SPREAD8 monitor, 2,048 CAL paths, 2,048 HOLD paths and 512 paired ALT bases with signed alternatives. The loss is capped at 125 monitored days. The three temporal arms reuse the fixed 800-QML-update spectral checkpoints from [B](B.md). The learned HMM fits grouped states on TRAIN with the design in [A4](A4.md).

| Arm | HOLD FPR at nominal 5% | HOLD QML | Learned HMM minus arm, HEAD days | TAIL days | Diffuse days |
| --- | ---: | ---: | ---: | ---: | ---: |
| STATIC | 4.54% | 6.979 | −27.81 | −7.60 | −16.34 |
| Grouped EWMA | 4.59% | 5.263 | −11.28 | −3.05 | −7.17 |
| Learned HMM | 4.79% | 4.198 | | | |
| TEMP | 4.64% | 4.599 | −4.54 | −1.85 | −3.37 |
| ALIGNED | 4.59% | 4.600 | −3.26 | −2.31 | −2.98 |
| SHUFFLED | 4.54% | 4.609 | −4.52 | −2.53 | −3.61 |
| Known filter (privileged) | 5.18% | 3.541 | +6.02 | +4.22 | +5.28 |

All location contrasts in the table meet the observed-risk rule at nominal 5%. The paired 95% intervals for HMM minus ALIGNED are [−4.08, −2.45] HEAD, [−3.25, −1.38] TAIL and [−3.92, −2.05] diffuse. The HMM also leads TEMP and SHUFFLED on all three supports, with every corresponding paired interval below zero. Intervals condition on the trained fits, calibration and bank. This is one exploratory panel, training seed and regime generator.

The HMM fit took 0.325 s on CPU and the complete evaluation on L4 took 244.65 s. The receipt is `1fc2e23c-b326-4df1-be2b-2df73f2e276c`. [Deployable results](A4_MATCHED.csv) · [Privileged diagnostics](A4_MATCHED_DIAGNOSTICS.csv) · [Paired contrasts](A4_MATCHED_PAIRED.csv) · [TRAIN fits](A4_MATCHED_FIT.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/a4-matched-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_a4 --panel 0 --fixed-run "$fixed" \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_a4 --publish-run "$run" \
  --matched-publication --output results/jepa_next_23h
```
