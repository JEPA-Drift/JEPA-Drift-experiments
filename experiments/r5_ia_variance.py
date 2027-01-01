"""Compare synchronized monitors under a delayed increase in variance."""

import numpy as np

from experiments.r5_ia_student_eval import FIXED_POLICY, changed_paths, first_hits
from jepadrift.monitors.r4_ia_student import score_paths as r4_score_paths
from jepadrift.monitors.r5_ia_student import ARMS, score_paths

DAYS = 250
X_DIM = 4
V_DIM = 16
DIRECTIONS = 16
R4_ARMS = ("M", "C", "G")
FIRST_DAY = 81
LAST_DAY = 144
SCALE = 1.5
SPLITS = {"HOLD": (5, 16_384), "ALT": (6, 2_048)}
READINGS = ("reference", "raised")
_PRE = FIRST_DAY - 1
_WINDOW = slice(_PRE, LAST_DAY)


def _integer(value, name, low, high=None):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer")
    value = int(value)
    if value < low or (high is not None and value > high):
        raise ValueError(f"{name} is out of range")
    return value


def _seed_inputs(split, entropy, prefix):
    if not isinstance(split, str) or split not in SPLITS:
        raise ValueError("split must be HOLD or ALT")
    if isinstance(entropy, (list, tuple)):
        if not entropy:
            raise ValueError("entropy must not be empty")
        entropy = [_integer(item, "entropy", 0) for item in entropy]
    else:
        entropy = _integer(entropy, "entropy", 0)
    if not isinstance(prefix, (list, tuple)) or len(prefix) != 3:
        raise ValueError("prefix must hold three integers")
    return entropy, tuple(_integer(item, "prefix", 0) for item in prefix)


def _cuts(values, size, name):
    cuts = np.asarray(values)
    if cuts.shape != (size,) or cuts.dtype.kind not in "fiu":
        raise ValueError(f"{name} must hold {size} numeric cutoffs")
    cuts = cuts.astype(np.float64)
    if not np.isfinite(cuts).all():
        raise ValueError(f"{name} must be finite")
    return cuts


def _fixed_cutoffs():
    """Decode the six-arm float.hex cutoffs of FIXED_POLICY, or fail closed."""
    cuts = np.array(
        [float.fromhex(value) for value in FIXED_POLICY["cutoffs"]], dtype=np.float64
    )
    if cuts.shape != (len(ARMS),) or FIXED_POLICY["inclusive"] is not True:
        raise RuntimeError("FIXED_POLICY must hold six inclusive cutoffs")
    return cuts


def _first_array(first):
    first = np.asarray(first)
    if first.ndim != 2 or first.shape[0] == 0 or first.dtype.kind not in "iu":
        raise ValueError("first hits must be a nonempty 2D integer array")
    if first.shape[1] not in (len(R4_ARMS), len(ARMS)):
        raise ValueError("first hits have an unsupported arm count")
    first = first.astype(np.int64)
    if (first < 0).any() or (first > DAYS).any():
        raise ValueError("first hits must lie in 0..250")
    return first


def draw_shared(split, bases, *, entropy, prefix):
    """Draw contiguous bases; returns x (n,250,4), v (n,250,16), direction (n,)."""
    entropy, prefix = _seed_inputs(split, entropy, prefix)
    code, limit = SPLITS[split]
    bases = np.asarray(bases)
    if bases.ndim != 1 or bases.size == 0 or bases.dtype.kind not in "iu":
        raise ValueError("bases must be a nonempty 1D integer array")
    bases = [_integer(base, "base", 0, limit - 1) for base in bases]
    if bases != list(range(bases[0], bases[0] + len(bases))):
        raise ValueError("bases must be contiguous without gaps or overlaps")

    def generator(base, component):
        key = (*prefix, 3, 1, code, 0, 0, base, component)
        seed = np.random.SeedSequence(entropy, spawn_key=key)
        return np.random.Generator(np.random.PCG64(seed))

    noise = np.empty((len(bases), DAYS, X_DIM + V_DIM))
    direction = np.full(len(bases), -1, dtype=np.int64)
    for row, base in enumerate(bases):
        normal = generator(base, 1).standard_normal((DAYS, X_DIM + V_DIM))
        scale = np.sqrt(5.0 / generator(base, 2).chisquare(7, size=DAYS))
        noise[row] = normal * scale[:, None]
        if split == "ALT":
            direction[row] = generator(base, 4).integers(0, DIRECTIONS)
    return noise[:, :, :X_DIM].copy(), noise[:, :, X_DIM:].copy(), direction


def _check_paths(x, v, direction):
    x, v, direction = np.asarray(x), np.asarray(v), np.asarray(direction)
    if x.ndim != 3 or len(x) == 0 or x.shape[1:] != (DAYS, X_DIM):
        raise ValueError("x must have shape (n, 250, 4) with n > 0")
    if v.shape != (len(x), DAYS, V_DIM):
        raise ValueError("v must have shape (n, 250, 16)")
    if x.dtype.kind != "f" or v.dtype.kind != "f":
        raise ValueError("x and v must be real floating arrays")
    if not (np.isfinite(x).all() and np.isfinite(v).all()):
        raise ValueError("x and v must be finite")
    if direction.shape != (len(x),) or direction.dtype.kind not in "iu":
        raise ValueError("direction must hold one integer per path")
    hold = bool((direction == -1).all())
    if not hold and ((direction < 0) | (direction >= DIRECTIONS)).any():
        raise ValueError("direction must be all -1 or all in 0..15")
    return x.astype(np.float64), v.astype(np.float64), direction.astype(np.int64), hold


