"""ML04: predictor head, context outputs or update budget behind one masked JEPA error.

CLI: python -m experiments.dec29_l4_ml04 STAGE --output JSON
    smoke   both stages on a toy fit of the smoke world, on the CPU; not evidence
    probe   ML02 --device DEVICE: heads refitted on TRAIN around one frozen teacher
    budget  ML02 --device DEVICE --state-dir DIR: one 3x longer fit of JEPA and RECONSTRUCTION
ML02 is --ml02-run-dir DIR --ml02-private-dir DIR --ml02-lock-sha256 HEX. The source is the JEPA
state of its first cell, W151-D0-I0, after digest checks. Outputs are new files, and an error
raises without a record.

Probe: TRAIN is the PRETRAIN draw of that cell and DEV a fresh stream that no fit or score has
read. Every arm predicts the same frozen teacher latents under the four covering masks of A3.
ORIGINAL is the trained predictor. AFFINE_LATENT and MLP_LATENT are fitted per mask on the frozen
context outputs, SHARED_PREDICTOR is one new predictor of the original architecture on the same
outputs, AFFINE_RAW reads the visible standardized values and CONSTANT the TRAIN mean.

Supervision: each row batch visits every mask in turn, so both trained heads see equal rows,
masks and targets. X1 spends the updates of the original fit over all masks together, so an MLP
gets a quarter of them. X2 and X3 continue the same run. All are reported and none is selected.

Reading: ORIGINAL had random masks, a moving teacher and a moving encoder, so its contrast with
SHARED_PREDICTOR changes all three. A per-mask head has another effective budget than a shared
one. A lower head error does not change a detector that reads the frozen encoder. Equal errors
at X2 and X3 do not establish convergence.

Budget: the J1 recipe has a constant learning rate, weight decay and EMA momentum, and shorter
schedules are prefixes of longer ones. The state after 40 epochs of a 120-epoch fit is therefore
the short fit, which the record compares with ML02. LongRecipe lifts the epoch bound here only.
Teacher MSE is in the units of its own epoch. States are compared by equally refitted affine
probes of two fixed references: the latents of an untrained encoder, and the raw values, which
are the training target of RECONSTRUCTION and favor it.

Intervals: one value per DEV row, averaged over masks first, conditional on one world, draw,
initialization and fit. They are pointwise and exploratory.
"""
import argparse
import json
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import NamedTuple

import numpy as np
import torch
from torch import nn

from experiments import dec26_l4_l12 as l12
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_data as d0
from experiments import masked_night_predictor_view as a3b
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.masked_night_data import PRE_DEV, PRETRAIN, _integer
from experiments.masked_night_jepa import ALL_COLUMNS, _linear, _Predictor
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK, CELL = "DEC29_ML04_V1", "ML04", ml02.Cell(151, 0, 0)
BAND = range(18740000, 18750000)
STREAMS = {name: BAND.start + place for place, name in enumerate((
    "DEV_PROBE", "DEV_BUDGET", "TOY_PRETRAIN", "TOY_PRE_DEV", "TOY_DEV_PROBE", "TOY_DEV_BUDGET"))}
N_DEV, ROW_BATCH, RIDGE, HIDDEN, MULTIPLES, FACTOR = 8192, 1024, 1e-4, 64, 3, 3
TRAIN, DEV, TRAINED = "train", "dev", (JEPA, RECONSTRUCTION)
ORIGINAL, CONSTANT, MLP, SHARED = "ORIGINAL", "CONSTANT", "MLP_LATENT", "SHARED_PREDICTOR"
AFFINE = {"AFFINE_LATENT": "latents", "AFFINE_RAW": "visible"}
PROBE_CONTRASTS = {
    "AFFINE_HEAD_MINUS_ORIGINAL": {"AFFINE_LATENT": 1, ORIGINAL: -1},
    "NEW_SHARED_HEAD_MINUS_ORIGINAL": {f"{SHARED}_X1": 1, ORIGINAL: -1},
    "MLP_HEAD_MINUS_ORIGINAL": {f"{MLP}_X1": 1, ORIGINAL: -1},
    "MLP_MINUS_AFFINE_HEAD": {f"{MLP}_X1": 1, "AFFINE_LATENT": -1},
    "MLP_MINUS_NEW_SHARED_HEAD": {f"{MLP}_X1": 1, f"{SHARED}_X1": -1},
    "CONTEXT_OUTPUTS_MINUS_RAW_VALUES": {"AFFINE_LATENT": 1, "AFFINE_RAW": -1},
    "MLP_X3_MINUS_X1": {f"{MLP}_X3": 1, f"{MLP}_X1": -1},
    "NEW_SHARED_HEAD_X3_MINUS_X1": {f"{SHARED}_X3": 1, f"{SHARED}_X1": -1}}
