"""F28-L07-K: conditional drift with an unknown direction, the design and FIT/DEV on world 101.

CLI: python -m experiments.dec28_l4_f28_l07 STAGE [...]
    design  --output JSON: every fixed choice; no row is drawn and no encoder is loaded
    smoke   --output-dir DIR --private-dir DIR: both stages below on toy codes, on the CPU
    fit     RUN: FIT.json and the private SEAL.npz
    dev     RUN --fit-sha256 HEX: DEV.csv and DEV.json
RUN is --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA --output-dir DIR
--private-dir DIR. Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained
but one logistic head, nothing is selected on DEV and nothing is overwritten. The JSON file of a
stage is written last.

Question: can accumulated evidence find a change of P(Y | X) at fixed P(X) when no one supplies
its direction? The source is the accepted Y2 concept of ACCESS and B04, at design KL 0.02.

Inputs: 8 columns each of JEPA, RECONSTRUCTION and PCA through L24, and RAW_PROJECTION8, one
seeded orthonormal projection of the 64 standardized columns. No input is chosen by an outcome.

Basis: codes are standardized on HEAD_TRAIN rows and clipped to b in [-1, 1]. LINEAR9 is 1 and b.
SQUARED17 adds b squared. Every column but 1 is centered and scaled to unit SD on the same rows,
so one signed grid ETAS means the same logit SD for each of them. No basis step reads a label.

Probability: one logistic head on the 64 raw columns, fitted on HEAD_TRAIN labels and selected on
HEAD_DEV labels, both before any change. All operational arms share it. TRUE_P0 and TRUE_H read
the generator. They are positive controls under their own labels, and no operational arm gets them.

Clock: at tick t the row X_t comes first and fixes codes, directions and p0. Y_t follows in the
same tick, and the score of t reads both. Evidence accumulates from tick 65, the start grid
STARTS reads no onset, and the change is first present at tick 126.

Search: PAGE is the maximum over directions and tilts of one C03 Page statistic each. MIXTURE is
the log of the average C03 capital over directions, tilts and starts. Each complete joint score
needs one empirical cutoff of its path maximum. A factor has mean one for the true p0 alone, so a
fitted arm is a working score. Page has no anytime guarantee, and none is claimed for any arm.

Roles: PLANS holds the generator keys, all in REGION. CAL, HOLD and ALT are declared and closed:
no stage here can draw them. DEV ranks its own small cutoffs only to exercise the code. They are
discarded, and the WITNESS rows are no evidence about an arm.

MOMENT rows: exact label averages on DIAG rows given X, so they read the generator. alt_drift is
the expected log factor per changed tick. span_share is the share of the local information about
the true direction inside the span of a bank. The best tilt is picked on the same rows, which is
optimistic. These diagnostics reach no score and cannot change the seal.
"""
import argparse
import json
import math
import resource
import time
from functools import partial
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l15 as l15
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b04 as b04
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l06 as l06
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_heads as heads
from experiments import masked_night_linear as linear
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import (
    CLIP, X_ONLY, bounded_features, conditional_scores, fit_kernel, pair_gate)
from experiments.masked_night_data import (
    ALT, CAL, DIAG, HEAD_DEV, HEAD_TRAIN, HOLD, NORM, OBS_DIM, PRETRAIN, TICKS)
from experiments.masked_night_monitor import (
    CONSTANT_RTOL, FIRST_TICK, LOSS_CAP, MEAN_BANK, Reference, first_alarms)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift.monitors import bernoulli_tilt as c03

SCHEMA, DESIGN = "F28_L07_V1", "UNKNOWN_DIRECTION_FINITE_TILT_BANK"
PRODUCTION, TOY, FIT, DEV = "W101_FIT_DEV", "TOY_WITNESS_NOT_EVIDENCE", "FIT", "DEV"
WORLD_ID, KL_TARGET, ALPHA = b04.FINAL.world_id, access.KL_TARGET, access.ALPHA
WIDTH, TRAIN_ROWS, DEV_ROWS = b01.WIDTH, heads.TRAIN_ROWS, heads.DEV_ROWS
C03 = {"commit": "78122b3bc195c9cbeea57d2ce7b7426ff0d258ef",
       "path": "jepadrift/monitors/bernoulli_tilt.py",
       "sha256": "bce2489721b8d53fb77c7233b86666c35b0e1ea1894edf4fe67276b273bd264a"}
