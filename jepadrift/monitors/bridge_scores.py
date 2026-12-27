"""NumPy-only LR-JS working scores on normalized encoded rows (days one-based), calibrated by the caller."""
import numpy as np

METRICS = ("identity", "diagonal", "full")
WINDOWS = (16, 32, 64, 128)
SCORE_START = 65
MEMORY = SCORE_START - 1
CAP = 1.0


def _real(values, name, ndim):
    array = np.asarray(values)
    if array.dtype.kind not in "iuf" or array.ndim != ndim or 0 in array.shape:
        raise ValueError(f"{name} must be a nonempty real array with ndim {ndim}, got {array.dtype} {array.shape}")
    array = array.astype(np.float64)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def _shrunk_covariance(past):
    second = past.transpose(0, 2, 1) @ past / MEMORY
    identity = np.eye(past.shape[2])
    energy = np.sum(past * past, axis=-1)
    noise = (np.mean(energy * energy, axis=-1) - np.sum(second * second, axis=(1, 2))) / MEMORY
    distance = np.sum((second - identity) ** 2, axis=(1, 2))
    share = np.divide(np.minimum(noise, distance), distance, out=np.ones_like(distance), where=distance > 0.0)
    weight = np.maximum(share, 1.0 / MEMORY)[:, None, None]
    return weight * identity + (1.0 - weight) * second


def _tilt(means, past, metric):
    if metric == "identity":
        return means
    covariance = _shrunk_covariance(past)
    if metric == "diagonal":
        return means / np.diagonal(covariance, axis1=1, axis2=2)[:, None]
    return np.linalg.solve(covariance, means.transpose(0, 2, 1)).transpose(0, 2, 1)


def _increments(row, means, tilt, counts):
    excess = means.shape[2] - 2.0
    if excess > 0.0:
        energy = counts * np.sum(means * tilt, axis=-1, keepdims=True)
        gain = 1.0 - excess / np.maximum(energy, excess)
        means, tilt = means * gain, tilt * gain
    radius = np.sqrt(np.sum(means * tilt, axis=-1, keepdims=True))
    factor = CAP / np.maximum(radius, CAP)
    theta, tilt = means * factor, tilt * factor
    increments = np.sum(tilt * (row[:, None] - 0.5 * theta), axis=-1)
    if not np.isfinite(increments).all():
        raise FloatingPointError("nonfinite working increment")
    return increments


def _bank_maximum(rows, metric):
    paths, ticks = rows.shape[:2]
    scores, capital = np.zeros((paths, ticks)), np.zeros((paths, len(WINDOWS)))
    for tick in range(SCORE_START - 1, ticks):
        means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in WINDOWS], axis=1)
        tilt = _tilt(means, rows[:, tick - MEMORY:tick], metric)
        counts = np.minimum(tick, WINDOWS)[:, None]
        capital = np.maximum(0.0, capital + _increments(rows[:, tick], means, tilt, counts))
        scores[:, tick] = capital.max(axis=1)
    return scores


def lr_js_scores(codes, *, centre, scale, metric="identity"):
    """Return (paths, ticks) joint Page maxima of strictly-past capped LR-JS scores and their validity from day 65."""
    if not isinstance(metric, str) or metric not in METRICS:
        raise ValueError(f"metric must be one of {METRICS}, got {metric!r}")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            codes = _real(codes, "codes", 3)
            centre, scale = _real(centre, "centre", 1), _real(scale, "scale", 1)
            if centre.shape != codes.shape[2:] or scale.shape != codes.shape[2:]:
                raise ValueError(f"centre and scale must have shape {codes.shape[2:]}")
            if (scale <= 0.0).any():
                raise ValueError("scale must be strictly positive")
            scores = _bank_maximum((codes - centre) / scale, metric)
    except (FloatingPointError, np.linalg.LinAlgError) as error:
        raise ValueError("normalized rows must give finite working scores") from error
    valid = np.zeros(scores.shape, dtype=bool)
    valid[:, SCORE_START - 1:] = True
    return scores, valid
