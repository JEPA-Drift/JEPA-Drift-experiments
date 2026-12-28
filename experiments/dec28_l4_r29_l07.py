"""R29-L07: tangent minus odd JEPA8 loss in two new worlds, each with its own matched fits.

CLI: python -m experiments.dec28_l4_r29_l07 STAGE
    lock   --output JSON: every fixed choice, on the CPU, before any row of a new world
    fit    WORLD RUN: the matched fits, their reload, the causal probes and the JEPA tangent
    dev    WORLD RUN INPUTS: all stages at the small DEV keys, after a causal witness
    final  WORLD RUN INPUTS --dev-run JSON --dev-run-sha256 HEX: NORM and CAL, the frozen
           cuts, HOLD, then ALT, in one call
WORLD is --world-id {151,152}, or --smoke before stage final. RUN is --lock JSON --lock-sha256
HEX --device cuda:0 --code-commit SHA --results-dir DIR --private-dir DIR, with two new
directories. INPUTS is --fit-dir DIR --fit-sha256 HEX --checkpoint-dir DIR: both directories of
stage fit and the digest of its stage.json. Exit status is 0 for a written lock, a QUALIFIED fit
or a complete run, which writes RUN.json last. A fit that fails or exceeds a limit exits 1 with
its status in stage.json. Any mismatch raises. Nothing is overwritten, retried or selected.

Fits: the W101 recipe through the F28-L04 helpers at initialization 0, PRETRAIN and PRE_DEV at
replicate 0 of the new world. JEPA, RECONSTRUCTION and SHUFFLED_JEPA keep the state after epoch
40 and FROZEN_RANDOM its initial weights. PCA8 is fitted on the same rows and PCA4 is its first
four columns, unmatched in width. Fit rows name the F28-L04 design beside the digest of this lock.

Tangent: the R29-L01 derivative of the JEPA view at the FIT1024 mean of its own DIAG stream. A
withheld derivative fails the world. No other view gets a tangent.

Codes, NORM scales, Page score, episode and outcomes are those of R29-L02. CAL gives one cut per
arm at 0.05, the larger of its CLEAN and X2 ranks. CAL.json is written and ranked again from the
stored maxima before a HOLD row is drawn, and HOLD.json is read back before an ALT row is drawn.

Primary: useful_loss of TANGENT_JEPA8 minus ODD_JEPA8 under X2, so a negative delta favors the
tangent. CLEAN is its companion and every other row is secondary or descriptive. The sign is
opposite to the ODD minus TANGENT contrasts of R29-L02 and R29-L06.

Reading: each world alone, conditional on its fits, NORM and CAL. Intervals pair bases within one
world, and none covers worlds. Attained HOLD risks stand beside every loss, as equal nominal
levels give no equal or ordered risks. An adverse or inconclusive world stays in the record.
"""
import argparse
import json
import resource
import signal
import time
from contextlib import contextmanager
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_frontier as fr
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, LINEAR_SHARED, MEAN, NORM, OBS_DIM, ONSET, PRETRAIN,
    PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256, state_sha256)
from experiments.masked_night_train import COMPLETE, resolve_device

SCHEMA, STAGE_SCHEMA, WORK = "R29_L07_NEW_WORLDS_V1", "R29_L07_FIT_V1", "R29-L07"
DESIGN = "TANGENT_MINUS_ODD_JEPA8_IN_TWO_NEW_WORLDS_AT_ONE_NOMINAL_RISK"
WORLD_IDS, SMOKE_WORLD = (151, 152), b10k.SMOKE_PROFILE.world_id
BANDS = {151: range(5010000, 5030000), 152: range(5030000, 5050000),
         SMOKE_WORLD: range(5029000, 5030000)}
FIT, DEV, FINAL, SMOKE = b10k.FIT, tp.DEV, tp.FINAL, "SMOKE"
PROBE, TIMING, TANGENT_CHECK = "PROBE", "TIMING", "TANGENT_CHECK"
SCOPES = {SMOKE: "TOY_FIXTURE_NOT_EVIDENCE", DEV: f28.WITNESS,
          FINAL: "ONE_NEW_WORLD_AND_ONE_INITIALIZATION"}
FIT_ROLES = {ic.CENTER_FIT: (DIAG, 0, 1), PROBE: (DIAG, 100, len(l24.PROBE_REPLICATES)),
             TIMING: (DIAG, 100 + len(l24.PROBE_REPLICATES), 1), TANGENT_CHECK: (DIAG, 200, 1)}
RUN_ROLES = {
    DEV: {NORM: (NORM, 1000, 32), CAL: (DIAG, 1100, 128), HOLD: (DIAG, 1300, 32),
          ALT: (ALT, 1400, 32), tp.WITNESS: (ALT, 1500, 2)},
    FINAL: {NORM: (NORM, 2000, 32), CAL: (CAL, 4000, 2048), HOLD: (HOLD, 8000, 4096),
            ALT: (ALT, 14000, 256)},
    SMOKE: {NORM: (NORM, 300, 4), CAL: (DIAG, 400, 40), HOLD: (DIAG, 500, 8),
            ALT: (ALT, 600, 6), tp.WITNESS: (ALT, 700, 2)}}
ROWS = {ic.CENTER_FIT: ic.ROWS[ic.CENTER_FIT], PROBE: l24.PROBE_ROWS, TIMING: b01.ENCODE_ROWS,
        TANGENT_CHECK: tg.RULE["primal_rows"]}
