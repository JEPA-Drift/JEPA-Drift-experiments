"""NumPy-only log factors of a variable-stake bet on one bounded projection of an odd feature (ticks are one-based).

Factor: F_t = 1 + stake_t * tanh(a_t' z_t) with |stake_t| <= 1, so F_t is positive for every finite projection.
Mean one: suppose that, given the past, an innovation r_t has the law of -r_t, z_t is an odd function of r_t fixed by
the past, and a_t and stake_t are fixed by the past. Then tanh(a_t' z_t) is bounded and odd in r_t, its conditional
mean is zero, and E[F_t | past] = 1 + stake_t * 0 = 1.
Scope: the caller supplies the feature, the directions and the stakes and owns these assumptions. Arrays cannot show
them. This module returns daily log factors only; it accumulates nothing and states no threshold.
"""
from types import MappingProxyType

import numpy as np

CONTRACT = MappingProxyType(dict(
    features="(paths, ticks, K) odd features of innovations about the TRUE conditional centre",
    directions="(K,), (ticks, K) or (paths, ticks, K); entry t is fixed before feature t is seen",
    stakes="scalar, (ticks,) or (paths, ticks) in [-1, 1]; entry t is fixed before feature t is seen",
    output="(paths, ticks) natural-log factors",
    clock="column t - 1 holds one-based tick t in every array; nothing is lagged, shifted or accumulated here",
    unverified="oddness, conditional symmetry, the centre and predictability are caller assumptions, never inferred"))


def _real(values, name):
    array = np.asarray(values)
    if array.dtype.kind not in "iuf" or array.size == 0:
        raise ValueError(f"{name} must be a nonempty real array")
    array = array.astype(np.float64)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def log_odd_bet_factors(features, directions, stakes):
    """(paths, ticks) log(1 + stake * tanh(direction' feature)) under CONTRACT, stable up to |stake| = 1."""
    z, a, stake = _real(features, "features"), _real(directions, "directions"), _real(stakes, "stakes")
    if z.ndim != 3:
        raise ValueError(f"features must have axes (paths, ticks, K), got {z.shape}")
    if a.shape not in (z.shape[2:], z.shape[1:], z.shape):
        raise ValueError(f"directions must have shape (K,), (ticks, K) or (paths, ticks, K), got {a.shape}")
    if stake.shape not in ((), z.shape[1:2], z.shape[:2]):
        raise ValueError(f"stakes must be a scalar or have shape (ticks,) or (paths, ticks), got {stake.shape}")
    if (np.abs(stake) > 1.0).any():
        raise ValueError("stakes must lie in [-1, 1]")
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        projection, size = np.sum(a * z, axis=-1), np.abs(stake)
        signed = np.where(stake < 0.0, -projection, projection)
        change, decay = size * np.tanh(signed), 2.0 * np.minimum(signed, 0.0)
        near_zero = np.logaddexp(np.log1p(size) + decay, np.log1p(-size)) - np.logaddexp(decay, 0.0)
        log_f = np.where(change > -0.5, np.log1p(change), near_zero)
    if not (np.isfinite(projection).all() and np.isfinite(log_f).all()):
        raise ValueError("projections must keep every log factor finite")
    return log_f
