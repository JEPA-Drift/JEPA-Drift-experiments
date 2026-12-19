"""Compare matched causal representations on public HAPT under the pinned IA FULL scores."""
import argparse
import copy
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn

from experiments.pca_drift_benchmark import rank_threshold
from experiments.pca_ia_real_next import (
    EPOCH, HORIZONS, HZ, WINDOW, _onsets, alarm_times, feature_segments, fit_pca, match_events, score_epochs,
)
from experiments.pca_ia_recordings import iter_hapt
from jepadrift.pipelines import save_fair_csv


DIMENSIONS = (2, 4)
BURN = 2 * WINDOW - 1
LAG = 5
LEAD = 5
HIDDEN = 64
BATCH = 256
LR = 1e-3
STEPS = 300
SEED = 0
ALPHAS = (0.05, 0.10, 0.20)
SCORES = ("MIXTURE", "TWO_WINDOW_MEAN")
QUIET_CODES = (1, 2, 3, 4, 5, 6)
TARGET = "FROZEN_SHARED_RANDOM_INIT"


@dataclass(frozen=True)
class Unit:
    unit_id: str
    subject: int
    seconds: float
    onsets: np.ndarray
    quiet: tuple
    segments: tuple


def to_unit(record):
    """Keep causal feature segments apart from the offline annotation metadata of one recording."""
    t = record.timestamps
    quiet = tuple((t[a], t[b - 1]) for code, a, b in record.intervals if code in QUIET_CODES)
    return Unit(record.unit_id, record.subject_id, float(t[-1] - t[0] + 1 / record.rate_hz),
                _onsets(record, "HAPT"), quiet, tuple(feature_segments(record)))


def lag_windows(values, lag=LAG):
    """Causal past+current windows (n - lag + 1, lag, channels); row i ends at bin i + lag - 1."""
    if len(values) < lag:
        return np.empty((0, lag, values.shape[1]))
    return np.ascontiguousarray(np.lib.stride_tricks.sliding_window_view(values, lag, axis=0).transpose(0, 2, 1))


def epoch_slices(n, lag=LAG, epoch=EPOCH, burn=BURN):
    """Scoreable clock epochs [left, left + epoch) of one segment, minus its incomplete first history."""
    for left in range(0, n, epoch):
        start, stop = max(left, lag - 1), min(left + epoch, n)
        if stop - start > burn:
            yield start, stop


def is_quiet(times, quiet):
    """IA sustained-activity membership of a full clock epoch with 1 s buffers (CAL/HOLD metrics only)."""
    return len(times) == EPOCH and any(a + 1 <= times[0] and times[-1] <= b - 1 for a, b in quiet)


def eligible(onsets, supports, horizon):
    """Onsets already scored at onset whose horizon fits one segment and contains a common score time."""
    return np.array([any(s[0] <= o and o + horizon <= end and ((s >= o) & (s <= o + horizon)).any()
                         for s, end in supports) for o in onsets], dtype=bool)


def _whiten(z, rank):
    """FIT location and PCA-whitening columns in decreasing-variance order (the fit_pca convention)."""
    mean = z.mean(axis=0)
    eigenvalues, vectors = np.linalg.eigh((z - mean).T @ (z - mean) / len(z))
    selected = eigenvalues[-rank:][::-1]
    if not np.isfinite(selected).all() or selected[-1] <= max(1e-8, selected[0] * 1e-10):
        raise ValueError(f"FIT features do not support whitening rank {rank}")
    return mean, vectors[:, -rank:][:, ::-1] / np.sqrt(selected)


def _linear(in_features, out_features, rng):
    layer = nn.Linear(in_features, out_features, device="meta").to_empty(device="cpu")
    bound = in_features ** -0.5
    with torch.no_grad():
        layer.weight.uniform_(-bound, bound, generator=rng)
        layer.bias.uniform_(-bound, bound, generator=rng)
    return layer


def _network(channels, out, rng):
    return nn.Sequential(nn.Flatten(), _linear(LAG * channels, HIDDEN, rng), nn.GELU(), _linear(HIDDEN, out, rng))


def _embed(net, windows):
    with torch.no_grad():
        return net(torch.as_tensor(windows, dtype=torch.float32)).double().numpy()


def _pairs(windows):
    """Context windows and the window LEAD bins later in the same segment, without padding."""
    usable = [w for w in windows if len(w) > LEAD]
    if not usable:
        raise ValueError("no segment holds a context window and its future window")
    return np.concatenate([w[:-LEAD] for w in usable]), np.concatenate([w[LEAD:] for w in usable])


