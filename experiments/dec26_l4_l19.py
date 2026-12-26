"""L19 PRETRAIN sample-size curve at equal updates and at equal epochs on one linear world.

CLI: python -m experiments.dec26_l4_l19 --n-pretrain {8192,32768,65536} --source-csv CSV
     [--checkpoint-dir DIR] --device cuda:0 --output CSV
--checkpoint-dir is the private L13 directory, required at 8192 and refused above it. Exit status
is 0 for a published table even when a checkpoint failed, so read the status columns. An identity
or digest mismatch or an interrupt publishes nothing, and nothing is overwritten.

Budgets: EQUAL_UPDATES is the state after the 1,280 updates of the anchor, at epoch 40, 10 or 5.
EQUAL_EPOCHS is the state after epoch 40. Above the anchor one fit per objective supplies both,
captured at those fixed epochs whatever their scores. The anchor fits nothing: its L13 states
pass the L12 loader and each carries both labels, as do the two controls of every size.

Cohorts: each PRETRAIN cohort is the next smaller one followed by the later rows of its own draw,
so prefixes are exact even if a matrix product rounds differently at another size. COHORT rows
hold the digest of every prefix and role. NORM is replicate 7, and base b of CAL, HOLD or ALT is
replicate 85000 + b of its role. They are common to all sizes, budgets and views.

Status: fit_status describes the whole fit and checkpoint_status one state. A state that was not
reached, has a nonviable PRE_DEV score, nonfinite tokens or a readout rank below 8 is reported
and never screened, so its pairs are PAIR_UNUSABLE. A state reached before a later failure stays
usable. The anchor states are scored again on PRE_DEV, so one rule covers every size.

Gate: the printed gate line has fit seconds and both statuses, and comes before NORM is drawn. It
is the only input to the decision about the next size. Seconds stay out of the table.

Table: FIT, ARM and CONTRAST rows follow L12, once per budget label. An alarm before onset_tick
is the first hit of its path and costs the full loss_cap. CONTRAST rows are JEPA minus one
reference at one size and budget, to be read beside both attained HOLD risks. Rows that share a
state or bases are dependent. One world, one initialization: sizes are described, not tested.
"""
import argparse
import json
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.dec26_l4_l13 import pair_sha256
from experiments.dec26_l4_l14 import _status
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, PRE_DEV, PRETRAIN, TICKS, make_target, make_world, sample_pair,
    sample_rows)
from experiments.masked_night_linear import PCA
from experiments.masked_night_monitor import MEAN_BANK, OK, first_alarms
from experiments.masked_night_readout_ablation import column_latents
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, array_sha256, state_sha256)
from experiments.masked_night_tokens import fit_normalizer
from experiments.masked_night_train import COMPLETE

STUDY, SIZES = l12.PRIMARY, (8192, 32768, 65536)
EQUAL_UPDATES, EQUAL_EPOCHS = "EQUAL_UPDATES", "EQUAL_EPOCHS"
BUDGETS = (EQUAL_UPDATES, EQUAL_EPOCHS)
TRAINED, CONTROLS = (JEPA, RECONSTRUCTION), (FROZEN_RANDOM, PCA)
ARMS, REFERENCES = (*TRAINED, *CONTROLS), (RECONSTRUCTION, FROZEN_RANDOM)
WIDTH = l12.DIMS[0]
NORM_REPLICATE, FIRST_REPLICATE = 7, 85000
DESIGN, COHORT = "PRETRAIN_SIZE_CURVE", "COHORT"
RANK_DEFICIENT = "RANK_DEFICIENT_READOUT"
SCORE = ("mse", "target_variance", "prediction_variance", "skill")
LABEL = ("budget", "planned_epoch", "planned_updates", "width", "dim_matched")
SIDE = (
    "arm", "readout", "rank", "control", "shared_state", "checkpoint_epoch", "updates",
    "checkpoint_status", *l03.OWNED)
