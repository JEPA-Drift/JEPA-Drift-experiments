"""F28-L12-K: odd codes under predictable dependence, before and after one frozen lag filter.

CLI: python -m experiments.dec28_l4_f28_l12 STAGE [...]
    design  --results DIR: DESIGN.json, on the CPU; no row is drawn
    smoke   --output JSON --code-commit SHA: all stages on toy views in a toy world, on the CPU
    fit     RUN: FIT.csv and FIT.json, the frozen fits with DEV checks and law diagnostics
    cal     RUN --fit-sha256 HEX: CAL.json, a status per regime and arm, a cutoff if usable
    hold    RUN --fit-sha256 HEX --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     the options of hold with --hold-sha256 HEX: ALT.csv and ALT.json
RUN is --results DIR --private-root DIR --source-csv CSV --checkpoint-dir DIR --device cuda:0
--code-commit SHA --design-sha256 HEX. A digest is the approved file SHA-256 of a JSON record.
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained, selected or
overwritten. The JSON record is written last, so a stage without it is incomplete.
An arm that CAL cannot calibrate keeps its status, and the stage around it is still complete.

Regimes, both from the same D0 innovations e of world 101, whose law is N(0, S) at every tick:
    GAUSSIAN_AR1   x[0] = e[0], x[t] = 0.6 x[t-1] + 0.8 e[t], the L18 recursion of B12
    SYMMETRIC_MDS  x[t] = sqrt(v[t]) e[t], v[t] = 1.5 at even and 0.5 at odd zero-based ticks
The second is a conditionally symmetric martingale difference with a bounded predictable variance.
L18 VOL is not used, as its variance is unbounded. The schedule is deterministic, so this null
says nothing about a variance that reacts to the data.

Law: a sign flip of a whole path keeps the law in both regimes, so every odd code is marginally
symmetric. That is no conditional statement. Given the past, the MDS row is symmetric about zero
and so is its odd code. The AR row is symmetric about 0.6 x[t-1], and its odd code has in general
a nonzero conditional mean. The filter moves that mean away from zero for an MDS code, and whether
it centers an AR code is not established. No risk follows from either: cutoffs are empirical.

Codes: O(x) = (g(x) - g(-x)) / 2 of JEPA8, RECONSTRUCTION8 and PCA8. The center zero is the true
generator mean, a privilege that all arms, the filter and the NORM transform share.

Filter: y[t] = gain (O[t] - lag O[t-1]), y[0] = O[0], with the scalar lag and gain of the sealed
B12 raw fit, replayed and compared by digest. Its raw center is replaced by zero, so y stays odd.
It is not fitted on odd codes, and it reads no phi, variance, direction or onset.

Over-differencing: an MDS code has no lag-one dependence, so the filter adds a negative one. The
sum over a window then keeps about (1 - lag)^2 / (1 + lag^2) of its variance, 0.12 at the B12 lag,
and the mean energy per window is near 1 and not near 8. The James-Stein factor of the score is
exactly zero up to an energy of dim - 2 = 6. All-zero CAL maxima are thus expected of this arm,
not a failure of the run, and they define no cutoff.

Alternatives: the B12 MEAN direction on ticks 126 to 250, added to the level or to the innovation.
All four have the raw KL of the B12 observed step, 7.266 nats, on these 125 ticks given the
unchanged prefix. outside_window_raw_kl is the residual after tick 250, from the return of an AR
level step. Raw KL is no encoded KL.

Roles: NORM, DEV, CAL, HOLD and ALT have disjoint replicates. Both regimes transform the same
bases of a role, so their rows are dependent and never pooled. Each regime has its own NORM scales
and its own cutoffs from complete null paths, which needs the declared regime. The published B12
cutoffs belong to other codes and are not transported.

Unusable arms: fresh_cut gives CAL_DEGENERATE if all maxima are equal and CAL_INVALID if one is
not finite. CAL.json keeps this status and the counts behind it, without a cutoff. HOLD and ALT
never filter, score or read such an arm. Its ARM rows have the CAL status, its CONTRAST rows are
PAIR_UNUSABLE, and risk, power and loss stay empty. A usable cutoff can still be zero, the floor of
the score, if few maxima are positive. It is then conservative, as n_zero and n_at show.

Tables: ARM rows, then paired CONTRAST rows on shared bases. A negative LOSS delta favors the first
side. LOSS is the delay of a hit in ticks 126 to 250 and 125 otherwise. Read each beside both HOLD
risks. An invalid path withholds every reading that needs it. Intervals condition on one world,
the fits, NORM and CAL.
"""
import argparse
import json
import math
import re
import resource
import tempfile
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b12 as b12
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_center_risk as cr
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import ALT, CAL, DIAG, HEAD_TRAIN, HOLD, NORM, ONSET, TICKS
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "F28_L12_V2", "ODD_CODES_UNDER_PREDICTABLE_DEPENDENCE"
SNAPSHOT = "bf83cb5e0ee9e928ef2b56e5806b9c5965116f61"
# The published B12 seal and its content digest, which pin the filter, views and direction.
B12_FILE = Path(__file__).resolve().parents[1] / "results" / "dec27_l4_b12" / "SEAL.json"
B12_SEAL = "6967d007c75a2b109833011189c2d7ff5980cc04dca54d3708582cf7b9b39b68"
PRODUCTION, TOY = "W101_PRODUCTION", "TOY_SMOKE"
WORLDS = {PRODUCTION: b12.PLAN.world_id, TOY: e0.SMOKE.world_id}
FIT, DEV, FILTER, SMOKE = "FIT", "DEV", "FILTER_FIT", "SMOKE"
STAGES = (FIT, CAL, HOLD, ALT)
BAND, LITERAL = range(8600000, 8700000), re.compile(r"(?<![\w.])86\d{2}_?\d{3}(?!\w)")
KEYS = {
    PRODUCTION: {
        NORM: b01.Key(NORM, 8601000, 32), DEV: b01.Key(DIAG, 8602000, 16),
        CAL: b01.Key(CAL, 8610000, 512), HOLD: b01.Key(HOLD, 8620000, 1024),
        ALT: b01.Key(ALT, 8630000, 128)},
    TOY: {
        FILTER: b01.Key(DIAG, 8690000, 8), NORM: b01.Key(DIAG, 8691000, 4),
        DEV: b01.Key(DIAG, 8692000, 4), CAL: b01.Key(DIAG, 8693000, 40),
        HOLD: b01.Key(DIAG, 8694000, 8), ALT: b01.Key(ALT, 8695000, 4)}}
