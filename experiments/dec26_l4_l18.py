"""L18 transport of the L05 composite threshold to temporally dependent null paths.

CLI: python -m experiments.dec26_l4_l18 --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV
Exit status is 0 for a published table, even when a view failed, so read the status column. Any
identity, digest, threshold or NORM mismatch raises before HOLD or ALT is drawn. Nothing is
trained, calibrated, selected or overwritten, and no checkpoint path or row is exported.

Views: TOKEN_PCA at width 8 of the four L13 encoders, PCA at width 8 of the inputs, and RAW with
all 64 inputs, a dimension-unmatched diagnostic. L12 verifies and freezes every state.

Conditions: with e the D0 null path of one base, including its prefix,
    IID  x[t] = e[t]
    AR   x[0] = e[0], x[t] = 0.6 x[t-1] + sqrt(1 - 0.6^2) e[t]
    VOL  x[t] = sqrt(v[t]) e[t], v[0] = 1, u[t] = e[t, 0] / sqrt(Cov(X)[0, 0]),
         v[t] = 0.1 + 0.15 v[t-1] u[t-1]^2 + 0.75 v[t-1]
Cov(X) is the generator covariance, so nothing is estimated from a path. Both recursions read
the past only. v scales all 64 columns. AR keeps the covariance of a tick, and VOL keeps it on
average over paths.

ALT: the null twin is transformed first, then the D0 MEAN shift at KL_LEVELS[1] is added from
zero-based tick 125 on. The shift vector is the same in every condition and never enters a
recursion. IID must equal the D0 alternative exactly. iid_design_kl is the KL per changed tick
of the IID design. kl_scope marks it as a reference, not a property, of the AR and VOL paths.

Threshold: the L05 composite over CLEAN and PRIVATE_SCALE_X2, read from the L05 CAL rows at each
alpha and never refitted. CAL is not drawn. This measures transport of an old CAL, so attained
HOLD risk is an outcome and alpha is nominal only. NORM is replicate 1 and must reproduce its
L05 digest.

Cohorts: base b is replicate 84000 + b of HOLD or of ALT. The conditions of a role share their
innovations, so they are paired and are not independent replicates.

Table: FIT rows identify the views. ARM rows hold the HOLD risk and the ALT first-hit partition
of one condition. An alarm before onset_tick is the first hit of its path and costs loss_cap.
CONTRAST rows are AR or VOL minus IID on shared bases. Read their ALT deltas beside both
attained HOLD risks. base_sha256 covers the null innovations and rows_sha256 the scored paths.

Design effect: the path is the unit, with one value or one difference per independent base, so
deff is the fixed R0 value 1.0. Ticks are never counted as replicates. Intervals condition on one
world, the fits, the L05 thresholds and the condition. Rows share bases and are dependent. This
world was screened before, so the scope is PILOT_MECHANISTIC and not a new replicate.
"""
import argparse
import json
import math
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l17 import (
    OLD, ORIGIN, PROVENANCE, VIEWS, _threshold_fields, fit_references, import_source)
from experiments.masked_night_conditional_run import hold_risk
from experiments.masked_night_data import (
    ALT, CLEAN, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, TICKS, make_target, make_world,
    sample_pair, sample_rows, source_covariance, target_moments)
from experiments.masked_night_monitor import MEAN_BANK, OK, first_alarms
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

PRIMARY, FIRST_REPLICATE, ROLES = l12.PRIMARY, 84000, (HOLD, ALT)
IID, AR, VOL = "IID", "AR", "VOL"
AR_PHI, VOL_FLOOR, VOL_SHOCK, VOL_DECAY = 0.6, 0.1, 0.15, 0.75
CONDITIONS = {
    IID: {}, AR: {"ar_phi": AR_PHI},
    VOL: {"vol_floor": VOL_FLOOR, "vol_shock": VOL_SHOCK, "vol_decay": VOL_DECAY}}
