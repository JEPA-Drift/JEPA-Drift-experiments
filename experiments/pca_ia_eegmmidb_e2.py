"""E2: causal central-montage EEG covariance and shape on the historical EEGMMIDB cache.

Exploratory only: the cohort is the fixed D1/E0 split (FIT S001-S008, CAL S013-S016, HOLD S017-S020,
EVAL S021-S024), whose outcomes D1 and E0 already reported. Features read the samples of one run
forward in time: a fixed 8-30 Hz Butterworth SOS starts from zero state, its first 2 s of output are
excluded, and trailing 1 s windows at a 0.5 s hop are stamped at their last sample. Each window gives
a shrunk covariance with a disclosed positive floor. The reference is the arithmetic (Euclidean) mean
of trace-normalized FIT covariances and the shape arm is a whitened matrix logarithm about it; no
Riemannian or geometric mean is computed. FIT-only PCA, the two-window scorer, strict CAL ranks and
the event evaluator are the unchanged D1/E0 functions. Annotations enter evaluation only after every score
exists, to select quiet blocks and match cues, and only aggregate tables are saved.
"""
import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfilt

from experiments.pca_ia_continuous import exposure_maxima, score_stream, summarize
from experiments.pca_ia_eegmmidb import (
    ALPHA, BLOCK_S, ENERGY_FLOOR, HORIZONS, POLICY, RATE, SPECTRAL_HOP_S,
    _design, _fit_frames, _ratio, assess, band_log_energy, calibrate, channel_indices, common_support,
    load_run, movement_cues, quiet_blocks, read_manifest, rest_intervals,
)
from jepadrift.pipelines import save_fair_csv

MONTAGE = ("C3..", "C4..", "Cz..", "C1..", "C2..", "Fc3.", "Fc4.", "Cp3.", "Cp4.")
FILTER_ORDER, BAND_HZ = 4, (8.0, 30.0)
SOS = butter(FILTER_ORDER, BAND_HZ, btype="bandpass", fs=RATE, output="sos")
TRANSIENT_S, WINDOW_S, HOP_S = 2.0, 1.0, SPECTRAL_HOP_S
SHRINKAGE, VARIANCE_FLOOR = 0.10, ENERGY_FLOOR
REFERENCE, STATISTIC, COMPARE_S, HEAD = "RAW", "TWO_WINDOW_MEAN", 1.0, 4
FAMILIES = ("LOG_DIAG", "SHAPE", "LOG_TRACE", "CENTRAL_ENERGY")
COMPARATOR_BANDS = (("CENTRAL", *BAND_HZ),)
ROLES, SEED_TAG = ("CAL", "HOLD", "EVAL"), 5
_N = len(MONTAGE)
CONDITION_BOUND = (1 - SHRINKAGE) * _N / SHRINKAGE + 1
COVARIANCE = (f"C_t = {1 - SHRINKAGE:g} S_t + {SHRINKAGE:g} max(tr(S_t)/{_N}, {VARIANCE_FLOOR:g} V^2) I, S_t the "
              f"window-demeaned 1/L sample covariance of the filtered montage; eigenvalues >= {SHRINKAGE:g} "
              f"tr(C_t)/{_N} > 0 and condition number <= {CONDITION_BOUND:g}. The floor binds only when "
              f"tr(S_t)/{_N} < {VARIANCE_FLOOR:g} V^2 and then breaks exact rescaling equivariance")
DEFINITIONS = {
    "LOG_DIAG": "log diag(C_t) in V^2",
    "SHAPE": (f"vech of logm(R^-1/2 (C_t/m_t) R^-1/2) with off-diagonal entries times sqrt(2), m_t = tr(C_t)/{_N} "
              "and R the arithmetic mean of FIT C_t/m_t: a whitened matrix-log map about a Euclidean FIT mean, "
              "unchanged by common positive rescaling while the floor is inactive"),
    "LOG_TRACE": f"log m_t = log(tr(C_t)/{_N}), the log trace up to the constant log {_N}",
    "CENTRAL_ENERGY": ("E0 band_log_energy [8,30) Hz RAW on the montage: periodic-Hann trailing 1 s crops of "
                       "unfiltered samples on the covariance grid after the same exclusion"),
}


