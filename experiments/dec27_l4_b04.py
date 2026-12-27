"""B04 temporal accumulation ladder of the ACCESS conditional score on one linear world.

CLI: python -m experiments.dec27_l4_b04 --output CSV [--smoke]
Exit status is 0 for a published table with a valid twin gate and 1 for a published table whose
gate failed. Any other error publishes nothing, and nothing is overwritten. It runs on the CPU
and reads no checkpoint. An arm can fail under exit status 0, so read the status column.

Question: how much of the weak scalar detection in L4-ACCESS is due to the two-window scan. The
world, the concept at design KL 0.02, the label roles and the X/Y twins are those of L4-ACCESS.

Arms: four statistics, each with the true p0 and with one logistic head fitted on raw X.
    LOCAL_SCORE_TWO_WINDOW  MEAN_BANK scan of s = h (Y - p0), scaled on NORM, the baseline
    FIXED_START_LR          sum from tick 65 of the log LR of the logit shift a = lam h
    PAGE_LR                 zero-floor Page statistic of the same increments from tick 65
    MGF_TILT_BANK           maximum of one Page statistic per theta, with a = theta h
The increment is a Y - log(1 - p0 + p0 exp(a)), the log LR of a Bernoulli logit shift a.

Access: a score reads X and Y up to its own tick. The true h is privileged in all eight arms, and
so is lam in the two LR arms, so none is deployable or a gain of a representation. No score reads
p1. The normalizer is exact for the true p0 only; with the fitted p0 every increment is an
empirical working score. No arm claims an optional stopping guarantee.

Order: head, NORM, CAL cutoffs, seal, HOLD, ALT. Each role has its own replicates in the key
domain BRIDGE_V1_B04, and all arms share every base. Each arm and alpha has one strict rank
cutoff of its complete CAL path maximum, so the bank has one joint cutoff.

Gate: ALT twins need bitwise equal X, and equal labels and scores before ONSET. One failure
withholds every ALT measurement. The null twin is never a HOLD path.

Reading: CONTRAST rows are an accumulated statistic minus the two-window one at the same p0 and
alpha, paired by base, beside both attained HOLD risks. A negative LOSS delta favors
accumulation. Equal alpha does not make the risks equal. Everything is conditional on one world,
the head, NORM and CAL. --smoke uses separate counters in the same world and is SMOKE_ONLY.
"""
import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_conditional_run import WITHHELD, _labels
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HEAD_DEV, HEAD_TRAIN, HOLD, NORM, TICKS, make_world)
from experiments.masked_night_heads import CANDIDATES, DEV_ROWS, LOGISTIC
from experiments.masked_night_monitor import FIRST_TICK, OK, Threshold, first_alarms
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift.monitors.cusum import cusum_trajectory_vec

PROTOCOL, KEY_DOMAIN, DESIGN = "BRIDGE_V1", "BRIDGE_V1_B04", "TEMPORAL_ACCUMULATION_LADDER"
ALPHAS, THETAS, FINALS = (0.05, 0.025), (-1.0, -0.5, 0.5, 1.0), (HOLD, ALT)
STATISTICS = "LOCAL_SCORE_TWO_WINDOW", "FIXED_START_LR", "PAGE_LR", "MGF_TILT_BANK"
TWO_WINDOW, FIXED, PAGE, BANK = STATISTICS
LAM_SHIFT, THETA_SHIFT = "PRIVILEGED_LAM_TIMES_H", "FIXED_THETA_TIMES_H"
SHIFTS = {TWO_WINDOW: access.NOT_USED, FIXED: LAM_SHIFT, PAGE: LAM_SHIFT, BANK: THETA_SHIFT}
EXACT, WORKING, NOT_CLAIMED = "EXACT_FOR_TRUE_P0", "EMPIRICAL_WORKING_SCORE", "NOT_CLAIMED"
CONTRAST, CALIBRATION = "ACCUMULATED_MINUS_TWO_WINDOW", "KNOWN_SINGLE_NULL_STRATUM"
P0 = {"TRUE_P0": access.TRUE, "FITTED_P0": access.FITTED}
FINAL = risk.Plan(
    l03.PILOT_MECHANISTIC, access.FINAL.world_id,
    {**access.HEAD_ROWS, NORM: 4096, CAL: 512, HOLD: 1024, ALT: 128},
    {HEAD_TRAIN: 3350000, HEAD_DEV: 3350000, NORM: 3351000, CAL: 3360000, HOLD: 3370000,
     ALT: 3380000})