AR, MDS = REGIMES = ("GAUSSIAN_AR1", "SYMMETRIC_MDS")
SWING, EPISODE = 0.5, slice(ONSET, ONSET + monitor.LOSS_CAP)
OBSERVED, INNOVATION = SHIFTS = (innov.OBSERVED_STEP, innov.INNOVATION_SHIFT)
UNFILTERED, FILTERED = FILTERS = (innov.UNFILTERED, "ODD_LAG_FILTERED")
VIEWS, CENTER = tuple(name for _, name, _ in b12.VIEWS), ic.true_center(cr.SOURCE)
SHIFTED = {HOLD: (risk.NO_TARGET,), ALT: SHIFTS}
DATA_LAW = {
    AR: "GAUSSIAN_AR1_WITH_A_NONZERO_CONDITIONAL_MEAN",
    MDS: "GAUSSIAN_MARTINGALE_DIFFERENCE_WITH_AN_ALTERNATING_PREDICTABLE_VARIANCE"}
MARGINAL_LAW = "SYMMETRIC_ABOUT_ZERO_BY_THE_SIGN_SYMMETRY_OF_THE_WHOLE_PATH"
CONDITIONAL_LAW = {
    (AR, UNFILTERED): "RAW_ROW_SYMMETRIC_ABOUT_PHI_TIMES_ITS_PREDECESSOR_NOT_ABOUT_ZERO",
    (AR, FILTERED): "CENTERING_NOT_ESTABLISHED_FITTED_LAG_AND_NONLINEAR_CODES",
    (MDS, UNFILTERED): "SYMMETRIC_ABOUT_ZERO_GIVEN_THE_PAST_BY_CONSTRUCTION",
    (MDS, FILTERED): "CENTERED_AT_MINUS_GAIN_LAG_TIMES_THE_PREVIOUS_ODD_CODE"}
FILTER_GAP, SHIFT_GAP = "FILTER_MINUS_UNFILTERED", "INNOVATION_MINUS_OBSERVED_MATCHED_RAW_KL"
CROSSING = "SCORE_STRICTLY_ABOVE_BOUNDARY"
INTERVALS = "POINTWISE_95_OVER_BASES_CONDITIONAL_ON_ONE_WORLD_FITS_NORM_AND_CAL"
SHARED = (
    "schema", "scope", "design_sha256", "fit_sha256", "cal_sha256", "hold_sha256", "code_commit",
    "seed", "world_id", *l12.HORIZON, "detector", "windows", "alpha", "crossing",
    "independent_unit", "interval_scope", "risk_equivalence", "anytime_validity", "role",
    "generator_role", "first_replicate", "n_base")
COHORT = ("regime", "data_law", "shift", "shift_scale", "window_raw_kl", "outside_window_raw_kl",
          "raw_kl_status", "encoded_kl_status", "input_sha256")
SIDE = ("view", "width", "filter", "access", "marginal_law", "conditional_law", "filter_lag",
        "filter_lookback_rows", "filter_state_values", "encoder_passes", "state_sha256",
        "transform_sha256")
CUT = ("cal_status", "boundary", "rank_level", "n_cal")
RISK = ("hold_status", "hold_n_base", "hold_n_alarm", "hold_n_invalid", "hold_risk",
        "hold_risk_lo95", "hold_risk_hi95")
CHECKS = ("origin_row_kept", "finite", "silent_before_first_score", "causal_prefix",
          "zero_filter_identity", "odd_under_path_reflection")
LAW = ("marginal_mean_norm", "marginal_mean_noise_floor", "lag_one_slope", "lag_one_slope_se",
       "lag_one_slope_lo95", "lag_one_slope_hi95", "affine_reference_slope")
OUTCOME = (
    "n_alarm", "n_no_alarm", "n_invalid", "n_prealarm", "n_useful", "n_late", "useful_recall",
    "useful_recall_lo95", "useful_recall_hi95", "prealarm_rate", "mean_loss", "mean_loss_lo95",
    "mean_loss_hi95", "mean_delay", "mean_delay_se",
    *(l18.SEMS[metric] for metric in r0.METRICS[ALT]))
PAIRED = ("contrast", "metric", "n_pairs", "deff", "delta", "se", "lo95", "hi95",
          "discordant_up", "discordant_down", "interval")
REFERENCE = ("shift", "shift_scale", "outside_window_raw_kl", "input_sha256", "filter",
             "conditional_law", "transform_sha256", *CUT, *RISK)
COLUMNS = {
    FIT: (*SHARED, "status", *COHORT, *SIDE, *CHECKS, *LAW),
    **{role: (*SHARED, "record", "status", *COHORT, *SIDE, *CUT, *RISK, *found, *PAIRED,
              *(f"reference_{name}" for name in REFERENCE))
       for role, found in ((HOLD, ()), (ALT, OUTCOME))}}


class Source(NamedTuple):
    """Generator side only: the world, its MEAN target and the raw vector of that target."""
    world: d0.World
    target: d0.Target
    shift: np.ndarray


class Study(NamedTuple):
    """Frozen views, the filter of odd codes, {(regime, view, filter): Fit} and their identity."""
    source: Source
    views: dict
    operator: innov.LagFilter
    fits: dict
    identity: dict


