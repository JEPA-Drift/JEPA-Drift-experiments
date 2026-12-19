# Equal-clock training with normal VALID checkpoint selection

The comparison reuses the saved ALIGNED and TEMP_CLOCK runs from [B](B.md) and [E3](E3.md). Each arm retains its full measured training cost and is scored at both the endpoint and the recorded minimum VALID QML checkpoint. The original training and VALID data remain fixed. Fresh evaluation draws use namespace `2026121932`, with 2,048 CAL, 2,048 HOLD and 512 ALT bases with signed alternatives per generator. F1 and F2 use panel 1 and seed 102. F3 uses panel 0 and seed 101. The monitor is SPREAD8 with a 125-day loss cap.

| Generator | ALIGNED seconds | TEMP_CLOCK seconds | ALIGNED selected / final QML steps | TEMP_CLOCK selected / final QML steps | ALIGNED selected HOLD QML | TEMP_CLOCK selected HOLD QML | Grouped EWMA HOLD QML |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 | 10.448 | 10.441 | 100 / 800 | 400 / 1,859 | 6.62561 | 6.62065 | 6.54823 |
| F2 | 10.603 | 10.593 | 200 / 800 | 200 / 1,911 | 6.11636 | 6.12679 | 6.06655 |
| F3 | 10.611 | 10.597 | 800 / 800 | 1,600 / 1,887 | 4.58855 | 4.54716 | 5.25093 |

| Generator | Checkpoint rule | ALIGNED minus TEMP_CLOCK HEAD days | TAIL days | Diffuse days |
| --- | --- | ---: | ---: | ---: |
| F1 | Endpoint | −0.441 | −0.854 | +0.016 |
| F1 | Minimum VALID QML | +0.111 | +0.397 | +0.142 |
| F2 | Endpoint | −0.038 | −0.354 | −0.200 |
| F2 | Minimum VALID QML | +0.262 | −0.088 | −0.047 |
| F3 | Endpoint | −4.861 | +2.971 | −1.070 |
| F3 | Minimum VALID QML | −3.467 | +1.429 | −0.385 |

At nominal 5%, all contrasts in the table meet the observed-risk rule. After VALID selection, none of the six F1/F2 paired intervals favors ALIGNED. F2 HEAD favors TEMP_CLOCK by 0.262 days [0.019, 0.505] for ALIGNED minus TEMP_CLOCK. The other five intervals include zero. On F3, the selected-checkpoint intervals are [−4.125, −2.808] on HEAD, [0.951, 1.907] on TAIL and [−1.139, 0.369] on diffuse. HOLD FPR for the selected ALIGNED and TEMP_CLOCK checkpoints is 4.74% and 4.59% on F1, 4.83% and 5.18% on F2, and 5.96% and 5.81% on F3. The checkpoint rule changes the relative results on the same fresh paths at the same nominal false-alarm level.

The minimum VALID QML rule lowers TEMP_CLOCK HOLD QML relative to its endpoint on all three laws. On F3 its detection loss improves on HEAD and diffuse and increases on TAIL, with paired intervals excluding zero. Fits and calibration banks are treated as fixed in the paired intervals. The endpoint and VALID selections for ALIGNED on F3 identify the same checkpoint and reuse the same scores.

The L4 evaluation took 579.85 seconds. Its receipt is `b59eb5b8-1ac8-4a6e-a82e-80da95b4304d`. [Metrics](B_CLOCK_VALID.csv) · [Paired contrasts](B_CLOCK_VALID_PAIRED.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
receipts=logs/jepa_next_23h/receipts
run=logs/jepa_next_23h/clock-valid-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_clock \
  --fresh-run "$receipts/983fcd24-2fe5-454d-acb0-7579d31faaa6" \
  --f3-fixed "$receipts/0c0d6865-0314-4594-8fa1-fe4d90abf089" \
  --f3-scored "$receipts/8b85da5f-28a5-4415-a12e-843ac7898bc4" \
  --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_clock --publish-run "$run" \
  --output results/jepa_next_23h
```
