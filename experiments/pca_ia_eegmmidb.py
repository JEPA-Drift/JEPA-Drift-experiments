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
from experiments.pca_ia_policy_frontier import _timing_hits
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
REFERENCES = ("RAW", "CAR")
BANDS = (("MU", 8.0, 13.0), ("BETA", 13.0, 30.0))
CONTROL_BANDS = (("HIGH", 30.0, 45.0), ("BROAD", 4.0, 45.0))
LATERAL_PAIRS = (("C3", "C4"), ("C1", "C2"), ("C5", "C6"))
OCCIPITAL = ("O1", "O2", "Oz")
MASK_DIMENSIONS = (4, 8)
SPECTRAL_CROP_S, SPECTRAL_HOP_S = 1.0, 0.5
COMPARE_ALPHAS = (0.025, 0.05, 0.10)
TAPER = "PERIODIC_HANN"
DEFINITIONS = {
    "LOG_ENERGY": "log(mean square of raw unreferenced volts in the bin + 1e-24 V^2); the D1 baseline",
    "BAND": ("log(sum over native rfft bins with lo <= f < hi of the one-sided periodic-Hann PSD times "
             "df + 1e-24 V^2) of the referenced, demeaned trailing crop"),
    "LATERAL": "BAND log energy of the left minus the homologous right channel per band; fixed sign",
    "BAND_RATIO": "MU/BETA log energy minus the [4,45) Hz log energy at the same channel",
    "OCCIPITAL": "MU/BETA band log energy at O1/O2/Oz",
    "HIGH": "[30,45) Hz band log energy at all channels",
}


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


def channel_indices(channels, names):
    """Indices of cache labels after case folding and stripping trailing dots only.

    'C3..' and 'Fc3.' match 'c3' and 'FC3'. Labels colliding after that normalization, empty labels
    and missing names raise instead of being guessed.
    """
    keys = [str(c).rstrip(".").casefold() for c in channels]
    if len(set(keys)) != len(keys) or "" in keys:
        raise ValueError("channel labels are ambiguous after case and trailing-dot normalization")
    wanted = [n.rstrip(".").casefold() for n in names]
    missing = [n for n in wanted if n not in keys]
    if missing:
        raise ValueError(f"cache lacks channels {missing}")
    return [keys.index(n) for n in wanted]


def band_log_energy(values, period, reference="RAW", *, bands=BANDS):
    """Return log integrated one-sided Hann power on trailing 1 s crops at a fixed hop."""
    step = round(period * RATE)
    crop = round(SPECTRAL_CROP_S * RATE)
    if step < 1 or step != period * RATE or crop % step:
        raise ValueError("hop must be a positive whole-sample divisor of the spectral crop")
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or x.shape[1] == 0 or not np.isfinite(x).all():
        raise ValueError("spectral values must be finite sample-by-channel input")
    if reference == "CAR":
        x = x - x.mean(axis=1, keepdims=True)
    elif reference != "RAW":
        raise ValueError(f"unknown reference {reference!r}")
    if len(x) < crop:
        return np.empty(0), np.empty((0, len(bands) * x.shape[1]))
    times = np.arange(crop - 1, len(x), step) / RATE
    bins = np.lib.stride_tricks.sliding_window_view(x, crop, axis=0)[::step].swapaxes(1, 2)
    taper = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(crop) / crop)
    spectrum = np.fft.rfft((bins - bins.mean(axis=1, keepdims=True)) * taper[:, None], axis=1)
    freqs = np.fft.rfftfreq(crop, 1 / RATE)
    one_sided = np.where((freqs > 0) & (freqs < RATE / 2), 2.0, 1.0)
    psd = np.abs(spectrum) ** 2 * one_sided[:, None] / (RATE * (taper ** 2).sum())
    return times, np.concatenate([
        np.log(psd[:, (freqs >= lo) & (freqs < hi)].sum(axis=1) * (RATE / crop) + ENERGY_FLOOR)
        for _, lo, hi in bands], axis=1)


def lateral(bands, pairs):
    """Fixed signed left-minus-right log band energies, band-major: MU pairs, then BETA pairs."""
    width = bands.shape[1] // len(BANDS)
    return np.column_stack([bands[:, b * width + left] - bands[:, b * width + right]
                            for b in range(len(BANDS)) for left, right in pairs])