BUDGET_CONTRASTS = {
    "JEPA_LONG_MINUS_SHORT": {"JEPA_LONG": 1, "JEPA_SHORT": -1},
    "RECONSTRUCTION_LONG_MINUS_SHORT": {"RECONSTRUCTION_LONG": 1, "RECONSTRUCTION_SHORT": -1},
    "JEPA_CHANGE_MINUS_RECONSTRUCTION_CHANGE": {
        "JEPA_LONG": 1, "JEPA_SHORT": -1, "RECONSTRUCTION_LONG": -1, "RECONSTRUCTION_SHORT": 1},
    "SHORT_JEPA_MINUS_RECONSTRUCTION": {"JEPA_SHORT": 1, "RECONSTRUCTION_SHORT": -1},
    "LONG_JEPA_MINUS_RECONSTRUCTION": {"JEPA_LONG": 1, "RECONSTRUCTION_LONG": -1},
    "SHORT_JEPA_MINUS_INITIAL": {"JEPA_SHORT": 1, "INITIAL": -1}}
TOY_RECIPE = j1.Recipe(n_pretrain=64, n_pre_dev=32, batch_size=16, epochs=4, n_dev_masks=2)

_HEAD_KEY = 0x4D4C3034
_ORDER, _MLP_INIT, _SHARED_INIT, _REFERENCE_INIT = range(4)


@dataclass(frozen=True)
class LongRecipe(j1.Recipe):
    """J1 recipe that differs only in an epoch bound FACTOR times the historical one."""

    def __post_init__(self):
        _integer("epochs", self.epochs, 1, FACTOR * j1.MAX_EPOCHS + 1)
        j1.Recipe(**{**vars(self), "epochs": 1})


class Source(NamedTuple):
    """One frozen JEPA state with its rows, keys and the records of its fit."""
    checkpoint: j1.Checkpoint
    rows: dict
    world: d0.World
    init_id: int
    recipe: j1.Recipe
    operations: dict
    states: dict


class View(NamedTuple):
    """Context outputs, visible values and targets of some rows, one tensor per mask each."""
    latents: tuple
    visible: tuple
    targets: tuple


class MaskMLPs(nn.Module):
    """One compact MLP per mask on TRAIN-standardized context outputs, none sharing a weight."""

    def __init__(self, view, generator):
        super().__init__()
        inputs = [part.flatten(1) for part in view.latents]
        self.center = [part.mean(dim=0) for part in inputs]
        spreads = [part.std(dim=0) for part in inputs]
        self.scale = [torch.where(part > 0.0, part, 1.0) for part in spreads]
        self.offset = [part.mean(dim=0) for part in view.targets]
        self.gain = [_variance(part) ** 0.5 for part in view.targets]
        self.hidden = nn.ModuleList(
            _linear(part.shape[1], HIDDEN, generator) for part in inputs)
        self.output = nn.ModuleList(
            _linear(HIDDEN, part[0].numel(), generator) for part in view.targets)

    def forward(self, latents, place):
        """Predicted targets (batch, n_target, d) under one mask."""
        inputs = (latents.flatten(1) - self.center[place]) / self.scale[place]
        outputs = self.output[place](nn.functional.gelu(self.hidden[place](inputs)))
        offset = self.offset[place]
        return offset + self.gain[place] * outputs.unflatten(1, offset.shape)


