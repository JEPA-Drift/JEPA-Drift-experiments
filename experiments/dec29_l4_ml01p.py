"""ML01-P: matched ODD_JEPA8 minus ODD_ROW_DERANGED_JEPA8 without any derivative.

CLI: python -m experiments.dec29_l4_ml01p STAGE
    smoke   PLACES: toy fits and every stage on the smoke world, on the CPU
    canary  PLACES --device DEVICE: one full-recipe cell of the smoke world through every stage,
            then one timed chunk; EXCLUDED from all evidence
    lock    PLACES --canary JSON --budget-seconds S [--parent-run-dir DIR --parent-private-dir DIR
            --parent-lock-sha256 HEX --parent-receipts JSON --parent-receipts-sha256 HEX]: the
            largest affordable tier of LADDER
    adopt   RUN --parent-run-dir DIR --parent-private-dir DIR --draw D --init-id I
    fit     RUN --draw D --init-id I: four matched fits of one REFITTED cell
    final   RUN: NORM, CAL, the frozen cuts, HOLD, then ALT with its twin, for one world
PLACES is --run-dir DIR --private-dir DIR, both new. RUN is the same two directories after stage
lock, with --lock-sha256 HEX --world-id {151,152} --device DEVICE. Nothing is overwritten.

Parent: ML02 and its tangent gate stay as they are, and its primary, tangent minus odd, is not
answered here. ML02 plans cells that it may never have fitted, so a cell is ADOPTED only if a
sealed receipt names it and stage lock verified its archive. Every other cell is REFITTED on fresh
PRETRAIN and PRE_DEV rows, at the cost of a full new cell. Adoption records the ML02 status and
never requires it, and no stage reads a Jacobian or the other world.

Receipts: a JSON object sealed offline by its SHA-256, with schema, status, parent_schema,
parent_lock_sha256 and cells. A cell is what receipt_of gives for its ML02 record: world, draw,
init, record_sha256, center_sha256 and states, the file digest of each arm. Stage lock checks the
archive of every receipt and stores the same bytes beside LOCK.json.

Center: one FIT1024 input center per world, named in the lock. It is that of ML02 if the tier has
an adopted cell in the world, else the fresh one. A draw with both origins has two PRETRAIN
samples, so its cells share no PCA and their difference does not isolate the initialization.

Checks: recipe, PRETRAIN, PRE_DEV, initial encoder, file, state, normalizer, readout and center
digests, and the pairing digest against a replay of every derangement. ML02 logged no mask digest,
so the mask digest here is a replay from the seed and world and not a log of the fit.

Admission: a cell needs four complete verified fits and no constant NORM column in any arm. A
refused, incomplete or collapsed cell stays in the attempts. Draw 0 at initialization 0 is
required. This is settled before a CAL row is drawn.

Cuts, clock, losses and intervals are those of ML02. CAL is CAL_A, and CAL_B repeats the cut of the
first cell on the same HOLD and ALT paths as a sensitivity.

Reading: every row is one world, draw, initialization and CAL draw, and nothing is pooled. A
derangement changes the whole learning problem, the teacher dynamics included, so no contrast
isolates semantic information. No loss ordering is stated unless the paired HOLD risks are
equivalent within one point in both conditions.
"""
import argparse
import hashlib
import json
import time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_frontier as fr
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01 as ml01
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_monitor as monitor
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, ONSET, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, array_sha256)
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK = "DEC29_ML01P_V2", "ML01-P"
BAND = range(18600000, 18700000)
HISTORICAL = (
    ml02.BAND, ml02.F28_L14_REGION, l04.BAND, *l07.BANDS.values(), fr.BAND, tp.BAND)
CAL_B, PROBE, FIRST = ml02.CAL_B, ml02.PROBE, ml02.FIRST
VERIFIED, FIT_INCOMPLETE, REFUSED = "VERIFIED", "FIT_INCOMPLETE", "REFUSED"
COLLAPSED, ADOPTED, REFITTED = "COLLAPSED_NORM_COLUMN", "ADOPTED_FROM_ML02", "REFITTED"
RECEIPTS, RECEIPT_SCHEMA = "PARENT_RECEIPTS.json", "DEC29_ML01P_PARENT_RECEIPTS_V1"
SEALED = "SEALED_ELIGIBLE"
RECEIPT_FIELDS = ("world", "draw", "init", "record_sha256", "center_sha256", "states")
ARMS = {
    "ODD_JEPA8": tp.Arm(JEPA, tp.ODD, 8),
    "ODD_ROW_DERANGED_JEPA8": tp.Arm(ml01.ROW_DERANGED_JEPA, tp.ODD, 8),
    "ODD_RECONSTRUCTION8": tp.Arm(RECONSTRUCTION, tp.ODD, 8),
    "ODD_FROZEN_RANDOM8": tp.Arm(FROZEN_RANDOM, tp.ODD, 8),
    "RAW_PCA8": tp.Arm(tp.PCA, tp.RAW, 8), "RAW_PCA4": tp.Arm(tp.PCA, tp.RAW, 4)}
PRIMARY_PAIR = ("ODD_JEPA8", "ODD_ROW_DERANGED_JEPA8")
KEY_SECONDARY_PAIR = ("ODD_JEPA8", "ODD_RECONSTRUCTION8")
PAIRS = {
    PRIMARY_PAIR: "INTACT_MINUS_DERANGED_TRAINING",
    KEY_SECONDARY_PAIR: "JEPA_MINUS_RECONSTRUCTION",
    ("ODD_JEPA8", "ODD_FROZEN_RANDOM8"): "JEPA_MINUS_INITIAL_WEIGHTS",
    ("ODD_JEPA8", "RAW_PCA8"): "ODD_JEPA_MINUS_PCA",
    ("RAW_PCA4", "RAW_PCA8"): "DIMENSION_UNMATCHED_PCA"}
LADDER = (
    ("TWO_DRAWS_TWO_SEEDS", "AIM"), ("ONE_DRAW_TWO_SEEDS", "AIM"), ("ONE_DRAW_ONE_SEED", "AIM"),
    ("ONE_DRAW_ONE_SEED", "PILOT"))
HEADROOM = 1.25
PARTS = ("prealarm", "useful", "late", "miss", "invalid")
PLACE = ("draw", "init_id", "cal", "left", "right")
RISK = ("status", "p_left", "p_right", "risk_difference", "tango90", "tango95", "reading",
        "sparse_discordance")
EQUIVALENT = "EQUIVALENT_WITHIN_ONE_POINT"
DETECTOR = tp.ROOT / "jepadrift" / "monitors" / "bridge_scores.py"


