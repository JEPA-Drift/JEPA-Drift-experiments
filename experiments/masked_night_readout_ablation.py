"""A3 readout intervention on the frozen CK1 encoders, one cell per run.

This is a post hoc diagnostic on the already screened world 0, not a confirmation. It was
declared after the CK2 results, to ask whether local score is missing from the column latents
or lost by mean pooling. A TOKEN_PCA gain points to a pooling loss. No gain does not show that
the latents lack the score, only that their first principal components do not expose more.

CLI: python -m experiments.masked_night_readout_ablation --cell CELL --device DEVICE
     --ck1-csv CSV --ck1-checkpoint-dir DIR --output CSV --heldout CSV [--smoke]
Inputs and their verification are those of CK2. Nothing is trained or overwritten, and an
unavailable device raises. Both tables are computed before either is published.

Readouts, both 8-dimensional: MEAN is the CK1 encode, the mean of the 64 column latents.
TOKEN_PCA is the first principal components of the 512 concatenated column latents, centred,
unscaled and signed so that the largest loading is positive. It is fitted once per encoder on
the unshuffled PRETRAIN rows without labels, before any DIAG, NORM, CAL, HOLD or ALT draw.
No readout or dimension is chosen from results.

Tables: the CK2 rows and the CK1 held-out rows of both readouts, with the contrasts of PAIRS.
The MEAN ARM rows repeat CK2 and CK1 on the same device and versions, except setup_sha256, which
covers the new pairs. state_sha256 is the encoder state for both readouts. RECONSTRUCTION exists
at SELECTED only and is the reference of both JEPA checkpoints. MEAN follows the CK1 status,
which rejects a collapsed pooled embedding. TOKEN_PCA follows fit_status, which does not, since
column latents can vary when their mean does not.

Out of scope: a predictor-token view, which needs a mask convention for fully observed rows,
REG against no-REG fits, and other dimensions.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_checkpoint_ablation import FINAL_EPOCH, NO_SELECTION, SELECTED
from experiments.masked_night_data import (
    DIAG, NONLINEAR_SHARED, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_jepa import ALL_COLUMNS
from experiments.masked_night_linear import _principal
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_train import COMPLETE, _chunks, _inputs, resolve_device

MEAN, TOKEN_PCA = "MEAN", "TOKEN_PCA"
ENCODERS = (
    (SELECTED, JEPA), (FINAL_EPOCH, JEPA), (SELECTED, RECONSTRUCTION),
    (SELECTED, SHUFFLED_JEPA), (FINAL_EPOCH, SHUFFLED_JEPA), (NO_SELECTION, FROZEN_RANDOM))
PAIRS = (
    *((((label, TOKEN_PCA), arm), ((label, MEAN), arm)) for label, arm in ENCODERS),
    *((((label, TOKEN_PCA), JEPA), ((reference, TOKEN_PCA), arm))
      for label in (SELECTED, FINAL_EPOCH)
      for reference, arm in ((label, SHUFFLED_JEPA), (SELECTED, RECONSTRUCTION))),
    (((FINAL_EPOCH, TOKEN_PCA), JEPA), ((SELECTED, TOKEN_PCA), JEPA)))


@torch.no_grad()
def column_latents(model, normalizer, rows, device):
    """Concatenated online latents (n, 512) of all columns, in the row batches of R0."""
    encoder = getattr(model, "online", model)
    chunks = _chunks(*_inputs(normalizer, rows, device), r0.ROW_BATCH)
    parts = [encoder(*chunk, ALL_COLUMNS).flatten(1) for chunk in chunks]
    return torch.cat(parts).cpu().numpy()


def fit_token_pca(latents):
    """PRETRAIN centre (512,) and sign-fixed unscaled loadings (512, 8) of column latents."""
    latents = np.asarray(latents, dtype=np.float64)
    center = latents.mean(axis=0)
    return center, _principal(latents - center, e0.LATENT_DIM, 0.0)[0]


def _token_pca(arm, directory, pretrain, device):
    """Encode function of one verified encoder under its frozen PRETRAIN projection."""
    # ponytail: loads the state twice, since r0._restore only returns the pooled encode.
    _, checkpoint, model = e0.load_private_arm(directory, arm, device=device)
    normalizer = checkpoint.normalizer
    center, basis = fit_token_pca(column_latents(model, normalizer, pretrain, device))
    return lambda rows: (column_latents(model, normalizer, rows, device) - center) @ basis


def load_encoders(table, directory, pretrain, device):
    """{((checkpoint, readout), arm): (status, fields, encode)} of the verified encoders."""
    found, tabled = {}, table.set_index(["checkpoint", "arm"])
    for label, arm in ENCODERS:
        row, owner, encode = tabled.loc[(label, arm), :], Path(directory) / label, {}
        state = row["state_sha256"]
        if isinstance(state, str):
            encode[MEAN] = r0._restore(arm, owner, pretrain, state, device)
            encode[TOKEN_PCA] = _token_pca(arm, owner, pretrain, device)
        for readout, status in ((MEAN, row["status"]), (TOKEN_PCA, row["fit_status"])):
            fields = {"dim": e0.LATENT_DIM, "state_sha256": state}
            accepted = encode.get(readout) if status == COMPLETE else None
            found[(label, readout), arm] = status, fields, accepted
    return found


def _split(table, name):
    """Split the (checkpoint, readout) entries of a column and of its reference column."""
    for prefix in ("", "reference_"):
        at, owners = table.columns.get_loc(prefix + name), table.pop(prefix + name)
        table.insert(at, prefix + "checkpoint", owners.str[0])
        table.insert(at + 1, prefix + "readout", owners.str[1])
    return table


def run_information(cell, study, csv, directory, *, device):
    """I0 diagnostic of both readouts; returns the table, setup payload and encoders."""
    device, profile = resolve_device(device), study.profile
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    ck1_table, identity = ck2.load_ck1(csv, directory, cell, profile, pretrain)
    encoders = load_encoders(ck1_table, directory, pretrain, device)
    diag = i0.draw_diag(y0.make_concept(world, y0.KL_TARGETS[0]), study.n_diag)
    folds, fits = i0.assign_folds(world, study.n_diag), {}
    for (owner, arm), (status, _, encode) in encoders.items():
        fit = i0.CrossFit(status)
        if encode is not None:
            fit = i0.cross_fit(encode(diag.x), diag.y, diag.score, folds)
        fits[owner, arm] = fit
        print(f"{owner} {arm} status={fit.status}", flush=True)
    described = {key: fields for key, (_, fields, _) in encoders.items()}
    setup = {**i0.setup_payload(study), "arms": ENCODERS, "references": PAIRS}
    identity = {
        **identity, "device": str(device), "role": DIAG, "replicate": i0.DIAG_REPLICATE,
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "n_diag": study.n_diag, "n_positive": int(diag.y.sum()), "n_folds": i0.N_FOLDS,
        "diag_x_sha256": array_sha256(diag.x), "diag_y_sha256": array_sha256(diag.y),
        "folds_sha256": array_sha256(folds)}
    rows = [{**identity, **row} for row in ck2.report(diag, fits, described, PAIRS)]
    table = pd.DataFrame(rows, columns=list(ck2.COLUMNS))
    return _split(table, "checkpoint"), setup, encoders


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="A3 readouts of the frozen CK1 encoders")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--ck1-csv", type=Path, required=True, help="published CK1 PRE_DEV table")
    parser.add_argument("--ck1-checkpoint-dir", type=Path, required=True,
                        help="private CK1 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new information CSV path")
    parser.add_argument("--heldout", type=Path, required=True, help="new held-out CSV path")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    if args.output.resolve() == args.heldout.resolve():
        parser.error("--output and --heldout must differ")
    for path in (args.output, args.heldout):
        e0._check_new(path)
    study, screen = (i0.SMOKE, r0.SMOKE) if args.smoke else (i0.PRIMARY, r0.PRIMARY)
    table, setup, encoders = run_information(
        args.cell, study, args.ck1_csv, args.ck1_checkpoint_dir, device=args.device)
    heldout, heldout_setup = a1.run_heldout(
        args.cell, screen, encoders, device=args.device, pairs=PAIRS)
    print(f"torch={torch.__version__} numpy={np.__version__}")
    for path, found, payload in (
            (args.output, table, setup),
            (args.heldout, _split(heldout, "mode"), heldout_setup)):
        digest = e0.publish(found, path)
        print(f"setup={json.dumps(payload, sort_keys=True)}")
        print(f"{path} rows={len(found)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
