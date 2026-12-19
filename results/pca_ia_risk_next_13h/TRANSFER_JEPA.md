# IA risk and exposure transfer

This campaign inherits the public HAPT, PAMAP2 Protocol and HAI 22.04 adapters at `9eaafdd95cc3788d701523cb360339d9a8f39c6f`. The [pinned transfer guide](../pca_ia_real_next/TRANSFER_JEPA.md) gives source licences, verified source versions, role membership, units and the original `experiments.pca_ia_recordings` imports. Historical results use a fixed clock with within-epoch score burn and quiet calibration conditioned on buffered labels.

Those observations are exploratory transfers across subjects or files. Blocks from a common recording share a trajectory. The original D1 public bridge likewise measures overlapping windows inside a single market history.

## Continuous scores and offline evaluation

Import `score_stream`, `exposure_maxima`, `strict_cutoff`, `policy_alarms` and `evaluate_recording` from `experiments.pca_ia_continuous`. Pass one recording at a time as contiguous `(timestamps, feature_rows)` segments. Timestamps are seconds at the last input sample. Compute representations on shared causal inputs and fix equal output dimensions before CAL. The supplied runner uses FIT whitening and all six HAPT, 19 HAI or 27 PAMAP2 axes.

The fixed clock resets every 50 bins at 5 Hz or 120 rows at 1 Hz. The continuous mode resets at segment breaks and timestamp steps greater than 1.5 feature periods. Both require 20 or 60 feature rows before the first score. The two-window scores use the last 20 or 60 rows. The mixture scans starts within a fixed memory of 50 or 120 rows. The implementation scores batch arrays with a finite lookback.

CAL fits strict thresholds from maxima on the same full, buffered quiet time blocks for both reset modes. A supported score must exceed the order statistic at rank `ceil((n+1)*(1-alpha))`. The cutoff is infinite if the rank is unattainable. Report block occupancy and emitted alarms separately. Both alarm policies use the same cutoff for a clock and statistic. The downcross policy persists across unavailable burn rows within a contiguous run and rearms at a genuine break. The historical inclusive threshold and old matching contract are still available through `experiments.pca_ia_real_next`.

The evaluation matches covered onsets first by earlier onset and the earliest unused alarm within the closed horizon. Spare alarms may match a censored annotation for event precision. All-annotated recall and capped delay charge censored onsets a miss. Coverage requires complete follow-up within one contiguous run, past its first supported row, with at least one supported time in the horizon. The main HAPT target uses the original postural codes. Starts of named sustained intervals after the first sample form a separate target. Unlabelled or uncertain periods enter elapsed exposure and never set thresholds or resets. The timing reference samples the same alarm count within each recording's scored support. Quiet occupancy and unmatched alarms are descriptive proxies.

```bash
MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 \
.venv/bin/python -m experiments.pca_ia_risk_study HAPT data/raw/hapt/hapt.zip /tmp/ia-hapt-risk
```

## Baseline exposure and D1 risk

The PAMAP2 matched comparison uses `experiments.pca_ia_pamap2_coverage`. Full 200 ms bins end at their latest observed sample. A fixed per-site triad is selected by maximum joint finite availability on FIT, with accelerometer, gyroscope and magnetometer in tie order. The three policies use complete 27-axis bins, complete selected nine-axis bins, or selected nine-axis bins with at least 16 of 20 samples per axis. The available-sample means use only observations inside the bin. PCA is refitted separately on FIT and all three models emit nine axes.

The continuous scorer runs independently within each feature policy. Shared support is the intersection of supported timestamps. Shared-support CAL and event matching use that same intersection. The alarm policy evolves along each complete score stream, then emitted alarms are restricted to shared timestamps for that endpoint. Complete recorded exposure is retained as a denominator and censored annotations are charged the full horizon. This comparison shares score availability, with each feature policy retaining its actual causal history.

```bash
MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 \
.venv/bin/python -m experiments.pca_ia_pamap2_coverage data/raw/pamap2/native.zip /tmp/ia-pamap2-policy
```

The baseline aggregate runner takes the already acquired PAMAP2 Protocol archive and the repository's public D1 panel.

```bash
MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 \
.venv/bin/python -m experiments.pca_ia_risk_baseline \
  --pamap2 data/raw/pamap2/native.zip --out /tmp/ia-risk-baseline
```

## Public financial comparison

Use `experiments.pca_ia_financial_risk.portable_draw` and `financial_scorer` with `experiments.pca_ia_matched_transfer.evaluate`. The inputs are physical coordinates centred at the public D1 FIT mean. The public-parameter F1-like source uses a common-volatility GARCH(1,1)-t7 with coefficients 0.05 and 0.93, initialized with 500 burn-in rows and scaled by the D1 FIT geometry. The F2-style source circularly resamples whole vectors from the public D1 FIT split, with expected block length 21 sessions. The generated trajectories are independent conditional on their source parameters or the shared FIT panel. The historical F1 model and historical F2 library use the IA-only inherited fit and retain their separate provenance.

The location comparison uses four original static PCA arms, EWMA FULL and clipped EWMA FULL. The variance recursion starts from the FIT anchor, has a 63-session half-life, shrinks 20% toward the same path's cross-axis mean, floors variance at 0.01 and winsorizes updates at five predicted standard deviations. Clipped EWMA limits normalized scores to 2.5 in magnitude before the scan. The auxiliary hybrid takes the maximum of EWMA FULL and a fixed-FIT tail moment scan on both squared tail axes and their cross product. CAL applies a separate strict threshold to each actual arm including the hybrid.

The default batch uses 400 CAL, 1,000 HOLD and 128 ALT bases per portable source at 375 sessions. Location signs are paired within base. Pre-onset exits are reported and charged the horizon. A separate tail correlation deformation preserves the theoretical marginal tail variances under independent standardized axes. The contiguous D1 check, including the earliest disjoint HOLD interval, evaluates frozen null risk only. The previous historical inclusive and new strict-rank policies are available in the inherited and new invocations, respectively. See [financial source roles](financial_source_roles.csv), [parametric results](financial_public_f1_like_garch_t.csv), [FIT bootstrap results](financial_public_f2_fit_bootstrap.csv) and [D1 null risk](financial_d1_native_risk.csv).

```bash
MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 \
.venv/bin/python -m experiments.pca_ia_financial_risk /tmp/ia-financial-risk
```
