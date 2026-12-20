import math

import numpy as np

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
