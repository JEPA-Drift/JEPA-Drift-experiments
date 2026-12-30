"""One W151 cell of the matched target control, read by equal per-column affine heads.

CLI: python -m experiments.masked_night_target_readout --seed S --replicate-start A
    --replicate-stop B --registry JSON --registry-sha256 HEX --device {cpu,cuda:0}
    --record JSON --train-limit-seconds T --total-limit-seconds L

Scope: one world key, one training draw and one initialization, with one fit_pair call at the
recipe of the excluded canary. Both arms keep their final-epoch weights and nothing is selected.
PRE_DEV is scored inside fit_jepa, but its scores are neither used nor recorded. No detector,
NORM, CAL, HOLD or ALT role exists here, and no weights are written.

World: loadings are keyed by (seed, world_id). World 151 under a fresh seed therefore has other
loadings than the ML02 cell W151-D0-I0; only the key is shared.

Registry: a private JSON object without repeated keys, sealed by its SHA-256, with exactly
schema and status (REGISTRY_SCHEMA, APPROVED); design as in design(); cell {seed, world_id,
init_id, nonlinear, namespaces}; reserved_replicates and reserved_streams as in the canary.
namespaces gives each of NAMESPACES one half-open replicate interval of width 1, in that order
and filling [A, B) = [A, A + 4). The interval must miss KNOWN_BANDS, the excluded canary and all
reserved spans, whatever their seed; the canary seed is refused as well. Bands of other modules
are not known here and must be listed. A refusal raises before any draw, without a receipt.

Readout: the covering masks of A3 hide every column once or more, and each column is read under
the first mask that hides it. One head per arm and column maps its 8 predictor outputs to the
value standardized by the shared PRETRAIN normalizer. Heads have an intercept and a ridge of
RIDGE times the mean output variance, so the scale of an arm's latents does not change its
penalty. Outputs that are constant over HEAD_TRAIN get the intercept alone and are counted.
column_views also runs one teacher pass per arm, whose residual is dropped.

Contrast: the squared error is averaged over the observed columns of a row, then differenced as
TARGET_ONLY - FULL_ROW, so negative favors TARGET_ONLY. The 95% normal interval takes HEAD_DEV
rows as independent (deff = 1) and is conditional on this world, draw, initialization, both fits
and both heads. It says nothing about other cells. CONSTANT, the HEAD_TRAIN mean, is a reference.

Invalid data: rows without an observed column leave both arms and are counted. An infinite raw
value, a nonfinite predictor output, or a column with fewer than MIN_FIT_ROWS observed HEAD_TRAIN
values ends the run as INVALID_READOUT without a contrast. Counts taken before it are kept.

Bounds: T bounds fit_pair alone. L bounds the run and must hold T, HEAD_RESERVE_SECONDS and
RECEIPT_RESERVE_SECONDS, which the fits can never spend. The canary priced fits and state
serialization only, so both reserves are declared budgets, not measurements. A signal waits for
the running native call, so a hard bound needs an outer timeout with a kill.

Receipt: opened new, padded to RECEIPT_BYTES with status STARTED, and rewritten in place at the
end whatever the outcome or sign. STARTED therefore means a killed process. receipt_write is the
time of a first terminal write, which a second one records.
"""
import argparse
import hashlib
import json
import math
import os
import shlex
import shutil
import signal
import sys
import time
import traceback
from contextlib import contextmanager
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import NamedTuple

import numpy as np
import torch

from experiments import masked_night_predictor_view as a3b
from experiments import masked_night_target_canary as p0
from experiments import masked_night_target_control as c0
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    HEAD_DEV, HEAD_TRAIN, OBS_DIM, PRE_DEV, PRETRAIN, ROLES, _integer, make_world, sample_rows)
from experiments.masked_night_target_control import ARMS, FULL_ROW, TARGET_ONLY

