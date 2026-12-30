"""Replication of the matched teacher-target detector control in one newly registered cell.

CLI: python -m experiments.masked_night_target_detector_replication STAGE COMMON
    plan   --budget-seconds S --budget-bytes B: the excluded cost probe, then LOCK.json
    final  --lock-sha256 HEX: the production fits, NORM, CAL, the frozen cuts, HOLD, then ALT
COMMON is --registry JSON --registry-sha256 HEX --device DEVICE --run-dir DIR --private-dir DIR.

Cell: one nonlinear world, one training draw and one initialization, all named by the registry.
Recipe, arms, clock, detector, cuts, risk gate, twins and tiers are those of the first cell in
masked_night_target_detector. Its weights and outcomes are not read, only its used streams.
Another cell needs its own registry and directories. Cells are never pooled here.

Registry: {schema, status, first, production, excluded, reserved_replicates, reserved_streams}.
production and excluded are {seed, world_id, init_id, nonlinear}. The study owns the td.SPAN
replicates from first on, and the second half serves the excluded world alone. Reserved rows are
{name, replicates: [start, stop)} and [seed, world_id]; both lists must be nonempty.

Plan: the probe fits the excluded world and times warm chunks. The lock keeps its seconds and
bytes and the first complete tier that they allow, but no digest, score or outcome of the probe.

Final: a changed registry, design, source, device or tier, or too little time or disk, stops it
before a production row is drawn, and no other tier is tried. FIT.json seals the seeds, training
rows and fit digests before NORM, and its presence stops a second run. Later records keep the
schema label of the reused runner; their lock_sha256 names this study.

Time: both stages must start before the admission freeze, and the final must end by the stop.
"""
import argparse
import json
import shutil
import tempfile
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from experiments import dec26_l4_l12 as l12
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01p as ml01p
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments import masked_night_target_canary as p0
from experiments import masked_night_target_control as c0
from experiments import masked_night_target_detector as td
from experiments import masked_night_target_readout as r1
from experiments import masked_night_train as j1
from experiments.masked_night_data import PRE_DEV, PRETRAIN
from experiments.masked_night_reconstruction import JEPA
from experiments.masked_night_train import COMPLETE

SCHEMA = "C3_TARGET_DETECTOR_REPLICATION_V1"
REGISTRY_SCHEMA = "C3_TARGET_DETECTOR_REPLICATION_REGISTRY_V1"
APPROVED, FIT = "APPROVED_REPLICATION_CELL", "FIT"
REGISTRY_FIELDS = ("schema", "status", "first", "production", "excluded", "reserved_replicates",
                   "reserved_streams")
CELL_FIELDS = ("seed", "world_id", "init_id", "nonlinear")
RECIPE, ARCHITECTURE = r1.RECIPE, r1.ARCHITECTURE
FREEZE, STOP = ml02.EVIDENCE_FREEZE, ml02.SCIENCE_STOP
PARENT_SEED, PARENT_SPAN = 19099152, (19100000, 19120000)
KNOWN_SEEDS = (e0.SEED, ml02.TRAIN_SEED, r1.CANARY_SEED, PARENT_SEED)
TRAIN_OFFSETS = {PRETRAIN: 20, PRE_DEV: 30}


class Fitted(NamedTuple):
    """The matched pair of one cell with its generator and training rows."""
    source: td.Source
    rows: dict
    pair: c0.PairedFit


def read_registry(path, digest):
    """Approved registry, if both cells and the whole span are new and differ from each other."""
    body = td._read_sealed("registry", path, digest)
    p0._fields("registry", body, REGISTRY_FIELDS)
    l12._match("registry identity", (body["schema"], body["status"]), (REGISTRY_SCHEMA, APPROVED))
    span = p0._span("registered", [body["first"], body["first"] + td.SPAN])
    streams = []
    for name in ("production", "excluded"):
        cell = body[name]
        p0._fields(name, cell, CELL_FIELDS)
        l12._match(f"{name} nonlinear flag", cell["nonlinear"] is True, True)
        d0._integer(f"{name} init_id", cell["init_id"], 0, 2 ** 32)
        stream = (d0._integer(f"{name} seed", cell["seed"], 0, 2 ** 64),
                  d0._integer(f"{name} world_id", cell["world_id"], 0, 2 ** 32))
        l12._match(f"{name} seed used before", stream[0] in KNOWN_SEEDS, False)
        p0._check_fresh(body, stream, span)
        streams.append(stream)
    l12._match("production and excluded worlds differ", streams[0] != streams[1], True)
    used = json.loads(td.READINGS.read_text())["fixed_role_intervals"].values()
    td.check_streams({"first": body["first"], "reserved_replicates": [PARENT_SPAN, *used]},
                     {"rows": {}})
    return body


