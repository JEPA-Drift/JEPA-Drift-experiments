"""A1 matched masks: observed groups against random columns on one MTAB source world.

run_ablation(cell, profile, *, device) -> (table, fits), one PRE_DEV row per mode and arm.
matched_recipes(recipe) -> {mode: Recipe}, equal in everything except mask.mode.
ridge_groups(config, seed, world_id) -> the column blocks MASKED_RIDGE predicts in one mode.
world_scope(world_id) -> E0_SOURCE_WORLD, SMOKE_WORLD or FRESH_WORLD.

Run run_ablation("LINEAR_SHARED", masked_night_run.PRIMARY, device="cuda"). A fits value is an
A0 ArmResult for restore_arm and extract, or a LinearEncoder with transform for MASKED_RIDGE.
Nothing is written to disk. An interrupted fit raises, so no partial comparison is returned.

Matching: both modes share the rows, architecture, initial weights, row order, update budget
and column metadata. Every neural mask has equal grouped, private and context counts. Hidden
private columns are not paired, because the modes consume the J1 mask stream differently.

Ridge: each block is predicted from all other columns, so 8 targets and 56 context columns, not
the neural counts. WHOLE_GROUPS predicts the observed groups. RANDOM_COLUMNS predicts one
random partition of the same grouped columns into blocks of the same sizes.

Reading: only PRETRAIN and PRE_DEV are drawn. Each neural fit selects on PRE_DEV masks of its
own mode, so selected_mse does not compare modes. RAW, PCA and FROZEN_RANDOM use no mask: take
them from E0 on the same world.

Worlds: on E0_SOURCE_WORLD the WHOLE_GROUPS arms refit E0 and should reproduce its state_sha256
on the same device and versions. That comparison is exploratory. A confirmation is a separate
run on a FRESH_WORLD, from a profile with an unused world_id. Both cells of a world are paired.

Seeds: the partition key extends the J1 and A0 keys 3 to 7.
"""
import json
from dataclasses import replace

import numpy as np
import pandas as pd

from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    NONLINEAR_SHARED, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_linear import MASKED_RIDGE, fit_masked_ridge
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_tokens import RANDOM_COLUMNS, WHOLE_GROUPS
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, _stream, resolve_device)

MODES, ARMS = (WHOLE_GROUPS, RANDOM_COLUMNS), (JEPA, RECONSTRUCTION, MASKED_RIDGE)
E0_SOURCE_WORLD, SMOKE_WORLD, FRESH_WORLD = "E0_SOURCE_WORLD", "SMOKE_WORLD", "FRESH_WORLD"

_PARTITION_KEY = 8


def matched_recipes(recipe):
    """Both mask modes of one recipe; counts, metadata, schedule and budget stay equal."""
    return {mode: replace(recipe, mask=replace(recipe.mask, mode=mode)) for mode in MODES}


def world_scope(world_id):
    """Whether a world is the screened E0 source, the smoke world or a fresh confirmation."""
    known = {e0.PRIMARY.world_id: E0_SOURCE_WORLD, e0.SMOKE.world_id: SMOKE_WORLD}
    return known.get(world_id, FRESH_WORLD)


def ridge_groups(config, seed, world_id):
    """The observed groups, or one random partition of their columns into equal-size blocks."""
    if config.mode == WHOLE_GROUPS:
        return config.groups
    columns = np.concatenate(config.groups)
    shuffled = _stream(_PARTITION_KEY, seed, world_id).permutation(columns)
    blocks = np.split(shuffled, np.cumsum([len(group) for group in config.groups])[:-1])
    return tuple(tuple(sorted(block.tolist())) for block in blocks)


def _ridge(config, pretrain, world_id):
    groups = ridge_groups(config, e0.SEED, world_id)
    encoder = fit_masked_ridge(
        pretrain, PRETRAIN, e0.LATENT_DIM, ridge=e0.RIDGE, groups=groups)
    state = "".join(map(array_sha256, (encoder.mean, encoder.gain, encoder.weights)))
    n_target = len(groups[0])
    fields = {"fit_status": COMPLETE, "updates": 0, "budget_updates": 0,
              "n_target": n_target, "n_context": pretrain.shape[1] - n_target,
              "state_sha256": e0._sha256(state.encode())}
    return encoder, fields, encoder.transform


def run_ablation(cell, profile, *, device):
    """Fit every arm under both mask modes on one world, using PRETRAIN and PRE_DEV only."""
    if cell not in e0.CELLS:
        raise ValueError(f"unknown cell {cell!r}, expected one of {e0.CELLS}")
    device, recipe = resolve_device(device), profile.recipe
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    sizes = {PRETRAIN: recipe.n_pretrain, PRE_DEV: recipe.n_pre_dev}
    rows = {role: sample_rows(world, role, n) for role, n in sizes.items()}
    shared = {"scope": world_scope(profile.world_id), "cell": cell, "seed": e0.SEED,
              "world_id": profile.world_id, "device": str(device), "role": PRE_DEV,
              "pretrain_sha256": array_sha256(rows[PRETRAIN]),
              "rows_sha256": array_sha256(rows[PRE_DEV])}
    table, fits = [], {}
    for mode, matched in matched_recipes(recipe).items():
        variant = replace(profile, recipe=matched)
        payload = json.dumps(e0.recipe_payload(variant), sort_keys=True)
        geometry = {"mode": mode, "recipe_sha256": e0._sha256(payload.encode()),
                    "n_target": matched.mask.n_target, "n_context": matched.mask.n_context}
        for arm in ARMS:
            scores = {}
            if arm == MASKED_RIDGE:
                fit, fields, encode = _ridge(matched.mask, rows[PRETRAIN], profile.world_id)
            else:
                fit, fields, encode = e0._learned(arm, rows, variant, device)
                if fields["fit_status"] == INCOMPLETE_INTERRUPTED:
                    raise KeyboardInterrupt(f"{mode} {arm} was interrupted")
                scores = e0._score_fields(fit.fit)
            measured = {"status": fields["fit_status"]}
            if encode is not None:
                measured = e0._embedding_fields(encode(rows[PRE_DEV]))
            fits[mode, arm] = fit
            table.append({**shared, **geometry, "arm": arm, **fields, **scores, **measured})
    return pd.DataFrame(table), fits
