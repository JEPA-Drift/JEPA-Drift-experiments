"""ML05 runner: the locked Page detector on the frozen codes of dec29_l4_ml05 over 180 ticks.

CLI: python -m experiments.dec29_l4_ml05_run STAGE
    smoke   PLACES CHECKED: toy fits and every stage on the smoke world, on the CPU
    canary  PLACES CHECKED --device DEVICE: one full-recipe fit of the smoke world, then one timed
            chunk of CAL and of ALT; EXCLUDED, it keeps costs and no cut, risk or loss
    lock    PLACES CHECKED --canary JSON --budget-seconds S: the largest affordable tier
    fit     RUN: the four matched fits in the declared world
    final   RUN: NORM, CAL, the frozen cuts, HOLD, then ALT beside its unchanged twin
PLACES is --run-dir DIR --private-dir DIR, both new. CHECKED is --preflight JSON
--preflight-sha256 HEX. RUN is the same two directories after stage lock, with --lock-sha256 HEX
--device DEVICE. Nothing is overwritten, retried or selected.

Preflight: a JSON object with PREFLIGHT_FIELDS, written by someone other than this runner after a
local search for other uses of the world and of the replicate band. No stage draws a row without
it. The runner checks its form and digest, and cannot check that the search was independent.

Comparison: ODD_VAE8 minus ODD_AE8 under X2, with CLEAN as companion. It changes sampling and
penalty together, so it is a total recipe contrast. The zero-weight control is scored only if
ml05.penalty_control accepts it on PRE_DEV. JEPA_POOLED8 and PCA8 are references, see BUDGETS.

Codes: all eight coordinates stay. Each is divided by its own NORM SD, so a nearly collapsed one
counts as much as any other. An arm with a constant NORM column is withheld whole, and a primary
arm of that kind stops the run.

Clock: 180 ticks, first score at tick 65, change at ticks 81 to 144, loss L64. The diagonal Page
score of B03 is used as it is. The outcome functions of ML02 and R29-L02 count on 375 ticks and
are not called.

Cuts: per arm the larger of its CLEAN and X2 rank cuts at 0.05, crossed strictly. The bound is
marginal over CAL in each condition, conditional on the fits, and not anytime valid.

Reading: one world, one training draw and one initialization, so every tier is descriptive. The
unit is the base, and arms, conditions and twins of a base are paired. A loss difference has a
caveat unless both 90% Tango intervals of the HOLD risk difference lie within one point.
"""
import argparse
import json
import math
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01 as ml01
from experiments import dec29_l4_ml01p as ml01p
from experiments import dec29_l4_ml02 as ml02
from experiments import dec29_l4_ml05 as ml05
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_linear as c0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2)
from experiments.masked_night_monitor import STRATA
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK = "DEC29_ML05_RUN_V1", "ML05"
PREFLIGHT_SCHEMA, CLEAR = "DEC29_ML05_PREFLIGHT_V1", "CLEAR"
PREFLIGHT_FIELDS = ("schema", "status", "world_id", "band", "searched", "world_uses", "band_uses",
                    "checked_by", "checked_at")
PREFLIGHT_FILE, FIT_FILE, STATES = "PREFLIGHT.json", "FIT.json", "states"
ALPHA, HEADROOM, INIT = ml02.ALPHA, ml01p.HEADROOM, 0
TICKS, FIRST, LAST = ml05.PATH_TICKS, ml05.FIRST_CHANGED, ml05.LAST_CHANGED
ARMS, REQUIRED = (*ml05.KL_WEIGHT, JEPA), (ml05.AE, ml05.VAE, JEPA)
PAIRS = (*ml05.PAIRS, *ml05.CONTROL_PAIRS)
NULL, CHANGED, TWIN = "NULL", "CHANGED", "UNCHANGED_TWIN"
SHARED = ("pretrain", "fitted_pretrain", "pre_dev", "initial_encoder")
EXCLUDED, COSTS_ONLY = "EXCLUDED_NOT_EVIDENCE", "EXCLUDED_COSTS_ONLY"
COLLAPSED, FIT_INCOMPLETE = ml01p.COLLAPSED, ml01p.FIT_INCOMPLETE
LADDER = ("AIM", "PILOT")
HISTORICAL = (*ml01p.HISTORICAL, ml01p.BAND)
NO_ORDERING = "RISK_CRITERION_FAILED_NO_LOSS_ORDERING"
DESCRIPTIVE = "DESCRIPTIVE_DIFFERENCE_WITH_RISKS_WITHIN_ONE_POINT"
CAVEAT = (
    "HOLD risks are not shown to agree within one point in both conditions, so this loss "
    "difference can reflect unequal alarm risk and gives no ordering of the arms.")