JEPA8, RECONSTRUCTION8, PCA8 = "JEPA8", "RECONSTRUCTION8", "PCA8"
RAW8, TRUE_H, RAW_X = "RAW_PROJECTION8", "TRUE_H", "RAW_X64"
FROZEN = {JEPA8: JEPA, RECONSTRUCTION8: RECONSTRUCTION, PCA8: linear.PCA}
INPUTS = (*FROZEN, RAW8)
# Local seed key of the raw projection, apart from the masked-night stream domains.
PROJECTION_KEY, TOY_PRETRAIN, SEAL_FILE = 28071, 2048, "SEAL.npz"
# Each rung is a prefix of the next one, so its size is its number of directions.
RUNGS, TRUE_H1 = {"LINEAR9": 1 + WIDTH, "SQUARED17": 1 + 2 * WIDTH}, "TRUE_H1"
SIZES = {**RUNGS, TRUE_H1: 1}
ETAS = (-0.4, -0.2, -0.1, 0.1, 0.2, 0.4)
STARTS = tuple(range(FIRST_TICK, TICKS + 1, 24))
CLOCK = np.arange(FIRST_TICK, TICKS + 1)
PAGE, MIXTURE = "PAGE_JOINT_MAX", "START_MIXTURE"
START_SEARCH = {PAGE: "EVERY_TICK", MIXTURE: f"UNIFORM_OVER_{len(STARTS)}_STARTS"}
FITTED, TRUE = "FITTED_P0", "TRUE_P0"
P0_ACCESS = {FITTED: c03.FROZEN_ESTIMATE, TRUE: c03.GENERATOR_TRUTH}
ACCESS = {
    (FITTED, False): "OPERATIONAL", (TRUE, False): "PRIVILEGED_P0_CONTROL",
    (FITTED, True): "PRIVILEGED_DIRECTION_CONTROL",
    (TRUE, True): "PRIVILEGED_P0_AND_DIRECTION_CONTROL"}
DEV_MOMENT, DEV_RANK = "DEV_MOMENT", "DEV_RANK"
DEV_RISK, DEV_EPISODE = "DEV_RISK", "DEV_EPISODE"
MOMENT, WITNESS = "MOMENT", "WITNESS"


class Cohort(NamedTuple):
    """Generator role, first replicate, number of replicates and rows of each replicate."""
    role: str
    first: int
    n_base: int
    n_rows: int


# No other study of the snapshot uses a replicate of this region.
REGION = range(7400000, 7500000)
CLOSED = {CAL: Cohort(CAL, 7410000, 512, TICKS), HOLD: Cohort(HOLD, 7420000, 1024, TICKS),
          ALT: Cohort(ALT, 7430000, 128, TICKS)}
PLANS = {
    PRODUCTION: {
        HEAD_TRAIN: Cohort(HEAD_TRAIN, 7400000, 1, TRAIN_ROWS),
        HEAD_DEV: Cohort(HEAD_DEV, 7400001, 1, DEV_ROWS),
        NORM: Cohort(NORM, 7400002, 1, 4096), DEV_MOMENT: Cohort(DIAG, 7400003, 1, 8192),
        DEV_RANK: Cohort(DIAG, 7401000, 64, TICKS), DEV_RISK: Cohort(DIAG, 7402000, 32, TICKS),
        DEV_EPISODE: Cohort(ALT, 7403000, 16, TICKS), **CLOSED},
    TOY: {
        HEAD_TRAIN: Cohort(HEAD_TRAIN, 7490000, 1, TRAIN_ROWS),
        HEAD_DEV: Cohort(HEAD_DEV, 7490001, 1, DEV_ROWS),
        NORM: Cohort(NORM, 7490002, 1, 512), DEV_MOMENT: Cohort(DIAG, 7490003, 1, 1024),
        DEV_RANK: Cohort(DIAG, 7491000, 20, TICKS), DEV_RISK: Cohort(DIAG, 7492000, 4, TICKS),
        DEV_EPISODE: Cohort(ALT, 7493000, 2, TICKS)}}
OPEN = {FIT: (HEAD_TRAIN, HEAD_DEV),
        DEV: (NORM, DEV_MOMENT, DEV_RANK, DEV_RISK, DEV_EPISODE)}
GATES = {
    CAL: ["APPROVED_FIT_JSON", "APPROVED_DEV_JSON", "SEPARATE_DELIVERY_OF_THIS_STAGE"],
    HOLD: ["APPROVED_CAL_JSON_WITH_EVERY_JOINT_CUTOFF"], ALT: ["APPROVED_HOLD_JSON"]}
SOURCES = (
    "dec26_l4_access", "dec26_l4_l12", "dec26_l4_l15", "dec26_l4_l24", "dec26_l4_risk",
    "dec27_l4_b01", "dec27_l4_b03", "dec27_l4_b04", "dec28_l4_f28_l06", "dec28_l4_f28_l07",
    "jepa_cond/audit_metrics", "masked_night_conditional_data", "masked_night_conditional_run",
    "masked_night_conditional_screen", "masked_night_data", "masked_night_heads",
    "masked_night_linear", "masked_night_monitor", "masked_night_monitor_run")


