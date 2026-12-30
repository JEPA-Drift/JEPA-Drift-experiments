"""Excluded canary of the matched training-target control: time and state bytes of one pair.

CLI: python -m experiments.masked_night_target_canary --seed S --replicate-start A
    --replicate-stop B --registry JSON --registry-sha256 HEX --device {cpu,cuda:0}
    --private-dir DIR --record JSON --limit-seconds L

Scope: one fit_pair call at RECIPE and ARCHITECTURE, the defaults of the released trainer and
model. PRETRAIN is replicate A and PRE_DEV is replicate A + 1 = B - 1 of the synthetic source,
and no other role is drawn. The record is not evidence and prices no other recipe.

Registry: a private JSON object without repeated keys, sealed by its SHA-256, with exactly
schema and status (REGISTRY_SCHEMA, APPROVED); canary {seed, world_id, init_id, nonlinear,
replicates}; reserved_replicates, a nonempty list of {name, replicates} with unique names;
reserved_streams, a nonempty list of [seed, world_id]; recipe and architecture as in design().
Replicates are half-open [start, stop). The command line repeats the seed and interval exactly.
The interval must miss every reserved span and KNOWN_BANDS, whatever their seed. Loadings,
initialization, order and masks ignore the replicate, so [seed, world_id] must be unreserved
too. Nothing here proposes a band. A refusal raises before a row is drawn, without a record.

Record: it is opened new and padded to RECORD_BYTES with status STARTED before the fits, which
reserves its disk, and is rewritten in place at the end. STARTED therefore means a killed
process. The work stops RESERVE_SECONDS before the limit, or at SIGTERM or SIGINT. A signal waits
for the running native call, so a hard bound needs an outer timeout with a kill.

Seconds: fit_seconds is the FitResult wall time, with the PRE_DEV passes, digests and final CPU
copy. FULL_ROW always runs first and pays any device warm-up, so the difference between the arms
is not the cost of the teacher context. PRE_DEV scores and selection are computed by fit_jepa but
never recorded.

Passes: each update first runs the stock forward, whose loss is discarded, and then the branch
that is trained. Only the teacher columns of the second differ between the arms.

States: each final state is written alone to a private scratch directory, measured and removed.
"""
import argparse
import hashlib
import json
import os
import re
import resource
import shutil
import signal
import stat
import tempfile
import time
import traceback
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch

from experiments import masked_night_data, masked_night_jepa, masked_night_tokens
from experiments import masked_night_target_control as c0
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    OBS_DIM, PRE_DEV, PRETRAIN, _integer, make_world, sample_rows)

SCHEMA, REGISTRY_SCHEMA = "C0_TARGET_CANARY_V1", "C0_TARGET_CANARY_REGISTRY_V1"
APPROVED, SCOPE = "APPROVED_EXCLUDED_CANARY", "EXCLUDED_NOT_EVIDENCE"
STARTED, STOPPED, FAILED = "STARTED", "STOPPED", "FAILED"
RECIPE = j1.Recipe()
ARCHITECTURE = dict(masked_night_jepa.MaskedJEPA.__init__.__kwdefaults__)
OFFSETS = {PRETRAIN: 0, PRE_DEV: 1}
KNOWN_BANDS = {"ML01-P": (18600000, 18700000), "ML04": (18740000, 18750000)}
REGISTRY_FIELDS = ("schema", "status", "canary", "reserved_replicates", "reserved_streams",
                   "recipe", "architecture")
CANARY_FIELDS = ("seed", "world_id", "init_id", "nonlinear", "replicates")
PAIR_DIGESTS = ("pretrain_sha256", "pre_dev_sha256", "normalizer_sha256")
ARM_DIGESTS = ("initial_sha256", "schedule_sha256", "final_sha256")
MAX_LIMIT_SECONDS, RESERVE_SECONDS = 1800.0, 30.0
RECORD_BYTES, MAX_STATE_BYTES = 2 ** 14, 2 ** 24
STATE, STOP_SIGNALS = "state.pt", (signal.SIGALRM, signal.SIGTERM, signal.SIGINT)