INVALID_CAVEAT = "An invalid path withholds the risk or loss comparison of this pair."
BUDGETS = {
    "AE8": "SHARED_ROWS_BATCHES_INITIAL_ENCODER_AND_DECODER_ADAMW_AND_UPDATES",
    "VAE8": "AS_AE8_PLUS_A_VARIANCE_HEAD_ONE_SAMPLE_PER_ROW_AND_THE_KL",
    "STOCHASTIC_AE8": "AS_VAE8_WITH_KL_WEIGHT_ZERO",
    "JEPA_POOLED8": "SAME_ROWS_BATCHES_INITIAL_ENCODER_ADAMW_AND_UPDATES_BUT_MASKED_INPUT_"
                    "OWN_PREDICTOR_AND_AN_EMA_TEACHER_FORWARD",
    "PCA8": "SAME_PRETRAIN_ROWS_AND_WIDTH_CLOSED_FORM_WITHOUT_UPDATES",
    "inference": "ODD_READS_THE_ENCODER_TWICE_PER_ROW_AND_RAW_ONCE"}


class Spec(NamedTuple):
    """One run type: world, first replicate, bases by role, fit settings and chunk of bases."""
    tier: str
    world: int
    first: int
    counts: dict
    recipe: j1.Recipe
    architecture: dict
    chunk: int
    final: bool


class Job(NamedTuple):
    """Everything fixed before CAL; fits has the NORM fit of every arm that is scored."""
    spec: Spec
    world: d0.World
    target: d0.Target
    center: np.ndarray
    views: dict
    control: str
    fits: dict


def _counts(n_norm, n_cal, n_hold, n_alt):
    return {NORM: n_norm, CAL: n_cal, HOLD: n_hold, ALT: n_alt}


def spec_for(tier):
    """Main design in the declared world with the ML02 recipe and one tier of bases."""
    return Spec(tier, ml05.WORLD_ID, ml05.BAND.start, _counts(32, *ml02.COUNTS[tier]),
                ml02.CANARY.recipe, e0.ARCHITECTURE, 32, True)


SMOKE = Spec("SMOKE", l07.SMOKE_WORLD, ml05.BAND.start + 75000, _counts(4, 20, 4, 4),
             ml02.SMOKE.recipe, ml02.TOY_ARCHITECTURE, 4, False)
CANARY = Spec("CANARY", l07.SMOKE_WORLD, ml05.BAND.start + 50000, _counts(32, 64, 1, 64),
              ml02.CANARY.recipe, e0.ARCHITECTURE, 32, False)


def bases_of(spec, role):
    """Replicates of one role, with the room check of ml05 at the first replicate of the run."""
    found, shift = ml05.bases_of(role, spec.counts.get(role, 1)), spec.first - ml05.BAND.start
    return range(found.start + shift, found.stop + shift)


def generator_role(role):
    """Generator role of one logical role; CENTER_FIT rows come from DIAG as in ml05."""
    return DIAG if role == ml05.CENTER_FIT else role


def check_streams(spec):
    """Raise if two roles share a replicate, or one is in a historical band or outside BAND."""
    used = [base for role in ml05.OFFSETS for base in bases_of(spec, role)]
    l12._match("number of distinct replicates", len(set(used)), len(used))
    old = [base for band in HISTORICAL for base in used if base in band]
    l12._match("replicates in a historical band", old, [])
    l12._match("replicates outside the ML05 band", [b for b in used if b not in ml05.BAND], [])


def check_preflight(data, digest, now):
    """Raise unless these bytes are a clear preflight of the declared world and band."""
    l12._match("preflight sha256", e0._sha256(data), digest)
    body = json.loads(data)
    ml01p._exact("preflight", body, PREFLIGHT_FIELDS)
    expected = {"schema": PREFLIGHT_SCHEMA, "status": CLEAR, "world_id": ml05.WORLD_ID,
                "band": [ml05.BAND.start, ml05.BAND.stop], "world_uses": [], "band_uses": []}
    for name, value in expected.items():
        l12._match(f"preflight {name}", body[name], value)
    if not (body["searched"] and body["checked_by"]) or body["checked_by"] == WORK:
        raise ValueError("preflight needs the searched places and an independent checker")
    checked = datetime.fromisoformat(body["checked_at"])
    if checked.tzinfo is None or checked.timestamp() > now:
        raise ValueError("preflight needs a past checked_at with its UTC offset")


def sources():
    """SHA-256 of the ML02 sources and of every module that this runner calls."""
    modules = (ml05, ml01p, ml02, ml01, tp, tg, kernels, b03, b02, b01, audit_metrics, monitor, r0,
               a0, c0, e0, j0, j1, m0, d0)
    paths = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return {**ml02.sources(), **{path.name: e0._sha256(path.read_bytes()) for path in paths}}


