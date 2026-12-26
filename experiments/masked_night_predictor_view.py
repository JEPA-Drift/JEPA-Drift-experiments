"""A3 predictor-token views of the frozen CK1 encoders, one cell per run.

This is a post hoc diagnostic on the already screened world 0, not a confirmation. It was
declared after the CK2 results and the A3 encoder readouts, to ask whether the outputs or the
errors of the masked predictor carry drift signal that those readouts miss. PREDICTOR and
RESIDUAL are the only views, and no other variant is tried.

CLI: python -m experiments.masked_night_predictor_view --cell CELL --device DEVICE
     --ck1-csv CSV --ck1-checkpoint-dir DIR --output CSV --heldout CSV [--smoke]
Inputs and their verification are those of CK2 and A3. Nothing is trained or overwritten, and
an unavailable device raises. Both tables are computed before either is published.

Masks: consecutive whole groups and private columns in declared order, with the target counts
of the CK1 recipe, wrapping until every column is a target. Nothing is drawn. Each column is
read under the first mask that targets it, and every arm and row uses the same masks.

Views, each reduced to 8 dimensions by the TOKEN_PCA rule on unlabelled PRETRAIN rows:
PREDICTOR is the predictor output of every column, 8 values each, before any value head.
RESIDUAL is prediction minus training target: the EMA teacher latent for both JEPA arms, and the
normalized value, after the value head, for RECONSTRUCTION. A column never reaches its own
PREDICTOR output, but the projection mixes columns, and RESIDUAL contains the column by design.

Arms: the A3 encoders, where the views of FROZEN_RANDOM come from the whole initial JEPA, whose
online encoder must equal the CK1 frozen state; its state_sha256 covers that whole model.
MASKED_RIDGE is refitted, must match its CK1 digest, and covers the 48 grouped columns only.

Tables: those of A3, with the view in the readout column. The MEAN and TOKEN_PCA ARM rows repeat
A3 on the same device and versions, except setup_sha256, which covers the new pairs. Views
follow fit_status, as TOKEN_PCA does. MASKED_RIDGE has no TOKEN_PCA row to be contrasted with.
Rows are dependent, and intervals condition on one world and one fit per arm.
"""
import argparse
import json
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments.masked_night_checkpoint_ablation import FINAL_EPOCH, NO_SELECTION, SELECTED
from experiments.masked_night_data import (
    DIAG, NONLINEAR_SHARED, OBS_DIM, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_jepa import ALL_COLUMNS, MaskedJEPA
from experiments.masked_night_linear import MASKED_RIDGE
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, MaskedReconstruction, array_sha256,
    initial_generator, state_sha256)
from experiments.masked_night_tokens import ColumnMask
from experiments.masked_night_train import COMPLETE, _chunks, _inputs, resolve_device

PREDICTOR, RESIDUAL = "PREDICTOR", "RESIDUAL"
VIEWS = (PREDICTOR, RESIDUAL)
ARMS = (*a3.ENCODERS, (NO_SELECTION, MASKED_RIDGE))
PAIRS = (
    *((((label, view), arm), ((label, a3.TOKEN_PCA), arm))
      for label, arm in a3.ENCODERS for view in VIEWS),
    *((((label, RESIDUAL), arm), ((label, PREDICTOR), arm)) for label, arm in ARMS),
    *((((label, view), JEPA), ((reference, view), arm))
      for view in VIEWS for label in (SELECTED, FINAL_EPOCH)
      for reference, arm in (
          (NO_SELECTION, FROZEN_RANDOM), (label, SHUFFLED_JEPA), (SELECTED, RECONSTRUCTION),
          (NO_SELECTION, MASKED_RIDGE))))