def _mse(model, context, goal):
    prediction = _embed(nn.Sequential(model["encoder"], model["predictor"]), context)
    return float(((prediction - goal) ** 2).mean())


def _standard_targets(fit, dev):
    mean, scale = fit.mean(axis=0), fit.std(axis=0)
    scale[scale == 0] = 1
    return (fit - mean) / scale, (dev - mean) / scale


def _moments(windows):
    return np.concatenate([windows.mean(axis=1), (windows ** 2).mean(axis=1)], axis=1)


def build_representations(fit, dev, frame, steps=STEPS, seed=SEED, *, dimensions=DIMENSIONS, dataset="HAPT"):
    """Fit rank-d causal maps and matched future-window prediction controls on FIT only."""
    location, scale, basis = frame
    channels = len(location)
    target_dim = 2 * channels
    if not dimensions or not all(0 < d < channels for d in dimensions):
        raise ValueError("learned dimensions must be positive and smaller than the input dimension")

    def windows(units):
        found = (lag_windows((v - location) / scale) for u in units for _, v in u.segments)
        return [w for w in found if len(w)]

    fit_windows = windows(fit)
    every = np.concatenate(fit_windows)
    lag_mean, lag_white = _whiten(every.reshape(len(every), -1), max(dimensions))
    random = np.random.default_rng(np.random.SeedSequence([seed, 2]))
    rotation, _ = np.linalg.qr(random.standard_normal((channels, channels)))
    reps = {("RAW_FULL", channels): lambda w: w[:, -1] @ basis}
    for d in dimensions:
        for name, axes in (("RAW_HEAD", np.arange(d)), ("RAW_SPREAD", np.linspace(0, channels - 1, d, dtype=int)),
                           ("RAW_TAIL", np.arange(channels - d, channels))):
            reps[name, d] = lambda w, b=basis[:, axes]: w[:, -1] @ b
        reps["RAW_RANDOM", d] = lambda w, b=basis @ rotation[:, :d]: w[:, -1] @ b
        reps["LAG_PCA", d] = lambda w, b=lag_white[:, :d]: (w.reshape(len(w), -1) - lag_mean) @ b
    target = _network(channels, target_dim, torch.Generator().manual_seed(seed)).requires_grad_(False)
    context, future = _pairs(fit_windows)
    dev_context, dev_future = _pairs(windows(dev))
    goal, dev_goal = _standard_targets(_embed(target, future), _embed(target, dev_future))
    moments, dev_moments = _standard_targets(_moments(future), _moments(dev_future))
    shuffle_rng = np.random.default_rng(np.random.SeedSequence([seed, 1]))
    shuffled = goal[shuffle_rng.permutation(len(goal))]
    x = torch.as_tensor(context, dtype=torch.float32)
    rows = []
    for d in dimensions:
        rng = torch.Generator().manual_seed(seed * 100 + d)
        start = nn.ModuleDict({"encoder": _network(channels, d, rng), "predictor": nn.Sequential(
            _linear(d, HIDDEN, rng), nn.GELU(), _linear(HIDDEN, target_dim, rng))})
        batch_rng = np.random.default_rng(np.random.SeedSequence([seed, d, 3]))
        batches = torch.as_tensor(batch_rng.integers(0, len(context), (steps, BATCH)))
        models = {"SCRATCH": start}
        for arm, y in (("ALIGNED", goal), ("SHUFFLED", shuffled), ("MOMENT", moments)):
            model = models[arm] = copy.deepcopy(start)
            optimizer = torch.optim.Adam(model.parameters(), lr=LR)
            y = torch.as_tensor(y, dtype=torch.float32)
            for idx in batches:
                loss = ((model["predictor"](model["encoder"](x[idx])) - y[idx]) ** 2).mean()
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        for arm, model in models.items():
            net = model["encoder"]
            mean, white = _whiten(_embed(net, every), d)
            reps[arm, d] = lambda w, net=net, mean=mean, white=white: (_embed(net, w) - mean) @ white
            rows.append(dict(
                dataset=dataset, representation=arm, dimension=d, steps=0 if arm == "SCRATCH" else steps, seed=seed,
                batch=BATCH, lr=LR, lag_bins=LAG, lead_bins=LEAD, hidden=HIDDEN, target_dim=target_dim,
                target="SIGNED_AND_ENERGY_MEANS" if arm == "MOMENT" else TARGET,
                fit_windows=len(every), fit_pairs=len(context), dev_pairs=len(dev_context),
                dev_target_mse=_mse(model, dev_context, dev_moments if arm == "MOMENT" else dev_goal),
                dev_zero_mse=float(((dev_moments if arm == "MOMENT" else dev_goal) ** 2).mean())))
    return reps, rows


