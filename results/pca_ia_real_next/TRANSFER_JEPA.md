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

Fit scaling and PCA/JEPA on FIT. This pilot leaves DEV unused. Use the same input timestamps, output dimension, monitor and FIT/CAL/HOLD roles in a representation contrast. Learn a six-channel input model or declare a fitted projection with its output dimension. Split before window creation and reset on recording boundaries. The aggregate baseline covers 106 CAL and 87 HOLD quiet 10 s blocks. EVAL covers 108 annotated transitions across 19 experiments, with 89 eligible at 2 s and 108 at 5 s. Quiet is a proxy derived from annotated sustained activities. The pilot uses 2 s history/windows, 2/5/10 s onset horizons, 5% nominal episode calibration, and fixed 10 s clock resets. See [PCA_REPORT.md](PCA_REPORT.md) for score definitions and denominators.

## PAMAP2

The 2012 UCI release, DOI 10.24432/C5NW2H, by Attila Reiss, uses CC BY 4.0. [UCI source and licence](https://doi.org/10.24432/C5NW2H).

```bash
mkdir -p data/raw/pamap2
curl -fL 'https://archive.ics.uci.edu/static/public/231/pamap2%2Bphysical%2Bactivity%2Bmonitoring.zip' -o data/raw/pamap2/uci.zip
unzip -p data/raw/pamap2/uci.zip PAMAP2_Dataset.zip > data/raw/pamap2/native.zip
.venv/bin/python -m experiments.pca_ia_real_next PAMAP2 data/raw/pamap2/native.zip /tmp/ia-pamap2-scores
```

`iter_pamap2(zip_path, role=None)` reads native Protocol sessions. FIT 101–102, DEV 103, CAL 104–105, HOLD 106–107, EVAL 108–109. The 27 channels are, in hand/chest/ankle order, triaxial ±16 g-range acceleration (m/s²), angular velocity (rad/s), and magnetic field (µT). Source time is in seconds, nominally 100 Hz. The raw loader preserves explicit NaN and activity zero. The 5 Hz monitor requires finite bins across all 27 axes and breaks continuity at either an invalid bin or a timestamp gap, resulting in sparse EVAL coverage. The event is the start of a named activity following a different label, including label zero. Protocol activities are scheduled.

## HAI 22.04

The Affiliated Institute of ETRI releases HAI under CC BY 4.0. Use the pinned source below and the 22.04 ten-file cohort. [Official release and licence](https://github.com/icsdataset/hai/tree/2a814cebc9a66b06c9e5cd545e2d72e65d383737).

```bash
mkdir -p data/raw/hai-22.04
hai_sha=2a814cebc9a66b06c9e5cd545e2d72e65d383737
for part in train1 train2 train3 train4 train5 train6 test1 test2 test3 test4; do
  curl -fL "https://media.githubusercontent.com/media/icsdataset/hai/$hai_sha/hai-22.04/$part.csv" \
    -o "data/raw/hai-22.04/$part.csv" || break
done
.venv/bin/python -m experiments.pca_ia_real_next HAI data/raw/hai-22.04 /tmp/ia-hai-scores
```

`iter_hai(directory, role=None)` yields 19 process readouts at the source's 1 Hz cadence. Channel headers in `HAI_CHANNELS` select measurement families for flow, level, pressure, temperature and vibration. Values retain publisher units with FIT standardization. The separate `Attack` binary annotation supplies onset labels for offline evaluation. FIT is train1–2, DEV train3, CAL train4, HOLD train5–6, EVAL test1–4. Files are disjoint and keep source chronology internally. The release's test files interleave with or precede the normal files, so the role split gives retrospective transfer between files. HOLD estimates quiet risk on two runs of a common testbed. The monitor uses a 30 s history/window, 120 s clock epochs and 30/60/120 s onset horizons. Controlled hardware-in-loop events support an offline anomaly evaluation.

## Financial common paths

```bash
.venv/bin/python -m pytest -q tests/test_pca_ia_matched_transfer.py
.venv/bin/python -m experiments.pca_ia_matched_transfer /tmp/ia-public-d1.csv --public-d1 data/derived/d1_etf4
```

`experiments.pca_ia_matched_transfer.evaluate(source, draw, score, basis, variance, n_cal, n_hold, n_alt)` accepts one centred input array `(base, time, channels)` per draw. `score(paths)` returns a mapping of arm names to `(base, time)` causal statistics. Inputs are in common physical coordinates, with identical chronological samples and selected base paths across arms. Feed the representation output into the same declared causal statistic at matched dimension to isolate representation. The interface freezes thresholds on CAL trajectory maxima, then measures HOLD risk and processes ALT. It passes no onset or scenario metadata to the scorer. Dependency/state inside a scorer must be reset per trajectory and any fit kept outside CAL/HOLD/ALT. Re-running the score function on altered future samples is the causal prefix smoke check for new arms.

The 375-day epoch preserves the F clock: first crossing at `>= threshold`, event injection from day 126, post-onset horizons 60/125/250 days, early crossings charged the horizon loss, onset day loss 0, and a miss charged H. The legacy 95th percentile with the higher order-statistic convention is nominal calibration. Positive and negative translations share the same ALT base and risk threshold. Losses are averaged over signs within a base before paired comparisons. HEAD, TAIL and DIFFUSE use fixed FIT PCA axes with J 0.002, 0.008, 0.02, 0.05, and 0.125. J is a Gaussian location proxy. The 1.5× global variance nuisance and 1.5× TAIL variance target are separate cases. The public four-axis panel uses the first two axes for HEAD and the last two for TAIL.

The portable D1 invocation uses complete FIT rows in 2008–2012. It samples 375-day contiguous backgrounds inside disjoint CAL [2013, 2016), HOLD [2016, 2018), and ALT [2018, 2020) groups after a 65-session embargo at each boundary. In each role the chosen paths overlap and share one market history, so results are conditional on that history. D1 HOLD risk ranges from 0/48 to 48/48, with INFO 40/48. Interpret ALT outcomes descriptively at those risks. No fitted model or path dump is part of the transfer.

IA-only F1/F2 runs read the previous IA aggregate export's local `F/src/fsim.py` via `--legacy-f`. This uses the F implementations for generation, FIT whitening, INFO/PREFIX/FULL/FIXED and the historical float32 calibration-score storage. The inherited pre-2013 FIT universe consists of survivors, followed by a 65-session embargo and an authorized pre-2020 check. This universe supplies a controlled background, with no investability inference. The bridge pilot uses 48 CAL, 48 HOLD, and 8 independent ALT bases per generator. The historical 2,400 HOLD benchmark remains the risk anchor. The small pilot exercises the API and matching contracts.