SCHEMA, REGISTRY_SCHEMA = "C1_TARGET_READOUT_V1", "C1_TARGET_READOUT_REGISTRY_V1"
APPROVED, SCOPE = "APPROVED_SINGLE_CELL", "ONE_WORLD_ONE_DRAW_ONE_INITIALIZATION"
STARTED, STOPPED, FAILED, INVALID = "STARTED", "STOPPED", "FAILED", "INVALID_READOUT"
RECIPE, ARCHITECTURE, WORLD_ID = p0.RECIPE, p0.ARCHITECTURE, 151
NAMESPACES = (PRETRAIN, PRE_DEV, HEAD_TRAIN, HEAD_DEV)
HEAD_ROWS = {HEAD_TRAIN: 8192, HEAD_DEV: 8192}
CANARY_SEED, CANARY_SPAN = 19099151, (19090000, 19090002)
REGISTRY_FIELDS = (
    "schema", "status", "design", "cell", "reserved_replicates", "reserved_streams")
CELL_FIELDS = ("seed", "world_id", "init_id", "nonlinear", "namespaces")
RIDGE, MIN_FIT_ROWS, RESOLUTION = 1e-4, 64, 1e-12
DEFF, LEVEL, NORMAL_QUANTILE = 1.0, 0.95, 1.959963984540054
CONSTANT, CONTRAST = "CONSTANT", "TARGET_ONLY_MINUS_FULL_ROW"
MAX_TOTAL_SECONDS, HEAD_RESERVE_SECONDS, RECEIPT_RESERVE_SECONDS = 3600.0, 180.0, 30.0
RECEIPT_BYTES = 2 ** 16


class InvalidReadout(ValueError):
    """The data or outputs of a head role cannot support the declared contrast."""


class Head(NamedTuple):
    """Affine maps of all columns: center (64, d), weights (64, d) and offset (64,)."""
    center: np.ndarray
    weights: np.ndarray
    offset: np.ndarray


class View(NamedTuple):
    """Standardized values and observed flags (n, 64), and {arm: outputs (n, 64, d)}."""
    values: np.ndarray
    observed: np.ndarray
    outputs: dict


class Clock:
    """Run clock with one alarm, whose first stop signal interrupts the work."""

    def __init__(self):
        self.started, self.armed, self.signal = time.perf_counter(), True, None

    def elapsed(self):
        """Seconds since the run began."""
        return time.perf_counter() - self.started

    def alarm(self, at):
        """Raise SIGALRM once the run has lasted the given seconds."""
        signal.setitimer(signal.ITIMER_REAL, max(at - self.elapsed(), 1e-3))

    def stop(self, number, _frame):
        """Signal handler; fit_jepa turns the interrupt into INCOMPLETE_INTERRUPTED."""
        if self.armed:
            self.armed, self.signal = False, signal.Signals(number).name
            raise KeyboardInterrupt


@contextmanager
def _timed(seconds, name):
    """Record the wall time of a phase, also when it raises."""
    started = time.perf_counter()
    try:
        yield
    finally:
        seconds[name] = time.perf_counter() - started


def design():
    """Everything besides the cell that the registry must repeat, as JSON types."""
    return json.loads(json.dumps({
        "recipe": asdict(RECIPE), "architecture": ARCHITECTURE, "head_rows": HEAD_ROWS,
        "ridge": RIDGE, "min_fit_rows": MIN_FIT_ROWS, "contrast": CONTRAST,
        "interval_level": LEVEL, "deff": DEFF}))


def _check_limits(train, total):
    """Raise unless the total bound holds the training bound and both reserves."""
    least = train + HEAD_RESERVE_SECONDS + RECEIPT_RESERVE_SECONDS
    if not (train > 0.0 and least <= total <= MAX_TOTAL_SECONDS):
        raise ValueError(f"limits: training {train} needs a total in [{least}, "
                         f"{MAX_TOTAL_SECONDS}], got {total}")