class QueryHead(nn.Module):
    """One J0 predictor for every mask, with the frozen column identities as queries."""

    def __init__(self, predictor, model, masks):
        super().__init__()
        self.predictor = predictor
        self.queries = [
            model.online.tokenizer.column_identity(mask.target).detach() for mask in masks]

    def forward(self, latents, place):
        """Predicted targets (batch, n_target, d) under one mask."""
        return self.predictor(latents, self.queries[place])


def check_streams():
    """Raise if the reserved band of this module meets one that the imported sources declare."""
    declared = ml02.BAND, ml02.F28_L14_REGION, l04.BAND, *l07.BANDS.values()
    clash = [str(band) for band in declared
             if max(band.start, BAND.start) < min(band.stop, BAND.stop)]
    l12._match("replicate bands that meet the ML04 band", clash, [])


def load_source(run_dir, private_dir, lock_sha256):
    """Source of the first ML02 cell, if its lock, record, file, state and rows all agree."""
    spec, _ = ml02.read_lock(run_dir, lock_sha256)
    cell = spec.cells[0]
    l12._match("first design cell", cell, CELL)
    record = json.loads((run_dir / f"{cell.name}.json").read_text())
    fit, path = record["fits"][JEPA], private_dir / cell.name / f"{JEPA}.pt"
    l12._match("JEPA file sha256", e0._sha256(path.read_bytes()), fit.get("file_sha256"))
    checkpoint, rows = j1.load_checkpoint(path), ml02.train_rows(spec, cell)
    digests = fit["digests"]
    for name, found, expected in (
            ("schema", record["schema"], ml02.SCHEMA),
            ("lock", record["lock_sha256"], lock_sha256),
            ("cell", record["cell"], cell._asdict()),
            ("fit status", fit["status"], COMPLETE),
            ("epoch", checkpoint.epoch, spec.recipe.epochs),
            ("state", a0.state_sha256(checkpoint.state), digests["checkpoint"]),
            ("PRETRAIN", a0.array_sha256(rows[PRETRAIN]), digests["pretrain"]),
            ("PRE_DEV", a0.array_sha256(rows[PRE_DEV]), digests["pre_dev"])):
        l12._match(f"source {name}", found, expected)
    states = {arm: record["fits"][arm]["digests"]["checkpoint"] for arm in TRAINED}
    return Source(checkpoint, rows, d0.make_world(e0.SEED, cell.world), cell.init, spec.recipe,
                  fit["operations"], states)


def toy_source():
    """Source of a small JEPA fit on the smoke world, for checks only."""
    world = d0.make_world(e0.SEED, l07.SMOKE_WORLD)
    sizes = {PRETRAIN: TOY_RECIPE.n_pretrain, PRE_DEV: TOY_RECIPE.n_pre_dev}
    rows = {role: d0.sample_rows(world, role, n, replicate=STREAMS[f"TOY_{role}"])
            for role, n in sizes.items()}
    result = a0.fit_arm(
        JEPA, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=ml02.TRAIN_SEED, world_id=world.world_id, recipe=TOY_RECIPE,
        architecture=ml02.TOY_ARCHITECTURE, final=True)
    return Source(result.fit.checkpoint, rows, world, 0, TOY_RECIPE, {},
                  {JEPA: result.digests["checkpoint"]})


def dev_rows(source, name, n):
    """Fresh null rows (n, 64) of the source world from one declared DEV stream."""
    return d0.sample_rows(source.world, PRE_DEV, n, replicate=STREAMS[name])


def _variance(target):
    """Variance across rows, centered per column and latent and then averaged over them."""
    return float(target.double().var(dim=0, unbiased=False).mean())


def _size(module):
    """Number of parameters of a module."""
    return sum(part.numel() for part in module.parameters())


def _now(device):
    """Wall clock after the queued work of a device."""
    if device.type == "cuda":
        torch.cuda.synchronize(device)
    return time.perf_counter()


