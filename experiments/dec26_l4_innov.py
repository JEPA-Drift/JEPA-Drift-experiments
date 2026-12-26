"""L4-INNOV causal innovation filters before or after three frozen views on one AR null.

CLI: python -m experiments.dec26_l4_innov --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV [--smoke]
Exit status is 0 for a published table, even when a filter failed, so read the status column. L12
verifies the L05 table, the L13 manifest and every frozen state, and a mismatch raises before any
filter or monitor path is drawn. No encoder or readout is trained, selected or overwritten.

Null: x[0] = e[0], x[t] = 0.6 x[t-1] + 0.8 e[t], the stationary L18 recursion of the D0 rows e of
world 101. The views are the three width 8 views of L4-TEMP at initialization 0.

Filters, with c a fixed FIT center. Tick 0 is unchanged and no lag crosses a path:
    UNFILTERED     the view of x[t]
    RAW_FITTED     the view of c + (x[t] - c - phi (x[t-1] - c)) / sqrt(1 - phi^2), with one
                   phi for all 64 columns, by pooled least squares
    LATENT_FITTED  c + (z[t] - c - (z[t-1] - c) A) sd(z) / sd(residual) on the codes z of the
                   view, with a full 8 x 8 least squares A and one ratio per column
    RAW_ORACLE     RAW_FITTED with the true phi 0.6 and the same c, an ORACLE_DIAGNOSTIC
A fit that is nonfinite, unstable, rank deficient or without scale keeps its rows and a status.

Cohorts: base b is replicate 150000 + b of HEAD_TRAIN for FILTER_FIT, 155000 + b of NORM (its
first 256 ticks), 160000 + b of CAL, 165000 + b of HOLD, 170000 + b of ALT and 180000 + b of
DIAG. Every view and filter reads the same raw paths. Each has its own NORM reference and strict
CAL cutoff at alpha 0.05. Targets are locked before CAL, and all cutoffs before HOLD and ALT.

ALT: both cohorts start from one null innovation base and one L05 MEAN vector delta, from tick
index 125 on, and share their prefix with the null path.
    OBSERVED_STEP     adds delta to x after the recursion, so the level moves by delta
    INNOVATION_SHIFT  adds delta to e before the recursion, so the level moves by 0.8 delta at
                      first and by 2 delta in the limit
e[t] and x[t] have the same covariance, so delta has raw input units in both. With J the KL of
delta per IID tick, the raw KL of the first H = 125 changed ticks given the prefix is
J [1 + (H - 1)(1 - phi)^2] / (1 - phi^2) and H J. The two are not matched in information, no
encoded KL is available, and their results are never pooled.

Table: FIT rows hold each filter, and IDENTITY rows check on IID paths that a zero lag returns the
same inputs, codes and scores. CUT rows hold the cutoffs. ARM rows hold the attained HOLD risk
and the ALT first-hit partition, where an alarm before onset_tick costs loss_cap. CONTRAST rows
are one filter minus UNFILTERED on shared bases, so a negative LOSS delta favors the filter. Read
them beside both attained HOLD risks.

Design effect: one value or one difference per independent path, so deff is the fixed R0 value
1.0. Intervals condition on one world, the frozen views, one filter fit, NORM and CAL. Rows share
bases and are dependent. This world was screened before, so the scope is PILOT_MECHANISTIC.

Smoke: --smoke profiles the same frozen states on small cohorts of the reserved smoke world at
separate counters, with its own filter fit. Its rows are labeled SMOKE_ONLY.
"""
import argparse
import json
import math
import resource
import time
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
from experiments import dec26_l4_l17 as l17
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import WITHHELD
from experiments.masked_night_data import (
    ALT, CAL, DIAG, HEAD_TRAIN, HOLD, NORM, OBS_DIM, PRETRAIN, TICKS, make_target, make_world,
    target_moments)
from experiments.masked_night_linear import RANK_RTOL
from experiments.masked_night_monitor import (
    CONSTANT_RTOL, LOSS_CAP, MEAN_BANK, OK, first_alarms, fit_reference, score_paths)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

PRIMARY, ALPHA, VIEWS, NORM_TICKS = temp.PRIMARY, temp.ALPHA, temp.VIEWS, temp.NORM_TICKS
FINAL = risk.Plan(
    l03.PILOT_MECHANISTIC, PRIMARY.screen.profile.world_id,
    {HEAD_TRAIN: 32, NORM: 16, DIAG: 8, CAL: 2048, HOLD: 4096, ALT: 256},
    {HEAD_TRAIN: 150000, NORM: 155000, DIAG: 180000, CAL: 160000, HOLD: 165000, ALT: 170000})