def variance():
    """(375,) fixed variance of the martingale difference, known before every tick."""
    return 1.0 + SWING * np.where(np.arange(TICKS) % 2 == 0, 1.0, -1.0)


def levels(regime, innovations):
    """Observed (n, 375, d) rows of one regime from its standardized innovations."""
    if regime == AR:
        return l18.autoregress(innovations)
    l12._match("regime", regime, MDS)
    return np.sqrt(variance())[:, None] * innovations


def whiten(regime, rows):
    """Innovations of observed (n, 375, d) rows, the inverse of levels."""
    if regime == MDS:
        return rows / np.sqrt(variance())[:, None]
    out = rows.copy()
    out[:, 1:] = (rows[:, 1:] - l18.AR_PHI * rows[:, :-1]) / math.sqrt(1.0 - l18.AR_PHI ** 2)
    return out


def accounting():
    """{(regime, shift): scale and raw KL}, given the unchanged prefix through tick 125.

    A move of innovation t by m[t] raw vectors costs KL m[t]^2 nats. The common budget is that of
    the unscaled B12 observed step, so no regime or shift has more raw information in the window.
    """
    budget, found = temp.block_kl(l12.KL, l18.AR_PHI, monitor.LOSS_CAP), {}
    span = np.zeros((1, TICKS, 1))
    span[:, EPISODE] = 1.0
    for regime, name in product(REGIMES, SHIFTS):
        moved = whiten(regime, span) if name == OBSERVED else span
        cost = l12.KL * moved[0, :, 0] ** 2
        scale = math.sqrt(budget / cost[EPISODE].sum())
        gain = scale * levels(regime, moved)[0, EPISODE, 0]
        found[regime, name] = {
            "shift_scale": scale, "window_raw_kl": float(scale ** 2 * cost[EPISODE].sum()),
            "outside_window_raw_kl": float(scale ** 2 * cost[EPISODE.stop:].sum()),
            "level_gain_first": float(gain[0]), "level_gain_last": float(gain[-1])}
    return found


def b12_arm(sealed, view, name):
    """Fields of one arm of the B12 seal."""
    [row] = [row for row in sealed["arms"] if (row["arm"], row["filter"]) == (view, name)]
    return row


def read_b12():
    """Content of the published B12 seal, if its digest and its raw budgets are the ones here."""
    body = json.loads(B12_FILE.read_text())
    digest = body.pop("seal_sha256", None)
    l12._match("published B12 seal", (digest, risk._json_sha256(body)), (B12_SEAL, B12_SEAL))
    for name, sealed in ((OBSERVED, OBSERVED), (INNOVATION, b12.MATCHED_SHIFT)):
        own, target = accounting()[AR, name], body["targets"][sealed]
        same = [math.isclose(own[field], target[other], rel_tol=1e-12) for field, other in (
            ("shift_scale", "shift_scale"), ("window_raw_kl", "raw_block_kl"))]
        l12._match(f"B12 {sealed} scale and raw KL agreement", same, [True, True])
    return body