DESIGN, ADMISSION = "TEMPORAL_DEPENDENCE_TRANSPORT", "OLD_CAL_TRANSPORT"
EXACT_KL, REFERENCE_KL = "EXACT_PER_TICK", "IID_DESIGN_REFERENCE"
SEMS = {r0.ALARM: "hold_risk_se", r0.USEFUL: "useful_recall_se",
        r0.PREALARM: "prealarm_rate_se", r0.LOSS: "mean_loss_se"}
RISK = (*l12.RISK, SEMS[r0.ALARM])
COLUMNS = (
    "source", "protocol", "scope", "design", "admission", *PROVENANCE, "setup_sha256",
    "thresholds_sha256", "norm_sha256", "norm_replicate", "n_norm", "source_cal_sha256", "n_cal",
    "n_hold", "n_alt", "bank", *l12.HORIZON, "record", "arm", "readout", "width", "dim_matched",
    "rank", "control", *l03.OWNED, "initial_encoder_sha256", "checkpoint_epoch", "updates",
    "budget_updates", "n_active", "alpha", "rule", "threshold_source", "rank_level", "boundary",
    "calibration_strata", "binding_strata", "condition", "reference_condition",
    *CONDITIONS[AR], *CONDITIONS[VOL], "role", "n_base", "first_replicate", "base_sha256",
    "rows_sha256", "reference_rows_sha256", "target_kind", "iid_design_kl", "kl_scope",
    "shift_onset_index", "shift_sha256", "metric", "status", "n_failed", "n_invalid", "n_alarm",
    "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall", "prealarm_rate",
    "mean_loss", "mean_delay", SEMS[r0.USEFUL], SEMS[r0.PREALARM], SEMS[r0.LOSS], *RISK,
    *(f"reference_{name}" for name in RISK), "n_pairs", "deff", "delta", "se", "lo95", "hi95",
    "discordant_up", "discordant_down", "interval")


def _finite(name, values, shape):
    if values.shape != shape or values.dtype.kind != "f" or not np.isfinite(values).all():
        raise ValueError(f"{name} must be finite floats of shape {shape}, got {values.shape}")


def autoregress(null):
    """AR(1) rows with unchanged covariance per tick, from (n, T, d) null innovations."""
    rows = null.copy()
    for tick in range(1, null.shape[1]):
        rows[:, tick] = AR_PHI * rows[:, tick - 1] + math.sqrt(1.0 - AR_PHI ** 2) * null[:, tick]
    return rows


def volatility(null, variance):
    """(n, T) shared variance factors; v[t] reads column 0 of the null rows before t only."""
    shocks = null[:, :, 0] / math.sqrt(variance)
    factors = np.ones_like(shocks)
    for tick in range(1, null.shape[1]):
        past, shock = factors[:, tick - 1], shocks[:, tick - 1] ** 2
        factors[:, tick] = VOL_FLOOR + VOL_SHOCK * past * shock + VOL_DECAY * past
    return factors


def derive(world, null, shift=None):
    """{condition: rows} of the same (n, 375, 64) null paths, plus one mean shift from ONSET.

    Both recursions read the null paths only, so a shift never changes its background.
    """
    null = np.asarray(null)
    _finite("null paths", null, (*null.shape[:1], TICKS, OBS_DIM))
    with np.errstate(over="ignore", invalid="ignore"):
        factors = volatility(null, source_covariance(world)[0, 0])
        found = {IID: null.copy(), AR: autoregress(null),
                 VOL: np.sqrt(factors)[:, :, None] * null}
    if shift is not None:
        _finite("mean shift", np.asarray(shift), (OBS_DIM,))
        for rows in found.values():
            rows[:, ONSET:] += shift
    for name, rows in found.items():
        _finite(f"{name} paths", rows, null.shape)
    return found


