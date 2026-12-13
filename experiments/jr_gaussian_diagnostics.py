from typing import NamedTuple

import numpy as np

from experiments.jr_gaussian_data import NumericUnsafe, _probe
from jepadrift.jepa.jr_gaussian import FAIL, INCONCLUSIVE, NOT_EVALUABLE, PASS, epoch_gates, geometry


__all__ = [
    "central_block", "merge_moments", "merge_canonical", "shape_stats", "geometry", "fit_probe",
    "sensitivity", "sensitivity_ratio", "epoch_gates", "utility_gate", "repeatability_gate",
]


class MomentExportBlocked(ValueError):
    code = "BLOCKED_INTEGRITY"


class Moments(NamedTuple):
    n: int
    mu: np.ndarray
    M2: np.ndarray
    M3: np.ndarray
    M4: np.ndarray
    amax: np.ndarray


def central_block(rows):
    x = np.asarray(rows, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2 or not x.size or not np.isfinite(x).all():
        raise MomentExportBlocked("expected a nonempty finite moment block")
    with np.errstate(over="raise", invalid="raise"):
        origin = x[0]
        shifted = x - origin
        mean = shifted.mean(0)
        mean += (shifted - mean).mean(0)
        centered = shifted - mean
        square = centered ** 2
        return Moments(len(x), origin + mean, square.sum(0), (square * centered).sum(0),
                       (square ** 2).sum(0), np.abs(x).max(0))


def merge_moments(left, right):
    if left.n < 1 or right.n < 1 or left.mu.shape != right.mu.shape:
        raise MomentExportBlocked("incompatible moment blocks")
    na, nb = float(left.n), float(right.n)
    n = na + nb
    delta = right.mu - left.mu
    with np.errstate(over="raise", invalid="raise"):
        m2 = left.M2 + right.M2 + delta**2 * na * nb / n
        m3 = (left.M3 + right.M3 + delta**3 * na * nb * (na - nb) / n**2
              + 3 * delta * (na * right.M2 - nb * left.M2) / n)
        m4 = (left.M4 + right.M4 + delta**4 * na * nb * (na**2 - na * nb + nb**2) / n**3
              + 6 * delta**2 * (na**2 * right.M2 + nb**2 * left.M2) / n**2
              + 4 * delta * (na * right.M3 - nb * left.M3) / n)
        return Moments(left.n + right.n, left.mu + delta * nb / n, m2, m3, m4,
                       np.maximum(left.amax, right.amax))


def merge_canonical(blocks):
    ordered = sorted(blocks, key=lambda item: item[0])
    if not ordered or any(type(index) is not int or index != i for i, (index, _) in enumerate(ordered)):
        raise MomentExportBlocked("canonical moment blocks must have each consecutive index once")
    result = ordered[0][1]
    for _, block in ordered[1:]:
        result = merge_moments(result, block)
    return result


def shape_stats(moments):
    if moments.n < 1 or not all(np.isfinite(v).all() for v in moments[1:]) or (moments.M2 < 0).any():
        raise MomentExportBlocked("nonfinite or negative second moment")
    m2 = moments.M2 / moments.n
    na = (moments.n < 4) | (np.sqrt(m2) <= 2**10 * np.finfo(np.float64).eps * moments.amax)
    skew = np.full_like(m2, np.nan)
    excess = skew.copy()
    usable = ~na
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        skew[usable] = (moments.M3[usable] / moments.n) / m2[usable]**1.5
        excess[usable] = (moments.M4[usable] / moments.n) / m2[usable]**2 - 3
    if (not np.isfinite(skew[usable]).all() or not np.isfinite(excess[usable]).all()
            or np.any(excess[usable] < skew[usable] ** 2 - 2 - 1e-9)):
        raise MomentExportBlocked("nonfinite shape or Pearson inequality violation")
    return skew, excess, na


def fit_probe(z, targets, masks):
    features, values = (np.asarray(item, dtype=np.float64) for item in (z, targets))
    chosen = np.asarray(masks)
    if (features.ndim != 2 or values.ndim != 2 or len(features) != len(values)
            or not features.shape[1] or chosen.shape != values.shape or chosen.dtype != bool
            or not np.isfinite(features).all() or not np.isfinite(values[chosen]).all()):
        raise ValueError("invalid masked probe inputs")
    intercept = np.full(values.shape[1], np.nan)
    coef = np.zeros((features.shape[1], values.shape[1]))
    statuses = []
    counts = chosen.sum(0)
    for col, keep in enumerate(chosen.T):
        if counts[col]:
            intercept[col], coef[:, col], status = _probe(features[keep], values[keep, col])
        else:
            status = NOT_EVALUABLE
        statuses.append(status)
    return {"coef": coef, "intercept": intercept, "status": tuple(statuses), "counts": counts}


def sensitivity(G, C, sigma, shifts):
    cross, cov, source, delta = (np.asarray(v, dtype=np.float64) for v in (G, C, sigma, shifts))
    if (cross.ndim != 2 or delta.ndim != 2 or cross.shape[1] != delta.shape[0]
            or cov.shape != (cross.shape[0],) * 2 or source.shape != (cross.shape[1],) * 2
            or not all(np.isfinite(v).all() for v in (cross, cov, source, delta))
            or not np.allclose(cov, cov.T, atol=1e-15, rtol=1e-10)
            or not np.allclose(source, source.T, atol=1e-15, rtol=1e-10)):
        raise ValueError("incompatible sensitivity inputs")
    eigen, axes = np.linalg.eigh((cov + cov.T) / 2)
    information = np.full(delta.shape[1], np.nan)
    status = np.full(delta.shape[1], NOT_EVALUABLE, dtype=object)
    if not eigen.size or eigen[-1] <= 0 or eigen[0] < -1e-10 * eigen[-1]:
        return {"information": information, "status": status, "rank": 0}
    keep = eigen > 1e-10 * eigen[-1]
    rank = int(keep.sum())
    if eigen[-1] / eigen[keep][0] > 1e8:
        return {"information": information, "status": status, "rank": rank}
    try:
        chol = np.linalg.cholesky((source + source.T) / 2)
        shift = cross @ np.linalg.solve(chol.T, np.linalg.solve(chol, delta))
    except np.linalg.LinAlgError as error:
        raise NumericUnsafe("source covariance is not positive definite") from error
    coord = axes.T @ shift
    valid = np.linalg.norm(coord[~keep], axis=0) <= 1e-6 * np.maximum(np.linalg.norm(shift, axis=0), 1e-12)
    information[valid] = .5 * ((coord[keep][:, valid] ** 2) / eigen[keep, None]).sum(0)
    status[valid] = PASS
    return {"information": information, "status": status, "rank": rank}


def sensitivity_ratio(candidate, comparator):
    numerator, denominator = (np.asarray(value["information"], dtype=np.float64)
                              for value in (candidate, comparator))
    if numerator.shape != denominator.shape:
        raise ValueError("sensitivity directions must match")
    good = np.isfinite(numerator) & np.isfinite(denominator) & (denominator >= 1e-6)
    return np.divide(numerator, denominator, where=good, out=np.full(numerator.shape, np.nan))


def utility_gate(masked_gain, full_gain, masked_lower, full_lower, ratios):
    measures = np.array([masked_gain, full_gain, masked_lower, full_lower], dtype=np.float64)
    if not np.isfinite(measures).all():
        return NOT_EVALUABLE
    medians = []
    for family in ("F0_ISOTROPIC_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL"):
        raw = np.asarray(ratios.get(family, ()), dtype=np.float64)
        if raw.shape != (16,) or np.count_nonzero(np.isfinite(raw)) < 12:
            return NOT_EVALUABLE
        medians.append(float(np.median(raw[np.isfinite(raw)])))
    if min(masked_gain, full_gain) < .05 or min(medians) < .50:
        return FAIL
    return PASS if min(masked_lower, full_lower) > 0 else INCONCLUSIVE


def repeatability_gate(screen, replication=None):
    if len(screen) != 5:
        return NOT_EVALUABLE
    if sum(value == PASS for value in screen) < 4:
        return FAIL
    if replication is None:
        return PASS
    if len(replication) != 9:
        return NOT_EVALUABLE
    return PASS if all(value == PASS for value in replication) else FAIL
