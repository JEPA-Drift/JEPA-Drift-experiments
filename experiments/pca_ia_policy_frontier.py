import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    CLOCKS, DOWNCROSS_REARMED, AlarmPolicy, covered_onsets, evaluate_recording,
    exposure_maxima, match_onsets, policy_alarms, score_stream, strict_cutoff, summarize,
)
from experiments.pca_ia_real_next import _onsets, feature_segments, fit_pca
from experiments.pca_ia_risk_study import LOADERS, _quiet, _quiet_blocks
from jepadrift.pipelines import save_fair_csv

DATASETS = ("HAPT", "HAI")
STATISTICS = ("MIXTURE", "TWO_WINDOW_MEAN")
ALPHAS = (0.025, 0.05, 0.10)
DIMENSION = 4
REPLICATES = 16
KERNEL_SEED, RFF_PER_SCALE, FIT_PAIRS = 2026122007, 64, 2048
BANDWIDTH_FACTORS = (.5, 2.)
KERNEL_PILOTS = {"HAPT": "p1_hapt_kernel", "HAI": "p2_hai_kernel"}


def fit_kernel_map(fit, *, seed=KERNEL_SEED):
    """Freeze a two-band Gaussian kernel approximation on standardized FIT rows."""
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    pairs = rng.integers(len(fit), size=(2, FIT_PAIRS))
    distance = np.linalg.norm(fit[pairs[0]] - fit[pairs[1]], axis=1)
    positive = distance[distance > 0]
    if not len(positive) or not np.isfinite(distance).all():
        raise ValueError("the FIT kernel needs finite, nonidentical rows")
    bandwidth = float(np.median(positive))
    scales = bandwidth * np.repeat(BANDWIDTH_FACTORS, RFF_PER_SCALE)
    weights = rng.normal(size=(fit.shape[1], len(scales))) / scales
    phase = rng.uniform(0, 2 * np.pi, size=len(scales))
    return bandwidth, weights, phase


def kernel_streams(segments, weights, phase, window, period):
    """Compare raw adjacent-window means, energy and squared kernel mean distance."""
    dims = np.arange(weights.shape[0])
    mapped = [(t, np.sqrt(2 / len(phase)) * np.cos(x @ weights + phase)) for t, x in segments]
    return {
        "RAW_MEAN": score_stream(segments, dims, "TWO_WINDOW_MEAN", window, period),
        "RAW_ENERGY": score_stream(segments, dims, "TWO_WINDOW_ENERGY", window, period),
        "RFF_MMD": score_stream(mapped, np.arange(len(phase)), "TWO_WINDOW_MEAN", window, period),
    }


def timing_alarms(stream, alarms, rng):
    """Draw uniform and circular alarm references within each contiguous scored run."""
    bounds = np.r_[0, np.flatnonzero(np.diff(stream.run)) + 1, len(stream.run)]
    uniform, circular = [], []
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        available = stream.times[lo:hi][stream.supported[lo:hi]]
        if not len(available):
            continue
        left = np.searchsorted(alarms, available[0], "left")
        right = np.searchsorted(alarms, available[-1], "right")
        indices = np.searchsorted(available, alarms[left:right])
        if len(indices):
            uniform.extend(np.sort(rng.choice(available, len(indices), replace=False)))
            circular.extend(np.sort(available[(indices + rng.integers(len(available))) % len(available)]))
    return np.asarray(uniform, dtype=float), np.asarray(circular, dtype=float)


def _timing_hits(stream, alarms, onsets, horizon, rng):
    if not len(alarms) or not len(onsets):
        return 0.0, 0.0
    onsets = onsets[covered_onsets(stream, onsets, horizon)]
    if not len(onsets):
        return 0.0, 0.0
    counts = [tuple((match_onsets(onsets, times, horizon) >= 0).sum()
                    for times in timing_alarms(stream, alarms, rng)) for _ in range(REPLICATES)]
    return np.mean(counts, axis=0)


