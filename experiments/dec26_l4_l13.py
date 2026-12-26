"""L13 supervised against unsupervised 8-dimensional projections of the same frozen tokens.

CLI: python -m experiments.dec26_l4_l13 --device DEVICE --output CSV [--checkpoint-dir DIR]
     [--smoke]
Exit status is 0 for a published table, even when an arm, projection or head failed, so read the
status column. An error or interrupt publishes no table, and nothing is overwritten.

Design: the linear L01 pilot, task 0 of each L11 family and the middle L11 budget. Each L11
encoder arm is fitted once with the L03 recipe and checkpoint rule. Both readouts of an arm
project the 512 column tokens of that one frozen encoder, centered on PRETRAIN, to 8 columns.

TOKEN_PCA: the L03 readout, the first 8 PRETRAIN principal directions. It reads no label, is
shared by both tasks and keeps its L03 digest on the same device and versions.

SUPERVISED_TOKEN: per arm and task, one unit direction, the covariance of the tokens with the
binary label over the first 2048 HEAD_TRAIN rows, centered on those rows. The other 7 columns
are the first PRETRAIN principal directions in its orthogonal complement. A direction that is
nonfinite, or whose norm is at most DIRECTION_TOLERANCE times the largest absolute token, is
never replaced: the projection keeps an unusable status and gets no head, score or contrast.

Order: tasks, encoders with TOKEN_PCA, HEAD_TRAIN, supervised projections, HEAD_DEV, heads, DIAG.
No projection can read HEAD_DEV or DIAG. Factors and label probabilities stay inside the L11
label draw and benchmark and reach no projection or head.

Labels: the supervised direction and both heads use the same 2048 HEAD_TRAIN labels, and every
head candidate is selected on the same 2048 HEAD_DEV labels, so unique_labels is 4096 for both
readouts. projection_labels counts the labels that the projection itself reads. n_head_train is
the L11 draw of 8192 rows, of which fit_head and the projection use the first 2048.

Capacity: both projections have 512 x 8 loadings and both heads 8 weights and one intercept.
label_dof is the free parameters fitted to labels before the head, 511 for a unit direction and
0 for TOKEN_PCA. Output size and labels are matched, label-fitted capacity is not.

Scores: as in L11, expected DIAG scores under the observed-X probability and the excess over that
Bayes rule. CONTRAST rows are SUPERVISED_TOKEN minus TOKEN_PCA within one arm and task, so a
negative delta favors supervision. The Bayes risk cancels, so delta is also the excess contrast.

Design effect: each contrast holds one difference per independent DIAG row. deff is the fixed R0
value and its root scales the SEM and the Wald half-widths. Intervals condition on one world,
the tasks, labels, fits and projections. Contrasts share rows and are dependent.

Checkpoints: by default only the aggregate table is written. --checkpoint-dir also saves the four
encoder states of this run through masked_night_run.publish, in a new local directory of mode
0700 that load_private_arm reads. It holds no rows, labels, projections or heads.
"""
import argparse
import json
from functools import partial
from itertools import product
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l11 as l11
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    DIAG, HEAD_DEV, HEAD_TRAIN, LINEAR_SHARED, OBS_DIM, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_heads import BUDGETS, DEV_ROWS, TRAIN_ROWS, predict_proba
from experiments.masked_night_readout_ablation import column_latents, fit_token_pca
from experiments.masked_night_reconstruction import array_sha256, fit_arm, restore_arm
from experiments.masked_night_train import COMPLETE, INCOMPLETE_INTERRUPTED, resolve_device

SUPERVISED, UNSUPERVISED = "SUPERVISED_TOKEN", l03.READOUT.name
READOUTS, DIM = (SUPERVISED, UNSUPERVISED), l03.READOUT.dim
TOKEN_DIM, BUDGET = OBS_DIM * e0.LATENT_DIM, BUDGETS[1]
ENCODERS = tuple(arm.name for arm in PROTOCOL.arms if arm.readouts)
PAIRS = tuple(((SUPERVISED, arm), (UNSUPERVISED, arm)) for arm in ENCODERS)
DIRECTION_TOLERANCE, ORTHOGONALITY_TOLERANCE = 1e-9, 1e-6
DIRECTION_NONFINITE, DIRECTION_DEGENERATE = "DIRECTION_NONFINITE", "DIRECTION_DEGENERATE"
COMPLEMENT_DEGENERATE = "COMPLEMENT_DEGENERATE"
CAPACITY = {"dim": DIM, "token_dim": TOKEN_DIM, "n_loadings": TOKEN_DIM * DIM,
            "unique_labels": BUDGET + DEV_ROWS}