def compare_features(values, pairs, occipital=None):
    """All compare families on the baseline grid: {(family, reference, period): (times, rows)}."""
    p = SPECTRAL_HOP_S
    baseline_times, baseline = log_energy(values, p)
    trim = round(SPECTRAL_CROP_S / p) - 1
    out = {("LOG_ENERGY", "RAW", p): (baseline_times[trim:], baseline[trim:])}
    width = values.shape[1]
    for reference in REFERENCES:
        extra = CONTROL_BANDS if reference == "RAW" else ()
        times, all_bands = band_log_energy(values, p, reference, bands=BANDS + extra)
        bands = all_bands[:, :2 * width]
        out["BAND", reference, p] = times, bands
        out["LATERAL", reference, p] = times, lateral(bands, pairs)
        if reference == "RAW":
            out["BAND_RATIO", reference, p] = times, bands - np.tile(all_bands[:, 3 * width:], (1, 2))
            out["HIGH", reference, p] = times, all_bands[:, 2 * width:3 * width]
            if occipital is not None:
                indices = [b * width + i for b in range(len(BANDS)) for i in occipital]
                out["OCCIPITAL", reference, p] = times, bands[:, indices]
    return out


def feature_labels(family, channels):
    """Output column labels in feature order, using cache labels without trailing dots."""
    names = [str(c).rstrip(".") for c in channels]
    if family == "LOG_ENERGY":
        return [f"LOGE:{c}" for c in names]
    if family in ("BAND", "BAND_RATIO"):
        return [f"{band}:{c}" for band, _, _ in BANDS for c in names]
    if family == "HIGH":
        return [f"HIGH:{c}" for c in names]
    if family == "OCCIPITAL":
        return [f"{band}:{c}" for band, _, _ in BANDS for c in OCCIPITAL]
    return [f"{band}:{left}-{right}" for band, _, _ in BANDS for left, right in LATERAL_PAIRS]


def feature_table(channels, sets):
    """One aggregate row per (family, reference) documenting definitions and column labels."""
    rows = []
    for family, reference in sets:
        labels, spectral = feature_labels(family, channels), family != "LOG_ENERGY"
        ranges = (CONTROL_BANDS[:1] if family == "HIGH" else
                  BANDS + CONTROL_BANDS[1:] if family == "BAND_RATIO" else BANDS)
        bands = ";".join(f"{b}[{lo:g},{hi:g})Hz" for b, lo, hi in ranges)
        rows.append(dict(family=family, reference=reference, columns=len(labels),
                         crop_s=SPECTRAL_CROP_S if spectral else SPECTRAL_HOP_S, hop_s=SPECTRAL_HOP_S,
                         taper=TAPER if spectral else "NONE", bands=bands if spectral else "BROADBAND",
                         native_spacing_hz=1 / SPECTRAL_CROP_S if spectral else math.nan,
                         definition=DEFINITIONS[family],
                         labels=";".join(labels)))
    return pd.DataFrame(rows)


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


def masks(p):
    """Deterministic FIT-PCA axis sets: HEAD/SPREAD/TAIL of 4/8/16 axes where fewer than p, then FULL."""
    for d in MASK_DIMENSIONS:
        if d < p:
            yield "HEAD", d, np.arange(d)
            yield "SPREAD", d, np.linspace(0, p - 1, d, dtype=int)
            yield "TAIL", d, np.arange(p - d, p)
    yield "FULL", p, np.arange(p)


def score_compare(features, frames):
    """Label-free scores keyed (family, reference, mask, period, statistic, dimension) for one run.

    The run is one segment, so every score starts fresh at its first row; frames are FIT-only per
    (family, reference, period), and the SPREAD/TAIL axes reuse the repository's real-data masks.
    """
    for (family, reference, p), (times, x) in features.items():
        center, scale, basis = frames[family, reference, p]
        y = ((x - center) / scale) @ basis
        dimension = x.shape[1]
        axes_sets = (masks(dimension) if family in ("LOG_ENERGY", "BAND", "LATERAL")
                     else (("FULL", dimension, np.arange(dimension)),))
        for mask, d, axes in axes_sets:
            for stat in STATISTICS:
                memory = round(MEMORY_S / p) if stat == "MIXTURE" else None
                yield (family, reference, mask, p, stat, d), score_stream(
                    [(times, y)], axes, stat, round(COMPARE_S / p), p, memory_rows=memory)