def montage_indices(channels):
    """Indices of the nine prespecified EDF labels, each required verbatim and exactly once.

    The shared D1 normalizer must agree, so a label that collides after case folding or trailing-dot
    stripping (for example 'c3' beside 'C3..') is refused instead of silently resolved.
    """
    labels = [str(c) for c in channels]
    absent = [m for m in MONTAGE if labels.count(m) != 1]
    if absent:
        raise ValueError(f"cache lacks exact, unique montage labels {absent}")
    indices = [labels.index(m) for m in MONTAGE]
    if channel_indices(labels, MONTAGE) != indices:
        raise ValueError("montage labels disagree with the shared channel normalizer")
    return indices


def shrunk_covariance(windows):
    """Shrunk covariances of (window, channel, sample) blocks and whether the variance floor bound each."""
    w = np.asarray(windows, dtype=float)
    if w.ndim != 3 or w.shape[2] < 2 or not np.isfinite(w).all():
        raise ValueError("windows must be finite (window, channel, sample) blocks")
    centered = w - w.mean(axis=2, keepdims=True)
    sample = np.einsum("wit,wjt->wij", centered, centered) / w.shape[2]
    sample = 0.5 * (sample + sample.swapaxes(1, 2))
    variance = np.trace(sample, axis1=1, axis2=2) / w.shape[1]
    target = np.maximum(variance, VARIANCE_FLOOR)
    cov = (1 - SHRINKAGE) * sample + SHRINKAGE * target[:, None, None] * np.eye(w.shape[1])
    return cov, variance < VARIANCE_FLOOR


def covariance_windows(values, montage):
    """Times, shrunk covariances and floor flags of trailing 1 s windows of one causally filtered run.

    The run is its own container: the IIR filter starts from zero state at its first sample, so a window
    stamped at sample k depends on raw samples 0..k only; filter output before TRANSIENT_S is never read.
    """
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or not np.isfinite(x).all():
        raise ValueError("values must be finite sample-by-channel input")
    filtered = sosfilt(SOS, x[:, list(montage)], axis=0)
    crop, step, skip = (round(s * RATE) for s in (WINDOW_S, HOP_S, TRANSIENT_S))
    ends = np.arange(skip + crop - 1, len(filtered), step)
    n = filtered.shape[1]
    if not len(ends):
        return np.empty(0), np.empty((0, n, n)), np.empty(0, dtype=bool)
    windows = np.lib.stride_tricks.sliding_window_view(filtered, crop, axis=0)[ends - crop + 1]
    cov, floored = shrunk_covariance(windows)
    return ends / RATE, cov, floored


def central_energy(values, montage):
    """Matched comparator: E0 band_log_energy on the montage, trimmed by the same transient exclusion."""
    times, energy = band_log_energy(np.asarray(values, dtype=float)[:, list(montage)], HOP_S, "RAW",
                                    bands=COMPARATOR_BANDS)
    trim = round(TRANSIENT_S / HOP_S)
    return times[trim:], energy[trim:]


def mean_variance(cov):
    return np.trace(cov, axis1=1, axis2=2) / cov.shape[1]


def fit_reference(covariances):
    """Arithmetic mean of trace-normalized FIT covariances: symmetric positive definite with trace n."""
    stacked = np.concatenate([c / mean_variance(c)[:, None, None] for c in covariances])
    if not len(stacked):
        raise ValueError("FIT gives no covariance windows")
    reference = stacked.mean(axis=0)
    return 0.5 * (reference + reference.T)