def score_segment(times, values, reps, frame):
    """IA FULL scores of every representation on one segment's common clock epochs."""
    location, scale, _ = frame
    slices = list(epoch_slices(len(times)))
    epochs = [(times[a:b], {}) for a, b in slices]
    if not slices:
        return epochs
    windows = lag_windows((values - location) / scale)
    groups = {}
    for i, (a, b) in enumerate(slices):
        groups.setdefault(b - a, []).append(i)
    for (name, d), represent in reps.items():
        z = np.full((len(times), d), np.nan)
        z[LAG - 1:] = represent(windows)
        for members in groups.values():
            scores, _ = score_epochs(np.stack([z[slices[i][0]:slices[i][1]] for i in members]), (), WINDOW)
            for score in SCORES:
                for i, row in zip(members, scores[score, "FULL", d]):
                    if not np.array_equal(np.isfinite(row), np.arange(len(row)) >= BURN):
                        raise AssertionError(f"{name} d={d} {score} leaves the common score support")
                    epochs[i][1][name, d, score] = row
    return epochs


def score_unit(unit, reps, frame):
    """Clock epochs and per-segment (common score times, segment end) of one recording."""
    epochs, supports = [], []
    for times, values in unit.segments:
        scored = score_segment(times, values, reps, frame)
        if scored:
            epochs.extend(scored)
            supports.append((np.concatenate([t[BURN:] for t, _ in scored]), times[-1]))
    return epochs, supports


