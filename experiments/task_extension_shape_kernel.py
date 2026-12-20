"""Online scatter kernel: classical, radially winsorised, and angular EWMA second moments on one dispersion level.

Provenance: the radially winsorised second moment min(1, c / |x|^2) x x' is the winsorising radial function of
Raymaekers and Rousseeuw (2019), J. Multivariate Anal., doi:10.1016/j.jmva.2018.11.010, with c a fixed
RADIUS_QUANTILE quantile of |x|^2 fitted on FIT/DEV rows only by ``fit_radius``. The angular arm is the
p-scaled spatial-sign second moment p x x' / |x|^2; for a zero row its direction is undefined, so the zero
contribution it receives is a convention, not a limit. Each arm is renormalised to the mean diagonal of the
strictly past classical EWMA and shrunk to .8 C + .2 level I, so the arms share one dispersion level, one
identity coefficient, and one SPD guarantee; the mean EWMA is shared and not robustified. The identity start,
decay, strictly past states, forecast scaling, and timing follow the frozen ``experiments.task_robust_directions``:
an arm's seconds cover its renormalisation, shrinkage, solve, and EWMA update, while the shared level, mean
update, and forecast scaling are untimed. Because every state starts at I its trace stays positive, so the
tr E == 0 guard in ``shrunk_scatter`` only fires for callers passing raw zero states.
"""
from time import perf_counter

import numpy as np


NAMES = ("CLASSICAL", "WINSOR_RADIAL", "ANGULAR")
DECAY, SHRINK, RADIUS_QUANTILE, VARIANCE_FLOOR = .95, .2, .95, 1e-12


def _radius(radius):
    """Return a validated finite positive winsorising radius as a float."""
    radius = float(radius)
    if not np.isfinite(radius) or radius <= 0:
        raise ValueError("the winsorising radius must be finite and positive")
    return radius


def fit_radius(rows, quantile=RADIUS_QUANTILE):
    """Return the fixed ``quantile`` of the squared row norm of FIT/DEV ``rows`` as the winsorising radius c."""
    rows = np.asarray(rows, dtype=float)
    if rows.ndim < 2 or not rows.size or not np.isfinite(rows).all():
        raise ValueError("the radius needs finite, non-empty rows")
    if not 0 < quantile <= 1:
        raise ValueError("the radius quantile must lie in (0, 1]")
    rows = rows.reshape(-1, rows.shape[-1])
    return _radius(np.quantile((rows * rows).sum(axis=-1), quantile))


def contribution(name, rows, *, radius=None):
    """Return the batched second-moment contribution of one arm for ``rows``; zero rows contribute exactly zero."""
    rows = np.asarray(rows, dtype=float)
    outer = rows[..., :, None] * rows[..., None, :]
    if name == "CLASSICAL":
        return outer
    squared = (rows * rows).sum(axis=-1)
    positive = squared > 0
    safe = np.where(positive, squared, 1.)
    if name == "WINSOR_RADIAL":
        weight = np.minimum(1., _radius(radius) / safe)
    elif name == "ANGULAR":
        weight = rows.shape[-1] / safe
    else:
        raise ValueError(f"unknown scatter arm {name!r}")
    return np.where(positive, weight, 0.)[..., None, None] * outer


def initial_states(n, width):
    """Return the identity-started EWMA scatter state of every arm, as in the frozen module."""
    eye = np.broadcast_to(np.eye(width), (n, width, width))
    return {name: eye.copy() for name in NAMES}


def update_state(state, name, rows, *, radius, decay=DECAY):
    """Return ``decay * state + (1 - decay) * contribution(name, rows)``, the post-day EWMA scatter state."""
    return decay * state + (1. - decay) * contribution(name, rows, radius=radius)


def dispersion_level(classical):
    """Return the mean diagonal of the classical EWMA state, the dispersion level shared by every arm."""
    return np.trace(classical, axis1=-2, axis2=-1) / classical.shape[-1]


def shrunk_scatter(state, level, *, shrink=SHRINK):
    """Return (1 - shrink) level E / (tr E / p) + shrink level I, with level I in place of the shape if tr E == 0."""
    state, level = np.asarray(state, dtype=float), np.asarray(level, dtype=float)
    if not np.all(np.isfinite(level) & (level > 0)) or not 0 < shrink <= 1:
        raise ValueError("shrinkage needs a finite positive level and a coefficient in (0, 1]")
    width = state.shape[-1]
    eye = np.eye(width)
    trace = np.trace(state, axis1=-2, axis2=-1)
    positive = trace > 0
    scale = np.where(positive, level * width / np.where(positive, trace, 1.), 0.)
    shape = scale[..., None, None] * state + np.where(positive, 0., level)[..., None, None] * eye
    return (1. - shrink) * shape + (shrink * level)[..., None, None] * eye


def shape_forecasts(paths, *, radius, decay=DECAY, shrink=SHRINK, timings=None):
    """Return ``(NAMES, forecasts)`` with z = w.x / sqrt(w.S.w), w = solve(S, m), every day from strictly past state."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or not paths.size or not np.isfinite(paths).all():
        raise ValueError("shape forecasts need finite path-by-time-by-axis inputs")
    if not 0 < decay < 1:
        raise ValueError("the EWMA decay must lie in (0, 1)")
    radius = _radius(radius)
    n, days, width = paths.shape
    states = initial_states(n, width)
    mean = np.zeros((n, width))
    forecasts = np.empty((n, days, len(NAMES)))
    seconds = dict.fromkeys(NAMES, 0.)
    for day in range(days):
        current = paths[:, day]
        level = dispersion_level(states["CLASSICAL"])
        for index, name in enumerate(NAMES):
            started = perf_counter()
            scatter = shrunk_scatter(states[name], level, shrink=shrink)
            direction = np.linalg.solve(scatter, mean[..., None])[..., 0]
            seconds[name] += perf_counter() - started
            variance = np.einsum("ni,nij,nj->n", direction, scatter, direction)
            numerator = (direction * current).sum(axis=-1)
            forecasts[:, day, index] = np.divide(numerator, np.sqrt(np.maximum(variance, VARIANCE_FLOOR)),
                                                 out=np.zeros_like(numerator), where=variance > 0)
        for name in NAMES:
            started = perf_counter()
            states[name] = update_state(states[name], name, current, radius=radius, decay=decay)
            seconds[name] += perf_counter() - started
        mean = decay * mean + (1. - decay) * current
    if timings is not None:
        timings["PATHS"] = timings.get("PATHS", 0) + n
        for name, spent in seconds.items():
            timings[name] = timings.get(name, 0.) + spent
    return NAMES, forecasts
