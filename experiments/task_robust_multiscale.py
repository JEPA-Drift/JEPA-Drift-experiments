import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    DOWNCROSS_REARMED, ScoredStream, _runs, covered_onsets, evaluate_recording, exposure_maxima,
    policy_alarms, strict_cutoff, summarize,
)
from experiments.pca_ia_pamap2_coverage import common_support
from experiments.pca_ia_real_next import _onsets, feature_segments, fit_pca
from experiments.pca_ia_recordings import iter_hapt
from experiments.pca_ia_risk_study import _quiet, _quiet_blocks
from experiments.task_robust_crop import score_segments
from experiments.task_robust_mhealth import iter_mhealth, mhealth_annotations
from jepadrift.pipelines import save_fair_csv


HZ, BASE, CANDIDATES, HORIZON, ALPHA = 5, 10, (5, 20), 5, .05
DEV_SUBJECTS, HAPT_NORM = (16, 17), 19


def _record_data(record, dataset, transforms, widths):
    segments = list(_runs(feature_segments(record, HZ), 1 / HZ))
    if dataset == 'MHEALTH':
        onsets, _, quiet = mhealth_annotations(record)
    else:
        onsets, quiet = _onsets(record, dataset), _quiet(record, dataset)
    native = {w: score_segments(segments, w, transforms)[('RAW_HEAD_MEAN', 'EUCLIDEAN')] for w in widths}
    streams = common_support(native, 1 / HZ)
    return onsets, quiet, _quiet_blocks(segments, quiet, 10 * HZ), streams


def _maxima(stream, intervals):
    values, n = exposure_maxima(stream.times, stream.score, intervals)
    return values[n > 0]


def _geometry(load, archive):
    fit = np.concatenate([x for record in load(archive, 'FIT') for _, x in feature_segments(record, HZ)])
    center, scale, basis = fit_pca(fit)
    return center, scale, {'RAW_HEAD_MEAN': basis[:, :4]}, {}


def _select(hapt, transforms):
    quiet, event = defaultdict(list), defaultdict(list)
    for record in iter_hapt(hapt, 'DEV'):
        if record.subject_id not in DEV_SUBJECTS:
            continue
        onsets, _, blocks, streams = _record_data(record, 'HAPT', transforms, CANDIDATES)
        for width, stream in streams.items():
            eligible = onsets[covered_onsets(stream, onsets, HORIZON)]
            quiet[width].extend(_maxima(stream, blocks))
            event[width].extend(_maxima(stream, np.column_stack((eligible, eligible + HORIZON))))
    rows = []
    for width in CANDIDATES:
        cutoff, _ = strict_cutoff(quiet[width], ALPHA)
        if not len(event[width]) or not np.isfinite(cutoff):
            raise ValueError(f'not enough HAPT DEV exposure for {width} bin crops')
        rows.append(dict(crop_rows=width, dev_quiet_blocks=len(quiet[width]), dev_eligible=len(event[width]),
                         dev_fraction_event_max_above_quiet_cutoff=np.mean(np.asarray(event[width]) > cutoff)))
    selected = max(rows, key=lambda row: row['dev_fraction_event_max_above_quiet_cutoff'])['crop_rows']
    return selected, [dict(row, selected=row['crop_rows'] == selected) for row in rows]


def normalized_bank(streams, scales):
    """Take the maximum of NORM-scaled scores on the exact shared clock."""
    first = next(iter(streams.values()))
    if any(not np.array_equal(stream.times, first.times) or not np.array_equal(stream.supported, first.supported)
           for stream in streams.values()):
        raise ValueError('multiscale scores must use a common clock')
    if any(not np.isfinite(scales[name]) or scales[name] <= 0 for name in streams):
        raise ValueError('each scale must be finite and positive')
    score = np.maximum.reduce([stream.score / scales[name] for name, stream in streams.items()])
    return ScoredStream(first.times, score, first.supported, first.run, first.offset)