def design():
    """Recipe and architecture that the registry must repeat, as JSON types."""
    return json.loads(json.dumps({"recipe": asdict(RECIPE), "architecture": ARCHITECTURE}))


def _require(name, found, expected):
    if found != expected:
        raise ValueError(f"{name}: found {found!r}, expected {expected!r}")


def _fields(name, body, fields):
    found = sorted(body) if isinstance(body, dict) else type(body).__name__
    _require(f"{name} fields", found, sorted(fields))


def _unique(pairs):
    body = dict(pairs)
    _require("number of distinct JSON keys", len(body), len(pairs))
    return body


def _listed(name, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{name} must be a nonempty list")
    return rows


def _span(name, value):
    """Half-open (start, stop) from a JSON pair of exact integers."""
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{name} replicates must be [start, stop), got {value!r}")
    start = _integer(f"{name} start", value[0], 0, 2 ** 32)
    return start, _integer(f"{name} stop", value[1], start + 1, 2 ** 32 + 1)


def _check_fresh(body, stream, span):
    """Raise unless the canary misses every reserved span and (seed, world_id) stream."""
    spans, names = list(KNOWN_BANDS.items()), set()
    for row in _listed("reserved_replicates", body["reserved_replicates"]):
        _fields("reserved span", row, ("name", "replicates"))
        name = row["name"]
        if not isinstance(name, str) or not name or name in names:
            raise ValueError(f"ambiguous reserved name {name!r}")
        names.add(name)
        spans.append((name, _span(name, row["replicates"])))
    clashes = [name for name, (low, high) in spans if low < span[1] and span[0] < high]
    _require("reserved spans that overlap the canary", clashes, [])
    for row in _listed("reserved_streams", body["reserved_streams"]):
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError(f"a reserved stream must be [seed, world_id], got {row!r}")
        used = (_integer("reserved seed", row[0], 0, 2 ** 64),
                _integer("reserved world_id", row[1], 0, 2 ** 32))
        if used == stream:
            raise ValueError(f"the canary stream {stream} is reserved")


def read_registry(path, digest, seed, span):
    """Approved canary entry, if the sealed registry repeats this seed, interval and design."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("the registry must be a regular file")
    data = path.read_bytes()
    _require("registry sha256", hashlib.sha256(data).hexdigest(), digest)
    body = json.loads(data, object_pairs_hook=_unique)
    _fields("registry", body, REGISTRY_FIELDS)
    for name, value in {"schema": REGISTRY_SCHEMA, "status": APPROVED, **design()}.items():
        found, expected = (json.dumps(item, sort_keys=True) for item in (body[name], value))
        _require(f"registry {name}", found, expected)
    entry = body["canary"]
    _fields("canary", entry, CANARY_FIELDS)
    stream = (_integer("canary seed", entry["seed"], 0, 2 ** 64),
              _integer("canary world_id", entry["world_id"], 0, 2 ** 32))
    _integer("canary init_id", entry["init_id"], 0, 2 ** 32)
    if not isinstance(entry["nonlinear"], bool):
        raise ValueError("canary nonlinear must be true or false")
    approved = _span("canary", entry["replicates"])
    _require("canary seed and replicates", (seed, span), (stream[0], approved))
    _require("number of canary replicates", approved[1] - approved[0], len(OFFSETS))
    _check_fresh(body, stream, approved)
    return entry


def _check_private(path):
    """Raise unless scratch can go to this real directory, owned and closed to other users."""
    found = path.lstat()
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid() or found.st_mode & 0o077:
        raise ValueError("private-dir must be an owned directory, closed to group and others")
    if shutil.disk_usage(path).free < 2 * MAX_STATE_BYTES:
        raise ValueError(f"private-dir needs {2 * MAX_STATE_BYTES} free bytes")


def _write_record(file, body):
    """Rewrite the whole reserved record in place; trailing spaces keep it valid JSON."""
    data = json.dumps(body, indent=1, sort_keys=True).encode()
    if len(data) > RECORD_BYTES:
        raise ValueError(f"the record has {len(data)} bytes, more than {RECORD_BYTES}")
    file.seek(0)
    file.write(data.ljust(RECORD_BYTES))
    file.flush()
    os.fsync(file.fileno())


def _arm_fields(found):
    """Usage and provenance of one arm, without its PRE_DEV scores or selection status."""
    if found.fit is None:
        return {"status": found.status}
    columns = found.provenance["target_teacher_columns"]
    passes = {"online_forwards": 1, "teacher_forwards": 1}
    return {
        "status": found.status, "updates": found.fit.updates, "budget": found.fit.budget,
        "fit_seconds": found.fit.wall_seconds,
        **{name: found.provenance[name] for name in ARM_DIGESTS},
        "passes_per_update_from_code": {
            "stock_auxiliary_forward": {**passes, "teacher_columns": OBS_DIM, "trained": False},
            "effective_target_branch": {**passes, "teacher_columns": columns, "trained": True}}}


def _measure_state(checkpoint, path):
    """Bytes and seconds of one serialized state, which is removed before returning."""
    tensor_bytes = sum(part.numel() * part.element_size() for part in checkpoint.state.values())
    if tensor_bytes > MAX_STATE_BYTES:
        raise ValueError(f"the state has {tensor_bytes} bytes, more than {MAX_STATE_BYTES}")
    started = time.perf_counter()
    try:
        j1.save_checkpoint(checkpoint, path)
        seconds = time.perf_counter() - started
        return {"tensor_bytes": tensor_bytes, "serialized_bytes": path.stat().st_size,
                "serialize_seconds": seconds}
    finally:
        path.unlink(missing_ok=True)


def _measure(entry, device, path, body):
    """Draw both roles, fit the pair and measure its states, filling body as results arrive."""
    if device.type == "cuda":
        _require("sum computed on the device", torch.ones(2, device=device).sum().item(), 2.0)
        torch.cuda.reset_peak_memory_stats(device)
    marks = [time.perf_counter()]
    world = make_world(entry["seed"], entry["world_id"], entry["nonlinear"])
    rows = {role: sample_rows(world, role, drawn["n"], replicate=drawn["replicate"])
            for role, drawn in body["rows"].items()}
    marks.append(time.perf_counter())
    body["seconds"]["rows"] = marks[1] - marks[0]
    pair = c0.fit_pair(
        rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=entry["seed"], world_id=entry["world_id"], init_id=entry["init_id"], recipe=RECIPE,
        architecture=ARCHITECTURE, device=str(device))
    body["seconds"]["pair"] = time.perf_counter() - marks[1]
    body["arms"] = {arm: _arm_fields(found) for arm, found in pair.arms.items()}
    body.update({name: pair.provenance[name] for name in PAIR_DIGESTS}, pair_status=pair.status)
    if pair.status != j1.COMPLETE:
        body["status"] = pair.status
        return
    if device.type == "cuda":
        _require("fits used CUDA memory", torch.cuda.max_memory_allocated(device) > 0, True)
    for arm, found in pair.arms.items():
        body["arms"][arm]["state"] = _measure_state(found.fit.checkpoint, path)
    body["status"] = j1.COMPLETE


def _remove(scratch):
    """Remove the owned scratch and nothing else; returns whether it is gone."""
    try:
        if scratch is not None:
            (scratch / STATE).unlink(missing_ok=True)
            scratch.rmdir()
    except OSError:
        return False
    return True


def _usage(started, device):
    """Elapsed seconds and process peaks, with the CUDA allocator peaks if it was used."""
    found = {"elapsed_seconds": time.perf_counter() - started,
             "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if device.type == "cuda":
        found.update(cuda_peak_allocated_bytes=torch.cuda.max_memory_allocated(device),
                     cuda_peak_reserved_bytes=torch.cuda.max_memory_reserved(device))
    return found


def _provenance(device):
    """Digests of the sources that run, library versions and the device."""
    modules = (masked_night_data, masked_night_jepa, masked_night_tokens, j1, c0)
    paths = [Path(__file__), *(Path(module.__file__) for module in modules)]
    cuda = device.type == "cuda"
    return {
        "sources": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths},
        "versions": {"numpy": np.__version__, "torch": str(torch.__version__),
                     "cuda": torch.version.cuda},
        "device": str(device), "torch_threads": torch.get_num_threads(),
        "device_name": torch.cuda.get_device_name(device) if cuda else "cpu"}


def run(args):
    """Check every condition, measure the one cell and return its terminal record."""
    started = time.perf_counter()
    if not RESERVE_SECONDS < args.limit_seconds <= MAX_LIMIT_SECONDS:
        raise ValueError(
            f"limit-seconds must lie in ({RESERVE_SECONDS}, {MAX_LIMIT_SECONDS}]")
    span = (args.replicate_start, args.replicate_stop)
    entry = read_registry(args.registry, args.registry_sha256, args.seed, span)
    device = j1.resolve_device(args.device)
    _check_private(args.private_dir)
    sizes = {PRETRAIN: RECIPE.n_pretrain, PRE_DEV: RECIPE.n_pre_dev}
    body = {
        "schema": SCHEMA, "scope": SCOPE, "status": STARTED, "reason": None,
        "registry_sha256": args.registry_sha256, "canary": entry, **design(),
        "rows": {role: {"replicate": span[0] + offset, "n": sizes[role]}
                 for role, offset in OFFSETS.items()},
        "limit_seconds": args.limit_seconds, "reserve_seconds": RESERVE_SECONDS,
        **_provenance(device), "pair_status": None, "seconds": {}, "arms": {}}
    guard, scratch = {"armed": True, "signal": None}, None

    def stop(number, _frame):
        """Interrupt the work once; fit_jepa turns it into INCOMPLETE_INTERRUPTED."""
        if guard["armed"]:
            guard.update(armed=False, signal=signal.Signals(number).name)
            raise KeyboardInterrupt

    with open(args.record, "xb") as file:
        _write_record(file, body)
        previous = {number: signal.signal(number, stop) for number in STOP_SIGNALS}
        try:
            try:
                left = args.limit_seconds - RESERVE_SECONDS - (time.perf_counter() - started)
                signal.setitimer(signal.ITIMER_REAL, max(left, 1e-3))
                scratch = Path(tempfile.mkdtemp(prefix="c0-canary-", dir=args.private_dir))
                _measure(entry, device, scratch / STATE, body)
            finally:
                guard["armed"] = False
        except (Exception, KeyboardInterrupt) as error:
            traceback.print_exc()
            body.update(status=STOPPED if guard["signal"] else FAILED,
                        reason=f"{type(error).__name__}: {error}"[:500])
        signal.setitimer(signal.ITIMER_REAL, 0)
        body.update(stop_signal=guard["signal"], scratch_removed=_remove(scratch),
                    usage=_usage(started, device))
        _write_record(file, body)
        for number, handler in previous.items():
            signal.signal(number, handler)
    return body


def _decimal(text):
    """Plain nonnegative decimal integer, without sign, spaces, underscores or leading zeros."""
    if not re.fullmatch(r"0|[1-9][0-9]*", text):
        raise ValueError(text)
    return int(text)


def _parser():
    """Command line of the one canary; the recipe cannot be changed from it."""
    parser = argparse.ArgumentParser(description="excluded canary of the target control",
                                     allow_abbrev=False)
    for name in ("--seed", "--replicate-start", "--replicate-stop"):
        parser.add_argument(name, type=_decimal, required=True)
    for name in ("--registry", "--private-dir", "--record"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--registry-sha256", required=True, help="64 lowercase hex digits")
    parser.add_argument("--device", choices=("cpu", "cuda:0"), required=True)
    parser.add_argument("--limit-seconds", type=float, required=True)
    return parser


def main(argv=None):
    """Run the canary and return 0 only for a complete pair with both states measured."""
    body = run(_parser().parse_args(argv))
    print(json.dumps({name: body[name] for name in ("scope", "status", "reason")}))
    return 0 if body["status"] == j1.COMPLETE and body["scratch_removed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
