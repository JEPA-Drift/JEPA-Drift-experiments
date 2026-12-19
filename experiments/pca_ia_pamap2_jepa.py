"""Transfer the HAPT representation comparison to public PAMAP2 common scored times."""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    CLOCKS, DOWNCROSS_REARMED, evaluate_recording, exposure_maxima, policy_alarms, score_stream, strict_cutoff,
    summarize,
)
from experiments.pca_ia_hapt_bridge import LAG, SCORES, Unit, build_representations, lag_windows
from experiments.pca_ia_pamap2_coverage import _features, _fit_channels, bin_samples, common_support
from experiments.pca_ia_real_next import _onsets, fit_pca
from experiments.pca_ia_recordings import iter_pamap2
from experiments.pca_ia_risk_study import _quiet, _quiet_blocks
from jepadrift.pipelines import save_fair_csv


DATASET, DIMENSION, ALPHA, STEPS = "PAMAP2", 4, .05, 200
HZ, WINDOW, CLOCK, HORIZONS = CLOCKS[DATASET]
PERIOD = 1 / HZ
SUPPORTS = ("NATIVE_SUPPORT", "COMMON_SUPPORT")


def _unit(record, segments):
    t = record.timestamps
    return Unit(record.unit_id, record.subject_id, float(t[-1] - t[0] + 1 / record.rate_hz),
                _onsets(record, DATASET), _quiet(record, DATASET), tuple(segments))


def _feature_policy(record, policies):
    raw = list(bin_samples(record.timestamps, record.values, record.rate_hz, HZ))
    units = {name: _unit(record, _features(raw, axes, floor)[0]) for name, (axes, floor) in policies.items()}
    return units, _quiet_blocks(raw, _quiet(record, DATASET), CLOCK)


def _streams(units, fitted):
    streams = {}
    for policy, (frame, reps) in fitted.items():
        location, scale, _ = frame
        windows = [(t[LAG - 1:], lag_windows((x - location) / scale))
                   for t, x in units[policy].segments if len(t) >= LAG]
        for (arm, d), represent in reps.items():
            segments = [(times, represent(x)) for times, x in windows]
            for statistic in SCORES:
                stream = score_stream(segments, np.arange(d), statistic, WINDOW, PERIOD,
                                      memory_rows=CLOCK if statistic == "MIXTURE" else None)
                streams[policy, arm, d, statistic] = stream
    return streams, common_support(streams, PERIOD)


def evaluate(archive, output, steps, seed):
    """Train per input policy on FIT and evaluate on matched native and shared scored support."""
    selected, channels = _fit_channels(archive)
    policies = {"COMPLETE_27": (np.arange(27), 1.), "FIT_SUBSET_AVAILABLE_80": (selected, .8)}
    cohorts = {role: [_feature_policy(r, policies) for r in iter_pamap2(archive, role)]
               for role in ("FIT", "DEV", "CAL", "HOLD", "EVAL")}
    fitted, training = {}, []
    for policy, (axes, floor) in policies.items():
        fit = [units[policy] for units, _ in cohorts["FIT"]]
        dev = [units[policy] for units, _ in cohorts["DEV"]]
        frame = fit_pca(np.concatenate([v for unit in fit for _, v in unit.segments]))
        reps, log = build_representations(fit, dev, frame, steps, seed, dimensions=(DIMENSION,), dataset=DATASET)
        fitted[policy] = frame, reps
        training.extend(dict(row, feature_policy=policy, input_dimension=len(axes), availability_floor=floor)
                        for row in log)

    maxima = defaultdict(list)
    for units, blocks in cohorts["CAL"]:
        for support, streams in zip(SUPPORTS, _streams(units, fitted), strict=True):
            for key, stream in streams.items():
                values, counts = exposure_maxima(stream.times, stream.score, blocks)
                maxima[support, key].extend(values[counts > 0])
    cutoffs = {key: strict_cutoff(values, ALPHA) for key, values in maxima.items()}

    risk, pooled = [], defaultdict(list)
    for role in ("HOLD", "EVAL"):
        for units, blocks in cohorts[role]:
            native, shared = _streams(units, fitted)
            for support, streams in zip(SUPPORTS, (native, shared), strict=True):
                for key, stream in streams.items():
                    policy, arm, dimension, statistic = key
                    unit = units[policy]
                    cutoff, rank = cutoffs[support, key]
                    alarms = policy_alarms(native[key], cutoff, DOWNCROSS_REARMED)
                    if support == "COMMON_SUPPORT":
                        alarms = alarms[np.isin(alarms, stream.times)]
                    info = dict(feature_policy=policy, representation=arm, dimension=dimension, statistic=statistic,
                                support=support, alpha=ALPHA, cal_blocks=len(maxima[support, key]), cal_rank=rank,
                                cutoff=cutoff)
                    if role == "HOLD":
                        values, counts = exposure_maxima(stream.times, stream.score, blocks)
                        emitted = np.searchsorted(alarms, blocks[:, 1], "right") > np.searchsorted(
                            alarms, blocks[:, 0], "left")
                        risk.append(dict(info, subject=unit.subject, quiet_blocks=int((counts > 0).sum()),
                                         quiet_above=int((values > cutoff).sum()),
                                         quiet_with_alarm=int(emitted.sum()), scored_s=stream.supported.sum() * PERIOD,
                                         quiet_scored_s=counts.sum() * PERIOD, elapsed_s=unit.seconds))
                    else:
                        for horizon in HORIZONS:
                            events = evaluate_recording(stream, alarms, unit.onsets, horizon, PERIOD, unit.seconds,
                                                        quiet=unit.quiet)
                            pooled[tuple(info.items()), horizon].append(events)
    events = [dict(dict(info), **summarize(rows)) for (info, _), rows in pooled.items()]
    output.mkdir(parents=True, exist_ok=True)
    for kind, rows in (("risk", risk), ("events", events), ("training", training), ("fit_channels", channels)):
        save_fair_csv(pd.DataFrame(rows), output / f"l5_pamap2_{kind}.csv")


def main(argv=None):
    """Run one PAMAP2 JEPA transfer pilot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    if args.steps < 1 or args.seed < 0:
        parser.error("--steps must be positive and --seed nonnegative")
    evaluate(args.archive, args.output, args.steps, args.seed)


if __name__ == "__main__":
    main()
