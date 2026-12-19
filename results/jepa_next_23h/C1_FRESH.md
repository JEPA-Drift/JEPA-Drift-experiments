# C1 projection-bank replication on complementary panels

The standard NIGHT fixed STATIC monitor is evaluated on F1 panel 1 and F2 panel 0 with fresh namespace `2026121937`. Each law uses separate TRAIN, REF, CAL, HOLD and ALT paths. F2 donor banks remain separated between TRAIN, VALID, REF and EVAL. Each cell has 2,048 CAL, 2,048 HOLD and 512 paired ALT bases with signed alternatives. Each bank threshold calibrates its maximum over all its members and all monitored days. The two banks, their members, standalone FULL and PC1 keep the original definitions.

| Generator / panel | BANK3 FPR | FULL FPR | BANK3 minus FULL HEAD days | TAIL days | Diffuse days | Random residual days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 / 0, prior pilot | 5.57% | 5.96% | −8.635 | −7.781 | +3.652 | +3.590 |
| F1 / 1, fresh | 5.37% | 4.64% | −8.507 | −9.948 | +3.244 | +1.633 |
| F2 / 1, prior NIGHT | 5.47% | 5.71% | −6.121 | −8.927 | +2.043 | +0.585 |
| F2 / 0, fresh | 4.83% | 5.96% | −4.062 | −5.287 | +3.135 | +2.352 |

These are nominal-5% contrasts at the registered J proxy 0.125. On both fresh panels the attained risks meet the observed-risk rule, and all eight paired intervals exclude zero. The same directions of change hold in the previous [C1 results](C1.md), with the prior F2 random-residual interval including zero. For the weaker TAIL shift at J proxy 0.050, BANK3 improves loss by 1.864 capped days on fresh F1 [−2.974, −0.755] and has an uncertain −0.296-day contrast on fresh F2 [−0.856, 0.264].

Standalone PC1 improves loss against FULL on the factor-direction shift by 39.08 capped days on fresh F1 and 25.99 days on fresh F2. These are factor-direction contrasts at comparable observed risks. The bank's gains depend on support geometry.

The CPU phases took 256.77 seconds on F1 and 244.41 seconds on F2. Receipt `bb3ad305-6ce3-4d71-81dd-1bc541174399`. [Metrics](C1_FRESH/C1.csv) · [Paired contrasts](C1_FRESH/C1_PAIRED.csv) · [Projection sensitivity](C1_FRESH/C1_GEOMETRY.csv) · [Risk curves](../../figures/jepa_next_23h/C1_FRESH/C1_CURVES.pdf)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
out=logs/jepa_next_23h/c1-fresh-example
for cell in F1:1 F2:0; do
  generator=${cell%:*}
  panel=${cell#*:}
  run="$out/$generator"
  mkdir -p "$run"
  /usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
    .venv/bin/python -m experiments.jepa_cond.night_run eval --block N2_CONTROLS \
    --generator "$generator" --panel "$panel" --namespace 2026121937 --device cpu \
    --root "$run/artifacts" --output "$run/tables"
done
.venv/bin/python -m experiments.jepa_cond.next_c1 "$out/F1" "$out/F2" \
  --output results/jepa_next_23h/C1_FRESH --figures figures/jepa_next_23h/C1_FRESH
```