def vech(matrices):
    """Row-major upper triangle with sqrt(2) off the diagonal, so the Euclidean norm is the Frobenius norm."""
    i, j = np.triu_indices(matrices.shape[-1])
    return matrices[..., i, j] * np.where(i == j, 1.0, math.sqrt(2))


def log_map(cov, reference):
    """vech(logm(R^-1/2 C R^-1/2)) per window, through symmetric eigendecompositions."""
    eig, vec = np.linalg.eigh(reference)
    if not (eig > 0).all():
        raise ValueError("the reference covariance must be positive definite")
    root = (vec / np.sqrt(eig)) @ vec.T
    whitened = root @ np.asarray(cov, dtype=float) @ root
    eig, vec = np.linalg.eigh(0.5 * (whitened + whitened.swapaxes(-1, -2)))
    if not (eig > 0).all():
        raise ValueError("whitened covariances must be positive definite")
    return vech((vec * np.log(eig)[..., None, :]) @ vec.swapaxes(-1, -2))


def arm_features(times, cov, reference, energy):
    """Label-free features of one run keyed (family, reference, hop), all on the covariance time grid."""
    energy_times, energy_values = energy
    if not np.array_equal(energy_times, times) or len(energy_values) != len(times):
        raise ValueError("the energy comparator must share the covariance windows and transient exclusion")
    scale = mean_variance(cov)
    values = {"LOG_DIAG": np.log(np.diagonal(cov, axis1=1, axis2=2)),
              "SHAPE": log_map(cov / scale[:, None, None], reference),
              "LOG_TRACE": np.log(scale)[:, None],
              "CENTRAL_ENERGY": np.asarray(energy_values, dtype=float)}
    return {(family, REFERENCE, HOP_S): (times, values[family]) for family in FAMILIES}


def feature_labels(family):
    names = [m.rstrip(".") for m in MONTAGE]
    if family == "SHAPE":
        i, j = np.triu_indices(len(names))
        return [f"LOGMAP:{names[a]}|{names[b]}" for a, b in zip(i, j)]
    return ["LOG_MEAN_VARIANCE"] if family == "LOG_TRACE" else [f"{family}:{c}" for c in names]


def score_arms(features, frames):
    """Two-window-mean scores keyed like E0 (family, reference, mask, hop, statistic, dimension).

    HEAD takes the first four FIT-PCA axes and FULL all axes; each run is one uninterrupted segment.
    """
    for (family, reference, p), (times, x) in features.items():
        center, scale, basis = frames[family, reference, p]
        y = ((x - center) / scale) @ basis
        masks = (("HEAD", HEAD), ("FULL", x.shape[1])) if x.shape[1] > HEAD else (("FULL", x.shape[1]),)
        for mask, d in masks:
            yield (family, reference, mask, p, STATISTIC, d), score_stream(
                [(times, y)], np.arange(d), STATISTIC, round(COMPARE_S / p), p)


def filter_residuals(seconds=60):
    """Zero-state impulse energy and step-response magnitude left after the fixed exclusion."""
    n, skip = round(seconds * RATE), round(TRANSIENT_S * RATE)
    impulse = sosfilt(SOS, np.r_[1.0, np.zeros(n - 1)])
    step = sosfilt(SOS, np.ones(n))
    return dict(impulse_energy_after_exclusion=float((impulse[skip:] ** 2).sum() / (impulse ** 2).sum()),
                step_residual_after_exclusion=float(np.abs(step[skip:]).max() / np.abs(step).max()))


