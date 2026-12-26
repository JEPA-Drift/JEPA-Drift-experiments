"""L4-TEMP temporal null calibration of three frozen views at one locked alpha.

CLI: python -m experiments.dec26_l4_temp --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV [--smoke]
Exit status is 0 for a published table, even when a view failed, so read the status column. Any
identity, digest, threshold or NORM mismatch raises before a fresh path is drawn. Nothing is
trained, selected or overwritten, and no checkpoint path or row is exported.

Views: TOKEN_PCA at width 8 of JEPA and RECONSTRUCTION, and PCA at width 8 of the inputs, on the
one frozen world 101 and initialization 0. L12 verifies and freezes every state.

Conditions: IID, AR and VOL are the exact L18 transforms of the same D0 null innovations. IID and
AR have the same Gaussian law at every tick, so they are the primary comparison, and VOL is
secondary. Equal laws at a tick do not imply equal laws of the path maximum.

Rules, all at alpha 0.05 on MEAN_BANK with strict first hits:
    OLD                       L05 composite cutoff on the L05 NORM, replicate 1, never refitted
    HIST_NORM_MATCHED_CAL     L05 NORM, one rank cutoff per condition from its own CAL paths
    MATCHED_NORM_MATCHED_CAL  location, scale and cutoff of each condition from its own paths
    COMPOSITE                 L05 NORM, the largest HIST_NORM_MATCHED_CAL cutoff of a view
The two matched rules must be told the condition, so they are SOURCE_KNOWN diagnostics. COMPOSITE
reads no condition label. OLD rests on 128 CAL bases and the others on 2048, so n_cal is kept on
every rule row. A rule moves only the score reference or the cutoff, never a view.

Cohorts: base b is replicate 120000 + b of NORM (the first 256 ticks of 16 paths), 125000 + b of
CAL, 130000 + b of HOLD and 140000 + b of ALT. Conditions and rules share every base. HOLD and ALT
are drawn only after every cutoff and its provenance are sealed.

ALT: the null twin is transformed first, then the fixed L05 MEAN shift is added from zero-based
tick 125 on (RAW_FIXED). raw_block_kl is the KL of the first H = 125 changed raw ticks given the
prefix. With J per IID tick it is H J for IID and J [1 + (H - 1)(1 - phi)^2] / (1 - phi^2) for
AR. It is unavailable for VOL and for every encoded path.

Table: FIT rows identify the views and CUT rows hold each component cutoff. MAXIMUM_LAW rows hold
HOLD quantiles of the path maximum on the L05 NORM; they are descriptive and tune nothing. ARM
rows hold the attained HOLD risk and the ALT first-hit partition, where an alarm before
onset_tick costs loss_cap. CONTRAST rows are one rule minus OLD on shared bases, so a negative
LOSS delta favors the rule. Read them beside both attained HOLD risks.

Design effect: the path is the unit, with one value or one difference per independent base, so
deff is the fixed R0 value 1.0. Intervals condition on one world, the fits, NORM and CAL. Rows
share bases and are dependent. This world was screened before, so the scope is
PILOT_MECHANISTIC and not a new replicate.

Memory: paths are drawn, scored and dropped in R0 batches. Only path maxima and first hits stay.

Smoke: --smoke profiles the same frozen states, L05 cutoffs and L05 NORM on small cohorts of the
reserved smoke world at separate counters. Its rows are labeled SMOKE_ONLY.
"""
import argparse
import json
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
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_conditional_run import WITHHELD
from experiments.masked_night_data import (
    ALT, CAL, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, TICKS, Target, World, make_target,
    make_world, sample_pair, sample_rows, target_moments)
from experiments.masked_night_linear import PCA
from experiments.masked_night_monitor import (
    LOSS_CAP, MEAN_BANK, OK, STRATA, Threshold, first_alarms, score_paths)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