def common_support(scored):
    """Matched-analysis check: arms at one period share times and supported rows, with finite scores."""
    first = {}
    for key, s in scored.items():
        times, supported = first.setdefault(key[3], (s.times, s.supported))
        if (not np.array_equal(times, s.times) or not np.array_equal(supported, s.supported)
                or not np.isfinite(s.score[s.supported]).all()):
            raise ValueError(f"arm {key} breaks the common support or has non-finite supported scores")
    return scored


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


def calibrate(items, alpha=ALPHA):
    """Fit a descriptive strict block-rank cutoff and report the CAL subject count."""
    groups = len({g for g, _ in items})
    cutoff, rank = strict_cutoff(np.array([m for _, m in items], dtype=float), alpha)
    group_rank = math.ceil((groups + 1) * (1 - Fraction(str(alpha))))
    return dict(alpha=alpha, cutoff=cutoff, rank=rank, cal_blocks=len(items), cal_groups=groups,
                rank_admissible=rank <= len(items), group_rank=group_rank,
                group_rank_admissible=group_rank <= groups, dependence="BLOCKS_DEPENDENT_WITHIN_SUBJECT",
                risk_label="DESCRIPTIVE", independent_block_claim=False)


def assess(stream, cutoff, ann, rows, period, *, rng=None, comparison=False):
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
        if rng is not None and comparison:
            uniform, circular = _timing_hits(stream, alarms, cues, h, rng)
            counts.update(timing_reference_covered_hits=uniform, circular_reference_covered_hits=circular)
        elif rng is not None:
            counts["timing_reference_covered_hits"] = (
                _timing_reference(stream, len(alarms), cues, h, rng) if len(alarms) and len(cues) else 0.0
            )
        events[h] = counts
    return risk, events


def _period(key):
    return key[3] if len(key) == 6 else key[0]


def _seed_index(key):
    """Timing seed slot shared across feature families at the same score, hop and mask width."""
    if len(key) == 6:
        _, _, mask, p, stat, d = key
        key = p, stat, CHANNELS if mask == "FULL" else d
    return KEYS.index(key)


def _design(key):
    if len(key) == 6:
        family, reference, mask, p, stat, d = key
        lead = dict(family=family, reference=reference, mask=mask)
        head = "FULL" if mask == "FULL" else f"{mask}_{d}"
    else:
        (p, stat, d), lead = key, {}
        head = "FULL" if d == CHANNELS else f"HEAD_{d}"
    return dict(**lead, resolution_s=p, statistic=stat, head=head, dimension=d, compare_s=COMPARE_S,
                memory_s=MEMORY_S if stat == "MIXTURE" else math.nan)


def _fit_frames(runs, describe):
    """FIT-only scaling and PCA per feature key with mandatory finite and full-rank checks."""
    frames, rows = {}, []
    for key in runs[0][2]:
        fit = np.concatenate([f[key][1] for e, _, f in runs if e.role == "FIT"])
        if not np.isfinite(fit).all():
            raise ValueError(f"FIT features are not finite for {key}")
        center, scale, basis = fit_pca(fit)
        rank = int(np.linalg.matrix_rank((fit - center) / scale))
        if rank < fit.shape[1] or not np.isfinite(basis).all():
            raise ValueError(f"FIT rank {rank} is below {fit.shape[1]} for {key}")
        frames[key] = center, scale, basis
        rows.append(dict(**describe(key), fit_runs=sum(e.role == "FIT" for e, _, _ in runs),
                         fit_rows=len(fit), numerical_rank=rank))
    return frames, rows