def covariance_summary(cov, floored, reference):
    """Aggregate sanity: floor use, eigenvalue-to-scale ratio, conditioning, log scale and log-map norm."""
    if not len(cov):
        return dict(windows=0, floored_windows=0)
    eig, scale = np.linalg.eigvalsh(cov), mean_variance(cov)
    norm = np.linalg.norm(log_map(cov / scale[:, None, None], reference), axis=1)
    log_scale = np.log(scale)
    return dict(windows=len(cov), floored_windows=int(floored.sum()),
                min_eigen_over_mean_variance=float((eig[:, 0] / scale).min()),
                max_condition=float((eig[:, -1] / eig[:, 0]).max()), condition_bound=CONDITION_BOUND,
                log_mean_variance_min=float(log_scale.min()), log_mean_variance_median=float(np.median(log_scale)),
                log_mean_variance_max=float(log_scale.max()),
                log_map_norm_median=float(np.median(norm)), log_map_norm_max=float(norm.max()))


def design_row(reference, fit_windows):
    eig = np.linalg.eigvalsh(reference)
    lo, hi = BAND_HZ
    return dict(cohort="HISTORICAL_FIXED_D1_SPLIT", claim="EXPLORATORY",
                montage=";".join(m.rstrip(".") for m in MONTAGE), montage_labels=";".join(MONTAGE),
                channel_reference=REFERENCE,
                filter=(f"Butterworth bandpass design order {FILTER_ORDER} [{lo:g},{hi:g}] Hz as {len(SOS)} SOS; "
                        "sosfilt from zero state, forward only"),
                transient_exclusion_s=TRANSIENT_S, window_s=WINDOW_S, hop_s=HOP_S, stamp="LAST_SAMPLE",
                **filter_residuals(), covariance=COVARIANCE, shrinkage=SHRINKAGE, variance_floor_v2=VARIANCE_FLOOR,
                condition_bound=CONDITION_BOUND,
                reference_definition="arithmetic mean of FIT C_t/m_t; Euclidean, not a Riemannian or geometric mean",
                reference_fit_windows=fit_windows, reference_min_eigen=float(eig[0]),
                reference_max_eigen=float(eig[-1]), statistic=STATISTIC, compare_s=COMPARE_S, head=HEAD,
                alpha=ALPHA, policy=POLICY.name, horizons_s=";".join(f"{h:g}" for h in HORIZONS),
                labels_used="AFTER_SCORING_FOR_QUIET_BLOCKS_AND_CUE_MATCHING_ONLY",
                timing_references="uniform and circular within-run draws at observed alarm counts, one seed per run")


