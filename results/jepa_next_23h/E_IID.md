# Gaussian and Student-t7 i.i.d. controls

The pilot uses independent days within each trajectory, the same fixed 20-dimensional covariance for both laws, and multivariate Student-t7 innovations scaled by `sqrt(5/7)` before coloring. TRAIN and VALID select normal forecasts. Independent REF draws set the mean-shift geometry. Intensity is a Gaussian reference proxy. The whole 20-dimensional monitor uses 512 CAL, 512 HOLD and 128 paired ALT bases with signed alternatives per law. All temporal arms use the B spectral head and 400 QML updates. ALIGNED and SHUFFLED each add 400 pretext updates. Results use seed 101 and namespace `2026121926` at 125 capped monitored days.

| Arm | Gaussian FPR | Gaussian HOLD QML | Student-t7 FPR | Student-t7 HOLD QML |
| --- | ---: | ---: | ---: | ---: |
| STATIC | 4.30% | 6.85526 | 5.47% | 6.82517 |
| Grouped EWMA | 4.30% | 6.85533 | 5.47% | 6.82517 |
| TEMP | 4.49% | 6.85760 | 4.88% | 6.83495 |
| ALIGNED | 4.49% | 6.85731 | 5.27% | 6.84194 |
| SHUFFLED | 4.49% | 6.85738 | 5.27% | 6.84104 |

False alarms are measured on HOLD at nominal 5%. Differences in HOLD QML are comparisons within each law. VALID selected an identity grouped-EWMA forecast on Student-t7.

ALIGNED minus SHUFFLED point differences in capped loss range from −0.031 to −0.012 days on Gaussian data and from −0.156 to −0.008 days on Student-t7. Against TEMP, all three Gaussian intervals and two Student-t7 intervals include zero. The Student-t7 TAIL contrast favors TEMP by 0.230 capped days (95% interval [0.014, 0.447] for ALIGNED minus TEMP). The Gaussian diffuse contrast favors ALIGNED over STATIC by 0.098 days (interval [−0.161, −0.034] for ALIGNED minus STATIC). These small differences condition on the trained fits and calibration. None of the location contrasts quoted above fails the observed-risk rule. The pilot offers no indication of a material gain attributable to temporal alignment on the i.i.d. controls.

The L4 run took 446.40 seconds. Its receipt is `ec52e81b-9d1e-428c-b400-9d34e182de59`. [Metrics](E_IID.csv) · [Paired contrasts](E_IID_PAIRED.csv) · [Fit times and updates](E_IID_TRAINING.csv)

```bash
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
run=logs/jepa_next_23h/e-iid-example
mkdir -p "$run"
/usr/bin/time -f 'elapsed_seconds=%e' -o "$run/eval.time" \
  .venv/bin/python -m experiments.jepa_cond.next_stress --root "$run/artifacts" --output "$run/tables"
.venv/bin/python -m experiments.jepa_cond.next_stress --publish-run "$run" --output results/jepa_next_23h
```