class Arm(NamedTuple):
    """One complete bank: its p0, its input or TRUE_H, and its rung."""
    p0: str
    direction: str
    rung: str


ARMS = (*(Arm(*one) for one in product(P0_ACCESS, INPUTS, RUNGS)),
        *(Arm(p0, TRUE_H, TRUE_H1) for p0 in P0_ACCESS))
CELLS = tuple(product(ARMS, (PAGE, MIXTURE)))
# The negative check scores raw X with the accepted two-window mean bank and sees no label.
X_CELL = Arm("NO_P0", RAW_X, X_ONLY), MEAN_BANK


class Basis(NamedTuple):
    """HEAD_TRAIN center and scale of 8 codes, then mean and SD of the 17 bounded columns."""
    center: np.ndarray
    scale: np.ndarray
    mean: np.ndarray
    spread: np.ndarray


class Seal(NamedTuple):
    """Everything that FIT fixes: the shared head, {input: Basis} and the SD of the true h."""
    head: heads.Head
    bases: dict
    h_scale: float


class Study(NamedTuple):
    """Frozen inputs {name: rows (n, 64) -> codes (n, 8)}, the Y2 concept and their identity."""
    views: dict
    concept: y0.Concept
    identity: dict


def check_plans():
    """Raise unless every replicate lies in REGION and belongs to one cohort alone."""
    used = [base for plan in PLANS.values() for key in plan.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the region", [base for base in used if base not in REGION], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def open_cohort(scope, role, stage):
    """The Cohort of a role, if this stage may draw it."""
    if role not in OPEN[stage]:
        raise ValueError(f"{role} is closed in stage {stage}")
    return PLANS[scope][role]


def budget(cell):
    """Access, joint search size and label use of one complete score."""
    arm, statistic = cell
    fields = {**arm._asdict(), "statistic": statistic}
    if cell == X_CELL:
        return {**fields, "access": "X_ONLY_NEGATIVE_CHECK", "head_train_labels": 0,
                "head_dev_labels": 0, "monitored_labels_per_path": 0}
    known, fitted, size = arm.direction == TRUE_H, arm.p0 == FITTED, SIZES[arm.rung]
    return {
        **fields, "access": ACCESS[arm.p0, known], "p0_access": P0_ACCESS[arm.p0],
        "h_access": c03.GENERATOR_TRUTH if known else c03.PREDICTABLE, "n_directions": size,
        "n_etas": len(ETAS), "n_streams": size * len(ETAS),
        "start_search": START_SEARCH.get(statistic), "basis_labels": 0,
        "head_train_labels": TRAIN_ROWS if fitted else 0,
        "head_dev_labels": DEV_ROWS if fitted else 0,
        "monitored_labels_per_path": len(CLOCK)}


def design():
    """Every fixed choice of the study as strict JSON, with the digests of the files behind it."""
    check_plans()
    root = Path(__file__).parent
    l12._match("C03 source sha256", e0._sha256(Path(c03.__file__).read_bytes()), C03["sha256"])
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "seed": e0.SEED, "world_id": WORLD_ID,
        "init_id": b01.UNIT.init_id, "source": "Y2_CONDITIONAL_CONCEPT", "kl_target": KL_TARGET,
        "expected_true_llr_in_useful_window": KL_TARGET * LOSS_CAP, "clock": l12.HORIZON,
        "within_tick": ["X", "CODES_DIRECTIONS_AND_P0", "LABEL", "SCORE"],
        "label_delay_ticks": y2.LABEL_DELAY, "scored_label_ticks": [FIRST_TICK, TICKS],
        "region": [REGION.start, REGION.stop - 1], "plans": {
            scope: {role: key._asdict() for role, key in plan.items()}
            for scope, plan in PLANS.items()},
        "open": OPEN, "closed": list(CLOSED), "gates": GATES, "inputs": INPUTS,
        "raw_projection": "SEEDED_ORTHONORMAL_OF_64_STANDARDIZED_COLUMNS",
        "raw_projection_key": PROJECTION_KEY, "clip_sd": CLIP, "rungs": RUNGS,
        "basis_fit": {"role": HEAD_TRAIN, "rows": TRAIN_ROWS, "labels": 0},
        "etas": ETAS, "eta_unit": "LOGIT_SD_OF_A_UNIT_DIRECTION", "mixture_starts": STARTS,
        "p0": {"head": heads.LOGISTIC, "input": "RAW64", "train_labels": TRAIN_ROWS,
               "dev_labels": DEV_ROWS, "shared_by": "EVERY_FITTED_P0_ARM"},
        "cells": [budget(cell) for cell in (*CELLS, X_CELL)],
        "cutoff": "ONE_STRICT_RANK_CUTOFF_OF_THE_COMPLETE_JOINT_CAL_PATH_MAXIMUM_PER_CELL",
        "alpha": ALPHA, "endpoints": [r0.LOSS, r0.USEFUL, r0.PREALARM, "DELAY", "HOLD_RISK"],
        "primary": {"p0": FITTED, "rung": "SQUARED17", "statistic": PAGE, "metric": r0.LOSS,
                    "contrasts": [[JEPA8, name] for name in INPUTS[1:]]},
        "secondary": ["SQUARED17_MINUS_LINEAR9", "START_MIXTURE_MINUS_PAGE",
                      "TRUE_P0_MINUS_FITTED_P0", "TRUE_H_MINUS_EACH_INPUT"],
        "selection": "NONE_AFTER_FIT_AND_EVERY_CELL_ADVANCES_TOGETHER",
        "stop_rule": "IF_ALL_INPUTS_FAIL_WHILE_TRUE_H_SUCCEEDS_REPORT_A_DIRECTION_ACCESS_GAP",
        "expansion": {"at_most_once": {CAL: 2048, HOLD: 4096, ALT: 256}, "keys": "FRESH"},
        "fitted_p0_exactness": "NOT_CLAIMED", "anytime_validity": "NOT_CLAIMED",
        "risk_equivalence": risk.NOT_ESTABLISHED, "c03": C03, "sources": {
            name: e0._sha256((root / f"{name}.py").read_bytes()) for name in SOURCES}})


