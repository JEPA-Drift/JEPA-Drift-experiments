from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import platform
import resource
import time
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import scipy
from scipy.stats import t as student_t

from experiments import pca_info_online as pca
from jepadrift import pipelines
from jepadrift.monitors import r4_ia_student as kernel

NAMESPACE = "jepa-r4-ia-20261231"
ENTROPY_HEX = "f91ac7c818f445e983d54f00844b97d0"
PREFIX = (20261231, 4, 1, 21)
WORLDS = {"shared": 1, "independent": 2, "transfer": 3, "variance": 4}
CALIBRATIONS = {"shared": 1, "independent": 2}
CALIBRATION_SOURCE = {
    "shared": "shared",
    "independent": "independent",
    "transfer": "shared",
    "variance": "shared",
}
READING = {
    "shared": "primary",
    "independent": "secondary",
    "transfer": "secondary",
    "variance": "secondary",
}
CONDITIONAL_MODEL = {
    "shared": "well_specified",
    "independent": "deliberately_misspecified",
    "transfer": "deliberately_misspecified",
    "variance": "variance_schedule_shift",
}
ROLES = {"FIT": 1, "DEV": 2, "PILOT": 3, "CAL": 4, "HOLD": 5, "ALT": 6}
COMPONENTS = {"gaussian": 0, "x_scale": 1, "v_scale": 2, "signs": 3}
CAL_SIZE = {"shared": 32768, "independent": 16384}
HOLD_SIZE = {"shared": 32768, "independent": 16384, "transfer": 16384, "variance": 16384}
ALT_SIZE = {"shared": 4096, "independent": 2048}
PILOT_SIZE = {"CAL": 139, "HOLD": 131, "ALT": 37}
HORIZON = 250
VARIANCE_DAYS = (81, 144)
VARIANCE_FACTOR = 1.5
BATCH = 128
MAX_BATCH = 1024
MAX_SHARDS = 64
RISK_MARGIN = 0.01
RISK_LIMIT = 0.06
TAIL = 0.05
NO_CROSSING = float(np.finfo(np.float64).max)
TIME_COLUMNS = [f"time_{arm}" for arm in kernel.ARMS]
HIT_COLUMNS = [f"hit_{arm}" for arm in kernel.ARMS]
SOURCES = {
    "experiments/r4_ia_student_eval.py": __file__,
    "experiments/pca_info_online.py": pca.__file__,
    "jepadrift/monitors/r4_ia_student.py": kernel.__file__,
    "jepadrift/pipelines.py": pipelines.__file__,
}


class Registry(NamedTuple):
    """Validated seed identity with the digest of its source file."""

    entropy: int
    prefix: tuple
    sha256: str


class Cohort(NamedTuple):
    """Half-open base range drawn under one role."""

    name: str
    role: str
    start: int
    stop: int


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON object has duplicate keys")
    return result


def _parse_object(raw):
    payload = json.loads(raw, object_pairs_hook=_unique_object)
    if not isinstance(payload, dict):
        raise ValueError("JSON document must be an object")
    return payload


def _write_json(path, payload):
    with open(path, "x", encoding="utf-8", newline="\n") as stream:
        stream.write(_canonical(payload) + "\n")


def _integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer")
    if not low <= int(value) <= high:
        raise ValueError(f"{name} must lie in [{low}, {high}]")
    return int(value)


def _member(value, options, name):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"unknown {name}")
    return value


def load_registry(path):
    """Load the supplied registry and require the campaign seed identity."""
    raw = Path(path).read_bytes()
    payload = _parse_object(raw)
    prefix = payload.get("namespace_prefix")
    if payload.get("entropy_hex") != ENTROPY_HEX:
        raise ValueError("registry entropy mismatch")
    if payload.get("namespace") != NAMESPACE:
        raise ValueError("registry namespace mismatch")
    if (
        not isinstance(prefix, list)
        or any(type(value) is not int for value in prefix)
        or tuple(prefix) != PREFIX
    ):
        raise ValueError("registry prefix mismatch")
    return Registry(int(ENTROPY_HEX, 16), PREFIX, _sha256(raw))


