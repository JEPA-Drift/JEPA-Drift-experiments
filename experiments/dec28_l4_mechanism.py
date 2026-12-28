"""R29-L10: what the odd and tangent steps change in three frozen W101 codes on one DIAG band.

CLI: python -m experiments.dec28_l4_mechanism STAGE
    synthetic  toy views in the toy world through every step; nothing is kept
    lock       --output JSON: every fixed choice, on the CPU; no NORM or DIAG row is drawn
    run        --lock JSON --lock-sha256 HEX --source-csv CSV --checkpoint-dir DIR --tangents NPZ
               --device cuda:0 --code-commit SHA --results-dir DIR --private-dir DIR
The two directories must be new. Exit status is 0 for a complete stage, and RUN.json is written
last. Any mismatch raises. Nothing is trained, calibrated, selected or overwritten.

Codes: RAW is phi(x), ODD is (phi(x) - phi(2c - x)) / 2 and TANGENT is (x - c) J, at width 8, with
the center c = FIT1024 and the Jacobian J of R29-L01. PCA8 is the affine control: its odd and
tangent codes are equal and differ from the raw code by one constant.

Cells: 32 DIAG bases give one linear null path each. PRIVATE_SCALE_X2 doubles the private columns
from tick 126 to the end. MEAN_SHIFT adds the positive W101 MEAN shift at ticks 126 to 189. All
four cells share the bases and innovations, so every change here is paired.

Code units: each code minus the NORM center of its arm, over the NORM scale of the ODD arm of the
same view. The ODD and TANGENT centers are zero. NORM is the accepted R29-L02 cohort, which is
drawn again and must give the published transforms before a DIAG row is drawn.

Changes: a CHANGE row is its own cell minus the reference cell on the same rows. gap_rms is the
root mean square over bases, ticks and columns, and gap_centered_rms leaves out the mean gap.
gap_mean_se_norm is the length that sampling error over bases alone would give the mean gap. The
path MEAN_SHIFT_MINUS_NO_SHIFT holds the paired response, so its RAW_TO_ODD and ODD_TO_TANGENT rows
compare two responses. Covariances pool bases and ticks about the mean of the block.

Score: the diagonal LR-JS Page score of R29-L02, each arm in its own NORM scale. drift is the score
gain per tick of a phase and level its mean score. No cut is read, so there is no alarm or risk.

Generator direction: the exact tangent response to the shift. It is privileged and diagnostic.

Reading: LIMITATIONS, fixed in the lock before any result. Published detector results are copied
from their reports as context, with their own endpoints and risks, and nothing here explains them.
"""
import argparse
import json
import resource
import tempfile
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_frontier as fr
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    CAL, CLEAN, DIAG, NORM, ONSET, PRIVATE_SCALE_X2, SHARED_DIM, TICKS)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK = "R29_L10_MECHANISM_V1", "R29-L10"
DESIGN = "RAW_TO_ODD_AND_ODD_TO_TANGENT_CHANGES_ON_MATCHED_DIAG_BASES"
FINAL, SYNTHETIC, CENTER = tp.FINAL, tp.SYNTHETIC, tp.CENTER
SCOPES = {FINAL: "DIAGNOSTIC_OF_ONE_WORLD_AND_ONE_INITIALIZATION",
          SYNTHETIC: tp.SCOPES[SYNTHETIC]}
VIEWS, KINDS = (JEPA, RECONSTRUCTION, tp.PCA), tp.KINDS
RAW, ODD, TANGENT = KINDS
NULL, SHIFT, RESPONSE = "NO_SHIFT", "MEAN_SHIFT", "MEAN_SHIFT_MINUS_NO_SHIFT"
CELLS, CHANGED = tuple(product(b01.STRATA, (NULL, SHIFT))), tp.CASE.changed
PRE, EPISODE, POST = "PRE_126", "EPISODE_126_189", "POST_189"
PHASES = {PRE: (1, ONSET), EPISODE: (tp.CASE.first, tp.CASE.last), POST: (tp.CASE.last + 1, TICKS)}
SCORED = {**PHASES, PRE: (monitor.FIRST_TICK, ONSET)}
STEPS = {"RAW_TO_ODD": (RAW, ODD), "ODD_TO_TANGENT": (ODD, TANGENT)}
TO_SHIFT, TO_X2 = "NO_SHIFT_TO_MEAN_SHIFT", "CLEAN_TO_X2"
CODES, SCORES = "CODES", "SCORES"
BLOCKS = {
    CODES: ((CELLS[0], PRE), *((cell, EPISODE) for cell in CELLS),
            *(((condition, NULL), POST) for condition in b01.STRATA)),
    SCORES: ((CELLS[0], PRE), *product(CELLS, (EPISODE, POST)))}
