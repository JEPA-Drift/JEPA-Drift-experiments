"""E0 first representation screen for the masked-night experiments, one world per invocation.

CLI: python -m experiments.masked_night_run --cell CELL --device DEVICE --output CSV
     [--checkpoint-dir DIR] [--smoke]
Exit status is 0 for a published table, 130 for a published table cut short by an interrupt,
and nonzero without a table for any error. Parent directories must exist and nothing is
overwritten. An unavailable device raises; --smoke accepts cpu only.

Cells: LINEAR_SHARED and NONLINEAR_SHARED at SEED and world_id 0 observe the same source draws,
the second through an invertible coordinatewise map. They are one paired source world and not
two independent replicates. Smoke has its own world_id, because a smaller sample of a primary
world would be a prefix of its rows.

Table: one row per arm and role, PRE_DEV or NORM, describing frozen embeddings. NORM is never
used to fit or select, and HEAD, CAL, HOLD and ALT rows are never drawn. The selected, first
and last objective columns fill PRE_DEV rows only. They are in loss_units and follow the scale
within one arm. They do not compare arms, and ranks and variances do not measure detection.

Status: fit_status is the J1 or A0 outcome, or NOT_RUN after an interrupt. status repeats it,
or is COLLAPSED_EMBEDDING when no covariance eigenvalue exceeds the J1 VARIANCE_FLOOR. A metric
that does not exist is NaN.

Digests: recipe_sha256 covers recipe_payload and is equal for both cells of a profile. Wall
time is left out of the CSV so that an exact rerun can reproduce its SHA-256.

Private directory, mode 0700: ARM.pt per accepted A0 arm, written by J1 save_checkpoint, then
manifest.json, written last, so a directory without it is incomplete. load_private_arm checks
the file digest and returns the identity with the model. Linear controls are not stored: refit
them on PRETRAIN and compare state_sha256.
"""
import argparse
import hashlib
import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments.masked_night_data import (
    LINEAR_SHARED, NONLINEAR_SHARED, NORM, OBS_DIM, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_jepa import MaskedJEPA
from experiments.masked_night_linear import (
    MASKED_RIDGE, PCA, RAW, fit_masked_ridge, fit_pca, fit_raw)
from experiments.masked_night_reconstruction import ARMS as LEARNED_ARMS
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, OBJECTIVES, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256, fit_arm,
    restore_arm)
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, Recipe, embedding_rank, extract, load_checkpoint,
    resolve_device, save_checkpoint)
from jepadrift.pipelines import save_fair_csv

SEED, RIDGE = 20261225, 0.1
CELLS, EVAL_ROLES = (LINEAR_SHARED, NONLINEAR_SHARED), (PRE_DEV, NORM)
ARCHITECTURE = dict(MaskedJEPA.__init__.__kwdefaults__)
LATENT_DIM = ARCHITECTURE["latent"]
NOT_RUN, COLLAPSED_EMBEDDING = "NOT_RUN", "COLLAPSED_EMBEDDING"
MANIFEST = "manifest.json"

CONTROLS = {
    JEPA: ("PRIMARY", "EMA_TEACHER_LATENT"),
    RECONSTRUCTION: ("MATCHED_OBJECTIVE", "STANDARDIZED_RAW_VALUE"),
    SHUFFLED_JEPA: ("SHUFFLED_PRETRAIN", "EMA_TEACHER_LATENT"),
    FROZEN_RANDOM: ("INITIAL_WEIGHTS", "NOT_APPLICABLE"),
    PCA: ("LINEAR_COMPRESSION", "NOT_APPLICABLE"),
    MASKED_RIDGE: ("LINEAR_MASKED_PREDICTION", "NOT_APPLICABLE"),
    RAW: ("STANDARDIZED_INPUT", "NOT_APPLICABLE")}
ARMS = tuple(CONTROLS)
ARM_OBJECTIVES = {
    **OBJECTIVES,
    PCA: "variance of standardized PRETRAIN columns",
    MASKED_RIDGE: "ridge forecast of each PRETRAIN group from its complement",
    RAW: "none, PRETRAIN standardization only"}
COLUMNS = (
    "profile", "cell", "seed", "world_id", "arm", "control", "dim", "role", "n_rows", "status",
    "fit_status", "objective", "loss_units", "n_pretrain", "batch_size", "max_epochs", "updates",
    "budget_updates", "epochs_scored", "ridge", "fit_rank", "selected_epoch", "selected_mse",
    "selected_target_variance", "selected_prediction_variance", "selected_skill",
    "first_target_variance", "last_target_variance", "last_mse", "embedding_rank",
    "effective_rank", "variance_min", "variance_mean", "variance_max", "device",
    "recipe_sha256", "pretrain_sha256", "fitted_pretrain_sha256", "rows_sha256",
    "initial_encoder_sha256", "state_sha256", "embedding_sha256")


