"""C10d-R simulation substrate: per-base streams, Gaussian/GARCH-t7 paths, FIT geometry and interventions.

Truth, supports and interventions live in the population frame: axis 0 is PC1 (reserved), axes 1..19 are residual.
Each stream is SeedSequence(sha256(namespace), source, FIT replicate, role, base, purpose), so draws are independent
of base iteration or chunk order; dev, proof and evaluation callers must supply distinct namespaces. Both signs of an
alternative and paired strata reuse one base path and support. The covariance map applied to GARCH is an observed-path
intervention whose KL is a Gaussian proxy only.
"""
import hashlib
import itertools
from typing import NamedTuple

import numpy as np

from experiments import audit_angular_kernel as K


WIDTH, DAYS, ONSET_DAY, BURN = 20, 375, K.ONSET_DAY, 32
GARCH_A, GARCH_B, T_DF, NUISANCE = .05, .90, 7., 2.
SOURCES = ('GAUSSIAN', 'GARCH11_T7')
ROLES = ('FIT', 'DEV', 'NORM', 'CAL', 'HOLD', 'ALT')
PURPOSES, STRATA, SUPPORTS = ('PATH', 'SUPPORT'), ('CLEAN', 'SCALE_LAST_RESIDUAL_X2'), ('ONE', 'EIGHT')
RESIDUAL_PAIRS = tuple(itertools.combinations(range(1, WIDTH), 2))
UINT32_MAX = 2**32 - 1


class Geometry(NamedTuple):
    """FIT centre, orthonormal eigenvector columns by decreasing eigenvalue, and positive eigenvalues."""

    centre: np.ndarray
    basis: np.ndarray
    values: np.ndarray