def raw_projection(rows):
    """Fixed RAW_PROJECTION8 map; PRETRAIN rows give its column scaling and nothing else."""
    raw = linear.fit_raw(rows, PRETRAIN)
    draw = d0._rng(e0.SEED, PROJECTION_KEY, WORLD_ID).standard_normal((OBS_DIM, WIDTH))
    basis, upper = np.linalg.qr(draw)
    weights = np.ascontiguousarray(basis * np.where(np.diag(upper) < 0, -1.0, 1.0))
    return linear.LinearEncoder(RAW8, WIDTH, raw.mean, raw.gain, weights)


def make_study(frozen, rows, identity):
    """Study of three frozen inputs and the raw projection scaled on these PRETRAIN rows."""
    concept = y0.make_concept(d0.make_world(e0.SEED, WORLD_ID), KL_TARGET)
    projection = raw_projection(rows)
    views = {**frozen, RAW8: projection.transform}
    l12._match("inputs", tuple(views), INPUTS)
    law = [y0.COLUMNS, concept.center, concept.scale, concept.lam]
    return Study(views, concept, b03._plain({
        **identity, "n_pretrain": len(rows), "pretrain_sha256": array_sha256(rows),
        "raw_projection_sha256": array_sha256(projection.weights),
        "direction_sha256": risk._json_sha256(law), "lam": concept.lam,
        "kl_fit": concept.fit_kl, "kl_audit": concept.audit_kl, "kl_audit_se": concept.audit_se}))


def load_study(source_csv, checkpoint_dir, *, device):
    """Study of the frozen L24 views, after every lineage check of L12, L24 and B01."""
    found = l24.load_views(source_csv, checkpoint_dir, device=device)
    world = d0.make_world(e0.SEED, WORLD_ID)
    shared, identities = b01._lineage(found, world)
    rows = d0.sample_rows(world, PRETRAIN, shared["n_pretrain"])
    l12._match("PRETRAIN sha256", array_sha256(rows), shared["pretrain_sha256"])
    frozen = {name: found[arm] for name, arm in FROZEN.items()}
    return make_study(frozen, rows, {
        "lineage": shared, "frozen": {name: identities[arm] for name, arm in FROZEN.items()}})


def toy_study():
    """Study of two curved toy codes and a PCA of few rows, for a run without checkpoints."""
    def view(first, rows):
        """Eight shared columns with an odd and an even part."""
        part = rows[:, first:first + WIDTH]
        return np.tanh(part) + 0.2 * part ** 2

    rows = d0.sample_rows(d0.make_world(e0.SEED, WORLD_ID), PRETRAIN, TOY_PRETRAIN)
    frozen = {JEPA8: partial(view, 0), RECONSTRUCTION8: partial(view, WIDTH),
              PCA8: linear.fit_pca(rows, PRETRAIN, WIDTH).transform}
    return make_study(frozen, rows, {"frozen": TOY})


def encode(views, x):
    """{input: (..., 8) codes} of raw rows (..., 64), in the padded batches of B01."""
    parts = {name: [] for name in views}
    for rows, kept in b01.encode_batches([x.reshape(-1, OBS_DIM)]):
        for name, view in views.items():
            parts[name].append(l24._check(f"{name} codes", view(rows), WIDTH)[:kept])
    return {name: np.concatenate(found).reshape(*x.shape[:-1], WIDTH)
            for name, found in parts.items()}