def design():
    """Return the complete frozen design as plain JSON data."""
    return {
        "namespace": NAMESPACE,
        "prefix": list(PREFIX),
        "worlds": WORLDS,
        "training": 0,
        "initialization": 0,
        "calibrations": CALIBRATIONS,
        "calibration_source": CALIBRATION_SOURCE,
        "roles": ROLES,
        "components": COMPONENTS,
        "arms": list(kernel.ARMS),
        "horizon": HORIZON,
        "dimensions": [kernel.X_DIM, kernel.V_DIM],
        "degrees_of_freedom": kernel.DF,
        "noise_scale": kernel.NOISE_SCALE,
        "component_magnitude": kernel.COMPONENT_MAGNITUDE.hex(),
        "variance_days": list(VARIANCE_DAYS),
        "variance_factor": VARIANCE_FACTOR,
        "cal_size": CAL_SIZE,
        "hold_size": HOLD_SIZE,
        "alt_size": ALT_SIZE,
        "pilot_size": PILOT_SIZE,
        "risk_margin": RISK_MARGIN,
        "risk_limit": RISK_LIMIT,
        "tail": TAIL,
    }


def identity(registry):
    """Return the registry, design, source and version identity of a run."""
    return {
        "registry_sha256": registry.sha256,
        "design_sha256": _sha256(_canonical(design()).encode()),
        "source_sha256": {
            name: _sha256(Path(path).read_bytes()) for name, path in SOURCES.items()
        },
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "pandas": pd.__version__,
        },
    }


def spawn_key(registry, world, role, base, component):
    """Return the full spawn key of one world, role, base and component."""
    _member(world, WORLDS, "world")
    _member(role, ROLES, "role")
    _member(component, COMPONENTS, "component")
    return (
        *registry.prefix,
        WORLDS[world],
        0,
        0,
        CALIBRATIONS[CALIBRATION_SOURCE[world]],
        ROLES[role],
        _integer(base, "base", 0, 2**32 - 1),
        COMPONENTS[component],
    )


def component_rng(registry, world, role, base, component):
    """Return the local generator owned by one spawn key."""
    key = spawn_key(registry, world, role, base, component)
    return np.random.default_rng(np.random.SeedSequence(registry.entropy, spawn_key=key))


def _scales(registry, world, role, base, component):
    draws = component_rng(registry, world, role, base, component).chisquare(kernel.DF, HORIZON)
    return np.sqrt(kernel.NOISE_SCALE / draws)[:, None]


def _null_path(registry, world, role, base):
    rng = component_rng(registry, world, role, base, "gaussian")
    path = rng.standard_normal((HORIZON, kernel.PATH_DIM))
    x_scale = _scales(registry, world, role, base, "x_scale")
    v_scale = x_scale
    if world in ("independent", "transfer"):
        v_scale = _scales(registry, world, role, base, "v_scale")
    path[:, : kernel.X_DIM] *= x_scale
    path[:, kernel.X_DIM :] *= v_scale
    if world == "variance":
        path[VARIANCE_DAYS[0] - 1 : VARIANCE_DAYS[1]] *= VARIANCE_FACTOR
    return path


def draw_null(registry, world, role, bases):
    """Return null paths with shape (base, day, coordinate) in the given base order."""
    return np.stack([_null_path(registry, world, role, base) for base in bases])


def draw_alternative(registry, world, role, bases):
    """Return shifted paths and their unchanged twins in the given base order."""
    if world not in ALT_SIZE:
        raise ValueError("world has no alternative")
    twin = draw_null(registry, world, role, bases)
    shifted = twin.copy()
    for row, base in enumerate(bases):
        bits = component_rng(registry, world, role, base, "signs").integers(0, 2, kernel.X_DIM)
        shifted[row, :, : kernel.X_DIM] += kernel.COMPONENT_MAGNITUDE * (2.0 * bits - 1.0)
    return shifted, twin


