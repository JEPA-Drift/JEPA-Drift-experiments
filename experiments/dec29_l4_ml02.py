"""ML02: training, initialization and calibration variation of tangent minus odd JEPA8.

CLI: python -m experiments.dec29_l4_ml02 STAGE
    smoke   PLACES: every stage on the smoke world with a reduced recipe and encoder, on the CPU
    canary  PLACES --device DEVICE: one full-recipe cell of the smoke world and one measured
            chunk of null paths; it reports costs and no cut, risk or loss
    lock    PLACES --tier TIER --counts COUNTS --canary JSON --budget-seconds S
    fit     RUN --draw D --init-id I: the four matched fits and the tangent of one cell
    final   RUN: NORM, CAL, the frozen cuts, HOLD, then ALT with its twin, for one world
PLACES is --run-dir DIR --private-dir DIR, both new. RUN is the same two directories after stage
lock, with --lock-sha256 HEX --world-id {151,152} --device DEVICE. Nothing is overwritten,
retried or selected. An error raises and leaves the records written before it.

Design: a cell is one world, one training draw nested in it and one initialization. Draws change
the PRETRAIN and PRE_DEV rows only. Initializations, batch orders, masks and derangements come
from TRAIN_SEED, so both initializations are crossed with the draws of a world and matched across
arms. The FIT1024 center and the NORM, CAL, HOLD and ALT bases are common to the cells of a world.

Gate: stage final needs a QUALIFIED record of every cell of BOTH worlds under one lock, with all
four ML01 arms COMPLETE and the JEPA tangent qualified. It checks this before it draws a row.

Cuts: per arm the larger of its CLEAN and X2 strict ranks at 0.05. The first cell of each world
also gets cuts from a second CAL draw, read on the same HOLD and ALT paths as a sensitivity. The
first CAL draw is the primary one whatever the second one gives.

Clock: 375 ticks, first score at tick 65, change at ticks 126 to 189, sign +1 only. L125 and L64
are the delay of a useful alarm, counted from 1, and 125 or 64 for every other valid path.

Reading: every row is one world, draw, initialization and CAL draw, conditional on them. Nothing
is pooled. Equal nominal risk is no equal attained risk, so paired HOLD risks stand beside.

Streams: every replicate lies in BAND, and one in the region of F28-L14 or in a band of F28-L04 or
R29-L07 raises. Intervals: a mean has one value per independent base, so its design effect is 1.
"""
import argparse
import json
import math
import time
from dataclasses import asdict
from datetime import datetime
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import torch
from scipy.stats import t as student

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_frontier as fr
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01 as ml01
from experiments import jepa_gaussian_eval as ge
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, ONSET, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, array_sha256)
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK = "DEC29_ML02_V1", "ML02"
TRAIN_SEED, ALPHA, MARGIN, SPARSE = 20261229, 0.05, 0.01, 10
CAPS, FIRST = (125, 64), (0, 0)
SCIENCE_STOP, EVIDENCE_FREEZE = "2026-12-30T15:30:00+00:00", "2026-12-30T14:30:00+00:00"
BAND = range(18400000, 18500000)
F28_L14_REGION = range(84 * 10 ** 5, 85 * 10 ** 5)
DERANGED, PCA = ml01.ROW_DERANGED_JEPA, tp.PCA
CAL_B, TANGENT_CHECK, PROBE = "CAL_B", "TANGENT_CHECK", "PROBE"
QUALIFIED, FIT_INCOMPLETE = "QUALIFIED", "FIT_INCOMPLETE"
WITHHELD, LOCK, CANARY_FILE = "WITHHELD_INVALID_PATH", "LOCK.json", "CANARY.json"
ARMS = {
    "TANGENT_JEPA8": tp.Arm(JEPA, tp.TANGENT, 8), "ODD_JEPA8": tp.Arm(JEPA, tp.ODD, 8),
    "ODD_ROW_DERANGED_JEPA8": tp.Arm(DERANGED, tp.ODD, 8),
    "ODD_RECONSTRUCTION8": tp.Arm(RECONSTRUCTION, tp.ODD, 8),
    "ODD_FROZEN_RANDOM8": tp.Arm(FROZEN_RANDOM, tp.ODD, 8),
    "RAW_PCA8": tp.Arm(PCA, tp.RAW, 8), "RAW_PCA4": tp.Arm(PCA, tp.RAW, 4)}
PRIMARY_PAIR = ("TANGENT_JEPA8", "ODD_JEPA8")
PAIRS = {
    PRIMARY_PAIR: "SAME_MODEL_TANGENT_MINUS_ODD",
    ("ODD_JEPA8", "ODD_ROW_DERANGED_JEPA8"): "TRUE_MINUS_BROKEN_PAIRING",
    ("ODD_JEPA8", "ODD_RECONSTRUCTION8"): "JEPA_MINUS_RECONSTRUCTION",
    ("ODD_JEPA8", "ODD_FROZEN_RANDOM8"): "JEPA_MINUS_INITIAL_WEIGHTS",
    ("ODD_JEPA8", "RAW_PCA8"): "ODD_JEPA_MINUS_PCA",
    ("TANGENT_JEPA8", "RAW_PCA8"): "TANGENT_JEPA_MINUS_PCA",
    ("RAW_PCA4", "RAW_PCA8"): "DIMENSION_UNMATCHED_PCA"}
TIERS = {
    "TWO_DRAWS_TWO_SEEDS": (2, 2, "TWO_DRAWS_PER_WORLD_SUPPORT_NO_POPULATION_INTERVAL"),
    "ONE_DRAW_TWO_SEEDS": (1, 2, "TRAINING_DRAW_CONFOUNDED_WITH_WORLD"),
    "ONE_DRAW_ONE_SEED": (1, 1, "TRAINING_DRAW_AND_INITIALIZATION_CONFOUNDED_WITH_WORLD")}
