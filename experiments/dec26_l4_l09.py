"""L09 unexpected mask that starts inside a path, on the L01 pilot, one cell per run.

CLI: python -m experiments.dec26_l4_l09 --cell CELL --device DEVICE --output CSV [--smoke]
Production runs the L01 pilot unit only. --smoke uses the reserved smoke world with reduced
sizes and one alpha. Exit status is 0 for a published table, even when an arm failed, so read
the status column. An error or interrupt publishes nothing, and nothing is overwritten.

Conditions: the complete path, and both L08 patterns crossed with two schedules. FIXED_TICK
starts the mask at tick 126. HIDDEN_TICK draws the first missing tick of each base uniformly
from 97 to 155, from seed domain 15 keyed by world, role and replicate only. Arms, patterns and
both cells share that clock. A mask that has started stays active to the last tick.

Stream: one complete-row L08 fit per arm serves every condition, with the MEAN readout. A row
with all columns visible takes its complete representation, which is computed once and shared by
all conditions, so paired prefixes are bitwise equal. Any other row enters as visible columns
only, through the L08 observed-column encoder. Unavailable values are NaN before encoding. The
encoder follows the visibility of the current row, and no scorer input holds the switch tick.
One score_paths call covers the 375 ticks against the complete NORM reference, without a reset.

Thresholds: INHERITED is the cutoff of the complete CAL stratum. COMPOSITE is the largest cutoff
of the five CAL strata, the conditions above. Each cutoff comes from calibrate_scores on CLEAN
CAL path maxima. References and thresholds are fixed before HOLD or ALT is drawn. Both rules
read the same score array. A failed stratum leaves COMPOSITE without a threshold.

Table: FIT rows hold the lineage, CAL_STRATUM rows the cutoff of each stratum, and ARM rows the
threshold, HOLD risk and ALT outcomes of one condition and rule. LOSS_CHANGE is masked minus
complete capped loss within an arm and rule. INTERACTION is the L08 contrast, the LOSS_CHANGE
of JEPA minus that of the reference arm. BASE rows give the hits of both rules on one HOLD or
ALT path. Their switch_tick is generator-side metadata that no scorer receives.

Phases: before_missing is an alarm earlier than the switch tick of its base, from_missing one at
or after it. A complete path has no switch, so its phase fields are empty or NOT_APPLICABLE.

Limits: one world, one initialization and two patterns. FIXED_TICK coincides with the first
changed ALT tick, so an alarm after the switch can answer the mask rather than the drift. Read
useful alarms beside the HOLD risk. Rows are dependent and intervals are not adjusted.
"""
import argparse
import json
from dataclasses import asdict, dataclass, field, replace
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l08 as l08
from experiments import masked_night_conditional_run as y2
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import MEAN_8, PROTOCOL
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, KL_LEVELS, NONLINEAR_SHARED, NORM, OBS_DIM, PRE_DEV, PRETRAIN, ROLES,
    TICKS, _rng, make_target, make_world, sample_pair, sample_rows)
from experiments.masked_night_data import MEAN as MEAN_DRIFT
from experiments.masked_night_monitor import (
    FIRST_TICK, INVALID, LOSS_CAP, MEAN_BANK, OK, WIDTHS, Reference, alarm_outcomes,
    first_alarms, fit_reference, score_paths)
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

