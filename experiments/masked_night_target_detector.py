"""Matched teacher-target detector control: TARGET_ONLY minus FULL_ROW in one fixed cell.

CLI: python -m experiments.masked_night_target_detector STAGE COMMON
    plan   --budget-seconds S --budget-bytes B: the excluded cost probe, then LOCK.json
    final  --lock-sha256 HEX: NORM, CAL, the frozen cuts, HOLD, then ALT with its twin
COMMON is --registry JSON --registry-sha256 HEX --receipt JSON --receipt-sha256 HEX --device DEVICE
--run-dir DIR --private-dir DIR. No stage starts without an approved registry.

Cell: the generator, rows, recipe and final states of the prediction readout, whatever its MSE was.
It kept no weights, so every stage refits the pair and stops unless the initial, schedule and final
digests are those of the sealed readout receipt.

Kernel: encoding, Page score, cuts, partition, losses and intervals are those of ML01-P. Its row
source is not, since tp.draw fixes the world to e0.SEED without the nonlinear flag. draw and
fit_center restate it for any world, and check_generator compares them with the original on the
excluded linear smoke streams. The nonlinear branch has no released counterpart to compare with.

Clock: 375 ticks, first score at 65, episode at ticks 126 to 189, sign +1. A first alarm is strictly
above the larger of the CLEAN and X2 rank cuts at 0.05 and nothing restarts at the onset.

Reading: one cell, conditional on both fits and the realized cuts. HOLD risks stand beside every
loss, and no ordering is stated unless they are equivalent within one point in both conditions. A
twin is the unchanged path of its ALT base, scored on its own. It is paired with its episode, so
it is no new base and never counts as HOLD.

Registry: {schema, status, receipt_sha256, first, reserved_replicates}. The study owns the SPAN
replicates from first on, and the second half serves the excluded probe alone. Every span of other
modules that is not known here must be listed as [start, stop).
"""
import argparse
import json
import math
import shutil
import tempfile
import time
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np

from experiments import dec26_l4_l12 as l12
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01p as ml01p
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments import masked_night_target_canary as p0
from experiments import masked_night_target_control as c0
from experiments import masked_night_target_readout as r1
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, ONSET, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_target_control import FULL_ROW, TARGET_ONLY
from experiments.masked_night_train import COMPLETE

SCHEMA, REGISTRY_SCHEMA = "C2_TARGET_DETECTOR_V1", "C2_TARGET_DETECTOR_REGISTRY_V1"
APPROVED, SCOPE = "APPROVED_DETECTOR_STREAMS", "ONE_FIXED_CELL_CONDITIONAL_ON_REALIZED_CUTS"
REGISTRY_FIELDS = ("schema", "status", "receipt_sha256", "first", "reserved_replicates")
READINGS = tp.ROOT / "results" / "mechanism30_l4" / "target_readout" / "READINGS.json"
DIGESTS = ("initial_sha256", "schedule_sha256", "final_sha256")
TIERS, CHUNK, CENTER_ROWS, PARITY = ("AIM", "PILOT"), 32, 1024, 1e-9
SPAN, RECORD_BYTES = 20000, 2 ** 20
OFFSETS = {ic.CENTER_FIT: 0, ml02.PROBE: 10, NORM: 100, CAL: 1000, HOLD: 4000, ALT: 9000}


class Owner(NamedTuple):
    """One scored arm; ml01p.encode selects its view by draw, which holds the teacher arm here."""
    draw: str
    init: None
    arm: str

    @property
    def name(self):
        """Label of its rows and private arrays."""
        return f"{self.draw}-{self.arm}"


class Source(NamedTuple):
    """World of the selected cell and its MEAN target."""
    world: d0.World
    target: object


OWNERS = tuple(Owner(arm, None, "ODD_JEPA8") for arm in (TARGET_ONLY, FULL_ROW))


def _read_sealed(name, path, digest):
    """JSON content of one regular file with this SHA-256."""
    data = l12._regular(path.parent, path.name).read_bytes()
    l12._match(f"{name} sha256", e0._sha256(data), digest)
    return json.loads(data)


