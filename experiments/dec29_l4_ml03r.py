"""ML03-R raw against odd codes of one sealed JEPA8, without a tangent or its gate.

CLI: python -m experiments.dec29_l4_ml03r STAGE
    preflight  band, roles and sources that already name one of its replicates; draws nothing
    synthetic  toy views through every stage in a temporary directory, on the CPU
    lock       SOURCE OUT --source-lock-sha256 HEX --cell NAME --cell-sha256 HEX --counts NAME
               --device DEVICE: verify the sealed state and write LOCK.json; draws no new role
    run        SOURCE OUT --lock-sha256 HEX: NORM, probes, CAL, the frozen cuts, HOLD, then ALT
SOURCE is --source-run-dir DIR --source-private-dir DIR, the directories of an ML02 run. OUT is
--run-dir DIR --private-dir DIR, both new at stage lock. Nothing is trained or overwritten.

Codes: RAW is phi(x) - phi(c) and ODD is (phi(x) - phi(2c - x)) / 2, for one frozen phi and its
FIT1024 center c. RAW minus ODD is the even part of phi about c. An affine phi has none, so the
PCA8 of the same PRETRAIN rows is a witness whose two codes must agree at every row.

Recipes: COMMON_ZERO, the primary, divides both codes by the NORM population SD of ODD and keeps
latent center zero. OWN_NORM_MEAN then subtracts the NORM mean of each code and is secondary.

Lineage: the ML02 lock, cell record, checkpoint, PRETRAIN rows, readout and center must have
their recorded digests. The status of the cell is copied and not required, as a withheld tangent
says nothing about these two codes. No derivative is computed or read.

Clock and cuts are those of ML02: 375 ticks, first score at tick 65, change at ticks 126 to 189,
sign +1, and per arm the larger of its CLEAN and X2 strict rank cuts at 0.05. L125 and L64 count
the delay of a useful alarm from 1 and are 125 or 64 for every other valid path.

Probes: two independent CLEAN or X2 null samples, at ticks 126 to 375. Linear access needs the
contract of the generator: rows observed as the linear source gives them, its CLEAN covariance and
a pure MEAN target. X2 or nonlinear rows have no score here, whatever their moments, so access is
withheld. The mean response to the finite target shift and the null covariance are always
reported, and are no Fisher information. A gain or a score moment is first averaged within its
path, so each has one value per independent base, and RAW and ODD are paired on the same bases.

Ranks: numerical rank counts centered singular values above RANK_RTOL of the largest, as the ML03
probes do. Effective rank is the participation ratio, not the exponential of the entropy.

Streams: BAND as a whole may meet no declared band, and no other local source may have a literal
in it. Edges of unimported bands are products, as sibling modules scan for literals of theirs.

Reading: differences are RAW minus ODD on shared bases, conditional on one world, fit, center,
NORM and CAL. Cells of one world share every base here, so their runs are not independent. Equal
nominal risk is no equal attained risk, so paired HOLD risks stand beside every loss.
"""
import argparse
import json
import math
import re
import tempfile
import time
from datetime import datetime
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml02 as ml02
from experiments import dec29_l4_ml03 as ml
from experiments import dec29_l4_ml04 as ml04
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import JEPA, array_sha256

SCHEMA, WORK, LOCK = "DEC29_ML03R_V1", "ML03-R", "LOCK.json"
BAND = range(18800000, 18900000)
EXCLUDED = {
    "ML02": ml02.BAND, "ML01-P": range(186 * 10 ** 5, 187 * 10 ** 5), "ML04": ml04.BAND,
    "F28-L14": ml02.F28_L14_REGION, "F28-L04": l04.BAND, "R29-L02": tp.BAND,
    **{f"R29-L07 {world}": band for world, band in l07.BANDS.items()}}