def check_bases(bases, start, stop):
    """Require every base in the half-open range exactly once and in order."""
    values = np.asarray(bases)
    if values.ndim != 1 or values.dtype.kind not in "iu":
        raise ValueError("base IDs must be a one-dimensional integer array")
    if np.unique(values).size != values.size:
        raise ValueError("duplicate base IDs")
    if not np.array_equal(values, np.arange(start, stop)):
        raise ValueError("missing, unexpected or unordered base IDs")


def calibration_cohort(world):
    """Return the production calibration range of one calibrated world."""
    _member(world, CALIBRATIONS, "calibration world")
    return Cohort("CAL", "CAL", 0, CAL_SIZE[world])


def evaluation_cohorts(world):
    """Return the production HOLD range and, where defined, the ALT range."""
    _member(world, WORLDS, "world")
    cohorts = [Cohort("HOLD", "HOLD", 0, HOLD_SIZE[world])]
    if world in ALT_SIZE:
        cohorts.append(Cohort("ALT", "ALT", 0, ALT_SIZE[world]))
    return cohorts


def pilot_cohorts():
    """Return disjoint reserved PILOT ranges for calibration, null and ALT."""
    cohorts = {}
    start = 0
    for name, size in PILOT_SIZE.items():
        cohorts[name] = Cohort(name, "PILOT", start, start + size)
        start += size
    return cohorts


def shard_cohort(cohort, shard, shards):
    """Return one predetermined disjoint subrange of a cohort."""
    size = cohort.stop - cohort.start
    shards = _integer(shards, "shards", 1, min(MAX_SHARDS, size))
    shard = _integer(shard, "shard", 0, shards - 1)
    return cohort._replace(
        start=cohort.start + size * shard // shards,
        stop=cohort.start + size * (shard + 1) // shards,
    )


def _batches(cohort, batch):
    batch = _integer(batch, "batch", 1, MAX_BATCH)
    for start in range(cohort.start, cohort.stop, batch):
        yield range(start, min(start + batch, cohort.stop))


def _timing(timings, world, cohort, bases, scored, marks):
    if timings is not None:
        timings.append(
            {
                "world": world,
                "cohort": cohort.name,
                "bases": len(bases),
                "scored_paths": scored,
                "generate_seconds": marks[1] - marks[0],
                "score_seconds": marks[2] - marks[1],
            }
        )


def calibrate_cohort(registry, world, cohort, batch=BATCH, timings=None):
    """Return ordered per-base horizon maxima of the three arms."""
    cutoffs = np.full(len(kernel.ARMS), NO_CROSSING)
    parts = []
    for bases in _batches(cohort, batch):
        began = time.perf_counter()
        paths = draw_null(registry, world, cohort.role, bases)
        drawn = time.perf_counter()
        maxima = kernel.first_crossings(kernel.score_paths(paths), cutoffs).maxima
        marks = (began, drawn, time.perf_counter())
        _timing(timings, world, cohort, bases, len(bases), marks)
        part = pd.DataFrame(maxima.T, columns=list(kernel.ARMS))
        part.insert(0, "base", np.arange(bases.start, bases.stop, dtype=np.int64))
        parts.append(part)
    frame = pd.concat(parts, ignore_index=True)
    check_maxima(frame, cohort)
    return frame


def check_maxima(frame, cohort):
    """Require complete ordered finite calibration records."""
    if list(frame.columns) != ["base", *kernel.ARMS]:
        raise ValueError("malformed calibration columns")
    check_bases(frame["base"].to_numpy(), cohort.start, cohort.stop)
    values = frame[list(kernel.ARMS)].to_numpy()
    if values.dtype != np.float64 or not np.isfinite(values).all():
        raise ValueError("calibration maxima must be finite float64")


def calibration_cutoff(maxima):
    """Return k and the kth largest maximum, or the finite no-crossing sentinel at k zero."""
    values = np.asarray(maxima)
    if values.ndim != 1 or values.size == 0 or values.dtype != np.float64:
        raise ValueError("maxima must be a nonempty float64 vector")
    if not np.isfinite(values).all():
        raise ValueError("maxima must be finite")
    k = (values.size + 1) // 20
    if k == 0:
        return 0, NO_CROSSING
    return k, float(np.sort(values)[values.size - k])


