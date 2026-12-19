from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve_triangular
from scipy.signal import lfilter

from .night_source import P, _model, _standardize
from .temporal import CONTEXT


WEIGHTS = (0., .1, .25, .5, 1.)
DECAYS = (.90, .97, .99)
SCALAR, FULL, GROUPED = 'EWMA_SCALAR', 'EWMA_FULL', 'EWMA_GROUPED'
FAMILIES = (SCALAR, FULL, GROUPED)
SCALE_FLOOR = 1e-3
TIE_TOLERANCE = 1e-12


def _cholesky(covariance):
    try:
        return np.linalg.cholesky(covariance)
    except np.linalg.LinAlgError as error:
        raise ValueError('covariance must be positive definite') from error


def _symmetric(matrix):
    return bool(np.isfinite(matrix).all() and np.allclose(matrix, matrix.swapaxes(-1, -2), atol=1e-12, rtol=1e-10))


def _innovation(innovation, scored):
    e = np.asarray(innovation, dtype=np.float64)
    if e.ndim != 3 or 0 in e.shape or not np.isfinite(e).all():
        raise ValueError('innovations must be finite with shape (paths, days, p)')
    if scored and e.shape[1] <= CONTEXT:
        raise ValueError(f'VALID QML requires more than CONTEXT={CONTEXT} days per path')
    return e


def _inputs(innovation, static, scored=False):
    e = _innovation(innovation, scored)
    c = np.asarray(static, dtype=np.float64)
    if c.shape != (e.shape[-1],) * 2 or not _symmetric(c):
        raise ValueError('static covariance must be finite, symmetric and (p, p)')
    return e, c, _cholesky(c)


def _check(family, decay, weights):
    if family not in FAMILIES or not 0 < decay < 1 or any(not 0 <= w <= 1 for w in weights):
        raise ValueError('unknown EWMA family, decay outside (0, 1) or weight outside [0, 1]')


def _scored(covariance, e):
    c = np.asarray(covariance, dtype=np.float64)
    p = e.shape[-1]
    if c.shape not in ((p, p), (*e.shape, p)):
        raise ValueError('covariance must be (p, p) or (paths, days, p, p) matching the innovations')
    c = c if c.ndim == 2 else c[:, CONTEXT:]
    if not _symmetric(c):
        raise ValueError('covariance must be finite and symmetric')
    return c


def _whiten(e, chol):
    flat = e.reshape(-1, e.shape[-1]).T
    return solve_triangular(chol, flat, lower=True, check_finite=False).T.reshape(e.shape)


def _inverse(chol):
    return solve_triangular(chol, np.eye(len(chol)), lower=True, check_finite=False)


def _qml_terms(e, covariance):
    chol = _cholesky(covariance)
    if covariance.ndim == 2:
        white = _whiten(e, chol)
        logdet = 2 * np.log(np.diag(chol)).sum()
    else:
        white = np.linalg.solve(chol, e[..., None])[..., 0]
        logdet = 2 * np.log(np.diagonal(chol, axis1=-2, axis2=-1)).sum(axis=-1)
    return .5 * (logdet + np.square(white).sum(axis=-1))


def _first_best(table, order):
    values = np.array(list(table.values()))
    if not np.isfinite(values).all():
        raise FloatingPointError('nonfinite VALID QML')
    best = values.min()
    limit = best + TIE_TOLERANCE * max(1., abs(best))
    return next(key for key in order if table[key] <= limit)


def shrink_covariance(static, candidate, weight):
    """Blend a candidate covariance with a shared or matching pathwise anchor."""
    c = np.asarray(static, dtype=np.float64)
    d = np.asarray(candidate, dtype=np.float64)
    if (not 0 <= weight <= 1 or c.ndim < 2 or c.shape[-1] != c.shape[-2]
            or (d.shape[-2:] != c.shape if c.ndim == 2 else d.shape != c.shape)):
        raise ValueError('shrinkage needs a weight in [0, 1] and matching (p, p) covariances')
    if weight == 0:
        return np.broadcast_to(c, d.shape).copy()
    if weight == 1:
        return d.copy()
    return c + weight * (d - c)


def valid_qml(innovation, covariance):
    """Mean .5*(logdet C + e'C^-1 e) over paths and days from CONTEXT onwards."""
    e = _innovation(innovation, True)
    return float(_qml_terms(e[:, CONTEXT:], _scored(covariance, e)).mean())


def select_shrinkage(innovation, static, candidate):
    """Score every registered weight by VALID QML and return (table, smallest best weight)."""
    e, c, _ = _inputs(innovation, static, scored=True)
    target = _scored(candidate, e)
    scored = e[:, CONTEXT:]
    table = {w: float(_qml_terms(scored, c if w == 0 else shrink_covariance(c, target, w)).mean()) for w in WEIGHTS}
    return table, _first_best(table, WEIGHTS)


