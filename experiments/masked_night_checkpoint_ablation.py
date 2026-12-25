"""CK1 final-epoch encoders against the selected checkpoints on one MTAB source world.

This is a post hoc diagnostic on the already screened world 0, not a confirmation. SELECTED is
the current rule, the viable epoch with the smallest raw PRE_DEV MSE. FINAL_EPOCH is the state
after the complete fixed budget with no selection at all. It is declared before any downstream
result of those encoders exists. Both come from one single fit, with the same viability check.
MSE is in the units of each teacher, so read skill and not mse across checkpoints.

CLI: python -m experiments.masked_night_checkpoint_ablation --cell CELL --device DEVICE
     --output CSV --heldout CSV --checkpoint-dir DIR [--world-id N] [--smoke]
Publication and freezing follow A1. --world-id reruns the same recipe on another world, whose
data, cohorts and seeds all derive from it. An unviable final epoch keeps its scores and status
and has no encoder, so its contrasts are PAIR_UNUSABLE.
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
from experiments import masked_night_predictor_ablation as a2
from experiments import masked_night_run as e0
from experiments.masked_night_data import OBS_DIM, PRE_DEV, PRETRAIN
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import (
    JEPA, RECONSTRUCTION, SHUFFLED_JEPA, _cpu_state, array_sha256, fit_arm, restore_arm,
    state_sha256)
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, NO_VIABLE_CHECKPOINT, extract, resolve_device)

SELECTED, FINAL_EPOCH, NO_SELECTION = "SELECTED", "FINAL_EPOCH", "NO_SELECTION"
LATENT_ARMS = (JEPA, SHUFFLED_JEPA)
PAIRS = (
    *(((FINAL_EPOCH, arm), (SELECTED, arm)) for arm in LATENT_ARMS),
    *(((label, JEPA), reference) for label in (SELECTED, FINAL_EPOCH)
      for reference in ((label, SHUFFLED_JEPA), (SELECTED, RECONSTRUCTION))))


def _variants(arm, rows, profile, device):
    """Yield (checkpoint label, result, Score) for both rules of one single fit."""
    states = []
    result = fit_arm(
        arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=e0.SEED, world_id=profile.world_id, recipe=profile.recipe,
        architecture=e0.ARCHITECTURE, device=device,
        on_final=lambda model: states.append(_cpu_state(model)))
    fit = result.fit
    yield SELECTED, result, _selected_score(fit)
    if not states:
        yield FINAL_EPOCH, result, None
        return
    last, status, checkpoint = fit.scores[-1], NO_VIABLE_CHECKPOINT, None
    if last.viable:
        status = COMPLETE
        checkpoint = replace(
            fit.checkpoint, epoch=last.epoch, update=fit.updates, state=states[0])
    digests = {**result.digests, "checkpoint": checkpoint and state_sha256(checkpoint.state)}
    fit = replace(fit, status=status, checkpoint=checkpoint)
    yield FINAL_EPOCH, replace(result, fit=fit, digests=digests), last


def _selected_score(fit):
    """Score of the selected checkpoint, or None without a scored one."""
    return fit.scores[fit.checkpoint.epoch - 1] if fit.checkpoint and fit.scores else None


def _fields(result, score):
    """PRE_DEV table fields of one neural result; an unviable final epoch keeps its scores."""
    fit, digests = result.fit, result.digests
    fields = {"fit_status": fit.status, "updates": fit.updates, "budget_updates": fit.budget,
              "fitted_pretrain_sha256": digests["fitted_pretrain"],
              "initial_encoder_sha256": digests["initial_encoder"],
              "state_sha256": digests["checkpoint"]}
    if score is not None:
        fields.update(
            epoch=score.epoch, mse=score.mse, target_variance=score.target_variance,
            prediction_variance=score.prediction_variance, skill=score.skill,
            embedding_rank=score.rank, effective_rank=score.effective_rank)
    return fields


def _encoder(result, device):
    """Encode function of one neural result, or None without an accepted checkpoint."""
    checkpoint = result.fit.checkpoint
    if checkpoint is None:
        return None
    model = restore_arm(result.arm, checkpoint, device=device)
    return lambda x: extract(model, checkpoint.normalizer, x)


def _fits(rows, profile, device):
    """Yield (checkpoint label, arm, result, fields, encode) for every encoder."""
    for arm in e0.ARMS:
        if arm in LATENT_ARMS:
            found = _variants(arm, rows, profile, device)
        elif arm in e0.LEARNED_ARMS:
            result = e0._learned(arm, rows, profile, device)[0]
            label = SELECTED if arm == RECONSTRUCTION else NO_SELECTION
            found = [(label, result, _selected_score(result.fit))]
        else:
            yield (NO_SELECTION, arm, None, *e0._linear(arm, rows[PRETRAIN]))
            continue
        for label, result, score in found:
            yield label, arm, result, _fields(result, score), _encoder(result, device)


def run_ablation(cell, profile, *, device):
    """Fit every encoder of one world once, using PRETRAIN and PRE_DEV only."""
    if cell not in e0.CELLS:
        raise ValueError(f"unknown cell {cell!r}, expected one of {e0.CELLS}")
    device, rows = resolve_device(device), a1._fit_rows(cell, profile)
    payload = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    shared = {**a2._identity(cell, profile, device), "role": PRE_DEV,
              "recipe_sha256": e0._sha256(payload.encode()),
              "pretrain_sha256": array_sha256(rows[PRETRAIN]),
              "rows_sha256": array_sha256(rows[PRE_DEV])}
    table, fits = [], {}
    for label, arm, result, fields, encode in _fits(rows, profile, device):
        if fields["fit_status"] == INCOMPLETE_INTERRUPTED:
            raise KeyboardInterrupt(f"{arm} was interrupted")
        measured = {"status": fields["fit_status"]}
        if encode is not None:
            measured = e0._embedding_fields(encode(rows[PRE_DEV]))
        fits[label, arm] = result
        table.append({**shared, "checkpoint": label, "arm": arm,
                      "control": e0.CONTROLS[arm][0], **fields, **measured})
        print(f"{label} {arm} fit={fields['fit_status']}", flush=True)
    return pd.DataFrame(table), fits


def freeze(cell, profile, table, fits, directory, *, device):
    """Save the neural fits, then return {(label, arm): (status, fields, encode)} for R0."""
    device, rows = resolve_device(device), a1._fit_rows(cell, profile)
    identity = {**a2._identity(cell, profile, device), **e0.recipe_payload(profile)}
    directory.mkdir(mode=0o700)
    for label in (SELECTED, FINAL_EPOCH, NO_SELECTION):
        results = {arm: fit for (owner, arm), fit in fits.items() if owner == label and fit}
        e0._save_checkpoints(directory / label, results, {**identity, "checkpoint": label})
    encoders = {}
    for row in table.itertuples():
        encode = None
        if row.status == COMPLETE:
            encode = r0._restore(
                row.arm, directory / row.checkpoint, rows[PRETRAIN], row.state_sha256, device)
        dim = OBS_DIM if row.arm == RAW else e0.LATENT_DIM
        fields = {"dim": dim, "state_sha256": row.state_sha256}
        encoders[row.checkpoint, row.arm] = row.status, fields, encode
    return encoders


def run_heldout(cell, screen, encoders, *, device):
    """Screen every frozen encoder on the shared R0 cohorts with the A1 held-out table."""
    table, setup = a1.run_heldout(cell, screen, encoders, device=device, pairs=PAIRS)
    names = {"mode": "checkpoint", "reference_mode": "reference_checkpoint"}
    return table.rename(columns=names), setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="CK1 final-epoch encoders of one cell")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new PRE_DEV CSV path")
    parser.add_argument("--heldout", type=Path, required=True, help="new held-out CSV path")
    parser.add_argument("--checkpoint-dir", type=Path, required=True, help="new private directory")
    parser.add_argument("--world-id", type=int, help="world replacing the one of the profile")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    paths = args.output, args.heldout, args.checkpoint_dir
    if len({path.resolve() for path in paths}) < len(paths):
        parser.error("--output, --heldout and --checkpoint-dir must differ")
    for path in paths:
        e0._check_new(path)
    screen = r0.SMOKE if args.smoke else r0.PRIMARY
    if args.world_id is not None:
        screen = replace(screen, profile=replace(screen.profile, world_id=args.world_id))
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
