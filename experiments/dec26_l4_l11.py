"""L11 label efficiency of frozen representations on shared-latent and private-column tasks.

CLI: python -m experiments.dec26_l4_l11 --device DEVICE --output CSV [--smoke]
Exit status is 0 for a published table, even when an arm or head failed, so read the status
column. An error or interrupt publishes nothing, and an existing output is never overwritten.

Order: tasks are declared first. L03 freeze_arms then fits and freezes every encoder and readout
on PRETRAIN. HEAD_TRAIN and HEAD_DEV are drawn next and every head is fitted, and DIAG is drawn
last, so no fit or selection can read it. freeze_arms also fits PCA and MASKED_RIDGE, which are
not arms here. FIT rows keep the L03 digests, comparable on the same device and versions.

Tasks: P(Y = 1) = expit(SLOPE * direction @ v + INTERCEPT) with a Gaussian unit direction. A
SHARED_LATENT task has v = the 4 true factors, a PRIVATE_COLUMNS task the 16 private columns.
Both logits have variance SLOPE^2. Domain 16 keys directions by world, family and task, domain
17 keys label uniforms by world, family, task, role and replicate.

Heads: the T0 logistic fit_head with its whole candidate grid for every arm, task and budget. A
budget is a prefix of one HEAD_TRAIN label sequence. Candidates are selected on the same 2048
HEAD_DEV labels, which come on top of the budget, so train_labels and dev_labels are separate.
n_coefficients counts the solver parameters, input_dim weights and one intercept; the weight of
an inactive column stays at zero. RAW has 64 inputs, so it is a reference, not a matched control.

Access: access names what a forecast may use, truth_access what the scoring probability
conditions on. Features and heads get observed rows and labels only, never factors, directions
or probabilities. The observed-X probability of a shared task is the L10 Gaussian posterior
integrated with 64 nodes. That of a private task is its known logistic, so it has no separate
latent comparator. Both are known-generator benchmarks, not learners. A nonlinear world raises.

Scores: DIAG has no labels. HEAD rows hold expected scores under the observed-X probability, and
excess is over that Bayes rule: mean KL for log loss, mean squared difference for Brier.
PRIVILEGED_LATENT risk is separate and never the reference of a head. PAIRED_REGRET scores the
observed-X rule under the latent probability.

Table: FIT rows, BAYES_RISK and PAIRED_REGRET rows per task, HEAD rows per task with the family
AVERAGE, then CONTRAST rows, JEPA minus reference, so negative favors JEPA. Contrast errors are
over the shared DIAG rows, conditional on one world, the tasks, labels, fits and heads. Contrasts
share rows and are dependent. A failed arm or head keeps its rows with a status and no scores,
and its average and contrasts are withheld. --smoke is the L03 smoke world, labeled SMOKE_ONLY.

Design effect: each contrast holds one difference per independent DIAG row, with tasks averaged
within it first. deff is the fixed R0 value; its root scales the SEM and the Wald half-widths.
"""
import argparse
import json
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL, Unit
from experiments.dec26_l4_l10 import (
    BAYES_RISK, INTERCEPT, OBSERVED_X, ORDERS, PAIRED_REGRET, PRIVILEGED_LATENT, SLOPE, TOLERANCE,
    _log_bernoulli, expected_scores, log_loss_regret, logistic_normal, projected_posterior)
from experiments.jepa_cond.audit_metrics import paired_contrast
from experiments.masked_night_data import (
    _NOISE_SD, DIAG, HEAD_DEV, HEAD_TRAIN, LINEAR_SHARED, N_FACTORS, PRIVATE_COLUMNS, PRIVATE_DIM,
    ROLES, _draw_source, _rng, make_world, sample_rows)
from experiments.masked_night_heads import (
    BUDGETS, CANDIDATES, DEV_ROWS, LOGISTIC, TRAIN_ROWS, fit_head, predict_proba)
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_train import COMPLETE, resolve_device

