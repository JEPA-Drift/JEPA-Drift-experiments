"""R29-L03: does a frozen normal-score PCA close the nonlinear W101 gap of repaired JEPA codes?

CLI: python -m experiments.dec28_l4_normal_score_baseline STAGE
    synthetic  toy neural views in the toy world through every outcome stage; nothing is kept
    verify     --cell CELL --checkpoint-dir DIR --device cuda:0: accept or refuse stored fits
    fit        --checkpoint-dir DIR --output CSV --device cuda:0: the one epoch-40 fit of the
               nonlinear family, in a new private directory, then the checks of verify
    lock       --output JSON: every fixed choice, on the CPU; no row of BAND is drawn
    dev        RUN: all outcome stages at the small DEV keys
    final      RUN: NORM and CAL, the frozen cuts, HOLD, then ALT, in one call
RUN is --lock JSON --lock-sha256 HEX --linear-checkpoint-dir DIR --nonlinear-checkpoint-dir DIR
--device cuda:0 --code-commit SHA --results-dir DIR --private-dir DIR, with two new directories.
Exit status is 0 for a complete stage, and a run writes RUN.json last. Any mismatch raises.
Nothing is searched, retuned, refitted after an outcome or overwritten.

Cells: LINEAR_SHARED and NONLINEAR_SHARED of world 101, initialization 0, observe the same draws,
the second with asinh on odd columns. They are one world. Even columns are equal in both cells,
and every role is refused unless their digests agree.

Arms: ODD is (phi(x) - phi(2c - x)) / 2 of a frozen encoder with TOKEN_PCA at width 8, with c the
mean of 1,024 separate observed rows of the same cell. RAW_PCA and NORMAL_SCORE_PCA are fitted on
the PRETRAIN rows of the encoders, the second after the R29-I02 marginal map. Width 4 is the head
of width 8. INVERSE_PCA8 is privileged and alone reads the inverse of the generator map. In the
linear cell that inverse is the identity, and the arm is the RAW_PCA8 reading.

Invariance: ranks do not see a monotone map, so NORMAL_SCORE_PCA has the same codes in both cells
up to rounding at ties. That its outcomes agree across cells is arithmetic and not a finding.

Lineage: a stored family is accepted only if manifest, recipe, roles, states, normalizers and
readouts are those of the published L03 pilot row of its cell. The fit stage must meet this too.

Policy: the diagonal LR-JS Page score of sign +1, each arm in the scale of its CLEAN NORM codes.
A cut is the larger of two strict CAL rank cuts, takes no condition, and nothing restarts. The
targets add the registered strong MEAN or COVARIANCE change at ticks 126 to 189, and X2 starts at
tick 126 and lasts to the end. Outcomes and losses are those of R29-L02.

Saturation: entries strictly outside the PRETRAIN range of a column, counted beside the scores for
every cell, role, condition, target, tick range and column. The counts enter no fit.

Reading: three signed paired contrasts of the nonlinear useful loss are kept at each target and
condition: JEPA minus RAW_PCA8, JEPA minus NORMAL_SCORE_PCA8 and NORMAL_SCORE_PCA8 minus RAW_PCA8.
They are descriptive and no verdict is computed. The owner assesses them beside the attained HOLD
risks in the tables, which differ between arms. A degenerate contrast has no interval and an
invalid one no mean, and a missing bound is not evidence. Intervals are pointwise and conditional
on one world, the fits and CAL.
"""
import argparse
import json
import resource
import tempfile
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd
import scipy
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_linear as linear
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as readout
from experiments import masked_night_reconstruction as reconstruction
from experiments import masked_night_run as e0
from experiments import masked_night_train as train
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, DIAG, HOLD, LINEAR_SHARED, MEAN, NONLINEAR_SHARED, NORM, OBS_DIM,
    ONSET, PRE_DEV, PRETRAIN, TICKS)
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from jepadrift.representations import normal_scores

SCHEMA, WORK = "R29_L03_NORMAL_SCORE_BASELINE_V1", "R29-L03"
DESIGN = "FROZEN_NORMAL_SCORE_PCA_BESIDE_REPAIRED_CODES_IN_PAIRED_CELLS"
ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "results" / "dec26_l4_pilot"
MAP = {"commit": "9642de4c55a547148a09eff5caaff22dc06dd2ee",
       "sha256": "7e7d65681d5f84653f269028c3f20d2cdf6fddff4d6a325016d4841aac93ee76"}
CELLS, TARGETS, NONE = (LINEAR_SHARED, NONLINEAR_SHARED), (MEAN, COVARIANCE), b01.NO_TARGET
STUDIES = {
    LINEAR_SHARED: l12.PRIMARY,
    NONLINEAR_SHARED: replace(l12.PRIMARY, source_sha256=(
        "2e2bd5f6613fcb6aed086c3fe64e44de0d637601324cd8f071ebcd6a04b95938"))}
NEURAL = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, FROZEN_RANDOM)
PCA, NORMAL, INVERSE = risk.PCA, "NORMAL_SCORE_PCA", "INVERSE_PCA"
RAW, ODD, CENTER, WIDTH, CASE = pc.RAW, pc.ODD, tp.CENTER, b01.WIDTH, tp.CASE
SYNTHETIC, DEV, FINAL, RUN, SAMPLE = tp.SYNTHETIC, tp.DEV, tp.FINAL, "RUN", 2
BAND = range(4940000, 4950000)
NULLS = tuple((NONE, condition) for condition in b01.STRATA)
PLACES = {NORM: ((NONE, CLEAN),), CAL: NULLS, HOLD: NULLS,
          ALT: tuple(product(TARGETS, b01.STRATA))}
