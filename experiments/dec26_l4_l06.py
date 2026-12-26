"""L06 frozen epoch-40 conditional-drift pilot, one transformation of the L01 pilot unit per run.

CLI: python -m experiments.dec26_l4_l06 --cell CELL --device DEVICE --output CSV [--smoke]
Exit status is 0 for a published table with a valid twin gate and 1 for a published table whose
gate failed. Any other error publishes nothing. The output parent must exist and nothing is
overwritten. An arm can fail under exit status 0, so read the status column.

Order: L03 kept no states, so its freeze_arms refits every L01 arm with the pilot recipe. Cohorts
are drawn and Y2 heads fitted only after every representation is frozen. FIT rows hold the
statuses, budgets and digests to compare with the L03 table of the same cell and device.

Cohorts: HEAD_TRAIN and HEAD_DEV are the Y2 draws at replicate 0. NORM is NORM_REPLICATE, and
base b of CAL, HOLD and ALT is replicate BASE_OFFSET + b, so no L03 monitor draw is reused. The
ALT_NULL and ALT twins of a base share its replicate.

Rows: HEAD, ARM and CONTRAST rows are those of Y2, at one KL target and one label budget. The
feature and predictor states are encoder digests; readout_sha256 is in the FIT row of the arm.
CONTRAST rows with form ORACLE are added here: the privileged oracle minus X-only.

Gate: besides the Y2 checks, twins must have bitwise equal X and equal labels before ONSET. Any
failure withholds every ALT and CONTRAST measurement. FIT, HEAD, CAL and HOLD rows stay.

Decision: pilot_decision reads the tables of both cells and applies no pass threshold. The cells
share source draws, so they are paired and not independent replicates.
"""
import argparse
import json
import sys
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    ALT, NONLINEAR_SHARED, NORM, OBS_DIM, ONSET, TICKS, make_world)
from experiments.masked_night_heads import sample_head_rows
from experiments.masked_night_monitor import fit_reference
from experiments.masked_night_train import COMPLETE, resolve_device

KL_TARGET, BUDGET = 0.02, 8192
NORM_REPLICATE, BASE_OFFSET = 2, 10_000
ALT_KEY, NULL_KEY = (ALT, KL_TARGET), (y2.ALT_NULL, KL_TARGET)
SCOPE, DESIGN = "PILOT", "FROZEN_EPOCH_40_FRESH_COHORTS"
DECISION_ALPHA, DECISION_ENDPOINTS = 0.05, ("loss", "useful")

LABELS = ("data_source", "protocol", "scope", "design", "init_id", "recipe_sha256",
          "pre_dev_sha256", "base_replicate_offset", "gate_prefix_failed", "gate_failed_replicates")
FIT_FIELDS = (
    "arm", "readout", "dim", "control", "loss_units", "encoder_fit_role", "readout_fit_role",
    "checkpoint_rule", "checkpoint_epoch", "updates", "budget_updates", "epochs_scored",
    "last_mse", "last_target_variance", "ridge", "fit_rank", "fitted_pretrain_sha256",
    "initial_encoder_sha256", "state_sha256", "normalizer_sha256", "readout_sha256")
COLUMNS = (
    *LABELS, *(name for name in y2.COLUMNS if name not in ("e0_recipe_sha256", "e0_csv_sha256")),
    *FIT_FIELDS)
DECISION_FIELDS = (
    "cell", "scope", "gate", "status", "endpoint", "alpha", "n_base", "delta", "sem", "hold_risk",
    "reference_hold_risk")
MEASURED = (*y2.ENDPOINTS, "delay", "delay_status", "delta", "sem")


def pilot_study(smoke=False):
    """Y2 Study of the L01 pilot screen, or of the reduced smoke screen, at the one budget."""
    return y2.Study(l03.screen_for(None if smoke else PROTOCOL.pilot), (BUDGET,))


