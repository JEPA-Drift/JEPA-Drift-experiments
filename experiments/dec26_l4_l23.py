"""L23 fixed label-availability stress of the L4-ACCESS residual scores on one linear world.

CLI: python -m experiments.dec26_l4_l23 --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV [--smoke]
Exit status is 0 for a published table with a valid twin gate and 1 for a published table whose
gate failed. Any other error publishes nothing. A cell can fail under exit status 0, so read the
status column. No encoder or readout is fitted, and nothing is selected by score or overwritten.

Question: what a fixed label delay costs when P(Y | X) changes at fixed P(X). The concept is the
L06 one at design KL 0.02. L12 verifies the L05 table, the L13 manifest and both frozen views.

Arms: JEPA8_FITTED_P0 and RAW64_FITTED_P0 are the L4-ACCESS VECTOR residuals [1, B(Z)] (Y - p),
with one L06 logistic head on RAW64 behind p. Their outcomes are conditional on that head.
LIKELIHOOD_CUSUM is the L06 oracle. It reads the true p0 and p1, so it is privileged and serves
only as a positive diagnostic. Head and NORM references are fitted once, without delay.

Clocks: X of event tick e is seen at e, and its label is released at wall tick w = e + delay.
The score increment of e uses the X row of e and enters at w. Up to w a score reads labels of
events 1 to w - delay only, so a path gives 375 - delay labels. Scores are computed on that event
prefix and moved to the wall clock, -inf before the first eligible wall tick 65 + delay. Events
whose label is still out at tick 375 are never scored, and no label is imputed.

Cutoffs: every arm and delay has its own strict rank cutoff of complete wall-clock CAL maxima.
All are sealed before HOLD and ALT are drawn. Arms and delays share every base.

Outcomes: the latest label behind a first alarm at w is that of e = w - delay. It is useful if
e >= 126 and w <= 250, and then costs w - 125. An alarm with e < 126 is a prealarm even if it
arrives after onset, and n_prealarm_after_onset counts those with w >= 126. Prealarms, late
alarms and misses cost 125. At delay 0 this is the R0 accounting. n_event_window counts first
alarms with e in 126 to 250 whatever their w. It is descriptive and earns no credit.

Exposure: labels_*, changed_labels_* and scores_* count, per path without stopping at an alarm,
the released labels, the released post-onset labels and the eligible score ticks up to wall tick
375 (horizon) or 250 (deadline).

Gate: ALT twins must have bitwise equal X, equal labels before event 126 and equal scores before
wall tick 126 + delay, in every scored cell. One failure withholds every ALT measurement.

Reading: CONTRAST rows are one delay minus delay 0 of one arm, paired by independent base with
deff 1, beside both attained HOLD risks. They compare separately calibrated finite-horizon
procedures and not one procedure plus a constant. Intervals condition on one world, the fits,
NORM and CAL.

Smoke: --smoke scores the same frozen states on small cohorts of the reserved smoke world at
separate counters. Its rows are labeled SMOKE_ONLY.
"""
import argparse
import json
import resource
import sys
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import (
    WITHHELD, NullProbabilities, oracle_increments, score_rows)
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HEAD_DEV, HEAD_TRAIN, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, TICKS,
    make_world)
from experiments.masked_night_heads import CANDIDATES, DEV_ROWS, LOGISTIC
from experiments.masked_night_monitor import (
    FIRST_TICK, MEAN_BANK, OK, USEFUL_FIRST, USEFUL_LAST, alarm_outcomes, first_alarms,
    score_paths)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device
from jepadrift.monitors.cusum import cusum_trajectory_vec