@dataclass(frozen=True)
class Profile:
    """World identity and sample sizes shared by both cells of one run type."""
    name: str
    world_id: int
    recipe: Recipe
    n_norm: int


PRIMARY = Profile("PRIMARY", 0, Recipe(), 2048)
SMOKE = Profile("SMOKE", 990001, Recipe(
    n_pretrain=64, n_pre_dev=32, batch_size=16, epochs=2, n_dev_masks=2), 32)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def recipe_payload(profile):
    """Fit and evaluation settings shared by both cells of a profile, as JSON types."""
    return {"recipe": asdict(profile.recipe), "architecture": ARCHITECTURE,
            "n_norm": profile.n_norm, "dim": LATENT_DIM, "ridge": RIDGE, "arms": ARMS}


def _learned(arm, rows, profile, device):
    recipe = profile.recipe
    result = fit_arm(arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN,
                     pre_dev_role=PRE_DEV, seed=SEED, world_id=profile.world_id,
                     recipe=recipe, architecture=ARCHITECTURE, device=device)
    fit, digests = result.fit, result.digests
    fields = {"fit_status": fit.status, "updates": fit.updates, "budget_updates": fit.budget,
              "selected_epoch": result.selected_epoch,
              "fitted_pretrain_sha256": digests["fitted_pretrain"],
              "initial_encoder_sha256": digests["initial_encoder"],
              "state_sha256": digests["checkpoint"]}
    if fit.budget:
        fields.update(batch_size=recipe.batch_size, max_epochs=recipe.epochs,
                      epochs_scored=len(fit.scores))
    if fit.checkpoint is None:
        return result, fields, None
    model = restore_arm(arm, fit.checkpoint, device=device)
    return result, fields, lambda x: extract(model, fit.checkpoint.normalizer, x)


def _linear(arm, pretrain):
    if arm == RAW:
        encoder = fit_raw(pretrain, PRETRAIN)
    elif arm == PCA:
        encoder = fit_pca(pretrain, PRETRAIN, LATENT_DIM)
    else:
        encoder = fit_masked_ridge(pretrain, PRETRAIN, LATENT_DIM, ridge=RIDGE)
    state = "".join(map(array_sha256, (encoder.mean, encoder.gain, encoder.weights)))
    fields = {"fit_status": COMPLETE, "updates": 0, "budget_updates": 0, "ridge": encoder.ridge,
              "fit_rank": encoder.rank, "fitted_pretrain_sha256": array_sha256(pretrain),
              "state_sha256": _sha256(state.encode())}
    return fields, encoder.transform


def _score_fields(fit):
    if not fit.scores:
        return {}
    first, last = fit.scores[0], fit.scores[-1]
    fields = {"first_target_variance": first.target_variance,
              "last_target_variance": last.target_variance, "last_mse": last.mse}
    if fit.checkpoint is not None:
        chosen = fit.scores[fit.checkpoint.epoch - 1]
        fields.update(selected_mse=chosen.mse, selected_target_variance=chosen.target_variance,
                      selected_prediction_variance=chosen.prediction_variance,
                      selected_skill=chosen.skill)
    return fields


def _embedding_fields(embedding):
    rank, effective_rank = embedding_rank(embedding)
    variance = np.asarray(embedding, dtype=np.float64).var(axis=0)
    return {"status": COMPLETE if rank else COLLAPSED_EMBEDDING, "embedding_rank": rank,
            "effective_rank": effective_rank if rank else None,
            "variance_min": variance.min(), "variance_mean": variance.mean(),
            "variance_max": variance.max(), "embedding_sha256": array_sha256(embedding)}