RESPONDING = {CODES: (EPISODE,), SCORES: (EPISODE, POST)}
EQUAL_IN = {CODES: {PRE: "ALL_CELLS", POST: "BOTH_PATHS"}, SCORES: {PRE: "ALL_CELLS"}}
ODD_UNITS = "NORM_SD_OF_THE_ODD_ARM_OF_THE_SAME_VIEW"
UNITS = {CODES: ODD_UNITS, SCORES: "PAGE_SCORE_IN_THE_OWN_NORM_SCALE_OF_THE_ARM"}
FLOOR = monitor.CONSTANT_RTOL ** 2
PLANS = {
    FINAL: ic.Plan(FINAL, b01.UNIT.world_id, {DIAG: b01.Key(DIAG, 5051000, 32)}),
    SYNTHETIC: ic.Plan(SYNTHETIC, e0.SMOKE.world_id, {DIAG: b01.Key(DIAG, 5059000, 4)})}
POWER = tp.ROOT / "results" / "dec28_l4_r29_l02"
ARRAYS_FILE = "diag.npz"
OWN_ARM, ADDED_ARM = "R29_L02_ARM", "SAME_RULE_AND_NORM_NOT_AN_R29_L02_ARM"
LIMITATIONS = (
    "The data are one synthetic world, one initialization, one NORM cohort and 32 DIAG bases.",
    "Intervals are pointwise over those bases. They do not cover other fits or worlds, and rows "
    "share bases and are dependent.",
    "The mean response and the generator direction use the generator shift, which no deployed "
    "method has.",
    "Norms, covariances and drifts describe finite samples. None is an encoded KL, a likelihood "
    "ratio or a detection probability.",
    "Page scores of two arms have their own NORM scales and are not matched in risk. No cut, first "
    "hit, recall or attained risk is computed.",
    "F28-L09 and R29-L04 have other endpoints, centers, roles and attained risks. A pattern here "
    "is no causal explanation of their power differences.",
    "Theory originality is pending the IA I08 review.")
CLAIMS = {
    "attribution": "NOT_ATTEMPTED_FOR_PUBLISHED_POWER_DIFFERENCES", "encoded_kl": "NOT_ESTIMATED",
    "fit_replication": "NOT_ESTABLISHED", "originality": "PENDING_IA_I08_REVIEW"}


class Place(NamedTuple):
    """One block of codes or scores, without its phase."""
    condition: str
    path: str
    view: str
    kind: str


class Pair(NamedTuple):
    """One change in one phase: the cell of a row and the cell subtracted from it."""
    contrast: str
    phase: str
    place: Place
    reference: Place


class Published(NamedTuple):
    """One table and one sentence of a published report, with the setting they belong to."""
    folder: str
    header: str
    statement: str
    setting: dict


PUBLISHED = {
    "F28-L09": Published(
        "dec28_l4_f28_l09",
        "| X2 arm, primary base-any calibration | Location useful / 256 "
        "| Shared-covariance useful / 256 | HOLD alarms / 1,024 | Location capped loss |",
        "The interaction is +79.99 ticks, with a pointwise paired 95% interval of 69.50 to 90.47.",
        {"subject": "ODD_MINUS_RAW_UNDER_PAGE_AND_UNDER_C08", "condition": PRIVATE_SCALE_X2,
         "endpoint": "EITHER_SIGN_OF_A_BASE", "useful_unit": "SIGNED_PATH",
         "odd_center": "KNOWN_ZERO", "roles": "OWN_NORM_CAL_HOLD_AND_ALT_OF_F28_L09"}),
    "R29-L04": Published(
        "dec28_l4_r29_l04",
        "| View | Rule | CLEAN useful | CLEAN HOLD | X2 useful | X2 HOLD | X2 worst loss |",
        "An equal-risk comparison remains unresolved.",
        {"subject": "ODD_PAGE_RAW_C08_AND_TWO_COMBINED_RULES", "condition": "CLEAN_AND_X2",
         "endpoint": "POSITIVE_ORIENTATION", "useful_unit": "BASE", "odd_center": CENTER,
         "roles": "OWN_NORM_SCORE_FIT_CAL_HOLD_AND_ALT_OF_R29_L04"})}


