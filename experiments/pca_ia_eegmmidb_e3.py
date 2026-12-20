"""E3: a separate FIT-supervised central mu/beta score and a FIT cue-clock reference on EEGMMIDB.

Exploratory and supervised, so nothing here revises the label-free E0-E2 conclusions. The cohort is the
fixed historical split (FIT S001-S008, CAL S013-S016, HOLD S017-S020, EVAL S021-S024; DEV unused) whose
outcomes D1-E2 already reported. Features are E0 band_log_energy MU [8,13) and BETA [13,30) Hz RAW log
powers of trailing periodic-Hann 1 s crops at a 0.5 s hop on the E2 central montage, stamped at their last
sample. FIT annotations do two things only: select class rows whose whole crop lies in buffered T0 rest
or in one T1/T2 task (pooled, so no cue side enters), and fix the cue clock. One FIT standardization with
a disclosed scale floor and one fixed-shrinkage pooled-covariance discriminant are then frozen; its
equal-prior logit is a continuous causal score, not a window classification claim. An untrained
two-window comparator reads the same standardized rows on the same clock and availability mask.
CAL/HOLD/EVAL scores read only their own run's samples up to each stamp; annotations enter afterwards to
pick quiet blocks and match cues exactly as in D1/E2, and only aggregate tables are saved.

The cue clock is a distinct, non-deployed reference fixed before any target outcome: the median FIT onset
of each rest-to-task cue ordinal per run family, emitted at the first common scored timestamp at or after
that run-relative time. Both the cue clock and the discriminant are fixed on FIT. The classifier uses
the original band-power columns, which already span fixed linear asymmetry contrasts.
"""
import argparse
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import ScoredStream, evaluate_recording, exposure_maxima, score_stream, summarize
from experiments.pca_ia_eegmmidb import (
    ALPHA, BANDS, BLOCK_S, BUFFER_S, COMPARE_S, HORIZONS, POLICY, RATE, SPECTRAL_CROP_S, SPECTRAL_HOP_S,
    _inside, _ratio, assess, band_log_energy, calibrate, load_run, movement_cues, quiet_blocks, read_manifest,
    rest_intervals,
)
from experiments.pca_ia_eegmmidb_e2 import MONTAGE, montage_indices
from experiments.pca_ia_policy_frontier import _timing_hits
from experiments.pca_ia_robust_next import EEGMMIDB_RUNS
from jepadrift.pipelines import save_fair_csv

LDA, ENERGY, CLOCK = "FIT_LDA_LOGIT", "ENERGY_TWO_WINDOW", "FIT_CUE_CLOCK"
KINDS = {LDA: "FIT_SUPERVISED_SCORE", ENERGY: "UNTRAINED_COMPARATOR", CLOCK: "NON_DEPLOYED_FIT_CUE_CLOCK_REFERENCE"}
HOP_S, CROP = SPECTRAL_HOP_S, round(SPECTRAL_CROP_S * RATE)
STATISTIC, WINDOW = "TWO_WINDOW_MEAN", round(COMPARE_S / SPECTRAL_HOP_S)
SHRINKAGE, SCALE_FLOOR = 0.10, 1e-3
RUN_FAMILY = dict.fromkeys(EEGMMIDB_RUNS, "TASK1_EXECUTED_FIST")
ROLES, SEED_TAG = ("CAL", "HOLD", "EVAL"), 7


@dataclass(frozen=True)
class Model:
    """Frozen FIT numbers only: no label, interval or cue time can reach a scored run through it."""
    center: np.ndarray
    scale: np.ndarray
    weights: np.ndarray
    bias: float


def features(values, montage):
    """MU then BETA log power per montage channel on trailing 1 s crops, stamped at their last sample."""
    return band_log_energy(np.asarray(values, dtype=float)[:, list(montage)], HOP_S, "RAW", bands=BANDS)


