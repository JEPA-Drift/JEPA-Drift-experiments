"""C0 linear representation controls for the masked-night experiments, NumPy only.

Contract: fit_raw, fit_pca and fit_masked_ridge take observed (n, 64) PRETRAIN rows and
return a frozen LinearEncoder. Its transform maps (m, 64) rows to (m, 64) for RAW and to
(m, dim) otherwise, with dim 4 or 8. The role is declared by the caller, not inferred.

Standardization: every method uses the PRETRAIN mean and population SD. A column that is
constant on PRETRAIN gets gain 0, so it maps to 0 on every later row.

Ridge: with Z the n standardized PRETRAIN rows, group g is predicted from its complement c
by minimizing ||Z_g - Z_c B||^2 / n + ridge ||B||^2. Hence B = (R_cc + ridge I)^-1 R_cg for
the PRETRAIN correlation matrix R, and ridge is in units of one standardized variance.

Compression: unwhitened PCA of the concatenated predictions, which have PRETRAIN mean 0.
Signs make the largest loading of each component positive. Each forecast block excludes its
own group; the compressed coordinates mix blocks, so they can depend on every column.

Rank: singular values at or below RANK_RTOL times the reference scale are dropped. Output
columns beyond the retained rank are exactly 0, and rank counts the directions kept.
"""
import math
from dataclasses import dataclass, field

import numpy as np

from experiments.masked_night_data import GROUPS, N_VIEWS, OBS_DIM, PRETRAIN

RAW, PCA, MASKED_RIDGE = "RAW", "PCA", "MASKED_RIDGE"
DIMS = (4, 8)
CONSTANT_RTOL, RANK_RTOL = 1e-10, 1e-8


@dataclass(frozen=True, eq=False)
class LinearEncoder:
    """Frozen PRETRAIN fit: rows map to ((rows - mean) * gain) @ weights."""
    method: str
    rank: int
    mean: np.ndarray = field(repr=False)
    gain: np.ndarray = field(repr=False)
    weights: np.ndarray = field(repr=False)
    ridge: float = None
    groups: tuple = None
    group_weights: np.ndarray = field(default=None, repr=False)

    def __post_init__(self):
        for array in (self.mean, self.gain, self.weights, self.group_weights):
            if array is not None:
                array.setflags(write=False)

    def transform(self, rows):
        """Representation of observed rows, float64 (m, 64) for RAW or (m, dim)."""
        return self._apply(rows, self.weights)

    def forecast(self, rows):
        """Masked predictions of the standardized groups, (m, 48) in concatenated group order."""
        if self.group_weights is None:
            raise ValueError(f"{self.method} has no masked-group forecast")
        return self._apply(rows, self.group_weights)

    def _apply(self, rows, weights):
        rows = _check_rows(rows)
        with np.errstate(over="ignore", invalid="ignore"):
            out = ((rows - self.mean) * self.gain) @ weights
        if not np.isfinite(out).all():
            raise ValueError("rows are too large for the fitted standardization")
        return out


def _check_rows(rows):
    rows = np.asarray(rows)
    if rows.dtype.kind not in "fiu":
        raise ValueError(f"rows must be real numeric, got dtype {rows.dtype}")
    if rows.ndim != 2 or rows.shape[1] != OBS_DIM:
        raise ValueError(f"rows must have shape (n, {OBS_DIM}), got {rows.shape}")
    rows = rows.astype(np.float64)
    if not np.isfinite(rows).all():
        raise ValueError("rows must be finite")
    return rows


def _check_dim(dim):
    if not isinstance(dim, (int, np.integer)) or dim not in DIMS:
        raise ValueError(f"dim must be one of {DIMS}, got {dim!r}")
    return int(dim)


def _check_ridge(ridge):
    numeric = (int, float, np.integer, np.floating)
    if isinstance(ridge, bool) or not isinstance(ridge, numeric) or not 0 < ridge < math.inf:
        raise ValueError(f"ridge must be a positive finite number, got {ridge!r}")
    return float(ridge)


