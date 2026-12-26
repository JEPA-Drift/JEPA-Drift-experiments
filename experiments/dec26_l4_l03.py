"""L03 prospective paired detection runner: one world, initialization and cell per run.

CLI: python -m experiments.dec26_l4_l03 --cell CELL --world-id ID --init-id ID
     --device DEVICE --output CSV
     python -m experiments.dec26_l4_l03 --smoke --cell CELL --device DEVICE --output CSV
     Add --factorial for the L04 readout factorial, on the pilot unit or with --smoke only.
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

L04 factorial: each encoder arm is fitted once from the L01 recipe, as L03 kept no states. Both
TOKEN_PCA 8 and MEAN 8 read that one encoder and normalizer. MEAN is its pooled encode and fits
nothing. FACTORIAL_PAIRS fixes the contrasts: TOKEN_PCA minus MEAN within each encoder, and JEPA
minus SHUFFLED_JEPA or RECONSTRUCTION within each readout. Every readout has a FIT row, so the two
rows of an encoder repeat one fit. Rows carry fit roles and digests for both sides. A failed
readout leaves the other usable. L03 already screened the pilot unit, so its factorial rows are
labeled PILOT_MECHANISTIC and are not a new replicate.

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
from experiments.dec26_l4_l01 import MEAN_8, PROTOCOL, READOUTS, Unit, primary_recipe
from experiments.masked_night_data import PRE_DEV, PRETRAIN
from experiments.masked_night_readout_ablation import column_latents, fit_token_pca
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, array_sha256, fit_arm, restore_arm)
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, _encode, _inputs, resolve_device)

SOURCE, PROTOCOL_NAME = "SYNTHETIC_MTAB", "DEC26_L4_L01"
PROSPECTIVE, SMOKE_ONLY = "PROSPECTIVE_EXPLORATORY", "SMOKE_ONLY"
FIT, DIRECT, READOUT_NONFINITE = "FIT", "DIRECT", "READOUT_NONFINITE"
PILOT_MECHANISTIC, FACTORIAL = "PILOT_MECHANISTIC", "READOUT_FACTORIAL"
NOT_FITTED = "NOT_FITTED"
READOUT = PROTOCOL.primary_readout
PAIRS = tuple(((READOUT.name, pair.minuend), (READOUT.name, pair.subtrahend))
              for pair in PROTOCOL.contrasts)
FACTORIAL_PAIRS = (
    *(((READOUT.name, arm.name), (MEAN_8.name, arm.name))
      for arm in PROTOCOL.arms if arm.readouts),
    *(((readout.name, pair.minuend), (readout.name, pair.subtrahend))
      for readout in READOUTS for pair in PROTOCOL.contrasts))
READOUT_FIT_ROLES = {readout.name: readout.fit_role or NOT_FITTED for readout in READOUTS}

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
OWNED = (
    "encoder_fit_role", "readout_fit_role", "state_sha256", "normalizer_sha256",
    "fitted_pretrain_sha256", "readout_sha256")
L04_COLUMNS = (
    *COLUMNS, "design", "encoder_fit_role", "readout_fit_role", "normalizer_sha256",
    *(f"reference_{name}" for name in OWNED))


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


def _freeze_readout(readout, fields, model, normalizer, pretrain, device):
    """FIT fields and encode of one readout of a frozen encoder, None if it is unusable."""
    if readout == MEAN_8:
        def encode(x):
            return _encode(model, *_inputs(normalizer, x, device), r0.ROW_BATCH)
        if not np.isfinite(encode(pretrain)).all():
            return {**fields, "status": READOUT_NONFINITE}, None
        return fields, encode
    latents = column_latents(model, normalizer, pretrain, device)
    if not np.isfinite(latents).all():
        return {**fields, "status": READOUT_NONFINITE}, None
    center, basis = fit_token_pca(latents)
    state = array_sha256(center) + array_sha256(basis)
    fields = {**fields, "readout_sha256": e0._sha256(state.encode())}
    return fields, lambda x: (column_latents(model, normalizer, x, device) - center) @ basis


def _neural(arm, rows, profile, init_id, device, readouts):
    """{readout: (FIT fields, encode)} of one encoder arm, all from a single fit."""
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
        return {readout.name: (fields, None) for readout in readouts}
    model = restore_arm(arm, fit.checkpoint, device=device)
    normalizer = fit.checkpoint.normalizer
    moments = array_sha256(normalizer.mean) + array_sha256(normalizer.scale)
    fields["normalizer_sha256"] = e0._sha256(moments.encode())
    return {readout.name: _freeze_readout(
        readout, fields, model, normalizer, rows[PRETRAIN], device) for readout in readouts}


def freeze_arms(cell, profile, init_id, *, device, factorial=False):
    """Fit all L01 arms on one PRETRAIN draw; returns the run_heldout encoders and FIT rows."""
    rows = a1._fit_rows(cell, profile)
    shared = {"pretrain_sha256": array_sha256(rows[PRETRAIN]),
              "pre_dev_sha256": array_sha256(rows[PRE_DEV])}
    encoders, records = {}, []
    for arm in PROTOCOL.arms:
        if arm.readouts:
            readouts = arm.readouts if factorial else (READOUT,)
            frozen = _neural(arm.name, rows, profile, init_id, device, readouts)
        else:
            fields, encode = e0._linear(arm.name, rows[PRETRAIN])
            frozen = {DIRECT: ({**fields, "status": fields["fit_status"]}, encode)}
        control, loss_units = e0.CONTROLS[arm.name]
        for readout, (fields, encode) in frozen.items():
            records.append({"record": FIT, "arm": arm.name, "readout": readout, "dim": arm.dim,
                            "role": PRETRAIN, "control": control, "loss_units": loss_units,
                            "encoder_fit_role": PRETRAIN,
                            "readout_fit_role": READOUT_FIT_ROLES.get(readout, NOT_FITTED),
                            **fields, **shared})
            state = {"dim": arm.dim, "state_sha256": fields["state_sha256"]}
            encoders[readout, arm.name] = fields["status"], state, encode
            print(f"{readout} {arm.name} fit={fields['status']}", flush=True)
    initial = {row.get("initial_encoder_sha256") for row in records} - {None}
    if len(initial) != 1:
        raise ValueError("encoder arms do not share one initial encoder")
    return encoders, records


def _identify(table, records):
    """Fill the fit roles and digests of both sides of every row from the FIT records."""
    owned = {(row["readout"], row["arm"]): row for row in records}
    for prefix in ("", "reference_"):
        keys = list(zip(table[prefix + "readout"], table[prefix + "arm"]))
        for name in OWNED:
            table[prefix + name] = [owned.get(key, {}).get(name) for key in keys]
    return table


def run_cell(cell, unit, *, device, factorial=False):
    """Fit, freeze, then screen one cell of an L01 unit, or of the smoke world if it is None."""
    if cell not in PROTOCOL.cells:
        raise ValueError(f"unknown cell {cell!r}, expected one of {PROTOCOL.cells}")
    if factorial and unit not in (None, PROTOCOL.pilot):
        raise ValueError(f"the factorial runs {PROTOCOL.pilot} or the smoke world, got {unit!r}")
    screen, device = screen_for(unit), resolve_device(device)
    init_id = PROTOCOL.pilot.init_id if unit is None else unit.init_id
    encoders, records = freeze_arms(
        cell, screen.profile, init_id, device=device, factorial=factorial)
    pairs = FACTORIAL_PAIRS if factorial else PAIRS
    heldout, monitor = a1.run_heldout(cell, screen, encoders, device=device, pairs=pairs)
    scope = PILOT_MECHANISTIC if factorial else PROSPECTIVE
    labels = {"source": SOURCE, "protocol": PROTOCOL_NAME, "init_id": init_id,
              "scope": SMOKE_ONLY if unit is None else scope}
    if factorial:
        labels["design"] = FACTORIAL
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
    table = pd.DataFrame(rows, columns=list(L04_COLUMNS if factorial else COLUMNS))
    table["dim_matched"] = table["dim"] == READOUT.dim
    return (_identify(table, records) if factorial else table), setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L03 prospective detection run of one cell")
    parser.add_argument("--cell", choices=PROTOCOL.cells, required=True)
    parser.add_argument("--world-id", type=int, choices=PROTOCOL.world_ids)
    parser.add_argument("--init-id", type=int, choices=PROTOCOL.init_ids)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    parser.add_argument("--factorial", action="store_true",
                        help="L04: both readouts of each encoder, pilot unit or smoke only")
    args = parser.parse_args(argv)
    ids = args.world_id, args.init_id
    if (ids != (None, None)) if args.smoke else (None in ids):
        parser.error("--world-id and --init-id are both required, and refused with --smoke")
    if args.factorial and not args.smoke and Unit(*ids) != PROTOCOL.pilot:
        parser.error(f"--factorial takes only {PROTOCOL.pilot}, or --smoke")
    e0._check_new(args.output)
    unit = None if args.smoke else Unit(*ids)
    table, setup = run_cell(args.cell, unit, device=args.device, factorial=args.factorial)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