SMOKE = risk.Plan(
    l03.SMOKE_ONLY, access.FINAL.world_id,
    {**access.HEAD_ROWS, NORM: 512, CAL: 64, HOLD: 32, ALT: 16},
    {HEAD_TRAIN: 3390000, HEAD_DEV: 3390000, NORM: 3391000, CAL: 3392000, HOLD: 3393000,
     ALT: 3394000})
SIDE = ("score_arm", "statistic", "rank_level", "cutoff_rank", "boundary", *y2.HOLD_FIELDS)
COLUMNS = (
    "source", "protocol", "key_domain", "scope", "inference_scope", "design", "cell", "seed",
    "init_id", "data_world_id", "device", "setup_sha256", "seal_sha256", "kl_target", "kl_fit",
    "kl_audit", "kl_audit_se", "lam", "direction_sha256", *l12.HORIZON, "label_timing",
    "label_delay_ticks", "calibration", "risk_equivalence", "optional_stopping",
    "head_replicate", "head_train_sha256", "head_dev_sha256", "n_norm", "norm_replicate",
    "norm_x_sha256", "norm_y_sha256", *access.GATE, "record", "contrast", "score_arm",
    "statistic", "alpha", "privileged", "p0_access", "p0_source", "direction_access",
    "shift_access", "normalizer", "theta_grid", "used_head_train_labels",
    "used_head_dev_labels", "used_norm_labels", "head_sha256", "norm_p0_sha256",
    "score_reference_sha256", "rank_level", "cutoff_rank", "boundary", *y2.HOLD_FIELDS,
    *(f"reference_{name}" for name in SIDE), "role", "label_source", "n_base",
    "first_replicate", "x_sha256", "y_sha256", "null_x_sha256", "null_y_sha256", "metric",
    "status", "n_failed", "n_invalid", "n_alarm", "n_prealarm", "n_useful", "n_late",
    "n_no_alarm", "useful_recall", "prealarm_rate", "mean_loss", "mean_delay", "n_pairs",
    "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval",
    "head", "budget", "input_dim", "active_dim", "n_candidates", "n_incomplete",
    "train_positive", "dev_positive", "head_labels_sha256", "selected_kind", "selected_l2",
    "selected_iterations", "selected_width", "selected_learning_rate", "train_log_loss",
    "train_brier", "train_n_rows", "train_n_clipped", "dev_log_loss", "dev_brier",
    "dev_n_rows", "dev_n_clipped")


class Arm(NamedTuple):
    """One complete sequential statistic and the access to its p0."""
    p0: str
    statistic: str


ARMS = {f"{name}_{statistic}": Arm(p0, statistic)
        for (name, p0), statistic in product(P0.items(), STATISTICS)}
CELLS = tuple(product(ARMS, ALPHAS))


class Sealed(NamedTuple):
    """Everything fixed before HOLD and ALT are drawn, with its digest.

    kernels has the usable arms, with a NORM reference for the two-window ones and None for the
    others. monitors and cuts have the cutoff without hits and its table fields by (arm, alpha).
    """
    kernels: dict
    monitors: dict
    cuts: dict
    fields: dict
    norm: dict
    cal: dict
    failed: dict
    sha256: str


def tilt_increments(labels, p0, shift):
    """Log LR of the Bernoulli law with logit shift a over p0: a Y - log(1 - p0 + p0 exp(a)).

    Each label has its own log form, so the result stays finite for every finite a.
    """
    y, p, a = _labels(labels), np.asarray(p0), np.asarray(shift)
    if p.shape != y.shape or p.dtype.kind != "f" or not ((p > 0.0) & (p < 1.0)).all():
        raise ValueError("p0 must be floats in (0, 1), one per label")
    if a.shape != y.shape or a.dtype.kind != "f" or not np.isfinite(a).all():
        raise ValueError("logit shifts must be finite floats, one per label")
    p, a = p.astype(np.float64), a.astype(np.float64)
    zero, one = np.log1p(-p), np.log(p)
    return -np.where(y == 1, np.logaddexp(zero - a, one), np.logaddexp(zero, one + a))


def _clocked(increments, accumulate):
    """Scores of accumulate from FIRST_TICK on, with no earlier increment, and -inf before it."""
    if increments.ndim != 2 or increments.shape[1] != TICKS:
        raise ValueError(f"paths must cover exactly {TICKS} ticks, got {increments.shape}")
    scores = np.full(increments.shape, -np.inf)
    scores[:, FIRST_TICK - 1:] = accumulate(increments[:, FIRST_TICK - 1:])
    return scores