SMOKE = risk.Plan(
    l03.SMOKE_ONLY, r0.SMOKE.profile.world_id,
    {HEAD_TRAIN: 32, NORM: 16, DIAG: 8, CAL: 64, HOLD: 64, ALT: 32},
    {HEAD_TRAIN: 950000, NORM: 955000, DIAG: 980000, CAL: 960000, HOLD: 965000, ALT: 970000})

UNFILTERED, RAW_FITTED, LATENT_FITTED, RAW_ORACLE = (
    "UNFILTERED", "RAW_FITTED", "LATENT_FITTED", "RAW_ORACLE")
RAW_SPACE, LATENT_SPACE, ZERO_LAG = "RAW_INPUT", "LATENT_CODE", "ZERO_LAG_IDENTITY"
AR_NULL, IID_FIXTURE = "AR_NULL", "IID_FIXTURE"
OBSERVED_STEP, INNOVATION_SHIFT = "OBSERVED_STEP", "INNOVATION_SHIFT"
FINALS = ((HOLD, AR_NULL), (ALT, OBSERVED_STEP), (ALT, INNOVATION_SHIFT))
FILTER_NONFINITE, FILTER_UNSTABLE = "FILTER_NONFINITE", "FILTER_UNSTABLE"
FILTER_ZERO_LAG, FILTER_ZERO_SCALE = "FILTER_ZERO_LAG_NORM", "FILTER_ZERO_SCALE"
FILTER_RANK_DEFICIENT, IDENTITY_FAILED = "FILTER_RANK_DEFICIENT", "IDENTITY_FAILED"
DESIGN, FILTER_FIT, IDENTITY = "CAUSAL_INNOVATION_FILTER", "FILTER_FIT", "IDENTITY"
SIDE = ("filter", "filter_class", "cut_status", "rank_level", "boundary",
        "monitor_reference_sha256")
COLUMNS = (
    "source", "protocol", "scope", "design", *l17.PROVENANCE, "setup_sha256",
    "target_lock_sha256", "seal_sha256", "data_world_id", "bank", "alpha", "null_condition",
    "ar_phi", "norm_first_replicate", "n_norm_paths", "norm_ticks", "norm_base_sha256",
    "norm_rows_sha256", "n_cal", "cal_base_sha256", "cal_rows_sha256", "n_hold", "n_alt",
    *l12.HORIZON, "record", "arm", "readout", "width", "dim_matched", "rank", "control",
    *l03.OWNED, "initial_encoder_sha256", "checkpoint_epoch", "updates", "budget_updates",
    "filter", "filter_space", "filter_class", "coefficient_source", "filter_status",
    "lag_coefficient", "lag_rank", "filter_fit_role", "filter_fit_tag", "n_fit_paths",
    "n_lag_pairs", "filter_fit_sha256", "filter_sha256", "norm_status", "n_active",
    "monitor_reference_sha256", "cut_status", "rank_level", "boundary", "calibration_strata",
    "binding_strata", "role", "cohort", "n_base", "first_replicate", "base_sha256",
    "rows_sha256", "target_kind", "target_sha256", "shift_rule", "shift_added_to",
    "shift_units", "shift_onset_index", "shift_sha256", "level_gain_first", "level_gain_limit",
    "pairing", "iid_tick_kl", "block_kl_ticks", "raw_block_kl", "raw_block_kl_status",
    "encoded_block_kl_status", "kl_comparison", "transform_equal", "codes_equal",
    "scores_equal", "max_code_difference", "contrast", "metric", "status", "n_failed",
    "n_invalid", "n_alarm", "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall",
    "prealarm_rate", "mean_loss", "mean_delay", l18.SEMS[r0.USEFUL], l18.SEMS[r0.PREALARM],
    l18.SEMS[r0.LOSS], *l18.RISK, *(f"reference_{name}" for name in (*SIDE, *l18.RISK)),
    "n_pairs", "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down",
    "interval")


class Filter(NamedTuple):
    """Input of one filter, its class and the origin of its coefficient, as table fields."""
    filter_space: str
    filter_class: str
    coefficient_source: str