def feature_labels():
    return [f"{band}:{m.rstrip('.')}" for band, _, _ in BANDS for m in MONTAGE]


def crop_inside(times, intervals, open_end=False):
    """Rows whose whole trailing crop, first to last sample, lies in one closed (or half-open) interval."""
    k = np.rint(np.asarray(times, dtype=float) * RATE)[:, None]
    spans = np.asarray(intervals, dtype=float).reshape(-1, 2)
    end = k / RATE < spans[:, 1] if open_end else k / RATE <= spans[:, 1]
    return (((k - CROP + 1) / RATE >= spans[:, 0]) & end).any(axis=1)


def class_masks(times, ann):
    """FIT class rows: REST crops in buffered T0 (closed), TASK crops in one T1/T2 [onset, onset + duration).

    T1 and T2 are pooled, so the cue side is never a class and cannot enter the score.
    """
    coded = ann.code > 0
    spans = np.column_stack((ann.onset_s[coded], ann.onset_s[coded] + ann.duration_s[coded]))
    rest, task = crop_inside(times, rest_intervals(ann)), crop_inside(times, spans, open_end=True)
    if (rest & task).any():
        raise ValueError("a crop cannot lie in both rest and task")
    return rest, task


def fit_model(fit_rows, rest, task):
    """Freeze one FIT standardization and a fixed-shrinkage pooled-covariance linear discriminant.

    Standardization is label-free over every FIT row, each scale floored at SCALE_FLOOR log units. With S
    the pooled within-class covariance (divisor n - 2) of standardized class rows,
    w = ((1 - SHRINKAGE) S + SHRINKAGE tr(S)/p I)^-1 (mean_TASK - mean_REST) and the equal-prior logit is
    w.z - w.(mean_TASK + mean_REST)/2; CAL ranks absorb any constant prior offset. Arrays are read-only.
    """
    fit_rows, rest, task = (np.asarray(a, dtype=float) for a in (fit_rows, rest, task))
    if (fit_rows.ndim != 2 or 0 in fit_rows.shape
            or any(a.ndim != 2 or a.shape[1] != fit_rows.shape[1] or len(a) < 2 for a in (rest, task))
            or not all(np.isfinite(a).all() for a in (fit_rows, rest, task))):
        raise ValueError("FIT needs finite aligned feature arrays and at least two rows per class")
    spread = fit_rows.std(axis=0)
    center, scale = fit_rows.mean(axis=0), np.maximum(spread, SCALE_FLOOR)
    z = [(x - center) / scale for x in (rest, task)]
    means = [a.mean(axis=0) for a in z]
    pooled = sum((a - m).T @ (a - m) for a, m in zip(z, means)) / (len(rest) + len(task) - 2)
    target = np.trace(pooled) / len(pooled)
    if not target > 0:
        raise ValueError("FIT classes have no within-class variance")
    shrunk = (1 - SHRINKAGE) * pooled + SHRINKAGE * target * np.eye(len(pooled))
    weights = np.linalg.solve(shrunk, means[1] - means[0])
    bias = float(-weights @ (means[0] + means[1]) / 2)
    for a in (center, scale, weights):
        a.setflags(write=False)
    eig = np.linalg.eigvalsh(shrunk)
    return Model(center, scale, weights, bias), dict(
        fit_rows=len(fit_rows), rest_rows=len(rest), task_rows=len(task),
        floored_scales=int((spread < SCALE_FLOOR).sum()), min_scale=float(scale.min()),
        shrunk_condition=float(eig[-1] / eig[0]),
        standardized_mean_distance=float(np.linalg.norm(means[1] - means[0])))