def read_registry(path, digest):
    """Approved registry of the detector streams."""
    body = _read_sealed("registry", path, digest)
    ml01p._exact("registry", body, REGISTRY_FIELDS)
    l12._match("registry identity", (body["schema"], body["status"]), (REGISTRY_SCHEMA, APPROVED))
    return body


def read_receipt(path, digest):
    """Complete readout receipt, if it is the cell that the released readings describe."""
    receipt, released = _read_sealed("receipt", path, digest), json.loads(READINGS.read_text())
    seeds, rows = receipt["seeds"], receipt["rows"]
    for name, found, expected in (
            ("schema", receipt["schema"], r1.SCHEMA), ("status", receipt["status"], COMPLETE),
            ("design", receipt["design"], released["design"]),
            ("current design", r1.design(), released["design"]),
            ("nonlinear", receipt["nonlinear"], True),
            ("seed", seeds["base_seed"], released["synthetic_seed"]),
            ("world", seeds["world_id"], released["world_id"]),
            ("intervals", {role: row["interval"] for role, row in rows.items()},
             released["fixed_role_intervals"]),
            ("rows", {role: row["sha256"] for role, row in rows.items()},
             released["row_role_sha256"])):
        l12._match(f"receipt {name}", found, expected)
    return receipt


def check_streams(registry, receipt):
    """Raise if the registered span meets a span of training, heads, canary or another module."""
    first = registry["first"]
    l12._match("registered first replicate", type(first) is int and first >= 0, True)
    used = range(first, first + SPAN)
    spans = [*registry["reserved_replicates"], r1.CANARY_SPAN,
             *(row["interval"] for row in receipt["rows"].values())]
    met = [list(span) for span in spans if span[0] < used.stop and used.start < span[1]]
    met += [str(band) for band in (ml01p.BAND, *ml01p.HISTORICAL)
            if any(base in band for base in used)]
    l12._match("reserved spans that the registered span meets", met, [])


def plan_of(name, first, world_id, sizes, final):
    """ic.Plan with (CAL, HOLD, ALT) sizes; only a final plan uses the CAL and HOLD generators."""
    counts = {ic.CENTER_FIT: 1, ml02.PROBE: 2, NORM: 32, **dict(zip((CAL, HOLD, ALT), sizes))}
    kinds = {NORM: NORM, ALT: ALT, **({CAL: CAL, HOLD: HOLD} if final else {})}
    return ic.Plan(name, world_id, {
        role: b01.Key(kinds.get(role, DIAG), first + OFFSETS[role], n)
        for role, n in counts.items()})


def final_plan(registry, receipt, tier):
    """Plan of one complete tier in the first half of the registered span."""
    return plan_of(tier, registry["first"], receipt["seeds"]["world_id"], ml02.COUNTS[tier], True)


def probe_plan(registry, receipt):
    """Plan of the excluded probe in the second half of the registered span."""
    return plan_of("EXCLUDED_PROBE", registry["first"] + SPAN // 2,
                   receipt["seeds"]["world_id"], (2 * CHUNK, 1, 2 * CHUNK), False)


def source_of(seed, world_id, nonlinear):
    """Source of one world at the released MEAN divergence."""
    world = d0.make_world(seed, world_id, nonlinear)
    return Source(world, d0.make_target(world, d0.MEAN, b01.KL))


def draw(source, plan, role, condition, bases, changed=True):
    """Rows (base, 375, 64) of tp.draw for any world; changed=False gives the ALT twins."""
    world, target = source
    if plan.keys[role].role == ALT:
        pairs = [d0.sample_pair(world, target, replicate=base) for base in bases]
        rows, shifted = (np.stack(part) for part in zip(*pairs))
        if changed:
            episode = slice(tp.CASE.first - 1, tp.CASE.last)
            rows[:, episode] = shifted[:, episode]
    else:
        rows = np.stack([d0.sample_rows(world, plan.keys[role].role, TICKS, replicate=base)
                         for base in bases])
    return r0.apply_stratum(rows, condition, world.nonlinear)