SHARED, PRIVATE = "SHARED_LATENT", "PRIVATE_COLUMNS"
FAMILIES = {SHARED: N_FACTORS, PRIVATE: PRIVATE_DIM}
REPLICATE, AVERAGE, HEAD = 60_000, "AVERAGE", "HEAD"
HEAD_NONFINITE, DIAG_NONFINITE = "HEAD_FEATURES_NONFINITE", "DIAG_FEATURES_NONFINITE"
TASKS_INCOMPLETE = "TASKS_INCOMPLETE"
FIT_ACCESS = "UNLABELED_PRETRAIN_AND_PRE_DEV_X"
HEAD_ACCESS = "FROZEN_FEATURES_WITH_HEAD_TRAIN_AND_HEAD_DEV_LABELS"
INTERVAL = "ASYMPTOTIC_WALD_CONDITIONAL_ON_TASKS_LABELS_AND_FITS"
MEASURES = ("log_loss", "brier", "excess_log_loss", "excess_brier")
METRICS = MEASURES[:2]
ENCODER_ARMS = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, FROZEN_RANDOM)
OWNERS = (*((l03.READOUT.name, arm) for arm in ENCODER_ARMS), (l03.DIRECT, RAW))
PAIRS = tuple((OWNERS[0], reference) for reference in OWNERS[1:4])
COLUMNS = (
    "profile", "scope", "cell", "seed", "world_id", "init_id", "device", "setup_sha256",
    "recipe_sha256", "loadings_sha256", "pretrain_sha256", "pre_dev_sha256", "replicate",
    "tasks_per_family", "slope", "intercept", "n_head_train", "n_head_dev", "n_diag",
    "head_train_x_sha256", "head_dev_x_sha256", "diag_x_sha256", "record", "role", "access",
    "truth_access", "readout", "arm", "reference_readout", "reference_arm", "control", "dim",
    "status", "state_sha256", "checkpoint_rule", "checkpoint_epoch", "updates",
    "budget_updates", "epochs_scored", "loss_units", "last_mse", "last_target_variance",
    "ridge", "fit_rank", "encoder_fit_role", "readout_fit_role", "fitted_pretrain_sha256",
    "initial_encoder_sha256", "normalizer_sha256", "readout_sha256", "family", "task",
    "direction", "factors_sha256", "quadrature_order", "quadrature_change", "head",
    "train_labels", "dev_labels", "n_train_positive", "n_dev_positive", "train_labels_sha256",
    "dev_labels_sha256", "labels_sha256", "input_dim", "active_dim", "n_coefficients",
    "candidate_status", "selected_l2", "selected_max_iterations", "train_log_loss",
    "train_brier", "dev_log_loss", "dev_brier", *MEASURES, "metric", "n_pairs", "deff", "delta",
    "se", "lo95", "hi95", "interval")

_DIRECTION_KEY, _LABEL_KEY = 16, 17


@dataclass(frozen=True)
class Study:
    """L01 unit, None for the L03 smoke world, with the sizes of one run type."""
    unit: Optional[Unit]
    n_tasks: int
    budgets: tuple
    n_diag: int


PRIMARY = Study(PROTOCOL.pilot, 2, BUDGETS, 8192)
SMOKE = Study(None, 1, BUDGETS[:1], 256)


class Task(NamedTuple):
    """Generator-side label law: family, number within it and unit direction."""
    family: str
    number: int
    direction: tuple


def make_tasks(world, n_tasks):
    """n_tasks fixed tasks per family, from the world seed and identifier only."""
    tasks = []
    for code, (family, dim) in enumerate(FAMILIES.items()):
        for number in range(n_tasks):
            rng = _rng(world.seed, _DIRECTION_KEY, world.world_id, code, number)
            direction = rng.standard_normal(dim)
            direction /= np.linalg.norm(direction)
            tasks.append(Task(family, number, tuple(direction.tolist())))
    return tasks


def label_uniforms(world, task, role, n):
    """Label uniforms (n,) of one task, role and REPLICATE; a smaller n is a prefix."""
    key = (_LABEL_KEY, world.world_id, list(FAMILIES).index(task.family), task.number,
           ROLES.index(role), REPLICATE)
    sequence = np.random.SeedSequence(world.seed, spawn_key=key)
    return np.random.Generator(np.random.PCG64(sequence)).random(n)


def true_factors(world, role, n):
    """Privileged: latent factors (n, 4) behind the REPLICATE rows of one role."""
    return np.ascontiguousarray(_draw_source(world, role, n, REPLICATE)[0])