PROJECTIONS = {
    SUPERVISED: {"readout_fit_role": "HEAD_TRAIN_AND_PRETRAIN", "projection_labels": BUDGET,
                 "label_directions": 1, "pretrain_directions": DIM - 1,
                 "label_dof": TOKEN_DIM - 1},
    UNSUPERVISED: {"readout_fit_role": PRETRAIN, "projection_labels": 0, "label_directions": 0,
                   "pretrain_directions": DIM, "label_dof": 0}}
COLUMNS = (
    *(name for name in l11.COLUMNS if name not in ("ridge", "fit_rank")), "token_dim",
    "n_loadings", "projection_labels", "label_directions", "pretrain_directions", "label_dof",
    "unique_labels")

PRIMARY = l11.Study(PROTOCOL.pilot, 1, (BUDGET,), l11.PRIMARY.n_diag)
SMOKE = l11.Study(None, 1, (BUDGET,), l11.SMOKE.n_diag)


class Frozen(NamedTuple):
    """One frozen encoder: token function, PRETRAIN tokens and the L03 TOKEN_PCA state."""
    encode: Callable
    pretrain: np.ndarray
    center: np.ndarray
    basis: np.ndarray


def pair_sha256(first, second):
    """L03 digest of a normalizer (mean, scale) or a readout (center, loadings)."""
    return e0._sha256((array_sha256(first) + array_sha256(second)).encode())


def fit_encoder(arm, rows, profile, init_id, device):
    """(ArmResult, L03 FIT row, Frozen or None) of one arm, from a single fit_arm call."""
    result = fit_arm(arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN,
                     pre_dev_role=PRE_DEV, seed=e0.SEED, world_id=profile.world_id,
                     recipe=profile.recipe, architecture=e0.ARCHITECTURE, device=device,
                     init_id=init_id, final=True)
    fit, digests = result.fit, result.digests
    if fit.status == INCOMPLETE_INTERRUPTED:
        raise KeyboardInterrupt(f"{arm} was interrupted")
    l03.check_final(result, profile.recipe)
    control, loss_units = e0.CONTROLS[arm]
    row = {"record": l03.FIT, "arm": arm, "readout": UNSUPERVISED, "dim": DIM, "role": PRETRAIN,
           "control": control, "loss_units": loss_units, "encoder_fit_role": PRETRAIN,
           "readout_fit_role": PRETRAIN, "status": fit.status,
           "checkpoint_epoch": result.selected_epoch, "updates": fit.updates,
           "budget_updates": fit.budget, "epochs_scored": len(fit.scores),
           "pretrain_sha256": digests["pretrain"], "pre_dev_sha256": digests["pre_dev"],
           "fitted_pretrain_sha256": digests["fitted_pretrain"],
           "initial_encoder_sha256": digests["initial_encoder"],
           "state_sha256": digests["checkpoint"]}
    if fit.budget:
        row["checkpoint_rule"] = PROTOCOL.checkpoint_rule
    if fit.scores:
        last = fit.scores[-1]
        row.update(last_mse=last.mse, last_target_variance=last.target_variance)
    if fit.status != COMPLETE:
        return result, row, None
    normalizer = fit.checkpoint.normalizer
    row["normalizer_sha256"] = pair_sha256(normalizer.mean, normalizer.scale)
    model = restore_arm(arm, fit.checkpoint, device=device)
    encode = partial(column_latents, model, normalizer, device=device)
    pretrain = encode(rows[PRETRAIN])
    if not np.isfinite(pretrain).all():
        row["status"] = l03.READOUT_NONFINITE
        return result, row, None
    center, basis = fit_token_pca(pretrain)
    row["readout_sha256"] = pair_sha256(center, basis)
    return result, row, Frozen(encode, pretrain, center, basis)


def freeze_encoders(rows, profile, init_id, device):
    """{arm: ArmResult} and {arm: (FIT row, Frozen or None)} of the four L11 encoder arms."""
    results, encoders = {}, {}
    # ponytail: keeps four 16 MB PRETRAIN token matrices; keep covariances if rows or arms grow.
    for arm in ENCODERS:
        result, row, frozen = fit_encoder(arm, rows, profile, init_id, device)
        results[arm], encoders[arm] = result, (row, frozen)
        print(f"{UNSUPERVISED} {arm} fit={row['status']}", flush=True)
    if len({result.digests["initial_encoder"] for result in results.values()}) != 1:
        raise ValueError("encoder arms do not share one initial encoder")
    return results, encoders


def supervised_direction(tokens, labels):
    """(status, unit direction or None): covariance of centered tokens (n, 512) with labels."""
    tokens, labels = (np.asarray(part, dtype=np.float64) for part in (tokens, labels))
    if not np.isfinite(tokens).all():
        return DIRECTION_NONFINITE, None
    with np.errstate(over="ignore", invalid="ignore"):
        centered = tokens - tokens.mean(axis=0)
        covariance = centered.T @ (labels - labels.mean()) / len(labels)
        norm = np.linalg.norm(covariance)
    if not np.isfinite(norm):
        return DIRECTION_NONFINITE, None
    if norm <= DIRECTION_TOLERANCE * np.abs(tokens).max():
        return DIRECTION_DEGENERATE, None
    return COMPLETE, covariance / norm


