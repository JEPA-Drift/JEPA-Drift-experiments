"""Fixed two-window monitor kernel for frozen representation rows, with no learned readout."""
from dataclasses import dataclass

import numpy as np

from experiments.jepa_cond.audit_metrics import first_hits, rank_boundary
from experiments.masked_night_data import (
    CAL, CLEAN, HOLD, NORM, ONSET, PRIVATE_SCALE_X2, TICKS)

WIDTHS, FIRST_TICK = (16, 32, 64), 65
ALPHAS = (0.01, 0.025, 0.05)
STRATA = (CLEAN, PRIVATE_SCALE_X2)
MEAN_BANK, SECOND_MOMENT_BANK = "MEAN_BANK", "SECOND_MOMENT_BANK"
BANKS = (MEAN_BANK, SECOND_MOMENT_BANK)
OK, NONFINITE, DEAD, SATURATED = "OK", "NONFINITE", "DEAD", "SATURATED"
NO_ALARM, INVALID = -1, 0
LOSS_CAP = 125
USEFUL_FIRST, USEFUL_LAST = ONSET + 1, ONSET + LOSS_CAP
CONSTANT_RTOL = 1e-6


@dataclass(frozen=True, eq=False)
class Reference:
    """NORM center and scale of the active columns, with the active mask over input columns."""
    center: np.ndarray
    scale: np.ndarray
    active: np.ndarray


@dataclass(frozen=True)
class Threshold:
    """Composite strict CAL boundary, valid for paths of at most ticks and not anytime valid."""
    boundary: float
    alpha: float
    rank_level: float
    binding: tuple
    stratum_boundaries: dict
    n_base: int
    ticks: int


def _numeric(name, values, ndim):
    array = np.asarray(values)
    if array.ndim != ndim or array.size == 0 or array.dtype.kind not in "iuf":
        raise ValueError(f"{name} must be a nonempty numeric array with {ndim} axes")
    return array


def _require_role(role, expected):
    if role != expected:
        raise ValueError(f"expected role {expected!r}, got {role!r}")


def _paired(values, bases):
    bases = np.asarray(bases)
    if bases.ndim != 1 or bases.size == 0 or len(np.unique(bases)) != len(bases):
        raise ValueError("bases must be a nonempty vector of unique independent base ids")
    if set(values) != set(STRATA):
        raise ValueError(f"expected exactly the strata {STRATA}, got {tuple(values)}")
    arrays = {stratum: _numeric(stratum, values[stratum], 1) for stratum in STRATA}
    if any(array.shape != bases.shape for array in arrays.values()):
        raise ValueError("every stratum needs one value per base, in the order of bases")
    return arrays


def _checked_hits(hits, ticks):
    hits = _numeric("first hits", hits, 1)
    if hits.dtype.kind != "i" or hits.min() < NO_ALARM or hits.max() > ticks:
        raise ValueError(f"first hits must be integers in [{NO_ALARM}, {ticks}]")
    return hits


def fit_reference(rows, role):
    """Fit column center and scale on (n, d) NORM rows, dropping columns constant in NORM."""
    _require_role(role, NORM)
    x = _numeric("NORM rows", rows, 2).astype(np.float64)
    if len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("NORM rows must be finite with at least two rows")
    center, scale = x.mean(axis=0), x.std(axis=0)
    if not np.isfinite(scale).all():
        raise ValueError("NORM scale overflows float64")
    floor = np.maximum(CONSTANT_RTOL * np.abs(x).max(axis=0), np.finfo(np.float64).tiny)
    active = scale > floor
    return Reference(center[active], scale[active], active)


def _leading(passed):
    return len(passed) if passed.all() else int(passed.argmin())


def _path_status(path, z):
    finite = np.isfinite(path).all(axis=1) & np.isfinite(z).all(axis=1)
    if z.shape[1] == 0:
        return (DEAD if finite.all() else NONFINITE), 0
    tick = np.arange(len(z))
    changed = np.append(True, (z[1:] != z[:-1]).any(axis=1))
    stale = tick - np.maximum.accumulate(np.where(changed, tick, 0)) >= 2 * WIDTHS[0] - 1
    valid = _leading(finite & ~stale)
    if not finite.all():
        return NONFINITE, valid
    if not stale.any():
        return OK, valid
    return (SATURATED if changed[1:].any() else DEAD), valid


def _block(area, top, left, width):
    bottom, right = top + width, left + width
    return area[bottom, right] - area[top, right] - area[bottom, left] + area[top, left]