def check_keys():
    """Raise unless all roles are disjoint in the band and no other module names a key in it."""
    used = [base for keys in KEYS.values() for key in keys.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the band", [base for base in used if base not in BAND], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))
    own, claimed = Path(__file__).resolve(), []
    for path in sorted(own.parent.rglob("*.py")):
        if path != own:
            found = LITERAL.findall(path.read_text(encoding="utf-8", errors="replace"))
            claimed += [f"{path.name} {value}" for value in found
                        if int(value.replace("_", "")) in BAND[1:]]
    l12._match("keys of other modules inside the band", claimed, [])


def design():
    """Every choice fixed before a new row is drawn, as strict JSON."""
    check_keys()
    sealed = read_b12()
    raw, target = b12_arm(sealed, VIEWS[0], innov.RAW_FITTED), sealed["targets"][OBSERVED]
    modules = (innov, l12, l18, risk, temp, b01, b02, b03, kernels, b12, ic, pc, co, cr, d0,
               monitor, r0, e0, audit_metrics)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_ANY_NEW_DRAW",
        "contract": "F28-L12", "snapshot": SNAPSHOT, "seed": e0.SEED, "worlds": WORLDS,
        "parent": {
            "seal_sha256": B12_SEAL, "filter_sha256": raw["filter_sha256"],
            "lag_coefficient": raw["lag_coefficient"], "filter_fit": sealed["filter_fit"],
            "target_sha256": target["target_sha256"], "shift_sha256": target["shift_sha256"]},
        "regimes": {
            AR: {"data_law": DATA_LAW[AR], "ar_phi": l18.AR_PHI},
            MDS: {"data_law": DATA_LAW[MDS], "variance_of_the_first_two_ticks": [
                1.0 + SWING, 1.0 - SWING], "excluded": "L18_VOL_HAS_AN_UNBOUNDED_VARIANCE"}},
        "regime_pairing": "SAME_INNOVATION_BASES_PER_ROLE_NEVER_POOLED",
        "marginal_law": MARGINAL_LAW,
        "conditional_law": [[*place, law] for place, law in CONDITIONAL_LAW.items()],
        "views": VIEWS, "width": b01.WIDTH, "code": "HALF_OF_THE_CODE_AT_X_MINUS_THAT_AT_MINUS_X",
        "center": {"value": 0.0, "kind": "TRUE_GENERATOR_MEAN", "access": ic.PRIVILEGED,
                   "used_by": ["ODD_CODE", "FILTER", "NORM_TRANSFORM"]},
        "filters": {UNFILTERED: "NONE",
                    FILTERED: "B12_RAW_FITTED_SCALAR_LAG_AND_GAIN_ON_ODD_CODES_ABOUT_ZERO"},
        "filter_inputs": "CURRENT_AND_PREVIOUS_ODD_CODE_AND_THE_FROZEN_FIT",
        "origin_row": "KEPT_UNCHANGED", "normalization": "OWN_NORM_SCALE_PER_REGIME_AND_ARM",
        "episode": {"first_tick": ONSET + 1, "last_tick": EPISODE.stop,
                    "direction": "B12_MEAN_TARGET"},
        "accounting": {
            "conditioning": "UNCHANGED_PREFIX_THROUGH_TICK_125", "law": temp.EXACT_RAW,
            "encoded": temp.UNAVAILABLE,
            "cells": [[*place, fields] for place, fields in accounting().items()]},
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "clock": l12.HORIZON,
        "alpha": temp.ALPHA, "crossing": CROSSING,
        "cutoff": "RANK_OF_COMPLETE_NULL_PATH_MAXIMA_PER_DECLARED_REGIME_AND_ARM",
        "threshold_transport": "NOT_RUN", "metrics": r0.METRICS,
        "contrasts": [FILTER_GAP, SHIFT_GAP], "invalid_paths": "WITHHELD_NEVER_CAPPED",
        "unusable_calibration": "STATUS_KEPT_WITHOUT_A_CUTOFF_AND_THE_ARM_IS_NEVER_OPENED",
        "roles": {scope: {name: key._asdict() for name, key in keys.items()}
                  for scope, keys in KEYS.items()},
        "gates": {stage: STAGES[:place] for place, stage in enumerate(STAGES)},
        "columns": COLUMNS,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def make_source(scope):
    """Source of one scope, with the location direction that B12 locked for world 101."""
    world = d0.make_world(e0.SEED, WORLDS[scope])
    target = d0.make_target(world, l12.TARGET_KIND, l12.KL)
    return Source(world, target, d0.target_moments(world, target)[0])


def draw(source, key):
    """Yield (n, 375, 64) null innovations of one role per R0 batch."""
    stop = key.first + key.n_base
    for start in range(key.first, stop, r0.PATH_BATCH):
        bases = range(start, min(start + r0.PATH_BATCH, stop))
        yield np.stack([
            d0.sample_pair(source.world, source.target, replicate=base)[0] if key.role == ALT
            else d0.sample_rows(source.world, key.role, TICKS, replicate=base) for base in bases])


def cohorts(role, source, null):
    """{(regime, shift): rows} of one batch; ALT has both shifts and any other role has none."""
    if role != ALT:
        return {(regime, risk.NO_TARGET): levels(regime, null) for regime in REGIMES}
    found = {}
    for (regime, name), fields in accounting().items():
        rows = levels(regime, null) if name == OBSERVED else null.copy()
        rows[:, EPISODE] += fields["shift_scale"] * source.shift
        found[regime, name] = rows if name == OBSERVED else levels(regime, rows)
    return found


def odd_codes(views, rows):
    """{view: (n, 375, 8) odd codes about the privileged true center}."""
    codes = ic.encode(views, rows, {ic.TRUE: CENTER})
    return {view: ic.odd(found, 1) for view, found in codes.items()}


def apply(name, operator, codes):
    """Codes of one arm; the filter reads the current and the previous odd code alone."""
    return codes if name == UNFILTERED else innov.apply_filter(operator, codes)


def fit_scale(codes, floor):
    """b02.Fit of one arm on NORM codes, with its scale and a center of exactly zero."""
    fit = b02.fit_geometry(codes.reshape(-1, b01.WIDTH), role=NORM)
    usable = fit.status == COMPLETE and fit.reference.active.all()
    if not (usable and (fit.reference.scale > floor).all()):
        raise ValueError("odd NORM codes have a constant column")
    center = np.zeros(b01.WIDTH)
    center.setflags(write=False)
    return replace(fit, reference=replace(fit.reference, center=center))


def load_views(args, sealed):
    """The three views of the B12 seal, verified by L24 and by their sealed states, or toys."""
    if args.scope == TOY:
        return {view: cr.toy_views()[view] for view in VIEWS}
    found = b12.load_frozen(args.source_csv, args.checkpoint_dir, args.device)
    views = {view: frozen for (_, view, _), frozen in found.items()}
    for view, name in product(VIEWS, ("state_sha256", "readout_sha256")):
        expected = b12_arm(sealed, view, innov.UNFILTERED)[name]
        l12._match(f"B12 {view} {name}", views[view].fields.get(name), expected)
    return views


def load_filter(scope, source, sealed):
    """(LagFilter on odd codes, receipt) with the B12 lag and gain, or those of a toy fit."""
    if scope == TOY:
        key = KEYS[TOY][FILTER]
        paths, fit_set = levels(AR, np.concatenate(list(draw(source, key)))), key._asdict()
    else:
        draws = temp.Draws(source.world, b12.PLAN, source.target, source.shift)
        paths, fit_set = innov.collect(draws, HEAD_TRAIN)
        l12._match("B12 FILTER_FIT cohort", fit_set, sealed["filter_fit"])
    fitted = innov.fit_raw(paths)
    l12._match("filter status", fitted.status, COMPLETE)
    digest = e0._sha256("".join(map(array_sha256, fitted.operator)).encode())
    if scope == PRODUCTION:
        row, target = b12_arm(sealed, VIEWS[0], innov.RAW_FITTED), sealed["targets"][OBSERVED]
        found = digest, fitted.lag_coefficient
        l12._match("B12 filter", found, (row["filter_sha256"], row["lag_coefficient"]))
        found = risk._json_sha256(asdict(source.target)), array_sha256(source.shift)
        l12._match("B12 direction", found, (target["target_sha256"], target["shift_sha256"]))
    _, lag, gain = fitted.operator
    return innov.LagFilter(np.zeros(b01.WIDTH), lag, gain), {
        "raw_filter_sha256": digest, "lag": lag, "gain": gain, "center": "ZERO",
        "fit": fit_set}


def prepare(args):
    """Study from the verified views, the FIT-frozen filter and the NORM role alone."""
    source, sealed = make_source(args.scope), read_b12()
    views = load_views(args, sealed)
    operator, receipt = load_filter(args.scope, source, sealed)
    null, fits, norm = np.concatenate(list(draw(source, KEYS[args.scope][NORM]))), {}, {}
    for (regime, _), rows in cohorts(NORM, source, null).items():
        norm[regime] = array_sha256(rows)
        for view, codes in ic.encode(views, rows, {ic.TRUE: CENTER}).items():
            floor = monitor.CONSTANT_RTOL * np.abs(codes).max(axis=(0, 1, 2))
            for name in FILTERS:
                own = apply(name, operator, ic.odd(codes, 1))
                fits[regime, view, name] = fit_scale(own, floor)
    states = {view: getattr(found, "fields", {}).get("state_sha256", TOY)
              for view, found in views.items()}
    return Study(source, views, operator, fits, b03._plain({
        "states": states, "filter": receipt, "norm_input_sha256": norm,
        "transforms": [[*arm, b02.transform_sha256(fit, b02.DIAGONAL)]
                       for arm, fit in fits.items()]}))


def law_fields(regime, name, operator, codes):
    """Marginal mean and lag-one slope of scaled null codes, with base-level errors.

    The slope pools columns and ticks after the origin pair. Zero is necessary for a conditional
    mean of zero, not sufficient. affine_reference_slope is the population value of an affine view.
    """
    n_base, means = len(codes), codes.mean(axis=1)
    error = means.std(axis=0, ddof=1) / math.sqrt(n_base)
    now, past = codes[:, 2:], codes[:, 1:-1]
    top, size = (now * past).sum(axis=(1, 2)), (past ** 2).sum(axis=(1, 2))
    slope = float(top.sum() / size.sum())
    spread = n_base / (n_base - 1) * ((top - slope * size) ** 2).sum()
    se = float(math.sqrt(spread) / size.sum())
    unit = levels(regime, np.eye(TICKS)[None])
    unit = apply(name, operator._replace(center=np.zeros(TICKS)), unit)[0]
    return dict(zip(LAW, (
        float(np.linalg.norm(means.mean(axis=0))), float(np.linalg.norm(error)), slope, se,
        slope - co.Z95 * se, slope + co.Z95 * se,
        float((unit[2:] * unit[1:-1]).sum() / (unit[1:-1] ** 2).sum()))))


def dev_rows(args, study):
    """Checked rows of every regime and arm on DEV null paths; a failed check raises."""
    null = np.concatenate(list(draw(study.source, KEYS[args.scope][DEV])))
    zero, rows = innov.LagFilter(np.zeros(b01.WIDTH), 0.0, 1.0), []
    for (regime, shift), paths in cohorts(DEV, study.source, null).items():
        later = paths.copy()
        later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
        plain, changed, mirrored = (
            odd_codes(study.views, part) for part in (paths, later, -paths))
        for view, name in product(VIEWS, FILTERS):
            fit, codes = study.fits[regime, view, name], plain[view]
            own, other, mirror = (
                apply(name, study.operator, part[view]) for part in (plain, changed, mirrored))
            scores, again = (b12.score_codes(fit, part) for part in (own, other))
            same = innov.apply_filter(zero, codes)
            base = study.fits[regime, view, UNFILTERED]
            checks = dict(zip(CHECKS, map(bool, (
                np.array_equal(own[:, 0], codes[:, 0]),
                np.isfinite(own).all() and np.isfinite(scores).all(),
                not scores[:, :kernels.BURN].any(),
                np.array_equal(own[:, :ONSET], other[:, :ONSET])
                and np.array_equal(scores[:, :ONSET], again[:, :ONSET])
                and np.array_equal(apply(name, study.operator, codes[:, :ONSET]), own[:, :ONSET]),
                np.array_equal(same, codes) and np.array_equal(
                    b12.score_codes(base, same), b12.score_codes(base, codes)),
                np.abs(own + mirror).max() <= ic.CODE_RTOL * np.abs(own).max()))))
            l12._match(f"{regime} {view} {name} checks", checks, dict.fromkeys(CHECKS, True))
            rows.append({
                **shared_fields(args, FIT, DEV), "status": COMPLETE,
                **cohort_fields(regime, shift, array_sha256(paths)),
                **side_fields(study, (regime, view, name)), **checks,
                **law_fields(regime, name, study.operator, b02.diagonal(fit, own))})
    return rows


def links(args, stage):
    """Approved file digests that a stage depends on."""
    names = "DESIGN", *STAGES[:STAGES.index(stage)]
    return {name: getattr(args, name) for name in (f"{part.lower()}_sha256" for part in names)}


def shared_fields(args, stage, role):
    """Fields that every row of one table has."""
    key = KEYS[args.scope][role]
    return {
        "schema": SCHEMA, "scope": args.scope, **links(args, stage),
        "code_commit": args.code_commit, "seed": e0.SEED, "world_id": WORLDS[args.scope],
        **l12.HORIZON, "detector": kernels.DIAGONAL,
        "windows": " ".join(map(str, kernels.WINDOWS)), "alpha": temp.ALPHA,
        "crossing": CROSSING, "independent_unit": risk.BASE, "interval_scope": INTERVALS,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "role": role, "generator_role": key.role, "first_replicate": key.first,
        "n_base": key.n_base}


def cohort_fields(regime, shift, digest):
    """Data law, shift and raw information of one cohort."""
    fields = {"regime": regime, "data_law": DATA_LAW[regime], "shift": shift,
              "input_sha256": digest}
    if shift in SHIFTS:
        budget = accounting()[regime, shift]
        names = "shift_scale", "window_raw_kl", "outside_window_raw_kl"
        fields.update({name: budget[name] for name in names},
                      raw_kl_status=temp.EXACT_RAW, encoded_kl_status=temp.UNAVAILABLE)
    return fields


def side_fields(study, arm):
    """View, access, law and filter cost of one arm (regime, view, filter)."""
    (regime, view, name), used = arm, int(arm[2] == FILTERED)
    return {
        "view": view, "width": b01.WIDTH, "filter": name, "access": ic.PRIVILEGED,
        "marginal_law": MARGINAL_LAW, "conditional_law": CONDITIONAL_LAW[regime, name],
        "filter_lag": study.operator.lag if used else None, "filter_lookback_rows": used,
        "filter_state_values": used * b01.WIDTH, "encoder_passes": 2,
        "state_sha256": study.identity["states"][view],
        "transform_sha256": b02.transform_sha256(study.fits[arm], b02.DIAGONAL)}


def scan(args, study, stage, readers):
    """({(regime, shift, view, filter): values}, {cohort: input digest}, seconds) of one role.

    readers is {(regime, view, filter): scores -> (m,)}. An arm without a reader is not filtered or
    scored, a view or regime without one is not encoded, and the bases stay those of the role key.
    A score gets codes and a frozen fit only.
    """
    key, found, digests = KEYS[args.scope][stage], {}, {}
    seconds = dict.fromkeys(("encode", "filter", "score_unfiltered", "score_filtered"), 0.0)
    for null in draw(study.source, key) if readers else ():
        for place, rows in cohorts(stage, study.source, null).items():
            views = {view: study.views[view] for view in VIEWS
                     if any((place[0], view, name) in readers for name in FILTERS)}
            if not views:
                continue
            digests.setdefault(place, risk._path_digest(key.n_base)).update(rows.tobytes())
            started = time.perf_counter()
            codes = odd_codes(views, rows)
            seconds["encode"] += time.perf_counter() - started
            for view, name in product(views, FILTERS):
                arm, started = (place[0], view, name), time.perf_counter()
                if arm not in readers:
                    continue
                own = apply(name, study.operator, codes[view])
                applied = time.perf_counter()
                scores = b12.score_codes(study.fits[arm], own)
                ended = time.perf_counter()
                found.setdefault((*place, view, name), []).append(readers[arm](scores))
                if name == FILTERED:
                    seconds["filter"] += applied - started
                seconds["score_unfiltered" if name == UNFILTERED else "score_filtered"] += (
                    ended - applied)
    return ({cell: np.concatenate(parts) for cell, parts in found.items()},
            {place: digest.hexdigest() for place, digest in digests.items()}, seconds)


def calibrate(maxima, n_base):
    """Seal row of every arm by the accepted fresh_cut, from all n_base null paths of its regime.

    An unusable arm keeps its status and the counts of its maxima, and has no cutoff. A Page score
    is nonnegative, so n_nonfinite, n_zero and n_positive add up to n_base.
    """
    rows = []
    for (regime, _, view, name), values in maxima.items():
        l12._match(f"{regime} {view} {name} CAL denominator", values.shape, (n_base,))
        found, finite = temp.fresh_cut(regime, values), values[np.isfinite(values)]
        cut = found.threshold
        rows.append({
            "regime": regime, "view": view, "filter": name, "null_law": DATA_LAW[regime],
            "status": found.status, "alpha": temp.ALPHA, "n_cal": n_base, "ticks": TICKS,
            "n_nonfinite": n_base - len(finite), "n_zero": int((finite == 0.0).sum()),
            "n_positive": int((finite > 0.0).sum()),
            "min_finite": float(finite.min()) if len(finite) else None,
            "max_finite": float(finite.max()) if len(finite) else None,
            "boundary": cut and cut.boundary, "rank_level": cut and cut.rank_level,
            "n_above": cut and int((values > cut.boundary).sum()),
            "n_at": cut and int((values == cut.boundary).sum())})
    return b03._plain(rows)


def read_cuts(args, record):
    """({arm: Threshold} of the usable arms, {arm: status} of all) from the sealed CAL rows.

    The counts of a row must give its status and its rank again, so that no edited row opens an
    unusable arm.
    """
    n_base, cuts, states = KEYS[args.scope][CAL].n_base, {}, {}
    level = audit_metrics.rank_boundary(np.arange(float(n_base)), temp.ALPHA)[1]
    rank = round(level * (n_base + 1))
    arms = [(row["regime"], row["view"], row["filter"]) for row in record["cuts"]]
    l12._match("sealed arms", arms, list(product(REGIMES, VIEWS, FILTERS)))
    for arm, row in zip(arms, record["cuts"]):
        low, high, boundary, above, tied = (
            row[name] for name in ("min_finite", "max_finite", "boundary", "n_above", "n_at"))
        status = (r0.CAL_INVALID if row["n_nonfinite"] else
                  r0.CAL_DEGENERATE if low == high else COMPLETE)
        usable = status == COMPLETE
        expected = {
            "null_law": DATA_LAW[arm[0]], "status": status, "alpha": temp.ALPHA, "n_cal": n_base,
            "ticks": TICKS, "rank_level": level if usable else None}
        l12._match(f"sealed {arm}", {name: row[name] for name in expected}, expected)
        counted = row["n_nonfinite"] + row["n_zero"] + row["n_positive"]
        l12._match(f"sealed {arm} counts", counted, n_base)
        if usable:
            ranked = low <= boundary <= high and above < rank <= above + tied
            l12._match(f"sealed {arm} rank", ranked, True)
            cuts[arm] = monitor.Threshold(
                boundary, temp.ALPHA, level, arm[:1], {arm[0]: boundary}, n_base, TICKS)
        else:
            l12._match(f"sealed {arm} cutoff", (boundary, above, tied), (None,) * 3)
        states[arm] = status
    return cuts, states


def read_risks(record, states):
    """{arm: attained HOLD risk} of every arm; one that CAL made unusable has its status alone."""
    risks = {tuple(row["arm"]): row["risk"] for row in record["risks"]}
    l12._match("HOLD risk arms", list(risks), list(states))
    for arm, status in states.items():
        if status != COMPLETE:
            l12._match(f"{arm} HOLD risk", risks[arm], {"hold_status": status})
    return risks


def wilson(count, n_base):
    """Wilson 95% interval of a rate over independent bases."""
    square = co.Z95 ** 2
    middle = (count + square / 2.0) / (n_base + square)
    half = co.Z95 * math.sqrt(count * (n_base - count) / n_base + square / 4.0) / (n_base + square)
    return max(0.0, middle - half), min(1.0, middle + half)


def risk_fields(hits):
    """Attained HOLD risk of one arm with its interval, withheld after an invalid path."""
    n_base, n_alarm = len(hits), int((hits > 0).sum())
    n_invalid = int((hits == monitor.INVALID).sum())
    rates = (None,) * 3 if n_invalid else (n_alarm / n_base, *wilson(n_alarm, n_base))
    status = risk.WITHHELD if n_invalid else COMPLETE
    return dict(zip(RISK, (status, n_base, n_alarm, n_invalid, *rates)))


def outcome_fields(hits):
    """First-hit partition, useful recall, capped loss and conditional delay of one ALT arm."""
    found = {**r0._outcome_fields(ALT, hits), **l18._sems(ALT, hits)}
    if found["n_invalid"]:
        return found
    low, high = wilson(found["n_useful"], len(hits))
    found.update(useful_recall_lo95=low, useful_recall_hi95=high)
    if found["mean_loss_se"]:
        half = co.Z95 * found["mean_loss_se"]
        found.update(mean_loss_lo95=found["mean_loss"] - half,
                     mean_loss_hi95=found["mean_loss"] + half)
    delays = hits[(hits > ONSET) & (hits <= EPISODE.stop)] - float(ONSET)
    if len(delays) > 1:
        found["mean_delay_se"] = float(delays.std(ddof=1) / math.sqrt(len(delays)))
    return found


def pairs(role):
    """(contrast, left cell, right cell) of every paired comparison on shared bases."""
    found = [(FILTER_GAP, (*place, FILTERED), (*place, UNFILTERED))
             for place in product(REGIMES, SHIFTED[role], VIEWS)]
    if role == ALT:
        found += [(SHIFT_GAP, (regime, INNOVATION, *arm), (regime, OBSERVED, *arm))
                  for regime, *arm in product(REGIMES, VIEWS, FILTERS)]
    return found


def frame(rows, columns):
    """Table of these columns; a field that the design does not declare raises."""
    l12._match("undeclared columns", sorted(set().union(*rows) - set(columns)), [])
    return pd.DataFrame(rows, columns=list(columns))


def build_table(args, role, study, cuts, states, digests, hits, risks):
    """ARM rows of every cell, then every CONTRAST row; a row without first hits has a status."""
    shared, rows = shared_fields(args, role, role), []

    def describe(cell):
        """Cohort, arm, cutoff and attained HOLD risk of one cell."""
        regime, shift, view, name = cell
        arm = regime, view, name
        cut = cuts.get(arm)
        return {**cohort_fields(regime, shift, digests.get((regime, shift))),
                **side_fields(study, arm), "cal_status": states[arm],
                "boundary": cut and cut.boundary, "rank_level": cut and cut.rank_level,
                "n_cal": KEYS[args.scope][CAL].n_base, **risks[arm]}

    for cell in product(REGIMES, SHIFTED[role], VIEWS, FILTERS):
        row, own = {**shared, "record": r0.ARM, **describe(cell)}, hits.get(cell)
        row["status"] = row["cal_status"]
        if own is not None:
            row["status"] = risk.WITHHELD if (own == monitor.INVALID).any() else COMPLETE
            row.update(outcome_fields(own) if role == ALT else {})
        rows.append(row)
    for label, left, right in pairs(role):
        values = [r0._base_values(role, hits[cell]) for cell in (left, right) if cell in hits]
        other = describe(right)
        row = {**shared, "record": r0.CONTRAST, "status": r0.PAIR_UNUSABLE, **describe(left),
               "contrast": label, **{f"reference_{name}": other.get(name) for name in REFERENCE}}
        for metric in r0.METRICS[role]:
            measured = r0._contrast(metric, values) if len(values) == 2 else {}
            rows.append({**row, "metric": metric, **measured})
    return frame(rows, COLUMNS[role])


def write_design(results):
    """Publish the design once and return its file digest."""
    output = results / "DESIGN.json"
    b03.write_seal(design(), output)
    return e0._sha256(output.read_bytes())


def read_design(args):
    """Raise unless this code gives every choice of the approved design again."""
    data = co.read_exact("DESIGN.json", args.results / "DESIGN.json", args.design_sha256)
    found, expected = json.loads(data), design()
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"design {name}", found.get(name), expected.get(name))