PRIMARY, ALPHA, WIDTH = l12.PRIMARY, 0.05, l12.DIMS[0]
VIEWS = ((l12.TOKEN, JEPA, WIDTH), (l12.TOKEN, RECONSTRUCTION, WIDTH), (l12.DIRECT, PCA, WIDTH))
CONDITIONS, FINALS = tuple(l18.CONDITIONS), (HOLD, ALT)
NORM_TICKS, QUANTILES, QUANTILE_METHOD = 256, (0.5, 0.95, 0.99), "inverted_cdf"
FINAL = risk.Plan(
    l03.PILOT_MECHANISTIC, PRIMARY.screen.profile.world_id,
    {NORM: 16, CAL: 2048, HOLD: 4096, ALT: 256},
    {NORM: 120000, CAL: 125000, HOLD: 130000, ALT: 140000})
SMOKE = risk.Plan(
    l03.SMOKE_ONLY, r0.SMOKE.profile.world_id,
    {NORM: 16, CAL: 64, HOLD: 64, ALT: 32},
    {NORM: 920000, CAL: 925000, HOLD: 930000, ALT: 940000})

HISTORICAL, MATCHED = "HISTORICAL_NORM", "MATCHED_NORM"
OLD, HIST_CAL, NORM_CAL, COMPOSITE = (
    "OLD", "HIST_NORM_MATCHED_CAL", "MATCHED_NORM_MATCHED_CAL", "COMPOSITE")
FIXED, SOURCE_KNOWN, DEPLOYABLE = "HISTORICAL_FIXED", "SOURCE_KNOWN", "DEPLOYABLE_SOURCE_BLIND"
FRESH, MAXIMA, MAXIMUM_LAW = "L4_TEMP_CAL", "MAXIMA", "MAXIMUM_LAW"
DESIGN, RAW_FIXED, DESCRIPTIVE = "TEMPORAL_NULL_CALIBRATION", "RAW_FIXED", "DESCRIPTIVE_ONLY"
EXACT_RAW, UNAVAILABLE = "EXACT_RAW_GAUSSIAN_GIVEN_PREFIX", "UNAVAILABLE"
KL_PHI = {l18.IID: 0.0, l18.AR: l18.AR_PHI}
LAWS = {
    l18.IID: {"marginal_law": "GAUSSIAN", "comparison": "PRIMARY_EQUAL_MARGINAL"},
    l18.AR: {"marginal_law": "GAUSSIAN", "comparison": "PRIMARY_EQUAL_MARGINAL"},
    l18.VOL: {"marginal_law": "GAUSSIAN_SCALE_MIXTURE", "comparison": "SECONDARY"}}
SIDE = ("rule", "rule_status", "n_cal", "rank_level", "boundary")
COLUMNS = (
    "source", "protocol", "scope", "design", *l17.PROVENANCE, "setup_sha256", "seal_sha256",
    "data_world_id", "bank", "alpha", "n_hold", "n_alt", *l12.HORIZON, "record", "arm",
    "readout", "width", "dim_matched", "rank", "control", *l03.OWNED, "initial_encoder_sha256",
    "checkpoint_epoch", "updates", "budget_updates", "condition", "marginal_law", "comparison",
    *l18.CONDITIONS[l18.AR], *l18.CONDITIONS[l18.VOL], "rule", "rule_class",
    "uses_condition_label", "threshold_source", "norm_basis", "norm_status",
    "norm_first_replicate", "n_norm_paths", "norm_ticks", "norm_base_sha256", "norm_rows_sha256",
    "monitor_reference_sha256", "n_active", "n_cal", "cal_base_sha256", "rule_status",
    "rank_level", "boundary", "calibration_strata", "binding_strata", "component",
    "component_status", "component_boundary", "binding", "role", "n_base", "first_replicate",
    "base_sha256", "rows_sha256", "target_kind", "target_sha256", "shift_rule",
    "shift_onset_index", "shift_sha256", "iid_tick_kl", "block_kl_ticks", "raw_block_kl",
    "raw_block_kl_status", "encoded_block_kl_status", "quantile", "quantile_method",
    "maximum_quantile", "quantile_use", "metric", "status", "n_failed", "n_invalid", "n_alarm",
    "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall", "prealarm_rate",
    "mean_loss", "mean_delay", l18.SEMS[r0.USEFUL], l18.SEMS[r0.PREALARM], l18.SEMS[r0.LOSS],
    *l18.RISK, *(f"reference_{name}" for name in (*SIDE, *l18.RISK)), "n_pairs", "deff",
    "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval")


