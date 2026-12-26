"""L03 prospective paired detection runner: one world, initialization and cell per run.

CLI: python -m experiments.dec26_l4_l03 --cell CELL --world-id ID --init-id ID
     --device DEVICE --output CSV
     python -m experiments.dec26_l4_l03 --smoke --cell CELL --device DEVICE --output CSV
Production accepts L01 units and cells only. Exit status is 0 for a published table, even when
an arm failed, so read the status column. An error or interrupt publishes nothing. The output
parent must exist, nothing is overwritten and an unavailable device raises.

Order: every arm is fitted and every readout frozen on PRETRAIN, with PRE_DEV logged only, before
NORM, CAL, HOLD or ALT is drawn. NORM then sets the monitor reference and CAL the thresholds.
HOLD and ALT are measured and select nothing.

Readouts: encoder arms use TOKEN_PCA, fitted on unshuffled PRETRAIN rows. PCA, MASKED_RIDGE and
RAW are DIRECT, their own embedding. RAW keeps 64 columns, so dim_matched is False and it is a
reference, not a matched control.

Table: one FIT row per arm, then the R0 ARM and CONTRAST rows, all aggregated. CONTRAST rows are
the L01 contrasts on shared bases. A failed fit, readout or CAL keeps its rows with a status and
empty measurements. The last PRE_DEV scores are in loss_units and do not compare arms. Rows are
dependent, and intervals condition on one world and one fit per arm. The two cells of a world
share source draws and are one replicate.

Scope: this is an exploratory prospective run on synthetic MTAB data. --smoke uses the reserved
smoke world with reduced sizes and one alpha, and its rows are labeled SMOKE_ONLY.
"""
import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL, Unit, primary_recipe
from experiments.masked_night_data import PRE_DEV, PRETRAIN
from experiments.masked_night_readout_ablation import column_latents, fit_token_pca
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, array_sha256, fit_arm, restore_arm)
from experiments.masked_night_train import COMPLETE, INCOMPLETE_INTERRUPTED, resolve_device

SOURCE, PROTOCOL_NAME = "SYNTHETIC_MTAB", "DEC26_L4_L01"
PROSPECTIVE, SMOKE_ONLY = "PROSPECTIVE_EXPLORATORY", "SMOKE_ONLY"
FIT, DIRECT, READOUT_NONFINITE = "FIT", "DIRECT", "READOUT_NONFINITE"
READOUT = PROTOCOL.primary_readout
PAIRS = tuple(((READOUT.name, pair.minuend), (READOUT.name, pair.subtrahend))
              for pair in PROTOCOL.contrasts)

IDENTITY = (
    "profile", "cell", "seed", "world_id", "device", "norm_sha256", "norm_replicate", "n_norm",
    "n_cal", "n_hold", "n_alt")
RENAMED = {"mode": "readout", "reference_mode": "reference_readout"}
COLUMNS = (
    "source", "protocol", "init_id", "recipe_sha256", "pretrain_sha256", "pre_dev_sha256",
    *(RENAMED.get(name, name) for name in a1.HELDOUT_COLUMNS), "dim_matched", "checkpoint_rule",
    "checkpoint_epoch", "updates", "budget_updates", "epochs_scored", "loss_units", "last_mse",
    "last_target_variance", "ridge", "fit_rank", "fitted_pretrain_sha256",
    "initial_encoder_sha256", "readout_sha256")


def screen_for(unit):
    """The pilot Screen on one L01 unit with the L01 recipe; None is the reduced smoke."""
    if unit is None:
        return r0.SMOKE
    if type(unit) is not Unit:
        raise ValueError(f"production runs take an L01 Unit, got {unit!r}")
    profile = e0.Profile("DEC26_L4", unit.world_id, primary_recipe(), r0.PRIMARY.n_norm)
    return replace(r0.PRIMARY, profile=profile, alphas=PROTOCOL.alphas)


def check_final(result, recipe):
    """Raise if a COMPLETE arm is not the state after the last epoch and the whole budget."""
    fit, state = result.fit, result.fit.checkpoint
    if fit.status != COMPLETE:
        return
    trained = result.arm != FROZEN_RANDOM
    epochs, updates = (recipe.epochs, recipe.updates) if trained else (0, 0)
    found = (result.final, state and state.epoch, state and state.update, fit.updates,
             fit.budget, len(fit.scores))
    if found != (True, epochs, updates, updates, updates, epochs):
        raise ValueError(f"{result.arm} is not a complete last-epoch fit: {found}")


