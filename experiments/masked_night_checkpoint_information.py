"""CK2 local-score information of the CK1 encoders, one cell per run.

This is a post hoc diagnostic on the already screened world 0, not a confirmation. It was
declared after CK1 had shown that the final-epoch encoders monitor very differently from the
selected ones.

CLI: python -m experiments.masked_night_checkpoint_information --cell CELL --device DEVICE
     --ck1-csv CSV --ck1-checkpoint-dir DIR --output CSV [--smoke]
Exit status is 0 for a published table and nonzero without a table for any error. The output
parent must exist, nothing is overwritten and an unavailable device raises.

Input: the CK1 PRE_DEV table and private directory of the same cell and profile. The table must
match the digest in the CK1 manifest, and each restored state must match its table digest.

Measurement: DIAG rows, labels, folds, ridge class, analytic controls and standard errors are
those of I0, and so are their limits. The rows are the I0 rows, so both tables are dependent.

Table: the I0 rows with checkpoint and reference_checkpoint. A CONTRAST row is (checkpoint, arm)
minus (reference_checkpoint, reference_arm) on shared rows, over the CK1 pairs. RECONSTRUCTION
exists at SELECTED only and is the reference of both JEPA checkpoints. An unusable encoder keeps
its row with a status, and its contrasts are PAIR_UNUSABLE.
"""
import argparse
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_information as i0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    DIAG, NONLINEAR_SHARED, OBS_DIM, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import resolve_device

_RENAMED = {"e0_recipe_sha256": "recipe_sha256", "e0_csv_sha256": "ck1_csv_sha256"}
COLUMNS = ("checkpoint", "reference_checkpoint", *(
    _RENAMED.get(name, name) for name in i0.COLUMNS))


def load_ck1(csv, directory, cell, profile, pretrain):
    """Verified CK1 PRE_DEV table and its identity; any identity or digest mismatch raises."""
    data, payload = Path(csv).read_bytes(), json.dumps(e0.recipe_payload(profile), sort_keys=True)
    digest = e0._sha256(data)
    manifest = json.loads((Path(directory) / e0.MANIFEST).read_text())
    if manifest.get("output_sha256") != digest:
        raise ValueError(f"{csv} does not match the CK1 manifest")
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    identity = {"profile": profile.name, "cell": cell, "seed": e0.SEED,
                "world_id": profile.world_id, "role": PRE_DEV,
                "recipe_sha256": e0._sha256(payload.encode()),
                "pretrain_sha256": array_sha256(pretrain)}
    for name, value in identity.items():
        if set(table[name]) != {value}:
            raise ValueError(f"CK1 table {name} does not match {value!r}")
    return table, {**identity, "ck1_csv_sha256": digest}


def report(diag, fits, described, pairs=ck.PAIRS):
    """I0 CONTROL, ARM and CONTRAST rows of every (checkpoint, arm) on the same DIAG rows."""
    rows = [row for row in i0.report(diag, {}, {}) if row["record"] == i0.CONTROL]
    for (label, arm), fit in fits.items():
        found = i0.report(diag, {arm: fit}, {arm: described[label, arm]})
        rows.extend({**row, "checkpoint": label} for row in found if row["record"] == i0.ARM)
    # ponytail: i0.report only contrasts JEPA with a reference, so each pair borrows two slots.
    for left, right in pairs:
        slots = {JEPA: fits[left], RECONSTRUCTION: fits[right]}
        found = i0.report(diag, slots, dict.fromkeys(slots, {}))
        row = next(row for row in found if row.get("reference_arm") == RECONSTRUCTION)
        (label, arm), (reference_label, reference_arm) = left, right
        rows.append({**row, "checkpoint": label, "arm": arm,
                     "reference_checkpoint": reference_label, "reference_arm": reference_arm})
    return rows


def run_cell(cell, study, csv, directory, *, device):
    """Diagnose every frozen CK1 encoder of one cell; returns the table and setup payload."""
    device, profile = resolve_device(device), study.profile
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    ck1_table, identity = load_ck1(csv, directory, cell, profile, pretrain)
    diag = i0.draw_diag(y0.make_concept(world, y0.KL_TARGETS[0]), study.n_diag)
    folds, fits, described = i0.assign_folds(world, study.n_diag), {}, {}
    for (label, arm), tabled in ck1_table.groupby(["checkpoint", "arm"], sort=False):
        described[label, arm] = {"dim": OBS_DIM if arm == RAW else e0.LATENT_DIM,
                                 "state_sha256": tabled["state_sha256"].iloc[0]}
        status, z = i0._represent(
            arm, tabled, Path(directory) / label, pretrain, diag.x, device)
        fit = i0.CrossFit(status)
        if z is not None:
            fit = i0.cross_fit(z, diag.y, diag.score, folds)
        fits[label, arm] = fit
        print(f"{label} {arm} status={fit.status}", flush=True)
    setup = {**i0.setup_payload(study), "references": ck.PAIRS}
    identity = {
        **identity, "device": str(device), "role": DIAG, "replicate": i0.DIAG_REPLICATE,
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "n_diag": study.n_diag, "n_positive": int(diag.y.sum()), "n_folds": i0.N_FOLDS,
        "diag_x_sha256": array_sha256(diag.x), "diag_y_sha256": array_sha256(diag.y),
        "folds_sha256": array_sha256(folds)}
    rows = [{**identity, **row} for row in report(diag, fits, described)]
    return pd.DataFrame(rows, columns=list(COLUMNS)), setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="CK2 score information of the CK1 encoders")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--ck1-csv", type=Path, required=True, help="published CK1 PRE_DEV table")
    parser.add_argument("--ck1-checkpoint-dir", type=Path, required=True,
                        help="private CK1 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(
        args.cell, i0.SMOKE if args.smoke else i0.PRIMARY, args.ck1_csv,
        args.ck1_checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
