"""D1: causal log-energy PCA alarms on a converted public PhysioNet EEGMMIDB v1.0.0 cache.

Nothing is downloaded and MNE is not needed. Scores read samples only; T0/T1/T2 annotations, kept
in exact seconds from the first sample, are attached after scoring to select fixed 2 s CAL/HOLD
rest blocks and to match scheduled T1/T2 cues. CAL blocks come from four subject groups and are
dependent within them, so quiet risk is descriptive and never an independent-block guarantee.
"""
import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import re

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    DOWNCROSS_REARMED, evaluate_recording, exposure_maxima, policy_alarms, score_stream,
    strict_cutoff, summarize,
)
from experiments.pca_ia_real_next import fit_pca
from experiments.pca_ia_recordings import Recording
from experiments.pca_ia_risk_study import _timing_reference
from experiments.pca_ia_robust_next import EEGMMIDB_RUNS, EEGMMIDB_SPLITS
from jepadrift.pipelines import save_fair_csv

RATE, CHANNELS = 160, 64
CODES = {"T0": 0, "T1": 1, "T2": 2}
TIME_REFERENCE = "seconds from first sample"
EXPECTED = {(s, r): role for role, ids in EEGMMIDB_SPLITS.items() for s in ids for r in EEGMMIDB_RUNS}
RESOLUTIONS = (0.5, 1.0)
COMPARE_S, MEMORY_S = 1.0, 4.0
DIMENSIONS = (4, 8, 16, CHANNELS)
STATISTICS = ("TWO_WINDOW_MEAN", "MIXTURE")
KEYS = tuple((p, stat, d) for p in RESOLUTIONS for d in DIMENSIONS for stat in STATISTICS)
BUFFER_S, BLOCK_S, ALPHA, HORIZONS = 0.5, 2.0, 0.05, (1.0, 2.0, 3.0)
ENERGY_FLOOR = 1e-24
POLICY = DOWNCROSS_REARMED
SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Entry:
    subject: int
    run: int
    role: str
    rows: int
    samples: Path
    events: Path


@dataclass(frozen=True)
class Annotations:
    """Exact seconds from the first sample, kept apart from the Recording's sample-index intervals."""
    onset_s: np.ndarray
    duration_s: np.ndarray
    code: np.ndarray


def _ratio(a, b):
    return a / b if b else math.nan


def _inside(times, intervals):
    return ((times[:, None] >= intervals[:, 0]) & (times[:, None] <= intervals[:, 1])).any(axis=1)


def _local(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"cache paths cannot redirect to another recording: {relative}")
    return path


def read_manifest(root):
    """Cross-check READY.json and manifest.json against the 72 predeclared subject/run roles."""
    root = Path(root).resolve()
    ready = json.loads(_local(root, "READY.json").read_text())
    if not isinstance(ready, dict) or ready.get("manifest") != "manifest.json" or ready.get("records") != len(EXPECTED):
        raise ValueError("READY.json must declare manifest.json with 72 records")
    manifest = json.loads(_local(root, "manifest.json").read_text())
    if not isinstance(manifest, dict):
        raise ValueError("cache manifest must be an object")
    accepted, channels = (manifest.get(k) for k in ("accepted", "channels"))
    if (manifest.get("status") != "READY" or manifest.get("failures") != []
            or manifest.get("expected") != len(EXPECTED) or not isinstance(accepted, list)
            or len(accepted) != len(EXPECTED)
            or not isinstance(channels, list) or not all(isinstance(c, str) for c in channels)
            or len(channels) != CHANNELS or len(set(channels)) != CHANNELS):
        raise ValueError("manifest must be complete: 72 accepted rows, no failures, 64 unique channels")
    entries, seen, hashes = [], set(), set()
    for row in accepted:
        row = row if isinstance(row, dict) else {}
        subject, run, rows, digest = (row.get(k) for k in ("subject", "run", "rows", "sha256"))
        if (not all(type(v) is int for v in (subject, run, rows)) or (subject, run) not in EXPECTED
                or (subject, run) in seen or row.get("role") != EXPECTED[subject, run] or rows < 1
                or row.get("sfreq") != RATE or not isinstance(digest, str) or not SHA256.fullmatch(digest)
                or digest in hashes):
            raise ValueError(f"manifest row breaks the predeclared roles or format: {row!r}")
        stem = f"S{subject:03d}/S{subject:03d}R{run:02d}"
        edf, samples, events = f"{stem}.edf", f"converted/{stem}.npz", f"converted/{stem}.events.json"
        if (row.get("edf"), row.get("samples"), row.get("events")) != (edf, samples, events):
            raise ValueError(f"manifest paths do not identify their declared subject and run: {stem}")
        seen.add((subject, run))
        hashes.add(digest)
        entries.append(Entry(subject, run, row["role"], rows, _local(root, samples), _local(root, events)))
    return sorted(entries, key=lambda e: (e.subject, e.run)), tuple(channels)