def label_log_proba(task, x, latent):
    """Label law log P(Y = y) as (2, n); only a shared task reads the true factors latent."""
    inputs = latent if task.family == SHARED else x[:, list(PRIVATE_COLUMNS)]
    return _log_bernoulli(SLOPE * (inputs @ np.array(task.direction)) + INTERCEPT)


def draw_labeled(world, tasks, role, n):
    """Observed rows (n, 64) and labels (t, n) of one role; the factors stay inside."""
    x, latent = sample_rows(world, role, n, replicate=REPLICATE), true_factors(world, role, n)
    y = [label_uniforms(world, task, role, n) < np.exp(label_log_proba(task, x, latent)[1])
         for task in tasks]
    return x, np.array(y, dtype=np.int64)


def observed_log_proba(world, task, x):
    """log P(Y = y | x) as (2, n) of one task in a linear world, and its quadrature fields."""
    if world.nonlinear:
        raise ValueError(f"the posterior needs a {LINEAR_SHARED} world, got {world.kind}")
    if task.family == PRIVATE:
        return label_log_proba(task, x, None), {"quadrature_order": 0}
    mean, variance = projected_posterior(x, world.loadings, _NOISE_SD, [task.direction])
    coarse, fine = (
        logistic_normal(SLOPE * mean + INTERCEPT, SLOPE ** 2 * variance, order)[:, 0]
        for order in ORDERS[-2:])
    change = float(np.abs(np.exp(fine[1]) - np.exp(coarse[1])).max())
    if not change <= TOLERANCE:
        raise ArithmeticError(f"quadrature did not converge, largest change {change}")
    return fine, {"quadrature_order": ORDERS[-1], "quadrature_change": change}


def row_terms(truth, forecast):
    """MEASURES of each row as (4, n), for log probabilities (2, n) of truth and forecast."""
    excess_brier = (np.exp(truth[1]) - np.exp(forecast[1])) ** 2
    return np.stack([*expected_scores(truth, forecast), log_loss_regret(truth, forecast),
                     excess_brier])


def _means(terms):
    return dict(zip(MEASURES, terms.mean(axis=1)))


def _owner(owner, prefix=""):
    return {f"{prefix}readout": owner[0], f"{prefix}arm": owner[1]}


def _setting(budget):
    return {"role": DIAG, "access": HEAD_ACCESS, "truth_access": OBSERVED_X, "head": LOGISTIC,
            "train_labels": budget, "dev_labels": DEV_ROWS}


def head_features(arms, x_train, x_dev):
    """Arms, with a nonfinite one marked unusable, and {owner: (train, dev)} features."""
    checked, features = {}, {}
    for owner, (status, state, encode) in arms.items():
        if encode is not None:
            pair = encode(x_train), encode(x_dev)
            if all(np.isfinite(z).all() for z in pair):
                features[owner] = pair
            else:
                status, encode = HEAD_NONFINITE, None
        checked[owner] = status, state, encode
    return checked, features


def fit_heads(features, y_train, y_dev, budgets, world_id):
    """{(owner, task position, budget): HeadResult} from frozen features and labels only."""
    fits = {}
    # ponytail: 60 serial logistic fits; use the T0 process pool if arms, tasks or budgets grow.
    for owner, position, budget in product(features, range(len(y_train)), budgets):
        train, dev = features[owner]
        fits[owner, position, budget] = fit_head(
            LOGISTIC, train, y_train[position], dev, y_dev[position], train_role=HEAD_TRAIN,
            dev_role=HEAD_DEV, budget=budget, seed=PROTOCOL.seed, world_id=world_id)
    return fits


def label_fields(y_train, y_dev, budgets):
    """{(task position, budget): label counts and digests}, shared by every arm."""
    return {(position, budget): {
        "n_train_positive": int(train[:budget].sum()), "n_dev_positive": int(dev.sum()),
        "train_labels_sha256": array_sha256(train[:budget]),
        "dev_labels_sha256": array_sha256(dev)}
        for position, (train, dev) in enumerate(zip(y_train, y_dev)) for budget in budgets}


