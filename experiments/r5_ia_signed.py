"""Apply common daily sign flips to return blocks and score the projected paths."""

import operator

import numpy as np

from experiments.r5_ia_student_eval import (
    FIXED_POLICY,
    HORIZON,
    ONSET_MAX,
    ONSET_MIN,
    changed_paths,
    first_hits,
)
from jepadrift.monitors.r5_ia_student import ARMS, log_factors, score_paths

BLOCK_ROWS = 400
N_STARTS = BLOCK_ROWS - HORIZON + 1
X_COLUMNS, COLUMNS = 4, 20
REFLECTION_TOLERANCE = 2e-12
SPLITS = {
    "CAL": (4, 8192),
    "HOLD_2016_17": (7, 8192),
    "ALT_2016_17": (8, 2048),
    "HOLD_2018_19": (9, 8192),
    "ALT_2018_19": (10, 2048),
}
CHANGED_SPLITS = ("ALT_2016_17", "ALT_2018_19")
DIRECTION, ONSET, WINDOW, SIGNS = 4, 5, 6, 7
FIXED_CUTOFFS = np.array([float.fromhex(c) for c in FIXED_POLICY["cutoffs"]])


def _integer(value, name, low, high=None):
    if isinstance(value, (bool, np.bool_)) or not hasattr(value, "__index__"):
        raise ValueError(f"{name} must be an integer")
    value = operator.index(value)
    if value < low or (high is not None and value > high):
        raise ValueError(f"{name} is out of range")
    return value


def _indices(value, name, high):
    array = np.asarray(value)
    if array.ndim != 1 or array.size == 0 or array.dtype.kind not in "iu":
        raise ValueError(f"{name} must be a nonempty integer vector")
    if array.min() < 0 or array.max() > high:
        raise ValueError(f"{name} is out of range")
    return array.astype(np.int64)


def _inputs(returns, whitening):
    returns, whitening = np.asarray(returns), np.asarray(whitening)
    for name, array in (("returns", returns), ("whitening", whitening)):
        if array.dtype != np.float64 or array.ndim != 2 or array.size == 0:
            raise ValueError(f"{name} must be a nonempty float64 matrix")
        if not np.isfinite(array).all():
            raise ValueError(f"{name} must be finite")
    if whitening.shape != (returns.shape[1], COLUMNS):
        raise ValueError("whitening must have shape (assets, 20)")
    return returns, whitening


def _split(split):
    if not isinstance(split, str) or split not in SPLITS:
        raise ValueError("unknown split")
    return SPLITS[split]


def signed_windows(returns, whitening, starts, signs, *, horizon=HORIZON):
    """Project whole signed daily rows from zero-based window starts."""
    returns, whitening = _inputs(returns, whitening)
    horizon = _integer(horizon, "horizon", 1, returns.shape[0])
    starts = _indices(starts, "starts", returns.shape[0] - horizon)
    signs = np.asarray(signs)
    if signs.shape != (starts.size, horizon) or signs.dtype.kind not in "if":
        raise ValueError("signs must be real with shape (n, horizon)")
    if not (np.abs(signs) == 1).all():
        raise ValueError("signs must be exactly -1 or +1")
    rows = starts[:, None] + np.arange(horizon)
    signed = returns[rows] * signs.astype(np.float64)[..., None]
    with np.errstate(over="ignore", invalid="ignore"):
        projected = signed @ whitening
    if not np.isfinite(projected).all():
        raise ValueError("projected returns must be finite")
    return projected[..., :X_COLUMNS], projected[..., X_COLUMNS:]


def verify_reflection(returns, whitening) -> None:
    """Raise unless every row and its raw reflection have factors summing to 2."""
    returns, whitening = _inputs(returns, whitening)
    starts = np.arange(returns.shape[0])
    signs = np.ones((returns.shape[0], 1))
    total = 0.0
    for raw in (returns, -returns):
        x, v = signed_windows(raw, whitening, starts, signs, horizon=1)
        total = total + np.exp(log_factors(x, v)[..., 2:4, :])
    if not (np.abs(total - 2.0) <= REFLECTION_TOLERANCE).all():
        raise ValueError("reflected factors do not sum to 2")


def draw_indices(split, bases, n_starts, *, entropy, prefix):
    """Return starts, signs, onset and direction keyed by base and component."""
    code, limit = _split(split)
    bases = _indices(bases, "bases", limit - 1)
    n_starts = _integer(n_starts, "n_starts", 1)
    if entropy is None:
        raise ValueError("entropy must be explicit")
    key = (*prefix, 4, 3, code, 1, int(split == "CAL"))

    def stream(base, component):
        seed = np.random.SeedSequence(entropy, spawn_key=(*key, base, component))
        return np.random.Generator(np.random.PCG64(seed))

    starts = np.empty(bases.size, dtype=np.int64)
    signs = np.empty((bases.size, HORIZON), dtype=np.int64)
    onset = np.full(bases.size, -1, dtype=np.int64)
    direction = np.full(bases.size, -1, dtype=np.int64)
    for row, base in enumerate(bases.tolist()):
        starts[row] = stream(base, WINDOW).integers(n_starts)
        signs[row] = 2 * stream(base, SIGNS).integers(2, size=HORIZON) - 1
        if split in CHANGED_SPLITS:
            direction[row] = stream(base, DIRECTION).integers(16)
            onset[row] = stream(base, ONSET).integers(ONSET_MIN, ONSET_MAX + 1)
    return starts, signs, onset, direction


def _alarms(name, scores, thresholds):
    inclusive = FIXED_POLICY["inclusive"]
    return {
        f"{name}_cal1": first_hits(scores, thresholds),
        f"{name}_fixed20": first_hits(scores, FIXED_CUTOFFS, inclusive=inclusive),
    }


def run_range(
    split,
    returns,
    whitening,
    start,
    stop,
    *,
    entropy,
    prefix,
    thresholds=None,
    batch=128,
) -> dict[str, np.ndarray]:
    """Return calibration maxima or first alarms for bases in [start, stop)."""
    _, limit = _split(split)
    stop = _integer(stop, "stop", 1, limit)
    start = _integer(start, "start", 0, stop - 1)
    batch = _integer(batch, "batch", 1)
    returns, whitening = _inputs(returns, whitening)
    if returns.shape[0] != BLOCK_ROWS:
        raise ValueError("returns must be one 400-row block")
    if split == "CAL":
        if thresholds is not None:
            raise ValueError("CAL takes no thresholds")
    else:
        thresholds = np.asarray(thresholds, dtype=np.float64)
        if thresholds.shape != (len(ARMS),) or not (thresholds > -np.inf).all():
            raise ValueError("thresholds must hold one CAL cutoff per arm")
    parts = []
    for begin in range(start, stop, batch):
        bases = np.arange(begin, min(begin + batch, stop))
        starts, signs, onset, direction = draw_indices(
            split, bases, N_STARTS, entropy=entropy, prefix=prefix
        )
        x, v = signed_windows(returns, whitening, starts, signs)
        part = {
            "bases": bases,
            "starts": starts,
            "onset": onset,
            "direction": direction,
        }
        scores = score_paths(x, v)
        if split == "CAL":
            part["maxima"] = scores.max(axis=1)
        elif split in CHANGED_SPLITS:
            shifted = score_paths(changed_paths(x, onset, direction), v)
            part.update(_alarms("first", shifted, thresholds))
            part.update(_alarms("twin", scores, thresholds))
        else:
            part.update(_alarms("first", scores, thresholds))
        parts.append(part)
    return {name: np.concatenate([p[name] for p in parts]) for name in parts[0]}