def run(hapt, mhealth, output):
    """Compare a DEV-chosen two-crop score to its components at a fixed alarm clock."""
    hapt_fit = _geometry(iter_hapt, hapt)
    selected, selection = _select(hapt, hapt_fit)
    widths = (BASE, selected)
    scale_rows, rows, pooled = [], [], defaultdict(list)
    for dataset, archive, load, transforms, norm_subject in (
        ('HAPT', hapt, iter_hapt, hapt_fit, HAPT_NORM),
        ('MHEALTH', mhealth, iter_mhealth, _geometry(iter_mhealth, mhealth), 4),
    ):
        norm = defaultdict(list)
        for record in load(archive, 'DEV'):
            if record.subject_id != norm_subject:
                continue
            _, _, blocks, streams = _record_data(record, dataset, transforms, widths)
            for width, stream in streams.items():
                norm[width].extend(_maxima(stream, blocks))
        if any(not norm[width] for width in widths):
            raise ValueError(f'{dataset}: empty independent NORM quiet blocks')
        scales = {w: float(np.quantile(norm[w], .95)) for w in widths}
        scale_rows.extend(dict(dataset=dataset, crop_rows=w, norm_blocks=len(norm[w]), scale=scales[w]) for w in widths)

        def prepared(role):
            for record in load(archive, role):
                onsets, quiet, blocks, streams = _record_data(record, dataset, transforms, widths)
                yield record, onsets, quiet, blocks, streams | {'BANK': normalized_bank(streams, scales)}

        cal = defaultdict(list)
        for _, _, _, blocks, streams in prepared('CAL'):
            for arm, stream in streams.items():
                cal[arm].extend(_maxima(stream, blocks))
        cuts = {name: strict_cutoff(values, ALPHA)[0] for name, values in cal.items()}
        for role in ('CAL', 'HOLD', 'EVAL'):
            for record, onsets, quiet, blocks, streams in prepared(role):
                elapsed = record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz
                for arm, stream in streams.items():
                    cutoff = cuts[arm]
                    alarms = policy_alarms(stream, cutoff, DOWNCROSS_REARMED)
                    maxima, exposure = exposure_maxima(stream.times, stream.score, blocks)
                    valid = blocks[exposure > 0]
                    emissions = np.searchsorted(alarms, valid[:, 1], 'right') > np.searchsorted(alarms, valid[:, 0], 'left')
                    measures = evaluate_recording(stream, alarms, onsets, HORIZON, 1 / HZ, elapsed, quiet)
                    blocks_n, above, emitted = len(valid), int((maxima > cutoff).sum()), int(emissions.sum())
                    pooled[dataset, role, arm].append((blocks_n, above, emitted, measures))
                    rows.append(dict(dataset=dataset, role=role, arm=arm, subject=record.subject_id,
                                     unit=record.unit_id, cutoff=cutoff, cal_blocks=len(cal[arm]), quiet_blocks=blocks_n,
                                     quiet_above=above, quiet_emitted=emitted, **summarize([measures])))
    summaries = []
    for (dataset, role, arm), records in pooled.items():
        blocks, above, emitted, measures = zip(*records, strict=True)
        n = sum(blocks)
        summaries.append(dict(dataset=dataset, role=role, arm=arm, selected_crop_rows=selected,
                              quiet_blocks=n, quiet_risk=sum(above) / n if n else np.nan,
                              quiet_emission_risk=sum(emitted) / n if n else np.nan, **summarize(list(measures))))
    output.mkdir(parents=True, exist_ok=True)
    for name, entries in (('selection', selection), ('norm', scale_rows), ('recordings', rows), ('summary', summaries)):
        save_fair_csv(pd.DataFrame(entries).assign(alpha=ALPHA), output / f'a1_multiscale_{name}.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('hapt', type=Path)
    parser.add_argument('mhealth', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.hapt, args.mhealth, args.output)