def evaluate(archive, out, steps=STEPS, seed=SEED):
    """Write aggregate CAL/HOLD quiet-risk, EVAL event and encoder tables for matched representations."""
    fit = [to_unit(r) for r in iter_hapt(archive, "FIT")]
    frame = fit_pca(np.concatenate([v for u in fit for _, v in u.segments]))
    reps, training = build_representations(fit, [to_unit(r) for r in iter_hapt(archive, "DEV")], frame, steps, seed)
    keys = [(name, d, score) for name, d in reps for score in SCORES]

    def scored(role):
        for record in iter_hapt(archive, role):
            unit = to_unit(record)
            yield (unit, *score_unit(unit, reps, frame))

    cal = [(u.subject, s) for u, epochs, _ in scored("CAL") for t, s in epochs if is_quiet(t, u.quiet)]
    if not cal:
        raise ValueError("no eligible CAL quiet clock blocks")
    thresholds = {(key, alpha): rank_threshold(np.array([s[key].max() for _, s in cal]), alpha, "GE")
                  for key in keys for alpha in ALPHAS}
    quiet_n, quiet_alarms, stream_alarms = Counter(), Counter(), Counter()
    hits = {cell: Counter() for cell in thresholds}
    stream_seconds = 0.0
    for u, epochs, _ in scored("HOLD"):
        for t, s in epochs:
            quiet = is_quiet(t, u.quiet)
            if quiet:
                quiet_n[u.subject] += 1
            stream_seconds += (len(t) - BURN) / HZ
            for (key, alpha), (threshold, _, _) in thresholds.items():
                count = len(alarm_times(t, s[key], threshold))
                stream_alarms[key, alpha] += count
                if quiet:
                    hits[key, alpha][u.subject] += bool(count)
                    quiet_alarms[key, alpha] += count
    n_quiet = sum(quiet_n.values())
    if not n_quiet:
        raise ValueError("no eligible HOLD quiet clock blocks")
    quiet_hours, stream_hours = n_quiet * EPOCH / HZ / 3600, stream_seconds / 3600
    risk_rows, hold_risk = [], {}
    for (key, alpha), (threshold, rank, cal_hits) in thresholds.items():
        affected = hits[key, alpha]
        hold_risk[key, alpha] = sum(affected.values()) / n_quiet
        rates = [affected[s] / n for s, n in quiet_n.items()]
        risk_rows.append(dict(
            dataset="HAPT", representation=key[0], dimension=key[1], score=key[2], arm="FULL", alpha=alpha,
            threshold=threshold, cal_rank=rank, cal_blocks=len(cal), cal_subjects=len({s for s, _ in cal}),
            cal_hits=cal_hits, hold_blocks=n_quiet, hold_subjects=len(quiet_n), hold_hours=quiet_hours,
            hold_quiet_scored_hours=n_quiet * (EPOCH - BURN) / HZ / 3600,
            hold_hits=sum(affected.values()), hold_risk=hold_risk[key, alpha], subject_min=min(rates),
            subject_max=max(rates), hold_alarms=quiet_alarms[key, alpha],
            hold_alarms_per_hour=quiet_alarms[key, alpha] / quiet_hours, hold_stream_scored_hours=stream_hours,
            hold_stream_alarms=stream_alarms[key, alpha],
            hold_stream_alarms_per_scored_hour=stream_alarms[key, alpha] / stream_hours))
    cells = [(key, alpha, h) for key in keys for alpha in ALPHAS for h in HORIZONS]
    tally, eligible_n, alarm_n, subjects = Counter(), Counter(), Counter(), set()
    hit_delays = {cell: [] for cell in cells}
    recordings = annotated = 0
    eval_seconds = scored_seconds = 0.0
    for u, epochs, supports in scored("EVAL"):
        recordings += 1
        subjects.add(u.subject)
        annotated += len(u.onsets)
        eval_seconds += u.seconds
        scored_seconds += sum(len(t) - BURN for t, _ in epochs) / HZ
        masks = {h: eligible(u.onsets, supports, h) for h in HORIZONS}
        eligible_n.update({h: int(mask.sum()) for h, mask in masks.items()})
        for (key, alpha), (threshold, _, _) in thresholds.items():
            alarms = np.sort(np.concatenate([np.empty(0)] + [alarm_times(t, s[key], threshold) for t, s in epochs]))
            alarm_n[key, alpha] += len(alarms)
            for h, mask in masks.items():
                cell = key, alpha, h
                delays_all, duplicates, early = match_events(u.onsets, alarms, h)
                delays, _, _ = match_events(u.onsets[mask], alarms, h)
                tally[cell, "matched"] += len(delays_all)
                tally[cell, "duplicates"] += duplicates
                tally[cell, "early"] += early
                hit_delays[cell].extend(delays)
    event_rows = []
    for key, alpha, h in cells:
        cell, n_eligible, alarms = (key, alpha, h), eligible_n[h], alarm_n[key, alpha]
        hits_n, matched = len(hit_delays[cell]), tally[cell, "matched"]
        unmatched = alarms - matched
        event_rows.append(dict(
            dataset="HAPT", representation=key[0], dimension=key[1], score=key[2], arm="FULL", alpha=alpha,
            hold_risk=hold_risk[key, alpha], horizon_s=h, subjects=len(subjects), recordings=recordings,
            eval_seconds=eval_seconds, scored_seconds=scored_seconds,
            scored_coverage=scored_seconds / eval_seconds if eval_seconds else np.nan,
            annotated=annotated, eligible=n_eligible, ineligible=annotated - n_eligible,
            eligible_coverage=n_eligible / annotated if annotated else np.nan,
            hits=hits_n, missed=n_eligible - hits_n, recall=hits_n / n_eligible if n_eligible else np.nan,
            recall_all=hits_n / annotated if annotated else np.nan,
            annotated_match_rate=matched / annotated if annotated else np.nan,
            median_delay_s=np.median(hit_delays[cell]) if hits_n else np.nan,
            capped_mean_delay_s=(sum(hit_delays[cell]) + (n_eligible - hits_n) * h) / n_eligible
            if n_eligible else np.nan,
            capped_mean_delay_all_s=(sum(hit_delays[cell]) + (annotated - hits_n) * h) / annotated
            if annotated else np.nan,
            alarms=alarms, matched_annotated=matched, unmatched=unmatched, early=tally[cell, "early"],
            duplicates=tally[cell, "duplicates"], precision=matched / alarms if alarms else np.nan,
            unmatched_per_full_hour=unmatched * 3600 / eval_seconds if eval_seconds else np.nan,
            unmatched_per_scored_hour=unmatched * 3600 / scored_seconds if scored_seconds else np.nan))
    Path(out).mkdir(parents=True, exist_ok=True)
    for name, rows in (("risk", risk_rows), ("events", event_rows), ("training", training)):
        save_fair_csv(pd.DataFrame(rows), Path(out) / f"hapt_bridge_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="Exploratory L0 HAPT matched-representation bridge.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.steps < 0 or args.seed < 0:
        parser.error("--steps and --seed must be nonnegative")
    torch.use_deterministic_algorithms(True)
    evaluate(args.archive, args.out, args.steps, args.seed)


if __name__ == "__main__":
    main()
