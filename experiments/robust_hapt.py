import argparse
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch

from experiments.jepa_cond.audit_metrics import paired_contrast
from experiments.pca_ia_continuous import (
    CLOCKS, DOWNCROSS_REARMED, evaluate_recording, exposure_maxima, policy_alarms,
    score_stream, strict_cutoff, summarize,
)
from experiments.pca_ia_hapt_bridge import LAG, _embed, _network, _whiten, lag_windows
from experiments.pca_ia_real_next import _onsets, feature_segments, fit_pca
from experiments.pca_ia_recordings import iter_hapt
from experiments.pca_ia_risk_study import _quiet, _quiet_blocks
from experiments.robust_ema_jepa import fit_jepa
from jepadrift.pipelines import save_fair_csv


MODES = ('EMA_ALIGNED', 'EMA_SHUFFLED', 'FROZEN_RANDOM', 'MOMENT_CROSS')
ALPHAS, MATCH_HORIZON = (.01, .05, .10), 5
PRED_HORIZON, HORIZONS = 4, (1, 4, 16)
LEAD = PRED_HORIZON + LAG - 1
FIRST = LAG - 1 + LEAD


def _past_and_future(x, basis):
    windows = lag_windows(x)
    if len(windows) <= LEAD:
        return np.empty((0, LAG * x.shape[1])), np.empty((0, basis.shape[1]))
    return windows[:-LEAD].reshape(-1, LAG * x.shape[1]), windows[LEAD:].mean(axis=1) @ basis


def _stack(parts):
    return tuple(np.concatenate(groups) for groups in zip(*parts, strict=True))


def _controls(fit, basis, dimension, seed):
    spread = basis[:, np.linspace(0, len(basis) - 1, dimension, dtype=int)]
    lagged = np.concatenate([lag_windows(x).reshape(-1, LAG * len(basis)) for x in fit])
    lag_mean, lag_matrix = _whiten(lagged, dimension)
    random = np.random.default_rng(np.random.SeedSequence([seed, 81]))
    directions, _ = np.linalg.qr(random.standard_normal((len(basis), dimension)))
    scratch = _network(len(basis), dimension, torch.Generator().manual_seed(seed * 100 + dimension))
    past, future = _stack([_past_and_future(x, spread) for x in fit])
    coefficients = np.linalg.lstsq(np.c_[np.ones(len(past)), past], future, rcond=None)[0]

    def values(x):
        windows = lag_windows(x)
        past, future = _past_and_future(x, spread)
        return {'RAW_HEAD': (x @ basis[:, :dimension])[FIRST:], 'RAW_SPREAD': (x @ spread)[FIRST:],
                'RAW_RANDOM': (x @ directions)[FIRST:], 'RAW_FULL': (x @ basis)[FIRST:],
                'LAG_PCA': ((windows.reshape(-1, LAG * len(basis)) - lag_mean) @ lag_matrix)[LEAD:],
                'SCRATCH': _embed(scratch, windows)[LEAD:],
                'RAW_ENERGY': future - np.c_[np.ones(len(past)), past] @ coefficients}

    return values


def _representations(fit, basis, dimension, steps, seed, *, models=None):
    controls = _controls(fit, basis, dimension, seed)
    if models is None:
        models = {mode: fit_jepa(fit, dimension, mode=mode, steps=steps, seed=seed, horizons=HORIZONS)
                  for mode in MODES}

    def values(x):
        output = controls(x)
        for mode, model in models.items():
            online, target = model.encode(x)
            output[f'{mode}_ONLINE'] = online[FIRST:]
            if mode.startswith('EMA_'):
                output[f'{mode}_TARGET'] = target[FIRST:]
                output[f'{mode}_ENERGY'] = model.residual(x, PRED_HORIZON)[FIRST:]
        return output

    return values, [model.diagnostics for model in models.values()]