FILTERS = {
    UNFILTERED: Filter("NONE", "BASELINE", "NONE"),
    RAW_FITTED: Filter(RAW_SPACE, "FITTED", FILTER_FIT),
    LATENT_FITTED: Filter(LATENT_SPACE, "FITTED", FILTER_FIT),
    RAW_ORACLE: Filter(RAW_SPACE, "ORACLE_DIAGNOSTIC", "DECLARED_AR_PHI")}
ARMS = tuple(product(VIEWS, FILTERS))


class LagFilter(NamedTuple):
    """Fixed center (d,), lag coefficient, a scalar or (d, d), and gain, a scalar or (d,)."""
    center: np.ndarray
    lag: np.ndarray
    gain: np.ndarray


class Fitted(NamedTuple):
    """One filter fit: status, FIT center, operator if usable, and its scalar lag or rank."""
    status: str
    center: np.ndarray = None
    operator: LagFilter = None
    lag_coefficient: float = None
    lag_rank: int = None


class Arms(NamedTuple):
    """Frozen parts of all arms: encoders by view, filters and usable references by arm."""
    embed: dict
    filters: dict
    references: dict


class Sealed(NamedTuple):
    """Everything fixed before HOLD and ALT are drawn, with its digest.

    An arm is (view, filter). fields has the table fields and monitors the threshold without
    hits of each arm. identity, sets and failed describe the fixture and the cohorts so far.
    """
    arms: Arms
    fields: dict
    monitors: dict
    identity: dict
    sets: dict
    failed: dict
    sha256: str


def innovation_block_kl(per_tick, ticks=LOSS_CAP):
    """Raw KL of a fixed shift of every standardized innovation over its first ticks."""
    return ticks * per_tick


def lock_targets(draws):
    """{construction: table fields} of both alternatives, fixed before any path is drawn."""
    shared = {**temp._shift_fields(draws, l18.AR), "shift_units": "RAW_INPUT",
              "pairing": "SHARED_NULL_INNOVATIONS", "kl_comparison": "NOT_INFORMATION_MATCHED"}
    phi, per_tick = l18.AR_PHI, draws.target.kl_alt_null
    return {
        OBSERVED_STEP: {
            **shared, "shift_added_to": "LEVEL_AFTER_RECURSION", "level_gain_first": 1.0,
            "level_gain_limit": 1.0},
        INNOVATION_SHIFT: {
            **shared, "shift_added_to": "INNOVATION_BEFORE_RECURSION",
            "level_gain_first": math.sqrt(1.0 - phi ** 2),
            "level_gain_limit": math.sqrt((1.0 + phi) / (1.0 - phi)),
            "raw_block_kl": innovation_block_kl(per_tick)}}


def batches(draws, role):
    """Yield (null innovations, {cohort: rows}), each (m, 375, 64), per R0 batch of one role.

    The L18 IID path of an ALT base is its innovation path plus the shift from ONSET on, so the
    AR recursion of it is the innovation shift with an unchanged prefix.
    """
    for null, rows in temp.batches(draws, role):
        if role == ALT:
            yield null, {OBSERVED_STEP: rows[l18.AR],
                         INNOVATION_SHIFT: l18.autoregress(rows[l18.IID])}
        elif role == DIAG:
            yield null, {IID_FIXTURE: rows[l18.IID]}
        else:
            yield null, {AR_NULL: rows[l18.AR]}


def collect(draws, role, ticks=TICKS):
    """(rows, table fields) of one small null cohort, cut to its first ticks."""
    nulls, drawn = zip(*batches(draws, role))
    [name] = drawn[0]
    rows = np.concatenate([part[name] for part in drawn])[:, :ticks]
    return rows, {
        "role": role, "cohort": name, "n_base": draws.plan.n[role],
        "first_replicate": draws.plan.first[role],
        "base_sha256": array_sha256(np.concatenate(nulls)[:, :ticks]),
        "rows_sha256": array_sha256(rows)}


def _lagged(rows, lag):
    return rows @ lag if np.ndim(lag) else lag * rows


def apply_filter(operator, paths):
    """Rescaled innovations of (n, T, d) levels, from the current and the previous tick only.

    This is center + gain ((x[t] - center) - (x[t-1] - center) lag) with the constant collected
    in offset, so a zero lag with unit gain is an exact identity. Tick 0 is unchanged.
    """
    center, lag, gain = operator
    out = np.array(paths, dtype=np.float64)
    with np.errstate(over="ignore", invalid="ignore"):
        offset = center - gain * (center - _lagged(center, lag))
        out[:, 1:] = gain * (out[:, 1:] - _lagged(out[:, :-1], lag)) + offset
    return out