def _quiet_counts(stream, alarms, cutoff, blocks, rows, period):
    maxima, support = exposure_maxima(stream.times, stream.score, blocks)
    starts = np.searchsorted(stream.times, blocks[:, 0], "left")
    stops = np.searchsorted(stream.times, blocks[:, 1], "right")
    fully_scored = support == rows
    occupied = np.r_[0, np.cumsum(stream.supported & (stream.score > cutoff))]
    step_alarms = np.searchsorted(alarms, blocks[:, 1], "right") - np.searchsorted(alarms, blocks[:, 0], "left")
    return dict(blocks=int(fully_scored.sum()), above_blocks=int((maxima[fully_scored] > cutoff).sum()),
                alarmed_blocks=int((step_alarms[fully_scored] > 0).sum()),
                scored_s=float(support[fully_scored].sum() * period),
                occupied_s=float((occupied[stops] - occupied[starts])[fully_scored].sum() * period))


def evaluate(dataset, archive, out, *, kernel=False):
    """Compare fixed causal scores and CAL-frozen policies on the existing public splits."""
    load = LOADERS[dataset]
    hz, window, rows, horizons = CLOCKS[dataset]
    period = 1 / hz
    policies = (DOWNCROSS_REARMED, AlarmPolicy("WINDOW_COOLDOWN", True, window * period))
    fit = np.concatenate([x for r in load(archive, "FIT") for _, x in feature_segments(r, hz)])
    center, scale, basis = fit_pca(fit)
    alphas, statistics = ALPHAS, STATISTICS
    if kernel:
        seed = KERNEL_SEED + DATASETS.index(dataset)
        bandwidth, weights, phase = fit_kernel_map((fit - center) / scale, seed=seed)
        contract = dict(seed=seed, fit_rows=len(fit), input_channels=len(center),
                        fit_pairs=FIT_PAIRS, rff_per_scale=RFF_PER_SCALE, bandwidth=bandwidth,
                        bandwidth_low=BANDWIDTH_FACTORS[0] * bandwidth,
                        bandwidth_high=BANDWIDTH_FACTORS[1] * bandwidth,
                        bin_hz=hz, window_rows=window, quiet_block_rows=rows)
        alphas, statistics = (.05,), ("RAW_MEAN", "RAW_ENERGY", "RFF_MMD")
        policies = (DOWNCROSS_REARMED,)
    del fit

    def prepare(record):
        segments = [(t, (x - center) / scale) for t, x in feature_segments(record, hz)]
        if kernel:
            streams = kernel_streams(segments, weights, phase, window, period)
        else:
            projected = [(t, x @ basis[:, :DIMENSION]) for t, x in segments]
            streams = {stat: score_stream(projected, np.arange(DIMENSION), stat, window, period,
                                          memory_rows=rows if stat == "MIXTURE" else None) for stat in statistics}
        quiet = _quiet(record, dataset)
        strata = {"QUIET": _quiet_blocks(segments, quiet, rows)}
        if dataset == "HAPT":
            codes, left, right = record.intervals.T
            for activity in range(1, 7):
                mask = codes == activity
                a, b = record.timestamps[left[mask]] + 1, record.timestamps[right[mask] - 1] - 1
                strata[f"ACTIVITY_{activity}"] = _quiet_blocks(segments, np.column_stack((a, b))[a <= b], rows)
        targets = {"ORIGINAL_TARGET": _onsets(record, dataset)}
        if dataset == "HAPT":
            target = (codes > 0) & (codes <= 6) & (left > 0)
            targets["SUSTAINED_INTERVAL_START"] = record.timestamps[left[target]]
        elapsed = float(record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz)
        return str(record.subject_id), elapsed, quiet, strata, streams, targets

    cal = [prepare(r) for r in load(archive, "CAL")]
    cuts, n_cal = {}, {}
    for stat in statistics:
        maxima = []
        for _, _, _, strata, streams, _ in cal:
            stream = streams[stat]
            mx, support = exposure_maxima(stream.times, stream.score, strata["QUIET"])
            maxima.extend(mx[support == rows])
        n_cal[stat] = len(maxima)
        for alpha in alphas:
            cuts[stat, alpha] = strict_cutoff(maxima, alpha)

    event_cells, quiet_rows = {}, []
    for role_id, role in enumerate(("CAL", "HOLD", "EVAL")):
        prepared = cal if role == "CAL" else (prepare(r) for r in load(archive, role))
        for i, (subject, elapsed, quiet, strata, streams, targets) in enumerate(prepared):
            for s, (stat, stream) in enumerate(streams.items()):
                for a, alpha in enumerate(alphas):
                    cutoff, rank = cuts[stat, alpha]
                    for p, policy in enumerate(policies):
                        design = (role, stat, alpha, policy.name, policy.cooldown_s, cutoff, rank, n_cal[stat])
                        alarms = policy_alarms(stream, cutoff, policy)
                        for stratum, blocks in strata.items():
                            counts = _quiet_counts(stream, alarms, cutoff, blocks, rows, period)
                            quiet_rows.append(dict(zip(_DESIGN, design), group=subject, stratum=stratum, **counts))
                        for j, (target, onsets) in enumerate(targets.items()):
                            for h, horizon in enumerate(horizons):
                                counts = evaluate_recording(stream, alarms, onsets, horizon, period, elapsed, quiet)
                                seed = np.random.SeedSequence(20261220, spawn_key=(
                                    3 if kernel else 2, DATASETS.index(dataset), role_id, i, s, a, p, j, h))
                                u, c = _timing_hits(stream, alarms, onsets, horizon, np.random.default_rng(seed))
                                counts.update(uniform_reference_covered_hits=u, circular_reference_covered_hits=c)
                                for group in ("ALL", subject):
                                    event_cells.setdefault((*design, target, horizon, group), []).append(counts)
    event_rows = [dict(zip((*_DESIGN, "target", "horizon_s", "group"), key), dataset=dataset, **counts)
                  for key, rows in event_cells.items() for counts in [summarize(rows)]]
    quiet = pd.DataFrame(quiet_rows)
    names = [*_DESIGN, "stratum"]
    groups = quiet.groupby([*names, "group"], as_index=False, dropna=False).sum(numeric_only=True)
    pooled = quiet.groupby(names, as_index=False, dropna=False).sum(numeric_only=True).assign(group="ALL")
    risk = pd.concat((pooled, groups), ignore_index=True).assign(dataset=dataset)
    risk["quiet_occupancy"] = risk.occupied_s / risk.scored_s
    risk["quiet_emission_fraction"] = risk.alarmed_blocks / risk.blocks
    prefix = KERNEL_PILOTS[dataset] if kernel else f"d2_{dataset.lower()}"
    save_fair_csv(risk, out / f"{prefix}_quiet.csv")
    save_fair_csv(pd.DataFrame(event_rows), out / f"{prefix}_events.csv")
    if kernel:
        save_fair_csv(pd.DataFrame([contract]), out / f"{prefix}_contract.csv")


_DESIGN = ("role", "statistic", "alpha", "policy", "cooldown_s", "cutoff", "rank", "cal_blocks")


def main():
    parser = argparse.ArgumentParser(description="CAL-only operating frontier on public HAPT or HAI.")
    parser.add_argument("dataset", choices=(*DATASETS, "BOTH"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--hai", type=Path)
    parser.add_argument("--kernel", "--hapt-kernel", action="store_true")
    args = parser.parse_args()
    if (args.dataset == "BOTH") != (args.hai is not None):
        parser.error("BOTH requires --hai alongside the HAPT archive")
    if args.kernel and args.dataset == "BOTH":
        parser.error("--kernel requires a single dataset")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.dataset == "BOTH":
        evaluate("HAPT", args.archive, args.out)
        evaluate("HAI", args.hai, args.out)
    else:
        evaluate(args.dataset, args.archive, args.out, kernel=args.kernel)


if __name__ == "__main__":
    main()
