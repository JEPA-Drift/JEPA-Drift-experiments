"""C10d-R angular and sign scores, Gaussian covariance targets, and alarm timing."""
import math
from typing import NamedTuple

import numpy as np


RHO_LIMIT = 1. - 1e-12
ANGLE_ROUNDOFF = 8. * float(np.finfo(np.float64).eps)
SYMMETRY_TOLERANCE = 1e-12
EIGEN_FLOOR = 1e-12
KL_ROUNDOFF = 1e-12
ZERO_VECTOR_CONVENTION = 0.
SIGN_TIE_CONVENTION = 'ZERO_LOG_FACTOR_UNLESS_INDEPENDENT_FAIR_SIGN'
FIRST_INDEX, FIRST_DAY, ONSET_DAY, HORIZON = 64, 65, 126, 125


class AngularPair(NamedTuple):
    """A = 2xy/(x^2+y^2) as float64 and the boolean mask of zero vectors given ZERO_VECTOR_CONVENTION."""

    value: np.ndarray
    zero_vector: np.ndarray


def _real(value, name):
    """Float64 copy of a non-empty integer or floating array; booleans, objects and strings are rejected."""
    array = np.asarray(value)
    if array.size == 0 or array.dtype.kind not in 'iuf':
        raise ValueError(f'{name} must be a non-empty integer or floating array')
    return array.astype(np.float64)


def _finite(value, name):
    """Finite float64 copy or ValueError."""
    array = _real(value, name)
    if not np.isfinite(array).all():
        raise ValueError(f'{name} must be finite')
    return array


def _rho(value, name):
    """Finite correlation array with |rho| <= RHO_LIMIT < 1 (explicit floor 1e-12 on 1 - |rho|)."""
    array = _finite(value, name)
    if (np.abs(array) > RHO_LIMIT).any():
        raise ValueError(f'{name} must satisfy |{name}| <= {RHO_LIMIT!r}')
    return array