def raw_filter(center, phi):
    """Filter of one shared raw coefficient with the stationary innovation scale."""
    if not (np.isfinite(center).all() and math.isfinite(phi)):
        return Fitted(FILTER_NONFINITE, center)
    if abs(phi) >= 1.0:
        return Fitted(FILTER_UNSTABLE, center, lag_coefficient=phi)
    return Fitted(COMPLETE, center, LagFilter(center, phi, 1.0 / math.sqrt(1.0 - phi ** 2)), phi)


def fit_raw(paths):
    """One lag coefficient for all columns of (n, T, d) paths, from within-path pairs."""
    with np.errstate(over="ignore", invalid="ignore"):
        center = paths.mean(axis=(0, 1))
        lagged, current = paths[:, :-1] - center, paths[:, 1:] - center
        norm = float((lagged ** 2).sum())
        if not math.isfinite(norm):
            return Fitted(FILTER_NONFINITE, center)
        if norm <= lagged.size * (CONSTANT_RTOL * np.abs(paths).max()) ** 2:
            return Fitted(FILTER_ZERO_LAG, center)
        return raw_filter(center, float((lagged * current).sum()) / norm)


def fit_latent(codes):
    """Full lag matrix and column scales of (n, T, d) codes, from within-path pairs."""
    with np.errstate(over="ignore", invalid="ignore"):
        center, width = codes.mean(axis=(0, 1)), codes.shape[-1]
        centered = codes - center
    if not np.isfinite(centered).all():
        return Fitted(FILTER_NONFINITE, center)
    lagged, current = (part.reshape(-1, width) for part in (centered[:, :-1], centered[:, 1:]))
    lag, _, rank, _ = np.linalg.lstsq(lagged, current, rcond=RANK_RTOL)
    rank = int(rank)
    if rank < width:
        return Fitted(FILTER_RANK_DEFICIENT, center, lag_rank=rank)
    level, residual = codes.std(axis=(0, 1)), (current - lagged @ lag).std(axis=0)
    floor = np.maximum(CONSTANT_RTOL * np.abs(codes).max(axis=(0, 1)), np.finfo(float).tiny)
    if not ((level > floor) & (residual > floor)).all():
        return Fitted(FILTER_ZERO_SCALE, center, lag_rank=rank)
    operator = LagFilter(center, lag, level / residual)
    if not all(np.isfinite(part).all() for part in operator):
        return Fitted(FILTER_NONFINITE, center, lag_rank=rank)
    return Fitted(COMPLETE, center, operator, lag_rank=rank)


def fit_filters(embed, paths):
    """{arm: Fitted} of every filter, all from the same FILTER_FIT paths."""
    raw, filters = fit_raw(paths), {}
    for key in VIEWS:
        found = {UNFILTERED: Fitted(COMPLETE), RAW_FITTED: raw,
                 LATENT_FITTED: fit_latent(embed[key](paths)),
                 RAW_ORACLE: raw_filter(raw.center, l18.AR_PHI)}
        filters.update({(key, name): fitted for name, fitted in found.items()})
    return filters


def _embed(family, view, paths):
    codes = np.asarray(view.project(family.encode(paths.reshape(-1, OBS_DIM))), dtype=np.float64)
    return codes.reshape(*paths.shape[:2], -1)


def arm_codes(embed, operators, rows):
    """{filter: (m, T, d) codes} of one view; the unfiltered rows are encoded once."""
    found, levels = {}, embed(rows) if operators else None
    for name, operator in operators.items():
        if FILTERS[name].filter_space == RAW_SPACE:
            found[name] = embed(apply_filter(operator, rows))
        else:
            found[name] = levels if operator is None else apply_filter(operator, levels)
    return found


def _operators(filters, key, arms):
    return {name: filters[key, name].operator for name in FILTERS if (key, name) in arms}