def arm_cutoffs(frame):
    """Return the separately calibrated cutoff of every arm."""
    return np.array([calibration_cutoff(frame[arm].to_numpy())[1] for arm in kernel.ARMS])


def threshold_payload(registry, world, cutoffs):
    """Return the frozen production threshold artifact of one calibration world."""
    cohort = calibration_cohort(world)
    size = cohort.stop - cohort.start
    k = (size + 1) // 20
    values = [float(value) for value in cutoffs]
    if len(values) != len(kernel.ARMS) or not all(map(math.isfinite, values)):
        raise ValueError("cutoffs must be finite, one per arm")
    if any((value == NO_CROSSING) != (k == 0) for value in values):
        raise ValueError("no-crossing sentinel disagrees with k")
    return {
        "schema": "r4-ia-student-thresholds-v1",
        "stage": "production",
        "world": world,
        "calibration": CALIBRATIONS[world],
        "role": ROLES[cohort.role],
        "start": cohort.start,
        "stop": cohort.stop,
        "k": k,
        "cutoff_kind": "no_crossing" if k == 0 else "kth_largest",
        "cutoffs": {arm: value.hex() for arm, value in zip(kernel.ARMS, values)},
        "identity": identity(registry),
    }


def load_thresholds(path, sha256, registry, world):
    """Return frozen cutoffs after checking digest, source world and run identity."""
    _member(world, WORLDS, "world")
    raw = Path(path).read_bytes()
    if _sha256(raw) != sha256:
        raise ValueError("threshold digest mismatch")
    payload = _parse_object(raw)
    stored = payload.get("cutoffs")
    if not isinstance(stored, dict) or set(stored) != set(kernel.ARMS):
        raise ValueError("malformed cutoffs")
    if not all(isinstance(value, str) for value in stored.values()):
        raise ValueError("cutoffs must be hexadecimal strings")
    cutoffs = np.array([float.fromhex(stored[arm]) for arm in kernel.ARMS])
    expected = threshold_payload(registry, CALIBRATION_SOURCE[world], cutoffs)
    if _canonical(payload) != _canonical(expected):
        raise ValueError("threshold identity mismatch")
    return cutoffs


def evaluate_cohort(registry, world, cohort, cutoffs, batch=BATCH, timings=None):
    """Return ordered per-base outcomes, with ALT accompanied by its twin."""
    parts = {name: [] for name in _outcome_names([cohort])}
    for bases in _batches(cohort, batch):
        began = time.perf_counter()
        if cohort.name == "ALT":
            drawn = draw_alternative(registry, world, cohort.role, bases)
        else:
            drawn = (draw_null(registry, world, cohort.role, bases),)
        generated = time.perf_counter()
        for name, paths in zip(parts, drawn):
            crossings = kernel.first_crossings(kernel.score_paths(paths), cutoffs)
            parts[name].append(outcome_frame(bases, crossings))
        marks = (began, generated, time.perf_counter())
        _timing(timings, world, cohort, bases, len(bases) * len(drawn), marks)
    outcomes = {name: pd.concat(part, ignore_index=True) for name, part in parts.items()}
    for frame in outcomes.values():
        check_outcomes(frame, cohort)
    return outcomes


def _outcome_names(cohorts):
    names = []
    for cohort in cohorts:
        names.extend(("ALT", "TWIN") if cohort.name == "ALT" else (cohort.name,))
    return names


def outcome_frame(bases, crossings):
    """Return capped times and true-alarm flags for one ordered batch."""
    frame = pd.DataFrame(crossings.times.T, columns=TIME_COLUMNS)
    frame.insert(0, "base", np.asarray(bases, dtype=np.int64))
    for arm, hits in zip(kernel.ARMS, crossings.hits):
        frame[f"hit_{arm}"] = hits.astype(np.int64)
    return frame