def run(archive, output, dimension, steps, seed):
    """Evaluate EMA and controls on one shared continuous HAPT support."""
    started = perf_counter()
    hz, window, block, _ = CLOCKS['HAPT']
    period = 1 / hz
    raw_fit = [x for record in iter_hapt(archive, 'FIT') for _, x in feature_segments(record, hz)]
    center, scale, basis = fit_pca(np.concatenate(raw_fit))
    fit = [(x - center) / scale for x in raw_fit if len(x) > FIRST]
    values, training = _representations(fit, basis, dimension, steps, seed)
    fitted = [values(x) for x in fit]
    feature_fit = {arm: np.concatenate([out[arm] for out in fitted]) for arm in fitted[0]}
    maps = {arm: _whiten(x, x.shape[1]) for arm, x in feature_fit.items()}
    raw_matrix = np.eye(len(center))
    dev = [(x - center) / scale for record in iter_hapt(archive, 'DEV')
           for _, x in feature_segments(record, hz) if len(x) > FIRST + LEAD]
    dev_features = [values(x) for x in dev]
    future_fit = np.concatenate([_past_and_future(x, raw_matrix)[1][LEAD:] for x in fit])
    future_dev = np.concatenate([_past_and_future(x, raw_matrix)[1][LEAD:] for x in dev])
    probes = []
    for arm, x in feature_fit.items():
        if arm.endswith('_ENERGY'):
            continue
        train = np.concatenate([out[arm][:-LEAD] for out in fitted])
        validation = np.concatenate([out[arm][:-LEAD] for out in dev_features])
        mean, transform = maps[arm]
        regression = np.linalg.lstsq(np.c_[np.ones(len(train)), (train - mean) @ transform], future_fit, rcond=None)[0]
        estimated = np.c_[np.ones(len(validation)), (validation - mean) @ transform] @ regression
        error = np.mean((estimated - future_dev) ** 2)
        rank = np.linalg.matrix_rank(np.cov(x, rowvar=False))
        probes.append(dict(arm=arm, rank=rank, dev_future_mean_mse=error, dev_pairs=len(validation),
                           fit_pairs=len(train), fit_dimension=x.shape[1]))

    def scored(record):
        feats = [(t, values((x - center) / scale)) for t, x in feature_segments(record, hz) if len(t) > FIRST]
        for arm, (mean, whitening) in maps.items():
            segments = [(t[FIRST:], (out[arm] - mean) @ whitening) for t, out in feats]
            if arm.endswith('_ENERGY'):
                segments = [(t, (x * x).mean(axis=-1, keepdims=True)) for t, x in segments]
            size = 1 if arm.endswith('_ENERGY') else whitening.shape[1]
            stream = score_stream(segments, np.arange(size), 'TWO_WINDOW_MEAN', window, period)
            yield arm, stream, segments

    cal = defaultdict(list)
    for record in iter_hapt(archive, 'CAL'):
        quiet = _quiet(record, 'HAPT')
        for arm, stream, segments in scored(record):
            blocks = _quiet_blocks(segments, quiet, block)
            maxima, n = exposure_maxima(stream.times, stream.score, blocks)
            cal[arm].extend(maxima[n > 0])
    boundaries = {(arm, alpha): strict_cutoff(cal[arm], alpha) for arm in maps for alpha in ALPHAS}
    grouped, risks = defaultdict(list), defaultdict(lambda: np.zeros(3, dtype=int))
    response = defaultdict(list)
    for role in ('HOLD', 'EVAL'):
        for record in iter_hapt(archive, role):
            quiet = _quiet(record, 'HAPT')
            onsets = _onsets(record, 'HAPT')
            elapsed = float(record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz)
            support = None
            for arm, stream, segments in scored(record):
                available = stream.times[stream.supported]
                if support is None:
                    support = available
                elif not np.array_equal(available, support):
                    raise ValueError(f'HAPT score support changed in {arm}')
                if role == 'EVAL':
                    for t, z in segments:
                        index = np.searchsorted(t, onsets[(onsets >= t[0]) & (onsets <= t[-1])])
                        valid = (index >= window) & (index + window <= len(t))
                        for k in index[valid & np.isin(t[index], available)]:
                            change = z[k:k + window].mean(axis=0) - z[k - window:k].mean(axis=0)
                            response[arm].append(float(np.mean(change ** 2)))
                blocks = _quiet_blocks(segments, quiet, block)
                maxima, n = exposure_maxima(stream.times, stream.score, blocks)
                for alpha in ALPHAS:
                    cutoff, _ = boundaries[arm, alpha]
                    alarms = policy_alarms(stream, cutoff, DOWNCROSS_REARMED)
                    key = role, arm, alpha
                    block_alarms = np.searchsorted(alarms, blocks[:, 1], 'right') > np.searchsorted(
                        alarms, blocks[:, 0], 'left')
                    risks[key] += [(n > 0).sum(), np.count_nonzero(maxima > cutoff), block_alarms.sum()]
                    counts = evaluate_recording(stream, alarms, onsets, MATCH_HORIZON, period, elapsed, quiet)
                    grouped[key].append((record.subject_id, counts))

    metrics, paired = [], []
    for (role, arm, alpha), items in grouped.items():
        subjects, counts = zip(*items, strict=True)
        stats = summarize(counts)
        blocks, above, emitted = risks[role, arm, alpha]
        cutoff, rank = boundaries[arm, alpha]
        delay = stats['capped_delay_sum_covered'] - MATCH_HORIZON * (stats['covered'] - stats['matched_covered'])
        metrics.append(dict(role=role, arm=arm, alpha=alpha, cutoff=cutoff, cal_rank=rank, cal_blocks=len(cal[arm]),
                            groups=len(set(subjects)), quiet_blocks=blocks, quiet_above=above, quiet_emitted=emitted,
                            quiet_occupancy=emitted / blocks if blocks else None,
                            conditional_delay_s=delay / stats['matched_covered'] if stats['matched_covered'] else None,
                            event_response_n=len(response[arm]) if role == 'EVAL' else None,
                            event_response_mean=np.mean(response[arm]) if role == 'EVAL' and response[arm] else None,
                            **stats))
        if role != 'EVAL' or not arm.startswith('EMA_ALIGNED'):
            continue
        reference = 'RAW_ENERGY' if arm.endswith('_ENERGY') else 'RAW_SPREAD'
        baseline = grouped[role, reference, alpha]
        if subjects != tuple(group for group, _ in baseline):
            raise ValueError('HAPT arms differ in subject ordering')
        for metric in ('matched_covered', 'unmatched', 'capped_delay_sum_covered'):
            pairs = {subject: [0., 0.] for subject in sorted(set(subjects))}
            for subject, this, (_, other) in zip(subjects, counts, baseline, strict=True):
                pairs[subject][0] += this[metric]
                pairs[subject][1] += other[metric]
            first, second = zip(*pairs.values(), strict=True)
            paired.append(dict(arm=arm, reference=reference, alpha=alpha, metric=metric,
                               **paired_contrast(first, second)))

    wall = perf_counter() - started
    output.mkdir(parents=True, exist_ok=True)
    for name, records in (('metrics', metrics), ('training', training), ('probes', probes), ('pairs', paired)):
        save_fair_csv(pd.DataFrame(records).assign(wall_seconds=wall, dimension=dimension, seed=seed),
                      output / f'r1_hapt_{name}.csv')


def main():
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--dimension', type=int, choices=(2, 4), default=4)
    parser.add_argument('--steps', type=int, default=300)
    parser.add_argument('--seed', type=int, default=0)
    args = parser.parse_args()
    run(args.archive, args.output, args.dimension, args.steps, args.seed)


if __name__ == '__main__':
    main()
