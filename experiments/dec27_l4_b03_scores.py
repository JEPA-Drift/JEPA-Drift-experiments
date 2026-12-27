"""B03 adapter of the reviewed IA R1 LR-JS Page scores to fixed B02 codes, NumPy only.

score_arm(arm, codes) takes finite float64 (paths, ticks, dim) codes, already mapped by the
NORM-fitted DIAGONAL transform of B02. It fits, calibrates, reads and draws nothing.

At each one-based tick t >= 65, for each window w in 16, 32, 64, 128 and current row y:
    m     = mean of the n = min(w, t - 1) strictly earlier rows
    V     = I for RAW_LR_JS, diag(h I + (1 - h) S) for DIAGONAL_LR_JS
    f     = 1 - (dim - 2) / max(n m' V^-1 m, dim - 2), or 1 for RAW_LR_JS with dim <= 2
    theta = f m / max(1, f sqrt(m' V^-1 m))
    P_w   = max(0, P_w + theta' V^-1 (y - theta / 2)), from P_w = 0 before tick 65
The score is the maximum of P_w over w, to be calibrated jointly. Nothing resets at the onset.

S is the mean of x x' over the 64 strictly earlier rows x, about the fixed NORM center. With
b = (mean |x|^4 - |S|_F^2) / 64 and d = |S - I|_F^2 over the same rows, the intensity is
h = max(min(b, d) / d, 1 / 64), or 1 if d = 0. It uses the full S; the diagonal comes last.

Sources at IA_COMMIT, in experiments/: predictable_direction, gaussian_increments and page_path
of pca_info_direction.py, LR_FAMILIES and WINDOWS of pca_info_direction_run.py, family_score of
pca_info_direction_transfer.py, KERNELS of pca_scale_invariant_run.py, past_covariance, direction
and working_increments of ia_day_variance_score.py, diagonal_covariance of dec26_ia_i01.py.

Output: path is 0 before tick 65, as in the source. Page scores are nonnegative, so these zeros
never strictly exceed a CAL boundary. If the arithmetic overflows, that path alone is NaN and
not valid from the first failing tick on, where the source kernels raise for the whole batch.

Reading: a Gaussian working score on neural codes, not a likelihood ratio or an e-process. The
two arms share their codes, not their risk, so each needs its own calibration.
"""
from types import MappingProxyType
from typing import NamedTuple

import numpy as np

IA_COMMIT = "b7cbfc8d0a2aa582f9338a0e747c2e5c63e1251c"
KERNEL_FAMILY = "LR_JS"
IDENTITY, DIAGONAL = "RAW_LR_JS", "DIAGONAL_LR_JS"
METRICS = MappingProxyType({
    IDENTITY: "IDENTITY",
    DIAGONAL: "DIAGONAL_OF_SHRUNK_SECOND_MOMENT_OF_STRICTLY_EARLIER_ROWS"})
MIN_DIM = MappingProxyType({IDENTITY: 1, DIAGONAL: 3})
WINDOWS, RADIAL_CAP = (16, 32, 64, 128), 1.0
FIRST_TICK = 65
BURN = MEMORY = FIRST_TICK - 1


class ArmScore(NamedTuple):
    """Joint Page score and validity, each (paths, ticks); path is NaN wherever valid is False."""
    path: np.ndarray
    valid: np.ndarray


def _checked(arm, codes):
    """C-ordered codes of a supported arm, so that no score depends on the memory layout."""
    if arm not in METRICS:
        raise ValueError(f"arm must be one of {tuple(METRICS)}, got {arm!r}")
    if not isinstance(codes, np.ndarray) or isinstance(codes, np.ma.MaskedArray):
        raise ValueError(f"codes must be an unmasked numpy array, got {type(codes).__name__}")
    if codes.dtype != np.float64 or codes.ndim != 3 or codes.size == 0:
        raise ValueError("codes must be nonempty float64 (paths, ticks, dim), "
                         f"got {codes.dtype} {codes.shape}")
    _, ticks, dim = codes.shape
    if ticks < FIRST_TICK or dim < MIN_DIM[arm]:
        raise ValueError(f"{arm} needs at least {FIRST_TICK} ticks and {MIN_DIM[arm]} columns, "
                         f"got {codes.shape}")
    if not np.isfinite(codes).all():
        raise ValueError("codes must be finite")
    return np.ascontiguousarray(codes)