def train_keys(first):
    """{role: [generator role, replicate, 1]} of the training rows of one half span."""
    return {role: [role, first + offset, 1] for role, offset in TRAIN_OFFSETS.items()}


def design(registry, registry_sha256, tier):
    """Every choice fixed before a production row is drawn, as JSON types."""
    parent = {**registry, "receipt_sha256": None}
    found = td.design(parent, {"seeds": registry["production"]}, tier)
    del found["receipt_sha256"]
    first, streams = registry["first"], found["streams"]
    streams["final"].update(train_keys(first))
    streams["probe"].update(train_keys(first + td.SPAN // 2))
    used = [base for part in streams.values() for _, start, n in part.values()
            for base in range(start, start + n)]
    l12._match("distinct replicates of all roles", len(set(used)), len(used))
    l12._match("replicates outside the registered span",
               [base for base in used if not first <= base < first + td.SPAN], [])
    modules = (d0, j1, r0, p0.masked_night_jepa, p0.masked_night_tokens)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    found["sources"].update({file.name: e0._sha256(file.read_bytes()) for file in files})
    return json.loads(json.dumps({
        **found, "schema": SCHEMA, "registry_sha256": registry_sha256,
        "excluded_seeds": registry["excluded"], "recipe": asdict(RECIPE),
        "architecture": ARCHITECTURE, "headroom": ml01p.HEADROOM, "admission_freeze": FREEZE,
        "science_stop": STOP}))


def fit_cell(cell, first, device):
    """Fitted pair of one registered cell at the frozen recipe, whatever its status."""
    td.check_generator()
    source = td.source_of(cell["seed"], cell["world_id"], cell["nonlinear"])
    l12._match("generator", source.world.kind, d0.NONLINEAR_SHARED)
    sizes = {PRETRAIN: RECIPE.n_pretrain, PRE_DEV: RECIPE.n_pre_dev}
    rows = {role: d0.sample_rows(source.world, role, sizes[role], replicate=replicate)
            for role, (_, replicate, _) in train_keys(first).items()}
    return Fitted(source, rows, c0.fit_pair(
        rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=cell["seed"], world_id=cell["world_id"], init_id=cell["init_id"], recipe=RECIPE,
        architecture=ARCHITECTURE, device=device))


def check_pair(pair):
    """Raise unless both arms completed the budget from one initial model on one schedule."""
    l12._match("pair status", pair.status, COMPLETE)
    for name in ("initial_sha256", "schedule_sha256"):
        found = [arm.provenance[name] for arm in pair.arms.values()]
        l12._match(f"one audited {name}", (None in found, len(set(found))), (False, 1))
    for arm, found in pair.arms.items():
        l12._match(f"{arm} updates", found.fit.updates, RECIPE.updates)


def make_job(fitted, plan, device):
    """ml01p.Job without NORM fits of one checked pair; its saved states are removed again."""
    check_pair(fitted.pair)
    views = {}
    with tempfile.TemporaryDirectory(prefix="c3-states-") as folder:
        for arm, found in fitted.pair.arms.items():
            path = Path(folder) / f"{arm}.pt"
            j1.save_checkpoint(found.fit.checkpoint, path)
            views[arm, None, JEPA] = ml02.token_view(
                JEPA, path, fitted.rows[PRETRAIN], found.provenance["initial_sha256"], device)[0]
    return ml01p.Job(td.CHUNK, plan, td.fit_center(fitted.source.world, plan), views, {})


def seconds_to(moment, now):
    """Seconds from a POSIX time to a fixed UTC moment; raises once it has passed."""
    left = datetime.fromisoformat(moment).timestamp() - now
    if not left > 0.0:
        raise ValueError(f"{moment} has passed")
    return left


def plan_run(registry, args, device):
    """Time the excluded world alone and freeze the tier in LOCK.json; returns its SHA-256."""
    args.run_dir.mkdir()
    args.private_dir.mkdir(mode=0o700)
    (args.private_dir / ".gitignore").write_text("*\n")
    started, cell = time.perf_counter(), registry["excluded"]
    fitted = fit_cell(cell, registry["first"] + td.SPAN // 2, device)
    job = make_job(fitted, td.probe_plan(registry, {"seeds": cell}), device)
    td.check_arms(fitted.source, job, td.fit_norm(fitted.source, job))
    cost = {"status": "EXCLUDED_COSTS_ONLY", "setup_seconds": time.perf_counter() - started,
            **td.measure_cost(fitted.source, job)}
    disk = {tier: td.measure_disk(tier, args.private_dir) for tier in td.TIERS}
    room = {"available_seconds": min(args.budget_seconds, seconds_to(STOP, time.time())),
            "available_bytes": min(args.budget_bytes, shutil.disk_usage(args.private_dir).free)}
    tier, steps = td.choose_tier(cost, disk, *room.values())
    return ml02.write_json(args.run_dir / ml02.LOCK, {
        **design(registry, args.registry_sha256, tier), "device": device, "cost": cost,
        "array_bytes": disk, "steps": steps, **room})


def read_lock(registry, args, device):
    """Sealed lock, if this code, registry and device give it again and its costs its tier."""
    lock = td._read_sealed("lock", args.run_dir / ml02.LOCK, args.lock_sha256)
    expected = {**design(registry, args.registry_sha256, lock["tier"]), "device": device}
    for name, value in expected.items():
        l12._match(f"lock {name}", lock.get(name), value)
    chosen = td.choose_tier(lock["cost"], lock["array_bytes"], lock["available_seconds"],
                            lock["available_bytes"])
    l12._match("tier chosen by the sealed costs", chosen, (lock["tier"], lock["steps"]))
    return lock


def check_room(lock, seconds, free):
    """Raise unless the sealed tier still fits with headroom; no other tier is tried."""
    step = next(row for row in lock["steps"] if row["tier"] == lock["tier"])
    for name, room in (("projected_seconds", seconds), ("projected_bytes", free)):
        if not ml01p.HEADROOM * step[name] <= room:
            raise ValueError(f"tier {lock['tier']} needs more than {room} of {name}")


def final_run(registry, lock, args, device):
    """Fit the production cell, seal its digests, then run every stage of the locked tier."""
    cell, first, output = registry["production"], registry["first"], args.run_dir / f"{FIT}.json"
    e0._check_new(output)
    fitted = fit_cell(cell, first, device)
    pair = fitted.pair
    ml02.write_json(output, {
        "schema": SCHEMA, "scope": td.SCOPE, "stage": FIT, "tier": lock["tier"],
        "lock_sha256": args.lock_sha256, "seeds": cell, "pair_status": pair.status,
        "rows": {role: {"stream": key, "n": len(fitted.rows[role]),
                        "sha256": c0._sha256({"x": fitted.rows[role]})}
                 for role, key in train_keys(first).items()},
        "arms": {arm: p0._arm_fields(found) for arm, found in pair.arms.items()},
        **{name: pair.provenance[name] for name in p0.PAIR_DIGESTS}})
    job = make_job(fitted, td.final_plan(registry, {"seeds": cell}, lock["tier"]), device)
    return td.run_final(fitted.source, job, tier=lock["tier"], lock_sha256=args.lock_sha256,
                        run_dir=args.run_dir, private_dir=args.private_dir)


def _parser():
    """Command line of the two stages; no option changes the design."""
    parser = argparse.ArgumentParser(description="teacher-target detector replication")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("plan", "final"):
        options = stages.add_parser(stage, allow_abbrev=False)
        for name in ("--registry", "--run-dir", "--private-dir"):
            options.add_argument(name, type=Path, required=True)
        for name in ("--registry-sha256", "--device"):
            options.add_argument(name, required=True)
        if stage == "plan":
            options.add_argument("--budget-seconds", type=float, required=True)
            options.add_argument("--budget-bytes", type=int, required=True)
        else:
            options.add_argument("--lock-sha256", required=True)
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    admitted = seconds_to(FREEZE, time.time())
    registry = read_registry(args.registry, args.registry_sha256)
    device = str(j1.resolve_device(args.device))
    if args.stage == "plan":
        tp.check_places(parser, args.run_dir, args.private_dir)
        with l07.deadline(min(args.budget_seconds, admitted)):
            print(f"{ml02.LOCK} sha256={plan_run(registry, args, device)}")
        return 0
    lock = read_lock(registry, args, device)
    left = min(lock["available_seconds"], seconds_to(STOP, time.time()))
    check_room(lock, left, shutil.disk_usage(args.private_dir).free)
    with l07.deadline(left):
        rows = final_run(registry, lock, args, device)
    for row in rows:
        print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