def _fit_fields(fit):
    fields = {"status": fit.status, "active_dim": fit.active_dim,
              "n_coefficients": fit.input_dim + 1, "labels_sha256": fit.labels_sha256,
              "candidate_status": "/".join(item.status for item in fit.candidates)}
    if fit.status == COMPLETE:
        fields.update(
            selected_l2=fit.selected.l2, selected_max_iterations=fit.selected.iterations,
            train_log_loss=fit.train_score.log_loss, train_brier=fit.train_score.brier,
            dev_log_loss=fit.dev_score.log_loss, dev_brier=fit.dev_score.brier)
    return fields


def benchmark(world, tasks, x, latent):
    """Observed-X log probabilities (2, n) per task, with the known-generator risk rows."""
    truths, rows, factors = [], [], {"factors_sha256": array_sha256(latent)}
    for task in tasks:
        observed, quadrature = observed_log_proba(world, task, x)
        truths.append(observed)
        found = [(BAYES_RISK, OBSERVED_X, OBSERVED_X, observed, observed, quadrature)]
        if task.family == SHARED:
            latent_rule = label_log_proba(task, x, latent)
            found += [(BAYES_RISK, PRIVILEGED_LATENT, PRIVILEGED_LATENT, latent_rule, latent_rule,
                       {"quadrature_order": 0, **factors}),
                      (PAIRED_REGRET, OBSERVED_X, PRIVILEGED_LATENT, latent_rule, observed,
                       {**quadrature, **factors})]
        for record, access, truth_access, truth, forecast, fields in found:
            rows.append({
                "record": record, "role": DIAG, "access": access, "truth_access": truth_access,
                "status": COMPLETE, "family": task.family, "task": task.number,
                "direction": "/".join(map(str, task.direction)), **fields,
                **_means(row_terms(truth, forecast))})
    return truths, rows


def head_rows(tasks, budgets, arms, fits, labels, truths, x):
    """HEAD rows with family averages, and {(owner, budget, family, task): (4, n) terms}."""
    rows, terms = [], {}
    for owner, (status, state, encode) in arms.items():
        z = None if encode is None else encode(x)
        finite = z is not None and np.isfinite(z).all()
        for budget in budgets:
            shared = {"record": HEAD, **_owner(owner), **state, **_setting(budget),
                      "input_dim": state["dim"]}
            for position, task in enumerate(tasks):
                row = {**shared, **labels[position, budget], "family": task.family,
                       "task": task.number, "status": status}
                fit = fits.get((owner, position, budget))
                if fit is not None:
                    row.update(_fit_fields(fit))
                if fit is not None and fit.status == COMPLETE:
                    if finite:
                        q = predict_proba(fit.head, z)
                        found = row_terms(truths[position], np.log(np.stack([1.0 - q, q])))
                        terms[owner, budget, task.family, task.number] = found
                        row.update(_means(found))
                    else:
                        row["status"] = DIAG_NONFINITE
                rows.append(row)
            for family in FAMILIES:
                row = {**shared, "family": family, "task": AVERAGE, "status": TASKS_INCOMPLETE}
                parts = [terms.get((owner, budget, family, task.number))
                         for task in tasks if task.family == family]
                if all(part is not None for part in parts):
                    found = terms[owner, budget, family, AVERAGE] = np.mean(parts, axis=0)
                    row.update(status=COMPLETE, **_means(found))
                rows.append(row)
    return rows, terms


def _contrast(left, right):
    """Paired contrast over DIAG rows, with SEM and half-widths scaled by sqrt(r0.DEFF).

    As in R0 the bounds move by an increment, so a deff of 1.0 reproduces paired_contrast.
    """
    fields = {"deff": r0.DEFF, **paired_contrast(left, right)}
    if fields["se"] is not None:
        scale = r0.DEFF ** 0.5
        extra = (scale - 1.0) * (fields["hi95"] - fields["delta"])
        fields.update(se=scale * fields["se"], lo95=fields["lo95"] - extra,
                      hi95=fields["hi95"] + extra, interval=INTERVAL)
    return fields


