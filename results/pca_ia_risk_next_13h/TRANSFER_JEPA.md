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

The baseline aggregate runner takes the already acquired PAMAP2 Protocol archive and the repository's public D1 panel.

```bash
MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 \
.venv/bin/python -m experiments.pca_ia_risk_baseline \
  --pamap2 data/raw/pamap2/native.zip --out /tmp/ia-risk-baseline
```