ARMS, NO_ABSENCE = l08.ARMS, l08.NO_ABSENCE
NORM_REPLICATE, PATH_REPLICATE = 5, 40000
KL, _CLOCK_KEY = KL_LEVELS[1], 15
COMPLETE_PATH, NO_SWITCH = "COMPLETE_PATH", "NO_SWITCH"
SCHEDULES = FIXED, HIDDEN = "FIXED_TICK", "HIDDEN_TICK"
FIRST_MISSING, HIDDEN_FIRST, HIDDEN_LAST = 126, 97, 155
RULES = INHERITED, COMPOSITE = "INHERITED", "COMPOSITE"
AUDITED = (HOLD, ALT)
DESIGN = "UNEXPECTED_MASK_SWITCH"
CAL_STRATUM, LOSS_CHANGE, BASE = "CAL_STRATUM", "LOSS_CHANGE", "BASE"
BEFORE, FROM, NOT_APPLICABLE = "BEFORE_MISSING", "FROM_MISSING", "NOT_APPLICABLE"
ALARM, PATH_INVALID = "ALARM", "PATH_INVALID"
COUNTED = ("n_prealarm", "n_useful", "hold_n_alarm")
LINEAGE = ("dim", "n_active", "state_sha256", "normalizer_sha256")
COLUMNS = (
    "source", "protocol", "design", "scope", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "pretrain_sha256", "pre_dev_sha256",
    "norm_sha256", "cal_sha256", "hold_sha256", "alt_sha256", "cal_clock_sha256",
    "hold_clock_sha256", "alt_clock_sha256", "norm_replicate", "path_replicate_start", "n_norm",
    "n_cal", "n_hold", "n_alt", "target_kind", "kl_alt_null", "stratum", "bank", "record", "arm",
    "reference_arm", "readout", "condition", "pattern", "schedule", "absent_columns", "role",
    "alpha", "rule", "status", "control", "loss_units", "encoder_fit_role", "readout_fit_role",
    *LINEAGE, "fitted_pretrain_sha256", "initial_encoder_sha256", "checkpoint_rule",
    "checkpoint_epoch", "updates", "budget_updates", "epochs_scored", "last_mse",
    "last_target_variance", "calibration_strata", "binding_strata", "rank_level", "boundary",
    "stratum_boundary", "binding", "cal_n_failed", "hold_n_failed", "alt_n_failed", "n_alarm",
    "n_useful", "n_prealarm", "n_late", "n_no_alarm", "n_invalid", "n_cap", "useful_recall",
    "prealarm_rate", "mean_loss", "mean_delay", "hold_n_base", "hold_n_alarm", "hold_n_invalid",
    "hold_risk", *(f"{name}_{phase.lower()}" for name in COUNTED for phase in (BEFORE, FROM)),
    "n_pairs", "deff", "delta", "se", "lo95", "hi95", "interval", "arm_n_both_cap",
    "reference_n_both_cap", "n_all_cap", "n_headroom", "headroom", "base", "replicate",
    "switch_tick", "path_status",
    *(f"{rule.lower()}_{name}" for rule in RULES
      for name in ("status", "hit", "outcome", "phase", "loss")))


@dataclass(frozen=True)
class Condition:
    """One path condition: mask pattern, schedule of its first tick and its absent columns."""
    pattern: str
    schedule: str
    absent: tuple


@dataclass(frozen=True, eq=False)
class FrozenArm:
    """One arm fixed before HOLD and ALT: its encoders by absent columns, reference and rules.

    strata and failed are keyed by condition, cuts by alpha then condition, and rules by
    (rule, alpha) as monitors without hits. status says why an unusable arm has none of them.
    """
    status: str
    fields: dict
    encoders: dict = field(default_factory=dict)
    reference: Reference = None
    strata: dict = field(default_factory=dict)
    failed: dict = field(default_factory=dict)
    cuts: dict = field(default_factory=dict)
    rules: dict = field(default_factory=dict)


def make_conditions(world_id):
    """{name: Condition} of the complete path, then both L08 patterns under each schedule."""
    masked = product(l08.mask_patterns(world_id).items(), SCHEDULES)
    return {COMPLETE_PATH: Condition(NO_ABSENCE, NO_SWITCH, ()),
            **{f"{pattern}_{schedule}": Condition(pattern, schedule, absent)
               for (pattern, absent), schedule in masked}}


def switch_ticks(world_id, role, n):
    """{schedule: (n,) one-based first missing ticks} of one role, from its own seed domain."""
    code = ROLES.index(role)
    hidden = [_rng(e0.SEED, _CLOCK_KEY, world_id, code, PATH_REPLICATE + base).integers(
        HIDDEN_FIRST, HIDDEN_LAST, endpoint=True) for base in range(n)]
    return {FIXED: np.full(n, FIRST_MISSING), HIDDEN: np.array(hidden)}


def draw_paths(world, role, n):
    """(n, 375, 64) observed paths of CAL, HOLD or ALT, shared by every arm and condition."""
    # ponytail: repeats l08.draw_paths, whose replicates are constants; share it on a third use.
    replicates = range(PATH_REPLICATE, PATH_REPLICATE + n)
    if role != ALT:
        return np.stack([sample_rows(world, role, TICKS, replicate=key) for key in replicates])
    target = make_target(world, MEAN_DRIFT, KL)
    return np.stack([sample_pair(world, target, replicate=key)[1] for key in replicates])