def _columns(center, scale, codes):
    """1, the bounded codes b and b squared: (..., 17) columns in [-1, 1]."""
    bounded = bounded_features(Reference(center, scale, np.ones(WIDTH, dtype=bool)), codes)
    return np.concatenate([np.ones((*bounded.shape[:-1], 1)), bounded, bounded ** 2], axis=-1)


def fit_basis(codes, role):
    """Basis of one input from unlabeled prechange HEAD_TRAIN codes (n, 8)."""
    if role != HEAD_TRAIN:
        raise ValueError(f"a basis is fitted on {HEAD_TRAIN} rows only, got {role!r}")
    center, scale = codes.mean(axis=0), codes.std(axis=0)
    if not (scale > CONSTANT_RTOL * np.abs(codes).max(axis=0)).all():
        raise ValueError("every code column must vary on the fit rows")
    columns = _columns(center, scale, codes)
    mean, spread = columns.mean(axis=0), columns.std(axis=0)
    mean[0], spread[0] = 0.0, 1.0
    return Basis(center, scale, mean, spread)


def directions(basis, codes):
    """(..., 17) fixed directions of codes (..., 8); LINEAR9 is the first nine."""
    return (_columns(basis.center, basis.scale, codes) - basis.mean) / basis.spread


def direction_bound(basis):
    """Largest absolute value that any direction of this basis can take."""
    low = np.repeat([1.0, -1.0, 0.0], [1, WIDTH, WIDTH])
    reach = np.maximum(np.abs(low - basis.mean), np.abs(1.0 - basis.mean))
    return float((reach / basis.spread).max())


def path_scores(labels, p0, bank, sizes, p0_access, h_access):
    """{(rung, statistic): (m, 375)} joint scores of m paths with directions (m, 375, K).

    Each direction runs as its own C03 path. A rung joins its first sizes[rung] directions, by the
    maximum for PAGE and by the average capital for MIXTURE. Labels before tick 65 are not scored.
    """
    if labels.shape != (len(bank), TICKS) or bank.shape[1] != TICKS:
        raise ValueError(f"paths must cover exactly {TICKS} ticks, got {labels.shape}")
    late, (n_path, _, n_direction) = slice(FIRST_TICK - 1, None), bank.shape
    found = c03.score_bernoulli_tilt(
        np.tile(labels[:, late], (n_direction, 1)), p0=np.tile(p0[:, late], (n_direction, 1)),
        h=np.moveaxis(bank[:, late], 2, 0).reshape(n_direction * n_path, -1), eta=ETAS,
        event_days=CLOCK, arrival_days=CLOCK, horizon=TICKS, p0_access=p0_access,
        h_access=h_access, mixture_starts=STARTS, start=FIRST_TICK)
    page, mixture = (part.reshape(n_direction, n_path, TICKS)
                     for part in (found.page_max_eta, found.log_start_mixture))
    scores = {}
    for rung, size in sizes.items():
        scores[rung, PAGE] = page[:size].max(axis=0)
        scores[rung, MIXTURE] = np.logaddexp.reduce(mixture[:size], axis=0) - math.log(size)
    for part in scores.values():
        part[:, :FIRST_TICK - 1] = -np.inf
    return scores


def operational_inputs(seal, codes, x):
    """({input: (..., 17) directions}, fitted p0) of rows x (..., 64), without the generator."""
    banks = {name: directions(basis, codes[name]) for name, basis in seal.bases.items()}
    return banks, y2._predict(seal.head, x)


def privileged_inputs(seal, concept, x):
    """Generator only: (true h (..., 1) over its HEAD_TRAIN SD, true null p0) of rows x."""
    rows, shape = x.reshape(-1, OBS_DIM), x.shape[:-1]
    h = y0._features(rows, concept.center, concept.scale)[1] / seal.h_scale
    return h.reshape(*shape, 1), y0.oracle_probabilities(concept, rows)[0].reshape(shape)


def arm_scores(operational, privileged, labels):
    """{(arm, statistic): (m, 375)} scores of every bank on one label set."""
    (banks, fitted), (true_h, true_p0), found = operational, privileged, {}
    groups = [(name, bank, RUNGS, c03.PREDICTABLE) for name, bank in banks.items()]
    groups.append((TRUE_H, true_h, {TRUE_H1: 1}, c03.GENERATOR_TRUTH))
    for (p0, values), (name, bank, sizes, tag) in product(
            {FITTED: fitted, TRUE: true_p0}.items(), groups):
        scores = path_scores(labels, values, bank, sizes, P0_ACCESS[p0], tag)
        found.update({(Arm(p0, name, rung), statistic): part
                      for (rung, statistic), part in scores.items()})
    return found