class Parent(NamedTuple):
    """One ML02 design and lock with the sealed receipts of the cells that its run archived."""
    spec: ml02.Spec
    lock_sha256: str
    receipts_sha256: str
    receipts: dict
    data: bytes


class Study(NamedTuple):
    """One run: its design, and the ML02 parent whose archived cells it adopts."""
    spec: ml02.Spec
    parent: Optional[Parent] = None

    @property
    def adopted(self):
        """Cells of this tier with a sealed receipt; the parent plan alone adopts nothing."""
        receipts = self.parent.receipts if self.parent else {}
        return tuple(cell for cell in self.spec.cells if cell in receipts)

    def origin(self, cell):
        """Declared origin of the fits of one cell."""
        return ADOPTED if cell in self.adopted else REFITTED

    def training(self, cell):
        """Design whose PRETRAIN and PRE_DEV rows the fits of one cell use."""
        return self.parent.spec if cell in self.adopted else self.spec

    def centering(self, world):
        """Design whose CENTER_FIT rows give the one input center of a world."""
        held = any(cell.world == world for cell in self.adopted)
        return self.parent.spec if held else self.spec

    def split(self, world):
        """Draws of a world with adopted and refitted cells, so with two PRETRAIN samples."""
        origins = {(cell.draw, self.origin(cell)) for cell in self.spec.cells
                   if cell.world == world}
        return tuple(draw for draw in range(self.spec.n_draws)
                     if {(draw, ADOPTED), (draw, REFITTED)} <= origins)


class Verified(NamedTuple):
    """Views and digests of one cell that passed every check."""
    views: dict
    fits: dict
    training: dict


class Job(NamedTuple):
    """One world before CAL; fits has the admitted owners, split the draws without a shared PCA."""
    chunk: int
    plan: ic.Plan
    center: np.ndarray
    views: dict
    fits: dict
    split: tuple = ()


def _counts(n_norm, n_cal, n_hold, n_alt):
    return {NORM: n_norm, CAL: n_cal, CAL_B: n_cal, HOLD: n_hold, ALT: n_alt,
            ic.CENTER_FIT: 1, PROBE: 2}


def spec_for(tier, counts_name):
    """Main design in both worlds, with the ML02 recipe and chunk on fresh streams."""
    return ml02.spec_for(tier, counts_name)._replace(
        firsts={151: BAND.start, 152: BAND.start + 25000},
        counts=_counts(32, *ml02.COUNTS[counts_name]))


SMOKE = ml02.SMOKE._replace(
    firsts={l07.SMOKE_WORLD: BAND.start + 50000}, counts=_counts(4, 20, 4, 4))
CANARY = ml02.CANARY._replace(
    firsts={l07.SMOKE_WORLD: BAND.start + 75000}, counts=_counts(32, 64, 32, 32))


def check_streams(spec):
    """Raise if two roles share a replicate, or one is in a historical band or outside BAND."""
    used = ml02.replicates(spec)
    l12._match("number of distinct replicates", len(set(used)), len(used))
    old = [base for band in HISTORICAL for base in used if base in band]
    l12._match("replicates in a historical band", old, [])
    l12._match("replicates outside the ML01-P band", [b for b in used if b not in BAND], [])


def _exact(name, body, fields):
    """Raise unless a JSON value is an object with exactly these fields."""
    found = sorted(body) if isinstance(body, dict) else type(body).__name__
    l12._match(f"{name} fields", found, sorted(fields))


def receipt_of(data):
    """Receipt of one cell from the bytes of its ML02 record."""
    record = json.loads(data)
    return {**record["cell"], "record_sha256": e0._sha256(data),
            "center_sha256": record.get("center_sha256"),
            "states": {arm: fit.get("file_sha256")
                       for arm, fit in (record.get("fits") or {}).items()}}


def make_parent(spec, lock_sha256, data, digest):
    """Parent from the bytes of a sealed receipt file with this digest, design and lock."""
    l12._match("parent receipts sha256", e0._sha256(data), digest)
    body, receipts = json.loads(data), {}
    expected = {"schema": RECEIPT_SCHEMA, "status": SEALED, "parent_schema": ml02.SCHEMA,
                "parent_lock_sha256": lock_sha256}
    _exact("parent receipts", body, (*expected, "cells"))
    for name, value in expected.items():
        l12._match(f"parent receipts {name}", body[name], value)
    for row in body["cells"]:
        _exact("parent receipt", row, RECEIPT_FIELDS)
        _exact("parent receipt states", row["states"], ml01.ARMS)
        cell = ml02.Cell(row["world"], row["draw"], row["init"])
        l12._match(f"{cell.name} planned by ML02 and sealed before",
                   (cell in spec.cells, cell in receipts), (True, False))
        receipts[cell] = row
    l12._match("parent receipts without a cell", not receipts, False)
    return Parent(spec, lock_sha256, digest, receipts, data)


def cell_sources(study):
    """Origin, training replicates, cost basis and receipt of every cell of the tier."""
    rows = []
    for cell in study.spec.cells:
        adopted, first = cell in study.adopted, study.training(cell).firsts[cell.world]
        rows.append({
            "cell": cell.name, "origin": study.origin(cell),
            "training_design": ml02.WORK if adopted else WORK,
            "pretrain_replicate": first + ml02.OFFSETS[PRETRAIN] + cell.draw,
            "pre_dev_replicate": first + ml02.OFFSETS[PRE_DEV] + cell.draw,
            "cost_basis": cost_basis(study, cell),
            "receipt": study.parent.receipts[cell] if adopted else None})
    return rows


def center_sources(study):
    """Design and CENTER_FIT replicate of the one input center of every world."""
    found = {}
    for world in study.spec.firsts:
        source = study.centering(world)
        found[str(world)] = {
            "design": WORK if source is study.spec else ml02.WORK, "center": tp.CENTER,
            "replicate": source.firsts[world] + ml02.OFFSETS[ic.CENTER_FIT]}
    return found


def adopted_streams(study):
    """ML02 streams that the adopted cells and their world centers read, and no other."""
    used = {(cell.world, role) for cell in study.adopted
            for role in (f"{PRETRAIN}-D{cell.draw}", f"{PRE_DEV}-D{cell.draw}", ic.CENTER_FIT)}
    return [row for row in (ml02.streams(study.parent.spec) if used else ())
            if (row["world_id"], row["role"]) in used]


def sources():
    """SHA-256 of every ML02 source, of this module and of the I05 detector if it is here."""
    own = Path(__file__)
    found = {**ml02.sources(), own.name: e0._sha256(own.read_bytes())}
    found[DETECTOR.name] = e0._sha256(DETECTOR.read_bytes()) if DETECTOR.is_file() else None
    return found


