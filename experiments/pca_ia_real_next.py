import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_drift_benchmark import rank_threshold
from experiments.pca_ia_recordings import iter_hapt, iter_pamap2
from experiments.pca_info_online import cost_vectors, masked_scan, online_masks
from jepadrift.pipelines import save_fair_csv


HZ = 5
WINDOW = 2 * HZ
BURN = 2 * WINDOW - 1
EPOCH = 10 * HZ
HORIZONS = (2, 5, 10)
ALPHA = 0.05
S2 = 0.04


def feature_segments(recording):
    """Return finite causal bin means with timestamps at the latest observed input."""
    x, t = recording.values, recording.timestamps
    step = recording.rate_hz // HZ
    gaps = np.flatnonzero(np.diff(t) > 1.5 / recording.rate_hz) + 1
    for left, right in zip(np.r_[0, gaps], np.r_[gaps, len(t)]):
        size = (right - left) // step * step
        if not size:
            continue
        bins = x[left:left + size].reshape(-1, step, x.shape[1])
        available = t[left + step - 1:left + size:step]
        valid = np.isfinite(bins).all(axis=(1, 2))
        rows = np.flatnonzero(valid)
        cuts = np.flatnonzero(np.diff(rows) > 1) + 1
        for segment in np.split(rows, cuts):
            if len(segment):
                yield available[segment], bins[segment].mean(axis=1)


def fit_pca(fit):
    """Scale physical channels and whiten the PCA axes using FIT feature rows."""
    location = fit.mean(axis=0)
    scale = fit.std(axis=0)
    scale[scale == 0] = 1
    x = (fit - location) / scale
    eigenvalues, vectors = np.linalg.eigh(x.T @ x / len(x))
    vectors = vectors[:, ::-1] / np.sqrt(np.maximum(eigenvalues[::-1], 1e-8))
    return location, scale, vectors


@lru_cache
def _cost(p):
    return cost_vectors(504.0, p)["MIX"]


def _sum_windows(x):
    cumulative = np.pad(np.cumsum(x, axis=1), ((0, 0), (1, 0), (0, 0)))
    return (cumulative[:, 2 * WINDOW:] - 2 * cumulative[:, WINDOW:-WINDOW]
            + cumulative[:, :-2 * WINDOW]) / WINDOW


def score_epochs(y, dimensions):
    """Score common PCA inputs with predictable mixtures and robust two-window detectors."""
    _, length, p = y.shape
    cost = _cost(p)
    clipped = np.clip(y, -5, 5)
    deltas = {"TWO_WINDOW_MEAN": _sum_windows(clipped) ** 2,
              "TWO_WINDOW_ENERGY": _sum_windows(clipped ** 2) ** 2}
    out = {}
    for arm in ("INFO", "PREFIX"):
        mask = online_masks(y, WINDOW, cost, arm)
        out[("MIXTURE", arm, 0)] = masked_scan(y, mask, S2)[0]
    for d in (p, *dimensions):
        choices = {"FULL": np.arange(p)} if d == p else {
            "FIXED": np.arange(d), "SPREAD": np.linspace(0, p - 1, d, dtype=int),
            "TAIL": np.arange(p - d, p),
        }
        bank = []
        for arm, indices in choices.items():
            subset = y[:, :, indices]
            w = masked_scan(subset, np.ones_like(subset, dtype=bool), S2)[0]
            out[("MIXTURE", arm, d)] = w
            bank.append(w)
            for score, squared in deltas.items():
                w = squared[:, :, indices].sum(axis=2)
                out[(score, arm, d)] = np.pad(w, ((0, 0), (BURN, 0)), constant_values=-np.inf)
        if d != p:
            out[("MIXTURE", "BANK", d)] = np.maximum.reduce(bank)
    for score in out.values():
        score[:, :min(length, BURN)] = -np.inf
    return out


def _epochs(recording, frame, quiet, dataset):
    t = recording.timestamps
    intervals = [(t[a], t[b - 1]) for code, a, b in recording.intervals
                 if code in ({1, 2, 3, 4, 5, 6} if dataset == "HAPT" else {1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 24})]
    location, scale, basis = frame
    for times, values in feature_segments(recording):
        y = ((values - location) / scale) @ basis
        if not np.isfinite(y).all():
            raise ValueError(f"nonfinite PCA scores in {recording.unit_id}")
        for left in range(0, len(y), EPOCH):
            tt = times[left:left + EPOCH]
            if len(tt) <= BURN:
                continue
            if quiet and (len(tt) != EPOCH or not any(a + 1 <= tt[0] and tt[-1] <= b - 1 for a, b in intervals)):
                continue
            yield tt, y[left:left + EPOCH]


def _scored(recording, frame, quiet, dataset, dimensions):
    epochs = list(_epochs(recording, frame, quiet, dataset))
    full = [epoch for epoch in epochs if len(epoch[0]) == EPOCH]
    tail = [epoch for epoch in epochs if len(epoch[0]) < EPOCH]
    batches = [full[i:i + 12] for i in range(0, len(full), 12)]
    batches.extend([epoch] for epoch in tail)
    for batch in batches:
        scores = score_epochs(np.stack([v for _, v in batch]), dimensions)
        for i, (t, _) in enumerate(batch):
            yield t, {key: value[i] for key, value in scores.items()}


def alarm_times(timestamps, scores, threshold):
    """Return first times of threshold excursions in the fixed clock interval."""
    over = scores >= threshold
    return timestamps[over & ~np.r_[False, over[:-1]]]


def match_events(onsets, alarms, horizon):
    """Assign the first unused alarm within each chronological onset window."""
    delays = []
    boundary = 0
    for onset in onsets:
        idx = max(boundary, int(np.searchsorted(alarms, onset)))
        if idx < len(alarms) and alarms[idx] <= onset + horizon:
            delays.append(float(alarms[idx] - onset))
            boundary = idx + 1
    return delays


