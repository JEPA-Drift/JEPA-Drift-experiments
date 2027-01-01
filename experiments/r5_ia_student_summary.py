"""Summarize paired first alarms, with 0 denoting censoring."""

import math
from collections.abc import Mapping

import numpy as np
from scipy.stats import t as student_t

from experiments.pca_info_online import cp_bounds, tango_interval

ARMS = ("M", "C", "SM", "SC", "P", "G")
HORIZON = 250
USEFUL_DAYS = 64
TAIL = 0.05
EQUIVALENCE_MARGIN = 0.01
RISK_LIMIT = 0.06
RISK_GATES = ("equivalence_gate", "upper_a_gate", "upper_b_gate")
CODE_LIMITS = {"first": (0, HORIZON), "twin": (0, HORIZON), "onset": (33, 187)}


def _codes(values, kind):
    array = np.asarray(values)
    low, high = CODE_LIMITS[kind]
    if array.dtype.kind not in "iu" or array.size == 0:
        raise ValueError(f"{kind} must be a nonempty integer array")
    if array.min() < low or array.max() > high:
        raise ValueError(f"{kind} must lie in {low}..{high}")
    return array.astype(np.int64)


def _vectors(*pairs):
    arrays = [_codes(values, kind) for values, kind in pairs]
    if arrays[0].ndim != 1 or any(a.shape != arrays[0].shape for a in arrays):
        raise ValueError("codes must be one-dimensional with equal length")
    return arrays


def _tally(masks, n):
    counts = {name: int(np.count_nonzero(mask)) for name, mask in masks.items()}
    if sum(counts.values()) != n:
        raise RuntimeError("table does not total n")
    return counts


def _cross(a, b):
    masks = {"a_only": a & ~b, "b_only": b & ~a, "both": a & b, "neither": ~(a | b)}
    return _tally(masks, a.size)


def _upper95(alarms, n):
    return float(cp_bounds(alarms, n, TAIL)[1])


def _load_part(part, n):
    if not isinstance(part, Mapping) or "bases" not in part:
        raise ValueError("each part must be a mapping with a bases column")
    columns = {name: part[name] for name in part}
    for name, array in columns.items():
        if not isinstance(name, str) or not isinstance(array, np.ndarray):
            raise ValueError("each part must map string names to arrays")
        if array.ndim == 0 or array.dtype.kind not in "biuf":
            raise ValueError(f"{name} must be a real numeric column")
        if not np.isfinite(array).all():
            raise ValueError(f"{name} holds nonfinite values")
        if name in CODE_LIMITS:
            _codes(array, name)
    bases = columns["bases"]
    size = bases.size
    if bases.ndim != 1 or bases.dtype.kind not in "iu" or size == 0:
        raise ValueError("bases must be a nonempty integer vector")
    if any(len(array) != size for array in columns.values()):
        raise ValueError("every column must have one row per base")
    start = int(bases[0])
    if start < 0 or start + size > n:
        raise ValueError("bases must lie in 0..n-1")
    if not np.array_equal(bases, np.arange(start, start + size)):
        raise ValueError("bases must be strictly consecutive within a part")
    return start, columns


def merge_ranges(parts, n):
    """Join the parts of one cohort in base order, covering 0..n-1 exactly once."""
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 1:
        raise ValueError("n must be a positive integer")
    loaded = sorted((_load_part(part, n) for part in parts), key=lambda item: item[0])
    if not loaded:
        raise ValueError("at least one part is required")
    schemas = [
        {name: (array.dtype, array.shape[1:]) for name, array in columns.items()}
        for _, columns in loaded
    ]
    if any(schema != schemas[0] for schema in schemas):
        raise ValueError("parts differ in column names, dtypes or trailing shapes")
    cursor = 0
    for start, columns in loaded:
        if start != cursor:
            raise ValueError("bases are duplicated or missing across parts")
        cursor += columns["bases"].size
    if cursor != n:
        raise ValueError("parts do not cover all n bases")
    return {
        name: np.concatenate([columns[name] for _, columns in loaded])
        for name in schemas[0]
    }


def absolute_risk(first):
    """Summarise alarms for one arm; daily_first_alarms[0] is day 1."""
    (first,) = _vectors((first, "first"))
    n = int(first.size)
    days = np.bincount(first, minlength=HORIZON + 1).tolist()
    alarms = n - days[0]
    return {
        "n": n,
        "alarms": alarms,
        "risk": alarms / n,
        "upper95": _upper95(alarms, n),
        "daily_first_alarms": days[1:],
        "censored": days[0],
    }