def design(spec):
    """Every choice fixed before a row is drawn, as JSON types."""
    check_streams(spec)
    return json.loads(json.dumps({
        "schema": SCHEMA, "work_item": WORK, "tier": spec.tier, "counts": spec.counts,
        "scope": "DESCRIPTIVE_ONE_WORLD_ONE_DRAW_ONE_INITIALIZATION" if spec.final else EXCLUDED,
        "world_id": spec.world, "train_seed": ml05.TRAIN_SEED, "init_id": INIT,
        "streams": [{
            "seed": e0.SEED, "role": role, "generator_role": generator_role(role),
            "first_replicate": bases_of(spec, role).start, "n_base": len(bases_of(spec, role))}
            for role in ml05.OFFSETS],
        "recipe": asdict(spec.recipe), "architecture": spec.architecture, "chunk": spec.chunk,
        "kl_weight": ml05.KL_WEIGHT, "budgets": BUDGETS,
        "code": "POSTERIOR_MEAN_ALL_EIGHT_COORDINATES_NEVER_DROPPED",
        "control_rule": {"role": PRE_DEV, "epoch": "LAST", "noise_floor": ml05.NOISE_FLOOR},
        "pairs": PAIRS, "primary": {
            "pair": ml05.PRIMARY_PAIR, "condition": PRIVATE_SCALE_X2, "companion": CLEAN,
            "loss": "L64", "delta": "LEFT_MINUS_RIGHT"},
        "clock": {"ticks": TICKS, "first_score_tick": ml05.FIRST_SCORE,
                  "first_changed_tick": FIRST, "last_changed_tick": LAST, "cap": ml05.CAP},
        "target": {"kind": d0.MEAN, "kl_alt_null": b01.KL, "sign": 1},
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "alpha": ALPHA,
        "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "risk_criterion": {"interval": "TANGO_90", "margin": ml02.MARGIN, "conditions": STRATA},
        "mean_interval": {"independent_unit": "BASE", "values_per_base": 1, "deff": r0.DEFF},
        "ladder": LADDER, "headroom": HEADROOM, "selection_by_outcome": "NONE",
        "evidence_freeze": ml02.EVIDENCE_FREEZE, "versions": l07.versions(),
        "sources": sources()}))


def open_run(spec, preflight, run_dir, private_dir, **extra):
    """Create both directories with LOCK.json and a copy of the preflight; returns the digest."""
    body = {**design(spec), "preflight_sha256": e0._sha256(preflight), **extra}
    run_dir.mkdir()
    private_dir.mkdir(mode=0o700)
    (private_dir / ".gitignore").write_text("*\n")
    with open(run_dir / PREFLIGHT_FILE, "xb") as file:
        file.write(preflight)
    return ml02.write_json(run_dir / ml02.LOCK, body)


def read_lock(run_dir, digest, now):
    """(Spec, lock) of a main design, if the file has this digest and this code gives it again."""
    data = (run_dir / ml02.LOCK).read_bytes()
    l12._match("lock sha256", e0._sha256(data), digest)
    lock = json.loads(data)
    l12._match("lock tier", lock.get("tier") in LADDER, True)
    spec = spec_for(lock["tier"])
    for name, value in design(spec).items():
        l12._match(f"lock {name}", lock.get(name), value)
    check_preflight((run_dir / PREFLIGHT_FILE).read_bytes(), lock["preflight_sha256"], now)
    return spec, lock


def null_rows(spec, role, n):
    """Raw CLEAN rows (n, 64) of PRETRAIN, PRE_DEV or CENTER_FIT, as ml05.null_rows draws them."""
    world = d0.make_world(e0.SEED, spec.world)
    return d0.sample_rows(world, generator_role(role), n, replicate=bases_of(spec, role)[0])


def train_rows(spec):
    """{role: rows} that every arm is fitted and logged on."""
    return {PRETRAIN: null_rows(spec, PRETRAIN, spec.recipe.n_pretrain),
            PRE_DEV: null_rows(spec, PRE_DEV, spec.recipe.n_pre_dev)}


def center_of(spec):
    """Reflection center (64,) of every odd code."""
    return null_rows(spec, ml05.CENTER_FIT, ml05.CENTER_ROWS).mean(axis=0)


def initial_decoder(spec):
    """Digest of the initial decoder, which must be equal with and without a variance head."""
    found = set()
    for stochastic in (False, True):
        generator = a0.initial_generator(ml05.TRAIN_SEED, spec.world, INIT)
        state = ml05.Autoencoder(
            generator, stochastic=stochastic, **spec.architecture).state_dict()
        found.add(a0.state_sha256(
            {name: part for name, part in state.items() if name.startswith("decoder.")}))
    l12._match("number of initial decoders", len(found), 1)
    return found.pop()


def _plain(value):
    """Nested value with None in place of a nonfinite number, as strict JSON needs it."""
    if isinstance(value, dict):
        return {name: _plain(part) for name, part in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(part) for part in value]
    return None if isinstance(value, float) and not math.isfinite(value) else value