def evaluate(root, out):
    """Validate the 72 historical runs, fit FIT-only reference and frames, score, then label and save."""
    entries, channels = read_manifest(root)
    montage = montage_indices(channels)
    windows, annotations = [], {}
    for entry in entries:
        record, ann = load_run(entry, channels)
        annotations[entry] = ann
        windows.append((entry, *covariance_windows(record.values, montage), central_energy(record.values, montage)))
    fit_covs = [cov for e, _, cov, _, _ in windows if e.role == "FIT"]
    reference = fit_reference(fit_covs)
    runs = [(e, None, arm_features(times, cov, reference, energy)) for e, times, cov, _, energy in windows]
    frames, fit_rows = _fit_frames(runs, lambda k: dict(
        family=k[0], reference=k[1], resolution_s=k[2], columns=len(feature_labels(k[0])),
        definition=DEFINITIONS[k[0]], labels=";".join(feature_labels(k[0]))))
    scored = {e: common_support(dict(score_arms(f, frames))) for e, _, f in runs if e.role in ROLES}

    full = round(BLOCK_S / HOP_S)
    cal = {}
    for e, arms in scored.items():
        if e.role == "CAL":
            blocks = quiet_blocks(e.rows, HOP_S, rest_intervals(annotations[e]))
            for key, s in arms.items():
                maxima, counts = exposure_maxima(s.times, s.score, blocks)
                cal.setdefault(key, []).extend((e.subject, m) for m in maxima[counts == full])
    cutoffs = {key: calibrate(items, ALPHA) for key, items in cal.items()}
    risk, events = {}, {}
    for e, arms in scored.items():
        if e.role == "CAL":
            continue
        for key, s in arms.items():
            seed = np.random.SeedSequence(20261220, spawn_key=(SEED_TAG, e.subject, e.run))
            counts, matched = assess(s, cutoffs[key]["cutoff"], annotations[e], e.rows, HOP_S,
                                     rng=np.random.default_rng(seed), comparison=True)
            risk.setdefault((e.role, key), {}).setdefault(e.subject, []).append(counts)
            for h, row in matched.items():
                events.setdefault((e.role, key, h), {}).setdefault(e.subject, []).append(row)

    def design(role, key, scope, subjects):
        return dict(role=role, **_design(key), policy=POLICY.name, **cutoffs[key], scope=scope, subjects=subjects)

    def scopes(by_subject):
        yield "ALL", len(by_subject), [r for rows in by_subject.values() for r in rows]
        for subject, rows in sorted(by_subject.items()):
            yield f"S{subject:03d}", 1, rows

    risk_rows, event_rows, support_rows, covariance_rows = [], [], [], []
    for (role, key), by_subject in risk.items():
        for scope, subjects, rows in scopes(by_subject):
            total = {k: sum(r[k] for r in rows) for k in rows[0]}
            blocks = total["quiet_blocks"]
            risk_rows.append(dict(**design(role, key, scope, subjects), **total,
                                  quiet_scored_s=total["quiet_rows"] * HOP_S,
                                  block_risk=_ratio(total["quiet_blocks_above"], blocks),
                                  block_alarm_rate=_ratio(total["quiet_blocks_with_alarms"], blocks),
                                  quiet_occupancy=_ratio(total["quiet_rows_above"], total["quiet_rows"])))
    for (role, key, _), by_subject in events.items():
        for scope, subjects, rows in scopes(by_subject):
            event_rows.append(dict(**design(role, key, scope, subjects), **summarize(rows)))
    for role in ROLES:
        streams = [(e, next(iter(arms.values()))) for e, arms in scored.items() if e.role == role]
        first = [s.times[0] for _, s in streams if len(s.times)]
        ready = [s.times[s.supported][0] for _, s in streams if s.supported.any()]
        supported = sum(int(s.supported.sum()) for _, s in streams)
        support_rows.append(dict(
            role=role, runs=len(streams), subjects=len({e.subject for e, _ in streams}),
            arms=len(next(iter(scored.values()))), common_support="VERIFIED_PER_RUN",
            windows=sum(len(s.times) for _, s in streams), supported_windows=supported,
            first_window_s_min=min(first, default=math.nan), first_window_s_max=max(first, default=math.nan),
            first_supported_s_min=min(ready, default=math.nan), first_supported_s_max=max(ready, default=math.nan),
            supported_s=supported * HOP_S, elapsed_s=sum(e.rows for e, _ in streams) / RATE,
            cues_after_rest=sum(len(movement_cues(annotations[e])) for e, _ in streams)))
    for role in ("FIT", "DEV", *ROLES):
        picked = [(cov, floored) for e, _, cov, floored, _ in windows if e.role == role]
        covariance_rows.append(dict(role=role, runs=len(picked), **covariance_summary(
            np.concatenate([c for c, _ in picked]), np.concatenate([f for _, f in picked]), reference)))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tables = (("design", [design_row(reference, sum(len(c) for c in fit_covs))]), ("fit", fit_rows),
              ("support", support_rows), ("covariance", covariance_rows), ("quiet_risk", risk_rows),
              ("events", event_rows))
    for name, rows in tables:
        save_fair_csv(pd.DataFrame(rows), out / f"eegmmidb_e2_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="E2 causal central-montage EEG covariance and shape (exploratory).")
    parser.add_argument("cache", type=Path, help="historical converted EEGMMIDB v1.0.0 cache root with READY.json")
    parser.add_argument("out", type=Path, help="output directory for aggregate CSVs")
    args = parser.parse_args()
    evaluate(args.cache, args.out)


if __name__ == "__main__":
    main()