PRIMARY, KL_TARGET, BUDGET, ALPHA = access.PRIMARY, access.KL_TARGET, access.BUDGET, access.ALPHA
DELAYS, FINALS = (0, 5, 20), (HOLD, ALT)
JEPA_RESIDUAL, RAW_RESIDUAL = "JEPA8_FITTED_P0", "RAW64_FITTED_P0"
LIKELIHOOD, TRUE_PAIR = "LIKELIHOOD_CUSUM", "PRIVILEGED_TRUE_P0_P1"
ARMS = {
    **{name: access.ARMS[name] for name in (JEPA_RESIDUAL, RAW_RESIDUAL)},
    LIKELIHOOD: access.Arm(y2.ORACLE, None, TRUE_PAIR)}
CELLS = tuple(product(ARMS, DELAYS))
SOURCES = {access.FITTED: access.SOURCES[access.FITTED], TRUE_PAIR: "GENERATOR_P0_P1"}
ZERO_FLOOR_CUSUM, CUT, DESIGN = "ZERO_FLOOR_CUSUM", access.CUT, "FIXED_LABEL_AVAILABILITY"
ON_HEAD, POSITIVE = "CONDITIONAL_ON_FITTED_HEAD", "PRIVILEGED_POSITIVE_DIAGNOSTIC"
RELEASED, SEPARATE = "RELEASED_AT_EVENT_PLUS_DELAY", "SEPARATELY_CALIBRATED_PROCEDURES"
FINAL = risk.Plan(
    l03.PILOT_MECHANISTIC, PRIMARY.screen.profile.world_id,
    {**access.HEAD_ROWS, NORM: 4096, CAL: 2048, HOLD: 4096, ALT: 256},
    {HEAD_TRAIN: 250000, HEAD_DEV: 250000, NORM: 250001, CAL: 255000, HOLD: 260000,
     ALT: 270000})
SMOKE = risk.Plan(
    l03.SMOKE_ONLY, r0.SMOKE.profile.world_id,
    {**access.HEAD_ROWS, NORM: 4096, CAL: 64, HOLD: 64, ALT: 32},
    {HEAD_TRAIN: 1250000, HEAD_DEV: 1250000, NORM: 1250001, CAL: 1255000, HOLD: 1260000,
     ALT: 1270000})
SIDE = ("label_delay_ticks", "first_eligible_wall_tick", "rank_level", "boundary", *l12.RISK)


def clock(delay):
    """Score eligibility and per-path exposure of one fixed label delay."""
    horizon, deadline = TICKS - delay, USEFUL_LAST - delay
    return {
        "label_delay_ticks": delay, "first_eligible_event_tick": FIRST_TICK,
        "first_eligible_wall_tick": FIRST_TICK + delay,
        "first_useful_wall_tick": USEFUL_FIRST + delay,
        "labels_by_horizon": horizon, "labels_by_deadline": deadline,
        "changed_labels_by_horizon": horizon - ONSET,
        "changed_labels_by_deadline": deadline - ONSET,
        "scores_by_horizon": horizon - FIRST_TICK + 1,
        "scores_by_deadline": deadline - FIRST_TICK + 1}