COUNTS = {"AIM": (2048, 4096, 256), "PILOT": (512, 1024, 128)}
UNAVAILABLE = (
    "RAW_JEPA8", "SHUFFLED_JEPA", "NEGATIVE_ORIENTATION", "ALPHA_0.025_AND_0.10",
    "GAIN_CAP_AND_COSINE_DIAGNOSTICS", "MEAN_ABLATION", "KNOWN_AXIS_1D")
OFFSETS = {
    PRETRAIN: 0, PRE_DEV: 10, ic.CENTER_FIT: 20, TANGENT_CHECK: 30, PROBE: 40, NORM: 100,
    CAL: 1000, CAL_B: 4000, HOLD: 10000, ALT: 20000}


class Cell(NamedTuple):
    """One world, a training draw nested in it and an initialization."""
    world: int
    draw: int
    init: int

    @property
    def name(self):
        """Stem of the record and of the private directory of this cell."""
        return f"W{self.world}-D{self.draw}-I{self.init}"


class Owner(NamedTuple):
    """One scored arm of a world; init is None for PCA, which a training draw alone fixes."""
    draw: int
    init: Optional[int]
    arm: str

    @property
    def name(self):
        """Label of its rows and private arrays."""
        return f"D{self.draw}-{'SHARED' if self.init is None else f'I{self.init}'}-{self.arm}"


class Spec(NamedTuple):
    """One run type: its design and count tiers, streams, recipe and chunk of bases."""
    tier: str
    counts_name: str
    firsts: dict
    n_draws: int
    n_inits: int
    counts: dict
    recipe: j1.Recipe
    chunk: int
    final: bool
    architecture: dict

    @property
    def cells(self):
        """Every cell of every world, the first matched configuration of a world first."""
        return tuple(Cell(*place) for place in product(
            self.firsts, range(self.n_draws), range(self.n_inits)))


class Job(NamedTuple):
    """Everything of one world that is fixed before CAL."""
    spec: Spec
    plan: ic.Plan
    center: np.ndarray
    views: dict
    tangents: dict
    fits: dict


def _counts(n_norm, n_cal, n_hold, n_alt):
    return {NORM: n_norm, CAL: n_cal, CAL_B: n_cal, HOLD: n_hold, ALT: n_alt,
            ic.CENTER_FIT: 1, TANGENT_CHECK: 1, PROBE: 2}


def spec_for(tier, counts_name):
    """Main design in both worlds at one declared tier of cells and one of bases."""
    n_draws, n_inits, _ = TIERS[tier]
    return Spec(tier, counts_name, {151: 18400000, 152: 18425000}, n_draws, n_inits,
                _counts(32, *COUNTS[counts_name]), l12.PRIMARY.screen.profile.recipe, 32, True,
                e0.ARCHITECTURE)


TOY_ARCHITECTURE = {**e0.ARCHITECTURE, "width": 16, "depth": 1, "heads": 2, "predictor_width": 8}
SMOKE = Spec("SMOKE", "SMOKE", {l07.SMOKE_WORLD: 18450000}, 1, 2, _counts(4, 20, 4, 4),
             b10k.SMOKE_PROFILE.recipe, 4, False, TOY_ARCHITECTURE)
CANARY = Spec("CANARY", "CANARY", {l07.SMOKE_WORLD: 18475000}, 1, 1, _counts(32, 64, 1, 1),
              l12.PRIMARY.screen.profile.recipe, 32, False, e0.ARCHITECTURE)


def plan_for(spec, world):
    """ic.Plan of the evaluation roles; only a main design uses the CAL and HOLD generators."""
    kinds = {NORM: NORM, ALT: ALT}
    if spec.final:
        kinds.update({CAL: CAL, CAL_B: CAL, HOLD: HOLD})
    return ic.Plan(spec.tier, world, {
        role: b01.Key(kinds.get(role, DIAG), spec.firsts[world] + OFFSETS[role], n_base)
        for role, n_base in spec.counts.items()})


def streams(spec):
    """Rows of the seed schedule: every generator key of every world, training draws included."""
    found = []
    for world, first in spec.firsts.items():
        keys = {f"{role}-D{draw}": b01.Key(role, first + OFFSETS[role] + draw, 1)
                for draw, role in product(range(spec.n_draws), (PRETRAIN, PRE_DEV))}
        keys.update(plan_for(spec, world).keys)
        found.extend({"seed": e0.SEED, "world_id": world, "role": role, "generator_role": key.role,
                      "first_replicate": key.first, "n_base": key.n_base}
                     for role, key in keys.items())
    return found


def replicates(spec):
    """Every replicate of every stream of one run type."""
    return [base for row in streams(spec)
            for base in range(row["first_replicate"], row["first_replicate"] + row["n_base"])]


def check_streams(spec):
    """Raise if two roles share a replicate, or one is in a historical band or outside BAND."""
    used = replicates(spec)
    l12._match("number of distinct replicates", len(set(used)), len(used))
    old = [base for band in (l04.BAND, *l07.BANDS.values(), F28_L14_REGION)
           for base in used if base in band]
    l12._match("replicates in a historical band", old, [])
    l12._match("replicates outside the ML02 band", [base for base in used if base not in BAND], [])


def sources():
    """SHA-256 of this module, ML01, the Tango module and the pinned sources of R29-L07."""
    names = (*l07.SOURCES, "dec29_l4_ml01", "dec29_l4_ml02", "jepa_gaussian_eval")
    paths = [*(Path(__file__).parent / f"{name}.py" for name in names), Path(ge.pio.__file__)]
    return {path.name: e0._sha256(path.read_bytes()) for path in paths}