def fit_seal(study, scope):
    """(Seal, FIT fields) from HEAD_TRAIN and HEAD_DEV, both drawn before any change."""
    concept, drawn, cohorts = study.concept, {}, {}
    for role in OPEN[FIT]:
        key = open_cohort(scope, role, FIT)
        x, y = drawn[role] = y0.sample_labeled(concept, role, key.n_rows, replicate=key.first)
        cohorts[role] = {**key._asdict(), "x_sha256": array_sha256(x), "y_sha256": array_sha256(y)}
    (x, y), (x_dev, y_dev) = drawn[HEAD_TRAIN], drawn[HEAD_DEV]
    result = heads.fit_head(
        heads.LOGISTIC, x, y, x_dev, y_dev, train_role=HEAD_TRAIN, dev_role=HEAD_DEV,
        budget=TRAIN_ROWS, seed=e0.SEED, world_id=WORLD_ID)
    l12._match("p0 head status", result.status, COMPLETE)
    bases = {name: fit_basis(codes, HEAD_TRAIN) for name, codes in encode(study.views, x).items()}
    described = {}
    for name, codes in encode(study.views, x_dev).items():
        fresh = directions(bases[name], codes)[:, 1:]
        described[name] = {
            "basis_sha256": e0._sha256("".join(map(array_sha256, bases[name])).encode()),
            "direction_bound": direction_bound(bases[name]),
            "largest_dev_mean": float(np.abs(fresh.mean(axis=0)).max()),
            "largest_dev_sd_gap": float(np.abs(fresh.std(axis=0) - 1.0).max())}
    h = y0._features(x, concept.center, concept.scale)[1]
    seal = Seal(result.head, bases, float(h.std()))
    return seal, {
        "cohorts": cohorts, "bases": described, "privileged_h_scale": seal.h_scale,
        "head": access.head_row(result, {"first_replicate": cohorts[HEAD_TRAIN]["first"]})}


def seal_arrays(seal):
    """{name: array} of one Seal for the private file."""
    found = {f"{name} {part}": value for name, basis in seal.bases.items()
             for part, value in basis._asdict().items()}
    weights, bias = seal.head.parameters
    return {**found, "HEAD center": seal.head.center, "HEAD gain": seal.head.gain,
            "HEAD weights": weights, "HEAD bias": np.atleast_1d(bias),
            "TRUE_H scale": np.array([seal.h_scale])}


def read_seal(arrays):
    """The Seal of a private file; the recipe of its head is in FIT.json."""
    bases = {name: Basis(*(arrays[f"{name} {part}"] for part in Basis._fields)) for name in INPUTS}
    weights, bias = arrays["HEAD weights"], arrays["HEAD bias"]
    head = heads.Head(None, arrays["HEAD center"], arrays["HEAD gain"], (weights, bias))
    return Seal(head, bases, float(arrays["TRUE_H scale"][0]))


def tilt_moments(bank, working, p0, p1):
    """Three (K, etas) means over rows, with labels averaged exactly given X.

    They are the log factor after the change, the log factor under the null, and the null factor.
    """
    shape, q = bank.shape, np.repeat(working[:, None], bank.shape[1], axis=1)
    zero, one = (c03.log_bernoulli_factors(np.full(shape, y), p0=q, h=bank, eta=ETAS)
                 for y in (0, 1))

    def mean(p, down, up):
        """Mean over rows of a label function with values down at 0 and up at 1."""
        p = p[:, None, None]
        return ((1.0 - p) * down + p * up).mean(axis=0)

    return mean(p1, zero, one), mean(p0, zero, one), mean(p0, np.exp(zero), np.exp(one))


def span_share(bank, true_h, p0):
    """Share of the local information p0 (1 - p0) h^2 that the span of the directions keeps."""
    root = np.sqrt(p0 * (1.0 - p0))[:, None]
    design_rows, target = root * bank, root * true_h
    left = target - design_rows @ np.linalg.lstsq(design_rows, target, rcond=None)[0]
    return float(1.0 - (left ** 2).sum() / (target ** 2).sum())