NEURAL = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, FROZEN_RANDOM)
ARMS = {f"{kind}_{view}8": tp.Arm(view, kind, 8)
        for view, kind in product((*NEURAL, tp.PCA), (tp.RAW, tp.ODD))}
ARMS.update(TANGENT_JEPA8=tp.Arm(JEPA, tp.TANGENT, 8), RAW_PCA4=tp.Arm(tp.PCA, tp.RAW, 4))
PRIMARY_PAIR = ("TANGENT_JEPA8", "ODD_JEPA8")
PAIRS = (
    PRIMARY_PAIR, ("TANGENT_JEPA8", "RAW_JEPA8"),
    *((f"{tp.ODD}_{view}8", f"{tp.RAW}_{view}8") for view in (*NEURAL, tp.PCA)),
    *((f"{kind}_JEPA8", f"{kind}_{view}8") for kind in (tp.RAW, tp.ODD) for view in NEURAL[1:]),
    ("ODD_JEPA8", "RAW_PCA8"), ("TANGENT_JEPA8", "RAW_PCA8"), ("RAW_PCA4", "RAW_PCA8"))
PRIMARY, COMPANION, SECONDARY, DESCRIPTIVE = "PRIMARY", "COMPANION", "SECONDARY", "DESCRIPTIVE"
LOWER, HIGHER = "TANGENT_LOWER_LOSS", "TANGENT_HIGHER_LOSS"
INCONCLUSIVE, WITHHELD = "INCONCLUSIVE", risk.WITHHELD
LIMITS = {"seconds": 3600.0, "peak_rss_kib": 8 * 1024 ** 2, "peak_cuda_bytes": 4 * 1024 ** 3}
TANGENT_DIR = "tangent"
EVIDENCE = (
    "dec28_l4_r29_l01/REPORT.md", "dec28_l4_r29_l01/TANGENT_READY.json",
    "dec28_l4_r29_l02/LOCK.json", "dec28_l4_r29_l02/REPORT.md",
    "dec28_l4_r29_l06/LOCK.json", "dec28_l4_r29_l06/REPORT.md")
SELECTION = {
    "rule": "ONE_CONTRAST_FIXED_AT_ADMISSION",
    "question": "PRESPECIFIED_TANGENT_VERSUS_ODD_OF_THE_SAME_FROZEN_ENCODER",
    "r29_l01": "DEV_GEOMETRY_BEHIND_THE_SELECTION",
    "r29_l02": "VALIDATED_IMPLEMENTATION",
    "r29_l06": "RISK_ORDERING_REVERSED_IN_W101_SO_REPORTED_SEPARATELY",
    "published_w101_outcomes": "PUBLIC_BEFORE_THIS_LOCK",
    "worlds": "RESERVED_AT_ADMISSION_AND_NEVER_REPLACED"}
SOURCES = tuple(dict.fromkeys((
    *l04.SOURCES, "dec27_l4_b06", "dec27_l4_f28_l03", "dec27_l4_parity",
    "dec27_l4_parity_outcomes", "dec27_l4_parity_transfer", "dec28_l4_f28_l03_outcomes",
    "dec28_l4_frontier", "dec28_l4_tangent", "dec28_l4_tangent_power", "dec28_l4_r29_l07")))
CELL = (
    "reading_role", "condition", "metric", "arm", "reference_arm", "delta_favoring_arm", "status",
    "n_pairs", "delta", "se", "lo95", "hi95",
    *(f"{side}hold_risk_{name}" for side in ("", "reference_") for name in ("clean", "x2", "max")))


class Job(NamedTuple):
    """Everything fixed before CAL: inputs, NORM fits, measured cost, provenance and places."""
    plan: ic.Plan
    inputs: tp.Inputs
    fits: dict
    norm: dict
    cost: dict
    lock_sha256: str
    fit_sha256: str
    code_commit: str
    device: str
    results: Path
    private: Path


def _plan(name, world_id, roles):
    first = BANDS[world_id].start
    return ic.Plan(name, world_id, {
        role: b01.Key(kind, first + offset, n_base)
        for role, (kind, offset, n_base) in roles.items()})


PLANS = {
    **{(FIT, world): _plan(FIT, world, FIT_ROLES) for world in BANDS},
    **{(name, world): _plan(name, world, RUN_ROLES[name])
       for world in WORLD_IDS for name in (DEV, FINAL)},
    (SMOKE, SMOKE_WORLD): _plan(SMOKE, SMOKE_WORLD, RUN_ROLES[SMOKE])}


def check_domains():
    """Raise if two roles of any plans share a replicate or one leaves the band of its world."""
    used = []
    for (name, world), plan in PLANS.items():
        own = [base for key in plan.keys.values()
               for base in range(key.first, key.first + key.n_base)]
        l12._match(f"{name} W{world} replicates outside the band",
                   [base for base in own if base not in BANDS[world]], [])
        used.extend(own)
    l12._match("number of distinct replicates", len(set(used)), len(used))


def versions():
    """Library versions that the lock, the fits and every run must share."""
    return {"torch": str(torch.__version__), "numpy": np.__version__}