def _check_groups(groups):
    try:
        groups = tuple(tuple(group) for group in groups)
    except TypeError:
        raise ValueError("groups must be a sequence of column sequences") from None
    columns = [column for group in groups for column in group]
    if len(groups) != N_VIEWS or not all(groups):
        raise ValueError(f"groups must hold {N_VIEWS} nonempty views")
    if any(isinstance(c, bool) or not isinstance(c, (int, np.integer)) for c in columns):
        raise ValueError("group columns must be integers")
    if len(set(columns)) != len(columns) or not 0 <= min(columns) <= max(columns) < OBS_DIM:
        raise ValueError(f"group columns must be distinct and lie in [0, {OBS_DIM})")
    return tuple(tuple(int(c) for c in group) for group in groups)


def _prepare(rows, role):
    """PRETRAIN mean, gain and a root with root' root equal to the correlation matrix."""
    if role != PRETRAIN:
        raise ValueError(f"representations are fitted on {PRETRAIN} rows only, got {role!r}")
    rows = _check_rows(rows)
    if len(rows) < 2:
        raise ValueError("fitting needs at least two rows")
    with np.errstate(over="ignore", invalid="ignore"):
        mean, scale, spread = rows.mean(axis=0), rows.std(axis=0), np.ptp(rows, axis=0)
    if not (np.isfinite(mean).all() and np.isfinite(scale).all()):
        raise ValueError("rows are too large to standardize")
    live = (scale > 0) & (spread > CONSTANT_RTOL * np.abs(rows).max(axis=0))
    gain = np.divide(1.0, scale, out=np.zeros(OBS_DIM), where=live)
    standardized = (rows - mean) * gain
    return mean, gain, np.linalg.qr(standardized / math.sqrt(len(rows)), mode="r")


def _svd(matrix, reference):
    """Thin SVD without the directions that are numerically zero."""
    u, s, vt = np.linalg.svd(matrix, full_matrices=False)
    keep = s > RANK_RTOL * max(s[0], reference)
    return u[:, keep], s[keep], vt[keep]


def _principal(matrix, dim, reference):
    """Sign-fixed loadings (columns, dim), zero beyond the retained rank, and that rank."""
    vt = _svd(matrix, reference)[2][:dim]
    lead = vt[np.arange(len(vt)), np.abs(vt).argmax(axis=1)]
    basis = np.zeros((matrix.shape[1], dim))
    basis[:, :len(vt)] = vt.T * np.where(lead < 0, -1.0, 1.0)
    return basis, len(vt)


def _group_ridge(root, groups, ridge):
    """Weights (64, targets) predicting each group from its complement; own rows stay 0."""
    weights = np.zeros((OBS_DIM, sum(len(group) for group in groups)))
    start = 0
    for group in groups:
        stop = start + len(group)
        others = np.setdiff1d(np.arange(OBS_DIM), group)
        u, s, vt = _svd(root[:, others], 1.0)
        shrunk = (s / (s ** 2 + ridge))[:, None] * (u.T @ root[:, list(group)])
        weights[others, start:stop] = vt.T @ shrunk
        start = stop
    return weights


def fit_raw(rows, role):
    """Standardized 64-column control; rank is the numerical rank of the PRETRAIN rows."""
    mean, gain, root = _prepare(rows, role)
    return LinearEncoder(RAW, len(_svd(root, 1.0)[1]), mean, gain, np.eye(OBS_DIM))


def fit_pca(rows, role, dim):
    """Unwhitened PCA of all 64 standardized columns, compressed to dim 4 or 8."""
    dim = _check_dim(dim)
    mean, gain, root = _prepare(rows, role)
    basis, rank = _principal(root, dim, 1.0)
    return LinearEncoder(PCA, rank, mean, gain, basis)


def fit_masked_ridge(rows, role, dim, *, ridge, groups=GROUPS):
    """Ridge forecasts of each group from its complement, compressed by PCA to dim 4 or 8."""
    dim, ridge, groups = _check_dim(dim), _check_ridge(ridge), _check_groups(groups)
    mean, gain, root = _prepare(rows, role)
    group_weights = _group_ridge(root, groups, ridge)
    basis, rank = _principal(root @ group_weights, dim, 1.0 / (1.0 + ridge))
    return LinearEncoder(MASKED_RIDGE, rank, mean, gain, group_weights @ basis, ridge, groups,
                         group_weights)