def supervised_projection(tokens, labels, pretrain):
    """(status, loadings (512, 8) or None) from labeled TRAIN tokens and PRETRAIN tokens.

    Removing the direction first makes the TOKEN_PCA fit return directions of its complement.
    """
    status, direction = supervised_direction(tokens, labels)
    if direction is None:
        return status, None
    pretrain = np.asarray(pretrain, dtype=np.float64)
    residual = pretrain - np.outer(pretrain @ direction, direction)
    basis = np.column_stack([direction, fit_token_pca(residual)[1][:, :DIM - 1]])
    if not np.allclose(basis.T @ basis, np.eye(DIM), rtol=0.0, atol=ORTHOGONALITY_TOLERANCE):
        return COMPLEMENT_DEGENERATE, None
    return COMPLETE, basis


def _project(center, basis, tokens):
    return (tokens - center) @ basis


def role_tokens(encoders, x):
    """{arm: frozen tokens (n, 512) of observed rows}, None for an arm without an encoder."""
    return {arm: None if frozen is None else frozen.encode(x)
            for arm, (_, frozen) in encoders.items()}


def fit_projections(encoders, train, y_train):
    """{((readout, arm), task position): (status, fields, project)} of both readouts.

    train and y_train are HEAD_TRAIN only, cut to BUDGET here. An unusable projection keeps its
    fields with project None.
    """
    found = {}
    for arm, position in product(encoders, range(len(y_train))):
        row, frozen = encoders[arm]
        bases = dict.fromkeys(READOUTS, (row["status"], None))
        if frozen is not None:
            bases[UNSUPERVISED] = COMPLETE, frozen.basis
            bases[SUPERVISED] = supervised_projection(
                train[arm][:BUDGET], y_train[position][:BUDGET], frozen.pretrain)
        for readout, (status, basis) in bases.items():
            fields = {**CAPACITY, **PROJECTIONS[readout], "encoder_fit_role": PRETRAIN,
                      "control": e0.CONTROLS[arm][0], "state_sha256": row["state_sha256"]}
            project = None
            if basis is not None:
                fields["readout_sha256"] = pair_sha256(frozen.center, basis)
                project = partial(_project, frozen.center, basis)
            found[(readout, arm), position] = status, fields, project
    return found


def fit_heads(projections, train, dev, y_train, y_dev, world_id):
    """Projections, with a nonfinite one marked unusable, and {projection key: HeadResult}."""
    checked, fits = {}, {}
    for key, projection in projections.items():
        (_, arm), position = key
        found, features = l11.head_features({key: projection}, train[arm], dev[arm])
        checked.update(found)
        labels = (y[position:position + 1] for y in (y_train, y_dev))
        heads = l11.fit_heads(features, *labels, (BUDGET,), world_id)
        fits.update({key: fit for fit in heads.values()})
    return checked, fits


def head_rows(tasks, projections, fits, labels, truths, diag):
    """HEAD row of every arm, readout and task, and {projection key: (4, n) DIAG terms}."""
    rows, terms = [], {}
    for key, (status, fields, project) in projections.items():
        owner, position = key
        row = {"record": l11.HEAD, **l11._owner(owner), **fields, **l11._setting(BUDGET),
               **labels[position, BUDGET], "family": tasks[position].family,
               "task": tasks[position].number, "input_dim": DIM, "status": status}
        fit = fits.get(key)
        if fit is not None:
            row.update(l11._fit_fields(fit))
            if fit.status == COMPLETE:
                z = project(diag[owner[1]])
                if np.isfinite(z).all():
                    q = predict_proba(fit.head, z)
                    terms[key] = l11.row_terms(
                        truths[position], np.log(np.stack([1.0 - q, q])))
                    row.update(l11._means(terms[key]))
                else:
                    row["status"] = l11.DIAG_NONFINITE
        rows.append(row)
    return rows, terms


def contrast_rows(tasks, terms):
    """SUPERVISED_TOKEN minus TOKEN_PCA within each arm and task, paired over DIAG rows."""
    rows = []
    for (left, right), (position, task), metric in product(PAIRS, enumerate(tasks), l11.METRICS):
        row = {"record": r0.CONTRAST, **l11._owner(left), **l11._owner(right, "reference_"),
               **l11._setting(BUDGET), "unique_labels": CAPACITY["unique_labels"],
               "family": task.family, "task": task.number, "metric": metric,
               "status": r0.PAIR_UNUSABLE}
        pair = [terms.get((owner, position)) for owner in (left, right)]
        if all(part is not None for part in pair):
            index = l11.MEASURES.index(metric)
            row.update(status=COMPLETE, **l11._contrast(*(part[index] for part in pair)))
        rows.append(row)
    return rows