def read_record(args, stage):
    """Approved record of one earlier stage, with its own links and its unchanged table."""
    approved = getattr(args, f"{stage.lower()}_sha256")
    record = json.loads(co.read_exact(
        f"{stage}.json", args.results / f"{stage}.json", approved))
    expected = {"schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage)}
    for name, value in expected.items():
        l12._match(f"{stage}.json {name}", record.get(name), value)
    if stage != CAL:
        co.read_exact(f"{stage}.csv", args.results / f"{stage}.csv", record["csv_sha256"])
    return record


def check_closed(args, stage):
    """Raise if any file of this stage or of a later one exists, private or published."""
    found = [path.name for name in STAGES[STAGES.index(stage):] for path in (
        *args.private_root.glob(f"{name.lower()}_*"), *args.results.glob(f"{name}.*"))]
    l12._match("files of a stage that must still be closed", found, [])


def save_private(args, name, values):
    """Write one private {cell: (n_base,) values} file once and return its digest."""
    args.private_root.mkdir(mode=0o700, exist_ok=True)
    (args.private_root / ".gitignore").write_text("*\n")
    output = args.private_root / f"{name}.npz"
    with open(output, "xb") as file:
        np.savez(file, **{"/".join(cell): part for cell, part in values.items()})
    output.chmod(0o400)
    return e0._sha256(output.read_bytes())


def write_record(args, stage, started, fields):
    """Publish the JSON record of one stage once and return the digest that approval must quote."""
    output = args.results / f"{stage}.json"
    profile = {"seconds": round(time.perf_counter() - started, 2),
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage),
        "code_commit": args.code_commit,
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}, **fields,
        "profile": profile}), output)
    digest = e0._sha256(output.read_bytes())
    print(f"{args.scope} {output.name} sha256={digest}", flush=True)
    return digest