def freeze_encoders(cell, profile, init_id, conditions, *, device):
    """{arm: {pattern: (FIT fields, MEAN encode or None)}}, from one complete-row fit per arm."""
    rows, frozen = a1._fit_rows(cell, profile), {}
    absences = {condition.pattern: condition.absent for condition in conditions.values()}
    digests = {"pretrain_sha256": array_sha256(rows[PRETRAIN]),
               "pre_dev_sha256": array_sha256(rows[PRE_DEV])}
    for arm in ARMS:
        fitted, model, normalizer = l08.fit_encoder(arm, rows, profile, init_id, device)
        control, loss_units = e0.CONTROLS[arm]
        fields = {"dim": MEAN_8.dim, "control": control, "loss_units": loss_units,
                  "encoder_fit_role": PRETRAIN,
                  "readout_fit_role": l03.READOUT_FIT_ROLES[MEAN_8.name], **fitted, **digests}
        frozen[arm] = {pattern: (fields, None) for pattern in absences}
        if model is not None:
            owner = MEAN_8, fields, model, normalizer, rows[PRETRAIN]
            frozen[arm] = {
                pattern: l08.absent_readout(*owner, absent, device) if absent
                else l03._freeze_readout(*owner, device) for pattern, absent in absences.items()}
        print(f"{arm} fit={fields['status']}", flush=True)
    if len({found[NO_ABSENCE][0]["initial_encoder_sha256"] for found in frozen.values()}) != 1:
        raise ValueError("encoder arms do not share one initial encoder")
    return frozen


def visibility(ticks, absent):
    """(n, 375, 64) visibility, where absent columns disappear from each one-based tick on."""
    visible = np.ones((len(ticks), TICKS, OBS_DIM), dtype=bool)
    present = np.arange(1, TICKS + 1) < np.asarray(ticks)[:, None]
    visible[..., list(absent)] = present[..., None]
    return visible


def represent(encoders, complete, observed, visible):
    """Chronological (n, 375, d) rows, each routed by its own visibility and nothing later.

    complete holds the complete representations of the paired raw paths. It is read only where
    every column is visible. The other observed rows go to the encoder of their visible columns.
    """
    full = visible.all(axis=2)
    rows = np.full(complete.shape, np.nan, dtype=complete.dtype)
    rows[full] = complete[full]
    if not full.all():
        current = visible[~full]
        if (current != current[0]).any():
            raise ValueError("the rows after the switch do not share one mask")
        absent = tuple(np.flatnonzero(~current[0]).tolist())
        rows[~full] = encoders[absent](observed[~full])
    return rows


def score_streams(encoders, reference, paths, ticks, conditions):
    """({condition: (n, 375) scores}, {condition: (n,) path status}), one stream per path."""
    scores, labels = {}, {}
    for start in range(0, len(paths), r0.PATH_BATCH):
        batch = slice(start, start + r0.PATH_BATCH)
        raw = paths[batch]
        complete = encoders[()](raw.reshape(-1, OBS_DIM)).reshape(*raw.shape[:2], -1)
        for name, condition in conditions.items():
            if condition.absent not in encoders:
                continue
            rows = complete
            if condition.absent:
                visible = visibility(ticks[condition.schedule][batch], condition.absent)
                rows = represent(encoders, complete, np.where(visible, raw, np.nan), visible)
            banks, status = score_paths(reference, rows)
            scores.setdefault(name, []).append(banks[MEAN_BANK])
            labels.setdefault(name, []).append(status)
    return tuple({name: np.concatenate(parts) for name, parts in found.items()}
                 for found in (scores, labels))


def calibrate_rules(scores, strata, alpha):
    """({condition: Threshold}, {rule: monitor without hits}) from CAL scores and their status.

    calibrate_scores accepts only the strata names of R0, so each condition is one CLEAN call.
    """
    cuts = {name: y2.calibrate_scores({CLEAN: scores[name]}, np.arange(len(scores[name])),
                                      role=CAL, alpha=alpha)
            for name, status in strata.items() if status == COMPLETE}
    rules = {}
    for rule, names in ((INHERITED, (COMPLETE_PATH,)), (COMPOSITE, tuple(strata))):
        failed = [strata[name] for name in names if strata[name] != COMPLETE]
        if failed:
            rules[rule] = r0.Monitor(failed[0])
            continue
        boundaries = {name: cuts[name].boundary for name in names}
        boundary = max(boundaries.values())
        binding = tuple(name for name in names if boundaries[name] == boundary)
        rules[rule] = r0.Monitor(COMPLETE, replace(
            cuts[COMPLETE_PATH], boundary=boundary, binding=binding,
            stratum_boundaries=boundaries))
    return cuts, rules