class Rule(NamedTuple):
    """Score reference, class and cutoff origin of one rule, named as table fields."""
    norm_basis: str
    rule_class: str
    uses_condition_label: bool
    threshold_source: str


RULES = {
    OLD: Rule(HISTORICAL, FIXED, False, l17.ORIGIN[l17.OLD]),
    HIST_CAL: Rule(HISTORICAL, SOURCE_KNOWN, True, FRESH),
    NORM_CAL: Rule(MATCHED, SOURCE_KNOWN, True, FRESH),
    COMPOSITE: Rule(HISTORICAL, DEPLOYABLE, False, FRESH)}


class Draws(NamedTuple):
    """Everything a fresh cohort is drawn from, with the one fixed raw ALT shift."""
    world: World
    plan: risk.Plan
    target: Target
    shift: np.ndarray


class Historical(NamedTuple):
    """Verified L05 inputs by view: alpha monitors, NORM states, and the NORM and CAL identity."""
    monitors: dict
    states: dict
    norm: dict
    cal: dict


class Sealed(NamedTuple):
    """Everything fixed before HOLD and ALT are drawn, with its digest.

    references has the usable score references and norms the NORM identity of all of them, by
    (view, NORM basis, condition). monitors has one threshold without hits per (view, rule,
    condition) and cal the CAL identity of each rule. sets and failed describe the fresh CAL.
    """
    references: dict
    norms: dict
    monitors: dict
    cal: dict
    sets: dict
    failed: dict
    sha256: str


def block_kl(per_tick, phi, ticks=LOSS_CAP):
    """Raw KL of a fixed level step over its first ticks given the prefix, for Gaussian AR(1).

    The first changed innovation holds the whole step and each later one (1 - phi) of it.
    """
    return per_tick * (1.0 + (ticks - 1) * (1.0 - phi) ** 2) / (1.0 - phi ** 2)


def _where(name):
    return {"condition": name, **LAWS[name], **l18.CONDITIONS[name]}


def _shift_fields(draws, name):
    """Identity of the fixed ALT shift, with its raw block KL in the two Gaussian conditions."""
    per_tick, known = draws.target.kl_alt_null, name in KL_PHI
    return {"target_kind": draws.target.kind, "shift_rule": RAW_FIXED,
            "target_sha256": risk._json_sha256(asdict(draws.target)),
            "shift_onset_index": ONSET, "shift_sha256": array_sha256(draws.shift),
            "iid_tick_kl": per_tick, "block_kl_ticks": LOSS_CAP,
            "raw_block_kl": block_kl(per_tick, KL_PHI[name]) if known else None,
            "raw_block_kl_status": EXACT_RAW if known else UNAVAILABLE,
            "encoded_block_kl_status": UNAVAILABLE}


def batches(draws, role):
    """Yield (null innovations, {condition: rows}), each (m, 375, 64), per R0 batch of one role."""
    world, plan, target, shift = draws
    first, n = plan.first[role], plan.n[role]
    for start in range(0, n, r0.PATH_BATCH):
        bases = range(first + start, first + min(start + r0.PATH_BATCH, n))
        if role == ALT:
            twins = [sample_pair(world, target, replicate=base) for base in bases]
            null, alt = map(np.stack, zip(*twins))
            rows = l18.derive(world, null, shift)
            if not np.array_equal(rows[l18.IID], alt):
                raise ValueError("IID ALT paths do not reproduce the D0 alternative")
        else:
            null = np.stack([sample_rows(world, role, TICKS, replicate=base) for base in bases])
            rows = l18.derive(world, null)
        yield null, rows


