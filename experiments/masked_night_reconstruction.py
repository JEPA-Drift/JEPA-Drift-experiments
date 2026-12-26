"""A0 matched reconstruction and frozen controls for the masked-night experiments.

Shapes, with b rows, t target columns, D = OBS_DIM and latent width d:
MaskedReconstruction(generator, **architecture) takes the MaskedJEPA keyword arguments.
MaskedReconstruction.forward(values, missing, mask) -> (prediction, target, observed), (b, t).
MaskedReconstruction.encode(values, missing) -> (b, d), the J0 pooled extraction.
fit_arm(arm, pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id,
        recipe=Recipe(), architecture=None, device="cpu", on_final=None, init_id=0,
        final=False, on_score=None) -> ArmResult, from raw x (n, D); on_final goes to fit_jepa
        and is refused for the other arms and with final. on_score(score, model, updates) is the
        fit_jepa observer of every trained arm, called after each finite epoch score.
restore_arm(arm, checkpoint, *, device="cpu") -> frozen eval-mode module with encode.
shuffle_columns(x, role, seed, world_id) -> column-shuffled copy of PRETRAIN rows (n, D).

For E0: fit every arm with the same arguments, require fit.status == COMPLETE, then call the J1
extract(restore_arm(result.arm, checkpoint), checkpoint.normalizer, x). J1 save_checkpoint and
load_checkpoint work for every arm but do not store the arm name, so keep it alongside.

Arms: JEPA is the J0 objective through fit_jepa. SHUFFLED_JEPA is the same objective and trainer
on column-shuffled PRETRAIN with unchanged PRE_DEV. RECONSTRUCTION regresses the standardized
raw value of each observed target column and has no EMA teacher. FROZEN_RANDOM is the initial
FeatureEncoder with zero updates and a zero budget. The raw-value objective is defined here and
is not a reproduction of a published method such as MAE, VIME or ReMasker.

Matching: trained arms share the recipe, schedules, AdamW settings and update budget. Every arm
shares the initialization key. The online encoder and predictor are drawn first, as in J0, so
their initial weights are equal. RECONSTRUCTION then draws a linear value head from the d
predictor outputs to one value, which adds d + 1 trained parameters (9 at d = 8).

Missing targets: loss and scores average observed target entries only. A training batch or a
PRE_DEV mask without any observed target ends the fit as INCOMPLETE_NO_OBSERVED_TARGET with no
checkpoint; batches are never skipped or redrawn, so updates and budget stay comparable.

Scores: J1 Score in standardized input units, with variances centered per column over observed
entries. Each arm selects on its own PRE_DEV objective, so mse and skill do not compare arms.
selected_epoch is the chosen checkpoint; fit.updates and fit.budget describe the whole fit.

Final: with final=True the checkpoint of a trained arm is the state after the last epoch and the
whole budget. PRE_DEV scores are logged and never choose it, so a finite but unviable fit is
COMPLETE. An INCOMPLETE fit has no checkpoint. FROZEN_RANDOM is the same with or without final.
init_id keys the initial weights only; schedules, masks and the shuffle follow seed and world_id.

Shuffle: each column moves independently, missing entries included, so each empirical marginal
is exact while dependence between columns is broken. Moments can differ by summation rounding.

Digests: SHA-256 of the raw inputs, the fitted PRETRAIN rows, the initial encoder replayed from
the shared key, and the exported state. Seeds: the shuffle key extends the J1 keys 3 to 6.
"""
import hashlib
import math
import time
from dataclasses import dataclass, replace

import numpy as np
import torch
from torch import nn

from experiments.masked_night_data import OBS_DIM, PRE_DEV, PRETRAIN
from experiments.masked_night_jepa import FeatureEncoder, _linear, _Predictor
from experiments.masked_night_tokens import _column_index, fit_normalizer
from experiments.masked_night_train import (
    _INIT_KEY, COMPLETE, INCOMPLETE_INTERRUPTED, INCOMPLETE_NONFINITE, NO_VIABLE_CHECKPOINT,
    Checkpoint, FitResult, Recipe, Score, _chunks, _encode, _finite, _finite_score, _inputs,
    _stream, embedding_rank, fit_jepa, fixed_masks, resolve_device, restore, training_batches)