def run_stage(args, stage):
    """Open one role after every gate, publish its aggregates and return its record digest."""
    started = time.perf_counter()
    check_closed(args, stage)
    read_design(args)
    records = {name: read_record(args, name) for name in STAGES[:STAGES.index(stage)]}
    cuts, states = read_cuts(args, records[CAL]) if CAL in records else ({}, {})
    risks = read_risks(records[HOLD], states) if HOLD in records else {
        arm: {"hold_status": status} for arm, status in states.items()}
    study, fields = prepare(args), {}
    if stage == FIT:
        table = frame(dev_rows(args, study), COLUMNS[FIT])
        fields["study"] = study.identity
    else:
        l12._match("sealed study", study.identity, records[FIT]["study"])
        readers = {arm: partial(monitor.first_alarms, threshold=cut) for arm, cut in cuts.items()}
        if stage == CAL:
            readers = dict.fromkeys(product(REGIMES, VIEWS, FILTERS), risk._path_maxima)
        values, digests, seconds = scan(args, study, stage, readers)
        fields.update(
            inputs=[[*place, digest] for place, digest in digests.items()],
            filter_cost={"lookback_rows": 1, "state_values": b01.WIDTH,
                         "extra_encoder_passes": 0, "seconds": seconds})
    if stage == CAL:
        fields["cuts"] = calibrate(values, KEYS[args.scope][CAL].n_base)
        read_cuts(args, fields)
        fields["maxima_sha256"] = save_private(args, "cal_maxima", values)
        return write_record(args, stage, started, fields)
    if stage == HOLD:
        risks.update({(regime, view, name): risk_fields(found)
                      for (regime, _, view, name), found in values.items()})
    if stage != FIT:
        table = build_table(args, stage, study, cuts, states, digests, values, risks)
        fields.update(first_hits_sha256=save_private(args, f"{stage.lower()}_hits", values),
                      risks=[{"arm": arm, "risk": found} for arm, found in risks.items()])
    digest = e0.publish(table, args.results / f"{stage}.csv")
    return write_record(args, stage, started, {**fields, "rows": len(table), "csv_sha256": digest})