def score_run(values, montage, model):
    """Both causal scores of one run from its samples and the frozen model alone.

    No annotation, cue time or run-level statistic is an input: a row reads its trailing crop, the
    comparator its trailing 2 * WINDOW rows, and every run starts fresh. The logit is published only on
    the comparator's supported rows, so both arms share one clock and availability mask.
    """
    times, x = features(values, montage)
    z = (x - model.center) / model.scale
    energy = score_stream([(times, z)], np.arange(z.shape[1]), STATISTIC, WINDOW, HOP_S)
    if not np.array_equal(energy.times, times):
        raise ValueError("the comparator must keep the feature clock")
    logit = np.where(energy.supported, z @ model.weights + model.bias, -np.inf)
    return {LDA: ScoredStream(times, logit, energy.supported, energy.run, energy.offset), ENERGY: energy}


def cue_clock(fit_runs):
    """Fixed run-relative cue times per run family: the median FIT onset of each cue ordinal.

    Only FIT (entry, annotations) pairs are accepted; cues are the rest-to-task onsets that evaluation
    matches. Ordinals present in at most half of a family's FIT runs are dropped. Chosen before any target
    outcome, the clock never reads a CAL/HOLD/EVAL schedule and is never a reset.
    """
    cues = {}
    for entry, ann in fit_runs:
        if entry.role != "FIT":
            raise ValueError(f"the cue clock reads FIT labels only, not {entry.role}")
        cues.setdefault(RUN_FAMILY[entry.run], []).append(movement_cues(ann))
    clock = {}
    for family, runs in cues.items():
        present = [[c[i] for c in runs if len(c) > i] for i in range(max(map(len, runs)))]
        clock[family] = np.array([np.median(v) for v in present if 2 * len(v) > len(runs)])
    return clock


def clock_alarms(stream, fixed):
    """First common scored timestamp at or after each fixed time; times past the support emit nothing."""
    available = stream.times[stream.supported]
    index = np.searchsorted(available, np.asarray(fixed, dtype=float), "left")
    return np.unique(available[index[index < len(available)]])


def assess_clock(stream, alarms, ann, rows, rng):
    """assess() outcomes for fixed cue-clock alarms on the common clock; score occupancy is NaN."""
    quiet = rest_intervals(ann)
    blocks = quiet_blocks(rows, HOP_S, quiet)
    full = exposure_maxima(stream.times, stream.score, blocks)[1] == round(BLOCK_S / HOP_S)
    emitted = np.searchsorted(alarms, blocks[:, 1], "right") > np.searchsorted(alarms, blocks[:, 0], "left")
    risk = dict(runs=1, alarms=len(alarms), quiet_alarms=int(_inside(alarms, quiet).sum()),
                quiet_blocks=int(full.sum()), quiet_blocks_above=math.nan,
                quiet_blocks_with_alarms=int(emitted[full].sum()),
                quiet_rows=int((stream.supported & _inside(stream.times, quiet)).sum()), quiet_rows_above=math.nan)
    cues, events = movement_cues(ann), {}
    for h in HORIZONS:
        events[h] = evaluate_recording(stream, alarms, cues, h, HOP_S, rows / RATE, quiet)
        uniform, circular = _timing_hits(stream, alarms, cues, h, rng)
        events[h].update(timing_reference_covered_hits=uniform, circular_reference_covered_hits=circular)
    return risk, events