def design(study):
    """Every choice fixed before a row is drawn, as JSON types."""
    spec, parent = study.spec, study.parent
    check_streams(spec)
    if parent:
        l12._match("parent recipe, architecture and scope",
                   (parent.spec.recipe, parent.spec.architecture, parent.spec.final),
                   (spec.recipe, spec.architecture, spec.final))
    return json.loads(json.dumps({
        "schema": SCHEMA, "work_item": WORK, "tier": spec.tier, "counts_name": spec.counts_name,
        "scope": "TWO_SEPARATE_WORLD_BLOCKS" if spec.final else "EXCLUDED_NOT_EVIDENCE",
        "cells": [cell._asdict() for cell in spec.cells],
        "confounding": ml02.TIERS[spec.tier][2] if spec.final else "NOT_EVIDENCE",
        "cell_sources": cell_sources(study), "world_centers": center_sources(study),
        "split_draws": {str(world): study.split(world) for world in spec.firsts},
        "split_draw_reading": "TRAINING_ROWS_AND_INITIALIZATION_CHANGE_TOGETHER",
        "parent": parent and {
            "schema": ml02.SCHEMA, "tier": parent.spec.tier,
            "counts_name": parent.spec.counts_name, "lock_sha256": parent.lock_sha256,
            "receipts_sha256": parent.receipts_sha256,
            "planned": [cell.name for cell in parent.spec.cells],
            "receipted": [cell.name for cell in parent.receipts]},
        "adopted_training_streams": adopted_streams(study),
        "original_primary": {"work_item": ml02.WORK, "pair": ml02.PRIMARY_PAIR,
                             "disposition": "KEPT_AS_PUBLISHED_AND_NOT_ANSWERED_HERE"},
        "train_seed": ml02.TRAIN_SEED, "streams": ml02.streams(spec), "chunk": spec.chunk,
        "band": [BAND.start, BAND.stop], "recipe": asdict(spec.recipe),
        "architecture": spec.architecture,
        "teacher_columns": {**ml01.teacher_overlap(spec.recipe.mask),
                            "visible_context_read_by_teacher": True},
        "training_contrast": "WHOLE_INTERVENTION_WITH_TEACHER_DYNAMICS_NOT_SEMANTICS_ALONE",
        "precision": "ONE_STATE_DTYPE_FOR_ALL_NEURAL_ARMS_AND_FLOAT64_CODES",
        "arms": {name: arm._asdict() for name, arm in ARMS.items()},
        "pairs": [[*pair, question] for pair, question in PAIRS.items()],
        "primary": {"pair": PRIMARY_PAIR, "condition": PRIVATE_SCALE_X2, "loss": "L125",
                    "cal": CAL, "companions": [CLEAN, "L64"], "delta": "LEFT_MINUS_RIGHT",
                    "key_secondary": KEY_SECONDARY_PAIR},
        "clock": {"ticks": TICKS, "first_score_tick": monitor.FIRST_TICK,
                  "first_changed_tick": tp.CASE.first, "last_changed_tick": tp.CASE.last,
                  "sign": 1},
        "detector": tp.PAGE, "alpha": ml02.ALPHA, "margin": ml02.MARGIN, "pooling": "NONE",
        "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "cal_draws": {"CAL_A": CAL, "CAL_B": "FIRST_CELL_SENSITIVITY_ON_THE_SAME_HOLD_AND_ALT"},
        "norm": "OWN_CODES_ON_FRESH_NORM_ODD_LOCATION_ZERO", "ladder": LADDER,
        "headroom": HEADROOM, "selection_by_outcome": "NONE",
        "evidence_freeze": ml02.EVIDENCE_FREEZE, "science_stop": ml02.SCIENCE_STOP,
        "versions": l07.versions(), "sources": sources()}))


def open_run(study, run_dir, private_dir, **extra):
    """Create both directories and write LOCK.json; returns its SHA-256."""
    body = {**design(study), **extra}
    run_dir.mkdir()
    private_dir.mkdir(mode=0o700)
    (private_dir / ".gitignore").write_text("*\n")
    if study.parent:
        with open(run_dir / RECEIPTS, "xb") as file:
            file.write(study.parent.data)
    return ml02.write_json(run_dir / ml02.LOCK, body)


def read_parent(run_dir, digest):
    """(Spec, lock) of an ML02 run, if its lock has this digest and this code gives it again."""
    data = l12._regular(run_dir, ml02.LOCK).read_bytes()
    l12._match("parent lock sha256", e0._sha256(data), digest)
    lock, toys = json.loads(data), {spec.tier: spec for spec in (ml02.SMOKE, ml02.CANARY)}
    spec = toys.get(lock["tier"]) or ml02.spec_for(lock["tier"], lock["counts_name"])
    for name, value in ml02.design(spec).items():
        l12._match(f"parent lock {name}", lock.get(name), value)
    return spec, lock


def read_lock(run_dir, digest):
    """(Study, lock) of a main design, if the file has this digest and this code gives it again."""
    data = (run_dir / ml02.LOCK).read_bytes()
    l12._match("lock sha256", e0._sha256(data), digest)
    lock = json.loads(data)
    study, source = Study(spec_for(lock["tier"], lock["counts_name"])), lock["parent"]
    if source:
        sealed = l12._regular(run_dir, RECEIPTS).read_bytes()
        spec = ml02.spec_for(source["tier"], source["counts_name"])
        study = study._replace(parent=make_parent(
            spec, source["lock_sha256"], sealed, source["receipts_sha256"]))
    for name, value in design(study).items():
        l12._match(f"lock {name}", lock.get(name), value)
    return study, lock


def replay_training(recipe, world_id):
    """Digests of the batches, masks and pairings of a complete fit, replayed from their seeds."""
    schedule, rows = hashlib.sha256(), np.arange(recipe.batch_size)
    pairing = {arm: hashlib.sha256() for arm in ml01.PAIRED}
    draws, fixed = j1._stream(ml01._PAIRING_KEY, ml02.TRAIN_SEED, world_id), 0
    for batch, mask in j1.training_batches(recipe, ml02.TRAIN_SEED, world_id):
        for part in (batch, mask.context, mask.target):
            schedule.update(np.asarray(part).astype("<i8").tobytes())
        order = ml01.derangement(recipe.batch_size, draws)
        fixed += int((order == rows).sum())
        for arm, used in ((JEPA, rows), (ml01.ROW_DERANGED_JEPA, order)):
            pairing[arm].update(used.astype("<i8").tobytes())
    l12._match("fixed points of the derangements", fixed, 0)
    return {"schedule_and_masks_replayed": schedule.hexdigest(), "fixed_points": fixed,
            "pairing": {arm: digest.hexdigest() for arm, digest in pairing.items()}}