def fit_center(world, plan):
    """FIT1024 input center: the mean of 1,024 rows of the CENTER_FIT stream."""
    key = plan.keys[ic.CENTER_FIT]
    return d0.sample_rows(world, key.role, CENTER_ROWS, replicate=key.first).mean(axis=0)


def check_generator():
    """Raise unless draw and fit_center restate the released ones on the linear smoke world."""
    spec, world_id = ml01p.SMOKE, l07.SMOKE_WORLD
    plan, source = ml02.plan_for(spec, world_id), source_of(e0.SEED, world_id, False)
    pairs = {"center": (fit_center(source.world, plan), ml02.center_of(spec, world_id))}
    for role, condition, changed in product((HOLD, ALT), b01.STRATA, (True, False)):
        bases, case = ml02.bases_of(plan, role)[:1], tp.CASE if changed else f28.TWIN
        pairs[f"{role} {condition} changed={changed}"] = (
            draw(source, plan, role, condition, bases, changed),
            tp.draw(plan, role, condition, bases, case))
    for name, (found, expected) in pairs.items():
        if np.shape(found) != np.shape(expected) or not np.abs(found - expected).max() <= PARITY:
            raise ValueError(f"{name} differs from the released generator")


def _leaves(value, place=()):
    """{path of names: value} of nested JSON objects."""
    if not isinstance(value, dict):
        return {place: value}
    return {key: leaf for name, part in value.items()
            for key, leaf in _leaves(part, (*place, name)).items()}


def check_reproduction(pair, receipt):
    """Raise unless the refit has every audited digest, each in its own place of the receipt."""
    l12._match("refit status", pair.status, COMPLETE)
    for name in p0.PAIR_DIGESTS:
        l12._match(f"refit {name}", pair.provenance[name], receipt[name])
    for arm, found in pair.arms.items():
        fresh, audited = _leaves(p0._arm_fields(found)), _leaves(receipt["arms"][arm])
        for name in DIGESTS:
            digest = found.provenance[name]
            places = [place for place, leaf in fresh.items() if leaf == digest]
            l12._match(f"{arm} {name} is audited", bool(places), True)
            l12._match(f"{arm} {name}", [audited.get(place) for place in places],
                       [digest] * len(places))


def prepare(receipt, plan, *, recipe, architecture, device, chunk=CHUNK):
    """(Source, ml01p.Job without fits) of the reproduced cell; it draws no role after CENTER."""
    check_generator()
    seeds, rows = receipt["seeds"], {}
    seed, world_id = seeds["base_seed"], seeds["world_id"]
    source = source_of(seed, world_id, receipt["nonlinear"])
    for role in (PRETRAIN, PRE_DEV):
        row = receipt["rows"][role]
        rows[role] = d0.sample_rows(source.world, role, row["n"], replicate=row["interval"][0])
        l12._match(f"{role} rows", c0._sha256({"x": rows[role]}), row["sha256"])
    pair = c0.fit_pair(
        rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV, seed=seed,
        world_id=world_id, init_id=seeds["init_id"], recipe=recipe, architecture=architecture,
        device=device)
    check_reproduction(pair, receipt)
    views = {}
    with tempfile.TemporaryDirectory(prefix="c2-states-") as folder:
        for arm, found in pair.arms.items():
            path = Path(folder) / f"{arm}.pt"
            j1.save_checkpoint(found.fit.checkpoint, path)
            views[arm, None, JEPA] = ml02.token_view(
                JEPA, path, rows[PRETRAIN], found.provenance["initial_sha256"], device)[0]
    return source, ml01p.Job(chunk, plan, fit_center(source.world, plan), views, {})