def moment_rows(study, seal, scope):
    """(MOMENT row of every arm, cohort fields) on DIAG rows; it reads the generator."""
    key, concept = open_cohort(scope, DEV_MOMENT, DEV), study.concept
    split = l15.draw_split(concept, key.first, key.n_rows)
    p0, p1 = y0.oracle_probabilities(concept, split.x)
    kl = float((p1 * np.log(p1 / p0) + (1.0 - p1) * np.log((1.0 - p1) / (1.0 - p0))).mean())
    banks, fitted = operational_inputs(seal, encode(study.views, split.x), split.x)
    banks[TRUE_H], _ = privileged_inputs(seal, concept, split.x)
    rows = []
    for arm in ARMS:
        bank = banks[arm.direction][:, :SIZES[arm.rung]]
        alt, null, factor = tilt_moments(bank, fitted if arm.p0 == FITTED else p0, p0, p1)
        member, eta = np.unravel_index(alt.argmax(), alt.shape)
        rows.append({
            "record": MOMENT, **budget((arm, None)), "n_rows": key.n_rows, "true_kl": kl,
            "best_alt_drift": alt[member, eta], "best_direction": int(member),
            "best_eta": ETAS[eta], "best_drift_share": alt[member, eta] / kl,
            "best_window_drift": LOSS_CAP * alt[member, eta], "null_drift": null[member, eta],
            "largest_null_drift": null.max(), "largest_null_factor": factor.max(),
            "span_share": span_share(bank, banks[TRUE_H], p0)})
    return rows, {**key._asdict(), "x_sha256": array_sha256(split.x)}


def check_twins(kernel, operational, privileged, rows, twin, scores):
    """Raise unless ALT and its null twin share X, X-only scores, early labels and early scores."""
    x_only, _ = conditional_scores(kernel, representation=twin[0])
    gate = pair_gate(twin[0], rows[0], x_only, scores[X_CELL])
    moved = access._twin_moved(twin, rows)
    null = arm_scores(operational, privileged, twin[1])
    early = [access._prefix_moved(part, scores[cell]).any() for cell, part in null.items()]
    failed = {"X_ONLY": not gate.valid, "X_BITS": moved[0].any(), "LABELS": moved[1].any(),
              "SCORES": any(early)}
    wrong = [name for name, bad in failed.items() if bad]
    if wrong:
        raise ValueError(f"DEV twins fail {wrong}")


def scan(study, seal, kernel, scope, role, read):
    """({cell: (n,) read(cell, scores)}, cohort fields) of one open DEV path role."""
    key, concept = open_cohort(scope, role, DEV), study.concept
    kept, digests, stop = {}, {}, key.first + key.n_base
    for start in range(key.first, stop, r0.PATH_BATCH):
        bases, twin = range(start, min(start + r0.PATH_BATCH, stop)), None
        if role == DEV_EPISODE:
            pairs = [y0.sample_pair(concept, replicate=base) for base in bases]
            twin, (x, y) = map(y2._stack, zip(*pairs))
        else:
            splits = [l15.draw_split(concept, base, key.n_rows) for base in bases]
            x, y = y2._stack((split.x, split.y) for split in splits)
        for name, array in (("x_sha256", x), ("y_sha256", y)):
            digests.setdefault(name, access._digest(array, key.n_base)).update(array.tobytes())
        operational = operational_inputs(seal, encode(study.views, x), x)
        privileged = privileged_inputs(seal, concept, x)
        scores = arm_scores(operational, privileged, y)
        scores[X_CELL], _ = conditional_scores(kernel, representation=x)
        if twin is not None:
            check_twins(kernel, operational, privileged, (x, y), twin, scores)
        for cell, part in scores.items():
            kept.setdefault(cell, []).append(read(cell, part))
    return {cell: np.concatenate(parts) for cell, parts in kept.items()}, {
        **key._asdict(), **{name: digest.hexdigest() for name, digest in digests.items()}}


def witness_rows(study, seal, scope):
    """(WITNESS row of every cell, cohort fields): small DEV cutoffs, used once and discarded."""
    key = open_cohort(scope, NORM, DEV)
    norm = d0.sample_rows(study.concept.world, NORM, key.n_rows, replicate=key.first)
    kernel = fit_kernel(X_ONLY, NORM, representation=norm)
    cohorts, hits = {NORM: {**key._asdict(), "x_sha256": array_sha256(norm)}}, {}
    maxima, cohorts[DEV_RANK] = scan(
        study, seal, kernel, scope, DEV_RANK, lambda _, scores: scores.max(axis=1))
    cuts = {cell: b04.cut(values, ALPHA) for cell, values in maxima.items()}
    for cell, (monitor, _) in cuts.items():
        l12._match(f"{cell} DEV cutoff", monitor.status, COMPLETE)
    for role in (DEV_RISK, DEV_EPISODE):
        hits[role], cohorts[role] = scan(
            study, seal, kernel, scope, role,
            lambda cell, scores: first_alarms(scores, cuts[cell][0].threshold))
    return [{
        "record": WITNESS, **budget(cell), "alpha": ALPHA,
        "n_rank_base": cohorts[DEV_RANK]["n_base"], **cuts[cell][1],
        "risk_n_base": cohorts[DEV_RISK]["n_base"],
        "risk_n_alarm": int((hits[DEV_RISK][cell] > 0).sum()),
        "episode_n_base": cohorts[DEV_EPISODE]["n_base"],
        **r0._outcome_fields(ALT, hits[DEV_EPISODE][cell])}
        for cell in (*CELLS, X_CELL)], cohorts


