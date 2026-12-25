"""Y2 conditional score and evaluation kernel on frozen representations, with no head fitting.

Shapes, with T = 375 ticks and d representation columns:
fit_kernel(kind, role, *, representation=None, labels=None, probabilities=None) -> Kernel, from
    NORM rows (n, d), labels (n,) and NullProbabilities of values (n,).
conditional_scores(kernel, *, representation=None, labels=None, probabilities=None)
    -> scores (n, T), status (n,), from paths (n, T, d), (n, T) and (n, T).
oracle_scores(labels, p0, p1) -> scores (n, T), status (n,), from three (n, T) arrays.
calibrate_scores(scores {stratum: (n, T)}, bases (n,), *, role, alpha) -> R0 Threshold.
hold_risk(hits {stratum: (n,)}, bases (n,), *, role) -> {stratum: report}.
pair_gate(x_null, x_alt, score_null, score_alt) -> PairGate, from (n, T, d) X and (n, T) scores.
alt_report(hits (n,), bases (n,), gate, *, role) -> ENDPOINTS means and useful-alarm delay.
alt_contrast(left, right, bases, gate, *, role, endpoint="loss") -> mean left - right, SEM, deff.

Rows: SCALAR is Y - p, VECTOR is [1, B] * (Y - p), and X_ONLY is B and refuses labels. B is
clip(standardized Z, -3, 3) / 3 over the columns that vary in NORM, so multipliers and products
lie in [-1, 1]. NORM fits the scaling of Z, then that of the rows; the R0 mean bank scores them.

Arms: FROZEN is VECTOR on encoder output, raw is VECTOR on raw X, scalar is SCALAR, and the
negative control is X_ONLY on raw X. All score the same paths and labels, and every arm and the
oracle goes through calibrate_scores, then first_alarms from R0. With a shared predictor all
arms get one NullProbabilities; with joint predictors each arm gets its own source name. A
kernel refuses a source other than the one it was fitted with.

Failure: a nonfinite representation row or a NaN probability marks its path NONFINITE, with NaN
scores from that tick on. R0 also fails a path whose rows stay unchanged for 31 ticks. Malformed
shapes, labels and probabilities raise ValueError, as does anything nonfinite in NORM.

Oracle: a privileged CUSUM that knows p0 and p1 at the current X from tick 1, but not the onset.

Limits: roles, causality and sources are declared by the caller; arrays cannot prove them. The
rank cutoff bounds risk over 375 ticks only and is not anytime valid. SEM uses deff = 1 for one
difference per independent base, and is None for one base or when all differences are equal.
Delay averages useful alarms only and is WITHHELD without one; capped loss covers every base.
"""
import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from experiments.jepa_cond.audit_metrics import paired_contrast, rank_boundary
from experiments.masked_night_data import ALT, CAL, HOLD, NORM, TICKS
from experiments.masked_night_monitor import (
    ALPHAS, FIRST_TICK, INVALID, MEAN_BANK, OK, STRATA, Reference, Threshold, _checked_hits,
    _numeric, _require_role, alarm_outcomes, fit_reference, score_paths)
from jepadrift.monitors.cusum import cusum_trajectory_vec

SCALAR, VECTOR, X_ONLY = "SCALAR", "VECTOR", "X_ONLY"
INPUTS = {SCALAR: (False, True, True), VECTOR: (True, True, True), X_ONLY: (True, False, False)}
ENDPOINTS = ("loss", "useful", "prealarm", "late", "no_alarm")
WITHHELD = "WITHHELD"
CLIP, DEFF = 3.0, 1.0


@dataclass(frozen=True, eq=False)
class NullProbabilities:
    """Precomputed causal P(Y = 1 | X) under the null, with the name of its predictor."""
    source: str
    values: np.ndarray


@dataclass(frozen=True, eq=False)
class Kernel:
    """NORM scaling of the representation and of the score rows; None where a kind has no part."""
    kind: str
    source: Optional[str]
    feature: Optional[Reference]
    score: Reference


@dataclass(frozen=True)
class PairGate:
    """Positions of twins whose X or X-only scores are not identical and finite, for one cell."""
    n_base: int
    x_failed: tuple
    score_failed: tuple

    @property
    def valid(self):
        """True if every twin passed; one failure withholds the whole cell."""
        return not (self.x_failed or self.score_failed)


def _check_inputs(kind, *inputs):
    if kind not in INPUTS:
        raise ValueError(f"unknown kind {kind!r}, expected one of {tuple(INPUTS)}")
    given = tuple(value is not None for value in inputs)
    if given != INPUTS[kind]:
        raise ValueError(f"{kind} takes (representation, labels, probabilities) as "
                         f"{INPUTS[kind]}, got {given}")


def _labels(labels):
    y = np.asarray(labels)
    if y.size == 0 or y.dtype.kind not in "biu" or not ((y == 0) | (y == 1)).all():
        raise ValueError("labels must be nonempty integers in {0, 1}")
    return y