JEPA, SHUFFLED_JEPA = "JEPA", "SHUFFLED_JEPA"
RECONSTRUCTION, FROZEN_RANDOM = "RECONSTRUCTION", "FROZEN_RANDOM"
OBJECTIVES = {
    JEPA: "EMA teacher latents on PRETRAIN",
    SHUFFLED_JEPA: "EMA teacher latents on column-shuffled PRETRAIN",
    RECONSTRUCTION: "observed standardized raw values on PRETRAIN",
    FROZEN_RANDOM: "none, initial weights only"}
LOSS_UNITS = {
    JEPA: "EMA_TEACHER_LATENT", SHUFFLED_JEPA: "EMA_TEACHER_LATENT",
    RECONSTRUCTION: "STANDARDIZED_RAW_VALUE", FROZEN_RANDOM: "NOT_APPLICABLE"}
ARMS = tuple(OBJECTIVES)
INCOMPLETE_NO_OBSERVED_TARGET = "INCOMPLETE_NO_OBSERVED_TARGET"

_SHUFFLE_KEY = 7


class NoObservedTarget(ValueError):
    """Raised when a mask selects no observed target entry."""


class MaskedReconstruction(nn.Module):
    """J0 online encoder and predictor with a linear head to one raw value per target."""

    def __init__(self, generator, *, width=64, latent=8, depth=2, heads=4,
                 predictor_width=32, use_reg=True):
        super().__init__()
        self.online = FeatureEncoder(
            generator, width=width, latent=latent, depth=depth, heads=heads, use_reg=use_reg)
        self.predictor = _Predictor(width, latent, predictor_width, heads, generator)
        self.value_head = _linear(latent, 1, generator)

    def forward(self, values, missing, mask):
        """Predicted values, standardized targets and observed flags, each (batch, n_target)."""
        context = _column_index("context", mask.context)
        target = _column_index("target", mask.target)
        if np.intersect1d(context, target).size:
            raise ValueError("context and target columns must be disjoint")
        latents = self.online(values, missing, context)
        outputs = self.predictor(latents, self.online.tokenizer.column_identity(target))
        index = torch.as_tensor(target, device=values.device)
        return self.value_head(outputs).squeeze(-1), values[:, index], ~missing[:, index]

    def encode(self, values, missing):
        """Online downstream representation (batch, latent), the mean over all columns."""
        return self.online.encode(values, missing)


@dataclass(frozen=True, eq=False)
class ArmResult:
    """One fitted arm with its J1 FitResult, matching keys and SHA-256 digests."""
    arm: str
    fit: FitResult
    recipe: Recipe
    seed: int
    world_id: int
    digests: dict
    init_id: int = 0
    final: bool = False

    @property
    def objective(self):
        """Description of the objective that produced the weights."""
        return OBJECTIVES[self.arm]

    @property
    def selected_epoch(self):
        """Epoch of the checkpoint, the last with final, 0 for FROZEN_RANDOM, or None."""
        return None if self.fit.checkpoint is None else self.fit.checkpoint.epoch

    @property
    def diagnostics(self):
        """Logged budget and per-epoch PRE_DEV scores, in units that do not compare objectives."""
        return {"updates": self.fit.updates, "budget_updates": self.fit.budget,
                "epochs_scored": len(self.fit.scores), "loss_units": LOSS_UNITS[self.arm],
                "scores": self.fit.scores}


def array_sha256(array):
    """SHA-256 over the dtype, shape and C-order bytes of one array."""
    array = np.asarray(array)
    header = f"{array.dtype.str}{array.shape}".encode()
    return hashlib.sha256(header + array.tobytes()).hexdigest()


def state_sha256(state):
    """SHA-256 over the sorted names and array digests of a state dictionary."""
    lines = [f"{name} {array_sha256(state[name].cpu().numpy())}" for name in sorted(state)]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def initial_generator(seed, world_id, init_id=0):
    """CPU torch.Generator in the state from which fit_jepa draws its model."""
    init_seed = int(_stream(_INIT_KEY, seed, world_id, init_id).integers(2 ** 63))
    return torch.Generator().manual_seed(init_seed)


def _random_encoder(generator, architecture):
    options = {name: architecture[name] for name in architecture if name != "predictor_width"}
    return FeatureEncoder(generator, **options)