def _generator(world_id, place):
    """CPU generator of one initialization drawn for this module."""
    draws = j1._stream(_HEAD_KEY, ml02.TRAIN_SEED, world_id, place)
    return torch.Generator().manual_seed(int(draws.integers(2 ** 63)))


def inputs_of(normalizer, rows, device):
    """Normalized (values, missing) of complete rows; a missing entry raises."""
    values, missing = j1._inputs(normalizer, rows, device)
    if missing.any():
        raise ValueError("the raw affine probe needs rows without missing entries")
    return values, missing


@torch.no_grad()
def latents_of(encoder, inputs, columns=ALL_COLUMNS):
    """Outputs (n, k, d) of one frozen encoder that reads the given columns only."""
    return torch.cat([encoder(*chunk, columns) for chunk in j1._chunks(*inputs, ROW_BATCH)])


def make_views(encoder, reference, normalizer, rows, masks, device):
    """{split: View} with targets from reference(inputs), which returns (n, 64, d)."""
    views = {}
    for split, raw in rows.items():
        inputs = inputs_of(normalizer, raw, device)
        full = reference(inputs)
        views[split] = View(
            tuple(latents_of(encoder, inputs, mask.context) for mask in masks),
            tuple(inputs[0][:, torch.as_tensor(mask.context, device=device)] for mask in masks),
            tuple(full[:, torch.as_tensor(mask.target, device=device)] for mask in masks))
    return views


def fit_affine(inputs, targets):
    """TRAIN-only affine map of flat inputs (n, p) to targets (n, k, d), with a fixed ridge."""
    inputs, outputs = inputs.double(), targets.double().flatten(1)
    center, offset = inputs.mean(dim=0), outputs.mean(dim=0)
    inputs = inputs - center
    gram = inputs.T @ inputs / len(inputs)
    gram.diagonal().add_(RIDGE * gram.diagonal().mean())
    weights = torch.linalg.solve(gram, inputs.T @ (outputs - offset) / len(inputs))

    def predict(found):
        """Targets predicted from other flat inputs."""
        return ((found.double() - center) @ weights + offset).unflatten(1, targets.shape[1:])

    return predict


def affine_arm(view, field):
    """(predict(view, place), work) of one affine map per mask from one field of a View."""
    device = view.targets[0].device
    started, pairs = _now(device), list(zip(getattr(view, field), view.targets))
    maps = [fit_affine(inputs.flatten(1), targets) for inputs, targets in pairs]

    def predict(found, place):
        """Targets predicted under one mask."""
        return maps[place](getattr(found, field)[place].flatten(1))

    return predict, {
        "fit_scope": "MASK_SPECIFIC", "closed_form_solves": len(maps), "optimizer_updates": 0,
        "row_mask_presentations": len(maps) * len(pairs[0][0]),
        "fitted_parameters": sum((inputs[0].numel() + 1) * targets[0].numel()
                                 for inputs, targets in pairs),
        "seconds": _now(device) - started}


