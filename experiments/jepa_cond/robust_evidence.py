"""Signed evidence factors and accumulators under conditional central symmetry."""
import math

import numpy as np

from .robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors


SIGN, SOFT, STUDENT, RANK = 'SIGN', 'SOFT', 'STUDENT', 'RANK'
FACTORS = (SIGN, SOFT, STUDENT, RANK)
MIX, CUSUM = 'MIX', 'CUSUM'
FIXED, PAST_SCALED = 'FIXED', 'PAST_SCALED'
PROJECTIONS = (FIXED, PAST_SCALED)
SIGN_STAKE, SOFT_SLOPE, RANK_STAKE = .15, .30, .30
STUDENT_NU, STUDENT_DELTA = 7., .30
LOG2 = math.log(2.)


def _outside(value, low, high):
    return isinstance(value, (bool, np.bool_)) or not low < value < high


def _reflected(projected):
    a = np.asarray(projected)
    if a.ndim != 3 or a.size == 0 or a.dtype.kind not in 'iuf' or not np.isfinite(a).all():
        raise ValueError('factors require a finite (paths, days, directions) projection tensor')
    a = a.astype(np.float64)
    return np.concatenate((a, -a), axis=-1)


def _student_kernel(a, nu, log_scale=0.):
    with np.errstate(divide='ignore'):
        log_abs = np.log(np.abs(np.asarray(a, dtype=np.float64))) + log_scale
    return np.logaddexp(0., 2. * log_abs - math.log(nu - 2.))


def student_log_density(a, nu=STUDENT_NU):
    """Return the unnormalized unit-variance Student log density."""
    if _outside(nu, 2., math.inf):
        raise ValueError('Student degrees of freedom must be finite and exceed two')
    return -.5 * (nu + 1.) * _student_kernel(a, nu)


def student_shift_log_factors(projected, *, delta=STUDENT_DELTA, nu=STUDENT_NU):
    """Return log 2 f(a - delta) / (f(a - delta) + f(-a - delta)), the Student shift sign likelihood."""
    if _outside(delta, 0., math.inf):
        raise ValueError('Student shift must be finite and positive')
    if _outside(nu, 2., math.inf):
        raise ValueError('Student degrees of freedom must be finite and exceed two')
    z = _reflected(projected)
    scale = np.maximum(np.maximum(np.abs(z), delta), 1.)
    mapped, step, log_scale = z / scale, delta / scale, np.log(scale)
    up = _student_kernel(mapped - step, nu, log_scale)
    down = _student_kernel(mapped + step, nu, log_scale)
    with np.errstate(over='ignore'):
        log_odds = .5 * (nu + 1.) * (up - down)
    return LOG2 - np.logaddexp(0., log_odds)


def fit_magnitude_cdf(values, fit):
    """Return the FIT-only mid-rank empirical CDF of |values| per direction; ties resolve deterministically."""
    x = np.asarray(values, dtype=np.float64)
    reference = np.asarray(fit)
    if (x.ndim < 1 or reference.ndim < 2 or reference.size == 0 or reference.dtype.kind not in 'iuf'
            or x.shape[-1] != reference.shape[-1] or not np.isfinite(reference).all() or not np.isfinite(x).all()):
        raise ValueError('FIT magnitudes must be finite (..., directions) arrays matching the projection')
    ordered = np.sort(np.abs(reference.astype(np.float64).reshape(-1, reference.shape[-1])), axis=0)
    magnitude = np.abs(x)
    out = np.empty_like(magnitude)
    for k in range(ordered.shape[1]):
        column, value = ordered[:, k], magnitude[..., k]
        below, through = np.searchsorted(column, value, 'left'), np.searchsorted(column, value, 'right')
        out[..., k] = (below + through) / (2. * len(column))
    return out


def rank_log_factors(projected, fit, *, stake=RANK_STAKE):
    """Return log(1 + stake sign(a) U(|a|)) with U the FIT-only magnitude CDF, predictable by construction."""
    if _outside(stake, 0., 1.):
        raise ValueError('rank stake must lie strictly between zero and one')
    z = _reflected(projected)
    u = fit_magnitude_cdf(projected, fit)
    return np.log1p(stake * np.sign(z) * np.concatenate((u, u), axis=-1))


def family_log_factors(name, projected, fit=None):
    """Return reflected-expert log factors of one fixed family; RANK also needs FIT projections."""
    if name == SIGN:
        return signed_log_factors(projected, stake=SIGN_STAKE)
    if name == SOFT:
        return signed_log_factors(projected, soft=SOFT_SLOPE)
    if name == STUDENT:
        return student_shift_log_factors(projected)
    if name == RANK:
        if fit is None:
            raise ValueError('the rank family needs FIT-only projection magnitudes')
        return rank_log_factors(projected, fit)
    raise ValueError(f'unknown factor family {name!r}')


def epoch_log_cusum(log_factors):
    """Return max(0, max over experts and starts s <= t of sum_{u=s..t} log b_u), the mixture's CUSUM twin."""
    b = np.asarray(log_factors)
    if b.ndim != 3 or b.size == 0 or b.dtype.kind not in 'iuf':
        raise ValueError('epoch CUSUM requires numeric (paths, days, experts) log factors')
    b = b.astype(np.float64)
    if np.isnan(b).any() or np.isposinf(b).any():
        raise ValueError('log factors must not contain NaN or positive infinity')
    running = np.zeros((b.shape[0], b.shape[2]))
    out = np.empty(b.shape[:2])
    for t in range(b.shape[1]):
        running = np.maximum(running, 0.) + b[:, t]
        out[:, t] = np.maximum(running.max(axis=-1), 0.)
    return out


ACCUMULATORS = {MIX: epoch_log_wealth, CUSUM: epoch_log_cusum}


def unit_weights(static, basis):
    """Return FIT projection weights with unit variance under the FIT covariance."""
    c, v = np.asarray(static, dtype=np.float64), np.asarray(basis, dtype=np.float64)
    if (c.ndim != 2 or v.ndim != 2 or c.shape != (len(v), len(v))
            or not np.isfinite(c).all() or not np.isfinite(v).all()):
        raise ValueError('weights need a finite square covariance and a matching (p, k) basis')
    weights = np.linalg.solve(c, v)
    variance = (weights * v).sum(axis=0)
    if not np.isfinite(variance).all() or np.any(variance <= 0):
        raise ValueError('FIT projection variances must be positive and finite')
    return weights / np.sqrt(variance)


def projections(innovation, weights, *, decay=.95):
    """Return the fixed FIT projection and its past-variance-scaled twin; both use days <= t only."""
    x = np.asarray(innovation, dtype=np.float64)
    if x.ndim != 3 or x.shape[-1] != len(weights):
        raise ValueError('projections need (paths, days, p) innovations matching the weights')
    fixed = x @ np.asarray(weights, dtype=np.float64)
    return {FIXED: fixed, PAST_SCALED: predictable_projections(fixed, decay=decay)[0]}
