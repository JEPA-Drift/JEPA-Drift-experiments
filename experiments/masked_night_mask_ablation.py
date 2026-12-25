"""A1 matched masks: observed groups against random columns on one MTAB source world.

This is an exploratory comparison on the already screened synthetic world 0, not a confirmation.

CLI: python -m experiments.masked_night_mask_ablation --cell CELL --device DEVICE
     --output CSV --heldout CSV --checkpoint-dir DIR [--smoke]
Exit status is 0 when everything is published. Parent directories must exist, nothing is
overwritten and an unavailable device raises. An interrupted fit raises before any output.

run_ablation(cell, profile, *, device) -> (table, fits), one PRE_DEV row per mode and arm.
matched_recipes(recipe) -> {mode: Recipe}, equal in everything except mask.mode.
ridge_groups(config, seed, world_id) -> the column blocks MASKED_RIDGE predicts in one mode.
freeze(cell, profile, table, fits, directory, *, device) -> {(mode, arm): frozen encoder}.
run_heldout(cell, screen, encoders, *, device, pairs=PAIRS) -> (table, setup), held-out rows.
world_scope(world_id) -> E0_SOURCE_WORLD, SMOKE_WORLD or FRESH_WORLD.

A fits value is an A0 ArmResult for restore_arm and extract, or a LinearEncoder with transform
for MASKED_RIDGE.

Matching: both modes share the rows, architecture, initial weights, row order, update budget
and column metadata. Every neural mask has equal grouped, private and context counts. Hidden
private columns are not paired, because the modes consume the J1 mask stream differently.

Ridge: each block is predicted from all other columns, so 8 targets and 56 context columns, not
the neural counts. WHOLE_GROUPS predicts the observed groups. RANDOM_COLUMNS predicts one
random partition of the same grouped columns into blocks of the same sizes.

Order: every fit uses PRETRAIN and PRE_DEV only. Checkpoints and the PRE_DEV table are written
before NORM, CAL, HOLD or ALT is drawn. After that only the R0 monitor is set, its reference on
NORM and its thresholds on CAL. Each neural fit selects on PRE_DEV masks of its own mode, so
selected_mse does not compare modes.

Held-out: the R0 cohorts are drawn once and shared by every encoder. RAW, PCA and FROZEN_RANDOM
use no mask and carry mode MASK_FREE. Useful, early, late and missed ALT paths are n_useful,
n_prealarm, n_late and n_no_alarm, and hold_risk is the attained HOLD risk. A CONTRAST row is
(mode, arm) minus (reference_mode, reference_arm) on shared bases, so a negative LOSS delta
favors the first. deff is the R0 value 1.0, because each row holds one matched difference per
independent base. Rows are dependent, and intervals condition on one world and one fit per arm.

Private directory, mode 0700: one subdirectory per mode, readable by load_private_arm, then
manifest.json with both CSV digests, written last, so a directory without it is incomplete.
MASKED_RIDGE, PCA and RAW are not stored: refit them on PRETRAIN and compare state_sha256.

Worlds: on E0_SOURCE_WORLD the WHOLE_GROUPS arms refit E0 and should reproduce its state_sha256
on the same device and versions. That comparison is exploratory. A confirmation is a separate
run on a FRESH_WORLD, from a profile with an unused world_id. Both cells of a world are paired.

Seeds: the partition key extends the J1 and A0 keys 3 to 7.
"""
import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    NONLINEAR_SHARED, OBS_DIM, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_linear import MASKED_RIDGE, PCA, RAW, fit_masked_ridge
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_tokens import RANDOM_COLUMNS, WHOLE_GROUPS
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, _stream, resolve_device)

MODES, MASK_FREE = (WHOLE_GROUPS, RANDOM_COLUMNS), "MASK_FREE"
ARMS = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, MASKED_RIDGE)
PAIRS = (
    *(((WHOLE_GROUPS, arm), (RANDOM_COLUMNS, arm)) for arm in ARMS),
    *(((mode, JEPA), (mode, arm)) for mode in MODES for arm in (RECONSTRUCTION, SHUFFLED_JEPA)))
HELDOUT_COLUMNS = ("scope", "mode", "reference_mode", *(
    name for name in r0.COLUMNS if name not in ("recipe_sha256", "e0_csv_sha256")))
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


def _fit_rows(cell, profile):
    """The PRETRAIN and PRE_DEV rows of one cell, the only rows any fit receives."""
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    sizes = {PRETRAIN: profile.recipe.n_pretrain, PRE_DEV: profile.recipe.n_pre_dev}
    return {role: sample_rows(world, role, n) for role, n in sizes.items()}


def run_ablation(cell, profile, *, device):
    """Fit every arm under both mask modes on one world, using PRETRAIN and PRE_DEV only."""
    if cell not in e0.CELLS:
        raise ValueError(f"unknown cell {cell!r}, expected one of {e0.CELLS}")
    device, recipe = resolve_device(device), profile.recipe
    rows = _fit_rows(cell, profile)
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