def load_run(entry, channels):
    """Load one run as a Recording (half-open sample-index intervals) plus exact-second Annotations."""
    with np.load(entry.samples, allow_pickle=False) as npz:
        if not {"samples", "channels", "sfreq"} <= set(npz.files):
            raise ValueError(f"{entry.samples} lacks samples, channels or sfreq")
        values, names, sfreq = npz["samples"], npz["channels"], npz["sfreq"]
    if (values.dtype.kind != "f" or values.shape != (entry.rows, CHANNELS) or not np.isfinite(values).all()
            or names.dtype.kind != "U" or tuple(names.tolist()) != channels
            or sfreq.shape != () or sfreq.dtype.kind not in "fiu" or float(sfreq) != RATE):
        raise ValueError(f"{entry.samples} disagrees with the declared samples, channel order or rate")
    meta = json.loads(entry.events.read_text())
    try:
        if meta["time_reference"] != TIME_REFERENCE:
            raise ValueError(meta["time_reference"])
        notes = meta["annotations"]
        onset, duration = (np.array([float(a[k]) for a in notes]) for k in ("onset_s", "duration_s"))
        code = np.array([CODES[a["description"]] for a in notes], dtype=int)
    except (TypeError, KeyError, ValueError) as exc:
        raise ValueError(f"{entry.events} needs T0/T1/T2 annotations in {TIME_REFERENCE}") from exc
    elapsed = entry.rows / RATE
    if (not len(code) or not np.isfinite(np.r_[onset, duration]).all() or (onset < 0).any()
            or (duration <= 0).any() or (np.diff(onset) < 0).any()
            or (onset >= elapsed).any() or (onset + duration > elapsed + 1e-8).any()):
        raise ValueError(f"{entry.events} has empty, unordered or out-of-run annotations")
    start = np.minimum(np.rint(onset * RATE).astype(int), entry.rows - 1)
    stop = np.clip(np.rint((onset + duration) * RATE).astype(int), start + 1, entry.rows)
    record = Recording(f"S{entry.subject:03d}R{entry.run:02d}", entry.subject, entry.role, RATE, channels,
                       np.arange(entry.rows) / RATE, np.asarray(values, dtype=float),
                       np.column_stack((code, start, stop)))
    return record, Annotations(onset, duration, code)


def log_energy(values, period):
    """Non-overlapping causal log mean-square windows of raw volts, without filtering.

    Each row is stamped at its last sample in seconds from the first sample; a trailing partial
    window is dropped, so no row reads a later sample or crosses the run boundary.
    """
    step = round(period * RATE)
    if step < 1 or step != period * RATE:
        raise ValueError("window must be a whole number of samples")
    x = np.asarray(values, dtype=float)
    n = len(x) // step
    times = (np.arange(1, n + 1) * step - 1) / RATE
    return times, np.log((x[:n * step].reshape(n, step, x.shape[1]) ** 2).mean(axis=1) + ENERGY_FLOOR)


def score_run(features, frames):
    """Label-free continuous scores of one run for each (resolution, statistic, head).

    The run is its own segment, so no state crosses runs; standardization and PCA are FIT-only
    ``frames``. Nothing here sees annotations, which therefore can never reset a score.
    """
    for p, (times, x) in features.items():
        center, scale, basis = frames[p]
        y = ((x - center) / scale) @ basis
        for d in DIMENSIONS:
            for stat in STATISTICS:
                memory = round(MEMORY_S / p) if stat == "MIXTURE" else None
                yield (p, stat, d), score_stream([(times, y)], np.arange(d), stat, round(COMPARE_S / p), p,
                                                  memory_rows=memory)