def shuffle_columns(x, role, seed, world_id):
    """Copy of PRETRAIN rows with every column permuted independently from a local stream."""
    if role != PRETRAIN:
        raise ValueError(f"only {PRETRAIN} is shuffled, got role {role!r}")
    return _stream(_SHUFFLE_KEY, seed, world_id).permuted(np.asarray(x), axis=0)


def _observed_mean(terms, observed):
    if not observed.any():
        raise NoObservedTarget("no target entry is observed under this mask")
    return terms.masked_fill(~observed, 0.0).sum() / observed.sum()


def reconstruction_loss(prediction, target, observed):
    """Mean squared error over observed target entries; raises NoObservedTarget if none."""
    residual = (prediction - target).masked_fill(~observed, 0.0)
    return _observed_mean(residual.square(), observed)


def _observed_variance(terms, observed):
    counts = observed.sum(dim=0).clamp(min=1)
    center = terms.masked_fill(~observed, 0.0).sum(dim=0) / counts
    return _observed_mean((terms - center).square(), observed)


@torch.no_grad()
def score_reconstruction(model, values, missing, masks, *, epoch, batch_size):
    """Score one candidate on observed PRE_DEV targets; leaves the model in eval mode."""
    model.eval()
    pooled = []
    for mask in masks:
        parts = [model(*chunk, mask) for chunk in _chunks(values, missing, batch_size)]
        prediction, target, observed = (torch.cat(side) for side in zip(*parts))
        prediction, target = prediction.double(), target.double()
        pooled.append(torch.stack([reconstruction_loss(prediction, target, observed),
                                   _observed_variance(target, observed),
                                   _observed_variance(prediction, observed)]))
    mse, target_variance, prediction_variance = torch.stack(pooled).mean(dim=0).tolist()
    embedding = _encode(model, values, missing, batch_size)
    return Score(epoch, mse, target_variance, prediction_variance, *embedding_rank(embedding))


def _cpu_state(model):
    return {name: tensor.detach().to("cpu", copy=True)
            for name, tensor in model.state_dict().items()}


def _fit_reconstruction(pretrain, pre_dev, *, seed, world_id, init_id, recipe, architecture,
                        device, on_final, on_score=None):
    started = time.perf_counter()
    normalizer = fit_normalizer(pretrain, PRETRAIN)
    values, missing = _inputs(normalizer, pretrain, device)
    held_out = _inputs(normalizer, pre_dev, device)
    masks = fixed_masks(recipe, seed, world_id)
    generator = initial_generator(seed, world_id, init_id)
    model = MaskedReconstruction(generator, **architecture).to(device)
    trainable = list(model.parameters())
    optimizer = torch.optim.AdamW(
        trainable, lr=recipe.learning_rate, weight_decay=recipe.weight_decay)
    per_epoch = recipe.updates // recipe.epochs
    status, checkpoint, scores = COMPLETE, None, []
    updates, best = 0, math.inf
    try:
        # ponytail: repeats the fit_jepa loop; share one if a third trained objective appears.
        for rows, mask in training_batches(recipe, seed, world_id):
            rows = torch.from_numpy(rows).to(device)
            model.train()
            loss = reconstruction_loss(*model(values[rows], missing[rows], mask))
            optimizer.zero_grad()
            loss.backward()
            if not _finite([loss, *(p.grad for p in trainable)]):
                status = INCOMPLETE_NONFINITE
                break
            optimizer.step()
            if not _finite(trainable):
                status = INCOMPLETE_NONFINITE
                break
            updates += 1
            if updates % per_epoch:
                continue
            score = score_reconstruction(model, *held_out, masks, epoch=updates // per_epoch,
                                         batch_size=recipe.batch_size)
            scores.append(score)
            if not _finite_score(score):
                status = INCOMPLETE_NONFINITE
                break
            if score.viable and score.mse < best:
                best = score.mse
                checkpoint = Checkpoint(
                    score.epoch, updates, architecture, normalizer, _cpu_state(model))
            if on_score is not None:
                on_score(score, model, updates)
    except NoObservedTarget:
        status = INCOMPLETE_NO_OBSERVED_TARGET
    except KeyboardInterrupt:
        status = INCOMPLETE_INTERRUPTED
    if on_final is not None and status == COMPLETE:
        on_final(model)
    if status != COMPLETE:
        checkpoint = None
    elif checkpoint is None:
        status = NO_VIABLE_CHECKPOINT
    return FitResult(status, checkpoint, tuple(scores), updates, recipe.updates,
                     time.perf_counter() - started)


