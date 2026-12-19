# Independent scaling of the guarded PCA bank

The two forecasters are the TRAIN-fitted grouped HMM and a frozen aligned spectral checkpoint from B. Each bank member retains its original scoring rule. A separate null cohort from [C3 HMM](C3_HMM.md) sets the 95th percentile of each member's pathwise maximum, which divides that member's sequential trajectory before the maximum across INFO, FULL and PC1. The raw bank and standalone FULL retain their original definitions. The normalized and raw maxima each receive their own joint threshold.

The normalization cohort uses namespace `2026121931`. Independent CAL, HOLD and ALT draws use namespace `2026121934`, panel 0 and seed 101, with 2,048 CAL, 2,048 HOLD and 512 paired ALT bases with signed alternatives. Capped loss uses 125 monitored days. The three scaling constants are 1.601, 3.502 and 4.365 for the HMM and 1.660, 3.583 and 4.607 for ALIGNED in INFO, FULL and PC1 order.

| Forecast | Contrast | HEAD days | TAIL days | Diffuse days | Random residual days |
| --- | --- | ---: | ---: | ---: | ---: |
| HMM | Scaled bank minus raw bank | −7.123 | −8.729 | −2.052 | −4.419 |
| HMM | Scaled bank minus FULL | +6.843 | +4.172 | +9.301 | +9.875 |
| ALIGNED | Scaled bank minus raw bank | −7.031 | −8.992 | −1.753 | −4.786 |
| ALIGNED | Scaled bank minus FULL | +8.468 | +5.308 | +10.386 | +11.035 |

At nominal 5%, HOLD FPR for the HMM raw bank, scaled bank and FULL is 4.98%, 4.83% and 5.52%. For ALIGNED it is 4.79%, 4.54% and 6.15%. All contrasts in the table meet the observed-risk rule, and every corresponding paired interval excludes zero. The normalization recovers a portion of the raw bank's detection loss. Standalone FULL still leads the normalized bank on every location support with both forecasts. Within the normalized bank the HMM leads ALIGNED on all supports by 2.81–4.50 capped days at comparable observed risk. This is a forecast comparison under the same bank construction.

The L4 run took 279.65 seconds. Publication verified that both stored CAL bank maxima match the maxima of their corresponding raw or scaled members. Receipt `4a93299c-8089-4e41-b04b-142d92a56827`. [Metrics](C3_BANK_Q95.csv) · [Paired contrasts](C3_BANK_Q95_PAIRED.csv) · [Risk curves](../../figures/jepa_next_23h/C3_BANK_Q95_CURVES.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
receipts=logs/jepa_next_23h/receipts
run=logs/jepa_next_23h/bank-q95-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_bank_scale \
  --fixed-run "$receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089" \
  --pilot "$receipts/c5941b4f-183b-4c69-a087-b20c4f9a4729" \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_bank_scale --publish-run "$run" \
  --output results/jepa_next_23h
```