def draw(world, role, n, target):
    """({condition: paths}, {condition: table fields}) of HOLD or ALT; HOLD ignores target."""
    bases = range(FIRST_REPLICATE, FIRST_REPLICATE + n)
    fields = {"role": role, "n_base": n, "first_replicate": FIRST_REPLICATE}
    if role == HOLD:
        null = np.stack([sample_rows(world, HOLD, TICKS, replicate=base) for base in bases])
        cohort = derive(world, null)
    else:
        twins = [sample_pair(world, target, replicate=base) for base in bases]
        null, alt = map(np.stack, zip(*twins))
        shift = target_moments(world, target)[0]
        cohort = derive(world, null, shift)
        if not np.array_equal(cohort[IID], alt):
            raise ValueError("IID ALT paths do not reproduce the D0 alternative")
        fields.update(target_kind=target.kind, iid_design_kl=target.kl_alt_null,
                      shift_onset_index=ONSET, shift_sha256=array_sha256(shift))
    fields["base_sha256"], sets = array_sha256(null), {}
    for name, rows in cohort.items():
        sets[name] = {**fields, "condition": name, **CONDITIONS[name],
                      "rows_sha256": array_sha256(rows)}
        if role == ALT:
            sets[name]["kl_scope"] = EXACT_KL if name == IID else REFERENCE_KL
    return cohort, sets


def audit(families, references, old, cohorts):
    """({(view, alpha): monitor with hits}, {(view, role, condition): failed paths}).

    Hits are keyed by (role, condition). Every alpha reads the same score array.
    """
    hits, failed = {}, {}
    for (family, states), role, name in product(zip(families, references), cohorts, CONDITIONS):
        detectors = {key: l12.Detector(*state) for key, state in states.items()}
        scored = l12.score_views(family, detectors, cohorts[role][name])
        for key, (scores, labels) in scored.items():
            failed[key, role, name] = int((labels != OK).sum())
            for alpha, monitor in old[key].monitors.items():
                if monitor.threshold is not None:
                    found = first_alarms(scores, monitor.threshold)
                    hits.setdefault((key, alpha), {})[role, name] = found
    monitors = {(key, alpha): replace(monitor, hits=hits.get((key, alpha), {}))
                for key, source in old.items() for alpha, monitor in source.monitors.items()}
    return monitors, failed


def _sems(role, hits):
    """SEM over independent base paths per metric, None if degenerate or if a path failed."""
    fields = {}
    for metric, values in r0._base_values(role, hits).items():
        sem = math.sqrt(r0.DEFF * values.var(ddof=1) / len(values))
        fields[SEMS[metric]] = sem if sem > 0.0 else None
    return fields


def _risk(monitor, name):
    """Attained HOLD risk of one condition with its SEM, empty without a threshold.

    hold_risk accepts only the strata names of R0, so each condition is one CLEAN call.
    """
    hits = monitor.hits.get((HOLD, name))
    if hits is None:
        return {}
    bases = range(FIRST_REPLICATE, FIRST_REPLICATE + len(hits))
    report = hold_risk({CLEAN: hits}, bases, role=HOLD)[CLEAN]
    return {**{f"hold_{key}": value for key, value in report.items()}, **_sems(HOLD, hits)}


def arm_rows(views, monitors, failed, sets, alphas):
    """HOLD and ALT outcomes of one condition, with its attained HOLD risk."""
    for key, alpha, name, role in product(views, alphas, CONDITIONS, ROLES):
        monitor = monitors[key, alpha]
        row = {"record": r0.ARM, **views[key], "alpha": alpha, **sets[role][name],
               "status": monitor.status, "n_failed": failed.get((key, role, name)),
               **_threshold_fields(monitor)}
        if monitor.hits:
            hits = monitor.hits[role, name]
            row.update({**r0._outcome_fields(role, hits), "deff": r0.DEFF, **_sems(role, hits),
                        **_risk(monitor, name)})
        yield row