LITERAL = re.compile(r"(?<![\w.])\d+(?:_\d+)*(?!\w|\.\d)")
OWN_FILES = ("dec29_l4_ml03r.py", "test_dec29_l4_ml03r.py")
ENCODER, WITNESS = VIEWS = (JEPA, tp.PCA)
RAW, ODD = KINDS = (ml.RAW, ml.ODD)
COMMON_ZERO, OWN_MEAN = RECIPES = ("COMMON_ZERO", "OWN_NORM_MEAN")
PREFIX, PROBE_FIT, PROBE_CHECK, GEOMETRY = "PREFIX", "PROBE_FIT", "PROBE_CHECK", "GEOMETRY"
OFFSETS = {
    PREFIX: 40, NORM: 100, PROBE_FIT: 200, PROBE_CHECK: 300, CAL: 1000, HOLD: 10000, ALT: 20000}
EPISODE, VERIFIED_BY = ml.Episode(), "D0_LINEAR_SOURCE_MEAN_TARGET"
OUTSIDE_CONTRACT = "WITHHELD_OUTSIDE_GENERATOR_CONTRACT"
SCORE_MISFIT = "WITHHELD_SCORE_CHECK_FAILED"
BASE_UNIT = "PATH_MEAN_PER_INDEPENDENT_BASE"
NUMERICAL_RANK = "CENTERED_SINGULAR_VALUES_ABOVE_RANK_RTOL_OF_THE_LARGEST"
EFFECTIVE_RANK = "PARTICIPATION_RATIO_OF_THE_COVARIANCE_SPECTRUM"


class Arm(NamedTuple):
    """One scored code: a view, the recipe of its units, and RAW or ODD."""
    view: str
    recipe: str
    kind: str

    @property
    def name(self):
        """Label of its rows and private arrays."""
        return f"{self.view}-{self.recipe}-{self.kind}"


class Size(NamedTuple):
    """One run type: its streams, bases per role and chunk; final uses the CAL and HOLD keys."""
    name: str
    firsts: dict
    counts: dict
    chunk: int
    final: bool


class Inputs(NamedTuple):
    """Both frozen views, their codes of the common input center, and the verified digests."""
    views: dict
    origins: dict
    center: np.ndarray
    identity: dict


class Study(NamedTuple):
    """Everything fixed before CAL; transforms maps an Arm to its latent center and scale."""
    size: Size
    plan: ic.Plan
    inputs: Inputs
    transforms: dict


ARMS = tuple(Arm(*place) for place in product(VIEWS, RECIPES, KINDS))


def _counts(n_norm, n_probe, n_cal, n_hold, n_alt):
    return {PREFIX: 2, NORM: n_norm, PROBE_FIT: n_probe, PROBE_CHECK: n_probe, CAL: n_cal,
            HOLD: n_hold, ALT: n_alt}


def size_for(counts_name):
    """Main run in either ML02 world at one declared ML02 count of bases."""
    return Size(counts_name, {151: BAND.start, 152: BAND.start + 25000},
                _counts(32, 16, *ml02.COUNTS[counts_name]), 32, True)


SMOKE = Size("SMOKE", {l07.SMOKE_WORLD: BAND.start + 50000}, _counts(4, 16, 20, 4, 4), 4, False)


def plan_for(size, world):
    """ic.Plan of every role; only a main run uses the CAL and HOLD generators."""
    kinds = {NORM: NORM, ALT: ALT, **({CAL: CAL, HOLD: HOLD} if size.final else {})}
    return ic.Plan(size.name, world, {
        role: b01.Key(kinds.get(role, DIAG), size.firsts[world] + OFFSETS[role], n_base)
        for role, n_base in size.counts.items()})


def excluded():
    """{name: [first, stop]} of every declared band."""
    return {name: [band.start, band.stop] for name, band in EXCLUDED.items()}


def band_clashes(band):
    """Names of the declared bands that share a replicate with one half-open band."""
    return [name for name, other in EXCLUDED.items()
            if max(band.start, other.start) < min(band.stop, other.stop)]


def check_streams(size):
    """Raise if BAND meets a declared band, two roles share a replicate or one leaves BAND."""
    l12._match("declared bands that meet the ML03-R band", band_clashes(BAND), [])
    used = [base for world in size.firsts for plan in [plan_for(size, world)]
            for role in plan.keys for base in ml02.bases_of(plan, role)]
    l12._match("number of distinct replicates", len(set(used)), len(used))
    outside = [base for base in used if base not in BAND]
    l12._match("replicates outside the ML03-R band", outside, [])