def design_row(info, fit_runs):
    return dict(
        cohort="HISTORICAL_FIXED_D1_SPLIT", claim="EXPLORATORY_SUPERVISED_SEPARATE_FROM_E0_E2", dev="UNUSED",
        montage=";".join(m.rstrip(".") for m in MONTAGE), montage_labels=";".join(MONTAGE),
        features=";".join(f"{b}[{lo:g},{hi:g})Hz" for b, lo, hi in BANDS) + " RAW E0 band_log_energy",
        crop_s=SPECTRAL_CROP_S, hop_s=HOP_S, stamp="LAST_SAMPLE",
        class_rows=(f"FIT crops wholly inside T0 shrunk by {BUFFER_S:g} s per edge or inside one T1/T2 "
                    "annotation; T1 and T2 pooled as TASK, so no cue side"),
        standardization="mean and population std of all FIT rows, std floored", scale_floor=SCALE_FLOOR,
        discriminant=(f"w = ((1 - {SHRINKAGE:g}) S + {SHRINKAGE:g} tr(S)/p I)^-1 (mean_TASK - mean_REST), S the "
                      "pooled within-class covariance (divisor n - 2) of standardized FIT class rows"),
        shrinkage=SHRINKAGE,
        score="equal-prior log-odds per row; a continuous causal score, not a window classification claim",
        comparator=f"{STATISTIC} over all standardized columns, window {WINDOW} rows; no labels",
        availability="logit published only on the comparator's supported rows: one clock, one mask",
        asymmetry="The input band powers span fixed linear homologous contrasts.",
        cue_clock=("NON_DEPLOYED: median FIT rest-to-task onset per ordinal and run family, ordinals in a strict "
                   "majority of FIT runs; emitted at the first common scored timestamp at or after each time"),
        run_family=";".join(f"R{r:02d}:{f}" for r, f in RUN_FAMILY.items()), fit_runs=fit_runs,
        alpha=ALPHA, policy=POLICY.name, block_s=BLOCK_S, horizons_s=";".join(f"{h:g}" for h in HORIZONS),
        labels_used=("FIT: class rows and cue clock; CAL/HOLD/EVAL: after scoring, for quiet blocks and cue "
                     "matching only"),
        timing_references="uniform and circular within-run draws at observed alarm counts, one seed per run",
        **info)