COLUMNS = (
    "source", "protocol", "scope", "design", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "source_csv_sha256", "manifest_sha256",
    "n_pretrain", "pretrain_sha256", "n_pre_dev", "pre_dev_sha256", "norm_sha256",
    "norm_replicate", "cal_sha256", "n_norm", "n_cal", "n_hold", "n_alt", "bank", "stratum",
    *l12.HORIZON, "record", *LABEL, *SIDE, *(f"reference_{name}" for name in SIDE),
    "initial_encoder_sha256", "fit_status", "fit_updates", "budget_updates", "loss_units",
    *SCORE, "role", "n_rows", "n_base", "first_replicate", "rows_sha256", "target_kind",
    "kl_alt_null", "alpha", "metric", "status", "n_active", "rank_level", "boundary", "n_failed",
    "n_invalid", "n_alarm", "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall",
    "prealarm_rate", "mean_loss", "mean_delay", *l12.RISK,
    *(f"reference_{name}" for name in l12.RISK), "n_pairs", "deff", "delta", "se", "lo95",
    "hi95", "discordant_up", "discordant_down", "interval")


class State(NamedTuple):
    """FIT fields of one frozen state and its width-8 family, None when it must not be used."""
    fields: dict
    family: Optional[l12.Family]


class SparseCapture:
    """on_score observer that keeps detached CPU copies at predeclared epochs only."""

    def __init__(self, epochs, normalizer):
        self.epochs, self.normalizer, self.kept = frozenset(epochs), normalizer, {}

    def __call__(self, score, model, updates):
        if score.epoch in self.epochs:
            self.kept[score.epoch] = score, j1.Checkpoint(
                score.epoch, updates, dict(e0.ARCHITECTURE), self.normalizer,
                a0._cpu_state(model))


def recipe_sha256(profile):
    """SHA-256 of the recipe payload, as published by E0 and L05."""
    return e0._sha256(json.dumps(e0.recipe_payload(profile), sort_keys=True).encode())