def calibrate_arm(readouts, norm, paths, ticks, conditions, alphas):
    """FrozenArm with its reference from complete NORM rows and thresholds from CAL only."""
    fields, encode = readouts[NO_ABSENCE]
    if encode is None:
        return FrozenArm(fields["status"], fields)
    embedding = encode(norm)
    if not np.isfinite(embedding).all():
        return FrozenArm(r0.NORM_NONFINITE, fields)
    reference = fit_reference(embedding, NORM)
    fields = {**fields, "n_active": int(reference.active.sum())}
    if not reference.active.any():
        return FrozenArm(r0.NORM_CONSTANT, fields)
    encoders = {condition.absent: readouts[condition.pattern][1]
                for condition in conditions.values() if readouts[condition.pattern][1]}
    scores, labels = score_streams(encoders, reference, paths, ticks, conditions)
    strata = {name: r0._cal_status({CLEAN: scores[name].max(axis=1)}) if name in scores
              else readouts[condition.pattern][0]["status"]
              for name, condition in conditions.items()}
    failed = {name: int((status != OK).sum()) for name, status in labels.items()}
    cuts, rules = {}, {}
    for alpha in alphas:
        cuts[alpha], found = calibrate_rules(scores, strata, alpha)
        rules.update({(rule, alpha): monitor for rule, monitor in found.items()})
    return FrozenArm(COMPLETE, fields, encoders, reference, strata, failed, cuts, rules)


def audit_arm(frozen, paths, ticks, conditions, alphas):
    """({(condition, rule, alpha): monitor}, {role: {condition: path status}}) on HOLD and ALT."""
    scores, labels, monitors = {}, {role: {} for role in paths}, {}
    if frozen.status == COMPLETE:
        for role, cohort in paths.items():
            scores[role], labels[role] = score_streams(
                frozen.encoders, frozen.reference, cohort, ticks[role], conditions)
    for name, rule, alpha in product(conditions, RULES, alphas):
        monitor = frozen.rules.get((rule, alpha), r0.Monitor(frozen.status))
        if monitor.threshold is not None:
            if all(name in found for found in scores.values()):
                monitor = replace(monitor, hits={
                    role: first_alarms(found[name], monitor.threshold)
                    for role, found in scores.items()})
            else:
                monitor = r0.Monitor(frozen.strata[name])
        monitors[name, rule, alpha] = monitor
    return monitors, labels


def phase_counts(role, hits, ticks):
    """Alarms of one role before and from the first missing tick of each base."""
    outcome = alarm_outcomes(hits)
    groups = ({"hold_n_alarm": hits > 0} if role == HOLD
              else {f"n_{name}": outcome[name] for name in ("prealarm", "useful")})
    phases = {BEFORE: hits < ticks, FROM: hits >= ticks}
    return {f"{name}_{phase.lower()}": int((chosen & inside).sum())
            for (name, chosen), (phase, inside) in product(groups.items(), phases.items())}


def loss_change(masked, complete):
    """Paired ALT loss of a masked minus the complete condition, with cap and headroom counts."""
    if not (masked.hits and complete.hits):
        return {"status": r0.PAIR_UNUSABLE}
    losses = [r0._base_values(ALT, monitor.hits[ALT])[r0.LOSS] for monitor in (masked, complete)]
    capped, full_capped = (loss == LOSS_CAP for loss in losses)
    fields = {**r0._contrast(r0.LOSS, [{r0.LOSS: loss} for loss in losses]),
              "n_pairs": int(np.isfinite(losses).all(axis=0).sum()),
              "arm_n_both_cap": int((capped & full_capped).sum())}
    if fields["status"] == COMPLETE:
        room = int((~full_capped).sum())
        fields.update(n_headroom=room, headroom=l08.HEADROOM if room else l08.NO_HEADROOM)
    return fields