def fit_norms(embed, filters, rows):
    """{arm: (status, Reference or None)} from the filtered NORM codes of each arm."""
    states = {arm: (filters[arm].status, None) for arm in ARMS}
    usable = [arm for arm in ARMS if filters[arm].status == COMPLETE]
    for key in VIEWS:
        operators = _operators(filters, key, usable)
        for name, codes in arm_codes(embed[key], operators, rows).items():
            flat, status, reference = codes.reshape(-1, codes.shape[-1]), r0.NORM_NONFINITE, None
            if np.isfinite(flat).all():
                reference = fit_reference(flat, NORM)
                status = COMPLETE if reference.active.any() else r0.NORM_CONSTANT
            states[key, name] = status, reference
    return states


def check_identity(embed, filters, states, rows):
    """{(view, space): fields} of the zero-lag filter on IID rows, compared bit for bit."""
    found = {}
    for key, space in product(VIEWS, (RAW_SPACE, LATENT_SPACE)):
        levels = embed[key](rows)
        if space == RAW_SPACE:
            source, zero = rows, LagFilter(filters[key, RAW_FITTED].center, 0.0, 1.0)
            filtered = apply_filter(zero, source)
            codes = embed[key](filtered)
        else:
            source, width = levels, levels.shape[-1]
            zero = LagFilter(filters[key, LATENT_FITTED].center, np.zeros((width, width)),
                             np.ones(width))
            filtered = codes = apply_filter(zero, source)
        pairs = {"transform_equal": (source, filtered), "codes_equal": (levels, codes)}
        status, reference = states[key, UNFILTERED]
        if status == COMPLETE:
            pairs["scores_equal"] = [
                score_paths(reference, side)[0][MEAN_BANK] for side in (levels, codes)]
        equal = {name: bool(np.array_equal(*pair)) for name, pair in pairs.items()}
        passed = status == COMPLETE and all(equal.values())
        found[key, space] = {
            "filter": ZERO_LAG, "filter_space": space, "lag_coefficient": 0.0, **equal,
            "max_code_difference": float(np.abs(codes - levels).max()),
            "status": COMPLETE if passed else IDENTITY_FAILED}
    return found


def scan(arms, readers, draws, role):
    """Stream one role, keeping only the (m,) values that readers {arm: scores -> (m,)} return.

    Returns {(arm, cohort): (n,) values}, the cohort fields by (role, cohort) and the failed
    path counts by (role, cohort, arm).
    """
    n, started = draws.plan.n[role], time.perf_counter()
    digests, parts, failed = {}, {}, {}
    for null, cohorts in batches(draws, role):
        for name, batch in {risk.BASE: null, **cohorts}.items():
            digests.setdefault(name, risk._path_digest(n)).update(batch.tobytes())
        for (cohort, batch), key in product(cohorts.items(), VIEWS):
            operators = _operators(arms.filters, key, readers)
            for name, codes in arm_codes(arms.embed[key], operators, batch).items():
                arm = key, name
                scores, status = score_paths(arms.references[arm], codes)
                place = role, cohort, arm
                failed[place] = failed.get(place, 0) + int((status != OK).sum())
                parts.setdefault((arm, cohort), []).append(readers[arm](scores[MEAN_BANK]))
    base = digests.pop(risk.BASE).hexdigest()
    sets = {(role, cohort): {
        "role": role, "cohort": cohort, "n_base": n, "first_replicate": draws.plan.first[role],
        "base_sha256": base, "rows_sha256": digest.hexdigest()}
        for cohort, digest in digests.items()}
    print(f"{role} paths={n} seconds={time.perf_counter() - started:.1f}", flush=True)
    return {key: np.concatenate(found) for key, found in parts.items()}, sets, failed


def arm_fields(view, name, fitted, state, fit_set):
    """Table fields of one arm: frozen view, filter fit and NORM reference."""
    (status, reference), origin = state, FILTERS[name]
    fields = {**view, "filter": name, **origin._asdict(), "filter_status": fitted.status,
              "lag_coefficient": fitted.lag_coefficient, "lag_rank": fitted.lag_rank,
              "norm_status": status, "monitor_reference_sha256": risk._reference_sha256(reference)}
    if reference is not None:
        fields["n_active"] = int(reference.active.sum())
    if name != UNFILTERED:
        fields.update(filter_fit_role=FILTER_FIT, filter_fit_tag=fit_set["role"],
                      n_fit_paths=fit_set["n_base"], filter_fit_sha256=fit_set["rows_sha256"])
    if origin.coefficient_source == FILTER_FIT:
        fields["n_lag_pairs"] = fit_set["n_base"] * (TICKS - 1)
    if fitted.operator is not None:
        digests = "".join(map(array_sha256, fitted.operator))
        fields["filter_sha256"] = e0._sha256(digests.encode())
    return fields