def draw(concept, screen):
    """Y2 cohorts of one concept, with NORM and every base path at the L06 replicates."""
    train, dev = sample_head_rows(concept)
    norm = y0.sample_labeled(concept, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cohorts = {y2.TRAIN_KEY: train, y2.DEV_KEY: dev, y2.NORM_KEY: norm}
    for key, n in ((y2.CAL_KEY, screen.n_cal), (y2.HOLD_KEY, screen.n_hold)):
        cohorts[key] = y2._stack(y0.sample_labeled(
            concept, key[0], TICKS, replicate=BASE_OFFSET + base) for base in range(n))
    pairs = [y0.sample_pair(concept, replicate=BASE_OFFSET + base) for base in range(screen.n_alt)]
    cohorts[NULL_KEY], cohorts[ALT_KEY] = map(y2._stack, zip(*pairs))
    return cohorts


def represent(status, state, encode, cohorts):
    """Y2 Features of one frozen L03 encoder, with the head-row and NORM checks of Y2."""
    digest = state["state_sha256"]
    if status != COMPLETE:
        return y2.Features(status, digest)
    values = {key: encode(x.reshape(-1, OBS_DIM)).reshape(*x.shape[:-1], -1)
              for key, (x, _) in cohorts.items() if key != NULL_KEY}
    fitted = y2.TRAIN_KEY, y2.DEV_KEY, y2.NORM_KEY
    if not all(np.isfinite(values[key]).all() for key in fitted):
        return y2.Features(y2.FIT_NONFINITE, digest)
    if not fit_reference(values[y2.NORM_KEY], NORM).active.any():
        return y2.Features(r0.NORM_CONSTANT, digest)
    return y2.Features(COMPLETE, digest, values)


def control_rows(concept, cohorts, rows, gate, alphas):
    """CONTRAST rows of the privileged oracle minus X-only on the paired ALT bases."""
    paths = [y2.CAL_KEY, y2.HOLD_KEY, ALT_KEY]
    raw = {key: cohorts[key][0] for key in (y2.NORM_KEY, *paths)}
    x_only = y2._alarms(y2._scores(y2.X_ONLY, raw, None, None, paths), alphas)
    monitors = y2._oracle_monitor(concept, cohorts, alphas), x_only
    tabled = next(row for row in rows if row["record"] == y2.ARM and row["role"] == ALT)
    shared = ("n_base", "rows_sha256", "null_twin_sha256", "kl_target", "kl_fit", "kl_audit",
              "kl_audit_se", "lam")
    sets = {ALT_KEY: {name: tabled[name] for name in shared}}
    left, right = (y2._describe(arm, {}, {}) for arm in (y2.ORACLE_ARM, y2.X_ONLY_ARM))
    fields = {**left, **{f"reference_{name}": value for name, value in right.items()}}
    return list(y2._contrast_rows(fields, monitors, ALT_KEY, sets, alphas, gate))


def audit_twins(cohorts, gate):
    """Gate fields of the table from the Y2 gate, the bits of X and the labels before ONSET."""
    (x_null, y_null), (x, y) = cohorts[NULL_KEY], cohorts[ALT_KEY]
    bits = (x_null.view(np.uint64) != x.view(np.uint64)).any(axis=(1, 2))
    prefix = (y_null[:, :ONSET] != y[:, :ONSET]).any(axis=1)
    x_failed = {*gate.x_failed, *np.flatnonzero(bits).tolist()}
    failed = sorted(x_failed.union(gate.score_failed, np.flatnonzero(prefix).tolist()))
    return {"gate": y2.WITHHELD if failed else y2.GATE_VALID, "gate_x_failed": len(x_failed),
            "gate_score_failed": len(gate.score_failed), "gate_prefix_failed": int(prefix.sum()),
            "gate_failed_replicates": " ".join(str(BASE_OFFSET + b) for b in failed) or None}


def withhold(rows):
    """Remove every ALT and CONTRAST measurement in place, keeping digests and HOLD risks."""
    for row in rows:
        if row.get("role") == ALT and row["status"] == COMPLETE:
            row.update(dict.fromkeys(MEASURED), status=y2.WITHHELD)


def run_cell(cell, *, device, smoke=False):
    """Freeze every arm, then draw and evaluate one cell; returns the table and setup payload."""
    if cell not in PROTOCOL.cells:
        raise ValueError(f"unknown cell {cell!r}, expected one of {PROTOCOL.cells}")
    device, study, init_id = resolve_device(device), pilot_study(smoke), PROTOCOL.pilot.init_id
    screen, profile = study.screen, study.screen.profile
    encoders, records = l03.freeze_arms(cell, profile, init_id, device=device, factorial=False)
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    concept = y0.make_concept(world, KL_TARGET)
    cohorts = draw(concept, screen)
    features = {arm: represent(*frozen, cohorts) for (_, arm), frozen in encoders.items()}
    rows, gate = y2.evaluate([concept], cohorts, features, study, profile.world_id)
    rows.extend(control_rows(concept, cohorts, rows, gate, screen.alphas))
    audit = audit_twins(cohorts, gate)
    if audit["gate"] != y2.GATE_VALID:
        withhold(rows)
    labels = {"data_source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "design": DESIGN,
              "scope": l03.SMOKE_ONLY if smoke else SCOPE, "init_id": init_id,
              "norm_replicate": NORM_REPLICATE, "base_replicate_offset": BASE_OFFSET,
              "label_delay_ticks": y2.LABEL_DELAY}
    setup = {**y2.setup_payload(study), **labels, "kl_targets": (KL_TARGET,), "head_replicate": 0,
             "encoders": tuple(encoders)}
    recipe = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    digests = {f"{name}_sha256": y2._cohort_sha256(cohorts[key]) for name, key in (
        ("head_train", y2.TRAIN_KEY), ("head_dev", y2.DEV_KEY), ("norm", y2.NORM_KEY))}
    identity = {
        "profile": profile.name, "cell": cell, "seed": e0.SEED, "world_id": profile.world_id,
        "device": str(device), **labels, **digests, **audit,
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "recipe_sha256": e0._sha256(recipe.encode()),
        **{name: records[0][name] for name in ("pretrain_sha256", "pre_dev_sha256")},
        **{name: getattr(screen, name) for name in ("n_norm", "n_cal", "n_hold", "n_alt")}}
    rows = [{**row, **identity} for row in (*records, *rows)]
    return pd.DataFrame(rows, columns=list(COLUMNS)), setup


def pilot_decision(tables):
    """Oracle minus X-only loss and useful recall at alpha 0.05, from the tables of both cells."""
    rows = [row for table in tables for row in table.to_dict("records")]
    key = y2.CONTRAST, y2.ORACLE, DECISION_ALPHA
    control = [row for row in rows if (row["record"], row["form"], row["alpha"]) == key
               and row["endpoint"] in DECISION_ENDPOINTS]
    found = sorted((row["cell"], row["endpoint"]) for row in control)
    expected = sorted(product(PROTOCOL.cells, DECISION_ENDPOINTS))
    if found != expected or len({row["setup_sha256"] for row in rows}) != 1:
        raise ValueError(f"the pilot needs one table per cell from one setup, got {found}")
    return pd.DataFrame(control, columns=list(DECISION_FIELDS))


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L06 conditional-drift pilot of one cell")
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
    first = table.iloc[0]
    if first["gate"] != y2.GATE_VALID:
        print(f"twin gate failed at replicates {first['gate_failed_replicates']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