def correction_summary(innovation, static, candidate):
    """Summarize the spectrum of each forecast relative to STATIC over the QML window."""
    e, _, chol = _inputs(innovation, static, scored=True)
    inverse = _inverse(chol)
    relative = inverse @ _scored(candidate, e) @ inverse.T
    spectrum = np.linalg.eigvalsh(relative)
    if not np.all(spectrum > 0):
        raise ValueError('relative forecast spectrum must be positive')
    return dict(relative_eigenvalue_p05=float(np.quantile(spectrum, .05)),
                relative_eigenvalue_p95=float(np.quantile(spectrum, .95)),
                relative_eigenvalue_rms_change=float(np.sqrt(np.mean(np.square(spectrum - 1)))))


def _groups(e, c, chol, family):
    p = len(c)
    if family == SCALAR:
        return np.square(_whiten(e, chol)).mean(axis=-1, keepdims=True), np.array([float(p)]), c[None]
    if p < 2:
        raise ValueError('grouped EWMA needs at least two dimensions')
    nu, vectors = np.linalg.eigh(c)
    nu, vectors = nu[::-1], vectors[:, ::-1]
    halves = (slice(0, p // 2), slice(p // 2, p))
    white = np.square(e @ vectors) / nu
    energy = np.stack([white[..., s].mean(axis=-1) for s in halves], axis=-1)
    loadings = np.stack([(vectors[:, s] * nu[s]) @ vectors[:, s].T for s in halves])
    sizes = np.array([float(s.stop - s.start) for s in halves])
    return energy, sizes, (loadings + loadings.swapaxes(-1, -2)) / 2


def _smooth(energy, decay):
    drive = np.empty_like(energy)
    drive[:, 0] = 1.
    drive[:, 1:] = (1 - decay) * energy[:, :-1]
    return lfilter([1.], [1., -decay], drive, axis=1)


def _full(e, c, chol, decay):
    n, days, p = e.shape
    drive = np.empty((n, days, p, p))
    drive[:, 0] = c
    np.multiply(e[:, :-1, :, None], e[:, :-1, None, :], out=drive[:, 1:])
    drive[:, 1:] *= 1 - decay
    forecast = lfilter([1.], [1., -decay], drive, axis=1)
    inverse = _inverse(chol)
    white = inverse @ forecast @ inverse.T
    low = np.linalg.eigvalsh(white)[..., 0] < SCALE_FLOOR
    if low.any():
        mu, vectors = np.linalg.eigh(white[low])
        loading = chol @ vectors
        lift = (loading * np.maximum(SCALE_FLOOR - mu, 0)[..., None, :]) @ loading.swapaxes(-1, -2)
        forecast[low] += (lift + lift.swapaxes(-1, -2)) / 2
    return forecast


def _candidate(e, c, chol, family, decay, groups=None):
    if family == FULL:
        return _full(e, c, chol, decay)
    energy, _, loadings = groups or _groups(e, c, chol, family)
    return np.maximum(_smooth(energy, decay), SCALE_FLOOR), loadings


def _shrunk(c, candidate, weight, shape):
    if weight == 0:
        return np.broadcast_to(c, (*shape, shape[-1])).copy()
    if isinstance(candidate, tuple):
        scale, loadings = candidate
        return c + weight * np.einsum('ntg,gij->ntij', scale - 1, loadings)
    return shrink_covariance(c, candidate, weight)


def ewma_forecast(innovation, static, family, decay, weight=1.):
    """Forecast day t from innovations through t-1, starting every path at the static covariance."""
    e, c, chol = _inputs(innovation, static)
    _check(family, decay, (weight,))
    candidate = None if weight == 0 else _candidate(e, c, chol, family, decay)
    return _shrunk(c, candidate, weight, e.shape)


def _spectral_table(spectrum, quad, sizes, logdet):
    table = {}
    for weight in WEIGHTS[1:]:
        gain = 1 + weight * (spectrum - 1)
        terms = .5 * (logdet + (sizes * np.log(gain)).sum(axis=-1) + (quad / gain).sum(axis=-1))
        table[weight] = float(terms.mean())
    return table


def _full_spectrum(e, chol, forecast):
    inverse = _inverse(chol)
    mu, vectors = np.linalg.eigh(inverse @ forecast[:, CONTEXT:] @ inverse.T)
    white = _whiten(e[:, CONTEXT:], chol)
    return mu, np.square((white[..., None, :] @ vectors)[..., 0, :])


@dataclass(frozen=True, eq=False)
class EwmaBaseline:
    """VALID-selected EWMA family, decay and weight with the full attempted QML grid."""
    family: str
    static: np.ndarray
    decay: float
    weight: float
    table: dict

    def __post_init__(self):
        static = np.array(self.static, dtype=np.float64)
        static.setflags(write=False)
        object.__setattr__(self, 'static', static)
        object.__setattr__(self, 'table', dict(self.table))
        _check(self.family, self.decay, (self.weight,))

    def forecasts(self, innovation, weights=None):
        """Return {weight: forecast} from one causal pass; defaults to the fitted weight."""
        weights = (self.weight,) if weights is None else tuple(weights)
        _check(self.family, self.decay, weights)
        e, c, chol = _inputs(innovation, self.static)
        candidate = _candidate(e, c, chol, self.family, self.decay) if any(w > 0 for w in weights) else None
        return {w: _shrunk(c, candidate, w, e.shape) for w in weights}

    def forecast(self, innovation, weight=None):
        """Forecast with the fitted decay and the fitted weight unless overridden (1. is unshrunk)."""
        weight = self.weight if weight is None else weight
        return self.forecasts(innovation, (weight,))[weight]


def select_baselines(innovation_valid, static, families=FAMILIES):
    """Tune one (decay, weight) per EWMA family by mean QML on VALID days from CONTEXT onwards."""
    e, c, chol = _inputs(innovation_valid, static, scored=True)
    static_qml = float(_qml_terms(e[:, CONTEXT:], c).mean())
    logdet = 2 * np.log(np.diag(chol)).sum()
    fitted = {}
    for family in families:
        _check(family, DECAYS[0], WEIGHTS)
        groups = None if family == FULL else _groups(e, c, chol, family)
        table = {}
        for decay in DECAYS:
            candidate = _candidate(e, c, chol, family, decay, groups)
            if family == FULL:
                spectrum, quad = _full_spectrum(e, chol, candidate)
                sizes = np.ones(1)
            else:
                energy, sizes, _ = groups
                spectrum, quad = candidate[0][:, CONTEXT:], energy[:, CONTEXT:] * sizes
            table[(decay, 0.)] = static_qml
            table.update({(decay, w): v for w, v in _spectral_table(spectrum, quad, sizes, logdet).items()})
        order = sorted(table, key=lambda key: (key[1], table[(key[0], 1.)]))
        decay, weight = _first_best(table, order)
        fitted[family] = EwmaBaseline(family, c, decay, weight, table)
    return fitted


def _f1_parameters():
    model = _model()
    factors, residue = model['factors'], model['resid']
    om, al, ga, be = (np.array([f[key] for f in factors], dtype=np.float64) for key in ('omega', 'alpha', 'gamma', 'beta'))
    correlation = np.asarray(model['factor_innov_corr'], dtype=np.float64) + 1e-10 * np.eye(len(factors))
    return (np.asarray(model['U'], dtype=np.float64), np.asarray(model['lam'], dtype=np.float64),
            om, al, ga, be, residue['alpha'], residue['beta'], correlation)


def f1_observed_parameter_forecast(raw, scale=None):
    """Evaluator-only F1 covariance for day t from observed raw days before t under the known synthetic parameters."""
    x = np.asarray(raw, dtype=np.float64)
    if x.ndim != 3 or x.shape[-1] != P or 0 in x.shape or not np.isfinite(x).all():
        raise ValueError('F1 filter needs finite observed raw paths (paths, days, p20)')
    u, lam, om, al, ga, be, ra, rb, correlation = _f1_parameters()
    k = len(om)
    projected = x @ u
    xf = projected[:, :-1, :k]
    factor_drive = np.empty((*x.shape[:2], k))
    factor_drive[:, 0] = om / (1 - al - ga / 2 - be)
    factor_drive[:, 1:] = om + (al + ga * (xf < 0)) * xf**2
    hf = np.stack([lfilter([1.], [1., -b], factor_drive[..., j], axis=1) for j, b in enumerate(be)], axis=-1)
    resid_drive = np.empty(x.shape[:2])
    resid_drive[:, 0] = 1.
    resid_drive[:, 1:] = (1 - ra - rb) + ra * (projected[:, :-1, k:] ** 2 / lam[k:]).mean(axis=-1)
    he = lfilter([1.], [1., -rb], resid_drive, axis=1)
    loading = u[:, :k] * np.sqrt(hf)[..., None, :]
    residual = (u[:, k:] * lam[k:]) @ u[:, k:].T
    covariance = (loading @ correlation) @ loading.swapaxes(-1, -2) + he[..., None, None] * residual
    covariance = _standardize((covariance + covariance.swapaxes(-1, -2)) / 2, scale)
    if not np.isfinite(covariance).all():
        raise FloatingPointError('nonfinite F1 filtered covariance')
    _cholesky(covariance)
    return covariance
