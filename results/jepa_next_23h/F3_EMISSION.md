# Full Gaussian emissions with fixed HMM transitions

The grouped HMM is fitted once per F3 law on TRAIN namespace `2026121930`. One emission update uses its smoothed TRAIN state responsibilities to estimate two complete zero-mean covariance matrices. Each weighted scatter receives the TRAIN STATIC covariance with a prior weight of 20 observations. The initial probabilities and transitions stay fixed. Evaluation filters from past innovations with the updated Gaussian emissions. Both models use a STATIC forecast for the first 32 observations.

The shared-axis and 30-degree rotated laws use panel 1, seed 102 and fresh evaluation namespace `2026121933`. Each law has 2,048 CAL, 2,048 HOLD and 512 paired ALT bases with signed alternatives. All arms use SPREAD8 with 125-day capped loss. The privileged filter uses the simulator's parameters with only observed past innovations.

| Forecast | Shared HOLD QML | Rotated HOLD QML | Shared HOLD FPR | Rotated HOLD FPR |
| --- | ---: | ---: | ---: | ---: |
| STATIC | 6.7031 | 6.2122 | 4.30% | 5.03% |
| Grouped EWMA | 4.8915 | 4.4491 | 5.76% | 5.42% |
| Grouped HMM | 3.7615 | 3.3557 | 5.08% | 5.13% |
| Full-emission HMM | 3.2635 | 3.0639 | 5.42% | 6.30% |
| Known filter (privileged) | 3.2582 | 3.0587 | 5.62% | 6.35% |

| F3 law | Capped-loss contrast | HEAD days | TAIL days | Diffuse days |
| --- | --- | ---: | ---: | ---: |
| Shared | Full minus grouped HMM | −4.965 | −5.071 | −6.836 |
| Rotated | Full minus grouped HMM | −4.095 | −2.487 | −2.617 |
| Shared | Known minus full HMM | −1.375 | −0.079 | −1.019 |
| Rotated | Known minus full HMM | −1.826 | −0.809 | −1.384 |

At nominal 5%, all contrasts meet the observed-risk rule. Full minus grouped has paired intervals below zero on every support. The known filter still leads on five supports, with the shared-axis TAIL interval including zero. HOLD QML differences between the full-emission HMM and known filter are 0.00521 and 0.00523 on the shared and rotated laws. The results implicate the grouped emission covariance restriction in this generator. Absolute QML comparisons are within each law.

The full emission update adds 0.061–0.063 seconds after about 0.292 seconds of grouped fitting per law. The two L4 phases took 169.41 and 169.92 seconds. Receipt `b5dab8c2-d0e2-47bb-88bf-7835d41fbd02`. [Shared metrics](F3_EMISSION_SHARED.csv) · [Shared contrasts](F3_EMISSION_SHARED_PAIRED.csv) · [Shared diagnostics](F3_EMISSION_SHARED_DIAGNOSTICS.csv) · [Rotated metrics](F3_EMISSION_ROTATED.csv) · [Rotated contrasts](F3_EMISSION_ROTATED_PAIRED.csv) · [Rotated diagnostics](F3_EMISSION_ROTATED_DIAGNOSTICS.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
for axes in shared rotated; do
  run="logs/jepa_next_23h/f3-emissions-example/$axes"
  mkdir -p "$run"
  /usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
    .venv/bin/python -m experiments.jepa_cond.next_emissions --axes "$axes" \
    --root "$run/artifacts" --output "$run/tables"
  .venv/bin/python -m experiments.jepa_cond.next_emissions --axes "$axes" \
    --publish-run "$run" --output results/jepa_next_23h
done
```