def band_users(root=tp.ROOT):
    """Other Python sources under root that have an integer literal in BAND."""
    return sorted(
        path.name for folder in ("experiments", "tests") for path in (root / folder).rglob("*.py")
        if path.name not in OWN_FILES and any(
            int(text) in BAND for text in LITERAL.findall(path.read_text(encoding="utf-8"))))


def sources():
    """SHA-256 of the ML02 sources, ML03 and this module."""
    return {**ml02.sources(), **{Path(name).name: e0._sha256(Path(name).read_bytes())
                                 for name in (ml.__file__, __file__)}}


def design(size, source, identity):
    """Every choice fixed before a row of a new role is drawn, as JSON types."""
    check_streams(size)
    plan = plan_for(size, identity["world_id"])
    return json.loads(json.dumps({
        "schema": SCHEMA, "work_item": WORK, "counts_name": size.name, "chunk": size.chunk,
        "question": "RAW_MINUS_ODD_OF_ONE_FROZEN_ENCODER_AT_ONE_CENTER_IN_ODD_UNITS",
        "source": source, "identity": identity, "band": [BAND.start, BAND.stop],
        "excluded": excluded(),
        "streams": {role: ic.identity(key, plan.world_id, TICKS)
                    for role, key in plan.keys.items()},
        "arms": [arm.name for arm in ARMS], "scale": "NORM_POPULATION_SD_OF_ODD",
        "latent_center": {COMMON_ZERO: "ZERO", OWN_MEAN: "NORM_MEAN_OF_EACH_CODE"},
        "primary": {"recipe": COMMON_ZERO, "view": ENCODER, "condition": PRIVATE_SCALE_X2,
                    "loss": "L125", "companions": [CLEAN, "L64"], "delta": "RAW_MINUS_ODD"},
        "probes": {"score": VERIFIED_BY, "score_conditions": [CLEAN], "unit": BASE_UNIT,
                   "numerical_rank": NUMERICAL_RANK, "effective_rank": EFFECTIVE_RANK},
        "clock": {"ticks": TICKS, "first_score_tick": kernels.FIRST_TICK,
                  "first_changed_tick": tp.CASE.first, "last_changed_tick": tp.CASE.last,
                  "sign": 1},
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "alpha": ml02.ALPHA,
        "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "evidence_freeze": ml02.EVIDENCE_FREEZE, "versions": l07.versions(),
        "sources": sources()}))


def make_inputs(encoder, witness, center, **identity):
    """Inputs of two views (n, 64) -> (n, 8) with their codes of the center."""
    views = {ENCODER: encoder, WITNESS: witness}
    at = ic.encode(views, center[None, None], {})
    return Inputs(views, {view: codes[0, 0, 0] for view, codes in at.items()}, center, identity)


def load_sealed(spec, source, *, run_dir, private_dir):
    """Inputs of the JEPA state of one ML02 cell, if every recorded digest is found again.

    The status of the cell is no condition here. PCA8 is fitted on the verified PRETRAIN rows.
    """
    cells, name = {cell.name: cell for cell in spec.cells}, source["cell"]
    l12._match("cell of the ML02 tier", name in cells, True)
    cell, data = cells[name], (run_dir / f"{name}.json").read_bytes()
    l12._match("ML02 cell sha256", e0._sha256(data), source["cell_sha256"])
    record, path = json.loads(data), private_dir / name / f"{ENCODER}.pt"
    fit = record["fits"][ENCODER]
    digests = fit["digests"]
    l12._match("ML02 cell identity", [record[field] for field in ("schema", "lock_sha256", "cell")],
               [ml02.SCHEMA, source["lock_sha256"], cell._asdict()])
    l12._match("ML02 JEPA fit", fit["status"], j1.COMPLETE)
    l12._match("ML02 JEPA file", e0._sha256(path.read_bytes()), fit["file_sha256"])
    pretrain = ml02.train_rows(spec, cell)[PRETRAIN]
    l12._match("ML02 PRETRAIN rows", array_sha256(pretrain), digests["pretrain"])
    view = ml02.token_view(ENCODER, path, pretrain, digests["initial_encoder"], source["device"])[0]
    found = {field: view.fields[field] for field in ("state_sha256", "readout_sha256")}
    l12._match("ML02 JEPA state and readout", found, {
        "state_sha256": digests["checkpoint"], "readout_sha256": fit.get("readout_sha256")})
    center = ml02.center_of(spec, cell.world)
    l12._match("FIT1024 center", array_sha256(center), record["center_sha256"])
    witness = tg.freeze([l12.linear_family(pretrain)], (risk.VIEWS[-1],), {})[WITNESS]
    return make_inputs(
        view, witness, center, world_id=cell.world, ml02_cell_status=record["status"], **found,
        file_sha256=fit["file_sha256"], pretrain_sha256=digests["pretrain"],
        center_sha256=record["center_sha256"],
        witness_state_sha256=witness.fields["state_sha256"])