def _integer(value, name, low, high):
    """Python int in [low, high]; booleans and non-integers are rejected."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f'{name} must be an integer')
    if not low <= value <= high:
        raise ValueError(f'{name}={value} outside [{low}, {high}]')
    return int(value)


def _broadcast(*arrays):
    """np.broadcast_arrays with an explicit ValueError."""
    try:
        return np.broadcast_arrays(*arrays)
    except ValueError as error:
        raise ValueError(f'inputs do not broadcast: {error}') from None


def _spd(matrix, name):
    """Symmetrised SPD float64 matrix with eigenvalues above EIGEN_FLOOR * max, and its lower Cholesky factor."""
    array = _finite(matrix, name)
    if array.ndim != 2 or array.shape[0] != array.shape[1]:
        raise ValueError(f'{name} must be a square matrix')
    if np.abs(array - array.T).max() > SYMMETRY_TOLERANCE * max(1., float(np.abs(array).max())):
        raise ValueError(f'{name} is not symmetric')
    array = .5 * (array + array.T)
    eigen = np.linalg.eigvalsh(array)
    if not (eigen[-1] > 0 and eigen[0] > EIGEN_FLOOR * eigen[-1]):
        raise ValueError(f'{name} is not symmetric positive definite above the eigenvalue floor')
    try:
        return array, np.linalg.cholesky(array)
    except np.linalg.LinAlgError:
        raise ValueError(f'{name} failed the Cholesky factorisation') from None


def angular_pair(x, y):
    """Return stable 2xy/(x²+y²) and flag zero vectors, which receive value zero."""
    u, v = _broadcast(_finite(x, 'x'), _finite(y, 'y'))
    scale = np.maximum(np.abs(u), np.abs(v))
    zero = scale == 0
    u = u / np.where(zero, 1., scale)
    v = v / np.where(zero, 1., scale)
    with np.errstate(under='ignore'):
        value = 2. * u * v / np.where(zero, 1., u * u + v * v)
    return AngularPair(np.where(zero, ZERO_VECTOR_CONVENTION, np.clip(value, -1., 1.)), np.array(zero))


def angular_log_ratio(a, rho1, rho0=0.):
    """Return the angular log density ratio for centered elliptical pairs with equal known scales."""
    values = _finite(a, 'a')
    if (np.abs(values) > 1. + ANGLE_ROUNDOFF).any():
        raise ValueError('a must lie in [-1, 1] up to roundoff')
    values, r1, r0 = _broadcast(np.clip(values, -1., 1.), _rho(rho1, 'rho1'), _rho(rho0, 'rho0'))
    return .5 * (np.log1p(-r1 * r1) - np.log1p(-r0 * r0)) - np.log1p(-r1 * values) + np.log1p(-r0 * values)


def sign_log_ratio(s, rho1, rho0=0., *, tie_rng=None):
    """Return the elliptical orthant log ratio, using fair tie signs only with an independent RNG."""
    signs = _real(s, 's')
    if not np.isin(signs, (-1., 0., 1.)).all():
        raise ValueError('s must contain only -1, 0 and +1')
    if tie_rng is not None:
        if not isinstance(tie_rng, np.random.Generator):
            raise ValueError('tie_rng must be a numpy Generator or None')
        ties = signs == 0
        signs[ties] = 2. * tie_rng.integers(0, 2, size=int(ties.sum())) - 1.
    signs, r1, r0 = _broadcast(signs, _rho(rho1, 'rho1'), _rho(rho0, 'rho0'))
    m1, m0 = 2. * np.arcsin(r1) / math.pi, 2. * np.arcsin(r0) / math.pi
    return np.log1p(m1 * signs) - np.log1p(m0 * signs)


def gaussian_covariance_kl(sigma1, sigma0):
    """Return KL(N(0, sigma1) || N(0, sigma0)) in nats via Cholesky factors and log determinants."""
    s1, l1 = _spd(sigma1, 'sigma1')
    s0, l0 = _spd(sigma0, 'sigma0')
    if s1.shape != s0.shape:
        raise ValueError('sigma1 and sigma0 must have the same shape')
    whitened = np.linalg.solve(l0, l1)
    (sign1, logdet1), (sign0, logdet0) = np.linalg.slogdet(s1), np.linalg.slogdet(s0)
    if sign1 <= 0 or sign0 <= 0:
        raise ValueError('a covariance determinant is not positive')
    kl = .5 * (float(np.sum(whitened * whitened)) - s1.shape[0] + float(logdet0) - float(logdet1))
    if not math.isfinite(kl) or kl < -KL_ROUNDOFF * s1.shape[0]:
        raise ValueError(f'Gaussian KL is not a finite non-negative number: {kl!r}')
    return max(kl, 0.)


def disjoint_correlation_target(width, pairs, rho_sparse):
    """Return a full correlation matrix on disjoint pairs with the Gaussian KL of one pair at rho_sparse."""
    size = _integer(width, 'width', 2, 1 << 16)
    try:
        support = [tuple(pair) for pair in pairs]
    except TypeError:
        raise ValueError('pairs must be an iterable of coordinate pairs') from None
    if not support:
        raise ValueError('at least one pair is required')
    coordinates = []
    for pair in support:
        if len(pair) != 2:
            raise ValueError(f'pair {pair!r} does not have two coordinates')
        first, second = (_integer(c, 'coordinate', 0, size - 1) for c in pair)
        if first == second:
            raise ValueError(f'pair {pair!r} repeats a coordinate')
        coordinates += [first, second]
    if len(set(coordinates)) != len(coordinates):
        raise ValueError('pairs share coordinates; this constructor accepts disjoint pairs only')
    rho = _rho(rho_sparse, 'rho_sparse')
    if rho.ndim != 0:
        raise ValueError('rho_sparse must be a scalar')
    rho = float(rho)
    rho_k = math.copysign(math.sqrt(-math.expm1(math.log1p(-rho * rho) / len(support))), rho)
    target = np.eye(size)
    for first, second in zip(coordinates[::2], coordinates[1::2]):
        target[first, second] = target[second, first] = rho_k
    return _spd(target, 'target')[0]


def cusum_from_increments(increments, first_index=FIRST_INDEX):
    """Accumulate per-channel CUSUM from first_index, with negative infinity during warm-up."""
    array = np.asarray(increments)
    if array.ndim != 3 or array.size == 0 or array.dtype.kind not in 'iuf':
        raise ValueError('increments must be a non-empty numeric (base, time, channel) array')
    start = _integer(first_index, 'first_index', 0, array.shape[1])
    active = array[:, start:].astype(np.float64)
    if not np.isfinite(active).all():
        raise ValueError('increments from first_index on must be finite')
    out = np.full(array.shape, -np.inf)
    state = np.zeros((array.shape[0], array.shape[2]))
    for offset in range(active.shape[1]):
        state = np.maximum(0., state + active[:, offset])
        out[:, start + offset] = state
    if not np.isfinite(out[:, start:]).all():
        raise ValueError('CUSUM overflowed')
    return out


def first_hit_outcomes(scores, threshold, onset_day=ONSET_DAY, horizon=HORIZON, first_day=FIRST_DAY):
    """Return first strict alarm day, outcome masks, and capped inclusive loss, preserving leading axes."""
    array = np.asarray(scores)
    if array.ndim < 1 or array.size == 0 or array.dtype.kind not in 'iuf':
        raise ValueError('scores must be a non-empty numeric (..., time) array')
    days = array.shape[-1]
    first = _integer(first_day, 'first_day', 1, days)
    onset = _integer(onset_day, 'onset_day', first, days)
    span = _integer(horizon, 'horizon', 1, days - onset + 1)
    if isinstance(threshold, (bool, np.bool_)) or not isinstance(threshold, (int, float, np.integer, np.floating)):
        raise ValueError('threshold must be a real scalar')
    if not math.isfinite(threshold):
        raise ValueError('threshold must be finite')
    scored = array[..., first - 1:].astype(np.float64)
    if np.isnan(scored).any() or np.isposinf(scored).any():
        raise ValueError('scores from first_day on must not contain NaN or +inf')
    crossed = scored > float(threshold)
    day = np.where(crossed.any(axis=-1), crossed.argmax(axis=-1) + first, -1).astype(np.int64)
    useful = (day >= onset) & (day < onset + span)
    loss = np.where(useful, day - onset + 1, span).astype(np.int64)
    return dict(alarm_day=day, prealarm=(day >= first) & (day < onset), useful=useful, late=day >= onset + span,
                no_alarm=day == -1, alarm=day > 0, loss=loss, delay=np.where(useful, loss, np.nan))