def import_historical(study, source_csv, families):
    """L05 cutoffs and references of the frozen views, after every digest and row check of L17."""
    fields = {key: view.fields for family in families for key, view in family.views.items()}
    old, digests = l17.import_source(source_csv, study, {key: fields[key] for key in VIEWS})
    screen = study.screen
    norm = sample_rows(make_world(e0.SEED, screen.profile.world_id), NORM, screen.n_norm,
                       replicate=r0.NORM_REPLICATE)
    sha256, states = array_sha256(norm), {}
    l12._match("regenerated NORM sha256", sha256, digests["norm_sha256"])
    for family in families:
        states.update(l17.fit_references(family, norm, old))
    return Historical(
        {key: source.monitors[ALPHA] for key, source in old.items()}, states,
        {"norm_first_replicate": r0.NORM_REPLICATE, "n_norm_paths": 1,
         "norm_ticks": screen.n_norm, "norm_base_sha256": sha256, "norm_rows_sha256": sha256},
        {"n_cal": screen.n_cal, "cal_base_sha256": digests["rows_sha256"]})


def fit_norms(families, draws, historical):
    """({place: (status, Reference or None)}, {place: NORM fields}) of both NORM bases.

    A place is (view, NORM basis, condition). The L05 reference serves every condition, and each
    matched one reads the first NORM_TICKS ticks of its own transformed NORM paths.
    """
    states, norms = {}, {}
    nulls, drawn = zip(*batches(draws, NORM))
    shared = {"norm_first_replicate": draws.plan.first[NORM], "n_norm_paths": draws.plan.n[NORM],
              "norm_ticks": NORM_TICKS,
              "norm_base_sha256": array_sha256(np.concatenate(nulls)[:, :NORM_TICKS])}
    for name in CONDITIONS:
        rows = np.concatenate([part[name] for part in drawn])[:, :NORM_TICKS]
        matched = {**shared, "norm_rows_sha256": array_sha256(rows)}
        bases = {HISTORICAL: (historical.states, historical.norm),
                 MATCHED: (risk.fit_references(families, rows.reshape(-1, OBS_DIM)), matched)}
        for key, (basis, (fitted, fields)) in product(VIEWS, bases.items()):
            status, reference = fitted[key]
            states[key, basis, name] = status, reference
            norms[key, basis, name] = {
                **fields, "norm_status": status,
                "monitor_reference_sha256": risk._reference_sha256(reference),
                "n_active": None if reference is None else int(reference.active.sum())}
    return states, norms


def scan(families, references, readers, draws, role):
    """Stream one role, keeping only what readers {place: {label: scores -> (m,)}} return.

    Every batch is encoded once per family and condition and scored once per place, whatever the
    number of rules. Returns {(*place, label): (n,) values}, the cohort fields by
    (role, condition) and the failed path counts by (role, *place).
    """
    plan, started = draws.plan, time.perf_counter()
    digests = {name: risk._path_digest(plan.n[role]) for name in (risk.BASE, *CONDITIONS)}
    parts, failed = {}, {}
    for null, conditions in batches(draws, role):
        for name, batch in {risk.BASE: null, **conditions}.items():
            digests[name].update(batch.tobytes())
        for family, (name, batch) in product(families, conditions.items()):
            features = family.encode(batch.reshape(-1, OBS_DIM))
            for key, view in family.views.items():
                rows = view.project(features).reshape(*batch.shape[:2], -1)
                for place in product((key,), (HISTORICAL, MATCHED), (name,)):
                    if place not in readers:
                        continue
                    scores, status = score_paths(references[place], rows)
                    owner = role, *place
                    failed[owner] = failed.get(owner, 0) + int((status != OK).sum())
                    for label, read in readers[place].items():
                        parts.setdefault((*place, label), []).append(read(scores[MEAN_BANK]))
    sets = {}
    for name in CONDITIONS:
        sets[role, name] = {
            "role": role, "n_base": plan.n[role], "first_replicate": plan.first[role],
            "base_sha256": digests[risk.BASE].hexdigest(),
            "rows_sha256": digests[name].hexdigest()}
        if role == ALT:
            sets[role, name].update(_shift_fields(draws, name))
    print(f"{role} paths={plan.n[role]} seconds={time.perf_counter() - started:.1f}", flush=True)
    return {key: np.concatenate(found) for key, found in parts.items()}, sets, failed


