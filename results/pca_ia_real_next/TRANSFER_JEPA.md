# Public adapter transfer

**READY_PUBLIC_ADAPTER** · **EXPLORATORY_NOT_CONFIRMATORY**

## HAPT

Use the 2015 UCI release, DOI 10.24432/C54G7M, by Reyes-Ortiz, Anguita, Oneto and Parra, under CC BY 4.0. [UCI source and licence](https://doi.org/10.24432/C54G7M).

```bash
mkdir -p data/raw/hapt
curl -fL 'https://archive.ics.uci.edu/static/public/341/smartphone%2Bbased%2Brecognition%2Bof%2Bhuman%2Bactivities%2Band%2Bpostural%2Btransitions.zip' -o data/raw/hapt/hapt.zip
export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42
.venv/bin/python -m pytest -q tests/test_pca_ia_real_next.py
.venv/bin/python -m experiments.pca_ia_real_next HAPT data/raw/hapt/hapt.zip /tmp/ia-hapt-scores
```

`experiments.pca_ia_recordings.iter_hapt(zip_path, role=None)` yields `Recording`. Pass `record.values` and `record.timestamps` to the representation, and keep `record.intervals`, subject and recording IDs in evaluation metadata. There are six native axes at 50 Hz. The order is accelerometer x/y/z in g and gyroscope x/y/z in rad/s. Timestamps are seconds from the first row of each experiment. Intervals are `(activity_code, start_row, stop_row)`, half-open after converting the source's inclusive upper index. The archive describes indices in samples without declaring a base. The adapter treats the native start index as a zero-based offset, with one-sample uncertainty (20 ms). Unlabeled samples remain in the stream. `feature_segments(record)` yields causal nonoverlapping 200 ms means with availability at the last input sample.

| Role | HAPT subjects |
|---|---|
| FIT | 1, 3, 5, 6, 7, 8, 11, 14, 15 |
| DEV | 16, 17, 19 |
| CAL | 21, 22, 23, 25, 26 |
| HOLD | 27, 28, 29, 30 |
| EVAL | 2, 4, 9, 10, 12, 13, 18, 20, 24 (the original UCI test cohort) |

Fit scaling and PCA/JEPA on FIT. This pilot leaves DEV unused. Use the same input timestamps, output dimension, monitor and FIT/CAL/HOLD roles in a representation contrast. Learn a six-channel input model or declare a fitted projection with its output dimension. Split before window creation and reset on recording boundaries. The aggregate baseline covers 106 CAL and 87 HOLD quiet 10 s blocks. EVAL covers 108 annotated transitions across 19 experiments, with 89 eligible at 5 s. Quiet is a proxy derived from annotated sustained activities. The pilot uses 2 s history/windows, 2/5/10 s onset horizons, 5% nominal episode calibration, and fixed 10 s clock resets. See [PCA_REPORT.md](PCA_REPORT.md) for score definitions and denominators.
