import argparse
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import paired_contrast
from experiments.pca_ia_continuous import (
    CLOCKS, DOWNCROSS_REARMED, ScoredStream, _runs, evaluate_recording, exposure_maxima,
    policy_alarms, strict_cutoff, summarize,
)
from experiments.pca_ia_hapt_bridge import lag_windows
from experiments.pca_ia_real_next import _onsets, feature_segments, fit_pca
from experiments.pca_ia_recordings import iter_hapt
from experiments.pca_ia_risk_study import _quiet, _quiet_blocks
from jepadrift.pipelines import save_fair_csv


ALPHA, HORIZON, DIMENSION, SEED, STEPS = .05, 5, 4, 0, 300


def _distance(parts, window):
    chunks = []
    burn = 2 * window - 1
    for run, (t, features) in enumerate(parts):
        if features.shape != (len(t), DIMENSION):
            raise ValueError('HAPT contrast embeddings must match the common timestamp count and dimension')
        delta = features[burn:] - features[window - 1:-window]
        if not np.isfinite(delta).all():
            raise ValueError('HAPT contrast embeddings must be finite after the common burn')
        index = np.arange(len(t))
        score = np.pad((delta * delta).sum(axis=-1), (min(len(t), burn), 0), constant_values=-np.inf)
        chunks.append((t, score, index >= burn, np.full(len(t), run), index))
    if not chunks:
        return ScoredStream(*(np.empty(0, dtype=dtype) for dtype in (float, float, bool, int, int)))
    return ScoredStream(*(np.concatenate(column) for column in zip(*chunks, strict=True)))


def run(archive, output):
    """Evaluate one unlabelled crop-matching HAPT contrast with a shared continuous clock."""
    from experiments.robust_hapt_contrast import fit_contrast

    started = perf_counter()
    hz, window, block, _ = CLOCKS['HAPT']
    period = 1 / hz
    inputs = [x for record in iter_hapt(archive, 'FIT') for _, x in feature_segments(record, hz)]
    center, scale, basis = fit_pca(np.concatenate(inputs))
    fit = [(x - center) / scale for x in inputs]
    model = fit_contrast(fit, DIMENSION, window=window, steps=STEPS, seed=SEED)
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 95]))
    omega = rng.standard_normal((len(center), DIMENSION)) / np.sqrt(len(center))
    phase = rng.uniform(0., 2 * np.pi, size=DIMENSION)

    def average(y):
        windows = lag_windows(y, window)
        return np.pad(windows.mean(axis=1), ((min(window - 1, len(y)), 0), (0, 0)), constant_values=np.nan)

    def scored(record):
        quiet = _quiet(record, 'HAPT')
        segments = list(_runs(feature_segments(record, hz), period))
        features = defaultdict(list)
        for t, raw in segments:
            x = (raw - center) / scale
            arms = model.encode(x)
            arms['RAW_MEAN'] = average(x @ basis[:, :DIMENSION])
            arms['RFF_MMD'] = average(np.sqrt(2. / DIMENSION) * np.cos(x @ omega + phase))
            for name, z in arms.items():
                features[name].append((t, z))
        blocks = _quiet_blocks(segments, quiet, block)
        return quiet, blocks, {name: _distance(parts, window) for name, parts in features.items()}

    cal = defaultdict(list)
    for record in iter_hapt(archive, 'CAL'):
        _, blocks, streams = scored(record)
        for arm, stream in streams.items():
            maxima, n = exposure_maxima(stream.times, stream.score, blocks)
            cal[arm].extend(maxima[n > 0])
    cuts = {name: strict_cutoff(values, ALPHA) for name, values in cal.items()}
    pooled, risk = defaultdict(list), defaultdict(lambda: np.zeros(3, dtype=int))
    for role in ('HOLD', 'EVAL'):
        for record in iter_hapt(archive, role):
            quiet, blocks, streams = scored(record)
            onsets = _onsets(record, 'HAPT')
            elapsed = float(record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz)
            for arm, stream in streams.items():
                cutoff, _ = cuts[arm]
                alarms = policy_alarms(stream, cutoff, DOWNCROSS_REARMED)
                maxima, n = exposure_maxima(stream.times, stream.score, blocks)
                issued = np.searchsorted(alarms, blocks[:, 1], 'right') > np.searchsorted(alarms, blocks[:, 0], 'left')
                risk[role, arm] += [(n > 0).sum(), np.count_nonzero(maxima > cutoff), issued.sum()]
                result = evaluate_recording(stream, alarms, onsets, HORIZON, period, elapsed, quiet)
                pooled[role, arm].append((record.subject_id, result))

    metrics, paired = [], []
    for (role, arm), items in pooled.items():
        people, results = zip(*items, strict=True)
        blocks, above, issued = risk[role, arm]
        metrics.append(dict(role=role, arm=arm, cutoff=cuts[arm][0], cal_blocks=len(cal[arm]), quiet_blocks=blocks,
                            quiet_above=above, quiet_emitted=issued, quiet_occupancy=issued / blocks if blocks else None,
                            groups=len(set(people)), **summarize(results)))
        if role != 'EVAL' or not arm.startswith('CONTRAST'):
            continue
        for reference in ('RAW_MEAN', 'RFF_MMD'):
            baseline = pooled[role, reference]
            if people != tuple(person for person, _ in baseline):
                raise ValueError('HAPT contrast arms differ in subject ordering')
            for metric in ('matched_covered', 'unmatched', 'capped_delay_sum_covered'):
                totals = {person: [0., 0.] for person in sorted(set(people))}
                for person, a, (_, b) in zip(people, results, baseline, strict=True):
                    totals[person][0] += a[metric]
                    totals[person][1] += b[metric]
                left, right = zip(*totals.values(), strict=True)
                paired.append(dict(arm=arm, reference=reference, metric=metric, **paired_contrast(left, right)))
    wall = perf_counter() - started
    output.mkdir(parents=True, exist_ok=True)
    for label, rows in (('metrics', metrics), ('pairs', paired), ('training', model.diagnostics)):
        save_fair_csv(pd.DataFrame(rows).assign(wall_seconds=wall, alpha=ALPHA, dimension=DIMENSION, seed=SEED),
                      output / f'r4_hapt_{label}.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.archive, args.output)