def verify_cell(training, cell, fits, folder, device):
    """Verified of the four states of one cell; any mismatch raises ValueError.

    training is the design that drew the rows. No derivative or status of one is read.
    """
    recipe, rows = training.recipe, ml02.train_rows(training, cell)
    l12._match(f"{cell.name} fitted arms", sorted(fits), sorted(ml01.ARMS))
    ml01._check_bases(rows[PRETRAIN], rows[PRE_DEV])
    replay, pretrain = replay_training(recipe, cell.world), array_sha256(rows[PRETRAIN])
    generator = a0.initial_generator(ml02.TRAIN_SEED, cell.world, cell.init)
    initial = a0.state_sha256(a0._random_encoder(generator, training.architecture).state_dict())
    shared = {"pretrain": pretrain, "fitted_pretrain": pretrain,
              "pre_dev": array_sha256(rows[PRE_DEV]), "initial_encoder": initial}
    refit = j1.fit_normalizer(rows[PRETRAIN], PRETRAIN)
    moments = l12.pair_sha256(refit.mean, refit.scale)
    views, verified, dtypes = {}, {}, set()
    for arm in ml01.ARMS:
        name, fit, path = f"{cell.name} {arm}", fits[arm], l12._regular(folder, f"{arm}.pt")
        l12._match(f"{name} file", e0._sha256(path.read_bytes()), fit.get("file_sha256"))
        checkpoint, frozen = j1.load_checkpoint(path), arm == FROZEN_RANDOM
        epochs, updates = (0, 0) if frozen else (recipe.epochs, recipe.updates)
        l12._match(f"{name} fit", (fit.get("status"), fit.get("updates")), (COMPLETE, updates))
        l12._match(f"{name} budget and architecture",
                   (checkpoint.epoch, checkpoint.update, checkpoint.architecture),
                   (epochs, updates, training.architecture))
        digests = {**shared, "checkpoint": a0.state_sha256(checkpoint.state)}
        if arm in ml01.PAIRED:
            digests["pairing"] = replay["pairing"][arm]
        l12._match(f"{name} digests", fit.get("digests"), digests)
        if frozen:
            l12._match(f"{name} state", digests["checkpoint"], initial)
        normalizer = checkpoint.normalizer
        l12._match(f"{name} normalizer",
                   l12.pair_sha256(normalizer.mean, normalizer.scale), moments)
        dtypes.update(str(part.dtype) for part in checkpoint.state.values()
                      if part.is_floating_point())
        views[arm] = ml02.token_view(arm, path, rows[PRETRAIN], initial, device)[0]
        readout = views[arm].fields["readout_sha256"]
        l12._match(f"{name} readout", fit.get("readout_sha256", readout), readout)
        verified[arm] = {**fit, "readout_sha256": readout, "normalizer_sha256": moments}
    l12._match("number of state precisions", len(dtypes), 1)
    return Verified(views, verified, {**replay, "state_dtype": dtypes.pop()})


def read_archive(parent, cell, run_dir, private_dir):
    """(ML02 record, {arm: state bytes}) of one receipted cell; any difference from it raises."""
    data = l12._regular(run_dir, f"{cell.name}.json").read_bytes()
    source = json.loads(data)
    found = [source.get(name) for name in ("schema", "lock_sha256", "cell")]
    l12._match("parent record", found, [ml02.SCHEMA, parent.lock_sha256, cell._asdict()])
    fits = source.get("fits") or {}
    l12._match(f"{cell.name} fitted arms", sorted(fits), sorted(ml01.ARMS))
    l12._match(f"{cell.name} incomplete fits",
               [arm for arm, fit in fits.items() if fit.get("status") != COMPLETE], [])
    logged = [bool(fit.get("readout_sha256")) for fit in fits.values()]
    l12._match("logged center and readouts", (bool(source.get("center_sha256")), all(logged)),
               (True, True))
    l12._match(f"{cell.name} receipt", receipt_of(data), parent.receipts.get(cell))
    states = {}
    for arm, digest in parent.receipts[cell]["states"].items():
        states[arm] = l12._regular(private_dir / cell.name, f"{arm}.pt").read_bytes()
        l12._match(f"{cell.name} {arm} file", e0._sha256(states[arm]), digest)
    return source, states


def check_archive(parent, run_dir, private_dir, device):
    """{cell name: verified digests} of every receipted cell in the ML02 directories themselves."""
    checks = {}
    for cell in parent.receipts:
        source = read_archive(parent, cell, run_dir, private_dir)[0]
        found = verify_cell(
            parent.spec, cell, source["fits"], private_dir / cell.name, device)
        center = array_sha256(ml02.center_of(parent.spec, cell.world))
        l12._match(f"{cell.name} center", source["center_sha256"], center)
        checks[cell.name] = {
            "status": VERIFIED, "parent_status": source.get("status"), "center_sha256": center,
            "training": found.training}
    return checks


@contextmanager
def _recorded(study, cell, origin, lock_sha256, device, run_dir, private_dir):
    """New record and private folder of one cell; the record is written also after an error."""
    l12._match("cell of the tier", cell in study.spec.cells, True)
    l12._match(f"{cell.name} origin", study.origin(cell), origin)
    output, folder, started = (
        run_dir / f"{cell.name}.json", private_dir / cell.name, time.perf_counter())
    e0._check_new(output)
    folder.mkdir(mode=0o700)
    record = {
        "schema": SCHEMA, "lock_sha256": lock_sha256, "cell": cell._asdict(), "origin": origin,
        "status": FIT_INCOMPLETE, "reason": None, "parent": None, "fits": {}, "training": None,
        "center_sha256": None}
    try:
        yield record, folder
    except Exception as error:
        reason = str(error) if isinstance(error, ValueError) else type(error).__name__
        record.update(status=REFUSED, reason=reason)
        raise
    finally:
        record["usage"] = l07.measure_usage(started, str(device))
        ml02.write_json(output, record)


def _verify(study, cell, record, folder, device):
    """Run every check of one complete cell and mark its record VERIFIED."""
    training = study.training(cell)
    found = verify_cell(training, cell, record["fits"], folder, device)
    center = array_sha256(ml02.center_of(study.centering(cell.world), cell.world))
    l12._match(f"{cell.name} center", record["center_sha256"] or center, center)
    record.update(status=VERIFIED, fits=found.fits, training=found.training,
                  center_sha256=center)