def design(spec):
    """Every choice fixed before a row is drawn, as JSON types."""
    check_streams(spec)
    confounding = TIERS[spec.tier][2] if spec.tier in TIERS else "NOT_EVIDENCE"
    return json.loads(json.dumps({
        "schema": SCHEMA, "work_item": WORK, "tier": spec.tier, "counts_name": spec.counts_name,
        "scope": "ONE_LOCKED_TIER_IN_TWO_FIXED_WORLDS" if spec.final else "TOY_NOT_EVIDENCE",
        "cells": [cell._asdict() for cell in spec.cells], "confounding": confounding,
        "train_seed": TRAIN_SEED, "streams": streams(spec), "chunk": spec.chunk,
        "band": [BAND.start, BAND.stop],
        "excluded_regions": {"F28-L14": [F28_L14_REGION.start, F28_L14_REGION.stop]},
        "recipe": asdict(spec.recipe), "architecture": spec.architecture,
        "arms": {name: arm._asdict() for name, arm in ARMS.items()},
        "pairs": [[*pair, question] for pair, question in PAIRS.items()],
        "primary": {"pair": PRIMARY_PAIR, "condition": PRIVATE_SCALE_X2, "loss": "L125",
                    "cal": CAL, "companions": [CLEAN, "L64"], "delta": "LEFT_MINUS_RIGHT"},
        "clock": {"ticks": TICKS, "first_score_tick": 65, "first_changed_tick": tp.CASE.first,
                  "last_changed_tick": tp.CASE.last, "sign": 1},
        "alpha": ALPHA, "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "margin": MARGIN, "pooling": "NONE", "unavailable": UNAVAILABLE,
        "mean_interval": {"values_per_base": 1, "deff": r0.DEFF,
                          "independent_unit": "BASE", "not_units": ["SIGN", "CONDITION"]},
        "historical_readings": "SEPARATE_AND_NOT_READ_HERE",
        "evidence_freeze": EVIDENCE_FREEZE, "science_stop": SCIENCE_STOP,
        "versions": l07.versions(), "sources": sources()}))


def write_json(path, body):
    """Write one new JSON record and return the SHA-256 of its bytes."""
    data = json.dumps(body, indent=2, sort_keys=True, allow_nan=False).encode() + b"\n"
    with open(path, "xb") as file:
        file.write(data)
    return e0._sha256(data)


def open_run(spec, run_dir, private_dir, **extra):
    """Create both directories and write LOCK.json; returns its SHA-256."""
    body = {**design(spec), **extra}
    run_dir.mkdir()
    private_dir.mkdir(mode=0o700)
    (private_dir / ".gitignore").write_text("*\n")
    return write_json(run_dir / LOCK, body)


def read_lock(run_dir, digest):
    """(Spec, lock) of a main design, if the file has this digest and this code gives it again."""
    data = (run_dir / LOCK).read_bytes()
    l12._match("lock sha256", e0._sha256(data), digest)
    lock = json.loads(data)
    spec = spec_for(lock["tier"], lock["counts_name"])
    for name, value in design(spec).items():
        l12._match(f"lock {name}", lock.get(name), value)
    return spec, lock


def train_rows(spec, cell):
    """{role: rows (n, 64)} of the PRETRAIN and PRE_DEV draws of one cell."""
    world, first = d0.make_world(e0.SEED, cell.world), spec.firsts[cell.world] + cell.draw
    sizes = {PRETRAIN: spec.recipe.n_pretrain, PRE_DEV: spec.recipe.n_pre_dev}
    return {role: d0.sample_rows(world, role, n, replicate=first + OFFSETS[role])
            for role, n in sizes.items()}


def token_view(arm, path, pretrain, initial, device):
    """(view, model, normalizer) of one saved state with its TOKEN_PCA8 readout of PRETRAIN.

    A deranged state has the JEPA architecture and is read under that name.
    """
    name, checkpoint = JEPA if arm == DERANGED else arm, j1.load_checkpoint(path)
    normalizer, device = checkpoint.normalizer, j1.resolve_device(device)
    model = a0.restore_arm(name, checkpoint, device=device)
    family = l12.token_family(
        name, partial(l12.column_latents, model, normalizer, device=device), pretrain, {
            "checkpoint_epoch": checkpoint.epoch, "updates": checkpoint.update,
            "budget_updates": checkpoint.update, "initial_encoder_sha256": initial,
            "state_sha256": a0.state_sha256(checkpoint.state),
            "fitted_pretrain_sha256": array_sha256(pretrain),
            "normalizer_sha256": l12.pair_sha256(normalizer.mean, normalizer.scale)})
    view = tg.freeze([family], ((l12.TOKEN, name, b01.WIDTH),), {})[name]
    return view, model, normalizer


def center_of(spec, world):
    """FIT1024 input center of one world, common to its cells."""
    return ic.fit_centers(plan_for(spec, world), tg.NULL)[1][tp.CENTER]


def qualify_tangent(spec, cell, parts, pretrain, center):
    """tg.Derivative of the JEPA view at the FIT1024 center, withheld if a check fails."""
    view, model, normalizer = parts
    key = plan_for(spec, cell.world).keys[TANGENT_CHECK]
    rows = d0.sample_rows(d0.make_world(e0.SEED, cell.world), key.role, tg.RULE["primal_rows"],
                          replicate=key.first)
    control = tg.neural_control(view, model, normalizer, pretrain,
                                device=j1.module_device(model), verified_by=WORK)
    gap, size = tg.primal_gap(control, np.concatenate([rows, ic.reflect(rows, center)]))
    if not gap <= tg.RULE["primal_rtol"]:
        return tg.Derivative(None, {"status": tg.PRIMAL_MISMATCH, "primal_gap": gap})
    tangent, fields = tg.differentiate(control, center, size)
    return tg.Derivative(tangent, {**fields, "primal_gap": gap})


