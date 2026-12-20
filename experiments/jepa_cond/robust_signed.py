"""Signed betting wealth for conditionally centrally symmetric fixed projections."""
import math

import numpy as np


VARIANCE_FLOOR = 1e-12


def signed_log_factors(projected, *, soft=None, stake=.15):
    """Return positive then negative expert log factors, fair given conditional central symmetry."""
    a = np.asarray(projected)
    if a.ndim != 3 or a.size == 0 or a.dtype.kind not in 'iuf' or not np.isfinite(a).all():
        raise ValueError('signed factors require a finite (paths, days, directions) projection tensor')
    z = a.astype(np.float64)
    z = np.concatenate((z, -z), axis=-1)
    if soft is None:
        if isinstance(stake, (bool, np.bool_)) or not 0 < stake < 1:
            raise ValueError('sign stake must lie strictly between zero and one')
        return np.log1p(stake * np.sign(z))
    if isinstance(soft, (bool, np.bool_)) or not 0 < soft < math.inf:
        raise ValueError('soft slope must be finite and positive')
    with np.errstate(over='ignore', under='ignore'):
        return math.log(2.) - np.logaddexp(0., -2. * (soft * z))


def epoch_log_wealth(log_factors):
    """Return log wealth of the equal expert and start-day mixture, a martingale for fair factors."""
    b = np.asarray(log_factors)
    if b.ndim != 3 or b.size == 0 or b.dtype.kind not in 'iuf':
        raise ValueError('epoch wealth requires numeric (paths, days, experts) log factors')
    b = b.astype(np.float64)
    if np.isnan(b).any() or np.isposinf(b).any():
        raise ValueError('log factors must not contain NaN or positive infinity')
    paths, days, experts = b.shape
    with np.errstate(divide='ignore'):
        inactive = np.log(np.arange(days - 1, -1, -1, dtype=np.float64))
    offset = math.log(days) + math.log(experts)
    running = np.full((paths, experts), -np.inf)
    out = np.empty((paths, days))
    for t in range(days):
        running = np.logaddexp(running, 0.) + b[:, t]
        out[:, t] = np.logaddexp.reduce(np.logaddexp(inactive[t], running), axis=-1) - offset
    return out


def predictable_projections(standardized, *, decay=.95):
    """Return past-scaled and past-direction projections that keep conditional central symmetry."""
    x = np.asarray(standardized)
    if (x.ndim != 3 or x.size == 0 or x.dtype.kind not in 'iuf' or not np.isfinite(x).all()
            or isinstance(decay, (bool, np.bool_)) or not 0 < decay < 1):
        raise ValueError('predictable projections need finite three-dimensional values and decay in (0,1)')
    x = x.astype(np.float64)
    variance = np.ones((x.shape[0], x.shape[2]))
    mean = np.zeros_like(variance)
    scaled = np.empty_like(x)
    directional = np.empty((*x.shape[:2], 1))
    with np.errstate(over='raise', invalid='raise', under='ignore'):
        for t in range(x.shape[1]):
            current = x[:, t]
            scaled[:, t] = current / np.sqrt(np.maximum(variance, VARIANCE_FLOOR))
            norm = np.linalg.norm(mean, axis=-1, keepdims=True)
            weight = np.divide(mean, norm, out=np.zeros_like(mean), where=norm > 0)
            directional[:, t, 0] = (current * weight).sum(axis=-1)
            variance = decay * variance + (1 - decay) * current ** 2
            mean = decay * mean + (1 - decay) * current
    return scaled, directional
