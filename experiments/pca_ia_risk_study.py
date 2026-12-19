import argparse
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    ALPHAS, CLOCKS, DOWNCROSS_REARMED, REPEATED_CROSSING, STATISTICS, covered_onsets,
    evaluate_recording, exposure_maxima, match_onsets, policy_alarms, score_stream, strict_cutoff,
    summarize,
)
from experiments.pca_ia_real_next import _onsets, feature_segments, fit_pca
from experiments.pca_ia_recordings import iter_hai, iter_hapt, iter_pamap2
from jepadrift.pipelines import save_fair_csv

LOADERS = {"HAPT": iter_hapt, "HAI": iter_hai, "PAMAP2": iter_pamap2}
PROCEDURES = tuple(product(("FIXED_CLOCK", "CONTINUOUS"), STATISTICS))
POLICIES = (REPEATED_CROSSING, DOWNCROSS_REARMED)


def _quiet(record, dataset):
    codes, left, right = record.intervals.T
    valid = (codes > 0) if dataset == "PAMAP2" else (
        codes == 0 if dataset == "HAI" else (codes <= 6) & (codes > 0))
    start = record.timestamps[left[valid]] + 1
    stop = record.timestamps[right[valid] - 1] - 1
    return np.column_stack((start, stop))[stop >= start]


def _quiet_blocks(segments, quiet, rows):
    blocks = [(t[i], t[i + rows - 1]) for t, _ in segments for i in range(0, len(t) - rows + 1, rows)]
    blocks = np.asarray(blocks).reshape(-1, 2)
    loc = np.searchsorted(quiet[:, 0], blocks[:, 0], "right")
    stop = np.r_[-np.inf, quiet[:, 1]]
    return blocks[blocks[:, 1] <= stop[loc]]


def _scores(segments, window, rows, period, dimension):
    for clock, stat in PROCEDURES:
        reset = rows if clock == "FIXED_CLOCK" else None
        yield (clock, stat), score_stream(segments, np.arange(dimension), stat, window, period,
                                          reset, rows if stat == "MIXTURE" else None)


def _timing_reference(stream, count, onsets, horizon, rng):
    eligible = onsets[covered_onsets(stream, onsets, horizon)]
    support = stream.times[stream.supported]
    return np.mean([
        np.count_nonzero(match_onsets(eligible, np.sort(rng.choice(support, count, replace=False)), horizon) >= 0)
        for _ in range(16)
    ])