def _qualify(spec, cell, pretrain, record, device, folder):
    """Check what the arms share, read every state back and add the tangent to the record."""
    fits, center = record["fits"], center_of(spec, cell.world)
    shared = {(fit["digests"]["pretrain"], fit["digests"]["initial_encoder"])
              for fit in fits.values()}
    l12._match("number of shared PRETRAIN rows and initial encoders", len(shared), 1)
    for arm, fit in fits.items():
        parts = token_view(
            arm, folder / f"{arm}.pt", pretrain, fit["digests"]["initial_encoder"], device)
        fields = parts[0].fields
        l12._match(f"{arm} state", fields["state_sha256"], fit["digests"]["checkpoint"])
        fit["readout_sha256"] = fields["readout_sha256"]
        if arm == JEPA:
            tangent, found = qualify_tangent(spec, cell, parts, pretrain, center)
    record.update(tangent=found, center_sha256=array_sha256(center), status=found["status"])
    if tangent is not None:
        path = folder / "tangent.npz"
        np.savez(path, center=tangent.center, jacobian=tangent.jacobian)
        found.update(sha256=tangent.sha256, file_sha256=e0._sha256(path.read_bytes()))
        record["status"] = QUALIFIED


def fit_cell(spec, cell, lock_sha256, *, device, run_dir, private_dir):
    """Fit the four ML01 arms of one cell once, qualify its tangent and write one record."""
    l12._match("cell of the tier", cell in spec.cells, True)
    started, folder = time.perf_counter(), private_dir / cell.name
    output, rows, fits = run_dir / f"{cell.name}.json", train_rows(spec, cell), {}
    e0._check_new(output)
    folder.mkdir(mode=0o700)
    for arm in ml01.ARMS:
        found = ml01.fit_matched(
            arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
            seed=TRAIN_SEED, world_id=cell.world, recipe=spec.recipe,
            architecture=spec.architecture, device=device, init_id=cell.init)
        fits[arm] = {"status": found.fit.status, "updates": found.fit.updates,
                     "wall_seconds": found.fit.wall_seconds, "digests": found.digests,
                     "operations": found.operations}
        if found.fit.checkpoint is not None:
            path = folder / f"{arm}.pt"
            j1.save_checkpoint(found.fit.checkpoint, path)
            fits[arm]["file_sha256"] = e0._sha256(path.read_bytes())
        print(f"{cell.name} {arm} fit={found.fit.status}", flush=True)
    record = {
        "schema": SCHEMA, "lock_sha256": lock_sha256, "cell": cell._asdict(), "fits": fits,
        "status": FIT_INCOMPLETE, "tangent": None, "center_sha256": None}
    if all(fit["status"] == COMPLETE for fit in fits.values()):
        _qualify(spec, cell, rows[PRETRAIN], record, device, folder)
    record["usage"] = l07.measure_usage(started, str(device))
    write_json(output, record)
    return record


def check_fits(spec, lock_sha256, run_dir, private_dir):
    """{cell: record} of the whole tier; raises and names every absent or unusable control."""
    records, problems = {}, []
    for cell in spec.cells:
        path = run_dir / f"{cell.name}.json"
        if not path.is_file():
            problems.append(f"{cell.name} absent")
            continue
        record = records[cell] = json.loads(path.read_text())
        found = [record.get(name) for name in ("schema", "lock_sha256", "cell", "status")]
        if found != [SCHEMA, lock_sha256, cell._asdict(), QUALIFIED]:
            problems.append(f"{cell.name} status={record.get('status')} or its identity")
            continue
        files = {"tangent.npz": record["tangent"], **{
            f"{arm}.pt": record["fits"].get(arm, {}) for arm in ml01.ARMS}}
        for name, fields in files.items():
            path = private_dir / cell.name / name
            if not path.is_file() or e0._sha256(path.read_bytes()) != fields.get("file_sha256"):
                problems.append(f"{cell.name} {name}")
    if problems:
        raise ValueError(f"main inference is gated, missing controls: {', '.join(problems)}")
    return records


def places_of(spec):
    """Every (draw, initialization) of one world."""
    return tuple(product(range(spec.n_draws), range(spec.n_inits)))


def owner_of(draw, init, arm):
    """Owner of one arm of a cell; the initializations of a draw share the PCA arms."""
    return Owner(draw, None if ARMS[arm].view == PCA else init, arm)


def owners_of(places):
    """Distinct owners of some (draw, initialization) places, in order."""
    return tuple(dict.fromkeys(owner_of(*place, arm) for place in places for arm in ARMS))


def bases_of(plan, role):
    """Replicates of one role."""
    key = plan.keys[role]
    return range(key.first, key.first + key.n_base)


def encode(job, rows, owners):
    """({owner: (base, tick, width) codes}, {owner: largest code of its view}) of raw paths."""
    keys = {owner: (owner.draw, owner.init, ARMS[owner.arm].view) for owner in owners}
    views = {key: job.views[key] for key in keys.values()}
    stored = ic.encode(views, rows, {tp.CENTER: job.center})
    codes, sizes = {}, {}
    for owner, key in keys.items():
        _, kind, width = ARMS[owner.arm]
        if kind == tp.TANGENT:
            found = tg.tangent_codes(job.tangents[owner.draw, owner.init], rows)
        else:
            found = stored[key][:, 0] if kind == tp.RAW else ic.odd(stored[key], 1)
        codes[owner] = found[..., :width]
        sizes[owner] = np.abs(stored[key]).max(axis=(0, 1, 2))
    return codes, sizes