def fit_arm(arm, pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id,
            recipe=Recipe(), architecture=None, device="cpu", on_final=None, init_id=0,
            final=False, on_score=None):
    """Fit one matched arm on PRETRAIN; PRE_DEV selects its checkpoint unless final is set."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}, expected one of {ARMS}")
    if final and on_final is not None:
        raise ValueError("final exports the last state itself and takes no on_final")
    if on_final is not None and arm not in (JEPA, SHUFFLED_JEPA):
        raise ValueError(f"on_final needs a latent-target arm, got {arm!r}")
    if on_score is not None and arm == FROZEN_RANDOM:
        raise ValueError(f"on_score needs a trained arm, got {arm!r}")
    if (pretrain_role, pre_dev_role) != (PRETRAIN, PRE_DEV):
        raise ValueError(f"roles must be {PRETRAIN} and {PRE_DEV}, "
                         f"got {pretrain_role!r} and {pre_dev_role!r}")
    pretrain, pre_dev = np.asarray(pretrain), np.asarray(pre_dev)
    expected = (recipe.n_pretrain, OBS_DIM), (recipe.n_pre_dev, OBS_DIM)
    if (pretrain.shape, pre_dev.shape) != expected:
        raise ValueError(f"expected shapes {expected}, got {pretrain.shape}, {pre_dev.shape}")
    if np.shares_memory(pretrain, pre_dev):
        raise ValueError(f"{PRETRAIN} and {PRE_DEV} must be independent arrays")
    device, architecture = resolve_device(device), dict(architecture or {})
    generator = initial_generator(seed, world_id, init_id)
    initial = _cpu_state(_random_encoder(generator, architecture))
    fitted = pretrain
    if arm == SHUFFLED_JEPA:
        fitted = shuffle_columns(pretrain, pretrain_role, seed, world_id)
    states = []
    hook = (lambda model: states.append(_cpu_state(model))) if final else on_final
    options = {"seed": seed, "world_id": world_id, "init_id": init_id, "recipe": recipe,
               "architecture": architecture, "device": device, "on_final": hook,
               "on_score": on_score}
    if arm == FROZEN_RANDOM:
        started = time.perf_counter()
        normalizer = fit_normalizer(fitted, PRETRAIN)
        checkpoint = Checkpoint(0, 0, architecture, normalizer, initial)
        fit = FitResult(COMPLETE, checkpoint, (), 0, 0, time.perf_counter() - started)
    elif arm == RECONSTRUCTION:
        fit = _fit_reconstruction(fitted, pre_dev, **options)
    else:
        fit = fit_jepa(fitted, pre_dev, pretrain_role=pretrain_role,
                       pre_dev_role=pre_dev_role, **options)
    if states:
        checkpoint = Checkpoint(fit.scores[-1].epoch, fit.updates, architecture,
                                fit_normalizer(fitted, PRETRAIN), states[0])
        fit = replace(fit, status=COMPLETE, checkpoint=checkpoint)
    digests = {"pretrain": array_sha256(pretrain), "fitted_pretrain": array_sha256(fitted),
               "pre_dev": array_sha256(pre_dev), "initial_encoder": state_sha256(initial),
               "checkpoint": fit.checkpoint and state_sha256(fit.checkpoint.state)}
    return ArmResult(arm, fit, recipe, seed, world_id, digests, init_id, final)


def restore_arm(arm, checkpoint, *, device="cpu"):
    """Frozen eval-mode model of one arm, ready for the J1 extract function."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}, expected one of {ARMS}")
    if arm in (JEPA, SHUFFLED_JEPA):
        return restore(checkpoint, device=device)
    if checkpoint is None:
        raise ValueError("no accepted checkpoint to restore; inspect FitResult.status")
    device, architecture = resolve_device(device), checkpoint.architecture
    if arm == RECONSTRUCTION:
        model = MaskedReconstruction(torch.Generator(), **architecture)
    else:
        model = _random_encoder(torch.Generator(), architecture)
    model.load_state_dict(checkpoint.state)
    return model.requires_grad_(False).eval().to(device)
