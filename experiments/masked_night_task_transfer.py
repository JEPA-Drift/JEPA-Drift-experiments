"""T0 held-out smooth task transfer of the frozen CK1 encoders, one cell per run.

This is a post hoc diagnostic on the already screened world 0, not a confirmation. It was
declared after A3 had shown that the MEAN and TOKEN_PCA readouts order these encoders
differently. The encoders saw X only, and the tasks are specified here, after their training.

CLI: python -m experiments.masked_night_task_transfer --cell CELL --device DEVICE
     --ck1-csv CSV --ck1-checkpoint-dir DIR --output CSV [--smoke]
Inputs and their verification are those of CK2. Nothing is pretrained or overwritten, and an
unavailable device raises. Heads are fitted on the CPU in WORKERS spawned processes.

Tasks: each draws four distinct columns uniformly among all 64, standardized with the Y0 design
pool. The logit is 0.8 tanh((z0 + z1) / sqrt(2)) + 2.4 tanh(z2) tanh(z3), the Y0 shape at its
largest coefficient, so it stays within 3.2 of zero. No group, loading or task graph is read.
Every task is reported, and task_columns lists its columns in that order.

Seeds: domains 12 for columns and 13 for labels, keyed by task. Tasks and all labels are drawn
before any encoder is loaded. The two cells share columns, source draws and label uniforms, so
they are paired and not independent.

Arms: the A3 encoders under both readouts, and PCA, MASKED_RIDGE and RAW refitted on PRETRAIN
and checked against the CK1 digests. All arms share rows, labels, budgets and candidate grids.

Evaluation: DIAG replicate 1, which no earlier script draws. No fit or selection reads it.
bayes_log_loss scores the known p on the same rows and labels, so excess_log_loss is a paired
estimate of the excess risk and can be slightly negative. dev_log_loss is optimistic.

Table: ARM rows per task, then their AVERAGE over tasks. CONTRAST rows are arm minus reference
in task-averaged log loss, so negative favors arm. delta_se is over evaluation rows, which are
independent, so deff is 1 and stated, not estimated. It is conditional on the tasks, encoders
and heads, and says nothing about other worlds or tasks. Contrasts share rows and are dependent.
An unusable arm or head keeps its row with a status, and its average and contrasts are withheld.
"""
import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments.masked_night_checkpoint_ablation import FINAL_EPOCH, NO_SELECTION, SELECTED
from experiments.masked_night_data import (
    DIAG, GENERATOR_DESIGN, HEAD_DEV, HEAD_TRAIN, NONLINEAR_SHARED, OBS_DIM, PRETRAIN, ROLES,
    _rng, make_world, sample_rows)
from experiments.masked_night_heads import (
    BUDGETS, CANDIDATES, DEV_ROWS, LOGISTIC, NONLINEAR, TRAIN_ROWS, fit_head, predict_proba,
    row_scores)
from experiments.masked_night_linear import MASKED_RIDGE, PCA, RAW
from experiments.masked_night_readout_ablation import MEAN, TOKEN_PCA
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_train import COMPLETE, resolve_device

N_TASKS, EVAL_REPLICATE, WORKERS = 6, 1, 4
HEADS, LINEAR_ARMS = (LOGISTIC, NONLINEAR), (PCA, MASKED_RIDGE, RAW)
NO_READOUT, AVERAGE = "NO_READOUT", "AVERAGE"
PAIRS = (
    *((((label, TOKEN_PCA), arm), ((label, MEAN), arm)) for label, arm in a3.ENCODERS),
    *((((label, readout), JEPA), reference)
      for readout in (MEAN, TOKEN_PCA) for label in (SELECTED, FINAL_EPOCH)
      for reference in (
          ((NO_SELECTION, readout), FROZEN_RANDOM), ((label, readout), SHUFFLED_JEPA),
          ((SELECTED, readout), RECONSTRUCTION), ((NO_SELECTION, NO_READOUT), PCA))))
COLUMNS = (
    "profile", "cell", "seed", "world_id", "device", "setup_sha256", "recipe_sha256",
    "ck1_csv_sha256", "pretrain_sha256", "role", "replicate", "n_eval", "eval_x_sha256",
    "eval_y_sha256", "record", "task", "task_columns", "head", "budget", "checkpoint", "readout",
    "arm", "reference_checkpoint", "reference_readout", "reference_arm", "dim", "state_sha256",
    "status", "labels_sha256", "selected_l2", "dev_log_loss", "n_positive", "log_loss", "brier",
    "bayes_log_loss", "excess_log_loss", "delta", "delta_se", "deff")

_TASK_KEY, _TASK_LABEL_KEY = 12, 13


@dataclass(frozen=True)
class Study:
    """CK1 profile, task count, label budgets and evaluation rows of one run type."""
    profile: e0.Profile
    n_tasks: int
    budgets: tuple
    n_eval: int