def covering_masks(config):
    """Fixed masks with the target counts of the recipe that together target every column."""
    n_groups = config.n_grouped_target // len(config.groups[0])
    sources = (config.groups, n_groups), (config.private_columns, config.n_private_target)
    masks = []
    for step in range(max(-(-len(source) // n) for source, n in sources)):
        taken = [np.take(source, range(step * n, (step + 1) * n), axis=0, mode="wrap").ravel()
                 for source, n in sources]
        target = np.sort(np.concatenate(taken))
        masks.append(ColumnMask(np.setdiff1d(np.arange(OBS_DIM), target), target, config))
    return tuple(masks)


@torch.no_grad()
def column_views(model, normalizer, rows, device, masks):
    """Flat PREDICTOR and RESIDUAL of every column, the earliest mask being written last."""
    parts = []
    for values, missing in _chunks(*_inputs(normalizer, rows, device), r0.ROW_BATCH):
        outputs = values.new_empty(*values.shape, e0.LATENT_DIM)
        for mask in reversed(masks):
            latents = model.online(values, missing, mask.context)
            queries = model.online.tokenizer.column_identity(mask.target)
            target = torch.as_tensor(mask.target, device=values.device)
            outputs[:, target] = model.predictor(latents, queries)
        if isinstance(model, MaskedReconstruction):
            residual = model.value_head(outputs).squeeze(-1) - values
        else:
            residual = outputs - model.teacher(values, missing, ALL_COLUMNS)
        parts.append((outputs.flatten(1), residual.flatten(1)))
    return tuple(torch.cat(side).cpu().numpy() for side in zip(*parts))


def ridge_views(encoder, rows):
    """Ridge forecasts of the grouped columns and their errors, in standardized units."""
    forecast, columns = encoder.forecast(rows), np.concatenate(encoder.groups)
    return forecast, forecast - ((rows - encoder.mean) * encoder.gain)[:, columns]


def _source(label, arm, directory, expected, profile, pretrain, device):
    """View function and state digest of one arm, once it reproduces its CK1 digest."""
    if arm == MASKED_RIDGE:
        encoder, fields, _ = a1._ridge(profile.recipe.mask, pretrain, profile.world_id)
        views, found = partial(ridge_views, encoder), fields["state_sha256"]
        state = found
    else:
        _, checkpoint, model = e0.load_private_arm(directory / label, arm, device=device)
        owner, masks = model, covering_masks(profile.recipe.mask)
        if arm == FROZEN_RANDOM:
            initial = initial_generator(e0.SEED, profile.world_id)
            model = MaskedJEPA(initial, **checkpoint.architecture)
            model = model.requires_grad_(False).eval().to(device)
            owner = model.online
        found, state = state_sha256(owner.state_dict()), state_sha256(model.state_dict())
        views = partial(
            column_views, model, checkpoint.normalizer, device=device, masks=masks)
    if found != expected:
        raise ValueError(f"{label} {arm} state does not match the CK1 table")
    return views, state


def _project(views, pretrain):
    """Encode function of each view under its PRETRAIN projection, sharing one model pass."""
    fitted, held = [a3.fit_token_pca(found) for found in views(pretrain)], {}

    def encode(view, rows):
        """One projected view, holding the other one until the same rows ask for it."""
        key = array_sha256(rows)
        if (view, key) not in held:
            # ponytail: holds one 8-d view of every screened row, about 31 MB per PRIMARY arm.
            for name, found, (center, basis) in zip(VIEWS, views(rows), fitted):
                held[name, key] = (found - center) @ basis
        return held.pop((view, key))

    return {view: partial(encode, view) for view in VIEWS}


def load_views(table, directory, profile, pretrain, device):
    """{((checkpoint, view), arm): (status, fields, encode)} of the verified arms."""
    found, tabled = {}, table.set_index(["checkpoint", "arm"])
    for label, arm in ARMS:
        row, encode = tabled.loc[(label, arm), :], {}
        status, state = row["fit_status"], row["state_sha256"]
        if status == COMPLETE:
            views, state = _source(
                label, arm, Path(directory), state, profile, pretrain, device)
            encode = _project(views, pretrain)
        fields = {"dim": e0.LATENT_DIM, "state_sha256": state}
        for view in VIEWS:
            found[(label, view), arm] = status, fields, encode.get(view)
    return found


def run_information(cell, study, csv, directory, *, device):
    """I0 diagnostic of the A3 readouts and both views; returns table, setup and encoders."""
    device, profile = resolve_device(device), study.profile
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    ck1_table, identity = ck2.load_ck1(csv, directory, cell, profile, pretrain)
    encoders = {**a3.load_encoders(ck1_table, directory, pretrain, device),
                **load_views(ck1_table, directory, profile, pretrain, device)}
    diag = i0.draw_diag(y0.make_concept(world, y0.KL_TARGETS[0]), study.n_diag)
    folds, fits = i0.assign_folds(world, study.n_diag), {}
    for (owner, arm), (status, _, encode) in encoders.items():
        fit = i0.CrossFit(status)
        if encode is not None:
            fit = i0.cross_fit(encode(diag.x), diag.y, diag.score, folds)
        fits[owner, arm] = fit
        print(f"{owner} {arm} status={fit.status}", flush=True)
    described = {key: fields for key, (_, fields, _) in encoders.items()}
    masks = [mask.target.tolist() for mask in covering_masks(profile.recipe.mask)]
    setup = {**i0.setup_payload(study), "arms": tuple(encoders), "references": PAIRS,
             "masks": masks}
    identity = {
        **identity, "device": str(device), "role": DIAG, "replicate": i0.DIAG_REPLICATE,
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "n_diag": study.n_diag, "n_positive": int(diag.y.sum()), "n_folds": i0.N_FOLDS,
        "diag_x_sha256": array_sha256(diag.x), "diag_y_sha256": array_sha256(diag.y),
        "folds_sha256": array_sha256(folds)}
    rows = [{**identity, **row} for row in ck2.report(diag, fits, described, PAIRS)]
    table = pd.DataFrame(rows, columns=list(ck2.COLUMNS))
    return a3._split(table, "checkpoint"), setup, encoders


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="A3 predictor views of the frozen CK1 encoders")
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
            (args.heldout, a3._split(heldout, "mode"), heldout_setup)):
        digest = e0.publish(found, path)
        print(f"setup={json.dumps(payload, sort_keys=True)}")
        print(f"{path} rows={len(found)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