PHASES = {"TICKS_1_125": (1, ONSET), "TICKS_126_189": (CASE.first, CASE.last),
          "TICKS_190_375": (CASE.last + 1, TICKS)}
PINNED = ("state_sha256", "initial_encoder_sha256", "fitted_pretrain_sha256", "readout_sha256")
JEPA8, RAW8, NORMAL8, INVERSE8 = "ODD_JEPA8", "RAW_PCA8", "NORMAL_SCORE_PCA8", "INVERSE_PCA8"
WITHIN, ACROSS, PRIMARY, SECONDARY = "WITHIN_CELL", "PAIRED_CELLS", "PRIMARY", "SECONDARY"
PRIMARY_PAIRS = ((JEPA8, RAW8), (JEPA8, NORMAL8), (NORMAL8, RAW8))
PAIRS = (
    *PRIMARY_PAIRS, ("ODD_RECONSTRUCTION8", NORMAL8), (JEPA8, "ODD_RECONSTRUCTION8"),
    (JEPA8, "ODD_SHUFFLED_JEPA8"), (JEPA8, "ODD_FROZEN_RANDOM8"), (NORMAL8, INVERSE8),
    ("NORMAL_SCORE_PCA4", "RAW_PCA4"), ("NORMAL_SCORE_PCA4", NORMAL8))
REVIEW = "OWNER_REVIEW_BESIDE_ATTAINED_RISKS"
PLANS = {
    FINAL: ic.Plan(FINAL, b01.UNIT.world_id, {
        ic.CENTER_FIT: b01.Key(DIAG, 4940000, 1), NORM: b01.Key(NORM, 4941000, 32),
        CAL: b01.Key(CAL, 4942000, 512), HOLD: b01.Key(HOLD, 4944000, 1024),
        ALT: b01.Key(ALT, 4946000, 128)}),
    DEV: ic.Plan(DEV, b01.UNIT.world_id, {
        ic.CENTER_FIT: b01.Key(DIAG, 4947000, 1), NORM: b01.Key(NORM, 4947100, 32),
        CAL: b01.Key(DIAG, 4947200, 40), HOLD: b01.Key(DIAG, 4947300, 8),
        ALT: b01.Key(ALT, 4947400, 4)}),
    SYNTHETIC: ic.Plan(SYNTHETIC, e0.SMOKE.world_id, {
        ic.CENTER_FIT: b01.Key(DIAG, 4948000, 1), NORM: b01.Key(NORM, 4948100, 4),
        CAL: b01.Key(DIAG, 4948200, 40), HOLD: b01.Key(DIAG, 4948300, 8),
        ALT: b01.Key(ALT, 4948400, 6)})}


class Lineage(NamedTuple):
    """PRETRAIN and PRE_DEV rows, pilot FIT rows by arm, and the fields of a true manifest."""
    rows: dict
    source: dict
    manifest: dict


class Inputs(NamedTuple):
    """Frozen fits of one cell: views, marginal map, input center and state digests by view."""
    views: dict
    normal: normal_scores.NormalScoreTransform
    center: ic.Center
    states: dict


class Job(NamedTuple):
    """Everything fixed before CAL: inputs, NORM fits and costs by cell, provenance, places."""
    plan: ic.Plan
    inputs: dict
    fits: dict
    norm: dict
    cost: dict
    lock_sha256: str
    code_commit: str
    device: str
    results: Path
    private: Path


class Found(NamedTuple):
    """One role of one cell: {(arm, target, condition): values}, digests, counts and samples."""
    values: dict
    inputs: dict
    even: dict
    clipped: dict
    sample: dict


def make_arms(cell):
    """{arm: tp.Arm} of one cell. Names agree across cells, and INVERSE_PCA8 is PCA if linear."""
    inverse = INVERSE if cell == NONLINEAR_SHARED else PCA
    return {
        **{f"{ODD}_{view}{WIDTH}": tp.Arm(view, ODD, WIDTH) for view in NEURAL},
        RAW8: tp.Arm(PCA, RAW, 8), "RAW_PCA4": tp.Arm(PCA, RAW, 4),
        NORMAL8: tp.Arm(NORMAL, RAW, 8), "NORMAL_SCORE_PCA4": tp.Arm(NORMAL, RAW, 4),
        INVERSE8: tp.Arm(inverse, RAW, 8)}


ARMS = {cell: make_arms(cell) for cell in CELLS}
OWNERS = tuple((cell, name) for cell in CELLS for name in ARMS[cell])
COMPARISONS = (
    *((WITHIN, (cell, left), (cell, right)) for cell in CELLS for left, right in PAIRS),
    *((ACROSS, (NONLINEAR_SHARED, name), (LINEAR_SHARED, name)) for name in ARMS[LINEAR_SHARED]))


def access(cell, name):
    """Whether an arm may read the inverse of the generator map, and whether that changes it."""
    if name != INVERSE8:
        return "OPERATIONAL"
    return "PRIVILEGED_INVERSE" if cell == NONLINEAR_SHARED else "PRIVILEGED_IDENTITY_IS_RAW_PCA8"


def versions():
    """Library versions behind every fit and score."""
    return {"torch": str(torch.__version__), "numpy": np.__version__, "scipy": scipy.__version__}