def fresh_cut(name, maxima):
    """Strict rank cutoff of the complete CAL maxima of one condition, withheld if unusable."""
    status = r0._cal_status({name: maxima})
    if status != COMPLETE:
        return r0.Monitor(status)
    boundary, level = rank_boundary(maxima, ALPHA)
    return r0.Monitor(COMPLETE, Threshold(
        boundary, ALPHA, level, (name,), {name: boundary}, len(maxima), TICKS))


def composite_cut(components):
    """Largest cutoff over {condition: monitor}, withheld after any failed component."""
    failed = [found.status for found in components.values() if found.status != COMPLETE]
    if failed:
        return r0.Monitor(failed[0])
    cuts = {name: found.threshold.boundary for name, found in components.items()}
    boundary = max(cuts.values())
    binding = tuple(name for name in cuts if cuts[name] == boundary)
    return r0.Monitor(COMPLETE, replace(
        components[l18.IID].threshold, boundary=boundary, binding=binding,
        stratum_boundaries=cuts))


def seal(families, draws, historical, provenance):
    """Sealed references and cutoffs of every rule, from the L05 table, NORM and CAL only."""
    states, norms = fit_norms(families, draws, historical)
    references, plan = l17._usable(states), draws.plan
    readers = {place: {MAXIMA: risk._path_maxima} for place in references}
    maxima, sets, failed = scan(families, references, readers, draws, CAL)
    fresh = {place: fresh_cut(place[-1], maxima[(*place, MAXIMA)]) if place in references
             else r0.Monitor(state[0]) for place, state in states.items()}
    monitors = {}
    for key in VIEWS:
        composite = composite_cut({name: fresh[key, HISTORICAL, name] for name in CONDITIONS})
        for name in CONDITIONS:
            monitors[key, OLD, name] = historical.monitors[key]
            monitors[key, HIST_CAL, name] = fresh[key, HISTORICAL, name]
            monitors[key, NORM_CAL, name] = fresh[key, MATCHED, name]
            monitors[key, COMPOSITE, name] = composite
    cal = dict.fromkeys(RULES, {"n_cal": plan.n[CAL],
                                "cal_base_sha256": sets[CAL, l18.IID]["base_sha256"]})
    cal[OLD] = historical.cal
    digests = {key: {name: view.fields.get(name) for name in l03.OWNED}
               for family in families for key, view in family.views.items()}
    digest = risk._json_sha256({
        "alpha": ALPHA, "bank": MEAN_BANK, "rules": RULES, "plan": asdict(plan),
        "conditions": l18.CONDITIONS, "provenance": provenance,
        "alternative": [_shift_fields(draws, name) for name in CONDITIONS],
        "views": [[*key, digests[key]] for key in VIEWS],
        "norms": [[*place, fields] for place, fields in norms.items()],
        "cal": cal, "cal_sets": [sets[CAL, name] for name in CONDITIONS],
        "cuts": [[*place, monitor.status, monitor.threshold and asdict(monitor.threshold)]
                 for place, monitor in monitors.items()]})
    print(f"sealed cutoffs={len(monitors)} seal_sha256={digest}", flush=True)
    return Sealed(references, norms, monitors, cal, sets, failed, digest)


