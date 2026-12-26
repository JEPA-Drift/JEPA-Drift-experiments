"""S1 detection of the frozen CK1 encoders with 16 of the 64 columns absent, one cell per run.

This is a post hoc diagnostic on the already screened world 0, not a confirmation. Serial
dependence is out of scope.

CLI: python -m experiments.masked_night_missing_stress --cell CELL --device DEVICE
     --ck1-csv CSV --ck1-checkpoint-dir DIR --output CSV [--smoke]
Inputs and their verification are those of CK2. No encoder is trained, nothing is overwritten
and an unavailable device raises.

Pattern: N_ABSENT columns drawn without replacement from seed domain 14, keyed by world only, so
both cells share them. They are absent at every row and tick of every role. The draw precedes
every model load, and setup_sha256 covers it.

Arms: the T0 arms, complete and with the pattern. With the pattern, neural encoders keep their
weights and encode the observed columns only. MEAN averages those latents, and TOKEN_PCA is
refitted on those of PRETRAIN. PCA, MASKED_RIDGE and RAW are refitted on PRETRAIN with the
absent columns at 0, which gives them gain 0, and state_sha256 is then that of the refit.

Table: the A1 held-out rows with checkpoint, readout and absent_columns of the arm and of its
reference. absent_columns lists the pattern, or is NO_ABSENCE. Complete neural rows repeat A3 on
the same device and versions, except setup_sha256. CONTRAST rows are absent minus complete for
every arm, where a positive LOSS delta is detection lost, then JEPA minus each T0 reference arm
with the pattern.

Limits: no row tests whether two arms lose different amounts. The encoders were trained on
complete rows, while the linear arms are refitted without the absent columns. An arm rejected on
complete rows is not screened with the pattern. One pattern says nothing about other patterns.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import torch

from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments import masked_night_task_transfer as t0
from experiments.masked_night_data import (
    NONLINEAR_SHARED, OBS_DIM, PRETRAIN, _rng, make_world, sample_rows)
from experiments.masked_night_readout_ablation import MEAN, fit_token_pca
from experiments.masked_night_reconstruction import state_sha256
from experiments.masked_night_train import _chunks, _inputs, resolve_device

N_ABSENT, NO_ABSENCE = 16, "NO_ABSENCE"
PARTS = ("checkpoint", "readout", "absent_columns")

_PATTERN_KEY = 14


def absent_columns(world_id):
    """Sorted absent columns of one world, equal in both cells."""
    rng = _rng(e0.SEED, _PATTERN_KEY, world_id)
    return tuple(sorted(rng.choice(OBS_DIM, N_ABSENT, replace=False).tolist()))


def _blank(rows, absent):
    """Copy of the rows with every absent column at 0."""
    rows = np.array(rows, dtype=np.float64)
    rows[:, list(absent)] = 0.0
    return rows


def absent_arm(owner, directory, pretrain, absent, device):
    """State digest and encode function of one arm, neither reading any absent value."""
    ((checkpoint, readout), arm), pretrain = owner, _blank(pretrain, absent)
    if arm in t0.LINEAR_ARMS:
        fields, transform = e0._linear(arm, pretrain)
        return fields["state_sha256"], lambda rows: transform(_blank(rows, absent))
    _, saved, model = e0.load_private_arm(Path(directory) / checkpoint, arm, device=device)
    encoder, state = getattr(model, "online", model), state_sha256(saved.state)
    observed = np.setdiff1d(np.arange(OBS_DIM), absent)

    @torch.no_grad()
    def latents(rows):
        """Online latents (n, 48, 8) of the observed columns, in the row batches of R0."""
        inputs = _inputs(saved.normalizer, _blank(rows, absent), device)
        parts = [encoder(*chunk, observed) for chunk in _chunks(*inputs, r0.ROW_BATCH)]
        return torch.cat(parts).cpu().numpy()

    if readout == MEAN:
        return state, lambda rows: latents(rows).mean(axis=1)
    center, basis = fit_token_pca(latents(pretrain).reshape(len(pretrain), -1))
    return state, lambda rows: (latents(rows).reshape(len(rows), -1) - center) @ basis


def _tag(owner, label):
    """The ((checkpoint, readout, absent_columns), arm) key of one arm under a pattern label."""
    mode, arm = owner
    return (*mode[:2], label), arm


def load_arms(table, directory, pretrain, absent, device):
    """{((checkpoint, readout, absent_columns), arm): (status, fields, encode)}, complete first."""
    complete, label = t0.load_arms(table, directory, pretrain, device), "/".join(map(str, absent))
    arms = {_tag(owner, NO_ABSENCE): found for owner, found in complete.items()}
    for owner, (status, fields, encode) in complete.items():
        if encode is not None:
            state, encode = absent_arm(owner, directory, pretrain, absent, device)
            fields = {**fields, "state_sha256": state}
        arms[_tag(owner, label)] = status, fields, encode
    return arms


def make_pairs(arms, absent):
    """Absent minus complete for every arm, then the T0 pairs of distinct arms, both absent."""
    label = "/".join(map(str, absent))
    lost = [(_tag(owner, label), owner) for owner in arms if owner[0][-1] == NO_ABSENCE]
    return (*lost, *((_tag(left, label), _tag(right, label))
                     for left, right in t0.PAIRS if left[1] != right[1]))


def _split(table):
    """Split the mode of each row and of its reference into the columns of PARTS."""
    for prefix in ("", "reference_"):
        at, modes = table.columns.get_loc(f"{prefix}mode"), table.pop(f"{prefix}mode")
        for shift, name in enumerate(PARTS):
            table.insert(at + shift, prefix + name, modes.str[shift])
    return table


def run_cell(cell, screen, csv, directory, *, device):
    """Held-out table of every arm, complete and with the pattern, and its setup payload."""
    device, profile = resolve_device(device), screen.profile
    absent = absent_columns(profile.world_id)
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    ck1_table, _ = ck2.load_ck1(csv, directory, cell, profile, pretrain)
    arms = load_arms(ck1_table, directory, pretrain, absent, device)
    table, setup = a1.run_heldout(
        cell, screen, arms, device=device, pairs=make_pairs(arms, absent))
    return _split(table), setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="S1 absent columns on the frozen CK1 encoders")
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
        args.cell, r0.SMOKE if args.smoke else r0.PRIMARY, args.ck1_csv,
        args.ck1_checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