def head_batches(recipe, n_masks, world_id, multiples):
    """(rows, mask place) of every head update; a row batch visits all masks before the next."""
    if recipe.epochs % n_masks:
        raise ValueError(f"{n_masks} masks must divide the {recipe.epochs} original epochs")
    order = j1._stream(_HEAD_KEY, ml02.TRAIN_SEED, world_id, _ORDER)
    for _ in range(multiples * recipe.epochs // n_masks):
        for rows in order.permutation(recipe.n_pretrain).reshape(-1, recipe.batch_size):
            for place in range(n_masks):
                yield rows, place


def train_heads(heads, view, recipe, world_id, multiples):
    """Yield (multiple, training seconds) each time another original update budget is spent."""
    device = j1.module_device(heads)
    optimizer = torch.optim.AdamW(
        heads.parameters(), lr=recipe.learning_rate, weight_decay=recipe.weight_decay)
    batches = head_batches(recipe, len(view.targets), world_id, multiples)
    started, seconds = _now(device), 0.0
    for step, (rows, place) in enumerate(batches, 1):
        rows = torch.from_numpy(rows).to(device)
        prediction = heads(view.latents[place][rows], place)
        loss = (prediction - view.targets[place][rows]).square().mean()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        if step % recipe.updates:
            continue
        if not j1._finite(list(heads.parameters())):
            raise FloatingPointError("a probe head has nonfinite weights")
        seconds += _now(device) - started
        yield step // recipe.updates, seconds
        started = _now(device)


@torch.no_grad()
def apply_head(head, view, place):
    """Targets predicted by one trained head under one mask."""
    return torch.cat([head(part, place) for part in view.latents[place].split(ROW_BATCH)])


def read_arm(arm, predict, views, masks):
    """(row per mask, DEV error (n,) averaged over masks) of one arm; DEV is the last split."""
    table, paired = [], []
    for place, mask in enumerate(masks):
        row = {"arm": arm, "mask": place}
        for split, view in views.items():
            target = view.targets[place].double()
            squared = (predict(view, place).double() - target).square().mean(dim=2)
            row[f"{split}_mse"] = float(squared.mean())
        private = np.isin(mask.target, mask.config.private_columns)
        by_column, variance = squared.mean(dim=0).cpu().numpy(), _variance(target)
        usable = variance > j1.VARIANCE_FLOOR
        row.update(
            dev_mse_grouped=float(by_column[~private].mean()),
            dev_mse_private=float(by_column[private].mean()), dev_target_variance=variance,
            dev_skill=1.0 - row["dev_mse"] / variance if usable else None)
        table.append(row)
        paired.append(squared.mean(dim=1).cpu().numpy())
    return table, np.mean(paired, axis=0)


def contrast_rows(contrasts, errors, variance):
    """Paired DEV contrasts whose arms were all read, beside the DEV target variance."""
    rows = []
    for name, terms in contrasts.items():
        if set(terms) <= set(errors):
            found = ml02.paired_mean(sum(sign * errors[arm] for arm, sign in terms.items()))
            rows.append({"contrast": name, "terms": terms, **found, "target_variance": variance})
    return rows


def geometry(views, masks):
    """Columns, target variance and DEV ranks of the frozen inputs and targets of every mask."""
    rows = []
    for place, mask in enumerate(masks):
        row = {"mask": place, "target": mask.target.tolist(), "n_context": len(mask.context)}
        for split, view in views.items():
            row[f"{split}_target_variance"] = _variance(view.targets[place])
        for name, part in (("context", view.latents), ("target", view.targets)):
            rank, effective = j1.embedding_rank(part[place].flatten(1).cpu().numpy())
            row.update({f"dev_{name}_rank": rank, f"dev_{name}_effective_rank": effective})
        rows.append(row)
    return rows


def probe_teacher(source, checkpoint, dev, *, device, multiples=MULTIPLES):
    """Every head on the frozen context outputs and teacher of one checkpoint, read on DEV."""
    model, masks = j1.restore(checkpoint, device=device), a3b.covering_masks(source.recipe.mask)
    views = make_views(
        model.online, partial(latents_of, model.teacher), checkpoint.normalizer,
        {TRAIN: source.rows[PRETRAIN], DEV: dev}, masks, device)
    recipe, world_id, train = source.recipe, source.world.world_id, views[TRAIN]
    table, errors, work = [], {}, []

    def read(arm, predict, **spent):
        """Keep the rows, the paired errors and the fit work of one arm."""
        rows, errors[arm] = read_arm(arm, predict, views, masks)
        table.extend(rows)
        work.append({"arm": arm, **spent})

    original = QueryHead(model.predictor, model, masks)
    read(ORIGINAL, partial(apply_head, original), seconds=None, closed_form_solves=0,
         fit_scope="SHARED_WITH_ENCODER_RANDOM_MASKS_MOVING_TARGET",
         optimizer_updates=checkpoint.update, fitted_parameters=_size(model.predictor),
         row_mask_presentations=checkpoint.update * recipe.batch_size,
         recorded_operations=source.operations if checkpoint is source.checkpoint else None)
    means = [target.mean(dim=0) for target in train.targets]
    read(CONSTANT, lambda view, place: means[place].expand_as(view.targets[place]),
         fit_scope="TRAIN_MEAN", optimizer_updates=0, closed_form_solves=0, seconds=None,
         row_mask_presentations=len(masks) * recipe.n_pretrain,
         fitted_parameters=sum(mean.numel() for mean in means))
    for arm, field in AFFINE.items():
        predict, spent = affine_arm(train, field)
        read(arm, predict, **spent)
    shape = checkpoint.architecture
    predictor = _Predictor(shape["width"], shape["latent"], shape["predictor_width"],
                           shape["heads"], _generator(world_id, _SHARED_INIT))
    heads = {MLP: ("MASK_SPECIFIC", MaskMLPs(train, _generator(world_id, _MLP_INIT))),
             SHARED: ("SHARED_FIXED_MASKS_FROZEN_TARGET", QueryHead(predictor, model, masks))}
    for name, (scope, head) in heads.items() if multiples else ():
        head.to(device)
        for multiple, seconds in train_heads(head, train, recipe, world_id, multiples):
            updates = multiple * recipe.updates
            read(f"{name}_X{multiple}", partial(apply_head, head), fit_scope=scope,
                 optimizer_updates=updates, closed_form_solves=0, seconds=seconds,
                 row_mask_presentations=updates * recipe.batch_size,
                 fitted_parameters=_size(head))
    found = geometry(views, masks)
    variance = float(np.mean([row["dev_target_variance"] for row in found]))
    return {
        "units": "LATENTS_OF_THE_FROZEN_TEACHER_OF_THIS_CHECKPOINT", "epoch": checkpoint.epoch,
        "n_train": recipe.n_pretrain, "n_dev": len(dev), "geometry": found, "arms": table,
        "shared_row_passes": {
            "online_context": len(masks) * (recipe.n_pretrain + len(dev)),
            "teacher": recipe.n_pretrain + len(dev)},
        "work": work, "contrasts": contrast_rows(PROBE_CONTRASTS, errors, variance)}


def _change(found, old):
    """Mean squared change since an earlier epoch over the row variance of that epoch."""
    if old is None or not _variance(old) > j1.VARIANCE_FLOOR:
        return None
    return float((found - old).square().mean()) / _variance(old)


class Trajectory:
    """Epoch observer of one fit: PRE_DEV scores, ranks, drift and the states at each budget."""

    def __init__(self, inputs, short):
        self.inputs, self.short = inputs, short
        self.rows, self.states, self._last, self._anchor = [], {}, {}, {}

    def __call__(self, score, model, updates):
        row = {"epoch": score.epoch, "updates": updates, "pre_dev_mse": score.mse,
               "pre_dev_target_variance": score.target_variance, "pre_dev_skill": score.skill,
               "pooled_effective_rank": score.effective_rank}
        for name in ("online", "teacher"):
            if not hasattr(model, name):
                continue
            found = latents_of(getattr(model, name), self.inputs).double()
            row[name] = {
                "row_variance": _variance(found),
                "effective_rank": j1.embedding_rank(found.flatten(1).cpu().numpy())[1],
                "change_from_last_epoch": _change(found, self._last.get(name)),
                "change_from_short_fit": _change(found, self._anchor.get(name))}
            self._last[name] = found
            if score.epoch == self.short:
                self._anchor[name] = found
        self.rows.append(row)
        if not score.epoch % self.short:
            self.states[score.epoch] = a0._cpu_state(model)


def fit_long(arm, source, *, device):
    """(record, {name: Checkpoint}) of one fit over FACTOR budgets; no states if incomplete."""
    short, checkpoint = source.recipe.epochs, source.checkpoint
    recipe = LongRecipe(**{**vars(source.recipe), "epochs": FACTOR * short})
    trajectory = Trajectory(
        inputs_of(checkpoint.normalizer, source.rows[PRE_DEV], device), short)
    result = a0.fit_arm(
        arm, source.rows[PRETRAIN], source.rows[PRE_DEV], pretrain_role=PRETRAIN,
        pre_dev_role=PRE_DEV, seed=ml02.TRAIN_SEED, world_id=source.world.world_id,
        recipe=recipe, architecture=checkpoint.architecture, device=device,
        init_id=source.init_id, final=True, on_score=trajectory)
    fit, teacher = result.fit, int(arm == JEPA)
    record = {
        "status": fit.status, "updates": fit.updates, "budget_updates": fit.budget,
        "loss_units": a0.LOSS_UNITS[arm], "digests": result.digests,
        "trajectory": trajectory.rows, "seconds_with_scoring": fit.wall_seconds,
        "operations": {"online_forwards": fit.updates, "teacher_forwards": teacher * fit.updates,
                       "backward_passes": fit.updates,
                       "row_mask_presentations": fit.updates * recipe.batch_size}}
    if fit.status != COMPLETE:
        return record, {}
    per_epoch = recipe.updates // recipe.epochs
    states = {f"{arm}_{name}": j1.Checkpoint(
        epoch, epoch * per_epoch, checkpoint.architecture, checkpoint.normalizer,
        trajectory.states[epoch]) for name, epoch in (("SHORT", short), ("LONG", recipe.epochs))}
    digest, known = a0.state_sha256(trajectory.states[short]), source.states.get(arm)
    record.update(short_state_sha256=digest, source_state_sha256=known,
                  short_state_equals_source=None if known is None else digest == known)
    return record, states


def read_reference(reference, encoders, source, dev, *, device):
    """Equally refitted affine probes of every encoder toward one fixed reference."""
    masks, table, errors, work = a3b.covering_masks(source.recipe.mask), [], {}, []
    rows = {TRAIN: source.rows[PRETRAIN], DEV: dev}
    for arm, encoder in encoders.items():
        views = make_views(
            encoder, reference, source.checkpoint.normalizer, rows, masks, device)
        fields = {arm: "latents"}
        if arm == "INITIAL":
            fields["RAW_VISIBLE_VALUES"] = "visible"
        for name, field in fields.items():
            predict, spent = affine_arm(views[TRAIN], field)
            found, errors[name] = read_arm(name, predict, views, masks)
            table.extend(found)
            work.append({"arm": name, **spent})
    variance = float(np.mean([row["dev_target_variance"] for row in table]))
    return {"n_dev": len(dev), "arms": table, "work": work,
            "contrasts": contrast_rows(BUDGET_CONTRASTS, errors, variance)}


def run_budget(source, dev, *, device):
    """(record, states) of the short and long budgets of both trained arms."""
    fits, states = {}, {}
    for arm in TRAINED:
        fits[arm], found = fit_long(arm, source, device=device)
        states.update(found)
    record = {
        "status": COMPLETE if len(states) == 2 * len(TRAINED) else "INCOMPLETE", "fits": fits,
        "epochs": [source.recipe.epochs, FACTOR * source.recipe.epochs],
        "schedule_change": "EPOCH_BOUND_ONLY_WITH_CONSTANT_LR_DECAY_AND_MOMENTUM"}
    if record["status"] != COMPLETE:
        return record, states
    world_id, shape = source.world.world_id, source.checkpoint.architecture
    encoders = {name: a0.restore_arm(name.split("_")[0], state, device=device).online
                for name, state in states.items()}
    initial, untrained = (
        a0._random_encoder(draws, shape).requires_grad_(False).eval().to(device)
        for draws in (a0.initial_generator(ml02.TRAIN_SEED, world_id, source.init_id),
                      _generator(world_id, _REFERENCE_INIT)))
    references = {"UNTRAINED_ENCODER_LATENT": partial(latents_of, untrained),
                  "RAW_STANDARDIZED_VALUE": lambda inputs: inputs[0].unsqueeze(-1)}
    encoders["INITIAL"] = initial
    record["references"] = {
        name: read_reference(reference, encoders, source, dev, device=device)
        for name, reference in references.items()}
    record["own_teacher"] = {
        name: probe_teacher(source, states[name], dev, device=device, multiples=0)
        for name in ("JEPA_SHORT", "JEPA_LONG")}
    return record, states


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="ML04 predictor, representation or budget")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("smoke", "probe", "budget"):
        options = stages.add_parser(stage)
        options.add_argument("--output", type=Path, required=True, help="new JSON record")
        options.add_argument("--limit-seconds", type=float, default=1800.0)
        if stage == "smoke":
            continue
        options.add_argument("--ml02-run-dir", type=Path, required=True)
        options.add_argument("--ml02-private-dir", type=Path, required=True)
        options.add_argument("--ml02-lock-sha256", required=True, help="SHA-256 of its LOCK.json")
        options.add_argument("--device", required=True, help="cpu or cuda[:index], no fallback")
    options.add_argument("--state-dir", type=Path, required=True,
                         help="new private directory of the four states")
    return parser