def fit_norm(source, job):
    """Fill job.fits from the common CLEAN NORM paths; returns one row per arm."""
    bases, rows = ml02.bases_of(job.plan, NORM), []
    codes, sizes = ml01p.encode(job, draw(source, job.plan, NORM, CLEAN, bases), OWNERS)
    for owner in OWNERS:
        fit = job.fits[owner] = tg.fit_zero(codes[owner], sizes[owner])
        usable = fit.status == COMPLETE and bool(fit.reference.active.all())
        rows.append({
            "owner": owner.name, "status": COMPLETE if usable else ml01p.COLLAPSED,
            "n_active": int(fit.reference.active.sum()),
            "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL) if usable else None})
    return rows


def check_arms(source, job, norm):
    """Raise if an arm has a constant NORM column or a score that reads later rows."""
    l12._match("collapsed arms", [row["owner"] for row in norm if row["status"] != COMPLETE], [])
    rows = draw(source, job.plan, ml02.PROBE, CLEAN, ml02.bases_of(job.plan, ml02.PROBE))
    later = rows.copy()
    later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
    codes = [ml01p.encode(job, part, OWNERS)[0] for part in (rows, later)]
    for owner in OWNERS:
        early = [tp.score(owner.arm, job.fits[owner], part[owner])[:, :ONSET] for part in codes]
        l12._match(f"{owner.name} ignores later rows", np.array_equal(*early), True)


def score_chunk(source, job, role, bases, changed=True):
    """{(owner, condition): (base, 375) scores}, equal in both conditions through tick 125."""
    found = {}
    for condition in b01.STRATA:
        rows = draw(source, job.plan, role, condition, bases, changed)
        codes = ml01p.encode(job, rows, OWNERS)[0]
        for owner in OWNERS:
            scores = tp.score(owner.arm, job.fits[owner], codes[owner])
            clean = found.get((owner, CLEAN), scores)
            if not np.array_equal(scores[:, :ONSET], clean[:, :ONSET], equal_nan=True):
                raise ValueError(f"{role} {owner.name} scores differ before the first change")
            found[owner, condition] = scores
    return found


def stream(source, job, role, read, changed=True):
    """{(owner, CAL, condition): read(owner, scores) of every base} of one role."""
    bases, parts = ml02.bases_of(job.plan, role), {}
    for start in range(0, len(bases), job.chunk):
        found = score_chunk(source, job, role, bases[start:start + job.chunk], changed)
        for (owner, condition), scores in found.items():
            parts.setdefault((owner, CAL, condition), []).append(read(owner, scores))
    return {place: np.concatenate(part) for place, part in parts.items()}


def first_hits(cuts, owner, scores):
    """First alarm of every path, strictly above the frozen cut of its arm."""
    return ml02.path_hits(cuts, owner, scores)[:, 0]


def compare(read, hits, condition):
    """read(TARGET_ONLY, FULL_ROW) of one condition on the common bases."""
    return read(*(hits[owner, CAL, condition] for owner in OWNERS))


def run_final(source, job, *, tier, lock_sha256, run_dir, private_dir):
    """NORM, CAL, the frozen cuts, HOLD, then ALT and its twin; returns the ALT contrasts."""
    for stage in (NORM, CAL, HOLD, ALT):
        e0._check_new(run_dir / f"{stage}.json")

    def publish(stage, arrays, **body):
        """Write the private arrays of one stage, then its record; returns the record digest."""
        private = ml02.save_arrays(private_dir / f"{stage}.npz", arrays) if arrays else None
        return ml02.write_json(run_dir / f"{stage}.json", {
            "schema": SCHEMA, "scope": SCOPE, "stage": stage, "tier": tier,
            "lock_sha256": lock_sha256, "pooling": "NONE", "private_sha256": private, **body})

    norm = fit_norm(source, job)
    norm_sha256 = publish(NORM, {}, arms=norm, center_sha256=array_sha256(job.center))
    check_arms(source, job, norm)
    maxima = stream(source, job, CAL, ml02.path_maxima)
    cuts = {(owner, CAL): ml02.rank_cut(job.plan, CAL, maxima, owner) for owner in OWNERS}
    rows = [ml02.cut_fields(owner, role, cut) for (owner, role), cut in cuts.items()]
    cal = publish(CAL, maxima, norm_sha256=norm_sha256, cuts=rows)
    l12._match("cuts read back", _read_sealed(CAL, run_dir / f"{CAL}.json", cal)["cuts"], rows)
    read = partial(first_hits, cuts)
    hold = stream(source, job, HOLD, read)
    risks = {condition: compare(ml02.hold_contrast, hold, condition) for condition in b01.STRATA}
    hold_sha256 = publish(
        HOLD, hold, cal_sha256=cal, contrasts=risks,
        arms=[{**ml02._where(place), **ml02.hold_fields(hits)} for place, hits in hold.items()])
    alt, twin = (stream(source, job, ALT, read, changed) for changed in (True, False))
    ml01p.check_twin(alt, twin)
    arms, contrasts = [], []
    for place, hits in alt.items():
        parts = ml02.partition(twin[place]).items()
        arms.append({**ml02._where(place), **ml01p.arm_outcome(hits, twin[place]),
                     "twin_partition": {f"n_{name}": int(part.sum()) for name, part in parts}})
    for condition in b01.STRATA:
        row = compare(ml01p.alt_contrast, alt, condition)
        contrasts.append({
            "condition": condition, "left": OWNERS[0].name, "right": OWNERS[1].name,
            "reading_role": "PRIMARY" if condition == PRIVATE_SCALE_X2 else "COMPANION", **row,
            "hold_risk": risks[condition], "statement": ml01p.statement(tier, risks, row)})
    arrays = {**alt, **{(owner, f"{role}_TWIN", condition): hits
                        for (owner, role, condition), hits in twin.items()}}
    publish(ALT, arrays, cal_sha256=cal, hold_sha256=hold_sha256, arms=arms, contrasts=contrasts)
    return contrasts


def measure_cost(source, job):
    """Seconds of one warm chunk in both conditions by role; no score or outcome is kept."""
    seconds = {}
    for role in (CAL, ALT):
        bases = ml02.bases_of(job.plan, role)
        score_chunk(source, job, role, bases[:job.chunk])
        started = time.perf_counter()
        score_chunk(source, job, role, bases[job.chunk:2 * job.chunk])
        seconds[role] = time.perf_counter() - started
    return {"chunk_bases": job.chunk, "chunk_seconds": seconds}


def measure_disk(tier, folder):
    """Bytes of the three private array files of one tier, written once with zeros and removed."""
    total, sizes = 0, dict(zip((CAL, HOLD, ALT), ml02.COUNTS[tier]))
    for stage, n in sizes.items():
        labels = (CAL, f"{CAL}_TWIN") if stage == ALT else (CAL,)
        path = folder / f"{tier}-{stage}.npz"
        ml02.save_arrays(path, {
            place: np.zeros(n) for place in product(OWNERS, labels, b01.STRATA)})
        total += path.stat().st_size
        path.unlink()
    return total


def choose_tier(cost, disk, budget_seconds, budget_bytes):
    """(tier, steps): the first complete tier that both budgets hold with headroom."""
    steps, seconds = [], cost["chunk_seconds"]
    for tier in TIERS:
        n_cal, n_hold, n_alt = (math.ceil(n / cost["chunk_bases"]) for n in ml02.COUNTS[tier])
        needed = cost["setup_seconds"] + seconds[CAL] * (n_cal + n_hold) + 2 * seconds[ALT] * n_alt
        size = disk[tier] + RECORD_BYTES
        steps.append({
            "tier": tier, "projected_seconds": needed, "projected_bytes": size,
            "affordable": (ml01p.HEADROOM * needed <= budget_seconds
                           and ml01p.HEADROOM * size <= budget_bytes)})
    chosen = [step["tier"] for step in steps if step["affordable"]]
    if not chosen:
        raise ValueError(f"no complete tier fits the budgets: {steps}")
    return chosen[0], steps


def design(registry, receipt, tier):
    """Every choice fixed before a detector row is drawn, as JSON types."""
    plans = {"final": final_plan(registry, receipt, tier), "probe": probe_plan(registry, receipt)}
    files = [Path(__file__), *(Path(module.__file__) for module in (c0, r1, p0))]
    return json.loads(json.dumps({
        "schema": SCHEMA, "scope": SCOPE, "tier": tier, "seeds": receipt["seeds"],
        "receipt_sha256": registry["receipt_sha256"], "chunk": CHUNK,
        "streams": {name: {role: [key.role, key.first, key.n_base]
                           for role, key in plan.keys.items()} for name, plan in plans.items()},
        "arms": [owner.name for owner in OWNERS], "delta": "LEFT_MINUS_RIGHT",
        "clock": [TICKS, monitor.FIRST_TICK, tp.CASE.first, tp.CASE.last],
        "primary": [PRIVATE_SCALE_X2, "L125"], "companions": [CLEAN, "L64"],
        "detector": tp.PAGE, "alpha": ml02.ALPHA, "margin": ml02.MARGIN, "caps": ml02.CAPS,
        "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "versions": l07.versions(),
        "sources": {**ml01p.sources(),
                    **{file.name: e0._sha256(file.read_bytes()) for file in files}}}))


def plan_run(registry, receipt, args, device):
    """Run the excluded probe and freeze the tier in LOCK.json; returns its SHA-256."""
    args.run_dir.mkdir()
    args.private_dir.mkdir(mode=0o700)
    (args.private_dir / ".gitignore").write_text("*\n")
    started = time.perf_counter()
    source, job = prepare(receipt, probe_plan(registry, receipt), recipe=r1.RECIPE,
                          architecture=r1.ARCHITECTURE, device=device)
    check_arms(source, job, fit_norm(source, job))
    cost = {"status": "EXCLUDED_COSTS_ONLY", "setup_seconds": time.perf_counter() - started,
            **measure_cost(source, job)}
    disk = {tier: measure_disk(tier, args.private_dir) for tier in TIERS}
    free = shutil.disk_usage(args.private_dir).free
    tier, steps = choose_tier(cost, disk, args.budget_seconds, min(args.budget_bytes, free))
    return ml02.write_json(args.run_dir / ml02.LOCK, {
        **design(registry, receipt, tier), "device": device, "cost": cost, "array_bytes": disk,
        "steps": steps, "budget_seconds": args.budget_seconds, "budget_bytes": args.budget_bytes})


def _parser():
    """Command line of the two stages; no option changes the design."""
    parser = argparse.ArgumentParser(description="matched teacher-target detector control")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("plan", "final"):
        options = stages.add_parser(stage, allow_abbrev=False)
        for name in ("--registry", "--receipt", "--run-dir", "--private-dir"):
            options.add_argument(name, type=Path, required=True)
        for name in ("--registry-sha256", "--receipt-sha256", "--device"):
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
    registry = read_registry(args.registry, args.registry_sha256)
    l12._match("registered receipt", args.receipt_sha256, registry["receipt_sha256"])
    receipt = read_receipt(args.receipt, args.receipt_sha256)
    check_streams(registry, receipt)
    device = str(j1.resolve_device(args.device))
    if args.stage == "plan":
        tp.check_places(parser, args.run_dir, args.private_dir)
        with l07.deadline(args.budget_seconds):
            print(f"{ml02.LOCK} sha256={plan_run(registry, receipt, args, device)}")
        return 0
    lock = _read_sealed("lock", args.run_dir / ml02.LOCK, args.lock_sha256)
    for name, value in {**design(registry, receipt, lock["tier"]), "device": device}.items():
        l12._match(f"lock {name}", lock.get(name), value)
    with l07.deadline(lock["budget_seconds"]):
        source, job = prepare(receipt, final_plan(registry, receipt, lock["tier"]),
                              recipe=r1.RECIPE, architecture=r1.ARCHITECTURE, device=device)
        rows = run_final(source, job, tier=lock["tier"], lock_sha256=args.lock_sha256,
                         run_dir=args.run_dir, private_dir=args.private_dir)
    for row in rows:
        print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