def bases(key):
    """Replicates of one generator key."""
    return range(key.first, key.first + key.n_base)


def arm_name(view, kind):
    """R29-L02 name of one view and kind at width 8."""
    return f"{kind}_{view}{b01.WIDTH}"


def check_band():
    """Raise if the DIAG band shares a replicate with a role of R29-L01, R29-L02 or R29-L06."""
    own = {base for plan in PLANS.values() for key in plan.keys.values() for base in bases(key)}
    used = {base for module in (tg, tp, fr) for plan in module.PLANS.values()
            for key in plan.keys.values() for base in bases(key)}
    l12._match("replicates of an accepted role", sorted(own & used), [])


def read_rows(ready):
    """{view: R29-L01 row at FIT1024}, if each tangent, that of PCA8 too, is usable here."""
    rows = {row["view"]: row for row in ready["controls"] if row["center"] == CENTER}
    expected = {"status": tg.QUALIFIED, "access": ic.DEPLOYABLE, "depends_on_truth": False,
                "width": b01.WIDTH, "center_sha256": ready["centers"][CENTER]["sha256"]}
    for view in VIEWS:
        found = {name: rows[view].get(name) for name in expected}
        l12._match(f"{view} tangent qualification", found, expected)
    return {view: rows[view] for view in VIEWS}


def read_norm(path=POWER / "CAL.json"):
    """(published NORM identity and transforms of R29-L02, file digest); no cut is used."""
    data = Path(path).read_bytes()
    body, names = json.loads(data), ("schema", "stage", "plan", "lock_sha256")
    l12._match("R29-L02 CAL identity", [body[name] for name in names],
               [tp.SCHEMA, CAL, tp.FINAL, fr.BASE_LOCK])
    return body["norm"], e0._sha256(data)


def _cells(line):
    return [part.strip() for part in line.strip().strip("|").split("|")]


def read_published(root=tp.ROOT / "results"):
    """{work item: its table and sentence as printed, its setting and its report digest}."""
    found = {}
    for work, (folder, header, statement, setting) in PUBLISHED.items():
        data = (Path(root) / folder / "REPORT.md").read_bytes()
        lines = data.decode().splitlines()
        if header not in lines or not any(statement in line for line in lines):
            raise ValueError(f"{work} report no longer has the quoted table and sentence")
        rows = []
        for line in lines[lines.index(header) + 2:]:
            if not line.startswith("|"):
                break
            rows.append(dict(zip(_cells(header), _cells(line))))
        found[work] = {**setting, "relation": "CONTEXT_ONLY_NOT_RECOMPUTED", "rows": rows,
                       "statement": statement, "report_sha256": e0._sha256(data)}
    return found