def seal(embed, views, draws, locked, provenance):
    """Sealed filters, references and cutoffs of every arm, from FILTER_FIT, NORM and CAL only."""
    paths, fit_set = collect(draws, HEAD_TRAIN)
    filters = fit_filters(embed, paths)
    norm, norm_set = collect(draws, NORM, NORM_TICKS)
    states = fit_norms(embed, filters, norm)
    fixture, fixture_set = collect(draws, DIAG)
    identity = check_identity(embed, filters, states, fixture)
    arms = Arms(embed, filters, l17._usable(states))
    maxima, sets, failed = scan(
        arms, dict.fromkeys(arms.references, risk._path_maxima), draws, CAL)
    monitors = {arm: temp.fresh_cut(AR_NULL, maxima[arm, AR_NULL]) if arm in arms.references
                else r0.Monitor(states[arm][0]) for arm in ARMS}
    sets.update({(part["role"], part["cohort"]): part
                 for part in (fit_set, norm_set, fixture_set)})
    fields = {(key, name): arm_fields(views[key], name, filters[key, name], states[key, name],
                                      fit_set) for key, name in ARMS}
    digest = risk._json_sha256({
        "alpha": ALPHA, "bank": MEAN_BANK, "filters": FILTERS, "plan": asdict(draws.plan),
        "provenance": provenance, "targets": locked, "sets": list(sets.values()),
        "fields": [[*key, fields[key, name]] for key, name in ARMS],
        "identity": [[*key, part] for (key, _), part in identity.items()],
        "cuts": [[*key, name, monitors[key, name].status, monitors[key, name].threshold
                  and asdict(monitors[key, name].threshold)] for key, name in ARMS]})
    print(f"sealed cutoffs={len(monitors)} seal_sha256={digest}", flush=True)
    return Sealed(arms, fields, monitors, identity, sets, failed, digest)


def audit(sealed, draws, locked):
    """(monitors with hits, cohort fields, failed counts) of HOLD and both ALT cohorts."""
    readers = {arm: partial(first_alarms, threshold=monitor.threshold)
               for arm, monitor in sealed.monitors.items() if monitor.threshold is not None}
    hits, sets, failed = {}, {}, {}
    for role in (HOLD, ALT):
        found, described, counts = scan(sealed.arms, readers, draws, role)
        sets.update(described)
        failed.update(counts)
        for (arm, cohort), values in found.items():
            hits.setdefault(arm, {})[role, cohort] = values
    for cohort, fields in locked.items():
        sets[ALT, cohort].update(fields)
    monitors = {arm: replace(monitor, hits=hits.get(arm, {}))
                for arm, monitor in sealed.monitors.items()}
    return monitors, sets, failed


def _cut(sealed, arm):
    monitor = sealed.monitors[arm]
    return {**sealed.fields[arm], "cut_status": monitor.status, **l17._threshold_fields(monitor)}


def fixed_rows(views, sealed):
    """FIT row of every arm, IDENTITY row of every view and space, and CUT row of every arm."""
    for arm in ARMS:
        fitted, source = sealed.arms.filters[arm], {"role": PRETRAIN}
        if arm[1] != UNFILTERED:
            source = sealed.sets[HEAD_TRAIN, AR_NULL]
        yield {"record": l03.FIT, **sealed.fields[arm], **source, "status": fitted.status}
    for (key, _), fields in sealed.identity.items():
        yield {"record": IDENTITY, **views[key], **sealed.sets[DIAG, IID_FIXTURE], **fields}
    for arm in ARMS:
        row = _cut(sealed, arm)
        yield {"record": l17.CUT, **row, **sealed.sets[CAL, AR_NULL], "status": row["cut_status"],
               "n_failed": sealed.failed.get((CAL, AR_NULL, arm))}