def _past_variance(rows):
    """(ticks - BURN, dim) diagonal of the shrunk second moment of one path, NaN on overflow."""
    windows = np.lib.stride_tricks.sliding_window_view
    past, identity = windows(rows[:-1], MEMORY, axis=0), np.eye(rows.shape[1])
    second = past @ past.transpose(0, 2, 1) / MEMORY
    energy = np.sum(rows[:-1] * rows[:-1], axis=1)
    fourth = windows(energy * energy, MEMORY).mean(axis=-1)
    noise = (fourth - np.sum(second * second, axis=(1, 2))) / MEMORY
    distance = np.sum((second - identity) ** 2, axis=(1, 2))
    share = np.divide(np.minimum(noise, distance), distance, out=np.ones_like(distance),
                      where=distance > 0.0)
    intensity = np.maximum(share, 1.0 / MEMORY)
    # An infinite fourth moment would otherwise pass as intensity 1, the identity metric.
    intensity[~(np.isfinite(noise) & np.isfinite(distance))] = np.nan
    weight = intensity[:, None]
    return weight + (1.0 - weight) * np.diagonal(second, axis1=1, axis2=2)


def _increments(rows, prefix, variance, window):
    """(paths, ticks - BURN) increments of one window, NaN where the arithmetic overflows."""
    dim, row = rows.shape[2], np.arange(BURN, rows.shape[1])
    count = np.minimum(window, row)
    theta = (prefix[:, BURN:] - prefix[:, row - count]) / count[:, None]
    tilt = theta / variance
    energy = count[:, None] * np.sum(theta * tilt, axis=-1, keepdims=True)
    if dim > 2:
        gain = 1.0 - (dim - 2.0) / np.maximum(energy, dim - 2.0)
        theta, tilt = theta * gain, tilt * gain
    radius = np.sqrt(np.sum(theta * tilt, axis=-1, keepdims=True))
    factor = RADIAL_CAP / np.maximum(radius, RADIAL_CAP)
    theta, tilt = theta * factor, tilt * factor
    increments = np.sum(tilt * (rows[:, BURN:] - 0.5 * theta), axis=-1)
    # An infinite energy would otherwise pass as theta = 0, and -inf as a return to 0.
    return np.where(np.isfinite(energy[..., 0]) & np.isfinite(increments), increments, np.nan)


def _page(increments):
    """Page path max(0, P + l) along the ticks from P = 0; a NaN increment persists."""
    path, state = np.empty_like(increments), np.zeros(len(increments))
    for tick in range(increments.shape[1]):
        state = np.maximum(0.0, state + increments[:, tick])
        path[:, tick] = state
    return path


def score_arm(arm, codes):
    """ArmScore of IDENTITY or DIAGONAL on (paths, ticks, dim) codes; every path is independent."""
    rows = _checked(arm, codes)
    path, prefix = np.zeros(rows.shape[:2]), np.zeros_like(rows)
    with np.errstate(over="ignore", invalid="ignore"):
        np.cumsum(rows[:, :-1], axis=1, out=prefix[:, 1:])
        variance = 1.0 if arm == IDENTITY else np.stack([_past_variance(one) for one in rows])
        path[:, BURN:] = np.maximum.reduce([
            _page(_increments(rows, prefix, variance, window)) for window in WINDOWS])
    valid = np.logical_and.accumulate(np.isfinite(path), axis=1)
    path[~valid] = np.nan
    return ArmScore(path, valid)