def audit(families, sealed, draws):
    """(monitors with hits, {(view, condition): HOLD maxima}, cohort fields, failed counts)."""
    hits, maxima, sets, failed = {}, {}, {}, {}
    for role in FINALS:
        readers = {place: {MAXIMA: risk._path_maxima} for place in sealed.references
                   if role == HOLD and place[1] == HISTORICAL}
        for (key, rule, name), monitor in sealed.monitors.items():
            if monitor.threshold is not None:
                place = key, RULES[rule].norm_basis, name
                readers.setdefault(place, {})[rule] = partial(
                    first_alarms, threshold=monitor.threshold)
        found, described, counts = scan(families, sealed.references, readers, draws, role)
        sets.update(described)
        failed.update(counts)
        for (key, _, name, label), values in found.items():
            if label == MAXIMA:
                maxima[key, name] = values
            else:
                hits.setdefault((key, label, name), {})[role, name] = values
    monitors = {place: replace(monitor, hits=hits.get(place, {}))
                for place, monitor in sealed.monitors.items()}
    return monitors, maxima, sets, failed


def _rule(sealed, key, rule, name):
    """Table fields of one rule: its class, score reference, CAL identity and cutoff."""
    monitor, chosen = sealed.monitors[key, rule, name], RULES[rule]
    return {"rule": rule, **chosen._asdict(), **sealed.norms[key, chosen.norm_basis, name],
            **sealed.cal[rule], "rule_status": monitor.status, **l17._threshold_fields(monitor)}


def cut_rows(views, sealed):
    """Component cutoffs of every rule: L05 strata for OLD and fresh conditions for the others.

    A COMPOSITE row names its component but no condition, since the rule never reads one.
    """
    for key, rule in product(VIEWS, RULES):
        for name in STRATA if rule == OLD else CONDITIONS:
            owner = l18.IID if rule == OLD else name
            monitor = sealed.monitors[key, rule, owner]
            part = sealed.monitors[key, HIST_CAL, name] if rule == COMPOSITE else monitor
            row = {"record": l17.CUT, **views[key], **_rule(sealed, key, rule, owner),
                   "component": name, "component_status": part.status, "role": CAL,
                   "status": monitor.status}
            if rule != OLD:
                place = CAL, key, RULES[rule].norm_basis, name
                row.update(sealed.sets[CAL, name], n_failed=sealed.failed.get(place))
            if RULES[rule].uses_condition_label:
                row.update(_where(name))
            if part.threshold is not None:
                row["component_boundary"] = part.threshold.stratum_boundaries[name]
            if monitor.threshold is not None:
                row["binding"] = name in monitor.threshold.binding
            yield row


def maximum_rows(views, sealed, maxima, sets, failed):
    """HOLD quantiles of the path maximum on the L05 NORM, withheld after any failed path."""
    for name, key, level in product(CONDITIONS, VIEWS, QUANTILES):
        place, values = (key, HISTORICAL, name), maxima.get((key, name))
        row = {"record": MAXIMUM_LAW, **views[key], **_where(name), **sets[HOLD, name],
               "norm_basis": HISTORICAL, **sealed.norms[place], "quantile": level,
               "quantile_method": QUANTILE_METHOD, "quantile_use": DESCRIPTIVE,
               "status": sealed.norms[place]["norm_status"],
               "n_failed": failed.get((HOLD, *place))}
        if values is not None and np.isnan(values).any():
            row["status"] = WITHHELD
        elif values is not None:
            row["maximum_quantile"] = float(np.quantile(values, level, method=QUANTILE_METHOD))
        yield row