def encode_codes(inputs, paths):
    """{(view, kind): (base, tick, 8) codes} of raw paths (base, tick, 64), before any scale."""
    codes = {}
    for view, stored in ic.encode(inputs.views, paths, {tp.CENTER: inputs.center}).items():
        codes[view, RAW] = stored[:, 0] - inputs.origins[view]
        codes[view, ODD] = ic.odd(stored, 1)
    return codes


def check_affine(inputs, codes):
    """Raise unless RAW and ODD of the witness agree at every row up to rounding."""
    raw, odd = (codes[WITNESS, kind] for kind in KINDS)
    gap, size = np.abs(raw - odd).max(), np.abs(raw + inputs.origins[WITNESS]).max()
    if not gap <= ic.AFFINE_RTOL * size:
        raise ValueError(f"the affine witness has two codes, gap {gap:.3g} at size {size:.3g}")


def fit_transforms(inputs, codes):
    """{Arm: ml.Transform} of CLEAN NORM codes; a constant ODD column leaves no unit and raises."""
    flat = {place: found.reshape(-1, b01.WIDTH) for place, found in codes.items()}
    transforms = {}
    for arm in ARMS:
        raw, scale = flat[arm.view, RAW], flat[arm.view, ODD].std(axis=0)
        floor = monitor.CONSTANT_RTOL * np.abs(raw + inputs.origins[arm.view]).max(axis=0)
        if not (scale > floor).all():
            raise ValueError(f"{arm.view} {ODD} has a constant column in NORM")
        mean = flat[arm.view, arm.kind].mean(axis=0)
        center = mean if arm.recipe == OWN_MEAN else np.zeros(b01.WIDTH)
        transforms[arm] = ml.Transform(center, scale)
    return transforms


def prepare(size, inputs):
    """Study with the units of one CLEAN NORM sample, if the affine witness holds there."""
    plan = plan_for(size, inputs.identity["world_id"])
    codes = encode_codes(inputs, tp.draw(plan, NORM, CLEAN, ml02.bases_of(plan, NORM)))
    check_affine(inputs, codes)
    return Study(size, plan, inputs, fit_transforms(inputs, codes))


def score_all(study, rows):
    """{Arm: (base, tick) joint Page scores} of raw paths."""
    codes = encode_codes(study.inputs, rows)
    return {arm: ml.score_paths(transform, codes[arm.view, arm.kind], kernels.DIAGONAL)
            for arm, transform in study.transforms.items()}


def check_causal(study):
    """Raise if an arm scores before tick 65, or if changed later rows alter an earlier score."""
    rows = tp.draw(study.plan, PREFIX, CLEAN, ml02.bases_of(study.plan, PREFIX))
    reference = score_all(study, rows)
    for lead in (kernels.FIRST_TICK, ONSET):
        later = rows.copy()
        later[:, lead:] = 1.0 - 2.0 * later[:, lead:]
        for arm, scores in score_all(study, later).items():
            if (scores[:, :kernels.BURN].any()
                    or not np.array_equal(scores[:, :lead], reference[arm][:, :lead])):
                raise ValueError(f"{arm.name} reads later rows or scores too early")


