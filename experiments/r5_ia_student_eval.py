"""Evaluate Student scores on deterministic synthetic path cohorts."""

import argparse
import json
import math
import os
import re

import numpy as np

from jepadrift.monitors.r5_ia_student import ARMS, patterns, score_paths

HORIZON = 250
DURATION = 64
LONG_LOSS = 125
ONSET_MIN, ONSET_MAX = 33, 187
WORLDS = {"shared": 1, "independent": 2}
SPLITS = {
    "PILOT_CAL": (1, 139),
    "PILOT_HOLD": (2, 131),
    "PILOT_ALT": (3, 37),
    "CAL": (4, 32768),
    "HOLD": (5, 32768),
    "ALT": (6, 4096),
}
CALIBRATION_SPLITS = ("PILOT_CAL", "CAL")
CHANGED_SPLITS = ("PILOT_ALT", "ALT")
INNOVATIONS, X_SCALE, V_SCALE, DIRECTION, ONSET = range(1, 6)
LOG_20 = math.log(20).hex()
FIXED_POLICY = {
    "cutoffs": [LOG_20 if arm in ("SM", "SC", "P") else "inf" for arm in ARMS],
    "inclusive": True,
}


def _integer(value, name, low, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer")
    if value < low or (high is not None and value > high):
        raise ValueError(f"{name} is out of range")
    return int(value)


def _check_shape(array, name, shape):
    if array.ndim != len(shape) or array.size == 0:
        raise ValueError(f"{name} has a malformed shape")
    if any(want not in (None, got) for want, got in zip(shape, array.shape)):
        raise ValueError(f"{name} has a malformed shape")


def _integers(value, name, shape, low, high):
    array = np.asarray(value)
    _check_shape(array, name, shape)
    if array.dtype.kind not in "iu":
        raise ValueError(f"{name} must contain integers")
    if array.min() < low or array.max() > high:
        raise ValueError(f"{name} is out of range")
    return array.astype(np.int64)


def _finite(value, name, shape):
    array = np.asarray(value)
    _check_shape(array, name, shape)
    if array.dtype.kind not in "fiu" or not np.isfinite(array).all():
        raise ValueError(f"{name} must contain finite real numbers")
    return array.astype(np.float64, copy=False)


def _role(world, split, calibration):
    if world not in WORLDS or split not in SPLITS:
        raise ValueError("unknown world or split")
    calibration = _integer(calibration, "calibration", 0, 2)
    if (split == "CAL") != (calibration > 0):
        raise ValueError("CAL needs calibration 1 or 2; other splits need 0")
    code, limit = SPLITS[split]
    return code, limit, calibration


def _stream(entropy, key, component):
    seed = np.random.SeedSequence(entropy, spawn_key=(*key, component))
    return np.random.Generator(np.random.PCG64(seed))


def _day_scale(stream):
    return np.sqrt(5.0 / stream.chisquare(7, size=HORIZON))[:, None]


def draw_paths(world, split, bases, *, entropy, prefix, calibration=0):
    """Return read-only null x and v plus one-based onset and direction."""
    code, limit, calibration = _role(world, split, calibration)
    entropy = _integer(entropy, "entropy", 0)
    if len(prefix) != 3:
        raise ValueError("prefix must contain three integers")
    prefix = [_integer(part, "prefix", 0) for part in prefix]
    bases = _integers(bases, "bases", (None,), 0, limit - 1)
    if np.unique(bases).size != bases.size:
        raise ValueError("bases must be unique")
    x = np.empty((bases.size, HORIZON, 4))
    v = np.empty((bases.size, HORIZON, 16))
    onset = np.full(bases.size, -1, dtype=np.int64)
    direction = np.full(bases.size, -1, dtype=np.int64)
    for row, base in enumerate(bases.tolist()):
        key = (*prefix, 2, WORLDS[world], code, 0, calibration, base)
        z = _stream(entropy, key, INNOVATIONS).standard_normal((HORIZON, 20))
        x_scale = _day_scale(_stream(entropy, key, X_SCALE))
        v_scale = x_scale
        if world == "independent":
            v_scale = _day_scale(_stream(entropy, key, V_SCALE))
        x[row] = z[:, :4] * x_scale
        v[row] = z[:, 4:] * v_scale
        if split in CHANGED_SPLITS:
            direction[row] = _stream(entropy, key, DIRECTION).integers(0, 16)
            onset[row] = _stream(entropy, key, ONSET).integers(ONSET_MIN, ONSET_MAX + 1)
    x.setflags(write=False)
    v.setflags(write=False)
    return x, v, onset, direction


def changed_paths(x, onset, direction):
    """Return a copy with each selected pattern added for DURATION ticks."""
    x = _finite(x, "x", (None, HORIZON, 4))
    shape = (x.shape[0],)
    onset = _integers(onset, "onset", shape, -1, HORIZON - DURATION + 1)
    direction = _integers(direction, "direction", shape, -1, 15)
    if (onset == 0).any() or ((onset == -1) != (direction == -1)).any():
        raise ValueError("onset and direction must both be set or both be -1")
    shifts = patterns()
    changed = x.copy()
    for row in np.flatnonzero(onset > 0):
        begin = onset[row] - 1
        changed[row, begin : begin + DURATION] += shifts[direction[row]]
    changed.setflags(write=False)
    return changed


def rank_cutoffs(maxima):
    """Return k and the k-th largest maximum per column over all bases."""
    maxima = _finite(maxima, "maxima", (None, None))
    count = maxima.shape[0]
    k = (count + 1) // 20
    if k == 0:
        return 0, np.full(maxima.shape[1], np.inf)
    return k, np.sort(maxima, axis=0)[count - k]


def first_hits(scores, cutoffs, *, inclusive=False):
    """Return one-based first-crossing ticks, with 0 for censored paths."""
    scores = _finite(scores, "scores", (None, None, None))
    cutoffs = np.asarray(cutoffs, dtype=np.float64)
    _check_shape(cutoffs, "cutoffs", (scores.shape[2],))
    if not (cutoffs > -np.inf).all():
        raise ValueError("cutoffs must be finite or +infinity")
    if not isinstance(inclusive, bool):
        raise ValueError("inclusive must be a bool")
    hits = scores >= cutoffs if inclusive else scores > cutoffs
    return np.where(hits.any(axis=1), hits.argmax(axis=1) + 1, 0)


def episode_outcomes(first, onset):
    """Return none/early/useful/late codes (0-3) and the two capped losses."""
    first = _integers(first, "first", (None, None), 0, HORIZON)
    shape = (first.shape[0],)
    onset = _integers(onset, "onset", shape, 1, HORIZON - DURATION + 1)[:, None]
    delay = first - onset + 1
    useful = (delay >= 1) & (delay <= DURATION)
    episode = np.select([first == 0, delay < 1, useful], [0, 1, 2], 3)
    loss64 = np.where(useful, delay, DURATION)
    loss125 = np.where(useful, delay, LONG_LOSS)
    return episode, loss64, loss125


def _parse_cutoff(text):
    try:
        value = float.fromhex(text)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("cutoffs must be float.hex strings") from error
    if value.hex() != text or not value > -math.inf:
        raise ValueError("cutoffs must be canonical finite values or inf")
    return value


def _parse_policies(policies):
    if policies is None:
        return {}
    if not isinstance(policies, dict):
        raise ValueError("policies must be an object")
    parsed = {}
    for name, policy in policies.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError("policy names must be ASCII identifiers")
        if not isinstance(policy, dict) or set(policy) != {"cutoffs", "inclusive"}:
            raise ValueError("a policy needs exactly cutoffs and inclusive")
        cutoffs, inclusive = policy["cutoffs"], policy["inclusive"]
        if not isinstance(cutoffs, list) or len(cutoffs) != len(ARMS):
            raise ValueError("a policy needs one cutoff per arm")
        if not isinstance(inclusive, bool):
            raise ValueError("inclusive must be a bool")
        parsed[name] = (np.array([_parse_cutoff(c) for c in cutoffs]), inclusive)
    return parsed


def _scores(x, v):
    shape = (x.shape[0], HORIZON, len(ARMS))
    return _finite(score_paths(x, v), "scores", shape)


def run_range(
    world,
    split,
    start,
    stop,
    *,
    entropy,
    prefix,
    calibration=0,
    batch=128,
    policies=None,
):
    """Evaluate bases in [start, stop); batch only bounds memory use."""
    _, limit, calibration = _role(world, split, calibration)
    start = _integer(start, "start", 0, limit - 1)
    stop = _integer(stop, "stop", start + 1, limit)
    batch = _integer(batch, "batch", 1)
    policies = _parse_policies(policies)
    calibrating = split in CALIBRATION_SPLITS
    if calibrating == bool(policies):
        raise ValueError("only evaluation splits take policies, and they need one")
    chunks = []
    for low in range(start, stop, batch):
        bases = np.arange(low, min(low + batch, stop), dtype=np.int64)
        x, v, onset, direction = draw_paths(
            world, split, bases, entropy=entropy, prefix=prefix, calibration=calibration
        )
        scores = _scores(x, v)
        chunk = {"bases": bases}
        chunks.append(chunk)
        if calibrating:
            chunk["maxima"] = scores.max(axis=1)
            continue
        chunk.update(onset=onset, direction=direction)
        twin = None
        if split in CHANGED_SPLITS:
            twin = scores
            scores = _scores(changed_paths(x, onset, direction), v)
        for name, (cutoffs, inclusive) in policies.items():
            first = first_hits(scores, cutoffs, inclusive=inclusive)
            chunk[f"first_{name}"] = first
            if twin is not None:
                hits = first_hits(twin, cutoffs, inclusive=inclusive)
                episode, loss64, loss125 = episode_outcomes(first, onset)
                chunk[f"twin_{name}"] = hits
                chunk[f"episode_{name}"] = episode
                chunk[f"loss64_{name}"] = loss64
                chunk[f"loss125_{name}"] = loss125
    return {key: np.concatenate([part[key] for part in chunks]) for key in chunks[0]}


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle, object_pairs_hook=_unique_object)