def check_outcomes(frame, cohort):
    """Require complete ordered outcomes whose censored times equal the horizon."""
    if list(frame.columns) != ["base", *TIME_COLUMNS, *HIT_COLUMNS]:
        raise ValueError("malformed outcome columns")
    check_bases(frame["base"].to_numpy(), cohort.start, cohort.stop)
    if any(dtype.kind not in "iu" for dtype in frame.dtypes):
        raise ValueError("outcomes must be integers")
    times = frame[TIME_COLUMNS].to_numpy()
    hits = frame[HIT_COLUMNS].to_numpy()
    if times.min() < 1 or times.max() > HORIZON or not np.isin(hits, (0, 1)).all():
        raise ValueError("outcomes out of range")
    if (times[hits == 0] != HORIZON).any():
        raise ValueError("censored times must equal the horizon")


def _arm(frame, arm):
    return frame[f"time_{arm}"].to_numpy(), frame[f"hit_{arm}"].to_numpy() == 1


def _label(world, cohort):
    return {"world": world, "reading": READING[world], "cohort": cohort}


def arm_table(world, outcomes):
    """Return exact alarm, day-250 and censoring counts for every cohort and arm."""
    rows = []
    for name, frame in outcomes.items():
        for arm in kernel.ARMS:
            times, hits = _arm(frame, arm)
            n, count, total = len(frame), int(hits.sum()), int(times.sum())
            upper = pca.cp_bounds(count, n, tail=TAIL)[1] if name == "HOLD" else math.nan
            rows.append(
                {
                    **_label(world, name),
                    "conditional_model": CONDITIONAL_MODEL[world],
                    "arm": arm,
                    "n": n,
                    "hits": count,
                    "hits_day_250": int((hits & (times == HORIZON)).sum()),
                    "censored": n - count,
                    "capped_time_sum": total,
                    "mean_capped_time": total / n,
                    "exact_upper_95": upper,
                }
            )
    return pd.DataFrame(rows)


def daily_table(world, outcomes):
    """Return exact first-alarm counts on every day of the horizon."""
    rows = []
    for name, frame in outcomes.items():
        for arm in kernel.ARMS:
            times, hits = _arm(frame, arm)
            counts = np.bincount(times[hits], minlength=HORIZON + 1)[1:]
            for day, count in enumerate(counts, start=1):
                rows.append(
                    {
                        **_label(world, name),
                        "arm": arm,
                        "day": day,
                        "n": len(frame),
                        "hits": int(count),
                    }
                )
    return pd.DataFrame(rows)


def discordances(frame):
    """Return conditional-only, marginal-only, both and neither alarm counts."""
    conditional, marginal = _arm(frame, "conditional")[1], _arm(frame, "marginal")[1]
    return (
        int((conditional & ~marginal).sum()),
        int((~conditional & marginal).sum()),
        int((conditional & marginal).sum()),
        int((~conditional & ~marginal).sum()),
    )


def paired_table(world, outcomes):
    """Return paired alarm counts, with a 90% Tango interval on HOLD."""
    rows = []
    for name, frame in outcomes.items():
        b, c, both, neither = discordances(frame)
        n = len(frame)
        low, high = math.nan, math.nan
        if name == "HOLD":
            low, high = pca.tango_interval(b, c, n, tail=TAIL)
        rows.append(
            {
                **_label(world, name),
                "n": n,
                "conditional_only": b,
                "marginal_only": c,
                "both": both,
                "neither": neither,
                "risk_difference": (b - c) / n,
                "tango_low_90": low,
                "tango_high_90": high,
            }
        )
    return pd.DataFrame(rows)


def paired_t_interval(differences):
    """Return mean, standard deviation and two-sided 95% t limits of integer differences."""
    values = np.asarray(differences)
    if values.ndim != 1 or values.size < 2 or values.dtype.kind != "i":
        raise ValueError("differences must be a signed integer vector of length at least two")
    n, total = int(values.size), int(values.sum())
    spread = n * int((values * values).sum()) - total * total
    mean, sd = total / n, math.sqrt(spread / (n * (n - 1)))
    half = float(student_t.isf(0.025, n - 1)) * sd / math.sqrt(n)
    return mean, sd, mean - half, mean + half