def scan(study, role, read, case=tp.CASE):
    """{(Arm, role, condition): read(arm, scores) of every base} of one role, chunk by chunk.

    Both conditions have equal rows through tick 125 and must have equal scores there.
    """
    bases, parts = ml02.bases_of(study.plan, role), {}
    for start in range(0, len(bases), study.size.chunk):
        early = {}
        for condition in monitor.STRATA:
            rows = tp.draw(study.plan, role, condition, bases[start:start + study.size.chunk], case)
            for arm, scores in score_all(study, rows).items():
                lead = early.setdefault(arm, scores[:, :ONSET])
                if not np.array_equal(scores[:, :ONSET], lead, equal_nan=True):
                    raise ValueError(f"{role} {arm.name} scores differ before the first change")
                parts.setdefault((arm, role, condition), []).append(read(arm, scores))
    return {place: np.concatenate(part) for place, part in parts.items()}


def fits_null(score, paths):
    """Whether a score has the target energy and fits the mean and square of null paths.

    Each path gives one value per moment. Agreement is necessary and establishes no score.
    """
    held, known = score.call(paths), math.isclose(score.energy, 2.0 * b01.KL, rel_tol=1e-9)
    return known and all(
        abs(values.mean() - expected) <= ml.SCORE_SE * ml._standard_error(values)
        for values, expected in (
            (held.mean(axis=1), 0.0), ((held ** 2).mean(axis=1), score.energy)))


def location_score(world, target, condition):
    """Null location score of observed rows along a target, None outside the generator contract.

    Only the CLEAN rows of a linear world are N(0, source covariance), and only a MEAN target moves
    them by a pure mean shift. Moments of rows are no substitute for these facts.
    """
    if world.nonlinear or condition != CLEAN or target.kind != d0.MEAN:
        return None
    shift = d0.target_moments(world, target)[0]
    return ml.gaussian_score(np.zeros(OBS_DIM), d0.source_covariance(world), shift, VERIFIED_BY)


def access_rows(fit, check, score, fit_paths, check_paths):
    """Held-out score energy explained by the codes of one view, at own and at matched rank.

    A gain is averaged within its path, so its mean has one value per independent base.
    """
    flat = {kind: fit[kind].reshape(-1, b01.WIDTH) for kind in KINDS}
    target, held = score.call(fit_paths).reshape(-1), score.call(check_paths)
    matched, table = min(ml.fit_probe(flat[kind], target)[1] for kind in KINDS), []
    shared = {"status": j1.COMPLETE, "n_base": len(held), "unit": BASE_UNIT,
              "energy": score.energy, "verified_by": score.verified_by}
    for rule, rank in (("OWN_RANK", None), ("MATCHED_RANK", matched)):
        gains = {}
        for kind in KINDS:
            probe, kept = ml.fit_probe(flat[kind], target, rank)
            gains[kind] = (held ** 2 - (held - probe(check[kind])) ** 2).mean(axis=1)
            table.append({"record": "ACCESS", "kind": kind, "rank_rule": rule, "rank": kept,
                          **shared, **ml._spread(gains[kind])})
        table.append({"record": "ACCESS_CONTRAST", "left": RAW, "right": ODD, "rank_rule": rule,
                      **shared, **ml._spread(gains[RAW] - gains[ODD])})
    return table


def shape_rows(check, moved):
    """Rank, offset, covariance and finite mean response of both codes of one view."""
    table = []
    for kind, paths in check.items():
        codes, after = (part.reshape(-1, b01.WIDTH) for part in (paths, moved[kind]))
        offset, response = codes.mean(axis=0), (after - codes).mean(axis=0)
        covariance = np.cov(codes.T, bias=True)
        inverse = np.linalg.pinv(covariance, rcond=ml.RANK_RTOL ** 2, hermitian=True)
        spread = np.linalg.svd(codes - offset, compute_uv=False)
        table.append({
            "record": GEOMETRY, "kind": kind, "n_base": len(paths), "n_rows": len(codes),
            "numerical_rank": int((spread > ml.RANK_RTOL * spread[0]).sum()),
            "numerical_rank_rule": NUMERICAL_RANK, "rank_rtol": ml.RANK_RTOL,
            "effective_rank": j1.embedding_rank(codes)[1],
            "effective_rank_formula": EFFECTIVE_RANK, "center_offset": offset.tolist(),
            "center_offset_norm": float(np.linalg.norm(offset)),
            "covariance": covariance.tolist(), "mean_response": response.tolist(),
            "response_norm": float(np.linalg.norm(response)), "response_reading": ml.FINITE,
            "standardized_energy": float(response @ inverse @ response)})
    gap = check[RAW] - check[ODD]
    table.append({"record": "GAP", "left": RAW, "right": ODD,
                  "rms": float(np.sqrt(np.mean(gap ** 2))), "largest": float(np.abs(gap).max())})
    return table