def fit_cell(study, cell, lock_sha256, *, device, run_dir, private_dir):
    """Fit the four ML01 arms of one REFITTED cell once; returns its record."""
    with _recorded(study, cell, REFITTED, lock_sha256, device, run_dir, private_dir) as (
            record, folder):
        rows, fits = ml02.train_rows(study.spec, cell), record["fits"]
        for arm in ml01.ARMS:
            found = ml01.fit_matched(
                arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
                seed=ml02.TRAIN_SEED, world_id=cell.world, recipe=study.spec.recipe,
                architecture=study.spec.architecture, device=device, init_id=cell.init)
            fits[arm] = {"status": found.fit.status, "updates": found.fit.updates,
                         "wall_seconds": found.fit.wall_seconds, "digests": found.digests,
                         "operations": found.operations}
            if found.fit.checkpoint is not None:
                path = folder / f"{arm}.pt"
                j1.save_checkpoint(found.fit.checkpoint, path)
                fits[arm]["file_sha256"] = e0._sha256(path.read_bytes())
            print(f"{cell.name} {arm} fit={found.fit.status}", flush=True)
        if all(fit["status"] == COMPLETE for fit in fits.values()):
            _verify(study, cell, record, folder, device)
    return record


def adopt_cell(study, cell, lock_sha256, *, device, run_dir, private_dir, parent_run,
               parent_private):
    """Copy and verify the four states of one ML02 cell, whatever its derivative status is."""
    with _recorded(study, cell, ADOPTED, lock_sha256, device, run_dir, private_dir) as (
            record, folder):
        parent = study.parent
        record["parent"] = {
            "lock_sha256": parent.lock_sha256, "receipts_sha256": parent.receipts_sha256}
        l12._match("parent design", read_parent(parent_run, parent.lock_sha256)[0], parent.spec)
        source, states = read_archive(parent, cell, parent_run, parent_private)
        record["parent"].update(
            record_sha256=parent.receipts[cell]["record_sha256"], status=source.get("status"),
            tangent_status=(source.get("tangent") or {}).get("status"))
        record.update(fits=source["fits"], center_sha256=source["center_sha256"])
        for arm, state in states.items():
            with open(folder / f"{arm}.pt", "xb") as file:
                file.write(state)
        _verify(study, cell, record, folder, device)
    return record


def is_bound(study, cell, record):
    """Whether an adopted record is that of its sealed receipt and a refitted one has no parent."""
    if cell not in study.adopted:
        return record["parent"] is None
    source = record["parent"] or {}
    found = {**cell._asdict(), "record_sha256": source.get("record_sha256"),
             "center_sha256": record["center_sha256"],
             "states": {arm: fit.get("file_sha256") for arm, fit in record["fits"].items()}}
    return (source.get("receipts_sha256") == study.parent.receipts_sha256
            and found == study.parent.receipts[cell])


def check_fits(study, world, lock_sha256, run_dir, private_dir):
    """{cell: record} of every attempt of one world; raises and names every unusable control.

    Only this world is read. A refused or incomplete cell after the first one is kept as an
    attempt, while an absent record or a changed state stops the world.
    """
    records, problems = {}, []
    if study.parent:
        path = run_dir / RECEIPTS
        if (path.is_symlink() or not path.is_file()
                or e0._sha256(path.read_bytes()) != study.parent.receipts_sha256):
            problems.append(RECEIPTS)
    for cell in (cell for cell in study.spec.cells if cell.world == world):
        path = run_dir / f"{cell.name}.json"
        if not path.is_file():
            problems.append(f"{cell.name} absent")
            continue
        record = records[cell] = json.loads(path.read_text())
        found = [record.get(name) for name in ("schema", "lock_sha256", "cell", "origin")]
        if found != [SCHEMA, lock_sha256, cell._asdict(), study.origin(cell)]:
            problems.append(f"{cell.name} identity")
        elif record["status"] != VERIFIED:
            if (cell.draw, cell.init) == FIRST:
                problems.append(f"{cell.name} status={record['status']}")
        else:
            if not is_bound(study, cell, record):
                problems.append(f"{cell.name} receipt")
            for arm in ml01.ARMS:
                path = private_dir / cell.name / f"{arm}.pt"
                digest = record["fits"].get(arm, {}).get("file_sha256")
                if (path.is_symlink() or not path.is_file()
                        or e0._sha256(path.read_bytes()) != digest):
                    problems.append(f"{cell.name} {arm}.pt")
    if problems:
        raise ValueError(f"W{world} is gated, missing controls: {', '.join(problems)}")
    return records


def owner_of(draw, init, arm, split=()):
    """Owner of one arm of a cell; the cells of a draw share the PCA arms unless it is split."""
    shared = ARMS[arm].view == tp.PCA and draw not in split
    return ml02.Owner(draw, None if shared else init, arm)


def owners_of(places, split=()):
    """Distinct owners of some (draw, initialization) places, in order."""
    return tuple(dict.fromkeys(owner_of(*place, arm, split) for place in places for arm in ARMS))


def load_views(study, world, records, *, device, private_dir):
    """(center, {(draw, init, view): FrozenView}) of the verified cells, checked again in full."""
    center, views = ml02.center_of(study.centering(world), world), {}
    for cell, record in records.items():
        if record["status"] != VERIFIED:
            continue
        l12._match(f"{cell.name} center", array_sha256(center), record["center_sha256"])
        training = study.training(cell)
        found = verify_cell(training, cell, record["fits"], private_dir / cell.name, device)
        l12._match(f"{cell.name} verified fits", (found.fits, found.training),
                   (record["fits"], record["training"]))
        views.update({(cell.draw, cell.init, arm): view for arm, view in found.views.items()})
        init = cell.init if cell.draw in study.split(world) else None
        if (cell.draw, init, tp.PCA) not in views:
            family = l12.linear_family(ml02.train_rows(training, cell)[PRETRAIN])
            views[cell.draw, init, tp.PCA] = tg.freeze([family], (risk.VIEWS[-1],), {})[tp.PCA]
    return center, views


def encode(job, rows, owners):
    """({owner: (base, tick, width) codes}, {owner: largest code of its view}) of raw paths."""
    keys = {owner: (owner.draw, owner.init, ARMS[owner.arm].view) for owner in owners}
    views = {key: job.views[key] for key in keys.values()}
    stored, codes = ic.encode(views, rows, {tp.CENTER: job.center}), {}
    for owner, key in keys.items():
        _, kind, width = ARMS[owner.arm]
        found = stored[key][:, 0] if kind == tp.RAW else ic.odd(stored[key], 1)
        codes[owner] = found[..., :width]
    return codes, {owner: np.abs(stored[key]).max(axis=(0, 1, 2)) for owner, key in keys.items()}