def evaluate(dataset, archive, out):
    """Run quiet CAL and matched fixed-clock versus continuous exposure on public recordings."""
    load = LOADERS[dataset]
    hz, window, rows, horizons = CLOCKS[dataset]
    period = 1 / hz
    fit = np.concatenate([x for r in load(archive, "FIT") for _, x in feature_segments(r, hz)])
    center, scale, basis = fit_pca(fit)
    dimension = len(center)
    del fit

    def segments(record):
        return [(t, ((x - center) / scale) @ basis) for t, x in feature_segments(record, hz)]

    cal = {key: [] for key in PROCEDURES}
    for record in load(archive, "CAL"):
        feats = segments(record)
        quiet = _quiet(record, dataset)
        blocks = _quiet_blocks(feats, quiet, rows)
        for key, scored in _scores(feats, window, rows, period, dimension):
            maxima, support = exposure_maxima(scored.times, scored.score, blocks)
            cal[key].extend(maxima[support > 0])
    cutoffs = {(key, alpha): strict_cutoff(v, alpha) for key, v in cal.items() for alpha in ALPHAS}

    risk, per_recording, exposure, pooled = [], [], [], {}
    for role_id, role in enumerate(("CAL", "HOLD", "DEV", "EVAL")):
        for rec_id, record in enumerate(load(archive, role)):
            quiet = _quiet(record, dataset)
            feats = segments(record)
            blocks = _quiet_blocks(feats, quiet, rows)
            elapsed = float(record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz)
            codes, starts, stops = record.intervals.T
            known = np.ones(len(codes), dtype=bool) if dataset == "HAI" else codes != 0
            label_free = (len(record.timestamps) - (stops - starts)[known].sum()) / record.rate_hz
            targets = {"ORIGINAL_TARGET": _onsets(record, dataset)}
            if dataset == "HAPT":
                sustained = (codes > 0) & (codes <= 6) & (starts > 0)
                targets["SUSTAINED_INTERVAL_START"] = record.timestamps[starts[sustained]]
            identity = dict(dataset=dataset, role=role, recording=record.unit_id, group=str(record.subject_id))
            for key_id, (key, scored) in enumerate(_scores(feats, window, rows, period, dimension)):
                clock, stat = key
                design = dict(**identity, clock=clock, statistic=stat, dimension=dimension, period_s=period)
                if stat == STATISTICS[0]:
                    exposure.append(dict(
                        **design, elapsed_s=elapsed, recorded_s=len(record.timestamps) / record.rate_hz,
                        unlabelled_recorded_s=label_free, feature_rows=len(scored.times),
                        scored_rows=int(scored.supported.sum()), burn_rows=int((~scored.supported).sum()),
                        scored_s=float(period * scored.supported.sum()),
                        raw_gap_count=int((np.diff(record.timestamps) > 1.5 / record.rate_hz).sum()),
                        feature_runs=len(feats), score_resets=int((scored.offset == 0).sum())))
                maxima, support = exposure_maxima(scored.times, scored.score, blocks)
                for (alpha_id, alpha), (policy_id, policy) in product(enumerate(ALPHAS), enumerate(POLICIES)):
                    cutoff, rank = cutoffs[key, alpha]
                    alarms = policy_alarms(scored, cutoff, policy)
                    block_alarms = np.searchsorted(alarms, blocks[:, 1], "right") > np.searchsorted(
                        alarms, blocks[:, 0], "left")
                    setting = dict(alpha=alpha, cutoff=cutoff, rank=rank, cal_blocks=len(cal[key]),
                                   policy=policy.name, **design)
                    risk.append(dict(**setting, quiet_blocks=int((support > 0).sum()),
                                     quiet_blocks_above=int((maxima > cutoff).sum()),
                                     quiet_blocks_with_alarms=int(block_alarms.sum()),
                                     quiet_block_scored_s=float(period * support.sum())))
                    for target_id, (target, onsets) in enumerate(targets.items()):
                        for horizon in horizons:
                            counts = evaluate_recording(scored, alarms, onsets, horizon, period, elapsed, quiet)
                            ref = 0.0
                            if len(alarms) and len(onsets):
                                seed = np.random.SeedSequence(
                                    20261219, spawn_key=(tuple(LOADERS).index(dataset), role_id, rec_id, key_id,
                                                         alpha_id, policy_id, target_id, horizon))
                                ref = _timing_reference(scored, len(alarms), onsets, horizon,
                                                        np.random.default_rng(seed))
                            counts["timing_reference_covered_hits"] = ref
                            per_recording.append(dict(**setting, target=target, **counts))
                            signature = (role, clock, stat, alpha, policy.name, target, horizon)
                            pooled.setdefault(signature, []).append((identity["group"], counts))
    aggregate = []
    for signature, items in pooled.items():
        role, clock, stat, alpha, policy, target, horizon = signature
        groups, counts = zip(*items)
        aggregate.append(dict(dataset=dataset, role=role, clock=clock, statistic=stat, alpha=alpha,
                              policy=policy, target=target, groups=len(set(groups)), **summarize(counts)))
    for name, result in (("exposure", exposure), ("quiet_risk", risk), ("events_by_recording", per_recording),
                         ("continuous_risk_events", aggregate)):
        save_fair_csv(pd.DataFrame(result), out / f"{dataset.lower()}_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="Public continuous alarm and exposure comparison.")
    parser.add_argument("dataset", choices=LOADERS)
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    evaluate(args.dataset, args.archive, args.out)


if __name__ == "__main__":
    main()