def read_registry(path, digest, seed, span):
    """Approved cell, if the sealed registry repeats this seed, interval and design."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("the registry must be a regular file")
    data = path.read_bytes()
    p0._require("registry sha256", hashlib.sha256(data).hexdigest(), digest)
    body = json.loads(data, object_pairs_hook=p0._unique)
    p0._fields("registry", body, REGISTRY_FIELDS)
    for name, value in (("schema", REGISTRY_SCHEMA), ("status", APPROVED), ("design", design())):
        found, expected = (json.dumps(item, sort_keys=True) for item in (body[name], value))
        p0._require(f"registry {name}", found, expected)
    entry = body["cell"]
    p0._fields("cell", entry, CELL_FIELDS)
    stream = (_integer("cell seed", entry["seed"], 0, 2 ** 64),
              _integer("cell world_id", entry["world_id"], 0, 2 ** 32))
    p0._require("cell seed and world_id", stream, (seed, WORLD_ID))
    _integer("cell init_id", entry["init_id"], 0, 2 ** 32)
    if not isinstance(entry["nonlinear"], bool):
        raise ValueError("cell nonlinear must be true or false")
    p0._fields("namespaces", entry["namespaces"], NAMESPACES)
    spans = {role: p0._span(role, entry["namespaces"][role]) for role in NAMESPACES}
    p0._require("cell namespaces", spans, {
        role: (span[0] + place, span[0] + place + 1) for place, role in enumerate(NAMESPACES)})
    p0._require("command line interval", span, (span[0], span[0] + len(NAMESPACES)))
    if seed == CANARY_SEED or (span[0] < CANARY_SPAN[1] and CANARY_SPAN[0] < span[1]):
        raise ValueError(f"the cell meets the excluded canary {CANARY_SPAN} at {CANARY_SEED}")
    p0._check_fresh(body, stream, span)
    return entry


def readout_masks(config):
    """Covering masks of A3, checked to hide every column and never to show a target."""
    masks = a3b.covering_masks(config)
    hidden = np.unique(np.concatenate([mask.target for mask in masks]))
    p0._require("hidden columns", hidden.tolist(), list(range(OBS_DIM)))
    shown = sum(np.intersect1d(mask.context, mask.target).size for mask in masks)
    p0._require("targets shown as context", shown, 0)
    return masks


def standardize(normalizer, rows):
    """Values (n, 64) in shared PRETRAIN units and their observed flags; NaN is missing."""
    if np.isinf(rows).any():
        raise InvalidReadout(f"{int(np.isinf(rows).sum())} raw values are infinite")
    values, missing = normalizer.normalize(rows)
    return np.asarray(values, dtype=np.float64), ~np.asarray(missing, dtype=bool)


def predictor_outputs(model, normalizer, rows, masks, device):
    """Predictor outputs (n, 64, d), each column read under a mask that hides it."""
    outputs, _ = a3b.column_views(model, normalizer, rows, device, masks)
    return outputs.reshape(len(rows), OBS_DIM, -1).astype(np.float64)


def read_role(models, normalizer, rows, masks, device):
    """View of one head role, with the same rows and masks in both arms."""
    values, observed = standardize(normalizer, rows)
    return View(values, observed, {
        arm: predictor_outputs(model, normalizer, rows, masks, device)
        for arm, model in models.items()})


def count_view(view):
    """Observed, missing and invalid counts of one head role."""
    observed = view.observed
    return {
        "rows": len(observed), "observed_targets": int(observed.sum()),
        "missing_targets": int((~observed).sum()),
        "rows_without_observed_target": int((~observed.any(axis=1)).sum()),
        "fewest_observed_rows_in_a_column": int(observed.sum(axis=0).min()),
        "nonfinite_outputs": {
            arm: int((~np.isfinite(part)).sum()) for arm, part in view.outputs.items()}}


def check_view(view, min_rows):
    """Raise InvalidReadout on nonfinite outputs or a column with too few observed rows."""
    bad = [arm for arm, part in view.outputs.items() if not np.isfinite(part).all()]
    if bad:
        raise InvalidReadout(f"predictor outputs of {bad} are not finite")
    fewest = int(view.observed.sum(axis=0).min())
    if fewest < min_rows:
        raise InvalidReadout(f"a column has {fewest} observed rows, fewer than {min_rows}")


def fit_head(outputs, values, observed):
    """Ridge-penalized affine map of each column from its own outputs, on observed rows."""
    n_columns, width = outputs.shape[1:]
    center, weights = np.zeros((2, n_columns, width))
    offset = np.zeros(n_columns)
    for column in range(n_columns):
        rows = observed[:, column]
        x, y = outputs[rows, column], values[rows, column]
        center[column], offset[column] = x.mean(axis=0), y.mean()
        x = x - center[column]
        gram = x.T @ x / len(x)
        spread = np.trace(gram) / width
        if spread > RESOLUTION * np.square(outputs[rows, column]).mean():
            gram[np.diag_indices(width)] += RIDGE * spread
            weights[column] = np.linalg.solve(gram, x.T @ (y - offset[column]) / len(x))
    return Head(center, weights, offset)


def squared_errors(head, outputs, view):
    """Squared errors (n, 64) in standardized units, 0 where the value is missing."""
    predicted = head.offset + np.einsum("ncd,cd->nc", outputs - head.center, head.weights)
    return np.where(view.observed, np.square(predicted - view.values), 0.0)


def compare(squared, observed):
    """(paired contrast, per-column MSE) over the rows with an observed column."""
    valid, per_row, per_column = observed.any(axis=1), observed.sum(axis=1), observed.sum(axis=0)
    n = int(valid.sum())
    if n < 2 or not all(np.isfinite(part).all() for part in squared.values()):
        raise InvalidReadout(f"{n} usable rows, or a nonfinite squared error")
    rows = {arm: part[valid].sum(axis=1) / per_row[valid] for arm, part in squared.items()}
    delta = rows[TARGET_ONLY] - rows[FULL_ROW]
    mean, error = float(delta.mean()), math.sqrt(DEFF * delta.var(ddof=1) / n)
    margin = NORMAL_QUANTILE * error
    contrast = {
        "contrast": CONTRAST, "units": "SQUARED_STANDARDIZED_VALUE", "difference": mean,
        "standard_error": error, "interval": [mean - margin, mean + margin], "level": LEVEL,
        "deff": DEFF, "n_rows": n, "excluded_rows": len(valid) - n, "interval_scope": SCOPE,
        "mse": {arm: float(part.mean()) for arm, part in rows.items()},
        "rows_by_sign": {"negative": int((delta < 0).sum()), "zero": int((delta == 0).sum()),
                         "positive": int((delta > 0).sum())},
        "row_difference_range": [float(delta.min()), float(delta.max())],
        "row_difference_sha256": c0._sha256({"delta": delta})}
    return contrast, {
        "observed": per_column.tolist(),
        "mse": {arm: [float(total / n_seen) if n_seen else None
                      for total, n_seen in zip(part.sum(axis=0), per_column)]
                for arm, part in squared.items()}}


def read_cell(models, normalizer, masks, draw, device, found, seconds):
    """Fit both heads on HEAD_TRAIN, then draw HEAD_DEV once and add its contrast to found."""
    with _timed(seconds, "head_fit"):
        train = read_role(models, normalizer, draw(HEAD_TRAIN), masks, device)
        found["counts"] = {HEAD_TRAIN: count_view(train)}
        check_view(train, MIN_FIT_ROWS)
        heads = {arm: fit_head(part, train.values, train.observed)
                 for arm, part in train.outputs.items()}
        found["heads"] = {
            arm: {"sha256": c0._sha256(head._asdict()),
                  "constant_columns": int((~head.weights.any(axis=1)).sum())}
            for arm, head in heads.items()}
    with _timed(seconds, "evaluation"):
        dev = read_role(models, normalizer, draw(HEAD_DEV), masks, device)
        found["counts"][HEAD_DEV] = count_view(dev)
        check_view(dev, 0)
        squared = {arm: squared_errors(head, dev.outputs[arm], dev)
                   for arm, head in heads.items()}
        mean = heads[FULL_ROW]._replace(weights=np.zeros_like(heads[FULL_ROW].weights))
        squared[CONSTANT] = squared_errors(mean, dev.outputs[FULL_ROW], dev)
        found["contrast"], found["columns"] = compare(squared, dev.observed)


def _draw(world, body, role):
    """Rows of one registered namespace, with their digest added to the receipt."""
    drawn = body["rows"][role]
    rows = sample_rows(world, role, drawn["n"], replicate=drawn["interval"][0])
    drawn["sha256"] = c0._sha256({"x": rows})
    return rows


def _restore(found, device):
    """Frozen final-epoch model of one arm, checked against the digest of its fit."""
    model = j1.restore(found.fit.checkpoint, device=device)
    p0._require(f"{found.arm} final state", c0._sha256(c0._cpu_state(model)),
                found.provenance["final_sha256"])
    return model


def _work(entry, args, device, body, clock):
    """Fit the pair and read it, filling body as results arrive."""
    seconds, total = body["seconds"], args.total_limit_seconds - RECEIPT_RESERVE_SECONDS
    clock.alarm(total - HEAD_RESERVE_SECONDS)
    if device.type == "cuda":
        p0._require("sum computed on the device", torch.ones(2, device=device).sum().item(), 2.0)
        torch.cuda.reset_peak_memory_stats(device)
    masks = readout_masks(RECIPE.mask)
    body["readout"]["masks_sha256"] = c0._sha256({
        f"{name} {place}": getattr(mask, name)
        for place, mask in enumerate(masks) for name in ("context", "target")})
    draw = partial(_draw, make_world(entry["seed"], WORLD_ID, entry["nonlinear"]), body)
    with _timed(seconds, "fit_rows"):
        pretrain, pre_dev = draw(PRETRAIN), draw(PRE_DEV)
    clock.alarm(min(clock.elapsed() + args.train_limit_seconds, total - HEAD_RESERVE_SECONDS))
    with _timed(seconds, "matched_fits"):
        pair = c0.fit_pair(
            pretrain, pre_dev, pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV, seed=entry["seed"],
            world_id=WORLD_ID, init_id=entry["init_id"], recipe=RECIPE,
            architecture=ARCHITECTURE, device=str(device))
    body["arms"] = {
        arm: {**p0._arm_fields(found),
              "pre_dev_selection_status": found.provenance.get("selection_status")}
        for arm, found in pair.arms.items()}
    body.update({name: pair.provenance[name] for name in p0.PAIR_DIGESTS},
                pair_status=pair.status)
    if pair.status != j1.COMPLETE:
        body.update(status=pair.status, reason="the matched fits are incomplete")
        return
    clock.alarm(total)
    with _timed(seconds, "restore"):
        models = {arm: _restore(found, device) for arm, found in pair.arms.items()}
    normalizer = pair.arms[FULL_ROW].fit.checkpoint.normalizer
    read_cell(models, normalizer, masks, draw, device, body["readout"], seconds)
    digests = {drawn["sha256"] for drawn in body["rows"].values()}
    p0._require("distinct role digests", len(digests), len(NAMESPACES))
    body["status"] = j1.COMPLETE


def _write_receipt(file, body):
    """Rewrite the whole reserved receipt in place; trailing spaces keep it valid JSON."""
    data = json.dumps(body, indent=1, sort_keys=True, allow_nan=False).encode()
    if len(data) > RECEIPT_BYTES:
        raise ValueError(f"the receipt has {len(data)} bytes, more than {RECEIPT_BYTES}")
    file.seek(0)
    file.write(data.ljust(RECEIPT_BYTES))
    file.flush()
    os.fsync(file.fileno())


def run(args, command):
    """Check every condition, run the one cell and return its terminal receipt."""
    clock = Clock()
    _check_limits(args.train_limit_seconds, args.total_limit_seconds)
    span = (args.replicate_start, args.replicate_stop)
    entry = read_registry(args.registry, args.registry_sha256, args.seed, span)
    device = j1.resolve_device(args.device)
    sizes = {PRETRAIN: RECIPE.n_pretrain, PRE_DEV: RECIPE.n_pre_dev, **HEAD_ROWS}
    body = {
        "schema": SCHEMA, "scope": SCOPE, "status": STARTED, "reason": None,
        "command": shlex.join(command), "registry_sha256": args.registry_sha256,
        "design": design(), "nonlinear": entry["nonlinear"],
        "seeds": {"base_seed": args.seed, "world_id": WORLD_ID, "training_draw": span[0],
                  "init_id": entry["init_id"], "calibration_draw": None},
        "rows": {role: {"interval": entry["namespaces"][role], "role_key": ROLES.index(role),
                        "n": sizes[role]} for role in NAMESPACES},
        "limits": {"train_seconds": args.train_limit_seconds,
                   "total_seconds": args.total_limit_seconds,
                   "head_reserve_seconds": HEAD_RESERVE_SECONDS,
                   "receipt_reserve_seconds": RECEIPT_RESERVE_SECONDS},
        "disk": {"receipt_bytes": RECEIPT_BYTES, "weight_files_written": 0,
                 "free_bytes_at_start": shutil.disk_usage(args.record.parent).free},
        **p0._provenance(device), "pair_status": None, "seconds": {}, "arms": {}, "readout": {}}
    for path in map(Path, (__file__, a3b.__file__, a3b.r0.__file__, a3b.e0.__file__)):
        body["sources"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    with open(args.record, "xb") as file:
        _write_receipt(file, body)
        previous = {number: signal.signal(number, clock.stop) for number in p0.STOP_SIGNALS}
        try:
            try:
                _work(entry, args, device, body, clock)
            finally:
                clock.armed = False
        except (Exception, KeyboardInterrupt) as error:
            traceback.print_exc()
            status = INVALID if isinstance(error, InvalidReadout) else FAILED
            body.update(status=STOPPED if clock.signal else status,
                        reason=f"{type(error).__name__}: {error}"[:500])
        signal.setitimer(signal.ITIMER_REAL, 0)
        body.update(stop_signal=clock.signal, usage=p0._usage(clock.started, device))
        written = time.perf_counter()
        _write_receipt(file, body)
        body["seconds"]["receipt_write"] = time.perf_counter() - written
        _write_receipt(file, body)
        for number, handler in previous.items():
            signal.signal(number, handler)
    return body


def _parser():
    """Command line of the one cell; the design cannot be changed from it."""
    parser = argparse.ArgumentParser(description="one W151 readout of the target control",
                                     allow_abbrev=False)
    for name in ("--seed", "--replicate-start", "--replicate-stop"):
        parser.add_argument(name, type=p0._decimal, required=True)
    for name in ("--registry", "--record"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--registry-sha256", required=True, help="64 lowercase hex digits")
    parser.add_argument("--device", choices=("cpu", "cuda:0"), required=True)
    for name in ("--train-limit-seconds", "--total-limit-seconds"):
        parser.add_argument(name, type=float, required=True)
    return parser


def main(argv=None):
    """Run the cell and return 0 only for a complete readout, whatever its sign."""
    argv = sys.argv[1:] if argv is None else list(argv)
    command = ["python", "-m", "experiments.masked_night_target_readout", *argv]
    body = run(_parser().parse_args(argv), command)
    print(json.dumps({name: body[name] for name in ("scope", "status", "reason")}))
    return 0 if body["status"] == j1.COMPLETE else 1


if __name__ == "__main__":
    raise SystemExit(main())