def run_toy(root, code_commit):
    """Options of a toy run of every stage, in an empty directory."""
    args = argparse.Namespace(
        scope=TOY, results=root / "results", private_root=root / "private", source_csv=None,
        checkpoint_dir=None, device="cpu", code_commit=code_commit)
    args.results.mkdir()
    args.design_sha256 = write_design(args.results)
    for stage in STAGES:
        setattr(args, f"{stage.lower()}_sha256", run_stage(args, stage))
    return args


def run_smoke(output, code_commit):
    """Publish that the toy run passed; its tables are dropped and are no evidence."""
    e0._check_new(output)
    with tempfile.TemporaryDirectory(prefix="f28-l12-") as root:
        args = run_toy(Path(root), code_commit)
        records = {stage: json.loads((args.results / f"{stage}.json").read_text())
                   for stage in STAGES}
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": SMOKE, "scope": TOY, "design_sha256": args.design_sha256,
        "code_commit": code_commit, "versions": records[FIT]["versions"],
        "checks": "ALL_STAGES_PASSED", "outcomes": "DROPPED_NOT_EVIDENCE",
        "cal_status": [[row[name] for name in ("regime", "view", "filter", "status")]
                       for row in records[CAL]["cuts"]],
        "filter_cost": {stage: records[stage]["filter_cost"] for stage in STAGES[1:]},
        "profiles": {stage: record["profile"] for stage, record in records.items()}}), output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())}")


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L12 odd codes under predictable dependence")
    stages = parser.add_subparsers(dest="stage", required=True)
    options = stages.add_parser("design")
    options.add_argument("--results", type=Path, required=True, help="directory of the records")
    options = stages.add_parser("smoke")
    options.add_argument("--output", type=Path, required=True, help="new JSON record")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout that runs this module")
    for place, stage in enumerate(STAGES):
        options = stages.add_parser(stage.lower())
        options.set_defaults(scope=PRODUCTION)
        for name, text in (
                ("results", "directory of DESIGN.json and of the new records"),
                ("private-root", "local directory of maxima and first hits, outside --results"),
                ("source-csv", "original L05 table"),
                ("checkpoint-dir", "private L13 directory with the fitted states")):
            options.add_argument(f"--{name}", type=Path, required=True, help=text)
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
        for name in ("design", *(earlier.lower() for earlier in STAGES[:place])):
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of its JSON record")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.stage == "design":
        args.results.mkdir(exist_ok=True)
        print(f"DESIGN.json sha256={write_design(args.results)}")
    elif args.stage == "smoke":
        run_smoke(args.output, args.code_commit)
    else:
        private, results = args.private_root.resolve(), args.results.resolve()
        if results in (private, *private.parents) or private in results.parents:
            parser.error("--private-root must be outside --results")
        run_stage(args, args.stage.upper())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