def setup_payload(study, profile, tasks):
    """The L11 choices with both readouts and their capacity, as JSON types."""
    return {**l11.setup_payload(study, profile, tasks), "arms": ENCODERS, "readouts": READOUTS,
            "pairs": PAIRS, "capacity": CAPACITY, "projections": PROJECTIONS,
            "direction_tolerance": DIRECTION_TOLERANCE,
            "orthogonality_tolerance": ORTHOGONALITY_TOLERANCE}


def run(study, *, device):
    """(aggregate table, {arm: ArmResult}, private manifest) of one study."""
    device, profile = resolve_device(device), l03.screen_for(study.unit).profile
    init_id, world = PROTOCOL.pilot.init_id, make_world(PROTOCOL.seed, profile.world_id)
    tasks = l11.make_tasks(world, study.n_tasks)
    setup = json.dumps(setup_payload(study, profile, tasks), sort_keys=True)
    print(f"setup={setup}", flush=True)
    fit_rows = a1._fit_rows(LINEAR_SHARED, profile)
    results, encoders = freeze_encoders(fit_rows, profile, init_id, device)
    x_train, y_train = l11.draw_labeled(world, tasks, HEAD_TRAIN, TRAIN_ROWS)
    train = role_tokens(encoders, x_train)
    projections = fit_projections(encoders, train, y_train)
    x_dev, y_dev = l11.draw_labeled(world, tasks, HEAD_DEV, DEV_ROWS)
    dev = role_tokens(encoders, x_dev)
    projections, fits = fit_heads(projections, train, dev, y_train, y_dev, world.world_id)
    labels = l11.label_fields(y_train, y_dev, study.budgets)
    x = sample_rows(world, DIAG, study.n_diag, replicate=l11.REPLICATE)
    latent = l11.true_factors(world, DIAG, study.n_diag)
    truths, benchmarks = l11.benchmark(world, tasks, x, latent)
    heads, terms = head_rows(
        tasks, projections, fits, labels, truths, role_tokens(encoders, x))
    payload = e0.recipe_payload(profile)
    recipe = json.dumps(payload, sort_keys=True)
    sets = {role: {"n": len(part), "sha256": array_sha256(part)}
            for role, part in fit_rows.items()}
    identity = {
        "profile": profile.name, "cell": world.kind, "seed": world.seed,
        "scope": l03.SMOKE_ONLY if study.unit is None else l03.PILOT_MECHANISTIC,
        "world_id": world.world_id, "init_id": init_id, "device": str(device),
        "setup_sha256": e0._sha256(setup.encode()), "recipe_sha256": e0._sha256(recipe.encode())}
    shared = {
        **identity, "loadings_sha256": array_sha256(world.loadings),
        "pretrain_sha256": sets[PRETRAIN]["sha256"], "pre_dev_sha256": sets[PRE_DEV]["sha256"],
        "replicate": l11.REPLICATE, "tasks_per_family": study.n_tasks, "slope": l11.SLOPE,
        "intercept": l11.INTERCEPT, "n_head_train": TRAIN_ROWS, "n_head_dev": DEV_ROWS,
        "n_diag": study.n_diag, "head_train_x_sha256": array_sha256(x_train),
        "head_dev_x_sha256": array_sha256(x_dev), "diag_x_sha256": array_sha256(x)}
    fitted = [{**row, "access": l11.FIT_ACCESS} for row, _ in encoders.values()]
    rows = [*fitted, *benchmarks, *heads, *contrast_rows(tasks, terms)]
    table = pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))
    manifest = {
        **identity, **payload, "checkpoint_rule": PROTOCOL.checkpoint_rule, "sets": sets,
        "token_pca_sha256": {arm: row.get("readout_sha256") for arm, (row, _) in encoders.items()},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    return table, results, manifest


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L13 supervised projection control")
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--checkpoint-dir", type=Path,
                        help="new private local directory for the four fitted encoder states")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    args = parser.parse_args(argv)
    paths = [path for path in (args.output, args.checkpoint_dir) if path is not None]
    if len({path.resolve() for path in paths}) < len(paths):
        parser.error("--output and --checkpoint-dir must differ")
    for path in paths:
        e0._check_new(path)
    table, results, manifest = run(SMOKE if args.smoke else PRIMARY, device=args.device)
    digest = e0.publish(table, args.output, checkpoint_dir=args.checkpoint_dir, results=results,
                        manifest=manifest)
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