def make_lock(ready):
    """Every choice fixed before a DIAG row, with the lineage and the sources behind it."""
    check_band()
    rows, (norm, cal_sha256), plan = read_rows(ready), read_norm(), PLANS[FINAL]
    target, shift = tg.target_shift(plan)
    modules = (tp, tg, fr, b15, b01, b02, b03, kernels, ic, pc, l12, l24, risk, d0, monitor, r0,
               e0, audit_metrics)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "scope": SCOPES[FINAL],
        "status": "LOCKED_BEFORE_ANY_DIAG_ROW", "claims": CLAIMS, "limitations": LIMITATIONS,
        "role": ic.identity(plan.keys[DIAG], plan.world_id, TICKS), "final_roles_read": [],
        "init_id": b01.UNIT.init_id, "views": VIEWS, "kinds": KINDS, "width": b01.WIDTH,
        "affine_control": tp.PCA, "cells": CELLS, "phases": PHASES, "scored_ticks": SCORED,
        "steps": STEPS, "other_changes": [TO_SHIFT, TO_X2], "blocks": BLOCKS, "units": UNITS,
        "equal_blocks": EQUAL_IN, "nuisance_first_tick": ONSET + 1,
        "private_scale": r0.PRIVATE_SCALE,
        "shift": {"target": d0.MEAN, "kl_alt_null": b01.KL, "sign": 1,
                  "first_tick": tp.CASE.first, "last_tick": tp.CASE.last,
                  "target_sha256": risk._json_sha256(asdict(target)),
                  "shift_sha256": array_sha256(shift)},
        "norm": norm, "arms": {arm_name(view, kind): tp.RULES[kind]
                               for view, kind in product(VIEWS, KINDS)},
        "score": {"detector": tp.PAGE, "windows": kernels.WINDOWS, "cuts": "NONE"},
        "tolerances": {"affine": ic.AFFINE_RTOL, "ratio_floor": FLOOR},
        "lineage": {
            "f28_l01_lock_sha256": tg.F28_SHA256, "r29_l01_lock_sha256": ready["lock_sha256"],
            "r29_l01_ready_sha256": tp.READY_SHA256, "r29_l02_lock_sha256": fr.BASE_LOCK,
            "r29_l02_cal_file_sha256": cal_sha256, "center": CENTER,
            "arrays_sha256": ready["arrays"]["sha256"],
            "center_sha256": ready["centers"][CENTER]["sha256"],
            "tangents": {view: row["tangent_sha256"] for view, row in rows.items()}},
        "encoders": {view: ready["encoders"][view] for view in VIEWS},
        "published": read_published(), "versions": ready["versions"],
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, digest, ready):
    """The published lock, if it has this digest and this code gives it again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock(ready)
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))
    return lock


def add_pca(inputs, tangent):
    """tp.Inputs with the PCA8 tangent, which must have the common center."""
    l12._match("PCA tangent center", array_sha256(tangent.center), array_sha256(inputs.center))
    return inputs._replace(tangents={**inputs.tangents, tp.PCA: tangent})


def load_inputs(source_csv, directory, arrays, *, device, ready):
    """Frozen W101 views and tangents, after both parent locks are found again."""
    inputs = tp.load_inputs(source_csv, directory, arrays, device=device, ready=ready,
                            lineage=fr.check_base(ready))
    return add_pca(inputs, tg.load_tangents(tp.PARENT / tg.READY_FILE, arrays)[tp.PCA, CENTER])


def toy_inputs():
    """Toy inputs of R29-L02 with the exact tangent of their affine view."""
    inputs = tp.toy_inputs()
    matrix = tg.jacobian(inputs.views[tp.PCA].args[0], inputs.center)[1]
    return add_pca(inputs, tg.make_tangent(inputs.center, matrix))


def encode(inputs, rows):
    """({(view, kind): (base, tick, 8) codes}, {view: largest code by column}) of raw paths."""
    views = {view: inputs.views[view] for view in VIEWS}
    stored, codes = ic.encode(views, rows, {CENTER: inputs.center}), {}
    for view, part in stored.items():
        codes[view, RAW], codes[view, ODD] = part[:, 0], ic.odd(part, 1)
        codes[view, TANGENT] = tg.tangent_codes(inputs.tangents[view], rows)
    return codes, {view: np.abs(part).max(axis=(0, 1, 2)) for view, part in stored.items()}


def fit_norm(plan, inputs):
    """({arm: Fit}, NORM record) by the R29-L02 rule, from the NORM role of one R29-L02 plan.

    The record has the digests of all R29-L02 arms, so the shuffled view is encoded here, only.
    """
    key, extra = plan.keys[NORM], {}
    rows = tp.draw(plan, NORM, CLEAN, bases(key))
    fits = tp.fit_arms(*tp.encode(inputs, rows))
    norm = {**ic.identity(key, plan.world_id, TICKS), "condition": CLEAN,
            "input_sha256": array_sha256(rows),
            "transforms": {name: b02.transform_sha256(fit, b02.DIAGONAL)
                           for name, fit in fits.items()}}
    codes, sizes = encode(inputs, rows)
    for kind in (ODD, TANGENT):
        fit = extra[arm_name(tp.PCA, kind)] = tg.fit_zero(codes[tp.PCA, kind], sizes[tp.PCA])
        if fit.status != COMPLETE or not fit.reference.active.all():
            raise ValueError(f"{arm_name(tp.PCA, kind)} has a constant column in NORM")
    return {**fits, **extra}, b03._plain(norm)


def draw(plan):
    """({(condition, path): (base, 375, 64) rows}, (64,) shift) of the DIAG band."""
    key, shift, cells = plan.keys[DIAG], tg.target_shift(plan)[1], {}
    if shift[SHARED_DIM:].any() or not shift.any():
        raise ValueError("the mean shift must move shared columns only")
    for condition in b01.STRATA:
        null = cells[condition, NULL] = tp.draw(plan, DIAG, condition, bases(key))
        moved = cells[condition, SHIFT] = null.copy()
        moved[:, CHANGED] += shift
    return cells, shift


def check_cells(name, found, local):
    """Raise unless cells agree through tick 125 and, if local, paths agree off the episode."""
    first = found[CELLS[0]][:, :ONSET]
    if not all(np.array_equal(part[:, :ONSET], first) for part in found.values()):
        raise ValueError(f"{name} differ before the first changed row")
    for condition in b01.STRATA if local else ():
        null, moved = (found[condition, path][:, ~CHANGED] for path in (NULL, SHIFT))
        if not np.array_equal(null, moved):
            raise ValueError(f"{name} differ on equal rows")


def check_affine(codes, directions):
    """Raise unless PCA8 moves by one constant and each tangent response is the exact one."""
    for cell in CELLS:
        raw, odd, flat = (codes[Place(*cell, tp.PCA, kind)] for kind in KINDS)
        gaps = odd - flat, raw - odd - (raw - odd).mean(axis=(0, 1))
        if not max(np.abs(gap).max() for gap in gaps) <= ic.AFFINE_RTOL * np.abs(odd).max():
            raise ValueError(f"PCA8 is not affine in {cell}")
    for condition, (view, exact) in product(b01.STRATA, directions.items()):
        found = codes[Place(condition, RESPONSE, view, TANGENT)][:, CHANGED]
        if not np.abs(found - exact).max() <= ic.AFFINE_RTOL * np.abs(exact).max():
            raise ValueError(f"{view} tangent response is not that of the generator shift")


def measure(plan, inputs, fits):
    """(codes, scores, directions, cohort, arrays) of the DIAG band, checked before any summary.

    codes and scores are {Place: values}, with the paired responses under the path RESPONSE.
    """
    rows, shift = draw(plan)
    check_cells("rows", rows, True)
    found = {cell: encode(inputs, paths)[0] for cell, paths in rows.items()}
    codes, scores, directions, arrays = {}, {}, {}, {}
    for view, kind in product(VIEWS, KINDS):
        name, scale = arm_name(view, kind), fits[arm_name(view, ODD)].reference.scale
        directions[view] = shift @ inputs.tangents[view].jacobian / scale
        own = {cell: part[view, kind] for cell, part in found.items()}
        check_cells(f"{name} codes", own, True)
        scored = {cell: tp.score(name, fits[name], part) for cell, part in own.items()}
        if not all(np.isfinite(part).all() for part in scored.values()):
            raise ValueError(f"{name} needs finite scores")
        check_cells(f"{name} scores", scored, False)
        for cell in CELLS:
            place = Place(*cell, view, kind)
            codes[place] = (own[cell] - fits[name].reference.center) / scale
            scores[place] = scored[cell]
            arrays["-".join((name, *cell, "codes"))] = own[cell]
            arrays["-".join((name, *cell, "scores"))] = scored[cell]
        for store, condition in product((codes, scores), b01.STRATA):
            moved, null = (store[Place(condition, path, view, kind)] for path in (SHIFT, NULL))
            store[Place(condition, RESPONSE, view, kind)] = moved - null
    check_affine(codes, directions)
    key = plan.keys[DIAG]
    cohort = {**ic.identity(key, plan.world_id, TICKS), "input_sha256": {
        " ".join(cell): array_sha256(paths) for cell, paths in rows.items()}}
    return codes, scores, directions, cohort, arrays


def pairs(table):
    """Every change of one table: both steps in every block and response, then shift and X2."""
    found, responding = [], tuple(product(product(b01.STRATA, (RESPONSE,)), RESPONDING[table]))
    for (cell, phase), view, (name, kinds) in product(
            (*BLOCKS[table], *responding), VIEWS, STEPS.items()):
        before, after = (Place(*cell, view, kind) for kind in kinds)
        found.append(Pair(name, phase, after, before))
    for view, kind in product(VIEWS, KINDS):
        for condition, phase in product(b01.STRATA, RESPONDING[table]):
            moved, null = (Place(condition, path, view, kind) for path in (SHIFT, NULL))
            found.append(Pair(TO_SHIFT, phase, moved, null))
        for phase in (EPISODE, POST):
            scaled, clean = (Place(condition, NULL, view, kind)
                             for condition in (PRIVATE_SCALE_X2, CLEAN))
            found.append(Pair(TO_X2, phase, scaled, clean))
    return found


def ratio(value, size):
    """value / size, or None if size is rounding alone."""
    return float(value / size) if size > FLOOR else None


def covariance(part):
    """Population covariance (8, 8) over the bases and ticks of one block."""
    rows = part.reshape(-1, part.shape[-1])
    rows = rows - rows.mean(axis=0)
    return rows.T @ rows / len(rows)


def interval(name, values, reference):
    """Mean difference per base of one quantity, with its 95% interval over bases."""
    found = b03.contrast(name, values, reference)
    return {name: found.get("delta"),
            **{f"{name}_{end}": found.get(end) for end in ("se", "lo95", "hi95")}}


def root_mean_square(part):
    """Root mean square over bases, ticks and columns."""
    return float(np.sqrt(np.mean(part ** 2)))


def describe(part):
    """Size, mean length and covariance of one block (base, tick, 8) in odd NORM units."""
    spread = covariance(part)
    return {"rms": root_mean_square(part),
            "mean_norm": float(np.linalg.norm(part.mean(axis=(0, 1)))),
            "cov_norm": float(np.linalg.norm(spread)), "cov_trace": float(np.trace(spread)),
            "cov_effective_rank": ratio(np.trace(spread) ** 2, np.sum(spread ** 2))}


def change(part, reference):
    """Gap, means and covariances of two matched blocks (base, tick, 8) in odd NORM units."""
    gap, n_base, zeros = part - reference, len(part), np.zeros(len(part))
    offset, by_base = gap.mean(axis=(0, 1)), gap.mean(axis=1)
    mean, other = (found.mean(axis=(0, 1)) for found in (part, reference))
    length, other_length = (float(np.linalg.norm(found)) for found in (mean, other))
    spread, other_spread = covariance(part), covariance(reference)
    moved, size = (float(np.linalg.norm(found)) for found in (spread - other_spread, other_spread))
    return {
        "gap_rms": root_mean_square(gap), "gap_centered_rms": root_mean_square(gap - offset),
        "gap_max": float(np.abs(gap).max()),
        **interval("gap_mean_square", (gap ** 2).mean(axis=(1, 2)), zeros),
        "gap_mean_norm": float(np.linalg.norm(offset)),
        "gap_mean_se_norm": float(np.sqrt(by_base.var(axis=0, ddof=1).sum() / n_base)),
        "mean_norm": length, "reference_mean_norm": other_length,
        "mean_cosine": ratio(mean @ other, length * other_length),
        "cov_change_norm": moved, "reference_cov_norm": size,
        "cov_change_relative": ratio(moved, size),
        "cov_trace_ratio": ratio(np.trace(spread), np.trace(other_spread))}


def along_generator(response, direction):
    """Privileged diagnostic: the mean response along the exact tangent response."""
    size = float(np.linalg.norm(direction))
    along = float(response.mean(axis=(0, 1)) @ direction) / size if size else None
    return {"generator_access": "PRIVILEGED_GENERATOR_TARGET", "generator_tangent_norm": size,
            "generator_projection": along,
            "generator_projection_ratio": ratio(along, size)}


def read_score(scores, phase):
    """{quantity: (base,)} of score paths: gain per tick of one phase and mean score in it."""
    first, last = SCORED[phase]
    return {"drift": (scores[:, last - 1] - scores[:, first - 2]) / (last - first + 1),
            "level": scores[:, first - 1:last].mean(axis=1)}


def locate(table, phase, place, reference=None, contrast=None):
    """Block, clock and units of one row, with the subtracted block of a change."""
    first, last = (PHASES if table == CODES else SCORED)[phase]
    row = {"table": table, "record": "CHANGE" if reference else "BLOCK", "contrast": contrast,
           "units": UNITS[table], "phase": phase, "first_tick": first, "last_tick": last,
           "n_ticks": last - first + 1, "equal_in": EQUAL_IN[table].get(phase, "THIS_CELL"),
           **place._asdict()}
    if reference:
        row.update({f"reference_{name}": value for name, value in reference._asdict().items()})
    return row


def code_table(codes, directions, shared):
    """BLOCK rows of every kind, then CHANGE rows; no row is filtered."""
    def block(place, phase):
        """Codes of one block at the ticks of one phase."""
        first, last = PHASES[phase]
        return codes[place][:, first - 1:last]

    rows = []
    for (cell, phase), view, kind in product(BLOCKS[CODES], VIEWS, KINDS):
        place = Place(*cell, view, kind)
        rows.append({**shared, **locate(CODES, phase, place), **describe(block(place, phase))})
    for contrast, phase, place, reference in pairs(CODES):
        part, other = block(place, phase), block(reference, phase)
        row = {**shared, **locate(CODES, phase, place, reference, contrast), **change(part, other)}
        if contrast in STEPS:
            size = root_mean_square(block(place._replace(kind=ODD), phase))
            row.update(odd_rms=size, gap_relative=ratio(row["gap_rms"], size))
        if contrast == TO_SHIFT:
            row.update(along_generator(part - other, directions[place.view]))
        rows.append(row)
    return pd.DataFrame(rows)


def score_table(scores, shared):
    """BLOCK rows of every arm, then CHANGE rows, each with the base as its unit."""
    rows = []
    for (cell, phase), view, kind in product(BLOCKS[SCORES], VIEWS, KINDS):
        place, row = Place(*cell, view, kind), {}
        for name, values in read_score(scores[place], phase).items():
            row.update(interval(name, values, np.zeros(len(values))))
        rows.append({**shared, **locate(SCORES, phase, place), **row})
    for contrast, phase, place, reference in pairs(SCORES):
        row, other = {}, read_score(scores[reference], phase)
        for name, values in read_score(scores[place], phase).items():
            row.update(interval(name, values, other[name]))
        rows.append({**shared, **locate(SCORES, phase, place, reference, contrast), **row})
    return pd.DataFrame(rows)


def describe_arms(fits):
    """{arm: origin, NORM center and scale, and transform digest} of the nine arms."""
    found = {}
    for view, kind in product(VIEWS, KINDS):
        name = arm_name(view, kind)
        reference = fits[name].reference
        found[name] = {
            "origin": OWN_ARM if name in tp.ARMS else ADDED_ARM,
            "center": reference.center.tolist(), "scale": reference.scale.tolist(),
            "transform_sha256": b02.transform_sha256(fits[name], b02.DIAGONAL)}
    return found


def run_job(plan, norm_plan, inputs, *, results, private, norm=None, **identity):
    """Check NORM, measure the DIAG band and write the tables, then RUN.json; returns the tables.

    norm is the published R29-L02 NORM record, which must repeat before a DIAG row is drawn.
    """
    started = time.perf_counter()
    results.mkdir()
    private.mkdir(mode=0o700)
    (private / ".gitignore").write_text("*\n")
    fits, found = fit_norm(norm_plan, inputs)
    for name, value in (norm or {}).items():
        l12._match(f"R29-L02 NORM {name}", found.get(name), value)
    codes, scores, directions, cohort, arrays = measure(plan, inputs, fits)
    key, path = plan.keys[DIAG], private / ARRAYS_FILE
    shared = {"schema": SCHEMA, "plan": plan.name, "scope": SCOPES[plan.name],
              "lock_sha256": identity["lock_sha256"], "code_commit": identity["code_commit"],
              "role": DIAG, "first_replicate": key.first, "n_base": key.n_base}
    tables = {CODES: code_table(codes, directions, shared), SCORES: score_table(scores, shared)}
    with open(path, "xb") as file:
        np.savez(file, **arrays)
    files = {table: {"file": f"{table}.csv", "rows": len(frame),
                     "sha256": e0.publish(frame, results / f"{table}.csv")}
             for table, frame in tables.items()}
    usage = {"seconds": time.perf_counter() - started,
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if identity["device"].startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(identity["device"])
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "work_item": WORK, "status": COMPLETE, "plan": plan.name,
        "scope": SCOPES[plan.name], **identity, "claims": CLAIMS, "limitations": LIMITATIONS,
        "cohort": cohort, "norm": found, "norm_repeats_r29_l02": norm is not None,
        "arms": describe_arms(fits), "center_sha256": array_sha256(inputs.center),
        "tangents": {view: inputs.tangents[view].sha256 for view in VIEWS},
        "generator_directions": {view: part.tolist() for view, part in directions.items()},
        "published": read_published(), "tables": files, "usage": usage,
        "private": {"file": ARRAYS_FILE, "sha256": e0._sha256(path.read_bytes())},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}),
        results / "RUN.json")
    return tables


def report(tables):
    """Print both steps in the episode, for null values and for the response to the shift."""
    shown = {CODES: ("gap_rms", "gap_relative", "gap_mean_norm", "mean_cosine",
                     "cov_change_relative"), SCORES: ("drift", "drift_lo95", "drift_hi95")}
    for table, names in shown.items():
        frame = tables[table]
        rows = frame[frame["contrast"].isin(list(STEPS)) & (frame["phase"] == EPISODE)
                     & frame["path"].isin([NULL, RESPONSE])]
        for row in rows.to_dict("records"):
            values = " ".join(f"{name}={row[name]:.4g}" for name in names)
            print(f"{table} {row['condition']} {row['path']} {row['view']} {row['contrast']} "
                  f"{values}")


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="R29-L10 raw, odd and tangent diagnostics")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    stages.add_parser("lock").add_argument("--output", type=Path, required=True, help="new file")
    options = stages.add_parser("run")
    paths = {"--lock": "file of stage lock", "--source-csv": "L05 table",
             "--checkpoint-dir": "private L13 directory",
             "--tangents": "private R29-L01 array file",
             "--results-dir": "new directory of both tables and RUN.json",
             "--private-dir": "new local directory of codes and scores, not for Git"}
    for flag, text in paths.items():
        options.add_argument(flag, type=Path, required=True, help=text)
    options.add_argument("--lock-sha256", type=pc._digest, required=True,
                         help="its published lock_sha256")
    options.add_argument("--device", required=True, help="cuda:0, for the encoders alone")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout that runs this module")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    ready = tp.read_ready()
    if args.stage == "synthetic":
        digest = make_lock(ready)["lock_sha256"]
        with tempfile.TemporaryDirectory(prefix="r29-l10-") as folder:
            report(run_job(
                PLANS[SYNTHETIC], tp.PLANS[SYNTHETIC], toy_inputs(), lock_sha256=digest,
                code_commit=SYNTHETIC, device="cpu", results=Path(folder) / "results",
                private=Path(folder) / "private"))
    elif args.stage == "lock":
        e0._check_new(args.output)
        fr.check_base(ready)
        lock = make_lock(ready)
        b03.write_seal(lock, args.output)
        digest = lock["lock_sha256"]
    else:
        tp.check_places(parser, args.results_dir, args.private_dir)
        digest = args.lock_sha256
        lock = read_lock(args.lock, digest, ready)
        inputs = load_inputs(args.source_csv, args.checkpoint_dir, args.tangents,
                             device=args.device, ready=ready)
        report(run_job(
            PLANS[FINAL], tp.PLANS[FINAL], inputs, norm=lock["norm"], lock_sha256=digest,
            code_commit=args.code_commit, device=args.device, results=args.results_dir,
            private=args.private_dir))
    print(f"stage={args.stage} lock_sha256={digest}")
    print(f"torch={torch.__version__} numpy={np.__version__} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