def _neural(arm, rows, profile, init_id, device):
    """FIT fields and frozen TOKEN_PCA encode of one encoder arm, None if it is unusable."""
    result = fit_arm(arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN,
                     pre_dev_role=PRE_DEV, seed=e0.SEED, world_id=profile.world_id,
                     recipe=profile.recipe, architecture=e0.ARCHITECTURE, device=device,
                     init_id=init_id, final=True)
    fit, digests = result.fit, result.digests
    if fit.status == INCOMPLETE_INTERRUPTED:
        raise KeyboardInterrupt(f"{arm} was interrupted")
    check_final(result, profile.recipe)
    fields = {"status": fit.status, "checkpoint_epoch": result.selected_epoch,
              "updates": fit.updates, "budget_updates": fit.budget,
              "epochs_scored": len(fit.scores),
              "fitted_pretrain_sha256": digests["fitted_pretrain"],
              "initial_encoder_sha256": digests["initial_encoder"],
              "state_sha256": digests["checkpoint"]}
    if fit.budget:
        fields["checkpoint_rule"] = PROTOCOL.checkpoint_rule
    if fit.scores:
        last = fit.scores[-1]
        fields.update(last_mse=last.mse, last_target_variance=last.target_variance)
    if fit.status != COMPLETE:
        return fields, None
    model = restore_arm(arm, fit.checkpoint, device=device)
    normalizer = fit.checkpoint.normalizer
    latents = column_latents(model, normalizer, rows[PRETRAIN], device)
    if not np.isfinite(latents).all():
        return {**fields, "status": READOUT_NONFINITE}, None
    center, basis = fit_token_pca(latents)
    state = array_sha256(center) + array_sha256(basis)
    fields["readout_sha256"] = e0._sha256(state.encode())
    return fields, lambda x: (column_latents(model, normalizer, x, device) - center) @ basis


def freeze_arms(cell, profile, init_id, *, device):
    """Fit all L01 arms on one PRETRAIN draw; returns the run_heldout encoders and FIT rows."""
    rows = a1._fit_rows(cell, profile)
    shared = {"pretrain_sha256": array_sha256(rows[PRETRAIN]),
              "pre_dev_sha256": array_sha256(rows[PRE_DEV])}
    encoders, records = {}, []
    for arm in PROTOCOL.arms:
        if arm.readouts:
            readout = READOUT.name
            fields, encode = _neural(arm.name, rows, profile, init_id, device)
        else:
            readout = DIRECT
            fields, encode = e0._linear(arm.name, rows[PRETRAIN])
            fields["status"] = fields["fit_status"]
        control, loss_units = e0.CONTROLS[arm.name]
        records.append({"record": FIT, "arm": arm.name, "readout": readout, "dim": arm.dim,
                        "role": PRETRAIN, "control": control, "loss_units": loss_units,
                        **fields, **shared})
        frozen = {"dim": arm.dim, "state_sha256": fields["state_sha256"]}
        encoders[readout, arm.name] = fields["status"], frozen, encode
        print(f"{readout} {arm.name} fit={fields['status']}", flush=True)
    initial = {row.get("initial_encoder_sha256") for row in records} - {None}
    if len(initial) != 1:
        raise ValueError("encoder arms do not share one initial encoder")
    return encoders, records


def run_cell(cell, unit, *, device):
    """Fit, freeze, then screen one cell of an L01 unit, or of the smoke world if it is None."""
    if cell not in PROTOCOL.cells:
        raise ValueError(f"unknown cell {cell!r}, expected one of {PROTOCOL.cells}")
    screen, device = screen_for(unit), resolve_device(device)
    init_id = PROTOCOL.pilot.init_id if unit is None else unit.init_id
    encoders, records = freeze_arms(cell, screen.profile, init_id, device=device)
    heldout, monitor = a1.run_heldout(cell, screen, encoders, device=device, pairs=PAIRS)
    labels = {"source": SOURCE, "protocol": PROTOCOL_NAME, "init_id": init_id,
              "scope": SMOKE_ONLY if unit is None else PROSPECTIVE}
    recipe = json.dumps(e0.recipe_payload(screen.profile), sort_keys=True)
    setup = {**monitor, **labels, "checkpoint_rule": PROTOCOL.checkpoint_rule,
             "encoders": tuple(encoders), "recipe_sha256": e0._sha256(recipe.encode())}
    heldout = heldout.rename(columns=RENAMED)
    heldout.loc[heldout["record"] == r0.CONTRAST, "dim"] = READOUT.dim
    identity = {**heldout.iloc[0][list(IDENTITY)].to_dict(), **labels,
                "recipe_sha256": setup["recipe_sha256"],
                "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
                "pretrain_sha256": records[0]["pretrain_sha256"],
                "pre_dev_sha256": records[0]["pre_dev_sha256"]}
    rows = [{**row, **identity} for row in (*records, *heldout.to_dict("records"))]
    table = pd.DataFrame(rows, columns=list(COLUMNS))
    table["dim_matched"] = table["dim"] == READOUT.dim
    return table, setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L03 prospective detection run of one cell")
    parser.add_argument("--cell", choices=PROTOCOL.cells, required=True)
    parser.add_argument("--world-id", type=int, choices=PROTOCOL.world_ids)
    parser.add_argument("--init-id", type=int, choices=PROTOCOL.init_ids)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    args = parser.parse_args(argv)
    ids = args.world_id, args.init_id
    if (ids != (None, None)) if args.smoke else (None in ids):
        parser.error("--world-id and --init-id are both required, and refused with --smoke")
    e0._check_new(args.output)
    unit = None if args.smoke else Unit(*ids)
    table, setup = run_cell(args.cell, unit, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