def contrast_rows(tasks, budgets, terms):
    """JEPA minus each reference at equal budgets, paired over the shared DIAG rows."""
    groups = [*((task.family, task.number) for task in tasks),
              *((family, AVERAGE) for family in FAMILIES)]
    rows = []
    for (left, right), budget, group, metric in product(PAIRS, budgets, groups, METRICS):
        row = {"record": r0.CONTRAST, **_owner(left), **_owner(right, "reference_"),
               **_setting(budget), "family": group[0], "task": group[1], "metric": metric,
               "status": r0.PAIR_UNUSABLE}
        pair = [terms.get((owner, budget, *group)) for owner in (left, right)]
        if all(part is not None for part in pair):
            row.update(status=COMPLETE, **_contrast(
                *(part[MEASURES.index(metric)] for part in pair)))
        rows.append(row)
    return rows


def setup_payload(study, profile, tasks):
    """Every fixed choice of one run type with its task directions, as JSON types."""
    return {**asdict(study), "seed": PROTOCOL.seed, "world_id": profile.world_id,
            "init_id": PROTOCOL.pilot.init_id, "cell": LINEAR_SHARED, "replicate": REPLICATE,
            "direction_key": _DIRECTION_KEY, "label_key": _LABEL_KEY, "slope": SLOPE,
            "intercept": INTERCEPT, "tasks": [task._asdict() for task in tasks],
            "head_train_rows": TRAIN_ROWS, "head_dev_rows": DEV_ROWS, "arms": OWNERS,
            "pairs": PAIRS, "head": LOGISTIC,
            "candidates": [asdict(recipe) for recipe in CANDIDATES[LOGISTIC]],
            "orders": ORDERS[-2:], "tolerance": TOLERANCE, "noise_sd": _NOISE_SD.tolist()}


def run(study, *, device):
    """Aggregate table of one study: declare tasks, freeze, fit heads, then draw DIAG."""
    device, profile = resolve_device(device), l03.screen_for(study.unit).profile
    init_id, world = PROTOCOL.pilot.init_id, make_world(PROTOCOL.seed, profile.world_id)
    tasks = make_tasks(world, study.n_tasks)
    setup = json.dumps(setup_payload(study, profile, tasks), sort_keys=True)
    print(f"setup={setup}", flush=True)
    encoders, records = l03.freeze_arms(LINEAR_SHARED, profile, init_id, device=device)
    x_train, y_train = draw_labeled(world, tasks, HEAD_TRAIN, TRAIN_ROWS)
    x_dev, y_dev = draw_labeled(world, tasks, HEAD_DEV, DEV_ROWS)
    arms, features = head_features({owner: encoders[owner] for owner in OWNERS}, x_train, x_dev)
    fits = fit_heads(features, y_train, y_dev, study.budgets, world.world_id)
    labels = label_fields(y_train, y_dev, study.budgets)
    x = sample_rows(world, DIAG, study.n_diag, replicate=REPLICATE)
    truths, benchmarks = benchmark(world, tasks, x, true_factors(world, DIAG, study.n_diag))
    heads, terms = head_rows(tasks, study.budgets, arms, fits, labels, truths, x)
    recipe = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    identity = {
        "profile": profile.name, "cell": world.kind, "seed": world.seed,
        "scope": l03.SMOKE_ONLY if study.unit is None else l03.PILOT_MECHANISTIC,
        "world_id": world.world_id, "init_id": init_id, "device": str(device),
        "setup_sha256": e0._sha256(setup.encode()), "recipe_sha256": e0._sha256(recipe.encode()),
        "loadings_sha256": array_sha256(world.loadings),
        "pretrain_sha256": records[0]["pretrain_sha256"],
        "pre_dev_sha256": records[0]["pre_dev_sha256"], "replicate": REPLICATE,
        "tasks_per_family": study.n_tasks, "slope": SLOPE, "intercept": INTERCEPT,
        "n_head_train": TRAIN_ROWS, "n_head_dev": DEV_ROWS, "n_diag": study.n_diag,
        "head_train_x_sha256": array_sha256(x_train), "head_dev_x_sha256": array_sha256(x_dev),
        "diag_x_sha256": array_sha256(x)}
    fitted = [{**row, "access": FIT_ACCESS} for row in records
              if (row["readout"], row["arm"]) in OWNERS]
    rows = [*fitted, *benchmarks, *heads, *contrast_rows(tasks, study.budgets, terms)]
    return pd.DataFrame([{**identity, **row} for row in rows], columns=list(COLUMNS))


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L11 label efficiency by task family")
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table = run(SMOKE if args.smoke else PRIMARY, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
