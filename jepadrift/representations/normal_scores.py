"""Frozen marginal normal scores: TRAIN empirical CDF, fixed tail clipping, normal quantile.

For a query value x in a column with n TRAIN rows, left = #{train < x} and right = #{train <= x}:
    u = (left + right) / (2 * n),  z = ndtri(clip(u, 0.5 / n, 1 - 0.5 / n)).
The clip acts on the integer left + right, to [1, 2n - 1]: the same rule, without rounding at the limits.

Clipping counts are strict: u equal to a limit is not counted. As u is a multiple of 1 / (2n), the counted
entries are exactly those strictly below the TRAIN minimum (lower) or strictly above its maximum (upper).
A constant TRAIN column maps its constant to 0 and any other value to the clipped limit on its side.
An empty (0, d) query gives a (0, d) output and zero counts.

Out-of-range values saturate at +/- ndtri(1 - 0.5 / n), so their magnitude is lost. This is a marginal baseline
inspired by nonparanormal normal scores, not a graphical-lasso reproduction; it uses no known source map.
"""
from dataclasses import dataclass

import numpy as np
from scipy.special import ndtri


def _matrix(a, name):
    """Float64 copy of a finite real numeric matrix; integers beyond 2**53 are rounded by the conversion."""
    if not isinstance(a, np.ndarray) or isinstance(a, np.ma.MaskedArray):
        raise TypeError(f"{name} must be an unmasked numpy array, got {type(a).__name__}")
    if a.ndim != 2 or a.dtype.kind not in "iuf":
        raise ValueError(f"{name} must be a 2-D real numeric matrix, got ndim={a.ndim}, dtype={a.dtype}")
    a = np.array(a, dtype=np.float64, order="F")
    if not np.isfinite(a).all():
        raise ValueError(f"{name} has non-finite values")
    return a


@dataclass(frozen=True, eq=False)
class NormalScores:
    """Transformed matrix z (m, d) and per-column strict clipping counts (d,)."""

    z: np.ndarray
    lower_clipped: np.ndarray
    upper_clipped: np.ndarray


@dataclass(frozen=True, eq=False)
class NormalScoreTransform:
    """Frozen transform; build it with fit_normal_scores. sorted_train is the read-only (n, d) fitted state."""

    sorted_train: np.ndarray

    def transform(self, X):
        """Score the rows of X (m, d), columns in TRAIN order, against the fixed TRAIN columns; returns NormalScores."""
        X = _matrix(X, "X")
        n, d = self.sorted_train.shape
        if X.shape[1] != d:
            raise ValueError(f"X must have {d} columns, got {X.shape[1]}")
        ranks = np.empty(X.shape, dtype=np.int64)
        for j in range(d):
            column = self.sorted_train[:, j]
            ranks[:, j] = np.searchsorted(column, X[:, j], side="left") + np.searchsorted(column, X[:, j], side="right")
        return NormalScores(z=ndtri(np.clip(ranks, 1, 2 * n - 1) / (2 * n)),
                            lower_clipped=np.count_nonzero(ranks == 0, axis=0),
                            upper_clipped=np.count_nonzero(ranks == 2 * n, axis=0))


def fit_normal_scores(train):
    """Fit on the TRAIN matrix (n >= 2 rows, d >= 1 columns) only; later changes to train do not reach the state."""
    train = _matrix(train, "train")
    if train.shape[0] < 2 or train.shape[1] < 1:
        raise ValueError(f"train needs at least 2 rows and 1 column, got {train.shape}")
    train.sort(axis=0)
    snapshot = np.frombuffer(train.tobytes(order="F"), dtype=np.float64).reshape(train.shape, order="F")
    return NormalScoreTransform(snapshot)