def _score_path(z):
    """Return w|dm|^2/(2d), w|dM|_F^2/(2d(d+1)) (mean 1 for iid N(0, I)) and finite tick count."""
    ticks, dim = z.shape
    # ponytail: O(ticks^2) Gram per path, use sliding moments for horizons far above 375
    # ponytail: global prefix sums cancel, use block doubling if rows exceed about 1e3 NORM scales
    total, area = np.zeros((ticks + 1, dim)), np.zeros((ticks + 1, ticks + 1))
    total[1:] = z.cumsum(axis=0)
    area[1:, 1:] = ((z @ z.T) ** 2).cumsum(axis=0).cumsum(axis=1)
    mean, second = np.full((2, ticks), -np.inf)
    for width in WIDTHS:
        end = np.arange(max(FIRST_TICK, 2 * width), ticks + 1)
        middle, start = end - width, end - 2 * width
        contrast = total[end] - 2.0 * total[middle] + total[start]
        shift = (contrast ** 2).sum(axis=1) / (2 * width * dim)
        energy = (_block(area, middle, middle, width) + _block(area, start, start, width)
                  - 2.0 * _block(area, start, middle, width))
        spread = energy / (2 * width * dim * (dim + 1))
        mean[end - 1] = np.maximum(mean[end - 1], shift)
        second[end - 1] = np.maximum(second[end - 1], np.maximum(spread, 0.0))
    finite = np.isfinite(area.diagonal()[1:]) & (mean < np.inf) & (second < np.inf)
    return mean, second, _leading(finite)


def score_paths(reference, paths):
    """Map (n, T, d) rows to {bank: (n, T)} scores, NaN from first failure, and (n,) status."""
    rows = _numeric("paths", paths, 3)
    n, ticks, columns = rows.shape
    if columns != reference.active.size:
        raise ValueError(f"expected {reference.active.size} columns, got {columns}")
    scores = {bank: np.full((n, ticks), np.nan) for bank in BANKS}
    status = []
    for i, path in enumerate(rows):
        with np.errstate(over="ignore", invalid="ignore"):
            z = (path[:, reference.active].astype(np.float64) - reference.center) / reference.scale
            label, valid = _path_status(path, z)
            if valid:
                z[valid:] = 0.0
                mean, second, scored = _score_path(z)
                label = NONFINITE if label == OK and scored < ticks else label
                valid = min(valid, scored)
                scores[MEAN_BANK][i, :valid] = mean[:valid]
                scores[SECOND_MOMENT_BANK][i, :valid] = second[:valid]
        status.append(label)
    return scores, np.array(status)


def calibrate(maxima, bases, *, role, alpha, ticks=TICKS):
    """Return the largest per-stratum rank boundary from one bank's {stratum: (n,)} CAL maxima."""
    _require_role(role, CAL)
    boundaries = {}
    for stratum, values in _paired(maxima, bases).items():
        boundaries[stratum], level = rank_boundary(values, alpha)
        if values.min() == values.max():
            raise ValueError(f"{stratum} CAL maxima are all identical, no threshold is defined")
    boundary = max(boundaries.values())
    binding = tuple(stratum for stratum in STRATA if boundaries[stratum] == boundary)
    return Threshold(boundary, alpha, level, binding, boundaries, len(values), ticks)


def first_alarms(scores, threshold):
    """Return one-based first ticks above boundary, INVALID if NaN comes first, else NO_ALARM."""
    scores = _numeric("scores", scores, 2)
    if scores.shape[1] > threshold.ticks:
        raise ValueError(f"scores extend past the calibrated horizon of {threshold.ticks} ticks")
    failed = np.logical_or.accumulate(np.isnan(scores), axis=1)
    hits = first_hits(np.where(failed, -np.inf, scores), threshold.boundary)
    return np.where((hits == NO_ALARM) & failed[:, -1], INVALID, hits)


def horizon_risk(hits, bases, *, role, ticks=TICKS):
    """Return finite-horizon HOLD alarm risk per stratum, None if any of its hits is INVALID."""
    _require_role(role, HOLD)
    report = {}
    for stratum, values in _paired(hits, bases).items():
        values = _checked_hits(values, ticks)
        n_alarm, n_invalid = int((values > 0).sum()), int((values == INVALID).sum())
        report[stratum] = {"n_base": len(values), "n_alarm": n_alarm, "n_invalid": n_invalid,
                           "risk": None if n_invalid else n_alarm / len(values)}
    return report


def alarm_outcomes(hits, *, ticks=TICKS):
    """Partition (n,) first hits, with useful delay and capped loss counting the alarm tick."""
    hits = _checked_hits(hits, ticks)
    if ticks < USEFUL_LAST:
        raise ValueError(f"event outcomes need at least {USEFUL_LAST} ticks, got {ticks}")
    useful = (hits >= USEFUL_FIRST) & (hits <= USEFUL_LAST)
    invalid = hits == INVALID
    delay = np.where(useful, hits - float(ONSET), np.nan)
    loss = np.where(useful, delay, np.where(invalid, np.nan, float(LOSS_CAP)))
    return {"prealarm": (hits > 0) & (hits < USEFUL_FIRST), "useful": useful,
            "late": hits > USEFUL_LAST, "no_alarm": hits == NO_ALARM, "invalid": invalid,
            "delay": delay, "loss": loss}