def fit_transform(owner, codes, size):
    """b02.Fit of the NORM codes of one arm; a constant column raises."""
    arm = ARMS[owner.arm]
    if arm.kind == tp.RAW:
        fit = b02.fit_geometry(codes.reshape(-1, arm.width), role=NORM)
    else:
        fit = tg.fit_zero(codes, size)
    if fit.status != COMPLETE or not fit.reference.active.all():
        raise ValueError(f"{owner.name} has a constant column in NORM")
    return fit


def load_job(spec, world, records, *, device, private_dir):
    """Job of one world: verified views and tangents, then one fit per arm on common NORM rows."""
    plan, center = plan_for(spec, world), center_of(spec, world)
    views, tangents = {}, {}
    for cell in (cell for cell in spec.cells if cell.world == world):
        record, folder = records[cell], private_dir / cell.name
        pretrain = train_rows(spec, cell)[PRETRAIN]
        l12._match(f"{cell.name} center", array_sha256(center), record["center_sha256"])
        for arm, fit in record["fits"].items():
            digests = fit["digests"]
            l12._match(f"{cell.name} PRETRAIN", array_sha256(pretrain), digests["pretrain"])
            view = token_view(arm, folder / f"{arm}.pt", pretrain,
                              digests["initial_encoder"], device)[0]
            found = [view.fields[name] for name in ("state_sha256", "readout_sha256")]
            l12._match(f"{cell.name} {arm} state and readout", found,
                       [digests["checkpoint"], fit["readout_sha256"]])
            views[cell.draw, cell.init, arm] = view
        if (cell.draw, None, PCA) not in views:
            family = l12.linear_family(pretrain)
            views[cell.draw, None, PCA] = tg.freeze([family], (risk.VIEWS[-1],), {})[PCA]
        with np.load(folder / "tangent.npz", allow_pickle=False) as stored:
            tangent = tg.make_tangent(stored["center"], stored["jacobian"])
        l12._match(f"{cell.name} tangent", tangent.sha256, record["tangent"]["sha256"])
        tangents[cell.draw, cell.init] = tangent
    job = Job(spec, plan, center, views, tangents, {})
    rows = tp.draw(plan, NORM, CLEAN, bases_of(plan, NORM))
    codes, sizes = encode(job, rows, owners_of(places_of(spec)))
    for owner, found in codes.items():
        job.fits[owner] = fit_transform(owner, found, sizes[owner])
    return job


def check_causal(job):
    """Raise if a changed future alters an earlier score of any arm."""
    rows = tp.draw(job.plan, PROBE, CLEAN, bases_of(job.plan, PROBE))
    later = rows.copy()
    later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
    codes = [encode(job, part, tuple(job.fits))[0] for part in (rows, later)]
    for owner, fit in job.fits.items():
        scores = [tp.score(owner.arm, fit, part[owner])[:, :ONSET] for part in codes]
        if not np.array_equal(*scores):
            raise ValueError(f"{owner.name} reads later rows")


def score_chunk(job, role, bases, owners, case=tp.CASE, clock=None):
    """{(owner, condition): (base, 375) scores} of a few bases; clock collects seconds by part.

    Both conditions have equal rows through tick 125 and must have equal scores there.
    """
    clock, found = {} if clock is None else clock, {}
    for condition in b01.STRATA:
        started = time.perf_counter()
        rows = tp.draw(job.plan, role, condition, bases, case)
        drawn = time.perf_counter()
        codes = encode(job, rows, owners)[0]
        coded = time.perf_counter()
        for owner in owners:
            scores = tp.score(owner.arm, job.fits[owner], codes[owner])
            clean = found.get((owner, CLEAN), scores)
            if not np.array_equal(scores[:, :ONSET], clean[:, :ONSET], equal_nan=True):
                raise ValueError(f"{role} {owner.name} scores differ before the first change")
            found[owner, condition] = scores
        spent = {"draw": drawn - started, "encode": coded - drawn,
                 "score": time.perf_counter() - coded}
        for name, seconds in spent.items():
            clock[name] = clock.get(name, 0.0) + seconds
    return found


def stream(job, role, owners, read, case=tp.CASE):
    """{(owner, condition): read(owner, scores) of every base} of one role, chunk by chunk."""
    bases, parts = bases_of(job.plan, role), {}
    for start in range(0, len(bases), job.spec.chunk):
        found = score_chunk(job, role, bases[start:start + job.spec.chunk], owners, case)
        for place, scores in found.items():
            parts.setdefault(place, []).append(read(place[0], scores))
    return {place: np.concatenate(part) for place, part in parts.items()}


def path_maxima(owner, scores):
    """Whole-path maximum over windows and ticks; an invalid CAL path raises."""
    found = scores.max(axis=1)
    if not np.isfinite(found).all():
        raise ValueError(f"{owner.name} has an invalid CAL path")
    return found


def rank_cut(plan, role, maxima, owner):
    """Composite Threshold of one arm from one CAL draw."""
    own = {condition: maxima[owner, role, condition] for condition in b01.STRATA}
    cut = monitor.calibrate(own, np.array(bases_of(plan, role)), role=CAL, alpha=ALPHA)
    if not min(cut.stratum_boundaries.values()) > 0.0:
        raise ValueError(f"{owner.name} needs a positive {role} cut")
    return cut


def cut_fields(owner, role, cut):
    """Record of one cut; the marginal bound holds in each condition, not for a fixed cut."""
    rank = int(fr.rank_of(cut.n_base, ALPHA))
    return {
        "owner": owner.name, "cal": role, "boundary": float(cut.boundary),
        "binding": list(cut.binding), "stratum_boundaries": dict(cut.stratum_boundaries),
        "n_cal": cut.n_base, "rank": rank, "marginal_bound_per_stratum": rank / (cut.n_base + 1)}