def _residual(labels, probabilities):
    y, p = _labels(labels), np.asarray(probabilities.values)
    if p.shape != y.shape or p.dtype.kind != "f" or ((p < 0.0) | (p > 1.0)).any():
        raise ValueError("null probabilities must be floats in [0, 1], or NaN, one per label")
    return y.astype(np.float64) - p


def bounded_features(reference, representation):
    """Map (..., d) rows to clip(standardized Z, -3, 3) / 3, NaN where a row is nonfinite."""
    rows = np.asarray(representation)
    if rows.ndim < 2 or rows.dtype.kind not in "iuf" or rows.shape[-1] != reference.active.size:
        raise ValueError(f"representation needs {reference.active.size} numeric columns")
    finite = np.isfinite(rows).all(axis=-1, keepdims=True)
    with np.errstate(over="ignore", invalid="ignore"):
        z = (rows[..., reference.active].astype(np.float64) - reference.center) / reference.scale
    return np.where(finite, np.clip(z, -CLIP, CLIP) / CLIP, np.nan)


def score_rows(kind, feature, representation, labels, probabilities):
    """Return the (..., k) rows of one kind: Y - p, [1, B] * (Y - p), or B without labels."""
    _check_inputs(kind, representation, labels, probabilities)
    if kind == X_ONLY:
        return bounded_features(feature, representation)
    residual = _residual(labels, probabilities)[..., None]
    if kind == SCALAR:
        return residual
    bounded = bounded_features(feature, representation)
    if bounded.shape[:-1] != residual.shape[:-1]:
        raise ValueError("representation, labels and probabilities must cover the same rows")
    return residual * np.concatenate([np.ones_like(residual), bounded], axis=-1)


def _fit_active(name, rows, role):
    reference = fit_reference(rows, role)
    if not reference.active.any():
        raise ValueError(f"every column of the {name} is constant in {NORM}")
    return reference


def fit_kernel(kind, role, *, representation=None, labels=None, probabilities=None):
    """Fit the representation and score-row scaling on independent null NORM rows."""
    _require_role(role, NORM)
    _check_inputs(kind, representation, labels, probabilities)
    has_features = representation is not None
    feature = _fit_active("representation", representation, role) if has_features else None
    rows = score_rows(kind, feature, representation, labels, probabilities)
    source = None if probabilities is None else probabilities.source
    return Kernel(kind, source, feature, _fit_active("score rows", rows, role))


def conditional_scores(kernel, *, representation=None, labels=None, probabilities=None):
    """Return (n, 375) causal mean-bank scores, NaN from the first failure, and (n,) status."""
    rows = score_rows(kernel.kind, kernel.feature, representation, labels, probabilities)
    if probabilities is not None and probabilities.source != kernel.source:
        raise ValueError(f"kernel was fitted with probabilities from {kernel.source!r}, "
                         f"got {probabilities.source!r}")
    if rows.ndim != 3 or rows.shape[1] != TICKS:
        raise ValueError(f"paths must cover exactly {TICKS} ticks, got row shape {rows.shape}")
    scores, status = score_paths(kernel.score, rows)
    return scores[MEAN_BANK], status


def oracle_increments(labels, p0, p1):
    """Return log P1(Y | X) - log P0(Y | X) per tick, from generator probabilities."""
    y, p0, p1 = _labels(labels), np.asarray(p0), np.asarray(p1)
    for p in (p0, p1):
        if p.shape != y.shape or p.dtype.kind != "f" or not ((p > 0.0) & (p < 1.0)).all():
            raise ValueError("oracle probabilities must be floats in (0, 1), one per label")
    p0, p1 = p0.astype(np.float64), p1.astype(np.float64)
    return np.where(y == 1, np.log(p1) - np.log(p0), np.log1p(-p1) - np.log1p(-p0))


def oracle_scores(labels, p0, p1):
    """Return (n, 375) zero-floor CUSUM scores from tick 1, -inf before tick 65, and status."""
    increments = oracle_increments(labels, p0, p1)
    if increments.ndim != 2 or increments.shape[1] != TICKS:
        raise ValueError(f"paths must cover exactly {TICKS} ticks, got {increments.shape}")
    scores = cusum_trajectory_vec(increments, 0.0)
    scores[:, :FIRST_TICK - 1] = -np.inf
    return scores, np.full(len(scores), OK)


def _checked_bases(bases):
    bases = np.asarray(bases)
    if bases.ndim != 1 or bases.size == 0 or len(np.unique(bases)) != len(bases):
        raise ValueError("bases must be a nonempty vector of unique independent base ids")
    return bases


def _cohort(values, bases, ndim):
    bases = _checked_bases(bases)
    if not values or not set(values) <= set(STRATA):
        raise ValueError(f"expected one or more strata of {STRATA}, got {tuple(values)}")
    arrays = {stratum: _numeric(stratum, values[stratum], ndim) for stratum in values}
    if any(len(array) != len(bases) for array in arrays.values()):
        raise ValueError("every stratum needs one entry per base, in the order of bases")
    return arrays


def _clocked_hits(hits):
    hits = _checked_hits(hits, TICKS)
    if ((hits > 0) & (hits < FIRST_TICK)).any():
        raise ValueError(f"no alarm is possible before tick {FIRST_TICK}")
    return hits