def check_fixed():
    """Raise unless all roles are disjoint in BAND and the marginal map is the audited source."""
    used = [base for plan in PLANS.values() for key in plan.keys.values()
            for base in range(key.first, key.first + key.n_base)]
    if len(set(used)) < len(used) or not set(used) <= set(BAND):
        raise ValueError("R29-L03 roles share a replicate or leave their band")
    source = Path(normal_scores.__file__).read_bytes()
    l12._match("normal_scores.py sha256", e0._sha256(source), MAP["sha256"])


def read_cell(cell, csv):
    """Lineage of one cell, if the exact pilot table and regenerated fit rows agree."""
    study = STUDIES[cell]
    profile = study.screen.profile
    rows, payload = a1._fit_rows(cell, profile), e0.recipe_payload(profile)
    sets = {role: {"n": len(part), "sha256": array_sha256(part)} for role, part in rows.items()}
    identity = {
        "profile": profile.name, "cell": cell, "seed": e0.SEED, "world_id": profile.world_id,
        "init_id": study.init_id, "device": study.device,
        "recipe_sha256": risk._json_sha256(payload)}
    source = l12.load_source(csv, study, {
        **identity, "pretrain_sha256": sets[PRETRAIN]["sha256"],
        "pre_dev_sha256": sets[PRE_DEV]["sha256"], "source": l03.SOURCE,
        "protocol": l03.PROTOCOL_NAME, "role": PRETRAIN, "status": train.COMPLETE})
    initial = {source[arm]["initial_encoder_sha256"] for arm in l13.ENCODERS}
    l12._match(f"{cell} number of initial encoders", len(initial), 1)
    return Lineage(rows, source, {
        **identity, **payload, "checkpoint_rule": PROTOCOL.checkpoint_rule, "sets": sets})


def load_views(cell, lineage, directory, *, device):
    """{view: l24.FrozenView} of four retained encoders and PCA8 that match the pilot exactly."""
    study = STUDIES[cell]
    device = train.resolve_device(device)
    l12._match("device", str(device), study.device)
    manifest, views = l12.check_manifest(directory, lineage.manifest), {}
    families = [l12.load_encoder(arm, directory, lineage.rows, study, lineage.source[arm], device)
                for arm in NEURAL]
    families.append(l12.linear_family(lineage.rows[PRETRAIN]))
    for name, family in zip((*NEURAL, PCA), families):
        key = (l12.DIRECT if name == PCA else l12.TOKEN), name, WIDTH
        view = family.views[key]
        l24._check_fit(key, view.fields)
        fields = MappingProxyType({**view.fields, "manifest_sha256": manifest})
        views[name] = l24.FrozenView(fields, family.encode, view.project)
    l12._match(f"{cell} PCA state_sha256", views[PCA].fields["state_sha256"],
               lineage.source[PCA]["state_sha256"])
    return views


def run_fit(csv, directory, output, *, device):
    """Fit the nonlinear family once with the L03 recipe, keep it, and reopen it as a stored one.

    The table and the states are kept even if they do not repeat the pilot, which then raises.
    """
    cell = NONLINEAR_SHARED
    study, lineage = STUDIES[cell], read_cell(cell, csv)
    l12._match("device", str(train.resolve_device(device)), study.device)
    results, fitted = l13.freeze_encoders(
        lineage.rows, study.screen.profile, study.init_id, train.resolve_device(device))
    rows = [{"schema": SCHEMA, "cell": cell, "world_id": study.screen.profile.world_id,
             "init_id": study.init_id, "device": study.device, **row,
             "pilot_state_sha256": lineage.source[arm]["state_sha256"]}
            for arm, (row, _) in fitted.items()]
    manifest = {
        **lineage.manifest, "work_item": WORK, "versions": versions(),
        "token_pca_sha256": {arm: row.get("readout_sha256") for arm, (row, _) in fitted.items()}}
    digest = e0.publish(pd.DataFrame(rows), output, checkpoint_dir=directory, results=results,
                        manifest=manifest)
    print(f"{output.name} rows={len(rows)} csv_sha256={digest}", flush=True)
    return load_views(cell, lineage, directory, device=device)