def fixed_scores(increments):
    """Cumulative sum of (m, 375) increments from FIRST_TICK on."""
    return _clocked(increments, partial(np.cumsum, axis=1))


def page_scores(increments):
    """Zero-floor Page statistic of (m, 375) increments from FIRST_TICK on."""
    return _clocked(increments, lambda part: cusum_trajectory_vec(part, 0.0))


def bank_scores(labels, p0, h):
    """Joint maximum over THETAS of separate Page statistics with logit shift theta h."""
    return np.maximum.reduce([page_scores(tilt_increments(labels, p0, theta * h))
                              for theta in THETAS])


def _local(arm):
    """The L4-ACCESS scalar local score arm with this p0."""
    return access.Arm(access.LOCAL_SCORE, None, arm.p0)


def score(arm, kernel, lam, observed, y):
    """Causal scores (m, 375), -inf before FIRST_TICK, and (m,) status of one arm."""
    if arm.statistic == TWO_WINDOW:
        return access.score_arm(_local(arm), kernel, observed, y)
    p0, h = observed.p0[arm.p0].values, observed.h
    if arm.statistic == BANK:
        scores = bank_scores(y, p0, h)
    else:
        accumulate = fixed_scores if arm.statistic == FIXED else page_scores
        scores = accumulate(tilt_increments(y, p0, lam * h))
    return scores, np.full(len(scores), OK)


def scan(sources, kernels, readers, plan, role):
    """Stream one role, keeping only what readers {arm: {label: scores -> (m,)}} return.

    Returns {(arm, label): (n,) values}, the cohort fields, the failed path counts by arm and,
    for ALT only, the (3, n) twin failures of X, labels and scores before ONSET.
    """
    first, n, started = plan.first[role], plan.n[role], time.perf_counter()
    parts, failed, digests, moved = {}, dict.fromkeys(readers, 0), {}, []
    for rows, twin in access.batches(sources.concept, plan, role):
        arrays = dict(zip(("x", "y", "null_x", "null_y"), (*rows, *(twin or ()))))
        for name, array in arrays.items():
            digests.setdefault(name, access._digest(array, n)).update(array.tobytes())
        (x, y), early = rows, np.zeros(len(rows[0]), dtype=bool)
        observed = access.observe(sources, x)
        for name, reads in readers.items():
            follow = partial(score, ARMS[name], kernels[name], sources.concept.lam, observed)
            scores, status = follow(y)
            failed[name] += int((status != OK).sum())
            for label, read in reads.items():
                parts.setdefault((name, label), []).append(read(scores))
            if twin:
                early |= access._prefix_moved(follow(twin[1])[0], scores)
        if twin:
            moved.append(np.stack([*access._twin_moved(twin, rows), early]))
    fields = {"role": role, "n_base": n, "first_replicate": first,
              "label_source": access.ALT_LABELS if role == ALT else access.NULL_LABELS,
              **{f"{name}_sha256": digest.hexdigest() for name, digest in digests.items()}}
    print(f"{role} paths={n} seconds={time.perf_counter() - started:.1f}", flush=True)
    found = {key: np.concatenate(part) for key, part in parts.items()}
    return found, fields, failed, np.concatenate(moved, axis=1) if moved else None


def cut(maxima, alpha):
    """(monitor without hits, table fields) of the strict rank cutoff of complete CAL maxima."""
    status = r0._cal_status({CLEAN: maxima})
    if status != COMPLETE:
        return r0.Monitor(status), {}
    boundary, level = rank_boundary(maxima, alpha)
    threshold = Threshold(
        boundary, alpha, level, (CLEAN,), {CLEAN: boundary}, len(maxima), TICKS)
    return r0.Monitor(COMPLETE, threshold), {
        "rank_level": level, "cutoff_rank": int((maxima <= boundary).sum()),
        "boundary": boundary}