def paired_risk(first_a, first_b):
    """Compare whole-horizon alarm risk, A minus B, on matched bases."""
    first_a, first_b = _vectors((first_a, "first"), (first_b, "first"))
    n = int(first_a.size)
    counts = _cross(first_a > 0, first_b > 0)
    low, high = map(float, tango_interval(counts["a_only"], counts["b_only"], n, TAIL))
    upper_a = _upper95(counts["a_only"] + counts["both"], n)
    upper_b = _upper95(counts["b_only"] + counts["both"], n)
    gates = {
        "equivalence_gate": -EQUIVALENCE_MARGIN < low <= high < EQUIVALENCE_MARGIN,
        "upper_a_gate": upper_a <= RISK_LIMIT,
        "upper_b_gate": upper_b <= RISK_LIMIT,
    }
    return {
        "n": n,
        **counts,
        "difference": (counts["a_only"] - counts["b_only"]) / n,
        "tango90": [low, high],
        "upper95_a": upper_a,
        "upper95_b": upper_b,
        **gates,
        "risk_gate": all(gates.values()),
    }


def paired_t(values):
    """Mean, sample sd and two-sided 95% t interval over independent bases."""
    array = np.asarray(values)
    if array.ndim != 1 or array.size < 2 or array.dtype.kind not in "iuf":
        raise ValueError("values must be a real vector with at least two bases")
    if not np.isfinite(array).all():
        raise ValueError("values must be finite")
    n = int(array.size)
    if (array == array[0]).all():
        mean, sd, half = float(array[0]), 0.0, 0.0
    else:
        array = array.astype(np.float64)
        mean, sd = float(array.mean()), float(array.std(ddof=1))
        half = float(student_t.ppf(0.975, n - 1)) * sd / math.sqrt(n)
    if not all(map(math.isfinite, (mean, sd, half))):
        raise ValueError("values overflow the interval arithmetic")
    return {"n": n, "mean": mean, "sd": sd, "ci95": [mean - half, mean + half]}


def _useful(alarm, onset):
    return (alarm >= onset) & (alarm < onset + USEFUL_DAYS)


def _timing(alarm, onset):
    masks = {
        "none": alarm == 0,
        "early": (alarm > 0) & (alarm < onset),
        "useful": _useful(alarm, onset),
        "late": alarm >= onset + USEFUL_DAYS,
    }
    return _tally(masks, alarm.size)


def _loss(alarm, onset, cap):
    return np.where(_useful(alarm, onset), alarm - onset + 1, cap)


def paired_loss(first_a, first_b, onset, *, twin_a, twin_b):
    """Compare detection timing, A minus B; twins are timed against the same onset."""
    first_a, first_b, onset, twin_a, twin_b = _vectors(
        (first_a, "first"),
        (first_b, "first"),
        (onset, "onset"),
        (twin_a, "twin"),
        (twin_b, "twin"),
    )
    useful_a, useful_b = _useful(first_a, onset), _useful(first_b, onset)
    useful = useful_a.astype(np.int64) - useful_b.astype(np.int64)
    loss64 = _loss(first_a, onset, 64) - _loss(first_b, onset, 64)
    loss125 = _loss(first_a, onset, 125) - _loss(first_b, onset, 125)
    sums = {
        "useful": int(useful.sum()),
        "L64": int(loss64.sum()),
        "L125": int(loss125.sum()),
    }
    if sums["L125"] != sums["L64"] - 61 * sums["useful"]:
        raise RuntimeError("loss identity failed")
    return {
        "n": int(onset.size),
        "changed": {"a": _timing(first_a, onset), "b": _timing(first_b, onset)},
        "twin": {"a": _timing(twin_a, onset), "b": _timing(twin_b, onset)},
        "useful_tables": {
            "changed": _cross(useful_a, useful_b),
            "twin": _cross(_useful(twin_a, onset), _useful(twin_b, onset)),
        },
        "delta_useful": paired_t(useful),
        "delta_L64": paired_t(loss64),
        "delta_L125": paired_t(loss125),
        "integer_sums": sums,
    }


def primary_gate(risks, loss):
    """Combine the three risk gates with a strictly negative L125 upper endpoint."""
    try:
        gates = {name: risks[name] for name in RISK_GATES}
        high = loss["delta_L125"]["ci95"][1]
    except (KeyError, IndexError, TypeError) as error:
        raise ValueError("incomplete risk or loss summary") from error
    if any(type(value) is not bool for value in gates.values()):
        raise ValueError("risk gates must be booleans")
    if type(high) is not float or not math.isfinite(high):
        raise ValueError("L125 upper endpoint must be a finite float")
    risk_gate = all(gates.values())
    loss_gate = high < 0
    return {
        **gates,
        "risk_gate": risk_gate,
        "delta_L125_upper": high,
        "loss_gate": loss_gate,
        "primary_gate": risk_gate and loss_gate,
    }