COLUMNS = (
    "source", "protocol", "scope", "inference_scope", "design", "profile", "cell", "seed",
    "world_id", "init_id", "device", "setup_sha256", "seal_sha256", "recipe_sha256",
    "source_csv_sha256", "manifest_sha256", "n_pretrain", "pretrain_sha256", "n_pre_dev",
    "pre_dev_sha256", "data_world_id", "kl_target", "kl_fit", "kl_audit", "kl_audit_se", "lam",
    "direction_sha256", "alpha", *l12.HORIZON, "label_timing", "head_replicate",
    "head_train_sha256", "head_dev_sha256", "n_norm", "norm_replicate", "norm_x_sha256",
    "norm_y_sha256", *access.GATE, "record", "contrast", "comparison", "score_arm", "form",
    "statistic", "privileged", "evidence", "p0_access", "p0_source", "arm", "readout", "width",
    "rank", "dim_matched", "control", "encoder_fit_role", "readout_fit_role", "state_sha256",
    "normalizer_sha256", "readout_sha256", "fitted_pretrain_sha256", "initial_encoder_sha256",
    "checkpoint_epoch", "updates", "budget_updates", "head_sha256", "used_head_train_labels",
    "used_head_dev_labels", "used_norm_labels", "norm_p0_sha256", "feature_reference_sha256",
    "score_reference_sha256", "n_active_features", "n_active_scores", *clock(0), "rank_level",
    "boundary", *l12.RISK, *(f"reference_{name}" for name in SIDE), "role", "label_source",
    "n_base", "first_replicate", "x_sha256", "y_sha256", "null_x_sha256", "null_y_sha256",
    "metric", "status", "n_failed", "n_invalid", "n_alarm", "n_prealarm",
    "n_prealarm_after_onset", "n_useful", "n_late", "n_no_alarm", "n_event_window",
    "useful_recall", "prealarm_rate", "mean_loss", "mean_delay", "mean_event_delay", "n_pairs",
    "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval",
    "head", "budget", "input_dim", "active_dim", "n_candidates", "n_incomplete",
    "train_positive", "dev_positive", "head_labels_sha256", "selected_kind", "selected_l2",
    "selected_iterations", "selected_width", "selected_learning_rate", "train_log_loss",
    "train_brier", "train_n_rows", "train_n_clipped", "dev_log_loss", "dev_brier",
    "dev_n_rows", "dev_n_clipped")


class Inputs(NamedTuple):
    """What X gives on one block of event rows: the L4-ACCESS inputs and the true (p0, p1)."""
    observed: access.Observed
    truth: tuple


class Sealed(NamedTuple):
    """Everything fixed before HOLD and ALT are drawn, with its digest.

    kernels has the NORM references of every usable arm, None for the likelihood arm. fields has
    their identity by arm. monitors has one cutoff without hits per (arm, delay). norm, cal and
    failed describe the NORM and CAL draws.
    """
    kernels: dict
    fields: dict
    monitors: dict
    norm: dict
    cal: dict
    failed: dict
    sha256: str


def observe(sources, x):
    """Inputs of raw paths (m, 375, 64)."""
    truth = y0.oracle_probabilities(sources.concept, x.reshape(-1, OBS_DIM))
    return Inputs(access.observe(sources, x), tuple(p.reshape(x.shape[:-1]) for p in truth))


def released_scores(arm, kernel, inputs, released):
    """Event-clock scores (m, L) and (m,) status from released labels (m, L) of events 1 to L.

    Row e of X and of the probabilities is the row of event e, as with the L06 event scores.
    """
    rows = np.s_[:, :released.shape[1]]
    if arm.view is None:
        increments = oracle_increments(released, *(p[rows] for p in inputs.truth))
        scores = cusum_trajectory_vec(increments, 0.0)
        scores[:, :FIRST_TICK - 1] = -np.inf
        return scores, np.full(len(scores), OK)
    p = inputs.observed.p0[arm.p0]
    l12._match("null probability source", p.source, kernel.source)
    residuals = score_rows(kernel.kind, kernel.feature, inputs.observed.features[arm.view][rows],
                           released, NullProbabilities(p.source, p.values[rows]))
    scores, status = score_paths(kernel.score, residuals)
    return scores[MEAN_BANK], status


def delayed_scores(arm, kernel, inputs, y, delay):
    """Wall-clock scores (m, 375), -inf before the first eligible arrival, and (m,) status."""
    scores, status = released_scores(arm, kernel, inputs, y[:, :TICKS - delay])
    wall = np.full(y.shape, -np.inf)
    wall[:, delay:] = scores
    return wall, status