def time_table(world, frame):
    """Return ALT capped-time changes, inferential only for conditional minus marginal."""
    rows = []
    for left, right in (
        ("conditional", "marginal"),
        ("gaussian", "marginal"),
        ("conditional", "gaussian"),
    ):
        change = _arm(frame, left)[0] - _arm(frame, right)[0]
        mean, sd, low, high = paired_t_interval(change)
        inferential = (left, right) == ("conditional", "marginal")
        rows.append(
            {
                **_label(world, "ALT"),
                "contrast": f"{left}_minus_{right}",
                "use": "paired_t" if inferential else "descriptive",
                "n": len(frame),
                "earlier": int((change < 0).sum()),
                "tied": int((change == 0).sum()),
                "later": int((change > 0).sum()),
                "change_sum": int(change.sum()),
                "mean_change": mean,
                "sd_change": sd,
                "t_low_95": low if inferential else math.nan,
                "t_high_95": high if inferential else math.nan,
            }
        )
    return pd.DataFrame(rows)


def gate_outcomes(tango, upper_marginal, upper_conditional, time_high):
    """Return every time-benefit gate separately with their conjunction."""
    low, high = (float(value) for value in tango)
    if not all(map(math.isfinite, (low, high, upper_marginal, upper_conditional, time_high))):
        raise ValueError("gate inputs must be finite")
    gates = {
        "risk_difference_within_margin": -RISK_MARGIN < low <= high < RISK_MARGIN,
        "marginal_upper_within_limit": upper_marginal <= RISK_LIMIT,
        "conditional_upper_within_limit": upper_conditional <= RISK_LIMIT,
        "time_upper_negative": time_high < 0.0,
    }
    return {**gates, "time_benefit_established": all(gates.values())}


def primary_gates(outcomes):
    """Return the primary gate inputs and decisions from HOLD and ALT outcomes."""
    hold = outcomes["HOLD"]
    b, c, both, _ = discordances(hold)
    n = len(hold)
    tango = pca.tango_interval(b, c, n, tail=TAIL)
    upper_marginal = pca.cp_bounds(c + both, n, tail=TAIL)[1]
    upper_conditional = pca.cp_bounds(b + both, n, tail=TAIL)[1]
    change = _arm(outcomes["ALT"], "conditional")[0] - _arm(outcomes["ALT"], "marginal")[0]
    _, _, time_low, time_high = paired_t_interval(change)
    return {
        "inputs": {
            "tango_90": list(tango),
            "marginal_exact_upper_95": upper_marginal,
            "conditional_exact_upper_95": upper_conditional,
            "time_t_95": [time_low, time_high],
        },
        "gates": gate_outcomes(tango, upper_marginal, upper_conditional, time_high),
    }


def summary_tables(world, outcomes):
    """Return the deterministic summary tables of one world keyed by file name."""
    tables = {
        "arms.csv": arm_table(world, outcomes),
        "daily.csv": daily_table(world, outcomes),
        "paired.csv": paired_table(world, outcomes),
    }
    if "ALT" in outcomes:
        tables["times.csv"] = time_table(world, outcomes["ALT"])
    return tables


def _exclusive(out):
    out = Path(out)
    out.mkdir(parents=False, exist_ok=False)
    return out


def _write_calibration(out, registry, world, frame, complete):
    pipelines.save_fair_csv(frame, out / "records.csv")
    if complete:
        check_maxima(frame, calibration_cohort(world))
        payload = threshold_payload(registry, world, arm_cutoffs(frame))
        _write_json(out / "thresholds.json", payload)


def _write_evaluation(out, world, outcomes, complete):
    stacked = []
    for name, frame in outcomes.items():
        labelled = frame.copy()
        labelled.insert(0, "cohort", name)
        stacked.append(labelled)
    pipelines.save_fair_csv(pd.concat(stacked, ignore_index=True), out / "records.csv")
    if complete:
        for cohort in evaluation_cohorts(world):
            for name in _outcome_names([cohort]):
                check_outcomes(outcomes[name], cohort)
        for name, table in summary_tables(world, outcomes).items():
            pipelines.save_fair_csv(table, out / name)
        if world == "shared":
            _write_json(out / "gates.json", primary_gates(outcomes))