def path_hits(cuts, owner, scores):
    """(base, CAL draw) first alarms at every cut of one arm."""
    return np.stack([monitor.first_alarms(scores, cuts[owner, cal])
                     for cal in (CAL, CAL_B) if (owner, cal) in cuts], axis=1)


def scan(job, role, cuts, case=tp.CASE):
    """{(owner, CAL draw, condition): (n,) first alarms} of one role, each path scored once."""
    found = stream(job, role, tuple(job.fits), partial(path_hits, cuts), case)
    return {(owner, cal, condition): hits[:, column]
            for (owner, condition), hits in found.items()
            for column, cal in enumerate(cal for cal in (CAL, CAL_B) if (owner, cal) in cuts)}


def partition(hits):
    """Exhaustive masks of first alarms by their place against ticks 126 to 189."""
    hits = monitor._checked_hits(hits, TICKS)
    first, last = tp.CASE.first, tp.CASE.last
    return {"prealarm": (hits > 0) & (hits < first), "useful": (hits >= first) & (hits <= last),
            "late": hits > last, "miss": hits == monitor.NO_ALARM,
            "invalid": hits == monitor.INVALID}


def losses(hits, cap):
    """Endpoint loss of every base: useful delay from 1, else the cap, NaN if invalid."""
    parts = partition(hits)
    loss = np.where(parts["useful"], hits - tp.CASE.first + 1.0, float(cap))
    return np.where(parts["invalid"], np.nan, loss)


def paired_mean(values):
    """Mean of one value per independent base, its standard error and pointwise 95% t interval.

    One value per base makes the design effect the fixed R0 value 1, which is not estimated. A
    second axis, such as a sign or a condition, adds no independent base and raises.
    """
    if np.ndim(values) != 1:
        raise ValueError(f"needs one value per independent base, got shape {np.shape(values)}")
    n_base, delta = len(values), float(np.mean(values))
    shared = {"delta": delta, "n_base": n_base, "deff": r0.DEFF}
    se = float(np.std(values, ddof=1) / math.sqrt(n_base)) if n_base > 1 else 0.0
    se *= math.sqrt(r0.DEFF)
    if not se > 0.0:
        return {**shared, "se": None, "lo95": None, "hi95": None}
    half = float(student.ppf(0.975, n_base - 1)) * se
    return {**shared, "se": se, "lo95": delta - half, "hi95": delta + half}


def table(left, right):
    """2 x 2 counts of two paired indicators."""
    return {"both": int((left & right).sum()), "left_only": int((left & ~right).sum()),
            "right_only": int((~left & right).sum()), "neither": int((~left & ~right).sum())}


def crossover(delta, gap):
    """Cap where the loss difference changes sign, from the L64 and useful-rate differences."""
    if gap == 0.0:
        return {"c_star": None, "status": "CONSTANT_DIFFERENCE"}
    cap = CAPS[1] + delta / gap
    status = "SIGN_CHANGE_ABOVE_H" if cap > CAPS[1] else "NO_SIGN_CHANGE_ABOVE_H"
    return {"c_star": cap, "status": status}


def outcome(hits, twin):
    """First-alarm partition and losses of one arm beside the unchanged twin of every base."""
    parts, other = partition(hits), partition(twin)
    fields = {"n_base": len(hits),
              **{f"n_{name}": int(part.sum()) for name, part in parts.items()}}
    if parts["invalid"].any() or other["invalid"].any():
        return {**fields, "status": WITHHELD}
    useful = table(parts["useful"], other["useful"])
    both = parts["useful"] & other["useful"]
    return {
        **fields, "status": COMPLETE, "p_useful": float(parts["useful"].mean()),
        **{f"L{cap}": paired_mean(losses(hits, cap)) for cap in CAPS},
        "twin_useful": useful, "twin_net_useful": useful["left_only"] - useful["right_only"],
        "twin_timing_change": float((hits - twin)[both].mean()) if both.any() else None,
        **{f"twin_L{cap}": paired_mean(losses(hits, cap) - losses(twin, cap)) for cap in CAPS}}


def alt_contrast(left, right):
    """Useful rates, L125 and L64 differences and the crossing cap of two arms on one cohort."""
    parts = partition(left), partition(right)
    if any(part["invalid"].any() for part in parts):
        return {"status": WITHHELD, "n_pairs": len(left)}
    useful = table(parts[0]["useful"], parts[1]["useful"])
    gap = (useful["left_only"] - useful["right_only"]) / len(left)
    found = {f"L{cap}": paired_mean(losses(left, cap) - losses(right, cap)) for cap in CAPS}
    return {"status": COMPLETE, "n_pairs": len(left), "useful": useful, "useful_difference": gap,
            **found, "crossover": crossover(found["L64"]["delta"], gap)}


def tango(counts, tail):
    """Tango score interval of the paired risk difference, None where it is unsupported."""
    n_base = sum(counts.values())
    try:
        found = ge.pio.tango_interval(counts["left_only"], counts["right_only"], n_base, tail)
    except (ArithmeticError, RuntimeError, ValueError):
        return None
    low, high = map(float, found)
    return [low, high] if math.isfinite(low) and math.isfinite(high) else None


def risk_reading(interval):
    """Reading of one 90% interval against the one-point margins, two one-sided 5% tests."""
    if interval is None:
        return "EQUIVALENCE_UNESTABLISHED"
    low, high = interval
    if -MARGIN < low and high < MARGIN:
        return "EQUIVALENT_WITHIN_ONE_POINT"
    if low > MARGIN or high < -MARGIN:
        return "RISK_MISMATCH"
    return "EQUIVALENCE_UNESTABLISHED"


def hold_fields(hits):
    """Attained finite-horizon risk of one arm, withheld beside an invalid path."""
    n_invalid, n_alarm = int((hits == monitor.INVALID).sum()), int((hits > 0).sum())
    return {"n_base": len(hits), "n_alarm": n_alarm, "n_invalid": n_invalid,
            "risk": None if n_invalid else n_alarm / len(hits)}