def probe_paths(plan, condition):
    """[FIT, CHECK] null paths (base, tick, 64) at ticks 126 to 375, all rows distinct."""
    paths = []
    for role in (PROBE_FIT, PROBE_CHECK):
        rows = tp.draw(plan, role, condition, ml02.bases_of(plan, role))[:, ONSET:]
        l12._match(f"{role} path shape", rows.shape,
                   (plan.keys[role].n_base, TICKS - ONSET, OBS_DIM))
        paths.append(rows)
    flat = np.concatenate([rows.reshape(-1, OBS_DIM) for rows in paths])
    if len(np.unique(flat, axis=0)) < len(flat):
        raise ValueError("probe rows must be distinct across FIT and CHECK")
    return paths


def geometry(study):
    """Geometry of both views in common units, with linear access where its contract holds."""
    def units(paths):
        """{view: {kind: (base, tick, 8) codes over the ODD scale, about zero}} of raw paths."""
        codes = encode_codes(study.inputs, paths)
        return {view: {
            kind: codes[view, kind] / study.transforms[Arm(view, COMMON_ZERO, kind)].scale
            for kind in KINDS} for view in VIEWS}

    table, plan = [], study.plan
    world, (target, shift) = d0.make_world(e0.SEED, plan.world_id), tg.target_shift(plan)
    for condition in monitor.STRATA:
        paths = probe_paths(plan, condition)
        score, status = location_score(world, target, condition), OUTSIDE_CONTRACT
        if score is not None:
            fitting = all(fits_null(score, part) for part in paths)
            status = j1.COMPLETE if fitting else SCORE_MISFIT
        fit, check, moved = map(units, (*paths, paths[1] + shift))
        for view in VIEWS:
            rows = shape_rows(check[view], moved[view])
            if status == j1.COMPLETE:
                rows += access_rows(fit[view], check[view], score, *paths)
            else:
                rows.append({"record": "ACCESS", "status": status})
            table.extend({"condition": condition, "view": view, **row} for row in rows)
    return table


def reading_role(view, recipe, condition):
    """Role of one contrast row, fixed before any row is drawn."""
    if view == WITNESS:
        return "AFFINE_CONTROL"
    if recipe == OWN_MEAN:
        return "SECONDARY_OWN_NORM_MEAN"
    return "PRIMARY" if condition == PRIVATE_SCALE_X2 else "COMPANION"


def first_hits(values):
    """(base,) integer first alarms of ml.summarize values."""
    return values[:, 0].astype(np.int64)


def arm_rows(role, values, twin=None):
    """Outcome, mean margin over the horizon and over the episode of every arm and condition."""
    table = []
    for place, found in values.items():
        hits = first_hits(found)
        fields = (ml02.hold_fields(hits) if role == HOLD
                  else ml02.outcome(hits, first_hits(twin[place])))
        table.append({
            "arm": place[0].name, "condition": place[2], **fields,
            "mean_margin": ml._mean(found[:, 1]), "mean_episode_margin": ml._mean(found[:, 2])})
    return table