def _manifest(registry, phase, world, shard, shards, thresholds_sha256, inputs, files):
    return {
        "schema": "r4-ia-student-manifest-v1",
        "phase": phase,
        "world": world,
        "shard": shard,
        "shards": shards,
        "thresholds_sha256": thresholds_sha256,
        "inputs": inputs,
        "files": files,
        "identity": identity(registry),
    }


def _seal(out, registry, phase, world, shard=0, shards=1, thresholds_sha256=None, inputs=()):
    files = {path.name: _sha256(path.read_bytes()) for path in sorted(out.iterdir())}
    manifest = _manifest(
        registry, phase, world, shard, shards, thresholds_sha256, list(inputs), files
    )
    _write_json(out / "manifest.json", manifest)
    return _sha256((out / "manifest.json").read_bytes())


def run_calibrate(registry, world, out, shard=0, shards=1, batch=BATCH):
    """Write one calibration range and, when complete, its frozen thresholds."""
    cohort = shard_cohort(calibration_cohort(world), shard, shards)
    out = _exclusive(out)
    frame = calibrate_cohort(registry, world, cohort, batch)
    _write_calibration(out, registry, world, frame, shards == 1)
    return _seal(out, registry, "calibrate", world, shard, shards)


def run_evaluate(
    registry, world, thresholds, thresholds_sha256, out, shard=0, shards=1, batch=BATCH
):
    """Write one evaluation range under attested thresholds and, when complete, its summaries."""
    cutoffs = load_thresholds(thresholds, thresholds_sha256, registry, world)
    cohorts = [shard_cohort(cohort, shard, shards) for cohort in evaluation_cohorts(world)]
    out = _exclusive(out)
    outcomes = {}
    for cohort in cohorts:
        outcomes.update(evaluate_cohort(registry, world, cohort, cutoffs, batch))
    _write_evaluation(out, world, outcomes, shards == 1)
    return _seal(out, registry, "evaluate", world, shard, shards, thresholds_sha256)


def _load_shard(directory, registry, phase, world, shard, shards, thresholds_sha256):
    directory = Path(directory)
    raw = (directory / "manifest.json").read_bytes()
    records = (directory / "records.csv").read_bytes()
    files = {"records.csv": _sha256(records)}
    expected = _manifest(registry, phase, world, shard, shards, thresholds_sha256, [], files)
    if _canonical(_parse_object(raw)) != _canonical(expected):
        raise ValueError(f"shard {shard} manifest mismatch")
    integers = {name: np.int64 for name in ("base", *TIME_COLUMNS, *HIT_COLUMNS)}
    dtypes = {**integers, **{arm: np.float64 for arm in kernel.ARMS}}
    frame = pd.read_csv(io.BytesIO(records), dtype=dtypes, float_precision="round_trip")
    return frame, _sha256(raw)


def split_outcomes(frame, cohorts):
    """Return checked outcomes by cohort from strictly ordered stacked records."""
    if "cohort" not in frame.columns:
        raise ValueError("malformed outcome columns")
    expected = []
    for cohort in cohorts:
        for name in _outcome_names([cohort]):
            expected.extend([name] * (cohort.stop - cohort.start))
    if frame["cohort"].tolist() != expected:
        raise ValueError("missing, unexpected or unordered cohorts")
    outcomes = {}
    for cohort in cohorts:
        for name in _outcome_names([cohort]):
            part = frame[frame["cohort"] == name].drop(columns="cohort")
            outcomes[name] = part.reset_index(drop=True)
            check_outcomes(outcomes[name], cohort)
    return outcomes