PRIMARY = Study(e0.PRIMARY, N_TASKS, BUDGETS, 8192)
SMOKE = Study(e0.SMOKE, 2, BUDGETS[:1], 256)


class Task(NamedTuple):
    """Generator-side label law: linear pair then interaction pair, with design moments."""
    columns: tuple
    center: np.ndarray
    scale: np.ndarray


class Draw(NamedTuple):
    """Rows x (n, 64) of one role with p and labels y, both (n_tasks, n)."""
    x: np.ndarray
    p: np.ndarray
    y: np.ndarray


def make_tasks(world, n_tasks):
    """Tasks of one world, from its seed and the GENERATOR_DESIGN pool only."""
    pool = sample_rows(world, GENERATOR_DESIGN, y0.DESIGN_ROWS, replicate=y0.DESIGN_FIT)
    tasks = []
    for number in range(n_tasks):
        rng = _rng(world.seed, _TASK_KEY, world.world_id, number)
        columns = rng.choice(OBS_DIM, 4, replace=False).tolist()
        design = pool[:, columns]
        tasks.append(Task(tuple(columns), design.mean(axis=0), design.std(axis=0)))
    return tasks


def probabilities(task, x):
    """P(Y = 1 | x) of one task for each observed row."""
    z = (x[:, list(task.columns)] - task.center) / task.scale
    linear = y0.G0_SCALE * np.tanh((z[:, 0] + z[:, 1]) / math.sqrt(2.0))
    return y0._sigmoid(linear + y0.LAMBDA_MAX * np.tanh(z[:, 2]) * np.tanh(z[:, 3]))


def draw(tasks, world, role, n):
    """Rows of one role with the labels of every task; only DIAG uses EVAL_REPLICATE."""
    x = sample_rows(world, role, n, replicate=EVAL_REPLICATE if role == DIAG else 0)
    key = _TASK_LABEL_KEY, world.world_id, ROLES.index(role)
    uniforms = [_rng(world.seed, *key, number).random(n) for number in range(len(tasks))]
    p = np.stack([probabilities(task, x) for task in tasks])
    return Draw(x, p, (np.stack(uniforms) < p).astype(np.int64))


def load_arms(table, directory, pretrain, device):
    """{((checkpoint, readout), arm): (status, fields, encode)} of A3 and the linear controls."""
    arms = a3.load_encoders(table, directory, pretrain, device)
    tabled = table.set_index(["checkpoint", "arm"])
    for arm in LINEAR_ARMS:
        row = tabled.loc[(NO_SELECTION, arm), :]
        status, state = row["status"], row["state_sha256"]
        encode = r0._restore(arm, Path(directory) / NO_SELECTION, pretrain, state, device)
        fields = {"dim": OBS_DIM if arm == RAW else e0.LATENT_DIM, "state_sha256": state}
        accepted = encode if status == COMPLETE else None
        arms[(NO_SELECTION, NO_READOUT), arm] = status, fields, accepted
    return arms


def _single_thread():
    """Keep each worker on one Torch thread."""
    torch.set_num_threads(1)


def fit_heads(features, y_train, y_dev, study):
    """{(owner, task, head, budget): HeadResult} from HEAD_TRAIN and HEAD_DEV arrays only."""
    jobs, settings = {}, product(features, range(study.n_tasks), HEADS, study.budgets)
    # ponytail: four processes keep the one-thread runtime low; raise WORKERS on a larger host.
    with ProcessPoolExecutor(WORKERS, get_context("spawn"), _single_thread) as pool:
        for owner, task, head, budget in settings:
            train, dev = features[owner]
            jobs[owner, task, head, budget] = pool.submit(
                fit_head, head, train, y_train[task], dev, y_dev[task], train_role=HEAD_TRAIN,
                dev_role=HEAD_DEV, budget=budget, seed=e0.SEED,
                world_id=study.profile.world_id)
        return {key: job.result() for key, job in jobs.items()}


def _owner(owner, prefix=""):
    """Table fields of one ((checkpoint, readout), arm)."""
    (checkpoint, readout), arm = owner
    return {f"{prefix}checkpoint": checkpoint, f"{prefix}readout": readout, f"{prefix}arm": arm}


def _measured(loss, brier, bayes):
    """Mean scores of one task, or of the task average, over the same rows."""
    return {"log_loss": loss.mean(), "brier": brier.mean(), "bayes_log_loss": bayes.mean(),
            "excess_log_loss": (loss - bayes).mean()}


