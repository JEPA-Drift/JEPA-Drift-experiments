"""NumPy persistent-shift mixture scores for Student-noise monitors."""

import numpy as np

ARMS = ("M", "C", "SM", "SC", "P", "G")
MAX_HORIZON = 250

_FACTOR_COLUMNS = [0, 1, 2, 3, 5]
_LOG2 = np.log(2.0)


def patterns():
    """Return the 16 shifts, lexicographic with negative entries first."""
    level = np.sqrt(0.5 / 4.0)
    bits = np.indices((2, 2, 2, 2)).reshape(4, 16).T
    return np.where(bits == 1, level, -level)


def _validate(x, v, candidates):
    x = np.asarray(x, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    if x.ndim < 1 or x.shape[-1] != 4:
        raise ValueError("x must have last dimension 4")
    if v.ndim < 1 or v.shape[-1] != 16:
        raise ValueError("v must have last dimension 16")
    if x.shape[:-1] != v.shape[:-1]:
        raise ValueError("x and v must have matching leading shapes")
    if candidates is None:
        shifts = patterns()
    else:
        shifts = np.asarray(candidates, dtype=np.float64)
    if shifts.ndim != 2 or shifts.shape[1] != 4 or shifts.shape[0] == 0:
        raise ValueError("candidates must have shape (J, 4) with J >= 1")
    if not all(np.isfinite(array).all() for array in (x, v, shifts)):
        raise ValueError("x, v and candidates must be finite")
    return x, v, shifts


def _validate_horizon(x):
    horizon = x.shape[-2]
    if not 1 <= horizon <= MAX_HORIZON:
        raise ValueError("path length must be between 1 and 250")
    return horizon


def _log_quarter_denominator(half):
    """Return log((5 + ||y||^2) / 4) from half = y / 2 without overflow."""
    scale = np.maximum(1.0, np.max(np.abs(half), axis=-1, keepdims=True))
    unit = half / scale
    square = 1.25 / scale / scale + np.sum(unit * unit, axis=-1, keepdims=True)
    return (2.0 * np.log(scale) + np.log(square))[..., 0]


def _log_ratio(y, shifts, power):
    scale = np.maximum(1.0, np.max(np.abs(y), axis=-1, keepdims=True))
    unit = y / scale
    square = 5.0 / scale / scale + np.sum(unit * unit, axis=-1, keepdims=True)
    norm = np.sqrt(square)
    center = (unit[..., :4] / norm)[..., None, :]
    step = shifts / scale[..., None] / norm[..., None]
    change = np.sum(step * (step - 2.0 * center), axis=-1)
    near = np.abs(change) < 0.5
    result = -power * np.log1p(np.where(near, change, 0.0))
    if not near.all():
        index = np.nonzero(~near)
        half = 0.5 * y[index[:-1]]
        moved = np.broadcast_to(half, (index[-1].size, y.shape[-1])).copy()
        moved[:, :4] -= 0.5 * shifts[index[-1]]
        result[index] = power * (
            _log_quarter_denominator(half) - _log_quarter_denominator(moved)
        )
    return result


def _symmetrize(forward, reflected):
    return _LOG2 - np.logaddexp(0.0, reflected - forward)


def log_factors(x, v, candidates=None):
    """Return daily log factors with arm axis (M, C, SM, SC, G)."""
    x, v, shifts = _validate(x, v, candidates)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        joint = np.concatenate((x, v), axis=-1)
        m = _log_ratio(x, shifts, 5.5)
        c = _log_ratio(joint, shifts, 13.5)
        sm = _symmetrize(m, _log_ratio(x, -shifts, 5.5))
        sc = _symmetrize(c, _log_ratio(joint, -shifts, 13.5))
        dot = 4.0 * np.einsum("...i,ji->...j", 0.25 * x, shifts)
        g = dot - 0.5 * np.sum(shifts * shifts, axis=-1)
    if not np.isfinite(g).all():
        raise OverflowError("G log factor exceeds the float64 range")
    return np.stack((m, c, sm, sc, g), axis=-2)


def score_paths(x, v, candidates=None):
    """Return daily log mixture scores with arm axis ARMS and horizon H."""
    x, v, shifts = _validate(x, v, candidates)
    if x.ndim < 2:
        raise ValueError("paths must have a time dimension")
    horizon = _validate_horizon(x)
    factors = log_factors(x, v, shifts)
    log_count = np.log(len(shifts))
    log_sums = np.full(x.shape[:-2] + factors.shape[-2:], -np.inf)
    scores = np.empty(x.shape[:-1] + (len(ARMS),), dtype=np.float64)
    with np.errstate(over="ignore", under="ignore"):
        for day in range(1, horizon + 1):
            log_sums = factors[..., day - 1, :, :] + np.logaddexp(0.0, log_sums)
            pooled = np.logaddexp.reduce(log_sums, axis=-1) - log_count
            waiting = np.log(horizon - day) if day < horizon else -np.inf
            daily = np.logaddexp(waiting, pooled) - np.log(horizon)
            scores[..., day - 1, :][..., _FACTOR_COLUMNS] = daily
        scores[..., 4] = np.logaddexp(scores[..., 2], scores[..., 3]) - _LOG2
    if not np.isfinite(scores).all():
        raise OverflowError("accumulated log score exceeds the float64 range")
    return scores


def score_oracle(x, v, candidates=None):
    """Score one short path of moderate inputs by direct products over each start and candidate."""
    x, v, shifts = _validate(x, v, candidates)
    if x.ndim != 2:
        raise ValueError("score_oracle requires a single path")
    horizon = _validate_horizon(x)
    count = len(shifts)
    factors = np.empty((horizon, 5, count), dtype=np.float64)
    values = np.empty((horizon, len(ARMS)), dtype=np.float64)
    with np.errstate(all="ignore"):
        for day in range(horizon):
            x_square = np.sum(x[day] ** 2)
            v_square = np.sum(v[day] ** 2)
            for j, shift in enumerate(shifts):
                minus = 5.0 + np.sum((x[day] - shift) ** 2)
                plus = 5.0 + np.sum((x[day] + shift) ** 2)
                base = 5.0 + x_square
                m = (base / minus) ** 5.5
                m_reflected = (base / plus) ** 5.5
                c = ((base + v_square) / (minus + v_square)) ** 13.5
                c_reflected = ((base + v_square) / (plus + v_square)) ** 13.5
                factors[day, :, j] = (
                    m,
                    c,
                    2.0 * m / (m + m_reflected),
                    2.0 * c / (c + c_reflected),
                    np.exp(np.dot(shift, x[day]) - 0.5 * np.dot(shift, shift)),
                )
        for day in range(horizon):
            total = np.zeros(5, dtype=np.float64)
            for start in range(day + 1):
                for j in range(count):
                    total += np.prod(factors[start : day + 1, :, j], axis=0)
            direct = (horizon - day - 1) / horizon + total / (count * horizon)
            values[day, _FACTOR_COLUMNS] = direct
            values[day, 4] = 0.5 * (direct[2] + direct[3])
        scores = np.log(values)
    if not np.isfinite(scores).all():
        raise OverflowError("score_oracle supports moderate inputs only")
    return scores