def evaluate(root, out, compare=False):
    """Validate all 72 runs, fit FIT-only geometry, score causally, then annotate and save aggregates.

    ``compare`` scores the LOG_ENERGY baseline and spectral and spatial features with matched
    timestamps and burn. It writes eegmmidb_compare_*.csv with feature definitions.
    """
    entries, channels = read_manifest(root)
    pairs = [tuple(channel_indices(channels, pair)) for pair in LATERAL_PAIRS] if compare else None
    occipital = channel_indices(channels, OCCIPITAL) if compare else None
    runs = []
    for entry in entries:
        record, ann = load_run(entry, channels)
        runs.append((entry, ann, compare_features(record.values, pairs, occipital) if compare
                     else {p: log_energy(record.values, p) for p in RESOLUTIONS}))
    roles = ("CAL", "HOLD", "EVAL")
    if compare:
        frames, fit_rows = _fit_frames(runs, lambda k: dict(family=k[0], reference=k[1], resolution_s=k[2],
                                                             columns=runs[0][2][k][1].shape[1]))
        scored = {e: common_support(dict(score_compare(f, frames))) for e, _, f in runs if e.role in roles}
    else:
        frames, fit_rows = _fit_frames(runs, lambda p: dict(resolution_s=p))
        scored = {e: dict(score_run(f, frames)) for e, _, f in runs if e.role in roles}

    cal = {}
    for e, ann, _ in runs:
        if e.role == "CAL":
            for key, s in scored[e].items():
                p = _period(key)
                maxima, counts = exposure_maxima(s.times, s.score, quiet_blocks(e.rows, p, rest_intervals(ann)))
                cal.setdefault(key, []).extend((e.subject, m) for m in maxima[counts == round(BLOCK_S / p)])
    alphas = COMPARE_ALPHAS if compare else (ALPHA,)
    cutoffs = {(key, alpha): calibrate(items, alpha) for key, items in cal.items() for alpha in alphas}
    risk, events = {}, {}
    for e, ann, _ in runs:
        if e.role in ("HOLD", "EVAL"):
            for key, s in scored[e].items():
                for alpha_index, alpha in enumerate(alphas):
                    seed_key = (1, e.subject, e.run, _seed_index(key))
                    if compare:
                        seed_key += (alpha_index,)
                    seed = np.random.SeedSequence(20261220, spawn_key=seed_key)
                    counts, matched = assess(s, cutoffs[key, alpha]["cutoff"], ann, e.rows, _period(key),
                                             rng=np.random.default_rng(seed), comparison=compare)
                    risk.setdefault((e.role, key, alpha), {}).setdefault(e.subject, []).append(counts)
                    for h, row in matched.items():
                        events.setdefault((e.role, key, alpha, h), {}).setdefault(e.subject, []).append(row)

    def design(role, key, alpha, scope, subjects):
        return dict(role=role, **_design(key), policy=POLICY.name, **cutoffs[key, alpha], scope=scope,
                    subjects=subjects)

    def scopes(by_subject):
        yield "ALL", len(by_subject), [r for rows in by_subject.values() for r in rows]
        for subject, rows in sorted(by_subject.items()):
            yield f"S{subject:03d}", 1, rows

    risk_rows, event_rows = [], []
    for (role, key, alpha), by_subject in risk.items():
        for scope, subjects, rows in scopes(by_subject):
            total = {k: sum(r[k] for r in rows) for k in rows[0]}
            blocks = total["quiet_blocks"]
            risk_rows.append(dict(**design(role, key, alpha, scope, subjects), **total,
                                  quiet_scored_s=total["quiet_rows"] * _period(key),
                                  block_risk=_ratio(total["quiet_blocks_above"], blocks),
                                  block_alarm_rate=_ratio(total["quiet_blocks_with_alarms"], blocks),
                                  quiet_occupancy=_ratio(total["quiet_rows_above"], total["quiet_rows"])))
    for (role, key, alpha, _), by_subject in events.items():
        for scope, subjects, rows in scopes(by_subject):
            event_rows.append(dict(**design(role, key, alpha, scope, subjects), **summarize(rows)))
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
    tables = [("contract", contract), ("fit", pd.DataFrame(fit_rows)),
              ("quiet_risk", pd.DataFrame(risk_rows)), ("events", pd.DataFrame(event_rows))]
    if compare:
        tables.append(("features", feature_table(channels, dict.fromkeys(k[:2] for k in frames))))
        maxima_rows = []
        for key, items in cal.items():
            groups = {}
            for subject, value in items:
                groups.setdefault(subject, []).append(value)
            for subject, values in groups.items():
                maxima_rows.append(dict(**_design(key), subject=subject, blocks=len(values),
                                        quiet_maximum=max(values)))
        tables.append(("cal_subjects", pd.DataFrame(maxima_rows)))
    for name, frame in tables:
        save_fair_csv(frame, out / f"eegmmidb_{'compare_' if compare else ''}{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="D1 causal EEGMMIDB log-energy PCA alarms from a local cache.")
    parser.add_argument("cache", type=Path, help="converted EEGMMIDB v1.0.0 cache root with READY.json")
    parser.add_argument("out", type=Path, help="output directory for aggregate CSVs")
    parser.add_argument("--compare", action="store_true",
                        help="add RAW/CAR mu-beta band and C3/C4, C1/C2, C5/C6 lateral families beside the "
                             "baseline on matched settings; writes eegmmidb_compare_*.csv")
    args = parser.parse_args()
    evaluate(args.cache, args.out, compare=args.compare)


if __name__ == "__main__":
    main()
