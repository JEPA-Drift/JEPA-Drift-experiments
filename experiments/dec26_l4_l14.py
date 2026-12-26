"""L14 fixed epoch 40 against the best scale-normalized epoch on two new linear worlds.

A new algorithmic experiment, not a rerun of E0, CK1 or L02. One fit_jepa trajectory per world
supplies both rules. FINAL_EPOCH is the state after the complete budget, as in L02, and is kept
when finite even if its score is not viable. NORMALIZED_SKILL is the viable epoch with the
largest finite Score.skill = 1 - mse / target_variance, the earliest on an exact tie; a negative
skill is eligible. The raw-MSE rule inside fit_jepa still runs and its checkpoint is dropped.

Scale: one common factor on targets and predictions cancels in skill while both variances stay
above the absolute VARIANCE_FLOOR. Nothing else cancels. The teacher changes between epochs, so
skill can still rank epochs differently because the teacher semantics changed, for example by
spreading variance over fewer directions. A higher skill is not a better representation.

Splits: PRETRAIN replicate 0 fits, PRE_DEV replicate 1 selects and PRE_DEV replicate 2 assesses.
Assessment rows are drawn only after the budget completed and both states are fixed and hashed.
Every score uses the one fixed_masks set of the world. No other role is drawn.

Anisotropy: teacher covariance is row-centered within each masked target column, then averaged
over the target columns of a mask and over masks. teacher_variance is its trace / latent width
and reproduces target_variance. The participation ratio is trace^2 / sum(eigenvalue^2) and the
top share is the largest eigenvalue / trace; both are empty at or below VARIANCE_FLOOR.

Table: one EPOCH row per scored epoch on SELECTION, then one RULE row per rule and split.
fit_status is the fit_jepa outcome, so NO_VIABLE_CHECKPOINT still means a complete budget. status
is COMPLETE for a viable measurement, or names the nonviable measurement, the missing normalized
candidate or the incomplete budget. replay_mse_gap is restored minus logged SELECTION mse.

CLI: python -m experiments.dec26_l4_l14 --world-id {104,105} --device cuda[:index] --output CSV
Exit status is 0 for a published table and 130 for one cut short by an interrupt.
"""
import argparse
import json
import math
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.dec26_l4_l01 import FINAL_EPOCH, PROTOCOL, primary_recipe
from experiments.masked_night_data import (
    LINEAR_SHARED, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_jepa import ALL_COLUMNS
from experiments.masked_night_reconstruction import _cpu_state, array_sha256, state_sha256
from experiments.masked_night_tokens import fit_normalizer

WORLD_IDS, INIT_ID, SEED = (104, 105), 0, PROTOCOL.seed
NORMALIZED_SKILL = "NORMALIZED_SKILL"
RULES = (FINAL_EPOCH, NORMALIZED_SKILL)
SELECTION, ASSESSMENT = "SELECTION", "ASSESSMENT"
PRETRAIN_REPLICATE, REPLICATES = 0, {SELECTION: 1, ASSESSMENT: 2}
EPOCH, RULE = "EPOCH", "RULE"
NO_NORMALIZED_CANDIDATE = "NO_NORMALIZED_CANDIDATE"
NONFINITE_MEASUREMENT = "NONFINITE_MEASUREMENT"
DEGENERATE_TARGET, COLLAPSED_PREDICTION = "DEGENERATE_TARGET", "COLLAPSED_PREDICTION"
EIGENVALUES = tuple(f"teacher_eigenvalue_{i}" for i in range(1, e0.LATENT_DIM + 1))
COLUMNS = (
    "record", "rule", "split", "status", "fit_status", "cell", "seed", "world_id", "init_id",
    "role", "replicate", "n_rows", "rows_sha256", "pretrain_replicate", "n_pretrain",
    "pretrain_sha256", "n_masks", "masks_sha256", "recipe_sha256", "updates", "budget_updates",
    "epochs_scored", "budget_epochs", "epoch", "update", "mse", "target_variance",
    "prediction_variance", "skill", "embedding_rank", "effective_rank", "replay_mse_gap",
    "teacher_variance", "teacher_participation_ratio", "teacher_top_share", *EIGENVALUES,
    "state_sha256", "device")


def eligible(score):
    """Whether a score is viable with a finite skill; negative skill counts."""
    return score.viable and math.isfinite(score.skill)


class NormalizedSelector:
    """on_score observer that keeps one detached CPU copy of the best normalized epoch."""

    def __init__(self, normalizer):
        self.normalizer, self.skill, self.checkpoint = normalizer, -math.inf, None

    def __call__(self, score, model, updates):
        if eligible(score) and score.skill > self.skill:
            self.skill = score.skill
            self.checkpoint = j1.Checkpoint(
                score.epoch, updates, dict(e0.ARCHITECTURE), self.normalizer, _cpu_state(model))


def fit_rules(pretrain, selection, world_id, recipe, *, device):
    """Run one trajectory; returns its FitResult and {rule: Checkpoint or None}."""
    normalizer, finals = fit_normalizer(pretrain, PRETRAIN), []
    selector = NormalizedSelector(normalizer)
    fit = j1.fit_jepa(
        pretrain, selection, pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV, seed=SEED,
        world_id=world_id, recipe=recipe, architecture=e0.ARCHITECTURE, device=device,
        init_id=INIT_ID, on_score=selector,
        on_final=lambda model: finals.append(_cpu_state(model)))
    fit = replace(fit, checkpoint=None)
    if not finals:
        return fit, dict.fromkeys(RULES)
    final = j1.Checkpoint(
        fit.scores[-1].epoch, fit.updates, dict(e0.ARCHITECTURE), normalizer, finals[0])
    return fit, {FINAL_EPOCH: final, NORMALIZED_SKILL: selector.checkpoint}


@torch.no_grad()
def teacher_covariance(model, values, missing, masks, *, batch_size):
    """Mean (d, d) row-centered covariance over masked target columns, then over masks."""
    model.eval()
    parts = [model.teacher(*chunk, ALL_COLUMNS)
             for chunk in j1._chunks(values, missing, batch_size)]
    latents = torch.cat(parts).double()
    centered = latents - latents.mean(dim=0)
    columns = torch.einsum("nci,ncj->cij", centered, centered).cpu().numpy() / len(centered)
    return np.mean([columns[mask.target].mean(axis=0) for mask in masks], axis=0)


def anisotropy(covariance):
    """Teacher table fields; a nonfinite or degenerate covariance has no ratios."""
    variance = float(np.trace(covariance) / len(covariance))
    if not np.isfinite(covariance).all():
        return {"teacher_variance": variance}
    spectrum = np.linalg.eigvalsh(covariance)[::-1].clip(min=0.0)
    fields = {"teacher_variance": variance, **dict(zip(EIGENVALUES, spectrum.tolist()))}
    if variance > j1.VARIANCE_FLOOR:
        trace = spectrum.sum()
        fields["teacher_participation_ratio"] = float(trace ** 2 / (spectrum ** 2).sum())
        fields["teacher_top_share"] = float(spectrum[0] / trace)
    return fields


def _status(score):
    if eligible(score):
        return j1.COMPLETE
    if score.viable or not j1._finite_score(score):
        return NONFINITE_MEASUREMENT
    return DEGENERATE_TARGET if score.degenerate_constant else COLLAPSED_PREDICTION


def _score_fields(score):
    return {"status": _status(score), "epoch": score.epoch, "mse": score.mse,
            "target_variance": score.target_variance,
            "prediction_variance": score.prediction_variance, "skill": score.skill,
            "embedding_rank": score.rank, "effective_rank": score.effective_rank}


def _measure(checkpoint, x, masks, *, batch_size, device):
    model = j1.restore(checkpoint, device=device)
    inputs = j1._inputs(checkpoint.normalizer, x, device)
    score = j1.score_checkpoint(
        model, *inputs, masks, epoch=checkpoint.epoch, batch_size=batch_size)
    covariance = teacher_covariance(model, *inputs, masks, batch_size=batch_size)
    return {"update": checkpoint.update, **_score_fields(score), **anisotropy(covariance)}


def _split_fields(split, rows):
    """Identity of one PRE_DEV split; an undrawn split has zero rows and no digest."""
    return {"split": split, "role": PRE_DEV, "replicate": REPLICATES[split],
            "n_rows": 0 if rows is None else len(rows),
            "rows_sha256": None if rows is None else array_sha256(rows)}


def compare(world_id, recipe, *, device):
    """Table of both rules from one fit of one linear world; main fixes the production inputs."""
    device, world = j1.resolve_device(device), make_world(SEED, world_id)
    masks = j1.fixed_masks(recipe, SEED, world_id)
    pretrain = sample_rows(world, PRETRAIN, recipe.n_pretrain, replicate=PRETRAIN_REPLICATE)
    rows = {SELECTION: sample_rows(
        world, PRE_DEV, recipe.n_pre_dev, replicate=REPLICATES[SELECTION])}
    fit, retained = fit_rules(pretrain, rows[SELECTION], world_id, recipe, device=device)
    digests = {rule: kept and state_sha256(kept.state) for rule, kept in retained.items()}
    complete = retained[FINAL_EPOCH] is not None
    if complete:
        rows[ASSESSMENT] = sample_rows(
            world, PRE_DEV, recipe.n_pre_dev, replicate=REPLICATES[ASSESSMENT])
    payload = {"recipe": asdict(recipe), "architecture": e0.ARCHITECTURE}
    shared = {
        "fit_status": fit.status, "cell": LINEAR_SHARED, "seed": SEED, "world_id": world_id,
        "init_id": INIT_ID, "pretrain_replicate": PRETRAIN_REPLICATE,
        "n_pretrain": len(pretrain), "pretrain_sha256": array_sha256(pretrain),
        "n_masks": len(masks),
        "masks_sha256": array_sha256(np.stack([mask.target for mask in masks])),
        "recipe_sha256": e0._sha256(json.dumps(payload, sort_keys=True).encode()),
        "updates": fit.updates, "budget_updates": fit.budget,
        "epochs_scored": len(fit.scores), "budget_epochs": recipe.epochs, "device": str(device)}
    splits = {split: _split_fields(split, rows.get(split)) for split in REPLICATES}
    per_epoch = recipe.updates // recipe.epochs
    table = [{**shared, **splits[SELECTION], "record": EPOCH,
              "update": score.epoch * per_epoch, **_score_fields(score)} for score in fit.scores]
    for rule, kept in retained.items():
        for split in REPLICATES:
            measured = {"status": NO_NORMALIZED_CANDIDATE if complete else fit.status}
            if kept is not None:
                measured = _measure(
                    kept, rows[split], masks, batch_size=recipe.batch_size, device=device)
                if split == SELECTION:
                    logged = fit.scores[kept.epoch - 1]
                    measured["replay_mse_gap"] = measured["mse"] - logged.mse
            table.append({**shared, **splits[split], "record": RULE, "rule": rule,
                          "state_sha256": digests[rule], **measured})
    return pd.DataFrame(table, columns=list(COLUMNS))


def main(argv=None):
    """Run one fixed world on CUDA and publish its table; returns the exit status."""
    parser = argparse.ArgumentParser(description="L14 scale-normalized checkpoint selection")
    parser.add_argument("--world-id", type=int, choices=WORLD_IDS, required=True)
    parser.add_argument("--device", required=True, help="cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    device = j1.resolve_device(args.device)
    if device.type != "cuda":
        parser.error("the production contract requires a CUDA device")
    table = compare(args.world_id, primary_recipe(), device=device)
    digest = e0.publish(table, args.output)
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 130 if (table["fit_status"] == j1.INCOMPLETE_INTERRUPTED).any() else 0


if __name__ == "__main__":
    raise SystemExit(main())