def freeze(cell, profile, table, fits, directory, *, device):
    """Save the neural fits, then return {(mode, arm): (status, fields, encode)} for R0."""
    device, rows = resolve_device(device), _fit_rows(cell, profile)
    initial, fields, _ = e0._learned(FROZEN_RANDOM, rows, profile, device)
    fits = {**fits, (MASK_FREE, FROZEN_RANDOM): initial}
    states = {(row.mode, row.arm): (row.status, row.state_sha256) for row in table.itertuples()}
    states[MASK_FREE, FROZEN_RANDOM] = COMPLETE, fields["state_sha256"]
    identity = {"scope": world_scope(profile.world_id), "profile": profile.name, "cell": cell,
                "seed": e0.SEED, "world_id": profile.world_id, "device": str(device)}
    directory.mkdir(mode=0o700)
    for mode, recipe in {**matched_recipes(profile.recipe), MASK_FREE: profile.recipe}.items():
        results = {arm: fit for (owner, arm), fit in fits.items()
                   if owner == mode and arm != MASKED_RIDGE}
        payload = e0.recipe_payload(replace(profile, recipe=recipe))
        e0._save_checkpoints(directory / mode, results, {**identity, "mode": mode, **payload})
    encoders = {}
    for (mode, arm), (status, state) in states.items():
        encode = None
        if status == COMPLETE and arm == MASKED_RIDGE:
            encode = fits[mode, arm].transform
        elif status == COMPLETE:
            encode = r0._restore(arm, directory / mode, rows[PRETRAIN], state, device)
        encoders[mode, arm] = status, {"dim": e0.LATENT_DIM, "state_sha256": state}, encode
    for arm, dim in ((PCA, e0.LATENT_DIM), (RAW, OBS_DIM)):
        fields, encode = e0._linear(arm, rows[PRETRAIN])
        state = fields["state_sha256"]
        encoders[MASK_FREE, arm] = COMPLETE, {"dim": dim, "state_sha256": state}, encode
    return encoders


def run_heldout(cell, screen, encoders, *, device, pairs=PAIRS):
    """Screen every frozen encoder on one shared set of R0 cohorts; returns table and setup."""
    profile = screen.profile
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    norm, cohorts = r0._draw(world, screen)
    sets = {cohort: {"n_base": len(paths), "rows_sha256": array_sha256(paths)}
            for cohort, paths in cohorts.items()}
    modes = tuple(dict.fromkeys(mode for pair in pairs for mode, _ in pair))
    setup = {**r0.setup_payload(screen), "modes": modes, "references": pairs}
    identity = {"scope": world_scope(profile.world_id), "profile": profile.name, "cell": cell,
                "seed": e0.SEED, "world_id": profile.world_id,
                "device": str(resolve_device(device)),
                "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
                "norm_sha256": array_sha256(norm), "norm_replicate": r0.NORM_REPLICATE,
                "n_norm": screen.n_norm, "n_cal": screen.n_cal, "n_hold": screen.n_hold,
                "n_alt": screen.n_alt}
    screens, rows = {}, []
    for (mode, arm), (status, fields, encode) in encoders.items():
        screened = r0.ArmScreen(status, fields)
        if encode is not None:
            screened = r0._measure(
                encode, fields, norm, cohorts, world.nonlinear, screen.alphas)
        screens[mode, arm] = screened
        rows.extend({"mode": mode, **row}
                    for row in r0._arm_rows(arm, screened, sets, screen.alphas))
        print(f"{mode} {arm} status={screened.status}", flush=True)
    for row in r0._contrast_rows(screens, sets, screen.alphas, pairs=pairs):
        (mode, arm), (reference_mode, reference_arm) = row["arm"], row["reference_arm"]
        rows.append({**row, "mode": mode, "arm": arm, "reference_mode": reference_mode,
                     "reference_arm": reference_arm})
    table = pd.DataFrame([{**identity, **row} for row in rows], columns=list(HELDOUT_COLUMNS))
    return table, setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="A1 matched mask comparison of one cell")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new PRE_DEV CSV path")
    parser.add_argument("--heldout", type=Path, required=True, help="new held-out CSV path")
    parser.add_argument("--checkpoint-dir", type=Path, required=True, help="new private directory")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    paths = args.output, args.heldout, args.checkpoint_dir
    if len({path.resolve() for path in paths}) < len(paths):
        parser.error("--output, --heldout and --checkpoint-dir must differ")
    for path in paths:
        e0._check_new(path)
    screen = r0.SMOKE if args.smoke else r0.PRIMARY
    table, fits = run_ablation(args.cell, screen.profile, device=args.device)
    encoders = freeze(
        args.cell, screen.profile, table, fits, args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"{args.output} rows={len(table)} csv_sha256={digest}", flush=True)
    heldout, setup = run_heldout(args.cell, screen, encoders, device=args.device)
    heldout_digest = e0.publish(heldout, args.heldout)
    print(f"{args.heldout} rows={len(heldout)} csv_sha256={heldout_digest}")
    manifest = {"cell": args.cell, "setup": setup, "output": args.output.name,
                "output_sha256": digest, "heldout": args.heldout.name,
                "heldout_sha256": heldout_digest,
                "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    with open(args.checkpoint_dir / e0.MANIFEST, "x") as file:
        json.dump(manifest, file, indent=2, sort_keys=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