def save_states(states, directory):
    """Write every state to the private directory; returns their file digests."""
    digests = {}
    for name, state in states.items():
        path = directory / f"{name}.pt"
        j1.save_checkpoint(state, path)
        digests[name] = e0._sha256(path.read_bytes())
    return digests


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args, started = _parser().parse_args(argv), time.perf_counter()
    check_streams()
    e0._check_new(args.output)
    smoke, result = args.stage == "smoke", {}
    limit = args.limit_seconds
    if not smoke:
        limit = min(limit, ml02.seconds_left(time.time()))
    with l07.deadline(limit):
        if smoke:
            device, source, prefix, n_dev = j1.resolve_device("cpu"), toy_source(), "TOY_", 48
        else:
            device, prefix, n_dev = j1.resolve_device(args.device), "", N_DEV
            source = load_source(args.ml02_run_dir, args.ml02_private_dir, args.ml02_lock_sha256)
        if args.stage != "budget":
            dev = dev_rows(source, f"{prefix}DEV_PROBE", n_dev)
            result["probe"] = probe_teacher(source, source.checkpoint, dev, device=device)
            result["probe"]["dev_sha256"] = a0.array_sha256(dev)
        if args.stage != "probe":
            if not smoke:
                args.state_dir.mkdir(mode=0o700)
                (args.state_dir / ".gitignore").write_text("*\n")
            dev = dev_rows(source, f"{prefix}DEV_BUDGET", n_dev)
            result["budget"], states = run_budget(source, dev, device=device)
            result["budget"]["dev_sha256"] = a0.array_sha256(dev)
            if not smoke:
                result["budget"]["state_files"] = save_states(states, args.state_dir)
    status = result.get("budget", {}).get("status", COMPLETE)
    own = {path.name: e0._sha256(path.read_bytes()) for path in map(Path, (
        __file__, a3b.__file__))}
    digest = ml02.write_json(args.output, {
        "schema": SCHEMA, "work_item": WORK, "stage": args.stage, "status": status,
        "scope": "TOY_NOT_EVIDENCE" if smoke else "ONE_WORLD_ONE_DRAW_ONE_INITIALIZATION",
        "world_id": source.world.world_id, "init_id": source.init_id,
        "band": [BAND.start, BAND.stop], "streams": STREAMS, "ridge": RIDGE,
        "source_state_sha256": source.states[JEPA], "mlp_hidden": HIDDEN,
        "train_seed": ml02.TRAIN_SEED, "device": str(device),
        "delta": "SIGNED_SUM_OF_DEV_MSE_NEGATIVE_FAVORS_THE_POSITIVE_TERMS",
        "evidence_freeze": ml02.EVIDENCE_FREEZE, "science_stop": ml02.SCIENCE_STOP,
        "usage": l07.measure_usage(started, str(device)), "versions": l07.versions(),
        "sources": {**ml02.sources(), **own}, **result})
    print(f"{args.output} status={status} sha256={digest}")
    return 0 if status == COMPLETE else 1


if __name__ == "__main__":
    raise SystemExit(main())