def seal(sources, plan, lineage):
    """Sealed NORM references and CAL cutoffs of every arm; lineage only enters the digest."""
    x, y = y0.sample_labeled(
        sources.concept, NORM, plan.n[NORM], replicate=plan.first[NORM])
    observed, states, fields = access.observe(sources, x), {}, {}
    for name, arm in ARMS.items():
        p0 = observed.p0.get(arm.p0)
        states[name] = (COMPLETE if p0 else sources.head.status), None
        fields[name] = {"norm_p0_sha256": p0 and array_sha256(p0.values)}
        if arm.statistic == TWO_WINDOW:
            states[name] = access.fit_score(_local(arm), observed, y, sources.head.status)
            reference = states[name][1] and states[name][1].score
            fields[name]["score_reference_sha256"] = risk._reference_sha256(reference)
    kernels = {name: kernel for name, (status, kernel) in states.items() if status == COMPLETE}
    readers = {name: {CAL: risk._path_maxima} for name in kernels}
    maxima, cal, failed, _ = scan(sources, kernels, readers, plan, CAL)
    found = {(name, alpha): cut(maxima[name, CAL], alpha) if name in kernels
             else (r0.Monitor(states[name][0]), {}) for name, alpha in CELLS}
    monitors, cuts = ({cell: part[i] for cell, part in found.items()} for i in (0, 1))
    norm = {"n_norm": plan.n[NORM], "norm_replicate": plan.first[NORM],
            "norm_x_sha256": array_sha256(x), "norm_y_sha256": array_sha256(y)}
    digest = risk._json_sha256({
        "arms": ARMS, "alphas": ALPHAS, "thetas": THETAS, "plan": asdict(plan),
        "lineage": lineage, "norm": norm, "cal": cal, "fields": fields,
        "cuts": [[*cell, monitors[cell].status, cuts[cell]] for cell in CELLS]})
    print(f"sealed cutoffs={len(monitors)} seal_sha256={digest}", flush=True)
    return Sealed(kernels, monitors, cuts, fields, norm, cal, failed, digest)


def audit(sources, sealed, plan):
    """Monitors with hits, cohort fields and failed counts by role, and the twin gate fields."""
    readers, hits, sets, failed = {}, {}, {}, {}
    for (name, alpha), monitor in sealed.monitors.items():
        if monitor.threshold is not None:
            read = partial(first_alarms, threshold=monitor.threshold)
            readers.setdefault(name, {})[alpha] = read
    for role in FINALS:
        hits[role], sets[role], failed[role], moved = scan(
            sources, sealed.kernels, readers, plan, role)
    monitors = {cell: replace(monitor, hits={role: hits[role][cell] for role in FINALS}
                              if monitor.threshold is not None else {})
                for cell, monitor in sealed.monitors.items()}
    bases = plan.first[ALT] + np.flatnonzero(moved.any(axis=0))
    status = WITHHELD if len(bases) else y2.GATE_VALID
    return monitors, sets, failed, dict(zip(access.GATE, (
        status, *moved.sum(axis=1).tolist(), " ".join(map(str, bases)) or None)))


def describe(cell, sealed, head, plan):
    """Access, label use, references and cutoff of one arm at one alpha."""
    (name, alpha), arm = cell, ARMS[cell[0]]
    fitted, window = arm.p0 == access.FITTED, arm.statistic == TWO_WINDOW
    return {
        "score_arm": name, "statistic": arm.statistic, "alpha": alpha, "privileged": True,
        "p0_access": arm.p0, "p0_source": access.SOURCES[arm.p0],
        "direction_access": access.TRUE_DIRECTION, "shift_access": SHIFTS[arm.statistic],
        "normalizer": access.NOT_USED if window else WORKING if fitted else EXACT,
        "theta_grid": " ".join(map(str, THETAS)) if arm.statistic == BANK else None,
        "used_head_train_labels": access.BUDGET if fitted else 0,
        "used_head_dev_labels": DEV_ROWS if fitted else 0,
        "used_norm_labels": plan.n[NORM] if window else 0,
        "head_sha256": y2._head_sha256(head) if fitted else None,
        **sealed.fields[name], **sealed.cuts[cell]}


def outcome_rows(described, monitors, sets, failed, gate):
    """HOLD and ALT row of every cell, withheld after a failed gate or a path without outcome."""
    for cell, role in product(CELLS, FINALS):
        monitor = monitors[cell]
        row = {"record": r0.ARM, **described[cell], **sets[role], **access._risk(monitor),
               "status": monitor.status, "n_failed": failed[role].get(cell[0])}
        if monitor.hits and role == ALT and gate["gate"] != y2.GATE_VALID:
            row["status"] = WITHHELD
        elif monitor.hits:
            row.update(r0._outcome_fields(role, monitor.hits[role]))
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(described, monitors, sets, gate):
    """Paired ALT loss of each accumulated statistic minus the two-window one, with both risks."""
    for name, statistic, alpha in product(P0, STATISTICS[1:], ALPHAS):
        pair = [(f"{name}_{kind}", alpha) for kind in (statistic, TWO_WINDOW)]
        left, right = ({**described[cell], **access._risk(monitors[cell])} for cell in pair)
        row = {"record": r0.CONTRAST, "contrast": CONTRAST, **left, **sets[ALT],
               **{f"reference_{field}": right.get(field) for field in SIDE},
               "metric": r0.LOSS, "status": r0.PAIR_UNUSABLE}
        if all(monitors[cell].hits for cell in pair):
            values = [r0._base_values(ALT, monitors[cell].hits[ALT]) for cell in pair]
            valid = gate["gate"] == y2.GATE_VALID
            row.update(r0._contrast(r0.LOSS, values) if valid else {"status": WITHHELD})
        yield row