def fit_norm(job, owners):
    """({owner: b02.Fit}, rows) on the common NORM paths; a collapsed arm is kept and labeled."""
    codes, sizes = encode(
        job, tp.draw(job.plan, NORM, CLEAN, ml02.bases_of(job.plan, NORM)), owners)
    fits, rows = {}, []
    for owner, found in codes.items():
        width = ARMS[owner.arm].width
        if ARMS[owner.arm].kind == tp.RAW:
            fit = b02.fit_geometry(found.reshape(-1, width), role=NORM)
        else:
            fit = tg.fit_zero(found, sizes[owner])
        usable = fit.status == COMPLETE and bool(fit.reference.active.all())
        rank, effective = j1.embedding_rank(found.reshape(-1, width))
        rows.append({
            "owner": owner.name, "status": COMPLETE if usable else COLLAPSED, "width": width,
            "n_active": int(fit.reference.active.sum()), "rank": rank,
            "effective_rank": effective,
            "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL) if usable else None})
        fits[owner] = fit
    return fits, rows


def prepare(study, world, records, *, device, private_dir):
    """(Job of the admitted cells, NORM rows, attempts) of one world; it draws NORM alone."""
    center, views = load_views(study, world, records, device=device, private_dir=private_dir)
    job = Job(study.spec.chunk, ml02.plan_for(study.spec, world), center, views, {},
              study.split(world))
    places = {cell: (cell.draw, cell.init) for cell in records}
    verified = [places[cell] for cell in records if records[cell]["status"] == VERIFIED]
    fits, norm = fit_norm(job, owners_of(verified, job.split))
    dead, attempts = {row["owner"] for row in norm if row["status"] == COLLAPSED}, []
    for cell, place in places.items():
        owners, status = owners_of([place], job.split), records[cell]["status"]
        collapsed = [owner.name for owner in owners if owner.name in dead and status == VERIFIED]
        admitted = status == VERIFIED and not collapsed
        if admitted:
            job.fits.update({owner: fits[owner] for owner in owners})
        attempts.append({
            **cell._asdict(), "origin": study.origin(cell), "admitted": admitted,
            "status": COLLAPSED if collapsed else status, "collapsed": collapsed,
            "reason": records[cell]["reason"], "parent": records[cell]["parent"]})
    return job, norm, attempts


def check_causal(job):
    """Raise if a changed future alters an earlier score of any arm."""
    rows = tp.draw(job.plan, PROBE, CLEAN, ml02.bases_of(job.plan, PROBE))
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
        marks = [time.perf_counter()]
        rows = tp.draw(job.plan, role, condition, bases, case)
        marks.append(time.perf_counter())
        codes = encode(job, rows, owners)[0]
        marks.append(time.perf_counter())
        for owner in owners:
            scores = tp.score(owner.arm, job.fits[owner], codes[owner])
            clean = found.get((owner, CLEAN), scores)
            if not np.array_equal(scores[:, :ONSET], clean[:, :ONSET], equal_nan=True):
                raise ValueError(f"{role} {owner.name} scores differ before the first change")
            found[owner, condition] = scores
        marks.append(time.perf_counter())
        for name, seconds in zip(("draw", "encode", "score"), np.diff(marks).tolist()):
            clock[name] = clock.get(name, 0.0) + seconds
    return found


def stream(job, role, owners, read, case=tp.CASE):
    """{(owner, condition): read(owner, scores) of every base} of one role, chunk by chunk."""
    bases, parts = ml02.bases_of(job.plan, role), {}
    for start in range(0, len(bases), job.chunk):
        found = score_chunk(job, role, bases[start:start + job.chunk], owners, case)
        for place, scores in found.items():
            parts.setdefault(place, []).append(read(place[0], scores))
    return {place: np.concatenate(part) for place, part in parts.items()}


def calibrate(job):
    """(maxima, cuts) by (owner, CAL draw); CAL_B covers the first cell only."""
    maxima, cuts = {}, {}
    for role, owners in ((CAL, tuple(job.fits)), (CAL_B, owners_of([FIRST], job.split))):
        for (owner, condition), values in stream(job, role, owners, ml02.path_maxima).items():
            maxima[owner, role, condition] = values
        for owner in owners:
            cuts[owner, role] = ml02.rank_cut(job.plan, role, maxima, owner)
    return maxima, cuts


def scan(job, role, cuts, case=tp.CASE):
    """{(owner, CAL draw, condition): (n,) first alarms} of one role, each path scored once."""
    found = stream(job, role, tuple(job.fits), partial(ml02.path_hits, cuts), case)
    return {(owner, cal, condition): hits[:, column]
            for (owner, condition), hits in found.items()
            for column, cal in enumerate(cal for cal in (CAL, CAL_B) if (owner, cal) in cuts)}


def check_twin(alt, twin):
    """Raise unless every arm has the same alarms before the change in an episode and its twin."""
    for (owner, cal, condition), hits in alt.items():
        early = [np.where((part > 0) & (part < tp.CASE.first), part, monitor.NO_ALARM)
                 for part in (hits, twin[owner, cal, condition])]
        if not np.array_equal(*early):
            raise ValueError(f"{owner.name} {cal} {condition} differs from its twin before onset")


def reading_role(pair, condition, cal):
    """Role of one contrast row, fixed before any row is drawn."""
    if cal == CAL_B:
        return "CAL_SENSITIVITY"
    if pair == PRIMARY_PAIR:
        return "PRIMARY" if condition == PRIVATE_SCALE_X2 else "COMPANION"
    return "KEY_SECONDARY" if pair == KEY_SECONDARY_PAIR else "SECONDARY"


def contrast_rows(places, read, hits, split=()):
    """read(left, right) of every admitted cell, CAL draw, condition and pair; none is filtered."""
    rows = []
    for place in places:
        cals = (CAL, CAL_B) if place == FIRST else (CAL,)
        for cal, condition, pair in product(cals, b01.STRATA, PAIRS):
            sides = (hits[owner_of(*place, arm, split), cal, condition] for arm in pair)
            rows.append({"draw": place[0], "init_id": place[1], "cal": cal, "condition": condition,
                         "left": pair[0], "right": pair[1], "question": PAIRS[pair],
                         "reading_role": reading_role(pair, condition, cal), **read(*sides)})
    return rows


def arm_outcome(hits, twin):
    """ml02.outcome of one arm, if its first-alarm partition holds every base exactly once."""
    fields = ml02.outcome(hits, twin)
    l12._match("partitioned bases", sum(fields[f"n_{part}"] for part in PARTS), len(hits))
    return fields


def alt_contrast(left, right):
    """ml02.alt_contrast with the net useful count and the timing where both arms are useful."""
    found = ml02.alt_contrast(left, right)
    if found["status"] == COMPLETE:
        both = ml02.partition(left)["useful"] & ml02.partition(right)["useful"]
        found.update(
            net_useful=found["useful"]["left_only"] - found["useful"]["right_only"],
            both_useful_timing=float((left - right)[both].mean()) if both.any() else None)
    return found


def statement(counts_name, risks, row):
    """Allowed wording on L125 of one row; no ordering without risk equivalence in both strata."""
    if any(found["status"] != COMPLETE for found in (*risks.values(), row)):
        return ml02.WITHHELD
    if counts_name != "AIM":
        return "DESCRIPTIVE_COUNTS_NO_ORDERING"
    if any(found["reading"] != EQUIVALENT for found in risks.values()):
        return "RISK_EQUIVALENCE_NOT_ESTABLISHED_NO_ORDERING"
    low, high = row["L125"]["lo95"], row["L125"]["hi95"]
    if low is None or low <= 0.0 <= high:
        return "LOSS_DIFFERENCE_INCONCLUSIVE"
    return "LEFT_LOWER_L125" if high < 0.0 else "LEFT_HIGHER_L125"


def beside_risk(counts_name, rows, hold):
    """ALT contrasts with the paired HOLD risks of both conditions and the allowed wording."""
    risks = {}
    for row in hold:
        place = tuple(row[name] for name in PLACE)
        risks.setdefault(place, {})[row["condition"]] = {name: row.get(name) for name in RISK}
    joined = [(row, risks[tuple(row[name] for name in PLACE)]) for row in rows]
    return [{**row, "hold_risk": found, "statement": statement(counts_name, found, row)}
            for row, found in joined]


def run_world(study, world, lock_sha256, *, device, run_dir, private_dir):
    """NORM, CAL, the frozen cuts, HOLD, then ALT of one world once its own cells pass the gate."""
    marks, spec = [time.perf_counter()], study.spec
    records = check_fits(study, world, lock_sha256, run_dir, private_dir)
    outputs = {stage: run_dir / f"W{world}-{stage}.json" for stage in (NORM, CAL, HOLD, ALT)}
    for path in outputs.values():
        e0._check_new(path)

    def publish(stage, arrays, **body):
        """Save the arrays of one stage, then its record; returns the record digest."""
        marks.append(time.perf_counter())
        path = private_dir / f"W{world}-{stage}.npz"
        private = ml02.save_arrays(path, arrays) if arrays else None
        return ml02.write_json(outputs[stage], {
            "schema": SCHEMA, "stage": stage, "tier": spec.tier, "counts_name": spec.counts_name,
            "scope": "ONE_WORLD_BLOCK" if spec.final else "EXCLUDED_NOT_EVIDENCE",
            "world_id": world, "lock_sha256": lock_sha256, "pooling": "NONE",
            "seconds": marks[-1] - marks[-2], "private_sha256": private,
            "usage": l07.measure_usage(marks[0], str(device)), **body})

    job, norm, attempts = prepare(
        study, world, records, device=device, private_dir=private_dir)
    norm_sha256 = publish(NORM, {}, arms=norm, attempts=attempts,
                          center_sha256=array_sha256(job.center), split_draws=job.split)
    places = tuple((row["draw"], row["init"]) for row in attempts if row["admitted"])
    if FIRST not in places:
        raise ValueError(f"W{world} is blocked, its first cell has a collapsed arm")
    check_causal(job)
    maxima, cuts = calibrate(job)
    rows = [ml02.cut_fields(owner, role, cut) for (owner, role), cut in cuts.items()]
    cal = publish(CAL, maxima, norm_sha256=norm_sha256, cuts=rows)
    data = outputs[CAL].read_bytes()
    l12._match("CAL record sha256", e0._sha256(data), cal)
    l12._match("cuts read back", json.loads(data)["cuts"], rows)
    hits = scan(job, HOLD, cuts)
    arms = [{**ml02._where(place), **ml02.hold_fields(found)} for place, found in hits.items()]
    hold = contrast_rows(places, ml02.hold_contrast, hits, job.split)
    hold_sha256 = publish(HOLD, hits, cal_sha256=cal, arms=arms, contrasts=hold)
    alt, twin = (scan(job, ALT, cuts, case) for case in (tp.CASE, f28.TWIN))
    check_twin(alt, twin)
    arms = [{**ml02._where(place), **arm_outcome(found, twin[place])}
            for place, found in alt.items()]
    rows = contrast_rows(places, alt_contrast, alt, job.split)
    contrasts = beside_risk(spec.counts_name, rows, hold)
    arrays = {**alt, **{(owner, f"{role}_TWIN", condition): found
                        for (owner, role, condition), found in twin.items()}}
    publish(ALT, arrays, cal_sha256=cal, hold_sha256=hold_sha256, arms=arms, attempts=attempts,
            contrasts=contrasts)
    return contrasts


def run_canary(spec, *, device, run_dir, private_dir):
    """Take one refitted cell through every stage, then time one warm chunk; never evidence."""
    study, (cell,) = Study(spec), spec.cells
    places = {"run_dir": run_dir, "private_dir": private_dir}
    digest, started = open_run(study, **places), time.perf_counter()
    record = fit_cell(study, cell, digest, device=device, **places)
    fitted = time.perf_counter()
    run_world(study, cell.world, digest, device=device, **places)
    scored, clock = time.perf_counter(), {}
    job = prepare(study, cell.world, {cell: record}, device=device, private_dir=private_dir)[0]
    check_causal(job)
    setup = time.perf_counter() - scored
    bases, owners = ml02.bases_of(job.plan, CAL), tuple(job.fits)
    score_chunk(job, CAL, bases[:spec.chunk], owners)
    score_chunk(job, CAL, bases[spec.chunk:2 * spec.chunk], owners, clock=clock)
    body = {
        "schema": SCHEMA, "status": "EXCLUDED_COSTS_ONLY", "lock_sha256": digest,
        "device": str(device),
        "device_name": torch.cuda.get_device_name(device) if str(device) != "cpu" else "cpu",
        "torch_threads": torch.get_num_threads(), "fit_seconds": fitted - started,
        "end_to_end_seconds": scored - fitted, "setup_seconds": setup, "chunk_bases": spec.chunk,
        "chunk_seconds": clock, "n_scored_arms": len(owners),
        "usage": l07.measure_usage(started, str(device)), "versions": l07.versions(),
        "sources": sources()}
    ml02.write_json(run_dir / ml02.CANARY_FILE, body)
    return body


def cost_basis(study, cell):
    """Canary field that prices one cell: a receipted archive, else four new matched fits."""
    return "setup_seconds" if cell in study.adopted else "fit_seconds"


def project(canary, study):
    """Derived sequential seconds of a design, linear in the measured cell and chunk."""
    found, spec = ml02.project(canary, study.spec), study.spec
    cells = {cell.name: canary[cost_basis(study, cell)] for cell in spec.cells}
    final = found["final_seconds_per_world"]
    return {"cell_seconds": cells, "final_seconds_per_world": final,
            "total_seconds": sum(cells.values()) + len(spec.firsts) * final}


def choose_study(canary, available, parent=None):
    """(Study, steps): the first step of LADDER that the time allows, each cell at its own cost."""
    chosen, steps = None, []
    for tier, counts_name in LADDER:
        study = Study(spec_for(tier, counts_name), parent)
        projection = project(canary, study)
        fits = HEADROOM * projection["total_seconds"] <= available
        steps.append({"tier": tier, "counts_name": counts_name,
                      "adopted": [cell.name for cell in study.adopted],
                      "projection": projection, "affordable": fits})
        if fits and chosen is None:
            chosen = study
    if chosen is None:
        raise ValueError(f"no step of the ladder fits {available:.0f} seconds: {steps}")
    return chosen, steps


def lock_run(args, now):
    """Freeze the chosen step from a canary of this code and the time left at a POSIX time."""
    data = args.canary.read_bytes()
    canary, parent, checks, spent = json.loads(data), None, {}, 0.0
    expected = {"schema": SCHEMA, "status": "EXCLUDED_COSTS_ONLY", "versions": l07.versions(),
                "sources": sources()}
    for name, value in expected.items():
        l12._match(f"canary {name}", canary.get(name), value)
    if args.parent_run_dir is not None:
        spec, lock = read_parent(args.parent_run_dir, args.parent_lock_sha256)
        l12._match("parent device", lock.get("device"), canary["device"])
        path, started = args.parent_receipts, time.perf_counter()
        parent = make_parent(spec, args.parent_lock_sha256,
                             l12._regular(path.parent, path.name).read_bytes(),
                             args.parent_receipts_sha256)
        checks = check_archive(
            parent, args.parent_run_dir, args.parent_private_dir, canary["device"])
        spent = time.perf_counter() - started
    freeze = datetime.fromisoformat(ml02.EVIDENCE_FREEZE).timestamp() - now
    available = min(args.budget_seconds, freeze - spent)
    study, steps = choose_study(canary, available, parent)
    return open_run(study, args.run_dir, args.private_dir, canary_sha256=e0._sha256(data),
                    device=canary["device"], available_seconds=available, steps=steps,
                    parent_checks=checks, parent_check_seconds=spent)


def _parser():
    """Command line of the six stages."""
    parser = argparse.ArgumentParser(description="ML01-P matched comparison without derivatives")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("smoke", "canary", "lock", "adopt", "fit", "final"):
        options = stages.add_parser(stage)
        options.add_argument("--run-dir", type=Path, required=True, help="directory of records")
        options.add_argument("--private-dir", type=Path, required=True,
                             help="states and arrays, outside the repository")
        if stage in ("smoke", "canary"):
            options.add_argument("--limit-seconds", type=float, default=1800.0)
        if stage in ("canary", "adopt", "fit", "final"):
            options.add_argument("--device", required=True, help="cpu or cuda:0, no fallback")
        if stage in ("lock", "adopt"):
            options.add_argument("--parent-run-dir", type=Path, required=stage == "adopt",
                                 help="records of the ML02 run, read only")
            options.add_argument("--parent-private-dir", type=Path, required=stage == "adopt",
                                 help="states of the ML02 run, read only")
        if stage == "lock":
            options.add_argument("--parent-lock-sha256", help="SHA-256 of the ML02 LOCK.json")
            options.add_argument("--parent-receipts", type=Path, help="sealed receipts, see above")
            options.add_argument("--parent-receipts-sha256", help="recorded SHA-256 of that file")
            options.add_argument("--canary", type=Path, required=True, help="CANARY.json")
            options.add_argument("--budget-seconds", type=float, required=True)
        if stage in ("adopt", "fit", "final"):
            options.add_argument("--lock-sha256", required=True, help="SHA-256 of LOCK.json")
            options.add_argument("--world-id", type=int, choices=l07.WORLD_IDS, required=True)
        if stage in ("adopt", "fit"):
            options.add_argument("--draw", type=int, required=True)
            options.add_argument("--init-id", type=int, required=True)
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    places = {"run_dir": args.run_dir, "private_dir": args.private_dir}
    if args.stage in ("smoke", "canary", "lock"):
        tp.check_places(parser, args.run_dir, args.private_dir)
    if args.stage == "lock":
        given = [value is not None for value in (
            args.parent_run_dir, args.parent_private_dir, args.parent_lock_sha256,
            args.parent_receipts, args.parent_receipts_sha256)]
        if any(given) != all(given):
            parser.error("the five --parent options of stage lock go together")
        print(f"{ml02.LOCK} sha256={lock_run(args, time.time())}")
        return 0
    if args.stage in ("smoke", "canary"):
        with l07.deadline(args.limit_seconds):
            if args.stage == "canary":
                device = str(j1.resolve_device(args.device))
                print(json.dumps(run_canary(CANARY, device=device, **places), sort_keys=True))
                return 0
            study = Study(SMOKE)
            digest = open_run(study, **places)
            for cell in SMOKE.cells:
                fit_cell(study, cell, digest, device="cpu", **places)
            run_world(study, SMOKE.cells[0].world, digest, device="cpu", **places)
        return 0
    study, lock = read_lock(args.run_dir, args.lock_sha256)
    run = {"device": str(j1.resolve_device(args.device)), **places}
    l12._match("device", run["device"], lock["device"])
    with l07.deadline(min(lock["available_seconds"], ml02.seconds_left(time.time()))):
        if args.stage == "final":
            rows = run_world(study, args.world_id, args.lock_sha256, **run)
        else:
            cell = ml02.Cell(args.world_id, args.draw, args.init_id)
            if args.stage == "fit":
                record = fit_cell(study, cell, args.lock_sha256, **run)
            else:
                record = adopt_cell(
                    study, cell, args.lock_sha256, parent_run=args.parent_run_dir,
                    parent_private=args.parent_private_dir, **run)
            print(f"{cell.name} {record['origin']} status={record['status']}")
            return 0 if record["status"] == VERIFIED else 1
    for row in rows:
        if row["reading_role"] in ("PRIMARY", "COMPANION", "KEY_SECONDARY"):
            print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