def report(study, tasks, held, arms, fits):
    """ARM rows per task with their AVERAGE, then the CONTRAST rows of PAIRS."""
    bayes = np.stack([row_scores(p, y)[0] for p, y in zip(held.p, held.y)])
    rows, losses, settings = [], {}, tuple(product(HEADS, study.budgets))
    for owner, (status, fields, encode) in arms.items():
        z = None if encode is None else encode(held.x)
        for head, budget in settings:
            shared = {"record": i0.ARM, **_owner(owner), **fields, "head": head,
                      "budget": budget, "status": status}
            terms = []
            for number, task in enumerate(tasks):
                row = {**shared, "task": number, "n_positive": int(held.y[number].sum()),
                       "task_columns": "/".join(map(str, task.columns))}
                fit = fits.get((owner, number, head, budget))
                if fit is not None:
                    row.update(status=fit.status, labels_sha256=fit.labels_sha256)
                    if fit.status == COMPLETE:
                        terms.append(row_scores(predict_proba(fit.head, z), held.y[number]))
                        row.update(selected_l2=fit.selected.l2,
                                   dev_log_loss=fit.dev_score.log_loss,
                                   **_measured(*terms[-1], bayes[number]))
                    else:
                        shared["status"] = fit.status
                rows.append(row)
            average = {**shared, "task": AVERAGE}
            if len(terms) == len(tasks):
                loss, brier = np.stack(terms, axis=1)
                average.update(_measured(loss, brier, bayes))
                losses[owner, head, budget] = loss.mean(axis=0)
            rows.append(average)
        print(f"{owner} status={status}", flush=True)
    for (left, right), (head, budget) in product(PAIRS, settings):
        row = {"record": i0.CONTRAST, **_owner(left), **_owner(right, "reference_"),
               "task": AVERAGE, "head": head, "budget": budget, "status": r0.PAIR_UNUSABLE}
        if (left, head, budget) in losses and (right, head, budget) in losses:
            difference = losses[left, head, budget] - losses[right, head, budget]
            row.update(status=COMPLETE, delta=difference.mean(),
                       delta_se=i0._sem(difference), deff=i0.DEFF)
        rows.append(row)
    return rows


def setup_payload(study, tasks):
    """Every fixed choice of one run type with its task columns, as JSON types."""
    return {**asdict(study), "seed": e0.SEED, "role": DIAG, "replicate": EVAL_REPLICATE,
            "task_key": _TASK_KEY, "label_key": _TASK_LABEL_KEY,
            "task_columns": [task.columns for task in tasks], "linear_scale": y0.G0_SCALE,
            "interaction_scale": y0.LAMBDA_MAX, "design_rows": y0.DESIGN_ROWS,
            "design_replicate": y0.DESIGN_FIT, "head_train_rows": TRAIN_ROWS,
            "head_dev_rows": DEV_ROWS, "encoders": a3.ENCODERS, "linear_arms": LINEAR_ARMS,
            "candidates": {head: [asdict(recipe) for recipe in CANDIDATES[head]]
                           for head in HEADS},
            "references": PAIRS, "deff": i0.DEFF}


def run_cell(cell, study, csv, directory, *, device):
    """Table of every frozen CK1 encoder of one cell on the held-out tasks."""
    device, profile = resolve_device(device), study.profile
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    ck1_table, identity = ck2.load_ck1(csv, directory, cell, profile, pretrain)
    tasks = make_tasks(world, study.n_tasks)
    sizes = (HEAD_TRAIN, TRAIN_ROWS), (HEAD_DEV, DEV_ROWS), (DIAG, study.n_eval)
    train, dev, held = (draw(tasks, world, role, n) for role, n in sizes)
    setup = json.dumps(setup_payload(study, tasks), sort_keys=True)
    print(f"setup={setup}", flush=True)
    arms = load_arms(ck1_table, directory, pretrain, device)
    features = {owner: (encode(train.x), encode(dev.x))
                for owner, (_, _, encode) in arms.items() if encode is not None}
    fits = fit_heads(features, train.y, dev.y, study)
    identity = {
        **identity, "device": str(device), "role": DIAG, "replicate": EVAL_REPLICATE,
        "setup_sha256": e0._sha256(setup.encode()), "n_eval": study.n_eval,
        "eval_x_sha256": array_sha256(held.x), "eval_y_sha256": array_sha256(held.y)}
    rows = [{**identity, **row} for row in report(study, tasks, held, arms, fits)]
    return pd.DataFrame(rows, columns=list(COLUMNS))


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="T0 task transfer of the frozen CK1 encoders")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--ck1-csv", type=Path, required=True, help="published CK1 PRE_DEV table")
    parser.add_argument("--ck1-checkpoint-dir", type=Path, required=True,
                        help="private CK1 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table = run_cell(
        args.cell, SMOKE if args.smoke else PRIMARY, args.ck1_csv, args.ck1_checkpoint_dir,
        device=args.device)
    digest = e0.publish(table, args.output)
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