def setup_payload(plan):
    """Every fixed choice of one run, as JSON types."""
    return {
        "key_domain": KEY_DOMAIN, "design": DESIGN, "seed": e0.SEED, "plan": asdict(plan),
        "arms": ARMS, "alphas": ALPHAS, "thetas": THETAS, "shifts": SHIFTS,
        "p0_sources": access.SOURCES, "head": LOGISTIC, "budget": access.BUDGET,
        "candidates": [asdict(recipe) for recipe in CANDIDATES[LOGISTIC]],
        "windows": r0.WIDTHS, **l12.HORIZON, "kl_target": access.KL_TARGET,
        "concept_columns": y0.COLUMNS, "g0_scale": y0.G0_SCALE, "design_rows": y0.DESIGN_ROWS,
        "label_delay_ticks": y2.LABEL_DELAY, "path_batch": r0.PATH_BATCH, "deff": r0.DEFF}


def make_sources(plan):
    """(Sources, head split fields) of the L4-ACCESS concept and RAW64 head on raw X.

    The head standardizes its own columns, so raw X needs no frozen PRETRAIN scaling.
    """
    concept = y0.make_concept(make_world(e0.SEED, plan.world_id), access.KL_TARGET)
    encoders = {access.RAW64: np.asarray}
    head, fields = access.fit_shared_head(encoders, concept, plan)
    return access.Sources(encoders, concept, head), fields


def run(plan):
    """Seal and audit every arm of one plan; returns the table and the setup payload."""
    (sources, head_fields), setup = make_sources(plan), setup_payload(plan)
    concept, head = sources.concept, sources.head
    direction = risk._json_sha256([y0.COLUMNS, concept.center, concept.scale, concept.lam])
    sealed = seal(sources, plan, {
        "setup": setup, "direction_sha256": direction, **head_fields,
        "head_sha256": y2._head_sha256(head)})
    monitors, sets, failed, gate = audit(sources, sealed, plan)
    described = {cell: describe(cell, sealed, head, plan) for cell in CELLS}
    shared = {
        **l12.HORIZON, **head_fields, **sealed.norm, **gate, "source": l03.SOURCE,
        "protocol": PROTOCOL, "key_domain": KEY_DOMAIN, "scope": plan.scope,
        "inference_scope": access.SCOPE, "design": DESIGN, "cell": concept.world.kind,
        "seed": e0.SEED, "init_id": access.PRIMARY.init_id, "data_world_id": plan.world_id,
        "device": "cpu", "setup_sha256": risk._json_sha256(setup),
        "seal_sha256": sealed.sha256, "kl_target": concept.kl_target, "kl_fit": concept.fit_kl,
        "kl_audit": concept.audit_kl, "kl_audit_se": concept.audit_se, "lam": concept.lam,
        "direction_sha256": direction, "label_timing": access.CONTEMPORANEOUS,
        "label_delay_ticks": y2.LABEL_DELAY, "calibration": CALIBRATION,
        "risk_equivalence": risk.NOT_ESTABLISHED, "optional_stopping": NOT_CLAIMED}
    rows = [
        access.head_row(head, {"first_replicate": plan.first[HEAD_TRAIN]}),
        *({"record": access.CUT, **described[cell], **sealed.cal,
           "status": sealed.monitors[cell].status, "n_failed": sealed.failed.get(cell[0])}
          for cell in CELLS),
        *outcome_rows(described, monitors, sets, failed, gate),
        *contrast_rows(described, monitors, sets, gate)]
    l12._match("undeclared columns", sorted(set(shared).union(*rows) - set(COLUMNS)), [])
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B04 ACCESS temporal accumulation ladder")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="small run on the same world at separate counters")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    started = time.perf_counter()
    table, setup = run(SMOKE if args.smoke else FINAL)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    gate = table.iloc[0]
    if gate["gate"] != y2.GATE_VALID:
        print(f"twin gate failed at bases {gate['gate_failed_bases']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