def scan(sources, kernels, readers, plan, role):
    """Stream one role, keeping only what readers {(arm, delay): wall scores -> (m,)} return.

    Returns {(arm, delay): (n,) values}, the cohort fields, the failed path counts and, for ALT
    only, the (3, n) twin failures of X, labels and scores. Every cell reads the same batch.
    """
    first, n, started = plan.first[role], plan.n[role], time.perf_counter()
    parts, failed = {cell: [] for cell in readers}, dict.fromkeys(readers, 0)
    digests, moved = {}, []
    for rows, twin in access.batches(sources.concept, plan, role):
        arrays = dict(zip(("x", "y", "null_x", "null_y"), (*rows, *(twin or ()))))
        for name, array in arrays.items():
            digests.setdefault(name, access._digest(array, n)).update(array.tobytes())
        (x, y), early = rows, np.zeros(len(rows[0]), dtype=bool)
        inputs = observe(sources, x)
        for cell, read in readers.items():
            (name, delay), kernel = cell, kernels[cell[0]]
            scores, status = delayed_scores(ARMS[name], kernel, inputs, y, delay)
            parts[cell].append(read(scores))
            failed[cell] += int((status != OK).sum())
            if twin:
                null, _ = delayed_scores(ARMS[name], kernel, inputs, twin[1], delay)
                early |= access._prefix_moved(null[:, delay:], scores[:, delay:])
        if twin:
            moved.append(np.stack([*access._twin_moved(twin, rows), early]))
    fields = {"role": role, "n_base": n, "first_replicate": first,
              "label_source": access.ALT_LABELS if role == ALT else access.NULL_LABELS,
              **{f"{name}_sha256": digest.hexdigest() for name, digest in digests.items()}}
    print(f"{role} paths={n} seconds={time.perf_counter() - started:.1f}", flush=True)
    found = {cell: np.concatenate(part) for cell, part in parts.items()}
    return found, fields, failed, np.concatenate(moved, axis=1) if moved else None


def seal(sources, plan, lineage):
    """Sealed NORM references and one CAL cutoff per cell; lineage only enters the digest."""
    x, y = y0.sample_labeled(
        sources.concept, NORM, plan.n[NORM], replicate=plan.first[NORM])
    observed, kernels, states, fields = access.observe(sources, x), {}, {}, {}
    for name, arm in ARMS.items():
        if arm.view is None:
            kernels[name], states[name], fields[name] = None, COMPLETE, {}
            continue
        states[name], kernel = access.fit_score(arm, observed, y, sources.head.status)
        p0 = observed.p0.get(arm.p0)
        fields[name] = {"norm_p0_sha256": p0 and array_sha256(p0.values)}
        if kernel is not None:
            kernels[name] = kernel
            for part in ("feature", "score"):
                reference = getattr(kernel, part)
                fields[name][f"{part}_reference_sha256"] = risk._reference_sha256(reference)
                fields[name][f"n_active_{part}s"] = int(reference.active.sum())
    readers = {cell: risk._path_maxima for cell in CELLS if cell[0] in kernels}
    maxima, cal, failed, _ = scan(sources, kernels, readers, plan, CAL)
    monitors = {cell: temp.fresh_cut(CLEAN, maxima[cell]) if cell in readers
                else r0.Monitor(states[cell[0]]) for cell in CELLS}
    norm = {"n_norm": plan.n[NORM], "norm_replicate": plan.first[NORM],
            "norm_x_sha256": array_sha256(x), "norm_y_sha256": array_sha256(y)}
    digest = risk._json_sha256({
        "alpha": ALPHA, "arms": ARMS, "delays": DELAYS, "plan": asdict(plan),
        "lineage": lineage, "norm": norm, "cal": cal, "fields": fields,
        "cuts": [[*cell, monitor.status, access._threshold_fields(monitor)]
                 for cell, monitor in monitors.items()]})
    print(f"sealed cutoffs={len(monitors)} seal_sha256={digest}", flush=True)
    return Sealed(kernels, fields, monitors, norm, cal, failed, digest)