def rest_intervals(ann):
    """Closed T0 rest intervals in exact seconds, shrunk by BUFFER_S at both edges."""
    rest = ann.code == 0
    start = ann.onset_s[rest] + BUFFER_S
    stop = ann.onset_s[rest] + ann.duration_s[rest] - BUFFER_S
    return np.column_stack((start, stop))[stop >= start]


def quiet_blocks(rows, period, quiet):
    """Closed feature-time spans of the fixed 2 s sample grid whose samples lie wholly in rest."""
    span, step = round(BLOCK_S * RATE), round(period * RATE)
    first = np.arange(rows // span) * span
    last = first + span - 1
    keep = ((first[:, None] / RATE >= quiet[:, 0]) & (last[:, None] / RATE <= quiet[:, 1])).any(axis=1)
    return np.column_stack(((first + step - 1) / RATE, last / RATE))[keep]


def movement_cues(ann):
    """Exact onsets of T1/T2 cues scheduled directly after a T0 rest annotation."""
    return ann.onset_s[(ann.code > 0) & np.r_[False, ann.code[:-1] == 0]]


def calibrate(items):
    """Fit a descriptive strict block-rank cutoff and report the CAL subject count."""
    groups = len({g for g, _ in items})
    cutoff, rank = strict_cutoff(np.array([m for _, m in items], dtype=float), ALPHA)
    group_rank = math.ceil((groups + 1) * (1 - Fraction(str(ALPHA))))
    return dict(alpha=ALPHA, cutoff=cutoff, rank=rank, cal_blocks=len(items), cal_groups=groups,
                rank_admissible=rank <= len(items), group_rank=group_rank,
                group_rank_admissible=group_rank <= groups, dependence="BLOCKS_DEPENDENT_WITHIN_SUBJECT",
                risk_label="DESCRIPTIVE", independent_block_claim=False)


def assess(stream, cutoff, ann, rows, period, *, rng=None):
    """Frozen-cutoff quiet-risk counts and per-horizon cue matching for one scored HOLD/EVAL run.

    Alarms come from one uninterrupted policy pass over the run; annotations only select rest blocks
    and cues afterwards, so they never reset scores or policy state.
    """
    quiet = rest_intervals(ann)
    blocks = quiet_blocks(rows, period, quiet)
    maxima, counts = exposure_maxima(stream.times, stream.score, blocks)
    full = counts == round(BLOCK_S / period)
    alarms = policy_alarms(stream, cutoff, POLICY)
    emitted = np.searchsorted(alarms, blocks[:, 1], "right") > np.searchsorted(alarms, blocks[:, 0], "left")
    in_quiet = stream.supported & _inside(stream.times, quiet)
    risk = dict(runs=1, alarms=len(alarms), quiet_alarms=int(_inside(alarms, quiet).sum()),
                quiet_blocks=int(full.sum()), quiet_blocks_above=int((maxima[full] > cutoff).sum()),
                quiet_blocks_with_alarms=int(emitted[full].sum()), quiet_rows=int(in_quiet.sum()),
                quiet_rows_above=int((in_quiet & (stream.score > cutoff)).sum()))
    cues = movement_cues(ann)
    events = {}
    for h in HORIZONS:
        counts = evaluate_recording(stream, alarms, cues, h, period, rows / RATE, quiet)
        if rng is not None:
            counts["timing_reference_covered_hits"] = (
                _timing_reference(stream, len(alarms), cues, h, rng) if len(alarms) and len(cues) else 0.0
            )
        events[h] = counts
    return risk, events


def evaluate(root, out):
    """Validate all 72 runs, fit FIT-only geometry, score causally, then annotate and save aggregates."""
    entries, channels = read_manifest(root)
    runs = []
    for entry in entries:
        record, ann = load_run(entry, channels)
        runs.append((entry, ann, {p: log_energy(record.values, p) for p in RESOLUTIONS}))
    frames, fit_rows = {}, []
    for p in RESOLUTIONS:
        fit = np.concatenate([f[p][1] for e, _, f in runs if e.role == "FIT"])
        center, scale, basis = fit_pca(fit)
        rank = int(np.linalg.matrix_rank((fit - center) / scale))
        if rank < CHANNELS:
            raise ValueError(f"FIT log-energy rank {rank} is below {CHANNELS} at {p} s")
        frames[p] = center, scale, basis
        fit_rows.append(dict(resolution_s=p, fit_runs=sum(e.role == "FIT" for e, _, _ in runs),
                             fit_rows=len(fit), numerical_rank=rank))
    scored = {e: dict(score_run(f, frames)) for e, _, f in runs if e.role in ("CAL", "HOLD", "EVAL")}

    cal = {key: [] for key in KEYS}
    for e, ann, _ in runs:
        if e.role == "CAL":
            for (p, stat, d), s in scored[e].items():
                maxima, counts = exposure_maxima(s.times, s.score, quiet_blocks(e.rows, p, rest_intervals(ann)))
                cal[p, stat, d].extend((e.subject, m) for m in maxima[counts == round(BLOCK_S / p)])
    cutoffs = {key: calibrate(items) for key, items in cal.items()}
    risk, events = {}, {}
    for e, ann, _ in runs:
        if e.role in ("HOLD", "EVAL"):
            for key, s in scored[e].items():
                seed = np.random.SeedSequence(20261220, spawn_key=(1, e.subject, e.run, KEYS.index(key)))
                counts, matched = assess(s, cutoffs[key]["cutoff"], ann, e.rows, key[0],
                                         rng=np.random.default_rng(seed))
                risk.setdefault((e.role, key), {}).setdefault(e.subject, []).append(counts)
                for h, row in matched.items():
                    events.setdefault((e.role, key, h), {}).setdefault(e.subject, []).append(row)

    def design(role, key, scope, subjects):
        p, stat, d = key
        return dict(role=role, resolution_s=p, statistic=stat, head="FULL" if d == CHANNELS else f"HEAD_{d}",
                    dimension=d, compare_s=COMPARE_S, memory_s=MEMORY_S if stat == "MIXTURE" else math.nan,
                    policy=POLICY.name, **cutoffs[key], scope=scope, subjects=subjects)

    def scopes(by_subject):
        yield "ALL", len(by_subject), [r for rows in by_subject.values() for r in rows]
        for subject, rows in sorted(by_subject.items()):
            yield f"S{subject:03d}", 1, rows

    risk_rows, event_rows = [], []
    for (role, key), by_subject in risk.items():
        for scope, subjects, rows in scopes(by_subject):
            total = {k: sum(r[k] for r in rows) for k in rows[0]}
            blocks = total["quiet_blocks"]
            risk_rows.append(dict(**design(role, key, scope, subjects), **total,
                                  quiet_scored_s=total["quiet_rows"] * key[0],
                                  block_risk=_ratio(total["quiet_blocks_above"], blocks),
                                  block_alarm_rate=_ratio(total["quiet_blocks_with_alarms"], blocks),
                                  quiet_occupancy=_ratio(total["quiet_rows_above"], total["quiet_rows"])))
    for (role, key, _), by_subject in events.items():
        for scope, subjects, rows in scopes(by_subject):
            event_rows.append(dict(**design(role, key, scope, subjects), **summarize(rows)))
    inventory = pd.DataFrame([
        dict(role=e.role, subject=e.subject, samples=e.rows, cues_after_rest=len(movement_cues(a)),
             **dict(zip(CODES, np.bincount(a.code, minlength=3).tolist())))
        for e, a, _ in runs])
    contract = inventory.groupby("role", sort=False).agg(
        subjects=("subject", "nunique"), runs=("subject", "size"), samples=("samples", "sum"),
        T0=("T0", "sum"), T1=("T1", "sum"), T2=("T2", "sum"),
        cues_after_rest=("cues_after_rest", "sum")).reset_index()
    contract["recorded_s"] = contract["samples"] / RATE
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in (("contract", contract), ("fit", pd.DataFrame(fit_rows)),
                        ("quiet_risk", pd.DataFrame(risk_rows)), ("events", pd.DataFrame(event_rows))):
        save_fair_csv(frame, out / f"eegmmidb_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="D1 causal EEGMMIDB log-energy PCA alarms from a local cache.")
    parser.add_argument("cache", type=Path, help="converted EEGMMIDB v1.0.0 cache root with READY.json")
    parser.add_argument("out", type=Path, help="output directory for aggregate CSVs")
    args = parser.parse_args()
    evaluate(args.cache, args.out)


if __name__ == "__main__":
    main()
