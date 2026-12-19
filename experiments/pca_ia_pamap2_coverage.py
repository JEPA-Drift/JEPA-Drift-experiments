import argparse
from functools import reduce
from itertools import groupby
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    CLOCKS, DOWNCROSS_REARMED, ScoredStream, evaluate_recording, exposure_maxima,
    policy_alarms, score_stream, strict_cutoff, summarize,
)
from experiments.pca_ia_real_next import _onsets, fit_pca
from experiments.pca_ia_recordings import PAMAP2_CHANNELS, iter_pamap2
from experiments.pca_ia_risk_study import _quiet, _quiet_blocks
from jepadrift.pipelines import save_fair_csv

POLICIES = ("COMPLETE_27", "FIT_SUBSET_COMPLETE", "FIT_SUBSET_AVAILABLE_80")
STATISTICS = ("TWO_WINDOW_MEAN", "MIXTURE")
SUPPORTS = ("FULL_SUPPORT", "COMMON_SUPPORT")
TRIADS = np.arange(27).reshape(3, 3, 3)


def bin_samples(timestamps, values, rate_hz=100, hz=5):
    """Yield full native-aligned bins, ending at their last sample, separately after each gap."""
    t, x = np.asarray(timestamps, dtype=float), np.asarray(values, dtype=float)
    if (t.ndim != 1 or x.shape != (len(t), 27) or not np.isfinite(t).all()
            or (np.diff(t) <= 0).any() or np.isinf(x).any() or rate_hz < hz or hz < 1 or rate_hz % hz):
        raise ValueError("need a strictly increasing PAMAP2 clock and 27 axes, with NaN for missing rows")
    step = rate_hz // hz
    bounds = np.r_[0, np.flatnonzero(np.diff(t) > 1.5 / rate_hz) + 1, len(t)]
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        stop = lo + ((hi - lo) // step) * step
        if stop > lo:
            yield t[lo + step - 1:stop:step], x[lo:stop].reshape(-1, step, 27)


def feature_bins(bins, indices, min_fraction):
    """Return causal within-bin means, finite sample counts and a jointly valid bin mask."""
    indices = np.asarray(indices)
    if (bins.ndim != 3 or bins.shape[2] != 27 or bins.shape[1] == 0
            or indices.ndim != 1 or not len(indices) or not np.issubdtype(indices.dtype, np.integer)
            or (indices < 0).any() or (indices >= 27).any() or not 0 < min_fraction <= 1):
        raise ValueError("invalid PAMAP2 bins, axes or coverage floor")
    rows = bins[:, :, indices]
    finite = np.isfinite(rows)
    counts = finite.sum(axis=1)
    valid = (counts >= np.ceil(min_fraction * bins.shape[1])).all(axis=1)
    means = np.where(finite, rows, 0).sum(axis=1) / np.maximum(counts, 1)
    means[~valid] = np.nan
    return means, counts, valid


def _features(raw_bins, indices, floor):
    segments, missing_runs = [], []
    for t, bins in raw_bins:
        means, _, valid = feature_bins(bins, indices, floor)
        rows = np.flatnonzero(valid)
        cuts = np.flatnonzero(np.diff(rows) > 1) + 1
        segments.extend((t[part], means[part]) for part in np.split(rows, cuts) if len(part))
        missing_runs.extend(sum(1 for _ in group) for missing, group in groupby(~valid) if missing)
    return segments, missing_runs


def _fit_channels(archive):
    counts = np.zeros((3, 3), dtype=int)
    total = 0
    for record in iter_pamap2(archive, "FIT"):
        counts += np.isfinite(record.values[:, TRIADS]).all(axis=-1).sum(axis=0)
        total += len(record.values)
    selected = counts.argmax(axis=1)
    choice = TRIADS[np.arange(3), selected].reshape(-1)
    rows = [dict(site=site, sensor=sensor, channels=" ".join(PAMAP2_CHANNELS[i] for i in TRIADS[a, b]),
                 fit_finite_samples=int(counts[a, b]), fit_samples=total, selected=bool(selected[a] == b))
            for a, site in enumerate(("hand", "chest", "ankle"))
            for b, sensor in enumerate(("acc", "gyro", "mag"))]
    return choice, rows


def common_support(streams, period):
    """Restrict observations to shared scored timestamps and use identical coverage runs."""
    times = reduce(np.intersect1d, (s.times[s.supported] for s in streams.values()))
    starts = np.r_[0, np.flatnonzero(np.diff(times) > 1.5 * period) + 1, len(times)]
    lengths = np.diff(starts)
    runs = np.repeat(np.arange(len(lengths)), lengths)
    offsets = np.arange(len(times)) - np.repeat(starts[:-1], lengths)
    support = np.ones(len(times), dtype=bool)
    return {key: ScoredStream(times, stream.score[np.searchsorted(stream.times, times)], support, runs, offsets)
            for key, stream in streams.items()}


def evaluate(archive, out):
    """Compare three feature policies at matched dimensions, quiet calibration and scoring support."""
    hz, window, clock, horizons = CLOCKS["PAMAP2"]
    period = 1 / hz
    dimension = 9
    selected, channels = _fit_channels(archive)
    features = dict(zip(POLICIES, ((np.arange(27), 1.0), (selected, 1.0), (selected, 0.8))))
    fit = {name: [] for name in features}
    for record in iter_pamap2(archive, "FIT"):
        bins = list(bin_samples(record.timestamps, record.values, record.rate_hz))
        for name, (axes, floor) in features.items():
            fit[name].extend(x for _, x in _features(bins, axes, floor)[0])
    frames, geometry = {}, []
    for name in features:
        rows = np.concatenate(fit.pop(name))
        center, scale, basis = fit_pca(rows)
        rank = int(np.linalg.matrix_rank((rows - center) / scale))
        if rank < dimension:
            raise ValueError(f"{name} FIT rank {rank} is smaller than the common dimension {dimension}")
        frames[name] = center, scale, basis[:, :dimension]
        geometry.append(dict(policy=name, fit_rows=len(rows), input_dimension=rows.shape[1],
                             output_dimension=dimension, numerical_rank=rank, min_fraction=features[name][1]))

    def recording(record):
        raw = list(bin_samples(record.timestamps, record.values, record.rate_hz))
        quiet = _quiet(record, "PAMAP2")
        blocks = _quiet_blocks(raw, quiet, clock)
        streams, gaps = {}, {}
        for name, (axes, floor) in features.items():
            segments, missing = _features(raw, axes, floor)
            center, scale, basis = frames[name]
            y = [(t, ((x - center) / scale) @ basis) for t, x in segments]
            gaps[name] = (len(segments), len(missing), sum(missing), max(missing, default=0))
            for stat in STATISTICS:
                streams[name, stat] = score_stream(y, np.arange(dimension), stat, window, period,
                                                    memory_rows=clock if stat == "MIXTURE" else None)
        common = common_support(streams, period)
        return quiet, blocks, streams, common, gaps, sum(len(t) for t, _ in raw)

    alpha = 0.05
    maxima = {}
    for record in iter_pamap2(archive, "CAL"):
        _, blocks, streams, common, _, _ = recording(record)
        for support, paths in zip(SUPPORTS, (streams, common)):
            for key, stream in paths.items():
                values, counts = exposure_maxima(stream.times, stream.score, blocks)
                maxima.setdefault((support, key), []).extend(values[counts > 0])
    cutoffs = {key: strict_cutoff(values, alpha) for key, values in maxima.items()}

    per_record, exposure, risk, pooled = [], [], [], {}
    for role in ("FIT", "DEV", "CAL", "HOLD", "EVAL"):
        for record in iter_pamap2(archive, role):
            quiet, blocks, streams, common, gaps, raw_bins = recording(record)
            elapsed = record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz
            onsets = _onsets(record, "PAMAP2")
            for support, paths in zip(SUPPORTS, (streams, common)):
                for (name, stat), stream in paths.items():
                    base = streams[name, stat]
                    ident = dict(role=role, recording=record.unit_id, subject=record.subject_id,
                                 policy=name, support=support, statistic=stat, dimension=dimension)
                    if stat == STATISTICS[0]:
                        segments, missing_runs, missing_bins, longest = gaps[name]
                        exposure.append(dict(
                            **ident, elapsed_s=elapsed, recorded_s=len(record.timestamps) / record.rate_hz,
                            raw_bins=raw_bins, feature_bins=len(base.times), lost_missing_bins=missing_bins,
                            lost_burn_bins=len(base.times) - int(base.supported.sum()),
                            lost_common_bins=int(base.supported.sum() - stream.supported.sum()),
                            scored_s=float(period * stream.supported.sum()), feature_runs=segments,
                            missing_runs=missing_runs, longest_missing_s=longest * period))
                    if role == "FIT":
                        continue
                    key = (support, (name, stat))
                    cutoff, rank = cutoffs[key]
                    setting = dict(**ident, cutoff=cutoff, rank=rank, alpha=alpha, cal_blocks=len(maxima[key]))
                    alarms = policy_alarms(base, cutoff, DOWNCROSS_REARMED)
                    if support == "COMMON_SUPPORT":
                        alarms = alarms[np.isin(alarms, stream.times)]
                    values, counts = exposure_maxima(stream.times, stream.score, blocks)
                    emitted = np.searchsorted(alarms, blocks[:, 1], "right") > np.searchsorted(
                        alarms, blocks[:, 0], "left")
                    risk.append(dict(**setting, quiet_blocks=int((counts > 0).sum()),
                                     quiet_blocks_above=int((values > cutoff).sum()),
                                     quiet_blocks_with_alarms=int(emitted.sum()),
                                     quiet_scored_s=float(period * counts.sum())))
                    for horizon in horizons:
                        counts = evaluate_recording(stream, alarms, onsets, horizon, period, elapsed, quiet)
                        per_record.append(dict(**setting, **counts))
                        pooled.setdefault((role, name, support, stat, horizon), []).append(counts)
    aggregate = [dict(role=role, policy=name, support=support, statistic=stat, groups=len(rows),
                      **summarize(rows)) for (role, name, support, stat, _), rows in pooled.items()]
    for name, rows in (("fit_channels", channels), ("fit_geometry", geometry), ("policy_exposure", exposure),
                       ("policy_quiet_risk", risk), ("policy_events_by_subject", per_record),
                       ("policy_events", aggregate)):
        save_fair_csv(pd.DataFrame(rows), out / f"pamap2_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="PAMAP2 missingness and common scored support.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    evaluate(args.archive, args.out)


if __name__ == "__main__":
    main()