def _load_registry(path):
    registry = _load_json(path)
    try:
        text, prefix = registry["entropy_hex"], registry["namespace_prefix"]
    except (KeyError, TypeError) as error:
        raise ValueError("registry needs entropy_hex and namespace_prefix") from error
    if not isinstance(text, str) or not re.fullmatch(r"(0x)?[0-9a-fA-F]+", text):
        raise ValueError("entropy_hex must be a hexadecimal string")
    if not isinstance(prefix, list):
        raise ValueError("namespace_prefix must be a list")
    return int(text, 16), prefix


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--world", required=True, choices=WORLDS)
    parser.add_argument("--split", required=True, choices=SPLITS)
    parser.add_argument("--start", required=True, type=int)
    parser.add_argument("--stop", required=True, type=int)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--calibration", type=int, default=0)
    parser.add_argument("--batch", type=int, default=128)
    parser.add_argument("--policies")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if os.path.lexists(args.out):
        raise FileExistsError(args.out)
    entropy, prefix = _load_registry(args.registry)
    result = run_range(
        args.world,
        args.split,
        args.start,
        args.stop,
        entropy=entropy,
        prefix=prefix,
        calibration=args.calibration,
        batch=args.batch,
        policies=None if args.policies is None else _load_json(args.policies),
    )
    with open(args.out, "xb") as handle:
        np.savez(handle, **result)


if __name__ == "__main__":
    main()