def contrast_rows(role, values):
    """RAW minus ODD of every view, recipe and condition; no row is filtered.

    Margins are those over the horizon in HOLD and over the episode in ALT, each to its own cut.
    """
    compare, column = (ml02.hold_contrast, 1) if role == HOLD else (ml02.alt_contrast, 2)
    table = []
    for condition, view, recipe in product(monitor.STRATA, VIEWS, RECIPES):
        left, right = (values[Arm(view, recipe, kind), role, condition] for kind in KINDS)
        hits, change = [first_hits(part) for part in (left, right)], (left - right)[:, column]
        finite = bool(np.isfinite(change).all())
        table.append({
            "reading_role": reading_role(view, recipe, condition), "condition": condition,
            "view": view, "recipe": recipe, "left": RAW, "right": ODD, **compare(*hits),
            "n_first_hit_differences": int((hits[0] != hits[1]).sum()),
            "margin_change": ml02.paired_mean(change) if finite else None,
            "largest_margin_gap": float(np.abs(change).max()) if finite else None})
    return table


def run_study(size, inputs, lock_sha256, *, run_dir, private_dir):
    """NORM, probes, CAL, the frozen cuts, HOLD, then ALT with its twin; returns ALT contrasts."""
    for stage in (GEOMETRY, CAL, HOLD, ALT):
        e0._check_new(run_dir / f"{stage}.json")

    def publish(stage, arrays, **body):
        """Save the arrays of one stage, then its record; returns the record digest."""
        if arrays:
            body["private_sha256"] = ml02.save_arrays(private_dir / f"{stage}.npz", arrays)
        return ml02.write_json(run_dir / f"{stage}.json", {
            "schema": SCHEMA, "stage": stage, "lock_sha256": lock_sha256,
            "world_id": inputs.identity["world_id"], "counts_name": size.name, **body})

    study = prepare(size, inputs)
    check_causal(study)
    shape = publish(
        GEOMETRY, {}, rows=geometry(study), transforms={
            arm.name: {name: part.tolist() for name, part in transform._asdict().items()}
            for arm, transform in study.transforms.items()})
    maxima = scan(study, CAL, ml02.path_maxima)
    cuts = {arm: ml02.rank_cut(study.plan, CAL, maxima, arm) for arm in ARMS}
    rows = [ml02.cut_fields(arm, CAL, cut) for arm, cut in cuts.items()]
    cal = publish(CAL, maxima, geometry_sha256=shape, cuts=rows)
    stored = json.loads((run_dir / f"{CAL}.json").read_bytes())
    l12._match("cuts read back", stored["cuts"], rows)

    def read(arm, scores):
        """First alarm and margins of one arm at its frozen cut."""
        return ml.summarize(scores, cuts[arm], EPISODE)

    found = scan(study, HOLD, read)
    hold = publish(HOLD, found, cal_sha256=cal, arms=arm_rows(HOLD, found),
                   contrasts=contrast_rows(HOLD, found))
    found, twin = (scan(study, ALT, read, case) for case in (tp.CASE, f28.TWIN))
    contrasts = contrast_rows(ALT, found)
    arrays = {**found, **{(arm, f"{role}_TWIN", condition): values
                          for (arm, role, condition), values in twin.items()}}
    publish(ALT, arrays, cal_sha256=cal, hold_sha256=hold, arms=arm_rows(ALT, found, twin),
            contrasts=contrasts)
    return contrasts


def toy_inputs():
    """The curved and the affine toy view of F28-L01 at its toy FIT1024 center."""
    views = ic.toy_views()
    center = ic.fit_centers(ic.PLANS[ic.SYNTHETIC], tg.NULL)[1][tp.CENTER]
    return make_inputs(views["CURVED"], views["AFFINE"], center, world_id=l07.SMOKE_WORLD)


def open_dirs(run_dir, private_dir):
    """Create the new directory of records and the private one."""
    run_dir.mkdir()
    private_dir.mkdir(mode=0o700)
    (private_dir / ".gitignore").write_text("*\n")


def lock_study(args):
    """Verify the sealed state, then write LOCK.json of one cell; returns its SHA-256."""
    spec, ml02_lock = ml02.read_lock(args.source_run_dir, args.source_lock_sha256)
    source = {"lock_sha256": args.source_lock_sha256, "cell": args.cell,
              "cell_sha256": args.cell_sha256, "device": str(j1.resolve_device(args.device))}
    l12._match("device", source["device"], ml02_lock["device"])
    l12._match("sources that name a replicate of the band", band_users(), [])
    inputs = load_sealed(
        spec, source, run_dir=args.source_run_dir, private_dir=args.source_private_dir)
    body = design(size_for(args.counts), source, inputs.identity)
    open_dirs(args.run_dir, args.private_dir)
    return ml02.write_json(args.run_dir / LOCK, body)