def planned_epochs(recipe, anchor):
    """{budget: epoch} of the two states that one recipe owes, given the anchor recipe."""
    epoch, rest = divmod(anchor.updates, recipe.updates // recipe.epochs)
    if rest or not 1 <= epoch <= recipe.epochs:
        raise ValueError(f"{anchor.updates} updates are not a whole epoch of this recipe")
    return {EQUAL_UPDATES: epoch, EQUAL_EPOCHS: recipe.epochs}


def fit_rows(world, recipe, sizes):
    """Nested PRETRAIN rows up to recipe.n_pretrain and the PRE_DEV rows, both replicate 0."""
    parts, start = [], 0
    for n in sizes:
        if n <= recipe.n_pretrain:
            parts.append(sample_rows(world, PRETRAIN, n)[start:])
            start = n
    return {PRETRAIN: np.concatenate(parts),
            PRE_DEV: sample_rows(world, PRE_DEV, recipe.n_pre_dev)}


def check_source(study, source_csv, rows, device):
    """{arm: FIT row} of the L05 table, which must describe the anchor prefix of these rows."""
    profile = study.screen.profile
    prefix = rows[PRETRAIN][:profile.recipe.n_pretrain]
    return l12.load_source(source_csv, study, {
        "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "profile": profile.name,
        "cell": l12.CELL, "seed": e0.SEED, "world_id": profile.world_id,
        "init_id": study.init_id, "device": str(device), "recipe_sha256": recipe_sha256(profile),
        "pretrain_sha256": array_sha256(prefix), "pre_dev_sha256": array_sha256(rows[PRE_DEV]),
        "role": PRETRAIN, "status": COMPLETE})


def narrow(families, arm):
    """The family of one arm, restricted to its width-8 view."""
    return next(family._replace(views={key: view}) for family in families
                for key, view in family.views.items() if key[1:] == (arm, WIDTH))


def view_state(family, score=None, **fields):
    """State of a one-view family; a nonviable score or a deficient readout withholds it."""
    (view,) = family.views.values()
    status = COMPLETE if score is None else _status(score)
    if status == COMPLETE and view.fields["rank"] < WIDTH:
        status = RANK_DEFICIENT
    if score is not None:
        fields.update({name: getattr(score, name) for name in SCORE})
    return State({**view.fields, **fields, "checkpoint_status": status},
                 family if status == COMPLETE else None)


def anchor_states(study, source_csv, directory, pre_dev, device):
    """{(arm, epoch): State} of the verified L13 states and PCA, with the manifest digest."""
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    profile, recipe, states = study.screen.profile, study.screen.profile.recipe, {}
    masks = j1.fixed_masks(recipe, e0.SEED, profile.world_id)
    for arm in ARMS:
        family, epoch, score = narrow(families, arm), 0, None
        (view,) = family.views.values()
        if arm in TRAINED:
            _, checkpoint, model = e0.load_private_arm(directory, arm, device=device)
            found, epoch = state_sha256(checkpoint.state), checkpoint.epoch
            l12._match(f"{arm} scored state", found, view.fields["state_sha256"])
            scorer = j1.score_checkpoint if arm == JEPA else a0.score_reconstruction
            score = scorer(model, *j1._inputs(checkpoint.normalizer, pre_dev, device), masks,
                           epoch=epoch, batch_size=recipe.batch_size)
        states[arm, epoch] = view_state(
            family, score, fit_status=COMPLETE, fit_updates=view.fields["updates"])
    return states, provenance["manifest_sha256"]


def freeze_state(arm, checkpoint, score, pretrain, fields, device):
    """State of one fitted checkpoint under its own PRETRAIN projection, or its failure."""
    status = fields["fit_status"]
    if checkpoint is not None:
        normalizer = checkpoint.normalizer
        fields = {**fields, "checkpoint_epoch": checkpoint.epoch, "updates": checkpoint.update,
                  "state_sha256": state_sha256(checkpoint.state),
                  "normalizer_sha256": pair_sha256(normalizer.mean, normalizer.scale)}
        model = a0.restore_arm(arm, checkpoint, device=device)
        encode = partial(column_latents, model, normalizer, device=device)
        if np.isfinite(encode(pretrain)).all():
            family = l12.token_family(arm, encode, pretrain, fields)
            return view_state(narrow([family], arm), score)
        status = l03.READOUT_NONFINITE
    return State({**l12._fields(arm, l12.TOKEN, WIDTH, None, **fields),
                  "checkpoint_status": status}, None)


def extension_states(study, profile, rows, epochs, initial, device):
    """{(arm, epoch): State} from one fit per trained objective, with the fit seconds by arm."""
    recipe, pretrain, states, seconds = profile.recipe, rows[PRETRAIN], {}, {}
    normalizer = fit_normalizer(pretrain, PRETRAIN)
    for arm in (*TRAINED, FROZEN_RANDOM):
        capture = SparseCapture(epochs, normalizer) if arm in TRAINED else None
        result = a0.fit_arm(
            arm, pretrain, rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
            seed=e0.SEED, world_id=profile.world_id, recipe=recipe,
            architecture=e0.ARCHITECTURE, device=device, init_id=study.init_id, final=True,
            on_score=capture)
        fit, digests = result.fit, result.digests
        if fit.status == j1.INCOMPLETE_INTERRUPTED:
            raise KeyboardInterrupt(f"{arm} was interrupted")
        l03.check_final(result, recipe)
        l12._match(f"{arm} initial encoder", digests["initial_encoder"], initial)
        planned, kept = (0,), {0: (None, fit.checkpoint)}
        if capture is not None:
            planned, kept = epochs, capture.kept
        if fit.status == COMPLETE:
            last = state_sha256(kept[max(planned)][1].state)
            l12._match(f"{arm} final state", last, digests["checkpoint"])
        fields = {"fit_status": fit.status, "fit_updates": fit.updates,
                  "budget_updates": fit.budget,
                  "initial_encoder_sha256": digests["initial_encoder"],
                  "fitted_pretrain_sha256": digests["fitted_pretrain"]}
        for epoch in planned:
            score, checkpoint = kept.get(epoch, (None, None))
            states[arm, epoch] = freeze_state(arm, checkpoint, score, pretrain, fields, device)
        seconds[arm] = round(fit.wall_seconds, 1)
    family = narrow([l12.linear_family(pretrain)], PCA)
    states[PCA, 0] = view_state(family, fit_status=COMPLETE, fit_updates=0)
    return states, seconds


def _bases(n):
    return range(FIRST_REPLICATE, FIRST_REPLICATE + n)


def _null_paths(world, role, n):
    return np.stack([sample_rows(world, role, TICKS, replicate=base) for base in _bases(n)])


def screen_states(states, world, screen):
    """NORM digest, cohort fields by role and one Detector per state.

    NORM and CAL fix every threshold before HOLD and ALT are drawn. The L12 helpers number the
    bases from their own counter, which only has to be unique and enters no measurement.
    """
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cohorts = {CAL: _null_paths(world, CAL, screen.n_cal)}
    fitted = {key: l12.fit_detectors(state.family, norm, cohorts[CAL], screen.alphas)
              for key, state in states.items() if state.family is not None}
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    cohorts[HOLD] = _null_paths(world, HOLD, screen.n_hold)
    cohorts[ALT] = np.stack(
        [sample_pair(world, target, replicate=base)[1] for base in _bases(screen.n_alt)])
    for (key, found), role in product(fitted.items(), (HOLD, ALT)):
        scored = l12.score_views(states[key].family, found, cohorts[role])
        for view, (scores, labels) in scored.items():
            found[view].failed[role] = int((labels != OK).sum())
            for alpha, threshold in found[view].thresholds.items():
                found[view].hits[role, alpha] = first_alarms(scores, threshold)
    sets = {role: {"role": role, "n_base": len(paths), "first_replicate": FIRST_REPLICATE,
                   "rows_sha256": array_sha256(paths)} for role, paths in cohorts.items()}
    sets[ALT].update(target_kind=l12.TARGET_KIND, kl_alt_null=l12.KL)
    detectors = {key: l12.Detector(state.fields["checkpoint_status"])
                 for key, state in states.items()}
    for key, found in fitted.items():
        (detectors[key],) = found.values()
    return array_sha256(norm), sets, detectors


def label_states(states, detectors, epochs, per_epoch):
    """Fields and Detectors by (budget, arm); a state that serves both budgets is repeated."""
    views, labelled = {}, {}
    for budget, arm in product(BUDGETS, ARMS):
        epoch = epochs[budget]
        key = arm, epoch if arm in TRAINED else 0
        views[budget, arm] = {
            **states[key].fields, "budget": budget, "planned_epoch": epoch,
            "planned_updates": epoch * per_epoch, "loss_units": e0.CONTROLS[arm][1],
            "shared_state": arm in CONTROLS or len(set(epochs.values())) == 1}
        labelled[budget, arm] = detectors[key]
    return views, labelled


def contrast_rows(views, detectors, sets, alphas):
    """JEPA minus each reference at one budget, with the attained HOLD risk of both."""
    for budget, reference, alpha, role in product(BUDGETS, REFERENCES, alphas, (HOLD, ALT)):
        sides = [(budget, JEPA), (budget, reference)]
        pair = [detectors[side] for side in sides]
        row = {"record": r0.CONTRAST, **sets[role], "alpha": alpha, "status": r0.PAIR_UNUSABLE}
        row.update({name: views[sides[0]].get(name) for name in LABEL})
        for prefix, side, detector in zip(("", "reference_"), sides, pair):
            row.update({prefix + name: views[side].get(name) for name in SIDE})
            risk = l12._risk(detector, alpha)
            row.update({prefix + name: value for name, value in risk.items()})
        values = [r0._base_values(role, detector.hits[role, alpha])
                  for detector in pair if detector.thresholds]
        for metric in r0.METRICS[role]:
            measured = {}
            if len(values) == 2:
                measured = {"rank_level": pair[0].thresholds[alpha].rank_level,
                            **r0._contrast(metric, values)}
            yield {**row, "metric": metric, **measured}


def run(study, size, source_csv, directory, *, device, sizes=SIZES):
    """Fit or load, freeze and screen one PRETRAIN size; returns the table and setup payload."""
    if size not in sizes or (size == sizes[0]) != (directory is not None):
        raise ValueError(f"size must be in {sizes}, with a checkpoint directory at the first only")
    device, screen, anchor = j1.resolve_device(device), study.screen, study.screen.profile
    l12._match("device", str(device), study.device)
    l12._match("anchor size", anchor.recipe.n_pretrain, sizes[0])
    profile = replace(anchor, recipe=replace(anchor.recipe, n_pretrain=size))
    recipe, epochs = profile.recipe, planned_epochs(profile.recipe, anchor.recipe)
    world = make_world(e0.SEED, profile.world_id)
    rows = fit_rows(world, recipe, sizes)
    source, manifest, seconds = check_source(study, source_csv, rows, device), None, {}
    if size == sizes[0]:
        states, manifest = anchor_states(study, source_csv, directory, rows[PRE_DEV], device)
    else:
        states, seconds = extension_states(
            study, profile, rows, sorted(epochs.values()),
            source[JEPA]["initial_encoder_sha256"], device)
    print("gate=" + json.dumps({"n_pretrain": size, "fit_seconds": seconds, "checkpoints": {
        f"{arm}@{epoch}": [state.fields["fit_status"], state.fields["checkpoint_status"]]
        for (arm, epoch), state in states.items()}}, sort_keys=True), flush=True)
    norm_sha256, sets, detectors = screen_states(states, world, screen)
    views, labelled = label_states(states, detectors, epochs, recipe.updates // recipe.epochs)
    fixed = {"norm_replicate": NORM_REPLICATE, "bank": MEAN_BANK, "stratum": CLEAN, **l12.HORIZON}
    setup = {**asdict(study), **fixed, "cell": l12.CELL, "first_replicate": FIRST_REPLICATE,
             "sizes": sizes, "budgets": BUDGETS, "arms": ARMS, "references": REFERENCES,
             "width": WIDTH, "target_kind": l12.TARGET_KIND, "kl_alt_null": l12.KL,
             "windows": r0.WIDTHS, "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
             "deff": r0.DEFF}
    prefixes = {n: array_sha256(rows[PRETRAIN][:n]) for n in sizes if n <= size}
    pre_dev = array_sha256(rows[PRE_DEV])
    shared = {
        **fixed, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": l03.PILOT_MECHANISTIC, "design": DESIGN, "profile": profile.name,
        "cell": l12.CELL, "seed": e0.SEED, "world_id": profile.world_id,
        "init_id": study.init_id, "device": str(device),
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "recipe_sha256": recipe_sha256(profile), "source_csv_sha256": study.source_sha256,
        "manifest_sha256": manifest, "n_pretrain": size, "pretrain_sha256": prefixes[size],
        "n_pre_dev": recipe.n_pre_dev, "pre_dev_sha256": pre_dev, "norm_sha256": norm_sha256,
        "cal_sha256": sets[CAL]["rows_sha256"], "n_norm": screen.n_norm, "n_cal": screen.n_cal,
        "n_hold": screen.n_hold, "n_alt": screen.n_alt}
    drawn = [*((PRETRAIN, n, 0, digest) for n, digest in prefixes.items()),
             (PRE_DEV, recipe.n_pre_dev, 0, pre_dev),
             (NORM, screen.n_norm, NORM_REPLICATE, norm_sha256)]
    names = "role", "n_rows", "first_replicate", "rows_sha256"
    table = [{"record": COHORT, "status": COMPLETE, **fields}
             for fields in (*(dict(zip(names, row)) for row in drawn), *sets.values())]
    for row in l12.view_rows(views, labelled, sets, screen.alphas):
        if row["record"] == l03.FIT:
            row["status"] = row["checkpoint_status"]
        table.append(row)
    table.extend(contrast_rows(views, labelled, sets, screen.alphas))
    return pd.DataFrame([{**shared, **row} for row in table], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L19 PRETRAIN sample-size curve, one size")
    parser.add_argument("--n-pretrain", type=int, choices=SIZES, required=True)
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--checkpoint-dir", type=Path,
                        help=f"private L13 directory, for {SIZES[0]} only")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    args = parser.parse_args(argv)
    if (args.n_pretrain == SIZES[0]) != (args.checkpoint_dir is not None):
        parser.error(f"--checkpoint-dir is required at {SIZES[0]} and refused at other sizes")
    e0._check_new(args.output)
    table, setup = run(STUDY, args.n_pretrain, args.source_csv, args.checkpoint_dir,
                       device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