def contrast_rows(views, monitors, sets, alphas):
    """AR or VOL minus IID on the shared bases of one role, with both attained HOLD risks."""
    for key, alpha, name, role in product(views, alphas, (AR, VOL), ROLES):
        monitor, reference = monitors[key, alpha], _risk(monitors[key, alpha], IID)
        row = {"record": r0.CONTRAST, **views[key], "alpha": alpha, **sets[role][name],
               "reference_condition": IID,
               "reference_rows_sha256": sets[role][IID]["rows_sha256"],
               "status": r0.PAIR_UNUSABLE, **_threshold_fields(monitor), **_risk(monitor, name),
               **{f"reference_{field}": value for field, value in reference.items()}}
        pair = [r0._base_values(role, monitor.hits[role, side])
                for side in (name, IID) if monitor.hits]
        for metric in r0.METRICS[role]:
            measured = r0._contrast(metric, pair) if pair else {}
            yield {**row, "metric": metric, **measured}


def run(study, source_csv, directory, *, device):
    """Import and seal the L05 thresholds, then audit them; returns the table and setup."""
    device, screen = resolve_device(device), study.screen
    l12._match("device", str(device), study.device)
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    families = [family._replace(views={
        key: view for key, view in family.views.items() if key in VIEWS}) for family in families]
    fields = {key: view.fields for family in families for key, view in family.views.items()}
    old, digests = import_source(source_csv, study, {key: fields[key] for key in VIEWS})
    world = make_world(e0.SEED, screen.profile.world_id)
    norm = sample_rows(world, NORM, screen.n_norm, replicate=r0.NORM_REPLICATE)
    l12._match("regenerated NORM sha256", array_sha256(norm), digests["norm_sha256"])
    references = [fit_references(family, norm, old) for family in families]
    thresholds = [[*key, alpha, monitor.status, monitor.threshold and asdict(monitor.threshold)]
                  for key in VIEWS for alpha, monitor in old[key].monitors.items()]
    seal = e0._sha256(json.dumps(thresholds, sort_keys=True).encode())
    print(f"sealed views={len(old)} thresholds_sha256={seal}", flush=True)
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    drawn = {role: draw(world, role, n, target)
             for role, n in zip(ROLES, (screen.n_hold, screen.n_alt))}
    sets = {role: found for role, (_, found) in drawn.items()}
    monitors, failed = audit(
        families, references, old, {role: cohort for role, (cohort, _) in drawn.items()})
    views = {key: {**fields[key], "n_active": old[key].n_active} for key in VIEWS}
    fixed = {"norm_replicate": r0.NORM_REPLICATE, "bank": MEAN_BANK, "rule": OLD,
             "threshold_source": ORIGIN[OLD], "admission": ADMISSION, **l12.HORIZON}
    setup = {**asdict(study), **fixed, "cell": l12.CELL, "design": DESIGN, "views": VIEWS,
             "conditions": CONDITIONS, "first_replicate": FIRST_REPLICATE,
             "target_kind": l12.TARGET_KIND, "iid_design_kl": l12.KL, "windows": r0.WIDTHS,
             "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    shared = {**provenance, **fixed, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
              "scope": l03.PILOT_MECHANISTIC, "design": DESIGN, "thresholds_sha256": seal,
              "norm_sha256": digests["norm_sha256"], "n_norm": screen.n_norm,
              "source_cal_sha256": digests["rows_sha256"], "n_cal": screen.n_cal,
              "n_hold": screen.n_hold, "n_alt": screen.n_alt,
              "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode())}
    rows = [*({"record": l03.FIT, **view, "role": PRETRAIN, "status": COMPLETE}
              for view in views.values()),
            *arm_rows(views, monitors, failed, sets, screen.alphas),
            *contrast_rows(views, monitors, sets, screen.alphas)]
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L18 temporal-dependence threshold transport")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the four fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run(PRIMARY, args.source_csv, args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