def fit_run(spec, lock_sha256, *, device, run_dir, private_dir):
    """Fit every arm once for the whole budget and write one record with logs and work."""
    started, output, folder = time.perf_counter(), run_dir / FIT_FILE, private_dir / STATES
    e0._check_new(output)
    folder.mkdir(mode=0o700)
    rows, found, fits = train_rows(spec), {}, {}
    for arm in ARMS:
        found[arm] = part = ml05.fit_matched(
            arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
            seed=ml05.TRAIN_SEED, world_id=spec.world, recipe=spec.recipe,
            architecture=spec.architecture, device=device, init_id=INIT)
        fit = part.fit
        fits[arm] = {
            "status": fit.status, "updates": fit.updates, "budget": fit.budget,
            "wall_seconds": fit.wall_seconds, "digests": part.digests,
            "operations": part.operations, "log": _plain(getattr(part, "log", ())),
            "scores": _plain([asdict(score) for score in fit.scores])}
        if fit.checkpoint is not None:
            path, sizes = folder / f"{arm}.pt", Counter()
            j1.save_checkpoint(fit.checkpoint, path)
            for name, tensor in fit.checkpoint.state.items():
                sizes[name.split(".")[0]] += tensor.numel()
            fits[arm].update(file_sha256=e0._sha256(path.read_bytes()), state_entries=sizes)
        print(f"{arm} fit={fit.status}", flush=True)
    complete = all(fits[arm]["status"] == COMPLETE for arm in REQUIRED)
    record = {
        "schema": SCHEMA, "lock_sha256": lock_sha256, "world_id": spec.world, "fits": fits,
        "status": COMPLETE if complete else FIT_INCOMPLETE,
        "control": ml05.penalty_control(found[ml05.STOCHASTIC_AE]),
        "center_sha256": array_sha256(center_of(spec)),
        "initial_decoder_sha256": initial_decoder(spec),
        "usage": l07.measure_usage(started, str(device))}
    ml02.write_json(output, record)
    return record


def load_fits(spec, lock_sha256, rows, run_dir, private_dir):
    """(record, {arm: fit}) read back; a missing arm or a state of another source raises."""
    if not (run_dir / FIT_FILE).is_file():
        raise ValueError("inference is gated, stage fit has no record")
    record = json.loads((run_dir / FIT_FILE).read_text())
    l12._match("fit record identity", [record.get(name) for name in (
        "schema", "lock_sha256", "world_id")], [SCHEMA, lock_sha256, spec.world])
    missing = [arm for arm in REQUIRED
               if record["fits"].get(arm, {}).get("status") != COMPLETE]
    if missing:
        raise ValueError(f"inference is gated, missing arms: {', '.join(missing)}")
    l12._match("fitted arms", sorted(record["fits"]), sorted(ARMS))
    l12._match("initial decoder", record["initial_decoder_sha256"], initial_decoder(spec))
    generator = a0.initial_generator(ml05.TRAIN_SEED, spec.world, INIT)
    initial = a0._random_encoder(generator, spec.architecture).state_dict()
    pretrain = array_sha256(rows[PRETRAIN])
    normalizer = m0.fit_normalizer(rows[PRETRAIN], PRETRAIN)
    shared = dict(zip(SHARED, (
        pretrain, pretrain, array_sha256(rows[PRE_DEV]), a0.state_sha256(initial))))
    moments, fits = l12.pair_sha256(normalizer.mean, normalizer.scale), {}
    for arm, fields in record["fits"].items():
        digests, checkpoint = fields["digests"], None
        l12._match(f"{arm} shared inputs", {name: digests.get(name) for name in SHARED}, shared)
        if fields["status"] == COMPLETE:
            path = l12._regular(private_dir / STATES, f"{arm}.pt")
            l12._match(f"{arm} file", e0._sha256(path.read_bytes()), fields["file_sha256"])
            checkpoint = j1.load_checkpoint(path)
            own = {} if arm == JEPA else {"stochastic": ml05.KL_WEIGHT[arm] is not None}
            l12._match(f"{arm} budget and architecture",
                       (checkpoint.epoch, checkpoint.update, checkpoint.architecture),
                       (spec.recipe.epochs, spec.recipe.updates, {**spec.architecture, **own}))
            found = checkpoint.normalizer
            l12._match(f"{arm} state", a0.state_sha256(checkpoint.state), digests["checkpoint"])
            l12._match(f"{arm} normalizer", l12.pair_sha256(found.mean, found.scale), moments)
        fit = j1.FitResult(fields["status"], checkpoint, (), fields["updates"], fields["budget"],
                           fields["wall_seconds"])
        fits[arm] = ml05.AutoencoderFit(
            arm, INIT, fit, digests, fields["operations"], tuple(fields["log"]))
    return record, fits


def encode(views, center, paths, arms):
    """({arm: (base, tick, 8) codes}, {arm: largest code of its view by column}) of raw paths."""
    codes, sizes, read = {}, {}, {}
    for arm in arms:
        kind, view = arm.split("_", 1)
        if view not in read:
            read[view] = ml05.encode_paths(views[view], paths, center)
        codes[arm], sizes[arm] = read[view][0][kind], read[view][1]
    return codes, sizes