def hold_contrast(left, right):
    """Paired HOLD alarms of two arms with asymptotic score intervals of the risk difference."""
    if (left == monitor.INVALID).any() or (right == monitor.INVALID).any():
        return {"status": WITHHELD, "n_pairs": len(left)}
    counts = table(left > 0, right > 0)
    narrow, discordant = tango(counts, 0.05), counts["left_only"] + counts["right_only"]
    return {"status": COMPLETE, "n_pairs": len(left), "alarms": counts,
            "p_left": float((left > 0).mean()), "p_right": float((right > 0).mean()),
            "risk_difference": (counts["left_only"] - counts["right_only"]) / len(left),
            "tango90": narrow, "tango95": tango(counts, 0.025), "reading": risk_reading(narrow),
            "sparse_discordance": discordant < SPARSE, "calibration": "ASYMPTOTIC_POINTWISE"}


def reading_role(pair, condition, cal):
    """Role of one contrast row, fixed before any row is drawn."""
    if cal == CAL_B:
        return "CAL_SENSITIVITY"
    if pair != PRIMARY_PAIR:
        return "SECONDARY"
    return "PRIMARY" if condition == PRIVATE_SCALE_X2 else "COMPANION"


def contrast_rows(spec, read, hits):
    """read(left, right) of every cell, CAL draw, condition and pair; no row is filtered."""
    rows = []
    for place in places_of(spec):
        cals = (CAL, CAL_B) if place == FIRST else (CAL,)
        for cal, condition, pair in product(cals, b01.STRATA, PAIRS):
            sides = (hits[owner_of(*place, arm), cal, condition] for arm in pair)
            rows.append({"draw": place[0], "init_id": place[1], "cal": cal, "condition": condition,
                         "left": pair[0], "right": pair[1], "question": PAIRS[pair],
                         "reading_role": reading_role(pair, condition, cal), **read(*sides)})
    return rows


def save_arrays(path, arrays):
    """Write {(owner, CAL draw, condition): values} to one new private file; returns its digest."""
    with open(path, "xb") as file:
        np.savez(file, **{f"{owner.name}-{cal}-{condition}": values
                          for (owner, cal, condition), values in arrays.items()})
    return e0._sha256(path.read_bytes())


def _where(place):
    """Fields that name one (owner, CAL draw, condition)."""
    owner, cal, condition = place
    return {"owner": owner.name, "cal": cal, "condition": condition}


def run_world(spec, world, lock_sha256, *, device, run_dir, private_dir):
    """CAL, the frozen cuts, HOLD, then ALT of one world once the whole tier passes the gate."""
    marks = [time.perf_counter()]
    records = check_fits(spec, lock_sha256, run_dir, private_dir)
    outputs = {stage: run_dir / f"W{world}-{stage}.json" for stage in (CAL, HOLD, ALT)}
    for path in outputs.values():
        e0._check_new(path)

    def publish(stage, arrays, **body):
        """Save the arrays of one stage, then its record; returns the record digest."""
        marks.append(time.perf_counter())
        return write_json(outputs[stage], {
            "schema": SCHEMA, "stage": stage, "tier": spec.tier, "world_id": world,
            "lock_sha256": lock_sha256, "pooling": "NONE", "seconds": marks[-1] - marks[-2],
            "private_sha256": save_arrays(private_dir / f"W{world}-{stage}.npz", arrays),
            "usage": l07.measure_usage(marks[0], str(device)), **body})

    job = load_job(spec, world, records, device=device, private_dir=private_dir)
    check_causal(job)
    maxima, cuts = {}, {}
    for role, owners in ((CAL, tuple(job.fits)), (CAL_B, owners_of([FIRST]))):
        for (owner, condition), values in stream(job, role, owners, path_maxima).items():
            maxima[owner, role, condition] = values
        cuts.update({(owner, role): rank_cut(job.plan, role, maxima, owner) for owner in owners})
    rows = [cut_fields(owner, role, cut) for (owner, role), cut in cuts.items()]
    cal = publish(CAL, maxima, cuts=rows)
    data = outputs[CAL].read_bytes()
    l12._match("CAL record sha256", e0._sha256(data), cal)
    l12._match("cuts read back", json.loads(data)["cuts"], rows)
    hold = scan(job, HOLD, cuts)
    arms = [{**_where(place), **hold_fields(hits)} for place, hits in hold.items()]
    contrasts = contrast_rows(spec, hold_contrast, hold)
    hold_sha256 = publish(HOLD, hold, cal_sha256=cal, arms=arms, contrasts=contrasts)
    alt, twin = (scan(job, ALT, cuts, case) for case in (tp.CASE, f28.TWIN))
    arms = [{**_where(place), **outcome(hits, twin[place])} for place, hits in alt.items()]
    arrays = {**alt, **{(owner, f"{role}_TWIN", condition): hits
                        for (owner, role, condition), hits in twin.items()}}
    contrasts = contrast_rows(spec, alt_contrast, alt)
    publish(ALT, arrays, cal_sha256=cal, hold_sha256=hold_sha256, arms=arms,
            contrasts=contrasts)
    return contrasts


