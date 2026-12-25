"""A2 identity-biased JEPA predictor against the current one on one MTAB source world.

This is an exploratory comparison on the already screened synthetic world 0, with one fit per
arm. It is not a confirmation, and intervals cover neither refitting nor other worlds.

Source: Costa et al. 2026, "Drive vs. Decay", arXiv:2610.02344, section 6 and appendix D. The
predictor attention is softmax(Q K^T / sqrt(d) + beta * I) V, with one fixed, untrained beta = 10
shared by the heads and the identity over context and query tokens. This is an adaptation, not
a reproduction of their ResidualPred: one predictor block, a small numeric tokenizer, 8-d
latents, different data and budget. The zero-initialized MLP output they ablated is left out.

CLI: python -m experiments.masked_night_predictor_ablation --cell CELL --device DEVICE
     --output CSV --heldout CSV --checkpoint-dir DIR [--smoke]
Publication follows A1: new paths only, no device fallback, and a private 0700 directory with
one subdirectory per predictor label and manifest.json written last.

Labels: BASE is the current code path. IDENTITY_BIAS adds beta to JEPA and SHUFFLED_JEPA only.
RECONSTRUCTION is fitted once with the BASE predictor, and the other controls have none. Every
control is built by the E0 code, as for the R0 screen.

Viability: queries see the context only through the attention of the one block, which beta nearly
closes at initialization. A biased fit whose PRE_DEV predictions never vary more than the J1
VARIANCE_FLOOR is NO_VIABLE_CHECKPOINT. It keeps its rows and its contrasts are PAIR_UNUSABLE.
The floor is not relaxed. Skill is relative to the teacher of each fit.

Order: fits use PRETRAIN and PRE_DEV only. Checkpoints and the PRE_DEV table are written before
NORM, CAL, HOLD or ALT is drawn. After that only the R0 monitor is set, on NORM and CAL.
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
from experiments.masked_night_data import OBS_DIM, PRE_DEV, PRETRAIN
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256, restore_arm,
    shuffle_columns, state_sha256)
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, extract, fit_jepa, resolve_device)

BASE, IDENTITY_BIAS, NO_PREDICTOR = "BASE", "IDENTITY_BIAS", "NO_PREDICTOR"
BETA, BIASED_ARMS = 10.0, (JEPA, SHUFFLED_JEPA)
ARCHITECTURES = {
    BASE: e0.ARCHITECTURE, IDENTITY_BIAS: {**e0.ARCHITECTURE, "identity_bias": BETA}}
PAIRS = (
    *(((IDENTITY_BIAS, arm), (BASE, arm)) for arm in BIASED_ARMS),
    *(((predictor, JEPA), reference) for predictor in (BASE, IDENTITY_BIAS)
      for reference in ((predictor, SHUFFLED_JEPA), (BASE, RECONSTRUCTION))))


def _payload(profile, predictor):
    architecture = ARCHITECTURES.get(predictor, e0.ARCHITECTURE)
    return {**e0.recipe_payload(profile), "architecture": architecture}


def _identity(cell, profile, device):
    return {"scope": a1.world_scope(profile.world_id), "profile": profile.name, "cell": cell,
            "seed": e0.SEED, "world_id": profile.world_id, "device": str(device)}


def _biased(base, fields, rows, device):
    """Refit one BASE arm with the bias, reusing its rows, seed, recipe and initial draws."""
    fitted = rows[PRETRAIN]
    if base.arm == SHUFFLED_JEPA:
        fitted = shuffle_columns(fitted, PRETRAIN, base.seed, base.world_id)
    if array_sha256(fitted) != base.digests["fitted_pretrain"]:
        raise ValueError(f"{base.arm} rows do not match the {BASE} fit")
    fit = fit_jepa(
        fitted, rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV, seed=base.seed,
        world_id=base.world_id, recipe=base.recipe, architecture=ARCHITECTURES[IDENTITY_BIAS],
        device=device)
    state = fit.checkpoint and state_sha256(fit.checkpoint.state)
    result = replace(base, fit=fit, digests={**base.digests, "checkpoint": state})
    fields = {**fields, "fit_status": fit.status, "updates": fit.updates,
              "epochs_scored": len(fit.scores), "selected_epoch": result.selected_epoch,
              "state_sha256": state}
    if fit.checkpoint is None:
        return result, fields, None
    model = restore_arm(base.arm, fit.checkpoint, device=device)
    return result, fields, lambda x: extract(model, fit.checkpoint.normalizer, x)


def _fits(rows, profile, device):
    """Yield (predictor, arm, result, fields, encode), each biased arm after its BASE fit."""
    for arm in e0.ARMS:
        if arm not in e0.LEARNED_ARMS:
            yield (NO_PREDICTOR, arm, None, *e0._linear(arm, rows[PRETRAIN]))
            continue
        result, fields, encode = e0._learned(arm, rows, profile, device)
        yield NO_PREDICTOR if arm == FROZEN_RANDOM else BASE, arm, result, fields, encode
        if arm in BIASED_ARMS:
            yield (IDENTITY_BIAS, arm, *_biased(result, fields, rows, device))


def run_ablation(cell, profile, *, device):
    """Fit both predictors and every control on one world, using PRETRAIN and PRE_DEV only."""
    if cell not in e0.CELLS:
        raise ValueError(f"unknown cell {cell!r}, expected one of {e0.CELLS}")
    device, rows = resolve_device(device), a1._fit_rows(cell, profile)
    shared = {**_identity(cell, profile, device), "role": PRE_DEV,
              "pretrain_sha256": array_sha256(rows[PRETRAIN]),
              "rows_sha256": array_sha256(rows[PRE_DEV])}
    table, fits = [], {}
    for predictor, arm, result, fields, encode in _fits(rows, profile, device):
        if fields["fit_status"] == INCOMPLETE_INTERRUPTED:
            raise KeyboardInterrupt(f"{predictor} {arm} was interrupted")
        payload = json.dumps(_payload(profile, predictor), sort_keys=True)
        measured = {"status": fields["fit_status"]}
        if encode is not None:
            measured = e0._embedding_fields(encode(rows[PRE_DEV]))
        fits[predictor, arm] = result
        table.append({
            **shared, "predictor": predictor, "arm": arm, "control": e0.CONTROLS[arm][0],
            "identity_bias": {BASE: 0.0, IDENTITY_BIAS: BETA}.get(predictor),
            "recipe_sha256": e0._sha256(payload.encode()), **fields,
            **(e0._score_fields(result.fit) if result else {}), **measured})
        print(f"{predictor} {arm} fit={fields['fit_status']}", flush=True)
    return pd.DataFrame(table), fits


def freeze(cell, profile, table, fits, directory, *, device):
    """Save the neural fits, then return {(predictor, arm): (status, fields, encode)} for R0."""
    device, rows = resolve_device(device), a1._fit_rows(cell, profile)
    directory.mkdir(mode=0o700)
    for predictor in (BASE, IDENTITY_BIAS, NO_PREDICTOR):
        results = {arm: fit for (owner, arm), fit in fits.items() if owner == predictor and fit}
        manifest = {**_identity(cell, profile, device), "predictor": predictor}
        e0._save_checkpoints(
            directory / predictor, results, {**manifest, **_payload(profile, predictor)})
    encoders = {}
    for row in table.itertuples():
        state, encode = row.state_sha256, None
        if row.status == COMPLETE:
            encode = r0._restore(
                row.arm, directory / row.predictor, rows[PRETRAIN], state, device)
        dim = OBS_DIM if row.arm == RAW else e0.LATENT_DIM
        fields = {"dim": dim, "state_sha256": state}
        encoders[row.predictor, row.arm] = row.status, fields, encode
    return encoders


def run_heldout(cell, screen, encoders, *, device):
    """Screen every frozen encoder on the shared R0 cohorts with the A1 held-out table."""
    table, setup = a1.run_heldout(cell, screen, encoders, device=device, pairs=PAIRS)
    names = {"mode": "predictor", "reference_mode": "reference_predictor"}
    return table.rename(columns=names), setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="A2 identity-biased predictor on one cell")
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
    manifest = {"cell": args.cell, "identity_bias": BETA, "setup": setup,
                "output": args.output.name, "output_sha256": digest,
                "heldout": args.heldout.name, "heldout_sha256": heldout_digest,
                "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    with open(args.checkpoint_dir / e0.MANIFEST, "x") as file:
        json.dump(manifest, file, indent=2, sort_keys=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