def arm_rows(sealed, monitors, sets, failed):
    """HOLD and ALT outcomes of every arm, withheld if a path failed before an alarm."""
    for arm, (role, cohort) in product(ARMS, FINALS):
        monitor = monitors[arm]
        row = {"record": r0.ARM, **_cut(sealed, arm), **sets[role, cohort],
               "status": monitor.status, "n_failed": failed.get((role, cohort, arm))}
        if monitor.hits:
            hits = monitor.hits[role, cohort]
            row.update({**r0._outcome_fields(role, hits), "deff": r0.DEFF,
                        **l18._sems(role, hits), **l18._risk(monitor, AR_NULL)})
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(sealed, monitors, sets):
    """Each filter minus UNFILTERED on shared bases, beside the attained HOLD risk of both."""
    for key, name, (role, cohort) in product(VIEWS, tuple(FILTERS)[1:], FINALS):
        new, old = monitors[key, name], monitors[key, UNFILTERED]
        reference = _cut(sealed, (key, UNFILTERED))
        reference = {**{field: reference.get(field) for field in SIDE},
                     **l18._risk(old, AR_NULL)}
        row = {"record": r0.CONTRAST, **_cut(sealed, (key, name)), **sets[role, cohort],
               **l18._risk(new, AR_NULL), "contrast": "FILTER_MINUS_UNFILTERED",
               **{f"reference_{field}": value for field, value in reference.items()},
               "status": r0.PAIR_UNUSABLE}
        pair = [r0._base_values(role, monitor.hits[role, cohort])
                for monitor in (new, old) if monitor.hits]
        for metric in r0.METRICS[role]:
            measured = r0._contrast(metric, pair) if len(pair) == 2 else {}
            yield {**row, "metric": metric, **measured}


def run(study, plan, source_csv, directory, *, device):
    """Verify, lock, seal and audit every arm; returns the table and the setup payload."""
    device = resolve_device(device)
    l12._match("device", str(device), study.device)
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    frozen = {key: (family, view) for family in families for key, view in family.views.items()
              if key in VIEWS}
    l12._match("frozen views", sorted(frozen), sorted(VIEWS))
    embed = {key: partial(_embed, *frozen[key]) for key in VIEWS}
    views = {key: frozen[key][1].fields for key in VIEWS}
    world = make_world(e0.SEED, plan.world_id)
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    draws = temp.Draws(world, plan, target, target_moments(world, target)[0])
    locked = lock_targets(draws)
    lock = risk._json_sha256(locked)
    print(f"locked targets={len(locked)} target_lock_sha256={lock}", flush=True)
    sealed = seal(embed, views, draws, locked, provenance)
    monitors, sets, failed = audit(sealed, draws, locked)
    setup = {
        **asdict(study), "plan": asdict(plan), "cell": l12.CELL, "design": DESIGN, "views": VIEWS,
        "alpha": ALPHA, "bank": MEAN_BANK, "filters": FILTERS, "null_condition": l18.AR,
        "ar_phi": l18.AR_PHI, "norm_ticks": NORM_TICKS, "rank_rtol": RANK_RTOL,
        "scale_rtol": CONSTANT_RTOL, "targets": locked, **l12.HORIZON, "windows": r0.WIDTHS,
        "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    norm, cal = sealed.sets[NORM, AR_NULL], sealed.sets[CAL, AR_NULL]
    shared = {
        **provenance, **l12.HORIZON, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": plan.scope, "design": DESIGN, "setup_sha256": risk._json_sha256(setup),
        "target_lock_sha256": lock, "seal_sha256": sealed.sha256, "data_world_id": plan.world_id,
        "bank": MEAN_BANK, "alpha": ALPHA, "null_condition": l18.AR, "ar_phi": l18.AR_PHI,
        "norm_first_replicate": norm["first_replicate"], "n_norm_paths": norm["n_base"],
        "norm_ticks": NORM_TICKS, "norm_base_sha256": norm["base_sha256"],
        "norm_rows_sha256": norm["rows_sha256"], "n_cal": cal["n_base"],
        "cal_base_sha256": cal["base_sha256"], "cal_rows_sha256": cal["rows_sha256"],
        "n_hold": plan.n[HOLD], "n_alt": plan.n[ALT]}
    rows = [*fixed_rows(views, sealed), *arm_rows(sealed, monitors, sets, failed),
            *contrast_rows(sealed, monitors, sets)]
    l12._match("undeclared columns", sorted(set().union(*rows) - set(COLUMNS)), [])
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L4-INNOV causal filtering of one AR null")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="local L13 directory with the manifest and the fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="small profiling run on the smoke world at separate counters")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    started = time.perf_counter()
    table, setup = run(PRIMARY, SMOKE if args.smoke else FINAL, args.source_csv,
                       args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    usage = {"seconds": round(time.perf_counter() - started, 1),
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"profile={json.dumps(usage, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