def run_cell(cell, profile, *, device):
    """Fit and describe every arm of one cell; returns the table, A0 results and identity."""
    if cell not in CELLS:
        raise ValueError(f"unknown cell {cell!r}, expected one of {CELLS}")
    device, recipe = resolve_device(device), profile.recipe
    world = make_world(SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    sizes = {PRETRAIN: recipe.n_pretrain, PRE_DEV: recipe.n_pre_dev, NORM: profile.n_norm}
    rows = {role: sample_rows(world, role, n) for role, n in sizes.items()}
    digests = {role: array_sha256(x) for role, x in rows.items()}
    payload = recipe_payload(profile)
    identity = {"profile": profile.name, "cell": cell, "seed": SEED,
                "world_id": profile.world_id, "device": str(device),
                "recipe_sha256": _sha256(json.dumps(payload, sort_keys=True).encode())}
    table, results, interrupted = [], {}, False
    for arm in ARMS:
        started, scores, encode = time.perf_counter(), {}, None
        if interrupted:
            fields = {"fit_status": NOT_RUN}
        elif arm in LEARNED_ARMS:
            results[arm], fields, encode = _learned(arm, rows, profile, device)
            scores = _score_fields(results[arm].fit)
            interrupted = fields["fit_status"] == INCOMPLETE_INTERRUPTED
        else:
            fields, encode = _linear(arm, rows[PRETRAIN])
        control, loss_units = CONTROLS[arm]
        for role in EVAL_ROLES:
            measured = {"status": fields["fit_status"]}
            if encode is not None:
                measured = _embedding_fields(encode(rows[role]))
            table.append({
                **identity, "arm": arm, "control": control, "loss_units": loss_units,
                "objective": ARM_OBJECTIVES[arm], "dim": OBS_DIM if arm == RAW else LATENT_DIM,
                "role": role, "n_rows": sizes[role], "n_pretrain": recipe.n_pretrain,
                "pretrain_sha256": digests[PRETRAIN], "rows_sha256": digests[role],
                **fields, **(scores if role == PRE_DEV else {}), **measured})
        print(f"{arm} fit={fields['fit_status']} status={measured['status']} "
              f"seconds={time.perf_counter() - started:.1f}", flush=True)
    sets = {role: {"n": sizes[role], "sha256": digests[role]} for role in sizes}
    versions = {"torch": str(torch.__version__), "numpy": np.__version__}
    manifest = {**identity, **payload, "sets": sets, "versions": versions}
    return pd.DataFrame(table, columns=list(COLUMNS)), results, manifest


def _check_new(path):
    if os.path.lexists(path):
        raise FileExistsError(f"refusing to overwrite {path}")
    if not path.parent.is_dir():
        raise FileNotFoundError(f"parent directory of {path} does not exist")


def _save_checkpoints(directory, results, manifest):
    directory.mkdir(mode=0o700)
    learned = {}
    for arm, result in results.items():
        fit = result.fit
        learned[arm] = {"status": fit.status, "objective": result.objective,
                        "selected_epoch": result.selected_epoch, "updates": fit.updates,
                        "budget_updates": fit.budget, "wall_seconds": fit.wall_seconds,
                        "digests": result.digests}
        if fit.checkpoint is not None:
            path = directory / f"{arm}.pt"
            save_checkpoint(fit.checkpoint, path)
            learned[arm].update(file=path.name, file_sha256=_sha256(path.read_bytes()))
    with open(directory / MANIFEST, "x") as file:
        json.dump({**manifest, "learned": learned}, file, indent=2, sort_keys=True)


def publish(table, output, *, checkpoint_dir=None, results=None, manifest=None):
    """Publish the CSV exclusively, after any private directory; returns its SHA-256."""
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".e0-") as staging:
        staged = Path(staging) / output.name
        save_fair_csv(table, staged)
        digest = _sha256(staged.read_bytes())
        if checkpoint_dir is not None:
            _save_checkpoints(checkpoint_dir, results,
                              {**manifest, "csv": output.name, "csv_sha256": digest})
        os.link(staged, output)
    return digest


def load_private_arm(directory, arm, *, device="cpu"):
    """Verified (identity, checkpoint, frozen model) of one retained arm for R0 and Y1."""
    directory = Path(directory)
    manifest = json.loads((directory / MANIFEST).read_text())
    record = manifest.pop("learned").get(arm, {"status": NOT_RUN})
    if "file" not in record:
        raise ValueError(f"no accepted {arm} checkpoint, fit status {record['status']}")
    path = directory / record["file"]
    if _sha256(path.read_bytes()) != record["file_sha256"]:
        raise ValueError(f"{path} does not match its manifest digest")
    checkpoint = load_checkpoint(path)
    identity = {**manifest, "arm": arm, **record}
    return identity, checkpoint, restore_arm(arm, checkpoint, device=device)


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="E0 representation screen of one cell")
    parser.add_argument("--cell", choices=CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--checkpoint-dir", type=Path, help="new private directory")
    parser.add_argument("--smoke", action="store_true", help="small CPU run on a fresh world")
    args = parser.parse_args(argv)
    if args.smoke and args.device != "cpu":
        parser.error("--smoke requires --device cpu")
    for path in filter(None, (args.output, args.checkpoint_dir)):
        _check_new(path)
    table, results, manifest = run_cell(
        args.cell, SMOKE if args.smoke else PRIMARY, device=args.device)
    digest = publish(table, args.output, checkpoint_dir=args.checkpoint_dir, results=results,
                     manifest=manifest)
    print(f"{args.output} rows={len(table)} csv_sha256={digest} "
          f"recipe_sha256={manifest['recipe_sha256']}")
    return 130 if (table["fit_status"] == INCOMPLETE_INTERRUPTED).any() else 0


if __name__ == "__main__":
    raise SystemExit(main())