def base_rows(monitors, role, n, ticks=None, labels=None):
    """One row per audited base with the hits of both rules; ticks is None without a switch."""
    bases = np.arange(n)
    columns = {"base": bases, "replicate": PATH_REPLICATE + bases,
               "switch_tick": [None] * n if ticks is None else ticks,
               "path_status": [None] * n if labels is None else labels}
    for rule in RULES:
        monitor, prefix = monitors[rule], rule.lower()
        columns[f"{prefix}_status"] = np.full(n, monitor.status)
        if not monitor.hits:
            continue
        hits = monitor.hits[role]
        if role == ALT:
            outcome = l08.classify(hits)
            columns[f"{prefix}_loss"] = r0._base_values(ALT, hits)[r0.LOSS]
        else:
            outcome = np.select([hits == INVALID, hits > 0], ["INVALID", ALARM], "NO_ALARM")
        phase = np.full(n, NOT_APPLICABLE)
        if ticks is not None:
            phase = np.where(hits > 0, np.where(hits < ticks, BEFORE, FROM), NOT_APPLICABLE)
        columns.update({f"{prefix}_status": np.where(hits == INVALID, PATH_INVALID, COMPLETE),
                        f"{prefix}_hit": hits, f"{prefix}_outcome": outcome,
                        f"{prefix}_phase": phase})
    inherited, composite = (columns[f"{rule.lower()}_status"] for rule in RULES)
    columns["status"] = np.where(inherited != COMPLETE, inherited, composite)
    return [dict(zip(columns, values)) for values in zip(*columns.values())]


def _locate(arm, name, condition, alpha):
    """Key columns of one arm, condition and alpha."""
    return {"arm": arm, "readout": MEAN_8.name, "condition": name, "pattern": condition.pattern,
            "schedule": condition.schedule, "alpha": alpha,
            "absent_columns": "/".join(map(str, condition.absent)) or NO_ABSENCE}


def _stratum_fields(frozen, name, alpha):
    """Status, cutoff and composite binding of one CAL stratum."""
    row = {"status": frozen.strata.get(name, frozen.status),
           "cal_n_failed": frozen.failed.get(name)}
    cut = frozen.cuts.get(alpha, {}).get(name)
    if cut is not None:
        row.update(rank_level=cut.rank_level, stratum_boundary=cut.boundary)
        composite = frozen.rules[COMPOSITE, alpha].threshold
        row["binding"] = None if composite is None else name in composite.binding
    return row


def _arm_fields(monitor, ticks):
    """Threshold, HOLD risk, ALT outcomes and phase counts of one condition and rule."""
    row = {"status": monitor.status}
    if monitor.threshold is not None:
        threshold = monitor.threshold
        row.update(rank_level=threshold.rank_level, boundary=threshold.boundary,
                   calibration_strata="|".join(threshold.stratum_boundaries),
                   binding_strata="|".join(threshold.binding))
    if monitor.hits:
        row.update(l08._side_fields(monitor))
        for role, clock in ticks.items():
            row.update(phase_counts(role, monitor.hits[role], clock))
    return row


def table_rows(readouts, frozen, screens, ticks, conditions, screen):
    """FIT rows, the rows of every arm, alpha and condition, then the INTERACTION rows."""
    absences = {condition.pattern: condition.absent for condition in conditions.values()}
    for arm, (pattern, absent) in product(ARMS, absences.items()):
        yield {"record": l03.FIT, "arm": arm, "readout": MEAN_8.name, "pattern": pattern,
               "absent_columns": "/".join(map(str, absent)) or NO_ABSENCE, "role": PRETRAIN,
               **readouts[arm][pattern][0]}
    sizes = {HOLD: screen.n_hold, ALT: screen.n_alt}
    for arm, alpha, (name, condition) in product(ARMS, screen.alphas, conditions.items()):
        (monitors, labels), located = screens[arm], _locate(arm, name, condition, alpha)
        clocks = {role: ticks[role][condition.schedule] for role in AUDITED if condition.absent}
        failed = {f"{role.lower()}_n_failed": int((labels[role][name] != OK).sum())
                  for role in AUDITED if name in labels[role]}
        yield {"record": CAL_STRATUM, "role": CAL, **located,
               **_stratum_fields(frozen[arm], name, alpha)}
        pair = {rule: monitors[name, rule, alpha] for rule in RULES}
        for rule, monitor in pair.items():
            owner = {**located, "rule": rule, "role": ALT}
            yield {"record": r0.ARM, **owner, **failed,
                   **{key: frozen[arm].fields.get(key) for key in LINEAGE},
                   **_arm_fields(monitor, clocks)}
            if condition.absent:
                yield {"record": LOSS_CHANGE, **owner,
                       **loss_change(monitor, monitors[COMPLETE_PATH, rule, alpha])}
        for role, n in sizes.items():
            yield from ({"record": BASE, "role": role, **located, **row} for row in base_rows(
                pair, role, n, clocks.get(role), labels[role].get(name)))
    masked = [(name, condition) for name, condition in conditions.items() if condition.absent]
    for reference, alpha, (name, condition), rule in product(
            l08.COMPARATORS, screen.alphas, masked, RULES):
        owners = product((JEPA, reference), (name, COMPLETE_PATH))
        sides = {side: screens[arm][0][key, rule, alpha]
                 for side, (arm, key) in zip(l08.SIDES, owners)}
        fields, _ = l08.compare(sides, screen.n_alt)
        yield {"record": l08.INTERACTION, **_locate(JEPA, name, condition, alpha),
               "reference_arm": reference, "rule": rule, "role": ALT, **fields}