def audit(sources, sealed, plan):
    """Monitors with wall-clock hits, cohort fields and failed counts by role, and the gate."""
    readers = {cell: partial(first_alarms, threshold=monitor.threshold)
               for cell, monitor in sealed.monitors.items() if monitor.threshold is not None}
    hits, sets, failed = {}, {}, {}
    for role in FINALS:
        hits[role], sets[role], failed[role], moved = scan(
            sources, sealed.kernels, readers, plan, role)
    monitors = {cell: replace(monitor, hits={role: hits[role][cell] for role in FINALS}
                              if cell in readers else {})
                for cell, monitor in sealed.monitors.items()}
    bases = plan.first[ALT] + np.flatnonzero(moved.any(axis=0))
    status = WITHHELD if len(bases) else y2.GATE_VALID
    return monitors, sets, failed, dict(zip(access.GATE, (
        status, *moved.sum(axis=1).tolist(), " ".join(map(str, bases)) or None)))


def credited_hits(hits, delay):
    """First hits for the R0 accounting, which then counts every pre-onset alarm as a prealarm.

    An alarm at w reads labels up to event w - delay. If that event precedes onset, its hit is
    set to the last tick before onset, whatever w is. Nothing moves at delay 0.
    """
    if ((hits > 0) & (hits < FIRST_TICK + delay)).any():
        raise ValueError(f"no alarm is eligible before wall tick {FIRST_TICK + delay}")
    return np.where((hits >= USEFUL_FIRST) & (hits - delay < USEFUL_FIRST), ONSET, hits)


def outcome_fields(role, hits, delay):
    """R0 counts, rates and wall losses of one cell, with the ALT counts of the event clock."""
    credited = credited_hits(hits, delay)
    fields = r0._outcome_fields(role, credited)
    if role == HOLD:
        return fields
    events, mean = np.where(hits > 0, hits - delay, hits), fields["mean_delay"]
    return {**fields, "n_prealarm_after_onset": int((credited != hits).sum()),
            "n_event_window": int(alarm_outcomes(events)["useful"].sum()),
            "mean_event_delay": None if mean is None else mean - delay}


def describe(cell, views, sealed, head, plan):
    """Access, lineage, label use, references, clock and cutoff of one arm and delay."""
    (name, delay), arm = cell, ARMS[cell[0]]
    fitted = arm.view is not None
    return {
        **views.get(arm.view, {}), "score_arm": name, "form": arm.form, "privileged": not fitted,
        "statistic": MEAN_BANK if fitted else ZERO_FLOOR_CUSUM,
        "evidence": ON_HEAD if fitted else POSITIVE, "p0_access": arm.p0,
        "p0_source": SOURCES[arm.p0], "head_sha256": y2._head_sha256(head) if fitted else None,
        "used_head_train_labels": BUDGET if fitted else 0,
        "used_head_dev_labels": DEV_ROWS if fitted else 0,
        "used_norm_labels": plan.n[NORM] if fitted else 0, **clock(delay), **sealed.fields[name],
        **access._threshold_fields(sealed.monitors[cell])}


def outcome_rows(described, monitors, sets, failed, gate):
    """HOLD and ALT row of every cell, withheld after a failed gate or a path without outcome."""
    for cell, role in product(CELLS, FINALS):
        monitor = monitors[cell]
        row = {"record": r0.ARM, **described[cell], **sets[role], **access._risk(monitor),
               "status": monitor.status, "n_failed": failed[role].get(cell)}
        if monitor.hits and role == ALT and gate["gate"] != y2.GATE_VALID:
            row["status"] = WITHHELD
        elif monitor.hits:
            row.update(outcome_fields(role, monitor.hits[role], cell[1]))
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(described, monitors, sets, gate):
    """Each delay minus delay 0 of one arm by base, beside the attained HOLD risk of both."""
    for name, delay, role in product(ARMS, DELAYS[1:], FINALS):
        pair = (name, delay), (name, DELAYS[0])
        late, zero = ({**described[cell], **access._risk(monitors[cell])} for cell in pair)
        row = {"record": r0.CONTRAST, "contrast": f"DELAY_{delay}_MINUS_DELAY_0",
               "comparison": SEPARATE, **late, **sets[role], "status": r0.PAIR_UNUSABLE,
               **{f"reference_{field}": zero.get(field) for field in SIDE}}
        values = [r0._base_values(role, credited_hits(monitors[cell].hits[role], cell[1]))
                  for cell in pair if monitors[cell].hits]
        for metric in r0.METRICS[role]:
            measured = {}
            if len(values) == 2:
                withheld = role == ALT and gate["gate"] != y2.GATE_VALID
                measured = {"status": WITHHELD} if withheld else r0._contrast(metric, values)
            yield {**row, "metric": metric, **measured}