def run_canary(spec, *, device, run_dir, private_dir):
    """Fit one cell, then time one chunk after a warm-up; no score or outcome is kept."""
    places, (cell,) = {"run_dir": run_dir, "private_dir": private_dir}, spec.cells
    digest = open_run(spec, **places)
    started = time.perf_counter()
    record = fit_cell(spec, cell, digest, device=device, **places)
    fitted = time.perf_counter()
    records = check_fits(spec, digest, **places)
    job = load_job(spec, cell.world, records, device=device, private_dir=private_dir)
    check_causal(job)
    setup, clock = time.perf_counter() - fitted, {}
    bases, owners = bases_of(job.plan, CAL), tuple(job.fits)
    score_chunk(job, CAL, bases[:spec.chunk], owners)
    score_chunk(job, CAL, bases[spec.chunk:2 * spec.chunk], owners, clock=clock)
    body = {
        "schema": SCHEMA, "status": "COSTS_ONLY", "lock_sha256": digest, "device": str(device),
        "device_name": torch.cuda.get_device_name(device) if str(device) != "cpu" else "cpu",
        "torch_threads": torch.get_num_threads(), "fit_seconds": fitted - started,
        "arm_fit_seconds": {arm: fit["wall_seconds"] for arm, fit in record["fits"].items()},
        "setup_seconds": setup, "chunk_bases": spec.chunk, "n_conditions": len(b01.STRATA),
        "n_scored_arms": len(owners), "chunk_seconds": clock,
        "usage": l07.measure_usage(started, str(device)), "versions": l07.versions(),
        "sources": sources()}
    write_json(run_dir / CANARY_FILE, body)
    return body


def project(canary, spec):
    """Derived sequential seconds of a tier, linear in the measured cells and chunks."""
    def chunks(*roles):
        """Chunks of some roles, each covering both conditions."""
        return sum(math.ceil(spec.counts[role] / canary["chunk_bases"]) for role in roles)

    n_cells, seconds = spec.n_draws * spec.n_inits, sum(canary["chunk_seconds"].values())
    final = n_cells * (canary["setup_seconds"] + seconds * chunks(CAL, HOLD, ALT, ALT))
    final += seconds * chunks(CAL_B)
    fits = n_cells * canary["fit_seconds"]
    return {"fit_seconds_per_world": fits, "final_seconds_per_world": final,
            "total_seconds": len(spec.firsts) * (fits + final)}


def seconds_left(now):
    """Seconds from a POSIX time to the main-science stop; raises once it has passed."""
    left = datetime.fromisoformat(SCIENCE_STOP).timestamp() - now
    if not left > 0.0:
        raise ValueError("the main-science stop has passed")
    return left


def _parser():
    """Command line of the five stages."""
    parser = argparse.ArgumentParser(description="ML02 training and calibration variation")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("smoke", "canary", "lock", "fit", "final"):
        options = stages.add_parser(stage)
        options.add_argument("--run-dir", type=Path, required=True, help="directory of records")
        options.add_argument("--private-dir", type=Path, required=True,
                             help="states and arrays, outside the repository")
        if stage in ("smoke", "canary"):
            options.add_argument("--limit-seconds", type=float, default=1800.0)
        if stage in ("canary", "fit", "final"):
            options.add_argument("--device", required=True, help="cpu or cuda:0, no fallback")
        if stage == "lock":
            options.add_argument("--tier", choices=tuple(TIERS), required=True)
            options.add_argument("--counts", choices=tuple(COUNTS), required=True)
            options.add_argument("--canary", type=Path, required=True, help="CANARY.json")
            options.add_argument("--budget-seconds", type=float, required=True)
        if stage in ("fit", "final"):
            options.add_argument("--lock-sha256", required=True, help="SHA-256 of LOCK.json")
            options.add_argument("--world-id", type=int, choices=(151, 152), required=True)
        if stage == "fit":
            options.add_argument("--draw", type=int, required=True)
            options.add_argument("--init-id", type=int, required=True)
    return parser


def lock_run(args):
    """Freeze one tier whose projection from a canary of this code fits the budget."""
    data, spec = args.canary.read_bytes(), spec_for(args.tier, args.counts)
    canary, expected = json.loads(data), {
        "schema": SCHEMA, "status": "COSTS_ONLY", "versions": l07.versions(), "sources": sources()}
    for name, value in expected.items():
        l12._match(f"canary {name}", canary.get(name), value)
    projection = project(canary, spec)
    if projection["total_seconds"] > args.budget_seconds:
        raise ValueError(f"projection {projection} exceeds the budget")
    return open_run(spec, args.run_dir, args.private_dir, canary_sha256=e0._sha256(data),
                    device=canary["device"], projection=projection,
                    budget_seconds=args.budget_seconds)


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    places = {"run_dir": args.run_dir, "private_dir": args.private_dir}
    if args.stage in ("smoke", "canary", "lock"):
        tp.check_places(parser, args.run_dir, args.private_dir)
    if args.stage == "lock":
        print(f"{LOCK} sha256={lock_run(args)}")
        return 0
    if args.stage in ("smoke", "canary"):
        with l07.deadline(args.limit_seconds):
            if args.stage == "canary":
                device = str(j1.resolve_device(args.device))
                print(json.dumps(run_canary(CANARY, device=device, **places), sort_keys=True))
                return 0
            digest = open_run(SMOKE, **places)
            for cell in SMOKE.cells:
                fit_cell(SMOKE, cell, digest, device="cpu", **places)
            run_world(SMOKE, SMOKE.cells[0].world, digest, device="cpu", **places)
        return 0
    spec, lock = read_lock(args.run_dir, args.lock_sha256)
    device = str(j1.resolve_device(args.device))
    l12._match("device", device, lock["device"])
    with l07.deadline(min(lock["budget_seconds"], seconds_left(time.time()))):
        if args.stage == "fit":
            cell = Cell(args.world_id, args.draw, args.init_id)
            record = fit_cell(spec, cell, args.lock_sha256, device=device, **places)
            return 0 if record["status"] == QUALIFIED else 1
        rows = run_world(spec, args.world_id, args.lock_sha256, device=device, **places)
    for row in rows:
        if row["reading_role"] in ("PRIMARY", "COMPANION"):
            print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