def fit_norm(spec, views, center):
    """({arm: b02.Fit}, rows) from CLEAN NORM; a constant column withholds the arm, not itself."""
    world = d0.make_world(e0.SEED, spec.world)
    paths = ml05.draw_paths(world, NORM, CLEAN, bases_of(spec, NORM))
    arms = [arm for arm in dict.fromkeys(arm for pair in PAIRS for arm in pair)
            if arm.split("_", 1)[1] in views]
    codes, sizes = encode(views, center, paths, arms)
    fits, rows = {}, []
    for arm in arms:
        found = codes[arm].reshape(-1, b01.WIDTH)
        if arm.startswith(ml05.RAW):
            fit = b02.fit_geometry(found, role=NORM)
        else:
            fit = tg.fit_zero(codes[arm], sizes[arm])
        usable = fit.status == COMPLETE and bool(fit.reference.active.all())
        if usable:
            fits[arm] = fit
        rank, effective = j1.embedding_rank(found)
        rows.append({
            "arm": arm, "status": COMPLETE if usable else COLLAPSED,
            "n_active": int(fit.reference.active.sum()), "rank": rank,
            "effective_rank": effective, "norm_sd": found.std(axis=0).tolist(),
            "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL) if usable else None})
    return fits, rows


def describe_codes(views, rows):
    """{view: variances, active units and ranks} of the deployed codes of PRE_DEV rows."""
    found = {}
    for name, view in views.items():
        codes = view(rows)
        spread, (rank, effective) = codes.var(axis=0), j1.embedding_rank(codes)
        found[name] = {
            "state_sha256": view.state_sha256, "code_variance": spread.tolist(),
            "active_units": int((spread > ml05.ACTIVE_FLOOR).sum()), "rank": rank,
            "effective_rank": effective}
    return found


def prepare(spec, lock_sha256, *, device, run_dir, private_dir, price_control=False):
    """(Job, NORM rows, code record) once the fits pass the gate; no CAL, HOLD or ALT row.

    price_control adds the zero-weight arm whatever its rule says, for timings only.
    """
    rows = train_rows(spec)
    record, fits = load_fits(spec, lock_sha256, rows, run_dir, private_dir)
    center, control = center_of(spec), ml05.penalty_control(fits[ml05.STOCHASTIC_AE])
    l12._match("center and control", (array_sha256(center), control),
               (record["center_sha256"], record["control"]))
    views = ml05.frozen_views(fits, rows[PRETRAIN], device=device)
    if price_control:
        views[ml05.NAMES[ml05.STOCHASTIC_AE]] = ml05.frozen_view(
            ml05.STOCHASTIC_AE, fits[ml05.STOCHASTIC_AE].fit.checkpoint, device=device)
    transforms, norm = fit_norm(spec, views, center)
    world = d0.make_world(e0.SEED, spec.world)
    job = Job(spec, world, d0.make_target(world, d0.MEAN, b01.KL), center, views, control,
              transforms)
    return job, norm, describe_codes(views, rows[PRE_DEV])


def page_scores(arm, fit, codes):
    """(base, 180) Page scores, zero before tick 65 and NaN from a failed tick on."""
    scores = b03.score(kernels.DIAGONAL, fit, b02.diagonal(fit, codes))
    early, scored = scores[:, :ml05.FIRST_SCORE - 1], scores[:, ml05.FIRST_SCORE - 1:]
    if scores.shape[1] != TICKS or (early > 0.0).any() or np.isinf(scored).any():
        raise ValueError(f"{arm} needs scores from tick {ml05.FIRST_SCORE} to {TICKS} only")
    return scores


def check_causal(job):
    """Raise if rows after tick 65, 80 or 144 change a score up to that tick in any arm."""
    paths = ml05.draw_paths(job.world, NORM, CLEAN, bases_of(job.spec, NORM)[:2])
    whole = encode(job.views, job.center, paths, job.fits)[0]
    for lead in (ml05.FIRST_SCORE, FIRST - 1, LAST):
        later = paths.copy()
        later[:, lead:] = 1.0 - 2.0 * later[:, lead:]
        codes = encode(job.views, job.center, later, job.fits)[0]
        for arm, fit in job.fits.items():
            scores = [page_scores(arm, fit, part[arm])[:, :lead] for part in (whole, codes)]
            if not np.array_equal(*scores):
                raise ValueError(f"{arm} reads rows after tick {lead}")


def score_chunk(job, role, bases):
    """{(arm, condition, change): (base, 180) scores} of a few bases of one role.

    ALT has each changed path and its unchanged twin. Both must agree outside ticks 81 to 144, and
    all places of a role have equal scores through tick 80.
    """
    found, early, outside = {}, {}, {}
    for condition, change in product(STRATA, (CHANGED, TWIN) if role == ALT else (NULL,)):
        paths = ml05.draw_paths(job.world, role, condition, bases,
                                job.target if role == ALT else None, twin=change == TWIN)
        rest = np.delete(paths, np.s_[FIRST - 1:LAST], axis=1)
        if not np.array_equal(rest, outside.setdefault(condition, rest)):
            raise ValueError(f"{role} {condition} differs from its twin outside the episode")
        codes = encode(job.views, job.center, paths, job.fits)[0]
        for arm, fit in job.fits.items():
            scores = found[arm, condition, change] = page_scores(arm, fit, codes[arm])
            prefix = scores[:, :FIRST - 1]
            if not np.array_equal(prefix, early.setdefault(arm, prefix), equal_nan=True):
                raise ValueError(f"{role} {arm} scores differ before tick {FIRST}")
    return found


def stream(job, role, read):
    """{(arm, condition, change): read(arm, scores) of every base} of one role, by chunk."""
    bases, parts = bases_of(job.spec, role), {}
    for start in range(0, len(bases), job.spec.chunk):
        scored = score_chunk(job, role, bases[start:start + job.spec.chunk])
        for place, scores in scored.items():
            parts.setdefault(place, []).append(read(place[0], scores))
    return {place: np.concatenate(part) for place, part in parts.items()}


def path_maxima(arm, scores):
    """Whole-path maximum over windows and ticks; an invalid CAL path raises."""
    found = scores.max(axis=1)
    if not np.isfinite(found).all():
        raise ValueError(f"{arm} has an invalid CAL path")
    return found


def rank_cut(arm, maxima, bases):
    """Composite strict Threshold of one arm over 180 ticks from {condition: maxima}."""
    cut = monitor.calibrate(maxima, np.array(bases), role=CAL, alpha=ALPHA, ticks=TICKS)
    if not min(cut.stratum_boundaries.values()) > 0.0:
        raise ValueError(f"{arm} needs a positive cut, as scores are zero before tick 65")
    return cut


def cut_fields(arm, cut):
    """Record of one cut; k is the number of CAL ranks at or above each condition cut."""
    k = round(cut.rank_level * (cut.n_base + 1))
    return {"arm": arm, "boundary": float(cut.boundary), "binding": list(cut.binding),
            "stratum_boundaries": {name: float(own)
                                   for name, own in cut.stratum_boundaries.items()},
            "n_cal": cut.n_base, "k": k, "ascending_rank": cut.n_base + 1 - k,
            "marginal_bound_per_stratum": k / (cut.n_base + 1), "ticks": cut.ticks}


def partition(hits):
    """Exhaustive masks of first alarms by their place against ticks 81 to 144."""
    hits = monitor._checked_hits(hits, TICKS)
    parts = {"prealarm": (hits > 0) & (hits < FIRST), "useful": (hits >= FIRST) & (hits <= LAST),
             "late": hits > LAST, "miss": hits == monitor.NO_ALARM,
             "invalid": hits == monitor.INVALID}
    l12._match("partitioned bases", int(sum(part.sum() for part in parts.values())), len(hits))
    return parts


def outcome(hits, twin):
    """Partition and L64 of one arm beside the unchanged twin of every base."""
    parts, other = partition(hits), partition(twin)
    fields = {"n_base": len(hits),
              **{f"n_{name}": int(part.sum()) for name, part in parts.items()},
              **{f"twin_n_{name}": int(part.sum()) for name, part in other.items()}}
    if parts["invalid"].any() or other["invalid"].any():
        return {**fields, "status": ml02.WITHHELD}
    loss, reference = ml05.useful_loss(hits), ml05.useful_loss(twin)
    return {**fields, "status": COMPLETE, "p_useful": float(parts["useful"].mean()),
            "L64": ml02.paired_mean(loss), "twin_L64": ml02.paired_mean(loss - reference),
            "twin_useful": ml02.table(parts["useful"], other["useful"])}


def alt_contrast(left, right):
    """Useful rates, L64 and timing of two arms on one ordered cohort, left minus right."""
    parts = partition(left), partition(right)
    if any(part["invalid"].any() for part in parts):
        return {"status": ml02.WITHHELD, "n_pairs": len(left)}
    useful = ml02.table(parts[0]["useful"], parts[1]["useful"])
    both, net = parts[0]["useful"] & parts[1]["useful"], useful["left_only"] - useful["right_only"]
    return {"status": COMPLETE, "n_pairs": len(left), "useful": useful, "net_useful": net,
            "useful_difference": net / len(left),
            "L64": ml02.paired_mean(ml05.useful_loss(left) - ml05.useful_loss(right)),
            "both_useful_timing": float((left - right)[both].mean()) if both.any() else None}


def reading_role(pair, condition):
    """Role of one contrast row, fixed before any row is drawn."""
    if pair == ml05.PRIMARY_PAIR:
        return "PRIMARY" if condition == PRIVATE_SCALE_X2 else "COMPANION"
    return "CONTROL" if pair in ml05.CONTROL_PAIRS else "SECONDARY"


def contrast_rows(arms, read, hits, change):
    """read(left, right) of every condition and pair of scored arms; no row is filtered."""
    return [{"condition": condition, "left": pair[0], "right": pair[1],
             "reading_role": reading_role(pair, condition),
             **read(*(hits[arm, condition, change] for arm in pair))}
            for condition, pair in product(STRATA, PAIRS) if set(pair) <= set(arms)]


def beside_risk(rows, hold):
    """ALT contrasts with the paired HOLD risks of both conditions and any caveat."""
    risks, joined = {}, []
    for row in hold:
        risks.setdefault((row["left"], row["right"]), {})[row["condition"]] = {
            name: row.get(name) for name in ml01p.RISK}
    for row in rows:
        found = risks[row["left"], row["right"]]
        valid = all(part["status"] == COMPLETE for part in (*found.values(), row))
        met = valid and all(part["reading"] == ml01p.EQUIVALENT for part in found.values())
        statement, caveat = (DESCRIPTIVE, None) if met else (
            NO_ORDERING, CAVEAT) if valid else (ml02.WITHHELD, INVALID_CAVEAT)
        joined.append({**row, "hold_risk": found, "risk_criterion_met": met,
                       "statement": statement, "caveat": caveat})
    return joined


def run_final(spec, lock_sha256, *, device, run_dir, private_dir):
    """NORM, CAL, the frozen cuts, HOLD, then ALT with its twin, once the fits pass the gate."""
    marks = [time.perf_counter()]
    outputs = {stage: run_dir / f"{stage}.json" for stage in (NORM, CAL, HOLD, ALT)}
    for path in outputs.values():
        e0._check_new(path)

    def publish(stage, arrays, **body):
        """Save the arrays of one stage, then its record; returns the record digest."""
        marks.append(time.perf_counter())
        path = private_dir / f"{stage}.npz"
        with open(path, "xb") as file:
            np.savez(file, **{"-".join(place): values for place, values in arrays.items()})
        return ml02.write_json(outputs[stage], {
            "schema": SCHEMA, "stage": stage, "tier": spec.tier, "world_id": spec.world,
            "scope": "DESCRIPTIVE" if spec.final else EXCLUDED, "lock_sha256": lock_sha256,
            "seconds": marks[-1] - marks[-2], "private_sha256": e0._sha256(path.read_bytes()),
            "usage": l07.measure_usage(marks[0], str(device)), **body})

    job, norm, codes = prepare(
        spec, lock_sha256, device=device, run_dir=run_dir, private_dir=private_dir)
    withheld = [pair for pair in PAIRS if not set(pair) <= set(job.fits)]
    norm_sha256 = publish(NORM, {}, arms=norm, codes=codes, control=job.control,
                          withheld_pairs=withheld)
    lost = [arm for arm in ml05.PRIMARY_PAIR if arm not in job.fits]
    if lost:
        raise ValueError(f"primary arm with a constant NORM column: {', '.join(lost)}")
    check_causal(job)
    maxima, bases = stream(job, CAL, path_maxima), bases_of(spec, CAL)
    cuts = {arm: rank_cut(arm, {condition: maxima[arm, condition, NULL] for condition in STRATA},
                          bases) for arm in job.fits}
    rows = [cut_fields(arm, cut) for arm, cut in cuts.items()]
    cal = publish(CAL, maxima, norm_sha256=norm_sha256, cuts=rows)
    data = outputs[CAL].read_bytes()
    l12._match("CAL record sha256", e0._sha256(data), cal)
    l12._match("cuts read back", json.loads(data)["cuts"], rows)

    def read(arm, scores):
        """First alarms at the frozen cut of one arm."""
        return monitor.first_alarms(scores, cuts[arm])

    hits = stream(job, HOLD, read)
    hold = contrast_rows(job.fits, ml02.hold_contrast, hits, NULL)
    hold_sha256 = publish(HOLD, hits, cal_sha256=cal, contrasts=hold, arms=[
        {"arm": arm, "condition": condition, **ml02.hold_fields(found)}
        for (arm, condition, _), found in hits.items()])
    hits = stream(job, ALT, read)
    rows = beside_risk(contrast_rows(job.fits, alt_contrast, hits, CHANGED), hold)
    publish(ALT, hits, cal_sha256=cal, hold_sha256=hold_sha256, contrasts=rows, arms=[
        {"arm": arm, "condition": condition,
         **outcome(hits[arm, condition, CHANGED], hits[arm, condition, TWIN])}
        for arm, condition in product(job.fits, STRATA)])
    return rows


def run_canary(spec, preflight, *, device, run_dir, private_dir):
    """Fit every arm of the excluded world, then time one warm chunk of CAL and of ALT."""
    places = {"device": device, "run_dir": run_dir, "private_dir": private_dir}
    digest, started = open_run(spec, preflight, run_dir, private_dir), time.perf_counter()
    fits = fit_run(spec, digest, **places)["fits"]
    l12._match("canary fits", {fit["status"] for fit in fits.values()}, {COMPLETE})
    marks, seconds = [time.perf_counter()], {}
    job = prepare(spec, digest, price_control=True, **places)[0]
    check_causal(job)
    marks.append(time.perf_counter())
    for role in (CAL, ALT):
        bases = bases_of(spec, role)
        score_chunk(job, role, bases[:spec.chunk])
        begun = time.perf_counter()
        score_chunk(job, role, bases[spec.chunk:2 * spec.chunk])
        seconds[role] = time.perf_counter() - begun
    body = {
        "schema": SCHEMA, "status": COSTS_ONLY, "lock_sha256": digest, "device": str(device),
        "preflight_sha256": e0._sha256(preflight),
        "device_name": torch.cuda.get_device_name(device) if str(device) != "cpu" else "cpu",
        "torch_threads": torch.get_num_threads(), "fit_seconds": marks[0] - started,
        "arm_fit_seconds": {arm: fit["wall_seconds"] for arm, fit in fits.items()},
        "setup_seconds": marks[1] - marks[0], "chunk_bases": spec.chunk, "chunk_seconds": seconds,
        "n_scored_arms": len(job.fits), "usage": l07.measure_usage(started, str(device)),
        "versions": l07.versions(), "sources": sources()}
    ml02.write_json(run_dir / ml02.CANARY_FILE, body)
    return body


def project(canary, spec):
    """Derived seconds of a tier, linear in the measured fit, setup and chunks."""
    chunks = {role: math.ceil(spec.counts[role] / canary["chunk_bases"])
              for role in (CAL, HOLD, ALT)}
    final = (canary["setup_seconds"] + canary["chunk_seconds"][ALT] * chunks[ALT]
             + canary["chunk_seconds"][CAL] * (chunks[CAL] + chunks[HOLD]))
    return {"fit_seconds": canary["fit_seconds"], "final_seconds": final,
            "total_seconds": canary["fit_seconds"] + final}


def choose_tier(canary, available):
    """(Spec, steps): the first tier of LADDER that the time allows, read from costs alone."""
    steps = []
    for tier in LADDER:
        projection = project(canary, spec_for(tier))
        steps.append({"tier": tier, "projection": projection,
                      "affordable": HEADROOM * projection["total_seconds"] <= available})
    chosen = [step["tier"] for step in steps if step["affordable"]]
    if not chosen:
        raise ValueError(f"no tier fits {available:.0f} seconds: {steps}")
    return spec_for(chosen[0]), steps


def seconds_left(now):
    """Seconds from a POSIX time to the evidence freeze; raises once it has passed."""
    left = datetime.fromisoformat(ml02.EVIDENCE_FREEZE).timestamp() - now
    if not left > 0.0:
        raise ValueError("the evidence freeze has passed")
    return left


def lock_run(args, preflight, now):
    """Freeze the chosen tier from an excluded canary of this code; returns the lock digest."""
    data = args.canary.read_bytes()
    canary, available = json.loads(data), min(args.budget_seconds, seconds_left(now))
    expected = {"schema": SCHEMA, "status": COSTS_ONLY, "versions": l07.versions(),
                "preflight_sha256": e0._sha256(preflight), "sources": sources()}
    for name, value in expected.items():
        l12._match(f"canary {name}", canary.get(name), value)
    spec, steps = choose_tier(canary, available)
    return open_run(spec, preflight, args.run_dir, args.private_dir, device=canary["device"],
                    canary_sha256=e0._sha256(data), available_seconds=available, steps=steps)


def _parser():
    """Command line of the five stages."""
    parser = argparse.ArgumentParser(description="ML05 autoencoder codes at one Page policy")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("smoke", "canary", "lock", "fit", "final"):
        options = stages.add_parser(stage)
        options.add_argument("--run-dir", type=Path, required=True, help="directory of records")
        options.add_argument("--private-dir", type=Path, required=True,
                             help="states and arrays, outside the repository")
        if stage in ("smoke", "canary", "lock"):
            options.add_argument("--preflight", type=Path, required=True, help="see above")
            options.add_argument("--preflight-sha256", required=True, help="its recorded digest")
        if stage in ("smoke", "canary"):
            options.add_argument("--limit-seconds", type=float, default=1800.0)
        if stage == "lock":
            options.add_argument("--canary", type=Path, required=True, help="CANARY.json")
            options.add_argument("--budget-seconds", type=float, required=True)
        if stage in ("canary", "fit", "final"):
            options.add_argument("--device", required=True, help="cpu or cuda:0, no fallback")
        if stage in ("fit", "final"):
            options.add_argument("--lock-sha256", required=True, help="SHA-256 of LOCK.json")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, now = parser.parse_args(argv), time.time()
    places = {"run_dir": args.run_dir, "private_dir": args.private_dir}
    if args.stage in ("smoke", "canary", "lock"):
        tp.check_places(parser, args.run_dir, args.private_dir)
        preflight = args.preflight.read_bytes()
        check_preflight(preflight, args.preflight_sha256, now)
        if args.stage == "lock":
            print(f"{ml02.LOCK} sha256={lock_run(args, preflight, now)}")
            return 0
        with l07.deadline(args.limit_seconds):
            if args.stage == "canary":
                device = str(j1.resolve_device(args.device))
                run_canary(CANARY, preflight, device=device, **places)
                return 0
            digest = open_run(SMOKE, preflight, **places)
            fit_run(SMOKE, digest, device="cpu", **places)
            run_final(SMOKE, digest, device="cpu", **places)
        return 0
    spec, lock = read_lock(args.run_dir, args.lock_sha256, now)
    places["device"] = str(j1.resolve_device(args.device))
    l12._match("device", places["device"], lock["device"])
    with l07.deadline(min(lock["available_seconds"], seconds_left(now))):
        if args.stage == "fit":
            record = fit_run(spec, args.lock_sha256, **places)
            return 0 if record["status"] == COMPLETE else 1
        rows = run_final(spec, args.lock_sha256, **places)
    for row in rows:
        if row["reading_role"] in ("PRIMARY", "COMPANION"):
            print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