def setup_payload(study, plan):
    """Every fixed choice of one run, as JSON types."""
    return {
        "init_id": study.init_id, "device": study.device, "source_rows": study.source_rows,
        "source_sha256": study.source_sha256, "profile": asdict(study.screen.profile),
        "plan": asdict(plan), "cell": l12.CELL, "design": DESIGN, "views": access.VIEWS,
        "arms": ARMS, "delays": [clock(delay) for delay in DELAYS], "p0_sources": SOURCES,
        "head": LOGISTIC, "budget": BUDGET,
        "candidates": [asdict(recipe) for recipe in CANDIDATES[LOGISTIC]], "alpha": ALPHA,
        "bank": MEAN_BANK, "windows": r0.WIDTHS, **l12.HORIZON, "kl_target": KL_TARGET,
        "concept_columns": y0.COLUMNS, "g0_scale": y0.G0_SCALE, "design_rows": y0.DESIGN_ROWS,
        "clip": y2.CLIP, "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
        "deff": r0.DEFF}


def run(study, plan, source_csv, directory, *, device):
    """Verify, seal and audit every arm and delay; returns the table and the setup payload."""
    device = resolve_device(device)
    l12._match("device", str(device), study.device)
    encoders, views, provenance = access.load_views(study, source_csv, directory, device)
    concept = y0.make_concept(make_world(e0.SEED, plan.world_id), KL_TARGET)
    head, head_fields = access.fit_shared_head(encoders, concept, plan)
    sources, setup = access.Sources(encoders, concept, head), setup_payload(study, plan)
    direction = risk._json_sha256([y0.COLUMNS, concept.center, concept.scale, concept.lam])
    owned = [[*key, {name: views[key].get(name) for name in l03.OWNED}] for key in access.VIEWS]
    sealed = seal(sources, plan, {
        "provenance": provenance, "views": owned, "direction_sha256": direction, **head_fields,
        "head_sha256": y2._head_sha256(head)})
    monitors, sets, failed, gate = audit(sources, sealed, plan)
    described = {cell: describe(cell, views, sealed, head, plan) for cell in CELLS}
    shared = {
        **provenance, **l12.HORIZON, **head_fields, **sealed.norm, **gate,
        "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "scope": plan.scope,
        "inference_scope": access.SCOPE, "design": DESIGN,
        "setup_sha256": risk._json_sha256(setup), "seal_sha256": sealed.sha256,
        "data_world_id": plan.world_id, "alpha": ALPHA, "kl_target": concept.kl_target,
        "kl_fit": concept.fit_kl, "kl_audit": concept.audit_kl, "kl_audit_se": concept.audit_se,
        "lam": concept.lam, "direction_sha256": direction, "label_timing": RELEASED}
    rows = [
        *({"record": l03.FIT, **view, "role": PRETRAIN, "status": COMPLETE}
          for view in views.values()),
        access.head_row(head, views[access.RAW64]),
        *({"record": CUT, **described[cell], **sealed.cal,
           "status": sealed.monitors[cell].status, "n_failed": sealed.failed.get(cell)}
          for cell in CELLS),
        *outcome_rows(described, monitors, sets, failed, gate),
        *contrast_rows(described, monitors, sets, gate)]
    l12._match("undeclared columns", sorted(set(shared).union(*rows) - set(COLUMNS)), [])
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L23 fixed label-availability stress")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="local L13 directory with the manifest and the fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="small run on the smoke world at separate counters")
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
    gate = table.iloc[0]
    if gate["gate"] != y2.GATE_VALID:
        print(f"twin gate failed at bases {gate['gate_failed_bases']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
