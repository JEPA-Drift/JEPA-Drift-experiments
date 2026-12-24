"""Predictable plug-in directions, Gaussian working increments and Page paths for PCA score arrays (days one-based)."""
import numpy as np

from experiments.pca_info_online import online_masks

ESTIMATORS = ("MEAN", "JS", "SOFT", "INFO")
SCORE_START = 65


def _finite(values, name, ndims):
    array = np.asarray(values)
    if array.dtype.kind not in "iuf" or array.ndim not in ndims or 0 in array.shape:
        raise ValueError(f"{name} must be a nonempty real array with ndim in {ndims}, got {array.dtype} {array.shape}")
    array = array.astype(np.float64, copy=False)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def _position(value, name, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1, got {value!r}")
    if high is not None and value > high:
        raise ValueError(f"{name} must be at most {high}, got {value}")
    return int(value)


def predictable_direction(Y, window, estimator, *, multiplier=None, cost=None, cap=None):
    """(B, H, K) direction from min(window, t - 1) strictly earlier rows, zero at t = 1; JS stays raw if K <= 2."""
    Y, window = _finite(Y, "Y", (3,)), _position(window, "window")
    if estimator not in ESTIMATORS:
        raise ValueError(f"estimator must be one of {ESTIMATORS}, got {estimator!r}")
    if (multiplier is not None) != (estimator == "SOFT") or (cost is not None) != (estimator == "INFO"):
        raise ValueError("multiplier is required by SOFT only and cost by INFO only")
    if multiplier is not None and (multiplier := float(_finite(multiplier, "multiplier", (0,)))) < 0.0:
        raise ValueError(f"multiplier must be nonnegative, got {multiplier!r}")
    if cap is not None and (cap := float(_finite(cap, "cap", (0,)))) <= 0.0:
        raise ValueError(f"cap must be positive or None, got {cap!r}")
    H, K = Y.shape[1:]
    t = np.arange(H)
    m = np.minimum(min(window, H), t)
    n = np.maximum(m, 1)[:, None]
    prefix = np.zeros_like(Y)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        np.cumsum(Y[:, :-1], axis=1, out=prefix[:, 1:])
        theta = (prefix - prefix[:, t - m]) / n
        if estimator == "JS" and K > 2:
            energy = n * np.sum(theta * theta, axis=-1, keepdims=True)
            theta = theta * (1.0 - (K - 2.0) / np.maximum(energy, K - 2.0))
        elif estimator == "SOFT":
            threshold = multiplier * np.sqrt(2.0 * np.log(K) / n)
            theta = np.sign(theta) * np.maximum(np.abs(theta) - threshold, 0.0)
        elif estimator == "INFO":
            theta = np.where(online_masks(Y, window, _finite(cost, "cost", (1,)), "INFO"), theta, 0.0)
        if cap is not None:
            radius = np.sqrt(np.sum(theta * theta, axis=-1, keepdims=True))
            theta = theta * (cap / np.maximum(radius, cap))
    return theta


def gaussian_increments(Y, theta, *, precision=None, center=None):
    """(B, H) theta'P(y - center - theta/2) for theta (K,) or (B|1, H|1, K); P = I and center = 0 by default."""
    Y, theta = _finite(Y, "Y", (3,)), _finite(theta, "theta", (1, 3))
    K = Y.shape[2]
    if theta.shape[-1] != K or any(n not in (1, size) for n, size in zip(theta.shape[:-1], Y.shape)):
        raise ValueError(f"theta must have shape ({K},) or broadcast to {Y.shape}, got {theta.shape}")
    if precision is not None:
        precision = _finite(precision, "precision", (2,))
        if precision.shape != (K, K) or np.abs(precision - precision.T).max() > 1e-10 * np.abs(precision).max():
            raise ValueError(f"precision must be a symmetric ({K}, {K}) matrix")
        try:
            np.linalg.cholesky(precision)
        except np.linalg.LinAlgError as error:
            raise ValueError("precision must be positive definite") from error
    if center is not None:
        center = _finite(center, "center", (1,))
        if center.shape != (K,):
            raise ValueError(f"center must have shape ({K},), got {center.shape}")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        tilt = theta if precision is None else theta @ precision
        residual = Y if center is None else Y - center
        return np.sum(tilt * (residual - 0.5 * theta), axis=-1)


def page_path(increments, score_start=SCORE_START):
    """(B, H) path W_t = max(0, W_{t-1} + l_t) from one-based score_start on, zero before it."""
    increments = _finite(increments, "increments", (2,))
    B, H = increments.shape
    start = _position(score_start, "score_start", H)
    path, state = np.zeros((B, H)), np.zeros(B)
    with np.errstate(over="raise", invalid="raise"):
        for day in range(start - 1, H):
            state = np.maximum(0.0, state + increments[:, day])
            path[:, day] = state
    return path


def first_hit(path, threshold, score_start=SCORE_START):
    """(B,) first one-based day t >= score_start with path_t > threshold strictly, else -1."""
    path, threshold = _finite(path, "path", (2,)), float(_finite(threshold, "threshold", (0,)))
    start = _position(score_start, "score_start", path.shape[1])
    hit = path[:, start - 1:] > threshold
    return np.where(hit.any(axis=1), hit.argmax(axis=1) + start, -1)
