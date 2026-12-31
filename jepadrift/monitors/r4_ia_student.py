from __future__ import annotations

import itertools
import math
from typing import NamedTuple

import numpy as np

ARMS = ("marginal", "conditional", "gaussian")
X_DIM = 4
V_DIM = 16
PATH_DIM = X_DIM + V_DIM
DF = 7.0
NOISE_SCALE = 5.0
COMPONENT_MAGNITUDE = math.sqrt(0.5 / X_DIM)

_SIGNS = np.array(list(itertools.product((-1.0, 1.0), repeat=X_DIM)))
_SIGNS.setflags(write=False)
N_PATTERNS = _SIGNS.shape[0]


class Crossings(NamedTuple):
    """First crossings and maxima; every array has shape (arm, path)."""

    times: np.ndarray
    hits: np.ndarray
    maxima: np.ndarray


def _require_float64(name: str, value: np.ndarray, ndim: int) -> np.ndarray:
    if not isinstance(value, np.ndarray) or isinstance(value, np.ma.MaskedArray):
        raise ValueError(f"{name} must be an unmasked NumPy array")
    if value.dtype != np.float64:
        raise ValueError(f"{name} must have dtype float64")
    if value.ndim != ndim or value.size == 0:
        raise ValueError(f"{name} must be nonempty with {ndim} dimensions")
    if not np.isfinite(value).all():
        raise ValueError(f"{name} must be finite")
    return np.asarray(value)


def candidate_patterns(component_magnitude: float = COMPONENT_MAGNITUDE) -> np.ndarray:
    """Return the 16 candidate shifts of X; zero magnitude is the null fixture."""
    if not isinstance(component_magnitude, float):
        raise ValueError("component_magnitude must be a float")
    if not (
        component_magnitude >= 0.0
        and math.isfinite(X_DIM * component_magnitude * component_magnitude)
    ):
        raise ValueError("component_magnitude must be nonnegative with finite square")
    return component_magnitude * _SIGNS


def _sum_of_squares(block: np.ndarray) -> np.ndarray:
    total = block[:, 0] * block[:, 0]
    for j in range(1, block.shape[1]):
        total = total + block[:, j] * block[:, j]
    return total


def _increments(day: np.ndarray, patterns: np.ndarray) -> np.ndarray:
    x = day[:, :X_DIM]
    x_sq = _sum_of_squares(x)
    v_sq = _sum_of_squares(day[:, X_DIM:])
    theta_sq = _sum_of_squares(patterns)
    projection = np.multiply.outer(x[:, 0], patterns[:, 0])
    for j in range(1, X_DIM):
        projection = projection + np.multiply.outer(x[:, j], patterns[:, j])

    shift = theta_sq - 2.0 * projection
    marginal_base = NOISE_SCALE + x_sq
    conditional_base = NOISE_SCALE + v_sq + x_sq
    increments = np.empty((len(ARMS), day.shape[0], N_PATTERNS))
    increments[0] = -0.5 * (DF + X_DIM) * np.log1p(shift / marginal_base[:, None])
    increments[1] = -0.5 * (DF + PATH_DIM) * np.log1p(shift / conditional_base[:, None])
    increments[2] = projection - 0.5 * theta_sq
    if not (np.isfinite(conditional_base).all() and np.isfinite(increments).all()):
        raise ValueError("inputs overflow float64 likelihood arithmetic")
    return increments


def _log_mean_exp(cumulative: np.ndarray) -> np.ndarray:
    peak = cumulative.max(axis=1)
    weights = np.exp(cumulative - peak[:, None])
    total = weights[:, 0]
    for k in range(1, N_PATTERNS):
        total = total + weights[:, k]
    return peak + np.log(total / N_PATTERNS)


def pattern_increments(
    day: np.ndarray, component_magnitude: float = COMPONENT_MAGNITUDE
) -> np.ndarray:
    """Map one day, shape (path, 20), to increments, shape (arm, path, pattern)."""
    day = _require_float64("day", day, 2)
    if day.shape[1] != PATH_DIM:
        raise ValueError(f"day must have {PATH_DIM} coordinates")
    patterns = candidate_patterns(component_magnitude)
    with np.errstate(all="ignore"):
        return _increments(np.array(day, order="C"), patterns)


def score_paths(
    paths: np.ndarray, component_magnitude: float = COMPONENT_MAGNITUDE
) -> np.ndarray:
    """Map paths (path, day, 20) to known-start mixture scores (arm, path, day)."""
    paths = _require_float64("paths", paths, 3)
    if paths.shape[2] != PATH_DIM:
        raise ValueError(f"paths must have {PATH_DIM} coordinates")
    patterns = candidate_patterns(component_magnitude)
    n_paths, horizon, _ = paths.shape
    cumulative = np.zeros((len(ARMS), n_paths, N_PATTERNS))
    scores = np.empty((len(ARMS), n_paths, horizon))
    with np.errstate(all="ignore"):
        for t in range(horizon):
            day = np.array(paths[:, t, :], order="C")
            cumulative = cumulative + _increments(day, patterns)
            for arm in range(len(ARMS)):
                scores[arm, :, t] = _log_mean_exp(cumulative[arm])
    if not np.isfinite(scores).all():
        raise ValueError("inputs overflow float64 likelihood arithmetic")
    return scores


def first_crossings(scores: np.ndarray, cutoffs: np.ndarray) -> Crossings:
    """Return each arm\'s first strict crossing and horizon maximum."""
    scores = _require_float64("scores", scores, 3)
    cutoffs = _require_float64("cutoffs", cutoffs, 1)
    if scores.shape[0] != len(ARMS) or cutoffs.shape != (len(ARMS),):
        raise ValueError(f"scores and cutoffs must each have {len(ARMS)} arms")
    crossed = scores > cutoffs[:, None, None]
    hits = crossed.any(axis=2)
    first = crossed.argmax(axis=2) + 1
    times = np.where(hits, first, scores.shape[2]).astype(np.int64)
    return Crossings(times=times, hits=hits, maxima=scores.max(axis=2))