def make_lock():
    """Every choice fixed before a row of a new world, with the sources and evidence behind it."""
    check_domains()
    original, root = l12.PRIMARY.screen.profile, Path(__file__).parent
    payload, epochs = e0.recipe_payload(original), original.recipe.epochs
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "scopes": SCOPES,
        "status": "LOCKED_BEFORE_ANY_ROW_OF_A_NEW_WORLD", "selection": SELECTION,
        "evidence_sha256": {name: e0._sha256((tp.ROOT / "results" / name).read_bytes())
                            for name in EVIDENCE},
        "cell": LINEAR_SHARED, "seed": e0.SEED, "world_ids": WORLD_IDS,
        "smoke_world_id": SMOKE_WORLD, "init_id": l04.INIT_ID, "fit_replicate": 0,
        "device": l12.PRIMARY.device, "recipe": payload,
        "recipe_sha256": risk._json_sha256(payload),
        "selected_epoch": {view: 0 if view == FROZEN_RANDOM else epochs for view in NEURAL},
        "initial_encoder_sha256": {
            str(world): l04.initial_encoder_sha256(world) for world in BANDS},
        "bands": {str(world): [band.start, band.stop] for world, band in BANDS.items()},
        "roles": {f"{name} {world}": {
            role: ic.identity(key, world, ROWS.get(role, TICKS)) for role, key in plan.keys.items()}
            for (name, world), plan in PLANS.items()},
        "stage_order": [FIT, DEV, NORM, CAL, "FREEZE_CUTS", HOLD, ALT],
        "retuning": "NONE", "limits": LIMITS, "tangent_rule": tg.RULE,
        "tangent_checks": tg.CHECKS, "center": tp.CENTER,
        "conditions": b01.STRATA, "nuisance_first_tick": ONSET + 1, "kl_alt_null": b01.KL,
        "episode": {**tp.CASE._asdict(), "last": tp.CASE.last, "target": MEAN},
        "arms": {name: {**arm._asdict(), **tp.RULES[arm.kind], "dim_matched": arm.width == 8,
                        "control": e0.CONTROLS[arm.view][0]} for name, arm in ARMS.items()},
        "normalization": "OWN_CODES_ON_ONE_CLEAN_NORM_COHORT", "geometry": b02.DIAGONAL,
        "pairs": PAIRS, "metrics": tp.METRICS,
        "loss_caps": {"useful_loss": monitor.LOSS_CAP, "episode_loss": tp.CASE.n_changed},
        "primary": {
            "pair": PRIMARY_PAIR, "condition": PRIVATE_SCALE_X2, "companion": CLEAN,
            "metric": f28.USEFUL_LOSS, "delta": "TANGENT_MINUS_ODD",
            "readings": [LOWER, HIGHER, INCONCLUSIVE, WITHHELD],
            "interval": "PAIRED_OVER_BASES_WITHIN_ONE_WORLD", "world_level_interval": None,
            "pooling": "NONE", "risk_ordering": "REPORTED_SEPARATELY_AND_NOT_ASSUMED"},
        "detector": tp.PAGE, "windows": kernels.WINDOWS, "clock": f28.CLOCK,
        "endpoint": pc.PLUS, "alpha": pc.ALPHA,
        "rank_and_n_cal": {
            f"{name} {world}": [fr.rank_of(plan.keys[CAL].n_base, pc.ALPHA), plan.keys[CAL].n_base]
            for (name, world), plan in PLANS.items() if CAL in plan.keys},
        "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY", "cost_scope": tp.COST_SCOPE,
        "versions": versions(),
        "sources": {name: e0._sha256((root / f"{name}.py").read_bytes()) for name in SOURCES}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, digest):
    """The published digest, if the lock has it and this code gives every choice again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock()
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))
    return digest


def unit_for(world_id, device):
    """Fit unit of world 151 or 152 on the W101 device; None is the smoke unit."""
    device = str(resolve_device(device))
    if world_id is None:
        scope, profile = l03.SMOKE_ONLY, replace(b10k.SMOKE_PROFILE, name="DEC28_R29_L07_SMOKE")
    elif world_id in WORLD_IDS:
        l12._match("device", device, l12.PRIMARY.device)
        scope = SCOPES[FINAL]
        profile = replace(l12.PRIMARY.screen.profile, name="DEC28_R29_L07", world_id=world_id)
    else:
        raise ValueError(f"world_id must be one of {WORLD_IDS}, got {world_id!r}")
    return b10k.Unit(scope, profile, device, PLANS[FIT, profile.world_id].keys[PROBE].first)


@contextmanager
def deadline(seconds):
    """Raise TimeoutError in the running stage once its wall time is used up."""
    def expire(signum, frame):
        """Stop the stage; the fit loops absorb a KeyboardInterrupt only."""
        raise TimeoutError(f"stage exceeded {seconds:g} seconds")

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0.0)
        signal.signal(signal.SIGALRM, previous)


def measure_usage(started, device):
    """Wall time since started and peak memory of this process."""
    usage = {"seconds": time.perf_counter() - started,
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if device.startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(device)
    return usage


def over_limits(usage):
    """Names of the locked resources that a measured or projected usage exceeds."""
    return [name for name, limit in LIMITS.items() if name in usage and not usage[name] <= limit]


def qualify_tangent(unit, views, directory):
    """Derivative of the reloaded JEPA view at its FIT1024 center, with its recorded fields."""
    plan, device = PLANS[FIT, unit.profile.world_id], resolve_device(unit.device)
    fitted, centers = ic.fit_centers(plan, tg.NULL)
    center, key = centers[tp.CENTER], plan.keys[TANGENT_CHECK]
    _, checkpoint, model = e0.load_private_arm(directory, JEPA, device=device)
    control = tg.neural_control(
        views[JEPA], model, checkpoint.normalizer, b10k.fit_rows(unit)[PRETRAIN], device=device,
        verified_by=WORK)
    rows = d0.sample_rows(d0.make_world(e0.SEED, plan.world_id), key.role, ROWS[TANGENT_CHECK],
                          replicate=key.first)
    gap, size = tg.primal_gap(control, np.concatenate([rows, ic.reflect(rows, center)]))
    shared = {"center": tp.CENTER, "center_sha256": array_sha256(center),
              "center_rows_sha256": fitted[tp.CENTER].rows_sha256, "primal_gap": gap}
    if not gap <= tg.RULE["primal_rtol"]:
        return tg.Derivative(None, {**shared, "status": tg.PRIMAL_MISMATCH})
    tangent, fields = tg.differentiate(control, center, size)
    l12._match("JEPA state after use", state_sha256(model.state_dict()),
               views[JEPA].fields["state_sha256"])
    if tangent is not None:
        shared["tangent_sha256"] = tangent.sha256
    return tg.Derivative(tangent, {**shared, **fields})


def _execute(unit, digest, output, directory, record):
    """Fit and freeze, reload from disk, probe causality, then qualify the JEPA tangent."""
    files, profile, recipe = record["files"], record["profile"], unit.profile.recipe
    with b10k._stage(record, FIT):
        table, results, manifest = l04.fit_unit(unit, digest)
        record["fit_status"] = dict(zip(table["arm"], table["status"]))
        record["selected_epoch"] = {arm: found.selected_epoch for arm, found in results.items()}
        profile["fit_seconds"] = {
            arm: round(found.fit.wall_seconds, 3) for arm, found in results.items()}
        files[b10k.FIT_CSV] = e0.publish(table, output / b10k.FIT_CSV, checkpoint_dir=directory,
                                         results=results, manifest=manifest)
        record["manifest_sha256"] = e0._sha256((directory / e0.MANIFEST).read_bytes())
    if set(record["fit_status"].values()) != {COMPLETE}:
        return
    l12._match("selected epochs", record["selected_epoch"], {
        view: 0 if view == FROZEN_RANDOM else recipe.epochs for view in NEURAL})
    with b10k._stage(record, b10k.RELOAD):
        views = l04.load_views(
            unit, output / b10k.FIT_CSV, directory, design_sha256=digest,
            fit_sha256=files[b10k.FIT_CSV], manifest_sha256=record["manifest_sha256"])
    with b10k._stage(record, PROBE):
        table = b10k.dev_table(unit, views)
        record["probe_status"] = dict(zip(table["arm"], table["probe_status"]))
        files[b10k.DEV_CSV] = e0.publish(table, output / b10k.DEV_CSV)
        profile["encode_rows"] = b01.ENCODE_ROWS
        profile["encode_seconds"] = b10k.encode_seconds(unit, views)
    if set(record["probe_status"].values()) != {l24.PASS}:
        return
    with b10k._stage(record, tp.TANGENT):
        tangent, record["tangent"] = qualify_tangent(unit, views, directory)
        if tangent is None:
            return
        record["tangent"]["arrays_sha256"] = tg.write_tangents(
            {(JEPA, tp.CENTER): tangent}, directory / TANGENT_DIR)
    record["status"] = b10k.QUALIFIED


def run_unit(unit, digest, output, directory, *, code_commit):
    """Fit one unit once and return the record that stage.json keeps, also after an error."""
    started = time.perf_counter()
    record = {
        "schema": STAGE_SCHEMA, "work_item": WORK, "status": b10k.FAILED, "stage": None,
        "error": None, "exceeded_limits": [], "scope": unit.scope, "lock_sha256": digest,
        "seed": e0.SEED, "world_id": unit.profile.world_id, "init_id": l04.INIT_ID,
        "device": unit.device, "code_commit": code_commit, "fit_status": {},
        "selected_epoch": {}, "probe_status": {}, "tangent": {}, "files": {},
        "manifest_sha256": None, "profile": {"seconds": {}}, "usage": {}, "versions": versions()}
    output.mkdir()
    try:
        with deadline(LIMITS["seconds"]):
            _execute(unit, digest, output, directory, record)
    except BaseException as error:
        record["error"] = type(error).__name__
        raise
    finally:
        record["usage"] = measure_usage(started, unit.device)
        record["exceeded_limits"] = over_limits(record["usage"])
        if record["error"] or record["exceeded_limits"]:
            record["status"] = b10k.FAILED
        with open(output / b10k.STAGE_JSON, "x") as file:
            file.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def load_inputs(unit, publication, directory, *, fit_sha256, lock_sha256):
    """tp.Inputs of a QUALIFIED fit, from the reviewed digest of its stage.json and this lock."""
    publication, directory = Path(publication), Path(directory)
    data = (publication / b10k.STAGE_JSON).read_bytes()
    l12._match("fit stage sha256", e0._sha256(data), fit_sha256)
    stage, expected = json.loads(data), {
        "schema": STAGE_SCHEMA, "status": b10k.QUALIFIED, "error": None, "exceeded_limits": [],
        "scope": unit.scope, "lock_sha256": lock_sha256, "seed": e0.SEED,
        "world_id": unit.profile.world_id, "init_id": l04.INIT_ID, "device": unit.device,
        "versions": versions()}
    for name, value in expected.items():
        l12._match(f"fit stage {name}", stage.get(name), value)
    l12._match("fit files", sorted(stage["files"]), sorted((b10k.FIT_CSV, b10k.DEV_CSV)))
    for name, digest in stage["files"].items():
        l12._match(f"{name} sha256", e0._sha256((publication / name).read_bytes()), digest)
    views = l04.load_views(
        unit, publication / b10k.FIT_CSV, directory, design_sha256=lock_sha256,
        fit_sha256=stage["files"][b10k.FIT_CSV], manifest_sha256=stage["manifest_sha256"])
    fields, path = stage["tangent"], directory / TANGENT_DIR / tg.ARRAYS_FILE
    l12._match("tangent status", fields["status"], tg.QUALIFIED)
    l12._match("tangent arrays sha256", e0._sha256(path.read_bytes()), fields["arrays_sha256"])
    with np.load(path, allow_pickle=False) as stored:
        tangent = tg.make_tangent(*(
            stored[f"{JEPA}-{tp.CENTER}-{part}"] for part in ("center", "jacobian")))
    l12._match("tangent sha256", tangent.sha256, fields["tangent_sha256"])
    center = ic.fit_centers(PLANS[FIT, unit.profile.world_id], tg.NULL)[1][tp.CENTER]
    for name, value in (("stored", tangent.center), ("refitted", center)):
        l12._match(f"{name} center sha256", array_sha256(value), fields["center_sha256"])
    return tp.Inputs(views, {JEPA: tangent}, tangent.center)


def encode(inputs, rows):
    """({arm: (base, tick, width) codes}, {view: largest code by column}) of raw paths."""
    stored, codes = ic.encode(inputs.views, rows, {tp.CENTER: inputs.center}), {}
    for name, (view, kind, width) in ARMS.items():
        if kind == tp.TANGENT:
            found = tg.tangent_codes(inputs.tangents[view], rows)
        else:
            found = stored[view][:, 0] if kind == tp.RAW else ic.odd(stored[view], 1)
        codes[name] = found[..., :width]
    return codes, {view: np.abs(part).max(axis=(0, 1, 2)) for view, part in stored.items()}


def fit_arms(codes, sizes):
    """{arm: b02.Fit} of NORM codes; a column that is constant in NORM raises."""
    fits = {}
    for name, arm in ARMS.items():
        if arm.kind == tp.RAW:
            fit = b02.fit_geometry(codes[name].reshape(-1, arm.width), role=NORM)
        else:
            fit = tg.fit_zero(codes[name], sizes[arm.view])
        if fit.status != COMPLETE or not fit.reference.active.all():
            raise ValueError(f"{name} has a constant column in NORM")
        fits[name] = fit
    return fits


def measure_cost(inputs, rows):
    """tp.measure_cost with the two passes of the odd code for the views without a tangent."""
    def odd(view):
        """Odd codes of one batch."""
        return (view(rows) - view(ic.reflect(rows, inputs.center))) / 2.0

    found = tp.measure_cost(inputs, rows)
    for name, view in inputs.views.items():
        if name not in inputs.tangents:
            found[name].update(
                odd_view_passes=2, odd_median_seconds=tg._median_seconds(partial(odd, view)))
    return found


def prepare(plan, inputs, **identity):
    """Job with one NORM fit per arm and the cost of one NORM batch; it draws NORM alone."""
    l12._match("encoded views", tuple(inputs.views), (*NEURAL, tp.PCA))
    key = plan.keys[NORM]
    rows = tp.draw(plan, NORM, CLEAN, range(key.first, key.first + key.n_base))
    fits = fit_arms(*encode(inputs, rows))
    norm = {**ic.identity(key, plan.world_id, TICKS), "condition": CLEAN,
            "input_sha256": array_sha256(rows),
            "transforms": {name: b02.transform_sha256(fit, b02.DIAGONAL)
                           for name, fit in fits.items()}}
    cost = measure_cost(inputs, rows.reshape(-1, OBS_DIM)[:b01.ENCODE_ROWS])
    return Job(plan, inputs, fits, b03._plain(norm), cost, **identity)


def stream(job, role, read):
    """tp.Found of one role, with the values that read(arm, scores) keeps of every path.

    Both conditions have equal rows through tick 125 and must have equal scores there.
    """
    key = job.plan.keys[role]
    bases = range(key.first, key.first + key.n_base)
    digests = {condition: b01._stream_digest((key.n_base, TICKS, OBS_DIM))
               for condition in b01.STRATA}
    parts, sample = {place: [] for place in product(ARMS, b01.STRATA)}, {}
    for start in range(0, key.n_base, b03.CHUNK):
        prefix = {}
        for condition in b01.STRATA:
            rows = tp.draw(job.plan, role, condition, bases[start:start + b03.CHUNK])
            digests[condition].update(rows.tobytes())
            codes = encode(job.inputs, rows)[0]
            for name, fit in job.fits.items():
                scores = tp.score(name, fit, codes[name])
                early = prefix.setdefault(name, scores[:, :ONSET])
                if not np.array_equal(scores[:, :ONSET], early, equal_nan=True):
                    raise ValueError(f"{role} {name} scores differ before the first changed row")
                parts[name, condition].append(read(name, scores))
                sample.setdefault((name, condition), (codes[name][:tp.SAMPLE], scores[:tp.SAMPLE]))
    return tp.Found({place: np.concatenate(part) for place, part in parts.items()},
                    {condition: digest.hexdigest() for condition, digest in digests.items()},
                    sample)


def witness(job):
    """Equal leading ticks by condition, if an episode agrees with its null twin on equal rows."""
    key, leads = job.plan.keys[tp.WITNESS], {}
    bases = range(key.first, key.first + key.n_base)
    for condition in b01.STRATA:
        same = b15.same_rows((tp.CASE, condition), (f28.TWIN, condition))
        lead = leads[condition] = monitor._leading(same)
        episode, twin = (
            encode(job.inputs, tp.draw(job.plan, tp.WITNESS, condition, bases, case))[0]
            for case in (tp.CASE, f28.TWIN))
        for name, fit in job.fits.items():
            scores = [tp.score(name, fit, codes[name])[:, :lead] for codes in (episode, twin)]
            if not (np.array_equal(episode[name][:, same], twin[name][:, same])
                    and np.array_equal(*scores)):
                raise ValueError(f"{condition} {name} reads rows outside its own past")
    return leads


def write_record(job, stage, body):
    """Write one published JSON file once; returns its file digest."""
    path = job.results / f"{stage}.json"
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "work_item": WORK, "stage": stage, "plan": job.plan.name,
        "scope": SCOPES[job.plan.name], "world_id": job.plan.world_id, "init_id": l04.INIT_ID,
        "lock_sha256": job.lock_sha256, "fit_sha256": job.fit_sha256,
        "code_commit": job.code_commit, **body}), path)
    digest = e0._sha256(path.read_bytes())
    print(f"{job.plan.name} W{job.plan.world_id} {path.name} sha256={digest}", flush=True)
    return digest


def read_record(job, stage, digest):
    """Content of one published JSON file of this run, if its file digest is the given one."""
    data = (job.results / f"{stage}.json").read_bytes()
    l12._match(f"{stage}.json sha256", e0._sha256(data), digest)
    body = json.loads(data)
    names = "schema", "stage", "plan", "world_id", "lock_sha256", "fit_sha256"
    l12._match(f"{stage}.json identity", [body[name] for name in names],
               [SCHEMA, stage, job.plan.name, job.plan.world_id, job.lock_sha256, job.fit_sha256])
    return body


def rank_cuts(plan, maxima):
    """{arm: composite Threshold} of the one nominal level from one set of CAL maxima."""
    key, cuts = plan.keys[CAL], {}
    bases = np.arange(key.first, key.first + key.n_base)
    for name in ARMS:
        own = {condition: maxima[name, condition] for condition in b01.STRATA}
        cut = cuts[name] = monitor.calibrate(own, bases, role=CAL, alpha=pc.ALPHA)
        if not min(cut.stratum_boundaries.values()) > 0.0:
            raise ValueError(f"{name} needs a positive CAL cut")
    return cuts


def cut_rows(cuts):
    """Rows of CAL.json, with both condition ranks behind every composite cut."""
    return b03._plain([
        {"arm": name, "rank": fr.rank_of(cut.n_base, pc.ALPHA), "cut": asdict(cut)}
        for name, cut in cuts.items()])


def read_cuts(job, digest):
    """Cuts of CAL.json, if its stored maxima, ranked again, give every one of them."""
    body, path = read_record(job, CAL, digest), job.private / f"{CAL}.npz"
    l12._match("CAL NORM", body["norm"], job.norm)
    l12._match("CAL maxima sha256", e0._sha256(path.read_bytes()), body["private_sha256"])
    with np.load(path, allow_pickle=False) as stored:
        maxima = {(name, condition): stored[f"{name}-{condition}-values"]
                  for name, condition in product(ARMS, b01.STRATA)}
    cuts = rank_cuts(job.plan, maxima)
    f28r._agree("CAL cuts", body["cuts"], cut_rows(cuts))
    return cuts


def run_cal(job):
    """Rank one CAL pass, write every cut and verify it; returns the file digest."""
    found = stream(job, CAL, b03._maxima)
    cuts = rank_cuts(job.plan, found.values)
    digest = write_record(job, CAL, {
        "norm": job.norm, "cohort": tp.cohort(job, CAL, found), "cost": job.cost,
        "cost_scope": tp.COST_SCOPE, "private_sha256": tp.save_private(job, CAL, found),
        "cuts": cut_rows(cuts)})
    l12._match("cuts read back", read_cuts(job, digest), cuts)
    return digest


def _hits(cuts, name, scores):
    return monitor.first_alarms(scores, cuts[name])


def run_hold(job, cal):
    """Score HOLD at the cuts of CAL.json and publish the attained risks; returns the digest."""
    cuts = read_cuts(job, cal)
    found = stream(job, HOLD, partial(_hits, cuts))
    risks = {place: tp.alarm_fields(hits) for place, hits in found.values.items()}
    table = pd.DataFrame(build_rows(job, HOLD, found, cuts, risks, cal_sha256=cal))
    private = tp.save_private(job, HOLD, found)
    return write_record(job, HOLD, {
        "cal_sha256": cal, "cohort": tp.cohort(job, HOLD, found), "private_sha256": private,
        "csv_sha256": e0.publish(table, job.results / f"{HOLD}.csv"), "rows": len(table),
        "risks": [{"arm": name, "condition": condition, **fields}
                  for (name, condition), fields in risks.items()]})


def run_alt(job, cal, hold):
    """(file digest, primary cells) of ALT at the cuts of CAL.json, beside the HOLD.json risks."""
    cuts, record = read_cuts(job, cal), read_record(job, HOLD, hold)
    l12._match("HOLD cal_sha256", record["cal_sha256"], cal)
    risks = {(row.pop("arm"), row.pop("condition")): row for row in record["risks"]}
    l12._match("HOLD places", list(risks), list(product(ARMS, b01.STRATA)))
    found = stream(job, ALT, partial(_hits, cuts))
    rows = build_rows(job, ALT, found, cuts, risks, cal_sha256=cal, hold_sha256=hold)
    private, table = tp.save_private(job, ALT, found), pd.DataFrame(rows)
    return write_record(job, ALT, {
        "cal_sha256": cal, "hold_sha256": hold, "cohort": tp.cohort(job, ALT, found),
        "target_sha256": risk._json_sha256(asdict(tg.target_shift(job.plan)[0])),
        "private_sha256": private, "rows": len(table),
        "csv_sha256": e0.publish(table, job.results / f"{ALT}.csv")}), primary_cells(rows)


def side(job, cuts, risks, name):
    """Arm, state, cut, measured cost and both attained HOLD risks with their maximum."""
    arm, cut = ARMS[name], cuts[name]
    cost, local = job.cost[arm.view], arm.kind == tp.TANGENT or arm.view == tp.PCA
    fields = {
        "arm": name, **arm._asdict(), **tp.RULES[arm.kind], "control": e0.CONTROLS[arm.view][0],
        "state_sha256": job.inputs.views[arm.view].fields["state_sha256"],
        "transform_sha256": job.norm["transforms"][name], "boundary": cut.boundary,
        "binding_conditions": " ".join(cut.binding), "cost_rows": cost["rows"],
        "code_device": "cpu" if local else job.device,
        "code_median_seconds": cost[f"{arm.kind.lower()}_median_seconds"]}
    for condition, tag in cr.TAGS.items():
        found = risks[name, condition]
        fields.update({
            f"boundary_{tag}": cut.stratum_boundaries[condition],
            f"hold_risk_{tag}": found["attained_risk"],
            f"hold_n_alarm_{tag}": found["risk_n_alarm_base"],
            f"hold_n_invalid_{tag}": found["risk_n_invalid_base"]})
    both = [fields[f"hold_risk_{tag}"] for tag in cr.TAGS.values()]
    return {**fields, "hold_risk_max": None if None in both else max(both)}


def reading_role(pair, condition, metric):
    """Locked role of one contrast row."""
    if pair != PRIMARY_PAIR:
        return DESCRIPTIVE
    if metric != f28.USEFUL_LOSS:
        return SECONDARY
    return PRIMARY if condition == PRIVATE_SCALE_X2 else COMPANION


def build_rows(job, role, found, cuts, risks, **provenance):
    """ARM rows of every arm, then CONTRAST rows of every pair, by condition; none is filtered."""
    key, rows = job.plan.keys[role], []
    read, describe = tp.base_values, tp.arm_fields
    if role == HOLD:
        read, describe = tp.alarm_values, fr.risk_fields
    shared = {
        "schema": SCHEMA, "plan": job.plan.name, "scope": SCOPES[job.plan.name],
        "world_id": job.plan.world_id, "init_id": l04.INIT_ID, "lock_sha256": job.lock_sha256,
        "fit_sha256": job.fit_sha256, "code_commit": job.code_commit, **provenance,
        "role": role, "generator_role": key.role, "first_replicate": key.first,
        "detector": tp.PAGE, "alpha": pc.ALPHA, "n_cal": job.plan.keys[CAL].n_base,
        "endpoint": pc.PLUS, "reading": pr.READINGS[role, pc.PLUS], **f28.CLOCK,
        "cost_scope": tp.COST_SCOPE, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}
    if role == ALT:
        shared.update(target_first_tick=tp.CASE.first, target_last_tick=tp.CASE.last)
    for condition in b01.STRATA:
        place = {**shared, "condition": condition}
        sides = {name: side(job, cuts, risks, name) for name in ARMS}
        hits = {name: found.values[name, condition] for name in ARMS}
        rows.extend({**place, "record": r0.ARM, **sides[name], **describe(hits[name])}
                    for name in ARMS)
        for pair in PAIRS:
            left, right = (sides[name] for name in pair)
            row = {**place, "record": r0.CONTRAST, **left,
                   "dim_matched": left["width"] == right["width"],
                   **{f"reference_{name}": value for name, value in right.items()}}
            rows.extend({**row, "reading_role": reading_role(pair, condition, fields["metric"]),
                         **fields} for fields in tp.contrast_fields(read, *map(hits.get, pair)))
    return rows


def read_delta(row):
    """Direction of one tangent minus odd loss from the interval of its own world."""
    low, high = row.get("lo95"), row.get("hi95")
    if row["status"] != COMPLETE:
        return WITHHELD
    if low is None or high is None or not (low > 0.0 or high < 0.0):
        return INCONCLUSIVE
    return LOWER if high < 0.0 else HIGHER


def primary_cells(rows):
    """The companion and the primary cell with both HOLD risks of both arms, never pooled."""
    cells = []
    for row in rows:
        if row.get("reading_role") in (PRIMARY, COMPANION):
            found = {name: row.get(name) for name in CELL}
            found = {name: None if isinstance(value, float) and not np.isfinite(value) else value
                     for name, value in found.items()}
            cells.append({**found, "result": read_delta(row)})
    return cells


def project(plan, usage):
    """Time and peak memory of the final job of a world from its DEV run."""
    # ponytail: linear in bases with peaks of one chunk, measure a larger DEV run if roles grow
    final, stages = PLANS[FINAL, plan.world_id].keys, usage["stage_seconds"]
    seconds = usage["seconds"] - sum(stages.values()) + sum(
        spent * final[stage].n_base / plan.keys[stage].n_base for stage, spent in stages.items())
    return {**{name: usage[name] for name in LIMITS if name in usage}, "seconds": seconds}


def check_profile(path, digest, unit, *, fit_sha256, lock_sha256):
    """Digest of a complete DEV run of this world, fit and lock with a projection in bounds."""
    data = Path(path).read_bytes()
    l12._match("DEV run sha256", e0._sha256(data), digest)
    run, expected = json.loads(data), {
        "schema": SCHEMA, "stage": tp.RUN, "plan": DEV, "world_id": unit.profile.world_id,
        "lock_sha256": lock_sha256, "fit_sha256": fit_sha256, "status": COMPLETE,
        "device": unit.device, "versions": versions(), "exceeded_limits": []}
    for name, value in expected.items():
        l12._match(f"DEV run {name}", run.get(name), value)
    l12._match("projected resources", sorted(run["projected_final"]), sorted(LIMITS))
    l12._match("projected excess", over_limits(run["projected_final"]), [])
    return digest


def run_job(plan, inputs, *, started, results, private, dev_run=None, **identity):
    """Run every stage of one plan in its fixed order; returns the primary cells."""
    results.mkdir()
    private.mkdir(mode=0o700)
    (private / ".gitignore").write_text("*\n")
    job = prepare(plan, inputs, results=results, private=private, **identity)
    leads = witness(job) if tp.WITNESS in plan.keys else None
    marks = [time.perf_counter()]
    cal = run_cal(job)
    marks.append(time.perf_counter())
    hold = run_hold(job, cal)
    marks.append(time.perf_counter())
    alt, cells = run_alt(job, cal, hold)
    marks.append(time.perf_counter())
    usage = {**measure_usage(started, job.device),
             "stage_seconds": dict(zip((CAL, HOLD, ALT), np.diff(marks).tolist()))}
    write_record(job, tp.RUN, {
        "status": COMPLETE, "cal_sha256": cal, "hold_sha256": hold, "alt_sha256": alt,
        "device": job.device, "dev_run_sha256": dev_run, "witness_equal_ticks": leads,
        "primary": cells, "world_level_interval": None, "usage": usage,
        "exceeded_limits": over_limits(usage),
        "projected_final": project(plan, usage) if plan.name == DEV else None,
        "versions": versions()})
    return cells


def report(world_id, cells):
    """Print the companion and the primary cell beside the attained HOLD risks of both arms."""
    for cell in cells:
        risks = " ".join(
            f"hold_risk_{name}={cell[f'hold_risk_{name}']}/{cell[f'reference_hold_risk_{name}']}"
            for name in ("clean", "x2", "max"))
        print(f"W{world_id} {cell['reading_role']} {cell['condition']} {cell['arm']} minus "
              f"{cell['reference_arm']} {cell['metric']} delta={cell['delta']} "
              f"lo95={cell['lo95']} hi95={cell['hi95']} {cell['result']} {risks}")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="R29-L07 two new worlds, tangent minus odd")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("lock").add_argument("--output", type=Path, required=True, help="new file")
    for stage in ("fit", "dev", "final"):
        options = stages.add_parser(stage)
        world = options.add_mutually_exclusive_group(required=True)
        world.add_argument("--world-id", type=int, choices=WORLD_IDS)
        if stage != "final":
            world.add_argument("--smoke", action="store_true", help="few rows of the smoke world")
        options.add_argument("--lock", type=Path, required=True, help="file of stage lock")
        options.add_argument("--lock-sha256", type=pc._digest, required=True,
                             help="its published lock_sha256")
        options.add_argument("--device", required=True, help="cuda:0, or also cpu with --smoke")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
        options.add_argument("--results-dir", type=Path, required=True,
                             help="new directory of the small tables and records")
        options.add_argument("--private-dir", type=Path, required=True,
                             help="new local directory of states or arrays, not for Git")
        if stage != "fit":
            options.add_argument("--fit-dir", type=Path, required=True,
                                 help="--results-dir of stage fit")
            options.add_argument("--fit-sha256", type=pc._digest, required=True,
                                 help="SHA-256 of its stage.json")
            options.add_argument("--checkpoint-dir", type=Path, required=True,
                                 help="--private-dir of stage fit")
    options.add_argument("--dev-run", type=Path, required=True, help="RUN.json of stage dev")
    options.add_argument("--dev-run-sha256", type=pc._digest, required=True,
                         help="SHA-256 of that file")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage == "lock":
        e0._check_new(args.output)
        lock = make_lock()
        b03.write_seal(lock, args.output)
        print(f"{args.output.name} lock_sha256={lock['lock_sha256']}")
        return 0
    tp.check_places(parser, args.results_dir, args.private_dir)
    unit = unit_for(args.world_id, args.device)
    digest = read_lock(args.lock, args.lock_sha256)
    if args.stage == "fit":
        record = run_unit(unit, digest, args.results_dir, args.private_dir,
                          code_commit=args.code_commit)
        fit = e0._sha256((args.results_dir / b10k.STAGE_JSON).read_bytes())
        print(f"usage={json.dumps(record['usage'], sort_keys=True)}")
        print(f"{record['status']} world_id={record['world_id']} stage={record['stage']} "
              f"exceeded={record['exceeded_limits']} fit_sha256={fit}")
        return 0 if record["status"] == b10k.QUALIFIED else 1
    world, lineage = unit.profile.world_id, {"fit_sha256": args.fit_sha256, "lock_sha256": digest}
    plan = PLANS[SMOKE if args.world_id is None else args.stage.upper(), world]
    with deadline(LIMITS["seconds"]):
        dev_run = None
        if args.stage == "final":
            dev_run = check_profile(args.dev_run, args.dev_run_sha256, unit, **lineage)
        inputs = load_inputs(unit, args.fit_dir, args.checkpoint_dir, **lineage)
        cells = run_job(
            plan, inputs, started=started, results=args.results_dir, private=args.private_dir,
            dev_run=dev_run, code_commit=args.code_commit, device=unit.device, **lineage)
    report(world, cells)
    print(f"stage={args.stage} world_id={world} lock_sha256={digest} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