def _scores(x, v):
    student = np.asarray(score_paths(x, v))
    day_one = np.asarray(r4_score_paths(np.concatenate([x, v], axis=2)))
    if student.shape != (len(x), DAYS, len(ARMS)):
        raise RuntimeError("r5 score_paths returned an unexpected shape")
    if day_one.shape != (len(R4_ARMS), len(x), DAYS):
        raise RuntimeError("r4 score_paths returned an unexpected shape")
    for scores in (student, day_one):
        if np.isnan(scores).any() or np.isposinf(scores).any():
            raise RuntimeError("scores must not be NaN or positive infinity")
    return student, np.moveaxis(day_one, 0, 2)


def variance_paths(x, v, direction, empirical, r4_cutoffs):
    """Score both copies (and ALT twins); first hits are one-based, zero for none."""
    x, v, direction, hold = _check_paths(x, v, direction)
    empirical = _cuts(empirical, len(ARMS), "empirical")
    r4_cutoffs = _cuts(r4_cutoffs, len(R4_ARMS), "r4_cutoffs")
    fixed = _fixed_cutoffs()
    onset = np.full(len(x), FIRST_DAY, dtype=np.int64)
    raised_x, raised_v = x.copy(), v.copy()
    raised_x[:, _WINDOW] *= SCALE
    raised_v[:, _WINDOW] *= SCALE

    out = {}
    baseline = None
    for reading, noise_x, noise_v in zip(READINGS, (x, raised_x), (v, raised_v)):
        variants = {"first": noise_x}
        if not hold:
            shifted = changed_paths(noise_x, onset, direction)
            variants = {"first": shifted, "twin": noise_x}
        for role, path in variants.items():
            student, day_one = _scores(path, noise_v)
            hits = {
                "cal1": first_hits(student, empirical),
                "fixed20": first_hits(student, fixed, inclusive=True),
                "r4": first_hits(day_one, r4_cutoffs),
            }
            early = [student[:, :_PRE].copy(), day_one[:, :_PRE].copy()]
            for policy, first in hits.items():
                first = _first_array(first)
                out[f"{role}_{policy}_{reading}"] = first
                early.append(np.where(first <= _PRE, first, 0))
            if baseline is None:
                baseline = early
            elif not all(map(np.array_equal, baseline, early)):
                raise RuntimeError("copies differ before day 81")
    return out


def run_range(
    split, start, stop, *, entropy, prefix, empirical, r4_cutoffs, batch=128
):
    """Evaluate bases [start, stop) in chunks; global coverage is the caller's job."""
    _seed_inputs(split, entropy, prefix)
    limit = SPLITS[split][1]
    start = _integer(start, "start", 0, limit - 1)
    stop = _integer(stop, "stop", start + 1, limit)
    batch = _integer(batch, "batch", 1)
    parts = []
    for low in range(start, stop, batch):
        bases = np.arange(low, min(low + batch, stop), dtype=np.int64)
        x, v, direction = draw_shared(split, bases, entropy=entropy, prefix=prefix)
        part = variance_paths(x, v, direction, empirical, r4_cutoffs)
        parts.append({"bases": bases, "direction": direction, **part})
    out = {key: np.concatenate([part[key] for part in parts]) for key in parts[0]}
    if not np.array_equal(out["bases"], np.arange(start, stop)):
        raise RuntimeError("chunks do not cover the requested range exactly")
    return out


def _windows(first):
    return {
        "by_80": (first >= 1) & (first <= _PRE),
        "81_144": (first >= FIRST_DAY) & (first <= LAST_DAY),
        "after_144": first > LAST_DAY,
        "whole_horizon": first > 0,
    }


def exposure(first):
    """Per-arm risk sets, window counts and rates for one first-hit array.

    at_risk[d - 1] counts bases with no alarm before day d. Survivor rates divide
    by at_risk_81 and are NaN when nobody survives to the start of day 81.
    """
    first = _first_array(first)
    total = len(first)
    ending = np.where(first == 0, DAYS + 1, first)
    at_risk = np.stack([(ending >= day).sum(axis=0) for day in range(1, DAYS + 1)])
    survivors = at_risk[_PRE]
    out = {"n_initial": total, "at_risk": at_risk, "at_risk_81": survivors.copy()}
    for name, hit in _windows(first).items():
        out[f"count_{name}"] = hit.sum(axis=0)
    out["whole_horizon_risk"] = out["count_whole_horizon"] / total
    for name in ("81_144", "after_144"):
        count = out[f"count_{name}"]
        out[f"prob_{name}_initial"] = count / total
        rate = np.full(count.shape, np.nan)
        np.divide(count, survivors, out=rate, where=survivors > 0)
        out[f"prob_{name}_survivor"] = rate
    return out


def paired_differences(reference, raised):
    """Raised-minus-reference alarm probabilities over all initial bases.

    Both arguments are full synchronized first-hit arrays in the same base order;
    nothing is conditioned on survival and delays are not compared.
    """
    reference, raised = _first_array(reference), _first_array(raised)
    if reference.shape != raised.shape:
        raise ValueError("paired first hits must have the same shape")
    early = (np.where(first <= _PRE, first, 0) for first in (reference, raised))
    if not np.array_equal(*early):
        raise ValueError("paired first hits differ before day 81")
    total = len(reference)
    out = {"n_initial": total}
    after = _windows(raised)
    for name, before in _windows(reference).items():
        only_raised = (after[name] & ~before).sum(axis=0)
        only_reference = (before & ~after[name]).sum(axis=0)
        out[f"raised_only_{name}"] = only_raised
        out[f"reference_only_{name}"] = only_reference
        out[f"difference_{name}"] = (only_raised - only_reference) / total
    return out