def make_lock(lineages):
    """Every choice fixed before a row of BAND is drawn, with the pilot states and sources."""
    modules = (l03, l12, l13, l24, risk, b01, b02, b03, kernels, b15, f28, ic, pc, pr, cr, f28r, tg,
               tp, d0, linear, a1, monitor, r0, readout, reconstruction, e0, train, audit_metrics,
               normal_scores)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "scopes": tp.SCOPES,
        "status": "LOCKED_BEFORE_NORM_CAL_HOLD_AND_ALT", "n_independent_worlds": 1,
        "roles": {plan.name: {role: ic.identity(
            key, plan.world_id, ic.SIZES[CENTER] if role == ic.CENTER_FIT else TICKS)
            for role, key in plan.keys.items()} for plan in PLANS.values()},
        "band": [BAND.start, BAND.stop], "cells": CELLS,
        "reuse": "CELLS_ARMS_CONDITIONS_AND_TARGETS_OF_A_ROLE_SHARE_BASES_AND_INNOVATIONS",
        "stage_order": [NORM, CAL, "FREEZE_CUTS", HOLD, ALT], "retuning": "NONE",
        "conditions": b01.STRATA, "nuisance_first_tick": ONSET + 1, "targets": TARGETS,
        "kl_alt_null": b01.KL, "episode": {**CASE._asdict(), "last": CASE.last},
        "arms": {cell: {name: {**arm._asdict(), **tp.RULES[arm.kind], "access": access(cell, name)}
                        for name, arm in ARMS[cell].items()} for cell in CELLS},
        "exposure": {
            PRETRAIN: "SAME_ROWS_FOR_ENCODERS_READOUTS_MARGINAL_MAP_AND_EVERY_PCA",
            PRE_DEV: "LOGGED_BY_TRAINED_ENCODERS_ONLY", ic.CENTER_FIT: "ODD_ARMS_ONLY",
            "NORM_CAL_HOLD_ALT": "SAME_BASES_FOR_EVERY_ARM"},
        "marginal_map": MAP, "tick_ranges": PHASES, "geometry": b02.DIAGONAL,
        "normalization": "OWN_CODES_ON_ONE_CLEAN_NORM_COHORT_OF_THE_CELL",
        "comparisons": COMPARISONS, "primary_pairs": PRIMARY_PAIRS, "metrics": tp.METRICS,
        "loss_caps": {"useful_loss": monitor.LOSS_CAP, "episode_loss": CASE.n_changed},
        "detector": tp.PAGE, "windows": kernels.WINDOWS, "clock": f28.CLOCK, "endpoint": pc.PLUS,
        "alpha": pc.ALPHA, "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "reading": {
            "cell": NONLINEAR_SHARED, "metric": f28.USEFUL_LOSS, "contrasts": PRIMARY_PAIRS,
            "interval": "POINTWISE_95_AS_RETURNED_OR_ABSENT", "status": REVIEW,
            "decision": "LEFT_TO_OWNER_WITH_ATTAINED_HOLD_RISKS"},
        "pilot": {cell: study.source_sha256 for cell, study in STUDIES.items()},
        "encoders": {cell: {
            **{arm: {name: lineage.source[arm][name] for name in PINNED} for arm in NEURAL},
            PCA: {"state_sha256": lineage.source[PCA]["state_sha256"]}}
            for cell, lineage in lineages.items()},
        "versions": versions(),
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, digest, lineages):
    """Raise unless the published lock has this digest and this code gives it again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock(lineages)
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))


def make_world(plan, cell):
    """Generator of one cell; both cells have the same loadings, targets and draws."""
    return d0.make_world(e0.SEED, plan.world_id, nonlinear=cell == NONLINEAR_SHARED)


def draw(plan, cell, role, place, bases):
    """Observed sign +1 rows (base, 375, 64) of some bases of one role at one place.

    place is (target or NONE, condition). The change is added in the linear source at the ticks
    of CASE only, and X2 doubles the private source from tick 126 on.
    """
    (target, condition), key, world = place, plan.keys[role], make_world(plan, cell)
    if target == NONE:
        paths = np.stack([d0.sample_rows(world, key.role, TICKS, replicate=base) for base in bases])
    else:
        goal = d0.make_target(world, target, b01.KL)
        twins = [d0.sample_pair(world, goal, replicate=base) for base in bases]
        null, changed = map(np.stack, zip(*twins))
        paths = np.where(CASE.changed[:, None], changed, null)
    return r0.apply_stratum(paths, condition, world.nonlinear)


def known_inverse(rows):
    """Privileged source rows: sinh undoes the asinh of the odd columns."""
    source = np.array(rows, dtype=np.float64)
    source[:, 1::2] = np.sinh(source[:, 1::2])
    return source


def fit_center(plan, cell):
    """Mean of the separate observed CENTER_FIT rows of one cell, by the F28-L01 estimator."""
    key, size = plan.keys[ic.CENTER_FIT], ic.SIZES[CENTER]
    rows = d0.sample_rows(make_world(plan, cell), key.role, size, replicate=key.first)
    return ic.fit_center(rows, size, role=ic.CENTER_FIT)


def make_inputs(plan, cell, views, pretrain):
    """Inputs of one cell: the given frozen views, the PCAs fitted here and the input center."""
    normal = normal_scores.fit_normal_scores(pretrain)
    fitted = {NORMAL: linear.fit_pca(normal.transform(pretrain).z, PRETRAIN, WIDTH)}
    views = {**views, NORMAL: fitted[NORMAL].transform}
    if cell == NONLINEAR_SHARED:
        fitted[INVERSE] = linear.fit_pca(known_inverse(pretrain), PRETRAIN, WIDTH)
        views[INVERSE] = lambda rows: fitted[INVERSE].transform(known_inverse(rows))
    states = {name: getattr(view, "fields", {}).get("state_sha256")
              for name, view in views.items()}
    for name, part in fitted.items():
        digests = map(array_sha256, (part.mean, part.gain, part.weights))
        states[name] = e0._sha256("".join(digests).encode())
    return Inputs(views, normal, fit_center(plan, cell), states)


def score_marginals(normal, rows):
    """(normal scores of paths, {tick range: (2, 64) lower and upper clipping counts})."""
    z, clipped = np.empty_like(rows), {}
    for phase, (first, last) in PHASES.items():
        part = rows[:, first - 1:last]
        found = normal.transform(part.reshape(-1, OBS_DIM))
        z[:, first - 1:last] = found.z.reshape(part.shape)
        clipped[phase] = np.stack([found.lower_clipped, found.upper_clipped])
    return z, clipped


def encode(cell, inputs, rows):
    """({arm: (base, tick, width) codes}, {view: largest code by column}, clipping counts)."""
    scored, clipped = score_marginals(inputs.normal, rows)
    direct = {name: view for name, view in inputs.views.items() if name not in (*NEURAL, NORMAL)}
    stored = {
        **ic.encode({name: inputs.views[name] for name in NEURAL}, rows,
                    {CENTER: inputs.center.value}),
        **ic.encode(direct, rows, {}), **ic.encode({NORMAL: inputs.views[NORMAL]}, scored, {})}
    codes = {}
    for name, (view, kind, width) in ARMS[cell].items():
        found = ic.odd(stored[view], 1) if kind == ODD else stored[view][:, 0]
        codes[name] = found[..., :width]
    return codes, {view: np.abs(part).max(axis=(0, 1, 2)) for view, part in stored.items()}, clipped


def fit_arms(cell, codes, sizes):
    """{arm: b02.Fit} of CLEAN NORM codes; a column that is constant in NORM raises."""
    fits = {}
    for name, arm in ARMS[cell].items():
        if arm.kind == ODD:
            fit = tg.fit_zero(codes[name], sizes[arm.view])
        else:
            fit = b02.fit_geometry(codes[name].reshape(-1, arm.width), role=NORM)
        if fit.status != train.COMPLETE or not fit.reference.active.all():
            raise ValueError(f"{cell} {name} has a constant column in NORM")
        fits[name] = fit
    return fits


def score_arms(cell, fits, codes):
    """{arm: (base, 375) Page scores}; arms with the same codes share one reading."""
    scored = {}
    for name, arm in ARMS[cell].items():
        if arm not in scored:
            scored[arm] = tp.score(name, fits[name], codes[name])
    return {name: scored[arm] for name, arm in ARMS[cell].items()}


def batch_codes(inputs, arm, rows):
    """Codes of one arm for one batch of rows, with every pass that it needs online."""
    view = inputs.views[arm.view]
    if arm.kind == ODD:
        return (view(rows) - view(ic.reflect(rows, inputs.center.value))) / 2.0
    if arm.view == NORMAL:
        rows = inputs.normal.transform(rows).z
    return view(rows)[:, :arm.width]


def clip_rows(cell, role, key, clipped):
    """SATURATION rows of one role, one per target, condition, tick range and column."""
    rows = []
    for (target, condition, phase), (lower, upper) in clipped.items():
        first, last = PHASES[phase]
        rows.extend({
            "schema": SCHEMA, "cell": cell, "role": role, "generator_role": key.role,
            "target": target, "condition": condition, "tick_range": phase, "column": column,
            "observed_map": "ASINH" if cell == NONLINEAR_SHARED and column % 2 else "IDENTITY",
            "n_entries": key.n_base * (last - first + 1), "lower_clipped": int(lower[column]),
            "upper_clipped": int(upper[column])} for column in range(OBS_DIM))
    return rows


def prepare(plan, inputs, **identity):
    """(Job, SATURATION rows) with the NORM fits and costs of both cells; it draws NORM alone."""
    key, place, fits, norm, cost, clipped = plan.keys[NORM], PLACES[NORM][0], {}, {}, {}, []
    for cell, part in inputs.items():
        rows = draw(plan, cell, NORM, place, range(key.first, key.first + key.n_base))
        codes, sizes, counts = encode(cell, part, rows)
        fits[cell] = fit_arms(cell, codes, sizes)
        norm[cell] = {
            **ic.identity(key, plan.world_id, TICKS), "condition": CLEAN,
            "input_sha256": array_sha256(rows), "states": part.states,
            "marginal_map_sha256": array_sha256(part.normal.sorted_train),
            "center": {"n_rows": part.center.n_rows, "rows_sha256": part.center.rows_sha256,
                       "center_sha256": array_sha256(part.center.value)},
            "transforms": {name: b02.transform_sha256(fit, b02.DIAGONAL)
                           for name, fit in fits[cell].items()}}
        batch = rows.reshape(-1, OBS_DIM)[:b01.ENCODE_ROWS]
        cost[cell] = {name: tg._median_seconds(partial(batch_codes, part, arm, batch))
                      for name, arm in ARMS[cell].items()}
        clipped += clip_rows(cell, NORM, key, {(*place, phase): found
                                               for phase, found in counts.items()})
    return Job(plan, inputs, fits, b03._plain(norm), cost, **identity), clipped


def stream(job, cell, role, read):
    """Found of one role, with the values that read(cell, arm, scores) keeps of every path.

    All places have equal rows through tick 125 and must have equal scores there.
    """
    key, places = job.plan.keys[role], PLACES[role]
    bases, shape = range(key.first, key.first + key.n_base), (key.n_base, TICKS)
    whole, even = ({place: b01._stream_digest((*shape, width)) for place in places}
                   for width in (OBS_DIM, OBS_DIM // 2))
    values, clipped, sample = {}, {}, {}
    for start in range(0, key.n_base, b03.CHUNK):
        prefix = {}
        for place in places:
            rows = draw(job.plan, cell, role, place, bases[start:start + b03.CHUNK])
            whole[place].update(rows.tobytes())
            even[place].update(rows[..., ::2].tobytes())
            codes, _, counts = encode(cell, job.inputs[cell], rows)
            for phase, found in counts.items():
                clipped[(*place, phase)] = clipped.get((*place, phase), 0) + found
            for name, scores in score_arms(cell, job.fits[cell], codes).items():
                early = prefix.setdefault(name, scores[:, :ONSET])
                if not np.array_equal(scores[:, :ONSET], early, equal_nan=True):
                    raise ValueError(f"{role} {cell} {name} scores differ before tick {ONSET + 1}")
                values.setdefault((name, *place), []).append(read(cell, name, scores))
                sample.setdefault((name, *place), scores[:SAMPLE])
    whole, even = ({" ".join(place): digest.hexdigest() for place, digest in part.items()}
                   for part in (whole, even))
    return Found({place: np.concatenate(part) for place, part in values.items()}, whole, even,
                 clipped, sample)


def collect(job, role, read):
    """({cell: Found}, record fields, SATURATION rows) of one role in both paired cells."""
    key = job.plan.keys[role]
    found = {cell: stream(job, cell, role, read) for cell in CELLS}
    l12._match(f"{role} even columns of both cells",
               found[NONLINEAR_SHARED].even, found[LINEAR_SHARED].even)
    private, clipped = {}, []
    for cell, part in found.items():
        path, arrays = job.private / f"{role}-{cell}.npz", {}
        for kind, stored in (("values", part.values), ("scores", part.sample)):
            arrays.update({"-".join((*place, kind)): array for place, array in stored.items()})
        with open(path, "xb") as file:
            np.savez(file, **arrays)
        private[cell] = e0._sha256(path.read_bytes())
        clipped += clip_rows(cell, role, key, part.clipped)
    return found, {
        "cohort": ic.identity(key, job.plan.world_id, TICKS), "private_sha256": private,
        "input_sha256": {cell: part.inputs for cell, part in found.items()}}, clipped


def write_record(job, stage, **body):
    """Write one published JSON file once; returns its file digest."""
    path = job.results / f"{stage}.json"
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "work_item": WORK, "stage": stage, "plan": job.plan.name,
        "scope": tp.SCOPES[job.plan.name], "lock_sha256": job.lock_sha256,
        "code_commit": job.code_commit, **body}), path)
    digest = e0._sha256(path.read_bytes())
    print(f"{job.plan.name} {path.name} sha256={digest}", flush=True)
    return digest


def read_record(job, stage, digest):
    """Content of one published JSON file of this run, if its file digest is the given one."""
    data = (job.results / f"{stage}.json").read_bytes()
    l12._match(f"{stage}.json sha256", e0._sha256(data), digest)
    body, names = json.loads(data), ("schema", "stage", "plan", "lock_sha256")
    l12._match(f"{stage}.json identity", [body[name] for name in names],
               [SCHEMA, stage, job.plan.name, job.lock_sha256])
    return body


def run_cal(job):
    """(file digest, SATURATION rows) after every composite cut of both cells is on disk."""
    found, fields, clipped = collect(job, CAL, lambda cell, name, scores: scores.max(axis=1))
    key, cuts = job.plan.keys[CAL], []
    for cell, name in OWNERS:
        maxima = {condition: found[cell].values[name, NONE, condition][:, None]
                  for condition in b01.STRATA}
        cut = pc.calibrate(maxima, np.arange(key.first, key.first + key.n_base))[pc.PLUS]
        cuts.append({"cell": cell, "arm": name, "cut": asdict(cut)})
    return write_record(
        job, CAL, **fields, norm=job.norm, code_median_seconds=job.cost, cuts=cuts), clipped


def read_cuts(job, digest):
    """{(cell, arm): Threshold} of CAL.json, if NORM is its own and each cut is the composite."""
    body, cuts = read_record(job, CAL, digest), {}
    l12._match("CAL NORM", body["norm"], job.norm)
    l12._match("CAL arms", [(row["cell"], row["arm"]) for row in body["cuts"]], list(OWNERS))
    for row in body["cuts"]:
        cut = cr.threshold(row["cut"]["stratum_boundaries"], job.plan.keys[CAL].n_base)
        l12._match(f"{row['cell']} {row['arm']} composite cut", row["cut"],
                   b03._plain(asdict(cut)))
        cuts[row["cell"], row["arm"]] = cut
    return cuts


def read_hits(cuts):
    """read of stream that keeps first strict crossings of the frozen cuts."""
    return lambda cell, name, scores: monitor.first_alarms(scores, cuts[cell, name])


def run_hold(job, cal):
    """(file digest, SATURATION rows) of both attained null risks at the cuts of CAL.json."""
    cuts = read_cuts(job, cal)
    found, fields, clipped = collect(job, HOLD, read_hits(cuts))
    risks = {(cell, name, condition): tp.alarm_fields(found[cell].values[name, NONE, condition])
             for (cell, name), condition in product(OWNERS, b01.STRATA)}
    table = build_table(job, HOLD, found, cuts, risks, cal_sha256=cal)
    return write_record(
        job, HOLD, **fields, cal_sha256=cal, rows=len(table),
        csv_sha256=e0.publish(table, job.results / f"{HOLD}.csv"),
        risks=[{"cell": cell, "arm": name, "condition": condition, **part}
               for (cell, name, condition), part in risks.items()]), clipped


def run_alt(job, cal, hold):
    """(file digest, SATURATION rows, evidence, table) of ALT, beside the risks of HOLD.json."""
    cuts, record = read_cuts(job, cal), read_record(job, HOLD, hold)
    l12._match("HOLD cal_sha256", record["cal_sha256"], cal)
    risks = {(row.pop("cell"), row.pop("arm"), row.pop("condition")): row
             for row in record["risks"]}
    found, fields, clipped = collect(job, ALT, read_hits(cuts))
    table = build_table(job, ALT, found, cuts, risks, cal_sha256=cal, hold_sha256=hold)
    evidence = read_evidence(found[NONLINEAR_SHARED].values)
    world = make_world(job.plan, LINEAR_SHARED)
    targets = {kind: risk._json_sha256(asdict(d0.make_target(world, kind, b01.KL)))
               for kind in TARGETS}
    digest = write_record(
        job, ALT, **fields, cal_sha256=cal, hold_sha256=hold, rows=len(table), evidence=evidence,
        target_sha256=targets, csv_sha256=e0.publish(table, job.results / f"{ALT}.csv"))
    return digest, clipped, evidence, table


def read_evidence(hits):
    """Primary useful-loss contrasts at every nonlinear target and condition, with no verdict."""
    points = []
    for place in PLACES[ALT]:
        loss = {name: tp.base_values(hits[(name, *place)])[f28.USEFUL_LOSS]
                for name in (JEPA8, NORMAL8, RAW8)}
        points.append({"target": place[0], "condition": place[1], "contrasts": [
            {"arm": left, "reference_arm": right,
             **b03.contrast(f28.USEFUL_LOSS, loss[left], loss[right])}
            for left, right in PRIMARY_PAIRS]})
    return {"status": REVIEW, "points": points}


def side(job, cuts, risks, cell, name):
    """Arm, cut, cost and the attained HOLD risks of both conditions."""
    arm, cut = ARMS[cell][name], cuts[cell, name]
    fields = {
        "cell": cell, "arm": name, **arm._asdict(), "access": access(cell, name),
        **tp.RULES[arm.kind], "state_sha256": job.inputs[cell].states[arm.view],
        "transform_sha256": job.norm[cell]["transforms"][name], "boundary": cut.boundary,
        "binding_conditions": " ".join(cut.binding), "cost_rows": b01.ENCODE_ROWS,
        "code_median_seconds": job.cost[cell][name]}
    for condition, tag in cr.TAGS.items():
        found = risks[cell, name, condition]
        fields.update({
            f"boundary_{tag}": cut.stratum_boundaries[condition],
            f"hold_risk_{tag}": found["attained_risk"],
            f"hold_n_alarm_{tag}": found["risk_n_alarm_base"],
            f"hold_n_invalid_{tag}": found["risk_n_invalid_base"]})
    return fields


def build_table(job, role, found, cuts, risks, **provenance):
    """ARM rows of every cell and arm, then all rows of COMPARISONS; no row is filtered."""
    key, rows = job.plan.keys[role], []
    read, describe = (
        (tp.alarm_values, tp.alarm_fields) if role == HOLD else (tp.base_values, tp.arm_fields))
    shared = {
        "schema": SCHEMA, "plan": job.plan.name, "scope": tp.SCOPES[job.plan.name],
        "lock_sha256": job.lock_sha256, "code_commit": job.code_commit, **provenance,
        "world_id": job.plan.world_id, "n_independent_worlds": 1, "role": role,
        "generator_role": key.role, "first_replicate": key.first, "detector": tp.PAGE,
        "alpha": pc.ALPHA, "endpoint": pc.PLUS, "reading": pr.READINGS[role, pc.PLUS],
        **f28.CLOCK, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}
    for place, (cell, name) in product(PLACES[role], OWNERS):
        rows.append({**shared, **dict(zip(("target", "condition"), place)), "record": r0.ARM,
                     **side(job, cuts, risks, cell, name),
                     **describe(found[cell].values[(name, *place)])})
    for place, (scope, left, right) in product(PLACES[role], COMPARISONS):
        own, other = (side(job, cuts, risks, *owner) for owner in (left, right))
        primary = scope == WITHIN and (left[1], right[1]) in PRIMARY_PAIRS
        row = {**shared, **dict(zip(("target", "condition"), place)), "record": r0.CONTRAST,
               "comparison": scope, "pair_role": PRIMARY if primary else SECONDARY,
               "dim_matched": own["width"] == other["width"], **own,
               **{f"reference_{name}": value for name, value in other.items()}}
        hits = (found[cell].values[(name, *place)] for cell, name in (left, right))
        rows.extend({**row, **fields} for fields in tp.contrast_fields(read, *hits))
    return pd.DataFrame(rows)


def run_job(plan, inputs, *, results, private, **identity):
    """Run every stage of one plan in its fixed order; returns (ALT table, evidence)."""
    started = time.perf_counter()
    results.mkdir()
    private.mkdir(mode=0o700)
    (private / ".gitignore").write_text("*\n")
    job, clipped = prepare(plan, inputs, results=results, private=private, **identity)
    marks = [time.perf_counter()]
    cal, part = run_cal(job)
    clipped += part
    marks.append(time.perf_counter())
    hold, part = run_hold(job, cal)
    clipped += part
    marks.append(time.perf_counter())
    alt, part, evidence, table = run_alt(job, cal, hold)
    clipped += part
    marks.append(time.perf_counter())
    seconds, final = dict(zip((CAL, HOLD, ALT), np.diff(marks).tolist())), PLANS[FINAL].keys
    usage = {"seconds": marks[-1] - started, "stage_seconds": seconds,
             "projected_final_stage_seconds": {
                 role: spent * final[role].n_base / plan.keys[role].n_base
                 for role, spent in seconds.items()},
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if job.device.startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(job.device)
    saturation = e0.publish(pd.DataFrame(clipped), results / "SATURATION.csv")
    write_record(
        job, RUN, status=train.COMPLETE, cal_sha256=cal, hold_sha256=hold, alt_sha256=alt,
        saturation_sha256=saturation, evidence=evidence, usage=usage, versions=versions())
    return table, evidence


def toy_inputs(plan):
    """{cell: Inputs} with four curved toy encoders and the real PCAs on a short PRETRAIN draw."""
    curves, inputs = (lambda x: np.tanh(x) + 0.2 * x ** 2, np.tanh, np.sin, np.arctan), {}

    def view(place, rows):
        """Eight curved sums of two observed columns."""
        return curves[place](rows[:, 8 * place:8 * place + 8] + rows[:, -8:])

    for cell in CELLS:
        pretrain = d0.sample_rows(make_world(plan, cell), PRETRAIN, 2048)
        views = {name: partial(view, place) for place, name in enumerate(NEURAL)}
        views[PCA] = linear.fit_pca(pretrain, PRETRAIN, WIDTH).transform
        inputs[cell] = make_inputs(plan, cell, views, pretrain)
    return inputs


def load_inputs(plan, lineages, directories, *, device):
    """{cell: Inputs} of both verified families; each direct map is fitted on PRETRAIN alone."""
    return {cell: make_inputs(
        plan, cell, load_views(cell, lineage, directories[cell], device=device),
        lineage.rows[PRETRAIN]) for cell, lineage in lineages.items()}


def report(table, evidence):
    """Print the primary nonlinear contrasts beside both attained risks, then the status."""
    rows = table[(table["record"] == r0.CONTRAST) & (table["pair_role"] == PRIMARY)
                 & (table["cell"] == NONLINEAR_SHARED)
                 & table["metric"].isin((b15.BEFORE_OFFSET, f28.USEFUL_LOSS))]
    for row in rows.itertuples():
        print(f"{row.target} {row.condition} {row.arm} minus {row.reference_arm} {row.metric} "
              f"delta={row.delta} lo95={row.lo95} hi95={row.hi95} interval={row.interval} "
              f"status={row.status} n_pairs={int(row.n_pairs)} hold_risk_clean="
              f"{row.hold_risk_clean}/{row.reference_hold_risk_clean} hold_risk_x2="
              f"{row.hold_risk_x2}/{row.reference_hold_risk_x2}")
    print(f"review={evidence['status']}")


def _parser():
    """Command line of the six stages."""
    parser = argparse.ArgumentParser(description="R29-L03 frozen normal-score baseline")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    for stage in ("verify", "fit", "lock", "dev", "final"):
        options, paths = stages.add_parser(stage), {}
        for cell in CELLS:
            name = cell.split("_")[0]
            options.add_argument(f"--{name.lower()}-csv", type=Path, help="exact L03 pilot table",
                                 default=PILOT / f"W101_I0_{name}.csv")
            if stage in ("dev", "final"):
                paths[f"--{name.lower()}-checkpoint-dir"] = "private directory of verified fits"
        if stage == "verify":
            options.add_argument("--cell", choices=CELLS, required=True)
        if stage in ("verify", "fit"):
            paths["--checkpoint-dir"] = "private directory of the four fits, new for stage fit"
        if stage in ("fit", "lock"):
            paths["--output"] = "new file"
        if stage in ("dev", "final"):
            paths.update({"--lock": "file of stage lock", "--results-dir": "new directory",
                          "--private-dir": "new local directory outside the repository"})
            options.add_argument("--lock-sha256", type=pc._digest, required=True,
                                 help="its published lock_sha256")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        if stage != "lock":
            options.add_argument("--device", required=True, help="cuda:0")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    check_fixed()
    if args.stage == "synthetic":
        plan = PLANS[SYNTHETIC]
        with tempfile.TemporaryDirectory(prefix="r29-l03-") as folder:
            report(*run_job(
                plan, toy_inputs(plan), lock_sha256=SYNTHETIC, code_commit=SYNTHETIC, device="cpu",
                results=Path(folder) / "results", private=Path(folder) / "private"))
        return 0
    tables = dict(zip(CELLS, (args.linear_csv, args.nonlinear_csv)))
    if args.stage in ("verify", "fit"):
        directory = args.checkpoint_dir
        if args.stage == "fit":
            if ROOT in directory.resolve().parents or directory.resolve() == args.output.resolve():
                parser.error("--checkpoint-dir must be outside the repository and not --output")
            for path in (args.output, directory):
                e0._check_new(path)
            views = run_fit(tables[NONLINEAR_SHARED], directory, args.output, device=args.device)
        else:
            lineage = read_cell(args.cell, tables[args.cell])
            views = load_views(args.cell, lineage, directory, device=args.device)
        for name, view in views.items():
            print(f"VERIFIED {name} state_sha256={view.fields['state_sha256']}")
    else:
        lineages = {cell: read_cell(cell, csv) for cell, csv in tables.items()}
        if args.stage == "lock":
            e0._check_new(args.output)
            lock = make_lock(lineages)
            b03.write_seal(lock, args.output)
            print(f"{args.output.name} lock_sha256={lock['lock_sha256']}")
        else:
            tp.check_places(parser, args.results_dir, args.private_dir)
            read_lock(args.lock, args.lock_sha256, lineages)
            plan, directories = PLANS[args.stage.upper()], dict(zip(
                CELLS, (args.linear_checkpoint_dir, args.nonlinear_checkpoint_dir)))
            inputs = load_inputs(plan, lineages, directories, device=args.device)
            report(*run_job(
                plan, inputs, lock_sha256=args.lock_sha256, code_commit=args.code_commit,
                device=args.device, results=args.results_dir, private=args.private_dir))
    print(f"stage={args.stage} seconds={time.perf_counter() - started:.1f} {versions()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