def _int(value, name):
    """Non-negative Python int; booleans and non-integers are rejected."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer')
    return int(value)


def _word(value, name):
    """Non-negative integer that fits one uint32 SeedSequence word."""
    value = _int(value, name)
    if value > UINT32_MAX:
        raise ValueError(f'{name} must be at most {UINT32_MAX}')
    return value


def _matrix(x, rows=None):
    """Finite float64 copy of an (n, WIDTH) numeric array, with n == rows if given."""
    a = np.asarray(x)
    if a.ndim != 2 or a.shape[1] != WIDTH or a.dtype.kind not in 'iuf' or rows not in (None, a.shape[0]):
        raise ValueError(f'x must be a numeric (n, {WIDTH}) array' + ('' if rows is None else f' with n={rows}'))
    if not np.isfinite(a).all():
        raise ValueError('x must be finite')
    return a.astype(np.float64)


def stream(namespace, source, replicate, role, base, purpose):
    """Generator for one (namespace, source, FIT replicate, role, base, purpose); replicate and base are uint32."""
    if not isinstance(namespace, str) or not namespace:
        raise ValueError('namespace must be a nonempty string')
    for value, allowed, name in ((source, SOURCES, 'source'), (role, ROLES, 'role'), (purpose, PURPOSES, 'purpose')):
        if not isinstance(value, str) or value not in allowed:
            raise ValueError(f'{name} must be one of {allowed}')
    words = np.frombuffer(hashlib.sha256(namespace.encode()).digest()[:16], '<u4').tolist()
    key = [*words, SOURCES.index(source), _word(replicate, 'replicate'), ROLES.index(role), _word(base, 'base'), PURPOSES.index(purpose)]
    return np.random.default_rng(np.random.SeedSequence(key))


def draw_path(namespace, source, replicate, role, base, rows=DAYS, *, with_scale=False):
    """One (rows, 20) Gaussian or GARCH(.05, .90)-t7 path (rows != 375 for FIT only); with_scale adds the conditional sd from earlier rows."""
    rows = _int(rows, 'rows')
    if rows < 2 or (role != 'FIT' and rows != DAYS):
        raise ValueError('rows must be at least 2, and 375 unless role is FIT')
    rng = stream(namespace, source, replicate, role, base, 'PATH')
    if source == 'GAUSSIAN':
        out = rng.standard_normal((rows, WIDTH))
        return (out, np.ones_like(out)) if with_scale else out
    eps = rng.standard_t(T_DF, (rows + BURN, WIDTH)) * np.sqrt((T_DF - 2) / T_DF)
    var, out = np.ones(WIDTH), np.empty_like(eps)
    scale = np.empty_like(eps) if with_scale else None
    for t in range(rows + BURN):
        sd = np.sqrt(var)
        if with_scale:
            scale[t] = sd
        out[t] = sd * eps[t]
        var = 1 - GARCH_A - GARCH_B + GARCH_A * out[t] ** 2 + GARCH_B * var
    return (out[BURN:].copy(), scale[BURN:].copy()) if with_scale else out[BURN:].copy()


def draw_support(namespace, source, replicate, role, base, size='ONE'):
    """Uniform residual support from the dedicated SUPPORT stream: one pair, or eight disjoint pairs, sorted."""
    rng = stream(namespace, source, replicate, role, base, 'SUPPORT')
    if size == 'ONE':
        return (RESIDUAL_PAIRS[int(rng.integers(len(RESIDUAL_PAIRS)))],)
    if size != 'EIGHT':
        raise ValueError(f'size must be one of {SUPPORTS}')
    axes = rng.permutation(np.arange(1, WIDTH))[:16].reshape(8, 2)
    return tuple(sorted(tuple(sorted(int(c) for c in pair)) for pair in axes))


def fit_geometry(fit):
    """Centre and eigen-decompose FIT rows only (never pass CAL, HOLD, ALT or targets); no support is involved."""
    x = _matrix(fit)
    if x.shape[0] <= WIDTH:
        raise ValueError('FIT needs more rows than coordinates')
    values, vectors = np.linalg.eigh(np.cov(x, rowvar=False))
    order = np.argsort(values)[::-1]
    values = values[order]
    if not values[-1] > K.EIGEN_FLOOR * values[0]:
        raise ValueError('FIT covariance is singular')
    return Geometry(x.mean(0), vectors[:, order], values)


def known_identity_geometry():
    """Explicit known population geometry: zero centre, identity basis, unit eigenvalues."""
    return Geometry(np.zeros(WIDTH), np.eye(WIDTH), np.ones(WIDTH))


def to_coordinates(x, geometry):
    """Deployable map (x - centre) @ basis / sqrt(values) into standardised eigencoordinates; takes no support."""
    if not isinstance(geometry, Geometry):
        raise ValueError('geometry must come from fit_geometry or known_identity_geometry')
    centre, basis, values = (np.asarray(g, dtype=np.float64) for g in geometry)
    if centre.shape != (WIDTH,) or basis.shape != (WIDTH, WIDTH) or values.shape != (WIDTH,):
        raise ValueError('geometry has the wrong shape')
    if not (np.isfinite(centre).all() and np.isfinite(basis).all() and (np.isfinite(values) & (values > 0)).all()):
        raise ValueError('geometry must be finite with positive eigenvalues')
    return (_matrix(x) - centre) @ basis / np.sqrt(values)


def covariance_target(pairs, rho):
    """Population-frame unit-variance correlation target with signed rho per pair; axis 0 is reserved."""
    try:
        pairs = tuple(tuple(p) for p in pairs)
    except TypeError:
        raise ValueError('pairs must be an iterable of coordinate pairs') from None
    target = K.disjoint_correlation_target(WIDTH, pairs, rho)
    if any(0 in p for p in pairs):
        raise ValueError('axis 0 (PC1) is reserved')
    return target


def target_kl(pairs, rho):
    """Gaussian joint KL(N(0, target) || N(0, I)) of the declared target; a proxy only under GARCH-t7."""
    return K.gaussian_covariance_kl(covariance_target(pairs, rho), np.eye(WIDTH))


def intervention_map(pairs, rho):
    """Lower Cholesky factor L of the target: one linear map with unit population variance and L[0] = e0."""
    return np.linalg.cholesky(covariance_target(pairs, rho))


def intervene_covariance(x, pairs, rho):
    """Copy of a (375, 20) path with x[day >= 126] @ L.T; earlier days and axis 0 are unchanged."""
    out = _matrix(x, DAYS)
    out[ONSET_DAY - 1:] = out[ONSET_DAY - 1:] @ intervention_map(pairs, rho).T
    return out


def apply_nuisance(x, stratum='CLEAN'):
    """Copy of the path; SCALE_LAST_RESIDUAL_X2 doubles the last residual coordinate from day 126; CLEAN is identity."""
    out = _matrix(x, DAYS)
    if stratum == 'SCALE_LAST_RESIDUAL_X2':
        out[ONSET_DAY - 1:, -1] *= NUISANCE
    elif stratum != 'CLEAN':
        raise ValueError(f'stratum must be one of {STRATA}')
    return out