def write_record(args, stage, scope, started, **fields):
    """Write the JSON file of one stage once and return the digest that the next stage quotes."""
    body = b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": scope,
        "design_sha256": risk._json_sha256(design()), "code_commit": args.code_commit,
        "versions": out.versions(), "closed_roles": list(CLOSED), **fields})
    profile = {"seconds": time.perf_counter() - started,
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    output = args.output_dir / f"{stage}.json"
    b03.write_seal({**body, "content_sha256": risk._json_sha256(body), "profile": profile}, output)
    digest = e0._sha256(output.read_bytes())
    print(f"{output.name} sha256={digest} profile={json.dumps(profile)}", flush=True)
    return digest


def run_fit(args, study, scope, started):
    """Fit and seal the shared head and every basis; returns the digest of FIT.json."""
    seal, fields = fit_seal(study, scope)
    digest = l06.save_private(args.private_dir / SEAL_FILE, seal_arrays(seal))
    return write_record(args, FIT, scope, started, study=study.identity, seal_sha256=digest,
                        **fields)


def run_dev(args, study, scope, started):
    """Check the approved seal, then publish the MOMENT and WITNESS rows of every arm."""
    record = json.loads(out.read_exact(args.output_dir / f"{FIT}.json", args.fit_sha256))
    digest = risk._json_sha256(design())
    expected = {"stage": FIT, "scope": scope, "design_sha256": digest, "study": study.identity,
                "versions": out.versions(), "code_commit": args.code_commit}
    for name, value in expected.items():
        l12._match(f"FIT {name}", record[name], value)
    seal = read_seal(l06.load_private(args.private_dir / SEAL_FILE, record["seal_sha256"]))
    moments, drawn = moment_rows(study, seal, scope)
    witness, cohorts = witness_rows(study, seal, scope)
    shared = {
        "schema": SCHEMA, "design": DESIGN, "scope": scope, "design_sha256": digest,
        "fit_sha256": args.fit_sha256, "code_commit": args.code_commit, "world_id": WORLD_ID,
        "kl_target": KL_TARGET, "label_delay_ticks": y2.LABEL_DELAY, **l12.HORIZON,
        "anytime_validity": "NOT_CLAIMED", "use": "DEV_AUDIT_NOT_EVIDENCE"}
    table = pd.DataFrame([{**shared, **row} for row in (*moments, *witness)])
    published = e0.publish(table, args.output_dir / f"{DEV}.csv")
    write_record(args, DEV, scope, started, study=study.identity, fit_sha256=args.fit_sha256,
                 cohorts={DEV_MOMENT: drawn, **cohorts}, rows=len(table), csv_sha256=published,
                 dev_cutoffs="DISCARDED")
    print(f"{DEV}.csv rows={len(table)} csv_sha256={published}")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="F28-L07 unknown conditional direction, FIT/DEV")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("design").add_argument(
        "--output", type=Path, required=True, help="new JSON design")
    for stage in ("smoke", "fit", "dev"):
        options = stages.add_parser(stage)
        paths = {"--output-dir": "existing directory of the published files",
                 "--private-dir": "existing local directory of mode 0700, apart from the other"}
        if stage == "smoke":
            options.set_defaults(device="cpu", code_commit=None)
        else:
            paths.update({"--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory"})
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        if stage == "dev":
            options.add_argument("--fit-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of FIT.json")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args, started = _parser().parse_args(argv), time.perf_counter()
    if args.stage == "design":
        e0._check_new(args.output)
        fixed = design()
        digest = risk._json_sha256(fixed)
        b03.write_seal({**fixed, "design_sha256": digest}, args.output)
        print(f"{args.output.name} design_sha256={digest}")
        return 0
    out.check_private(SimpleNamespace(
        published=args.output_dir, output_dir=args.output_dir, private_dir=args.private_dir))
    paths = [args.output_dir / f"{DEV}.csv", args.output_dir / f"{DEV}.json"]
    if args.stage != "dev":
        paths += [args.output_dir / f"{FIT}.json", args.private_dir / SEAL_FILE]
    for path in paths:
        e0._check_new(path)
    if args.stage == "smoke":
        scope, study = TOY, toy_study()
    else:
        scope = PRODUCTION
        study = load_study(args.source_csv, args.checkpoint_dir, device=args.device)
    if args.stage != "dev":
        args.fit_sha256 = run_fit(args, study, scope, started)
    if args.stage != "fit":
        run_dev(args, study, scope, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