def run_combine(
    registry, phase, world, inputs, out, thresholds=None, thresholds_sha256=None
):
    """Combine every predetermined shard, in shard order, into one complete phase."""
    _member(phase, ("calibrate", "evaluate"), "phase")
    shards = _integer(len(inputs), "shard count", 2, MAX_SHARDS)
    if phase == "evaluate":
        load_thresholds(thresholds, thresholds_sha256, registry, world)
        cohorts = evaluation_cohorts(world)
    elif thresholds is not None or thresholds_sha256 is not None:
        raise ValueError("calibration shards take no thresholds")
    else:
        cohorts = [calibration_cohort(world)]
    parts, digests = [], []
    for shard, directory in enumerate(inputs):
        frame, digest = _load_shard(
            directory, registry, phase, world, shard, shards, thresholds_sha256
        )
        ranges = [shard_cohort(cohort, shard, shards) for cohort in cohorts]
        if phase == "evaluate":
            parts.append(split_outcomes(frame, ranges))
        else:
            check_maxima(frame, ranges[0])
            parts.append(frame)
        digests.append(digest)
    out = _exclusive(out)
    if phase == "evaluate":
        outcomes = {
            name: pd.concat([part[name] for part in parts], ignore_index=True)
            for name in _outcome_names(cohorts)
        }
        _write_evaluation(out, world, outcomes, True)
    else:
        _write_calibration(out, registry, world, pd.concat(parts, ignore_index=True), True)
    return _seal(
        out, registry, phase, world, thresholds_sha256=thresholds_sha256, inputs=digests
    )


def run_pilot(registry, out, batch=BATCH):
    """Exercise every law on PILOT bases and write timing and resource use only."""
    began = time.perf_counter()
    out = _exclusive(out)
    cohorts = pilot_cohorts()
    timings, cutoffs = [], {}
    for world in WORLDS:
        if world in CALIBRATIONS:
            frame = calibrate_cohort(registry, world, cohorts["CAL"], batch, timings)
            cutoffs[world] = arm_cutoffs(frame)
        frozen = cutoffs[CALIBRATION_SOURCE[world]]
        outcomes = {}
        for name in ("HOLD", "ALT") if world in ALT_SIZE else ("HOLD",):
            outcomes.update(
                evaluate_cohort(registry, world, cohorts[name], frozen, batch, timings)
            )
        summary_tables(world, outcomes)
        if world == "shared":
            primary_gates(outcomes)
    usage = {
        "batch": batch,
        "batches": timings,
        "wall_seconds": time.perf_counter() - began,
        "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    _write_json(out / "pilot_timing.json", usage)
    return _seal(out, registry, "pilot", "all")


def _parser():
    parser = argparse.ArgumentParser(description="R4 IA Student synthetic experiment")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("pilot", "calibrate", "evaluate", "combine"):
        command = commands.add_parser(name)
        command.add_argument("--registry", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
        if name == "combine":
            command.add_argument("--phase", choices=("calibrate", "evaluate"), required=True)
            command.add_argument("--inputs", type=Path, nargs="+", required=True)
        else:
            command.add_argument("--batch", type=int, default=BATCH)
        if name in ("calibrate", "evaluate"):
            command.add_argument("--shard", type=int, default=0)
            command.add_argument("--shards", type=int, default=1)
        if name != "pilot":
            worlds = CALIBRATIONS if name == "calibrate" else WORLDS
            command.add_argument("--world", choices=tuple(worlds), required=True)
        if name in ("evaluate", "combine"):
            needed = name == "evaluate"
            command.add_argument("--thresholds", type=Path, required=needed)
            command.add_argument("--thresholds-sha256", required=needed)
    return parser


def main(argv=None):
    """Run one command and print only its phase and manifest digest."""
    options = vars(_parser().parse_args(argv))
    command = options.pop("command")
    registry = load_registry(options.pop("registry"))
    runner = {
        "pilot": run_pilot,
        "calibrate": run_calibrate,
        "evaluate": run_evaluate,
        "combine": run_combine,
    }[command]
    digest = runner(registry, **options)
    print(_canonical({"command": command, "manifest_sha256": digest}))


if __name__ == "__main__":
    main()
