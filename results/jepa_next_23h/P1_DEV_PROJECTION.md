# P1 supervised projection with a matched linear prior

The four frozen encoders use the same odd current response and rank-eight scanner as the normal-only P1 pilot. Each receives the same 512 paired DEV perturbations in an independent synthetic TRAIN stream. The known DEV target is the injected direction in standardized coordinates. The ridge fit reconstructs this target from the signed response after full TRAIN feature whitening. The readout retains the eight leading left singular vectors of that fit. The analytic reference is the leading eight directions of the same DEV drift second moment, with TRAIN whitening in that fixed subspace. The fitted projections are frozen before new CAL, HOLD and ALT paths. Inference uses only observed windows.

| F3 alternative | ALIGNED DEV minus normal ALIGNED | ALIGNED DEV minus linear DEV prior | ALIGNED DEV minus raw FULL |
| --- | ---: | ---: | ---: |
| HEAD, .125 | −4.49 [−6.68, −2.29] | +1.50 [−1.73, +4.72] | +10.45 [+7.59, +13.32] |
| TAIL, .125 | −1.26 [−3.67, +1.14] | +14.73 [+11.95, +17.51] | +15.35 [+12.38, +18.33] |
| Diffuse, .125 | −1.30 [−2.94, +0.33] | +2.57 [+0.34, +4.80] | +13.86 [+11.32, +16.40] |
| TAIL, .050 | −0.91 [−2.54, +0.72] | +5.11 [+2.51, +7.71] | +2.86 [+0.61, +5.11] |
| Random residual, .125 | −1.88 [−4.17, +0.42] | −1.93 [−4.98, +1.12] | +6.07 [+3.36, +8.77] |

Paired 95% intervals are in capped days at nominal 5%. All displayed contrasts meet the observed-risk rule. HOLD FPR is 4.69% for ALIGNED DEV, 5.47% for normal ALIGNED, 4.30% for the linear prior and 3.71% for raw FULL. Within the supervised encoders, ALIGNED improves strong TAIL against TEMP by 1.67 days [0.35, 2.99] and HEAD against SHUFFLED by 2.83 days [1.22, 4.43]. The latter pair has HOLD FPR 4.69% and 6.64%. All five ALIGNED-minus-MOMENT CROSS intervals include zero.

The supervised readout improves ALIGNED on HEAD in this cohort. Its onset J proxy increases from .038 to .047 on HEAD, matching the linear prior to three decimals. On strong TAIL the supervised ALIGNED proxy is .015, against .073 for the linear prior and .125 for PCA tail. The linear prior leads ALIGNED on three alternatives and raw FULL leads it on all five. Supervision is part of every DEV-labelled fit. The comparison addresses a linear task-directed projection in one synthetic panel.

DEV is 2026121944. The fully separate evaluation namespace is 2026121945. Each detector uses 512 CAL paths, 512 HOLD paths and 128 ALT bases per scenario, averaging the two signs within each base. The L4 evaluation took 9.56 seconds excluding lock wait. Receipt `e9a90f00-84c6-43b7-85ec-0b5b687d1988`.

[Metrics](P1_DEV_PROJECTION.csv) · [Paired contrasts](P1_DEV_PROJECTION_PAIRED.csv) · [REF information proxy](P1_DEV_PROJECTION_PROXY.csv) · [Loss figure](../../figures/jepa_next_23h/P1_DEV_PROJECTION_LOSS.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
fixed=logs/jepa_next_23h/receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089
run=logs/jepa_next_23h/p1-dev-projection-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_dev_projection --fixed-run "$fixed" --device cuda \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_dev_projection --publish-run "$run" \
  --output results/jepa_next_23h --figures figures/jepa_next_23h
```