def evaluate(root, out):
    """Freeze the FIT model and cue clock, score CAL/HOLD/EVAL from samples alone, then label and save."""
    entries, channels = read_manifest(root)
    montage = montage_indices(channels)
    fit_x, rest, task, fit_labels = [], [], [], []
    for entry in (e for e in entries if e.role == "FIT"):
        record, ann = load_run(entry, channels)
        times, x = features(record.values, montage)
        is_rest, is_task = class_masks(times, ann)
        fit_x.append(x)
        rest.append(x[is_rest])
        task.append(x[is_task])
        fit_labels.append((entry, ann))
    model, info = fit_model(*(np.concatenate(a) for a in (fit_x, rest, task)))
    clock = cue_clock(fit_labels)

    scored, annotations = {}, {}
    for entry in (e for e in entries if e.role in ROLES):
        record, ann = load_run(entry, channels)
        scored[entry] = score_run(record.values, montage, model)
        annotations[entry] = ann
    full, cal = round(BLOCK_S / HOP_S), {LDA: [], ENERGY: []}
    for e, arms in scored.items():
        if e.role == "CAL":
            blocks = quiet_blocks(e.rows, HOP_S, rest_intervals(annotations[e]))
            for arm, s in arms.items():
                maxima, counts = exposure_maxima(s.times, s.score, blocks)
                cal[arm].extend((e.subject, m) for m in maxima[counts == full])
    cutoffs = {arm: calibrate(items, ALPHA) for arm, items in cal.items()}
    risk, events = {}, {}
    for e, arms in scored.items():
        if e.role == "CAL":
            continue
        ann, seed = annotations[e], np.random.SeedSequence(20261220, spawn_key=(SEED_TAG, e.subject, e.run))
        results = {arm: assess(s, cutoffs[arm]["cutoff"], ann, e.rows, HOP_S, rng=np.random.default_rng(seed),
                               comparison=True) for arm, s in arms.items()}
        fixed = clock_alarms(arms[LDA], clock[RUN_FAMILY[e.run]])
        results[CLOCK] = assess_clock(arms[LDA], fixed, ann, e.rows, np.random.default_rng(seed))
        for arm, (counts, matched) in results.items():
            risk.setdefault((e.role, arm), {}).setdefault(e.subject, []).append(counts)
            for h, row in matched.items():
                events.setdefault((e.role, arm, h), {}).setdefault(e.subject, []).append(row)

    labels = {arm: dict(kind=KINDS[arm], policy=POLICY.name, **cutoffs[arm]) for arm in cutoffs}
    labels[CLOCK] = dict(kind=KINDS[CLOCK], policy="FIRST_COMMON_SCORED_TIMESTAMP_AT_OR_AFTER_FIXED_TIME")

    def scopes(by_subject):
        yield "ALL", len(by_subject), [r for rows in by_subject.values() for r in rows]
        for subject, rows in sorted(by_subject.items()):
            yield f"S{subject:03d}", 1, rows

    risk_rows, event_rows, support_rows = [], [], []
    for (role, arm), by_subject in risk.items():
        for scope, subjects, rows in scopes(by_subject):
            total = {k: sum(r[k] for r in rows) for k in rows[0]}
            blocks = total["quiet_blocks"]
            risk_rows.append(dict(role=role, arm=arm, **labels[arm], scope=scope, subjects=subjects, **total,
                                  quiet_scored_s=total["quiet_rows"] * HOP_S,
                                  quiet_occupied_s=total["quiet_rows_above"] * HOP_S,
                                  block_risk=_ratio(total["quiet_blocks_above"], blocks),
                                  block_alarm_rate=_ratio(total["quiet_blocks_with_alarms"], blocks),
                                  quiet_occupancy=_ratio(total["quiet_rows_above"], total["quiet_rows"])))
    for (role, arm, _), by_subject in events.items():
        for scope, subjects, rows in scopes(by_subject):
            event_rows.append(dict(role=role, arm=arm, **labels[arm], scope=scope, subjects=subjects,
                                   **summarize(rows)))
    for role in ROLES:
        streams = [(e, arms[LDA]) for e, arms in scored.items() if e.role == role]
        ready = [s.times[s.supported][0] for _, s in streams if s.supported.any()]
        supported = sum(int(s.supported.sum()) for _, s in streams)
        support_rows.append(dict(
            role=role, runs=len(streams), subjects=len({e.subject for e, _ in streams}),
            common_support="LOGIT_ON_COMPARATOR_SUPPORT", windows=sum(len(s.times) for _, s in streams),
            supported_windows=supported, supported_s=supported * HOP_S,
            elapsed_s=sum(e.rows for e, _ in streams) / RATE,
            first_supported_s_min=min(ready, default=math.nan), first_supported_s_max=max(ready, default=math.nan),
            cues_after_rest=sum(len(movement_cues(annotations[e])) for e, _ in streams),
            cue_clock_alarms=sum(len(clock_alarms(s, clock[RUN_FAMILY[e.run]])) for e, s in streams)))
    fit_rows = [dict(feature=f, center=c, scale=s, scale_floored=bool(s <= SCALE_FLOOR), weight=w)
                for f, c, s, w in zip(feature_labels(), model.center, model.scale, model.weights)]
    clock_rows = [dict(family=f, ordinal=i, fixed_time_s=t,
                       fit_runs=sum(RUN_FAMILY[e.run] == f for e, _ in fit_labels))
                  for f, times in clock.items() for i, t in enumerate(times)]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tables = (("design", [design_row(info, len(fit_labels))]), ("fit", fit_rows), ("cue_clock", clock_rows),
              ("support", support_rows), ("quiet_risk", risk_rows), ("events", event_rows))
    for name, table in tables:
        save_fair_csv(pd.DataFrame(table), out / f"eegmmidb_e3_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="E3 separate FIT-supervised EEG cue diagnostic (exploratory).")
    parser.add_argument("cache", type=Path, help="historical converted EEGMMIDB v1.0.0 cache root with READY.json")
    parser.add_argument("out", type=Path, help="output directory for aggregate CSVs")
    args = parser.parse_args()
    evaluate(args.cache, args.out)


if __name__ == "__main__":
    main()
