# P1 fixed versus predictable PCA selection

The STATIC forecaster and TRAIN PCA whitening are common. The fixed rule keeps eight spread residual axes throughout. The predictable rule keeps the eight largest absolute preceding 16-day innovation sums in the same PC2–PC20 frame. Ties follow a fixed ordering, starting with the spread set. Coordinates retain their identities. An inactive day adds neither an observation nor a sum to that coordinate of the segment scan. Each three-channel bank uses its selected-residual score plus the identical FULL and PC1 guards. A separate 256-path normal VALID cohort supplies the marginal Q95 scales. One CAL threshold per complete bank uses its joint maximum over channels and days. The two bank maxima were checked against their saved CAL components.

| F3 alternative | Adaptive minus fixed | Adaptive bank minus fixed bank | Adaptive bank minus FULL |
| --- | ---: | ---: | ---: |
| HEAD, .125 | −0.27 [−2.66, +2.11] | +0.39 [−0.63, +1.41] | +10.15 [+7.71, +12.59] |
| TAIL, .125 | −6.11 [−8.64, −3.58] | −2.08 [−3.32, −0.84] | +8.75 [+6.93, +10.58] |
| Diffuse, .125 | +3.77 [+1.45, +6.09] | +1.16 [+0.17, +2.15] | +10.26 [+8.45, +12.07] |
| TAIL, .050 | +0.45 [−1.02, +1.91] | +1.81 [−0.31, +3.94] | +4.93 [+2.50, +7.35] |
| Random residual, .125 | +4.66 [+2.12, +7.21] | +2.34 [+0.87, +3.81] | +11.16 [+9.17, +13.16] |

These are paired capped-day differences and conditional 95% intervals at nominal 5%. The complete HOLD FPR is 3.32% for adaptive and 4.69% for fixed selection alone. With the guards it is 5.47% for adaptive and 4.88% for fixed, with a paired difference of +0.59 percentage points [−0.99, +2.17]. FULL has 3.71% achieved FPR. All displayed contrasts meet the observed-risk rule, and the intervals quantify the remaining uncertainty.

The selection change helps the strong TAIL shift and costs delay on diffuse and random residual shifts. FULL leads both three-channel banks on all five alternatives. On the first 64 paired TAIL bases, the residual member supplies the first bank alarm on 33 of 128 signed paths with adaptive selection and on 7 with fixed selection. The diagnostic records all first-alarm winners, including early and late first alarms, and the frequencies of each selected axis over the detection window. This block isolates selection under identical PCA coordinates and measures one exploratory panel.

Namespace 2026121942. CAL and HOLD use 512 paths each. ALT uses 128 base pairs per support, and .125 and .050 refer to the Gaussian reference J proxy. The L4 evaluation took 102.27 seconds excluding shared lock wait. Receipt `cb9e80bb-e8b3-409d-bf1b-44939dfbe1e7`. Four focused selector tests passed.

[Metrics](P1_SELECTOR.csv) · [Paired contrasts](P1_SELECTOR_PAIRED.csv) · [Selection and bank diagnostics](P1_SELECTOR_DIAGNOSTICS.csv) · [Loss figure](../../figures/jepa_next_23h/P1_SELECTOR_LOSS.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
run=logs/jepa_next_23h/p1-selector-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_selector --device cuda --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_selector --publish-run "$run" \
  --output results/jepa_next_23h --figures figures/jepa_next_23h
```