def run_locked(args):
    """Run a locked study, if this code and the sealed state give every locked choice again."""
    data = (args.run_dir / LOCK).read_bytes()
    l12._match("lock sha256", e0._sha256(data), args.lock_sha256)
    lock = json.loads(data)
    source, size = lock["source"], size_for(lock["counts_name"])
    spec, ml02_lock = ml02.read_lock(args.source_run_dir, source["lock_sha256"])
    l12._match("device", source["device"], ml02_lock["device"])
    inputs = load_sealed(
        spec, source, run_dir=args.source_run_dir, private_dir=args.source_private_dir)
    for name, value in design(size, source, inputs.identity).items():
        l12._match(f"lock {name}", lock.get(name), value)
    return run_study(size, inputs, args.lock_sha256, run_dir=args.run_dir,
                     private_dir=args.private_dir)


def seconds_left(now):
    """Seconds from a POSIX time to the evidence freeze; raises once it has passed."""
    left = datetime.fromisoformat(ml02.EVIDENCE_FREEZE).timestamp() - now
    if not left > 0.0:
        raise ValueError("the evidence freeze has passed")
    return left


def preflight():
    """Stream allocation of every run type and the sources that already use its band."""
    sizes = (*map(size_for, ml02.COUNTS), SMOKE)
    for size in sizes:
        check_streams(size)
    return {"band": [BAND.start, BAND.stop], "excluded": excluded(), "used_by": band_users(),
            "streams": {size.name: {str(world): {
                role: [key.role, key.first, key.first + key.n_base]
                for role, key in plan_for(size, world).keys.items()} for world in size.firsts}
                for size in sizes}}


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="ML03-R raw against odd codes of one sealed fit")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("preflight")
    stages.add_parser("synthetic")
    for stage in ("lock", "run"):
        options = stages.add_parser(stage)
        options.add_argument("--source-run-dir", type=Path, required=True, help="ML02 records")
        options.add_argument("--source-private-dir", type=Path, required=True, help="ML02 states")
        options.add_argument("--run-dir", type=Path, required=True, help="directory of records")
        options.add_argument("--private-dir", type=Path, required=True,
                             help="arrays, outside the repository")
        if stage == "run":
            options.add_argument("--lock-sha256", required=True, help="SHA-256 of LOCK.json")
            options.add_argument("--limit-seconds", type=float, default=1800.0)
            continue
        options.add_argument("--source-lock-sha256", required=True, help="of the ML02 LOCK.json")
        options.add_argument("--cell", required=True, help="ML02 cell, such as W151-D0-I0")
        options.add_argument("--cell-sha256", required=True, help="SHA-256 of its JSON record")
        options.add_argument("--counts", choices=tuple(ml02.COUNTS), required=True)
        options.add_argument("--device", required=True, help="device of the ML02 lock")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.stage == "preflight":
        found = preflight()
        print(json.dumps(found, indent=2))
        return 1 if found["used_by"] else 0
    if args.stage == "lock":
        tp.check_places(parser, args.run_dir, args.private_dir)
        print(f"{LOCK} sha256={lock_study(args)}")
        return 0
    if args.stage == "synthetic":
        with tempfile.TemporaryDirectory(prefix="ml03r-") as folder:
            places = {"run_dir": Path(folder) / "run", "private_dir": Path(folder) / "private"}
            open_dirs(**places)
            rows = run_study(SMOKE, toy_inputs(), "SYNTHETIC_NOT_EVIDENCE", **places)
    else:
        with l07.deadline(min(args.limit_seconds, seconds_left(time.time()))):
            rows = run_locked(args)
    for row in rows:
        if row["reading_role"] in ("PRIMARY", "COMPANION", "AFFINE_CONTROL"):
            print(json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