def run_cell(cell, *, device, smoke=False):
    """Fit, calibrate, then audit one cell of the pilot or smoke world; returns table and setup."""
    if cell not in PROTOCOL.cells:
        raise ValueError(f"unknown cell {cell!r}, expected one of {PROTOCOL.cells}")
    screen = l03.screen_for(None if smoke else PROTOCOL.pilot)
    device, profile, init_id = resolve_device(device), screen.profile, PROTOCOL.pilot.init_id
    conditions = make_conditions(profile.world_id)
    sizes = {CAL: screen.n_cal, HOLD: screen.n_hold, ALT: screen.n_alt}
    ticks = {role: switch_ticks(profile.world_id, role, n) for role, n in sizes.items()}
    readouts = freeze_encoders(cell, profile, init_id, conditions, device=device)
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cal = draw_paths(world, CAL, screen.n_cal)
    frozen = {arm: calibrate_arm(readouts[arm], norm, cal, ticks[CAL], conditions, screen.alphas)
              for arm in ARMS}
    paths = {role: draw_paths(world, role, sizes[role]) for role in AUDITED}
    screens = {}
    for arm in ARMS:
        screens[arm] = audit_arm(frozen[arm], paths, ticks, conditions, screen.alphas)
        print(f"{arm} status={frozen[arm].status}", flush=True)
    rows = list(table_rows(readouts, frozen, screens, ticks, conditions, screen))
    setup = {**asdict(screen), "seed": e0.SEED, "init_id": init_id, "design": DESIGN,
             "conditions": {name: asdict(condition) for name, condition in conditions.items()},
             "readout": MEAN_8.name, "arms": ARMS, "comparators": l08.COMPARATORS,
             "rules": RULES, "norm_replicate": NORM_REPLICATE,
             "path_replicate_start": PATH_REPLICATE, "clock_domain": _CLOCK_KEY,
             "fixed_tick": FIRST_MISSING, "hidden_ticks": (HIDDEN_FIRST, HIDDEN_LAST),
             "target_kind": MEAN_DRIFT, "kl_alt_null": KL, "stratum": CLEAN, "bank": MEAN_BANK,
             "widths": WIDTHS, "first_tick": FIRST_TICK, "ticks": TICKS, "loss_cap": LOSS_CAP,
             "deff": r0.DEFF, "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
             "checkpoint_rule": PROTOCOL.checkpoint_rule}
    recipe = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    digests = {f"{role.lower()}_sha256": array_sha256(x)
               for role, x in {NORM: norm, CAL: cal, **paths}.items()}
    clocks = {f"{role.lower()}_clock_sha256": e0._sha256(json.dumps(
        clock[HIDDEN].tolist()).encode()) for role, clock in ticks.items()}
    identity = {"source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "design": DESIGN,
                "scope": l03.SMOKE_ONLY if smoke else l03.PILOT_MECHANISTIC,
                "profile": profile.name, "cell": cell, "seed": e0.SEED,
                "world_id": profile.world_id, "init_id": init_id, "device": str(device),
                "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
                "recipe_sha256": e0._sha256(recipe.encode()),
                "pretrain_sha256": rows[0]["pretrain_sha256"],
                "pre_dev_sha256": rows[0]["pre_dev_sha256"], **digests, **clocks,
                "norm_replicate": NORM_REPLICATE, "path_replicate_start": PATH_REPLICATE,
                "n_norm": screen.n_norm, "n_cal": screen.n_cal, "n_hold": screen.n_hold,
                "n_alt": screen.n_alt, "target_kind": MEAN_DRIFT, "kl_alt_null": KL,
                "stratum": CLEAN, "bank": MEAN_BANK}
    table = pd.DataFrame([{**identity, **row} for row in rows], columns=list(COLUMNS))
    return table, setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L09 unexpected mask switch of one cell")
    parser.add_argument("--cell", choices=PROTOCOL.cells, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(args.cell, device=args.device, smoke=args.smoke)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