def _on_clock(scores):
    warmup, eligible = np.split(scores, [FIRST_TICK - 1], axis=1)
    return np.isneginf(warmup).all(axis=1) & np.isfinite(eligible).all(axis=1)


def calibrate_scores(scores, bases, *, role, alpha):
    """Return the strict rank cutoff of CAL path maxima, the largest over the supplied strata."""
    _require_role(role, CAL)
    if alpha not in ALPHAS:
        raise ValueError(f"alpha must be one of {ALPHAS}, got {alpha!r}")
    boundaries = {}
    for stratum, paths in _cohort(scores, bases, 2).items():
        if paths.shape[1] != TICKS or not _on_clock(paths).all():
            raise ValueError(f"{stratum} needs {TICKS} ticks, -inf before tick {FIRST_TICK} and "
                             "finite from it on")
        maxima = paths.max(axis=1)
        boundaries[stratum], level = rank_boundary(maxima, alpha)
        if maxima.min() == maxima.max():
            raise ValueError(f"{stratum} CAL maxima are all identical, no threshold is defined")
    boundary = max(boundaries.values())
    binding = tuple(stratum for stratum in boundaries if boundaries[stratum] == boundary)
    return Threshold(boundary, alpha, level, binding, boundaries, len(maxima), TICKS)


def hold_risk(hits, bases, *, role):
    """Return HOLD alarm risk over 375 ticks per stratum, None if any of its hits is INVALID."""
    _require_role(role, HOLD)
    report = {}
    for stratum, values in _cohort(hits, bases, 1).items():
        values = _clocked_hits(values)
        n_alarm, n_invalid = int((values > 0).sum()), int((values == INVALID).sum())
        report[stratum] = {"n_base": len(values), "n_alarm": n_alarm, "n_invalid": n_invalid,
                           "risk": None if n_invalid else n_alarm / len(values)}
    return report


def pair_gate(x_null, x_alt, score_null, score_alt):
    """Check that raw X is finite and equal, and separate X-only scores equal and on clock."""
    x = [_numeric("twin X", values, 3) for values in (x_null, x_alt)]
    scores = [_numeric("X-only scores", values, 2) for values in (score_null, score_alt)]
    clock = x[0].shape[:2]
    if x[0].shape != x[1].shape or clock[1] != TICKS or any(s.shape != clock for s in scores):
        raise ValueError(f"twins need equal (n, {TICKS}, d) X and (n, {TICKS}) scores")
    if np.shares_memory(*scores):
        raise ValueError("score each twin separately, shared scores make the check vacuous")
    x_equal = (np.isfinite(x[0]) & (x[0] == x[1])).all(axis=(1, 2))
    score_equal = (scores[0] == scores[1]).all(axis=1) & _on_clock(scores[0])
    return PairGate(len(x_equal), tuple(np.flatnonzero(~x_equal).tolist()),
                    tuple(np.flatnonzero(~score_equal).tolist()))


def _alt_outcomes(hits, bases, gate, role):
    _require_role(role, ALT)
    hits, bases = _clocked_hits(hits), _checked_bases(bases)
    if hits.shape != bases.shape or gate.n_base != len(bases):
        raise ValueError("hits, bases and gate must cover the same independent bases")
    return alarm_outcomes(hits)


def alt_report(hits, bases, gate, *, role):
    """Return ALT endpoint means and useful-alarm mean delay, or None where withheld."""
    outcome = _alt_outcomes(hits, bases, gate, role)
    n_invalid = int(outcome["invalid"].sum())
    usable = gate.valid and not n_invalid
    means = {name: float(outcome[name].mean()) if usable else None for name in ENDPOINTS}
    useful = outcome["useful"]
    delay = float(outcome["delay"][useful].mean()) if usable and useful.any() else None
    return {"status": OK if usable else WITHHELD, "n_base": gate.n_base,
            "n_invalid": n_invalid, **means, "delay": delay,
            "delay_status": WITHHELD if delay is None else OK}


def alt_contrast(left, right, bases, gate, *, role, endpoint="loss"):
    """Return the mean left - right endpoint of two arms' ALT hits, one difference per base."""
    if endpoint not in ENDPOINTS:
        raise ValueError(f"endpoint must be one of {ENDPOINTS}, got {endpoint!r}")
    arms = [_alt_outcomes(hits, bases, gate, role) for hits in (left, right)]
    n_invalid = int((arms[0]["invalid"] | arms[1]["invalid"]).sum())
    usable = gate.valid and not n_invalid
    delta = sem = None
    if usable and gate.n_base == 1:
        delta = float(arms[0][endpoint][0]) - float(arms[1][endpoint][0])
    elif usable:
        contrast = paired_contrast(arms[0][endpoint], arms[1][endpoint])
        delta, sem = contrast["delta"], contrast["se"]
        sem = None if sem is None else math.sqrt(DEFF) * sem
    return {"status": OK if usable else WITHHELD, "endpoint": endpoint, "n_base": gate.n_base,
            "n_invalid": n_invalid, "delta": delta, "sem": sem, "deff": DEFF}