def _onsets(record, dataset):
    codes, starts, _ = record.intervals.T
    if dataset == "HAPT":
        return record.timestamps[starts[codes >= 7]]
    return record.timestamps[starts[(codes != 0) & (starts > 0)]]


def _eligible(segments, onsets, horizon):
    return [
        onset for onset in onsets
        if any(t[0] + BURN / HZ <= onset and onset + horizon <= t[-1]
               and np.any((t >= onset) & (t <= onset + horizon) &
                          (np.arange(len(t)) % EPOCH >= BURN))
               for t in segments)
    ]


def evaluate(dataset, archive, out):
    """Write aggregate quiet-block and annotated-event scores for one public archive."""
    load = iter_hapt if dataset == "HAPT" else iter_pamap2
    dimensions = (2, 4) if dataset == "HAPT" else (4, 8, 16)
    fit = np.concatenate([x for r in load(archive, "FIT") for _, x in feature_segments(r)])
    frame = fit_pca(fit)
    cal = []
    cal_subjects = set()
    for r in load(archive, "CAL"):
        for _, scores in _scored(r, frame, True, dataset, dimensions):
            cal.append({key: score.max() for key, score in scores.items()})
            cal_subjects.add(r.subject_id)
    if not cal:
        raise ValueError("no eligible CAL quiet clock blocks")
    thresholds = {key: rank_threshold(np.array([m[key] for m in cal]), ALPHA, "GE")
                  for key in cal[0]}
    quiet = {key: Counter() for key in thresholds}
    quiet_alarms = Counter()
    quiet_n = Counter()
    for r in load(archive, "HOLD"):
        for t, scores in _scored(r, frame, True, dataset, dimensions):
            quiet_n[r.subject_id] += 1
            for key, score in scores.items():
                count = len(alarm_times(t, score, thresholds[key][0]))
                quiet[key][r.subject_id] += bool(count)
                quiet_alarms[key] += count
    if not quiet_n:
        raise ValueError("no eligible HOLD quiet clock blocks")
    n_quiet = sum(quiet_n.values())
    risk_rows = []
    for (score, arm, d), (threshold, _, cal_hits) in thresholds.items():
        key = (score, arm, d)
        affected = quiet[key]
        subject_rates = [affected[s] / n for s, n in quiet_n.items()]
        risk_rows.append(dict(dataset=dataset, score=score, arm=arm, dimension=d,
                              threshold=threshold, cal_blocks=len(cal), cal_subjects=len(cal_subjects),
                              cal_hits=cal_hits, hold_blocks=n_quiet, hold_subjects=len(quiet_n),
                              hold_hours=n_quiet * EPOCH / HZ / 3600, hold_hits=sum(affected.values()),
                              hold_risk=sum(affected.values()) / n_quiet, subject_min=min(subject_rates),
                              subject_max=max(subject_rates), hold_alarms=quiet_alarms[key],
                              hold_alarms_per_hour=quiet_alarms[key] / (n_quiet * EPOCH / HZ / 3600)))
    counts = Counter()
    detections = {(key, h): [] for key in thresholds for h in HORIZONS}
    alarm_counts = Counter()
    eval_seconds = 0.0
    available_seconds = 0.0
    all_onsets = 0
    eval_subjects = set()
    recordings = 0
    for record in load(archive, "EVAL"):
        recordings += 1
        eval_subjects.add(record.subject_id)
        eval_seconds += record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz
        onsets = _onsets(record, dataset)
        all_onsets += len(onsets)
        segments = [t for t, _ in feature_segments(record)]
        eligible = {h: _eligible(segments, onsets, h) for h in HORIZONS}
        counts.update({h: len(events) for h, events in eligible.items()})
        alarms = {key: [] for key in thresholds}
        for t, scores in _scored(record, frame, False, dataset, dimensions):
            available_seconds += (len(t) - BURN) / HZ
            for key, score in scores.items():
                alarms[key].extend(alarm_times(t, score, thresholds[key][0]))
        for key, times in alarms.items():
            times.sort()
            alarm_counts[key] += len(times)
            for h, targets in eligible.items():
                detections[key, h].extend(match_events(targets, times, h))
    event_rows = []
    for ((score, arm, d), h), delays in detections.items():
        eligible, hits, alarms = counts[h], len(delays), alarm_counts[score, arm, d]
        event_rows.append(dict(dataset=dataset, score=score, arm=arm, dimension=d,
                               horizon_s=h, subjects=len(eval_subjects), recordings=recordings,
                               eval_seconds=eval_seconds, scored_seconds=available_seconds,
                               annotated=all_onsets, ineligible=all_onsets - eligible,
                               eligible=eligible, matched=hits, missed=eligible - hits,
                               alarms=alarms, unmatched=alarms - hits,
                               recall=hits / eligible if eligible else np.nan,
                               precision=hits / alarms if alarms else np.nan,
                               median_delay_s=np.median(delays) if hits else np.nan,
                               capped_mean_delay_s=(sum(delays) + (eligible - hits) * h) / eligible
                               if eligible else np.nan,
                               unmatched_per_scored_hour=(alarms - hits) * 3600 / available_seconds
                               if available_seconds else np.nan))
    out.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(risk_rows), out / f"{dataset.lower()}_risk.csv")
    save_fair_csv(pd.DataFrame(event_rows), out / f"{dataset.lower()}_events.csv")


def main():
    parser = argparse.ArgumentParser(description="Exploratory PCA assessment on public native recordings.")
    parser.add_argument("dataset", choices=("HAPT", "PAMAP2"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    evaluate(args.dataset, args.archive, args.out)


if __name__ == "__main__":
    main()