def arm_rows(views, sealed, monitors, sets, failed):
    """HOLD and ALT outcomes of every rule, withheld if a path failed before an alarm."""
    for name, key, rule, role in product(CONDITIONS, VIEWS, RULES, FINALS):
        monitor = monitors[key, rule, name]
        row = {"record": r0.ARM, **views[key], **_where(name), **sets[role, name],
               **_rule(sealed, key, rule, name), "status": monitor.status,
               "n_failed": failed.get((role, key, RULES[rule].norm_basis, name))}
        if monitor.hits:
            hits = monitor.hits[role, name]
            row.update({**r0._outcome_fields(role, hits), "deff": r0.DEFF,
                        **l18._sems(role, hits), **l18._risk(monitor, name)})
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(views, sealed, monitors, sets):
    """Each fresh rule minus OLD on shared bases, beside the attained HOLD risk of both."""
    for name, key, rule, role in product(CONDITIONS, VIEWS, tuple(RULES)[1:], FINALS):
        new, old = (monitors[key, side, name] for side in (rule, OLD))
        reference = _rule(sealed, key, OLD, name)
        reference = {**{field: reference.get(field) for field in SIDE}, **l18._risk(old, name)}
        row = {"record": r0.CONTRAST, **views[key], **_where(name), **sets[role, name],
               **_rule(sealed, key, rule, name), **l18._risk(new, name),
               **{f"reference_{field}": value for field, value in reference.items()},
               "status": r0.PAIR_UNUSABLE}
        pair = [r0._base_values(role, monitor.hits[role, name])
                for monitor in (new, old) if monitor.hits]
        for metric in r0.METRICS[role]:
            measured = r0._contrast(metric, pair) if len(pair) == 2 else {}
            yield {**row, "metric": metric, **measured}


def run(study, plan, source_csv, directory, *, device):
    """Verify, seal and audit the three views; returns the table and the setup payload."""
    device = resolve_device(device)
    l12._match("device", str(device), study.device)
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    families = [family._replace(views={
        key: view for key, view in family.views.items() if key in VIEWS}) for family in families]
    families = [family for family in families if family.views]
    views = {key: view.fields for family in families for key, view in family.views.items()}
    l12._match("frozen views", sorted(views), sorted(VIEWS))
    historical = import_historical(study, source_csv, families)
    world = make_world(e0.SEED, plan.world_id)
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    draws = Draws(world, plan, target, target_moments(world, target)[0])
    sealed = seal(families, draws, historical, provenance)
    monitors, maxima, sets, failed = audit(families, sealed, draws)
    setup = {
        **asdict(study), "plan": asdict(plan), "cell": l12.CELL, "design": DESIGN, "views": VIEWS,
        "alpha": ALPHA, "bank": MEAN_BANK, "rules": RULES, "conditions": l18.CONDITIONS,
        "norm_ticks": NORM_TICKS, "target_kind": l12.TARGET_KIND, "iid_tick_kl": l12.KL,
        "shift_rule": RAW_FIXED, "quantiles": QUANTILES, "quantile_method": QUANTILE_METHOD,
        **l12.HORIZON, "windows": r0.WIDTHS, "path_batch": r0.PATH_BATCH,
        "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    shared = {
        **provenance, **l12.HORIZON, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": plan.scope, "design": DESIGN, "setup_sha256": risk._json_sha256(setup),
        "seal_sha256": sealed.sha256, "data_world_id": plan.world_id, "bank": MEAN_BANK,
        "alpha": ALPHA, "n_hold": plan.n[HOLD], "n_alt": plan.n[ALT]}
    rows = [*({"record": l03.FIT, **view, "role": PRETRAIN, "status": COMPLETE}
              for view in views.values()),
            *cut_rows(views, sealed), *maximum_rows(views, sealed, maxima, sets, failed),
            *arm_rows(views, sealed, monitors, sets, failed),
            *contrast_rows(views, sealed, monitors, sets)]
    l12._match("undeclared columns", sorted(set().union(*rows) - set(COLUMNS)), [])
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L4-TEMP temporal null calibration")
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
