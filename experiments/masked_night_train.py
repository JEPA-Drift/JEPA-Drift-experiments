"""J1 bounded PRETRAIN fit and frozen extraction for the masked-night experiments.

Shapes, with n rows, D = OBS_DIM and latent width d:
fit_jepa(pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, recipe=Recipe(),
         architecture=None, device="cpu", on_final=None, init_id=0, on_score=None,
         batch_objective=None)
         -> FitResult, from raw x (n, D) where NaN is missing; on_final(model) runs once if
         the complete budget ends finite, viable or not. on_score(score, model, updates) runs
         after each finite epoch score and raw-MSE selection; its inputs are read-only.
         batch_objective(prediction_loss, model, values, missing, mask) runs once per update,
         on the exact PRETRAIN batch and mask of that update, and returns the scalar tensor to
         minimize. It must not modify its inputs and must keep every trainable parameter in the
         graph, as prediction_loss does. Scores and selection keep the raw masked MSE.
training_batches(recipe, seed, world_id) -> iterator of (rows (batch_size,), ColumnMask).
fixed_masks(recipe, seed, world_id) -> tuple of n_dev_masks ColumnMask.
score_checkpoint(model, values, missing, masks, *, epoch, batch_size) -> Score.
embedding_rank(embedding) -> (rank, effective_rank) of an (n, d) array.
restore(checkpoint, *, device="cpu") -> frozen eval-mode MaskedJEPA on that device.
extract(model, normalizer, x, *, batch_size=256) -> float32 array (n, d).
save_checkpoint(checkpoint, path) -> None and load_checkpoint(path) -> Checkpoint.
resolve_device(device="cpu") -> torch.device and module_device(module) -> torch.device.

Matched arms: training_batches and fixed_masks depend only on the recipe, seed and world_id.
Fewer epochs reuse a prefix of a longer schedule at the same n_pretrain and batch_size, but
different PRETRAIN sizes share no prefix. extract accepts any module with an encode method,
such as a FeatureEncoder. architecture holds the MaskedJEPA keyword arguments.

Devices: device is cpu or cuda[:index]; an unavailable CUDA device raises, never falling back.
Parameters are drawn on CPU, then the model and normalized rows move once. Checkpoint tensors
are always CPU copies, so save, load and restore work on either device. score_checkpoint needs
inputs on the model device; extract moves its rows there and returns a CPU NumPy array.

Budget: a complete fit runs recipe.updates AdamW steps, each followed by one EMA step.
Finite scores, taken after each epoch, never stop or extend the fit. A nonfinite loss, gradient,
parameter or score, or a KeyboardInterrupt, ends it with an INCOMPLETE status. Only a
COMPLETE result has a checkpoint. The interrupt is absorbed, so callers must check status.

Scores: fixed masks are pooled over all PRE_DEV rows. Variances are centered across rows
separately for each mask, column and latent, so column identity earns no credit. The
per-column constant predictor is the PRE_DEV target mean, so its MSE is target_variance and
skill = 1 - mse / target_variance, or None when that denominator is degenerate. A candidate
is viable when its scores are finite and both variances exceed VARIANCE_FLOOR = 1e-6, a row
standard deviation of 1e-3 against latents of order 1. The smallest viable MSE wins and
ties keep the earlier epoch. MSE is in teacher units, whose scale can drift between epochs.

Rank: from the row-centered covariance of the PRE_DEV encode output. rank counts eigenvalues
above VARIANCE_FLOOR and effective_rank is the participation ratio. A nonfinite embedding has
rank 0 and effective_rank nan, which makes the score nonfinite.

Seeds: stream keys extend the D0 domains 0 to 2, so append only and never reorder.
init_id enters the initialization stream only, so every init_id of one world_id keeps the same
schedules and masks. init_id 0 is the historical stream.
"""
import math
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import torch

from experiments.masked_night_data import OBS_DIM, PRE_DEV, PRETRAIN, _integer, _rng
from experiments.masked_night_jepa import MaskedJEPA
from experiments.masked_night_tokens import (
    WHOLE_GROUPS, MaskConfig, Normalizer, fit_normalizer, sample_mask)

COMPLETE, NO_VIABLE_CHECKPOINT = "COMPLETE", "NO_VIABLE_CHECKPOINT"
INCOMPLETE_NONFINITE = "INCOMPLETE_NONFINITE"
INCOMPLETE_INTERRUPTED = "INCOMPLETE_INTERRUPTED"
MAX_EPOCHS, VARIANCE_FLOOR = 40, 1e-6

_INIT_KEY, _ORDER_KEY, _MASK_KEY, _DEV_MASK_KEY = 3, 4, 5, 6


@dataclass(frozen=True)
class Recipe:
    """Data sizes, update budget, optimizer settings and mask configuration of one fit."""
    n_pretrain: int = 8192
    n_pre_dev: int = 2048
    batch_size: int = 256
    epochs: int = MAX_EPOCHS
    learning_rate: float = 1e-3
    weight_decay: float = 0.01
    momentum: float = 0.996
    n_dev_masks: int = 8
    mask: MaskConfig = MaskConfig(WHOLE_GROUPS, 16, 4)

    def __post_init__(self):
        _integer("epochs", self.epochs, 1, MAX_EPOCHS + 1)
        for name in ("n_pretrain", "n_pre_dev", "batch_size", "n_dev_masks"):
            _integer(name, getattr(self, name), 1, 2 ** 31)
        if self.n_pretrain % self.batch_size:
            raise ValueError("batch_size must divide n_pretrain")

    @property
    def updates(self):
        """Total optimizer updates of a complete fit."""
        return self.epochs * (self.n_pretrain // self.batch_size)


@dataclass(frozen=True)
class Score:
    """PRE_DEV diagnostics of one checkpoint candidate; skill and viable are derived."""
    epoch: int
    mse: float
    target_variance: float
    prediction_variance: float
    rank: int
    effective_rank: float
    degenerate_constant: bool = field(init=False)
    skill: Optional[float] = field(init=False)
    viable: bool = field(init=False)

    def __post_init__(self):
        variances = self.target_variance, self.prediction_variance
        finite = _finite_score(self)
        degenerate = not self.target_variance > VARIANCE_FLOOR
        skill = 1.0 - self.mse / self.target_variance if finite and not degenerate else None
        object.__setattr__(self, "degenerate_constant", degenerate)
        object.__setattr__(self, "skill", skill)
        object.__setattr__(self, "viable", finite and min(variances) > VARIANCE_FLOOR)


@dataclass(frozen=True, eq=False)
class Checkpoint:
    """Detached full model state with everything needed to rebuild and normalize."""
    epoch: int
    update: int
    architecture: dict
    normalizer: Normalizer
    state: dict


@dataclass(frozen=True, eq=False)
class FitResult:
    """Outcome of one fit; checkpoint is None unless status is COMPLETE."""
    status: str
    checkpoint: Optional[Checkpoint]
    scores: tuple
    updates: int
    budget: int
    wall_seconds: float


def _stream(key, seed, world_id, init_id=0):
    seed = _integer("seed", seed, 0, 2 ** 64)
    init_id = _integer("init_id", init_id, 0, 2 ** 32)
    return _rng(seed, key, _integer("world_id", world_id, 0, 2 ** 32), init_id)


def resolve_device(device="cpu"):
    """The requested CPU or indexed CUDA torch.device; an unavailable CUDA device raises."""
    device = torch.device(device)
    if device.type == "cpu":
        return torch.device("cpu")
    if device.type != "cuda":
        raise ValueError(f"device must be cpu or cuda, got {device}")
    if not torch.cuda.is_available():
        raise RuntimeError(f"CUDA device {device} was requested but CUDA is not available")
    index = torch.cuda.current_device() if device.index is None else device.index
    if index >= torch.cuda.device_count():
        raise RuntimeError(f"CUDA device {device} was requested but does not exist")
    return torch.device("cuda", index)


def module_device(module):
    """The single device holding every parameter of a module, or CPU if it has none."""
    devices = {parameter.device for parameter in module.parameters()} or {torch.device("cpu")}
    if len(devices) != 1:
        raise ValueError(f"module parameters span devices {sorted(map(str, devices))}")
    return devices.pop()


def _finite(tensors):
    return bool(torch.stack([tensor.isfinite().all() for tensor in tensors]).all())


def _finite_score(score):
    return all(map(math.isfinite, (score.mse, score.target_variance,
                                   score.prediction_variance, score.effective_rank)))


def _objective(loss):
    """The batch_objective result, which must be a scalar tensor attached to the graph."""
    if not isinstance(loss, torch.Tensor):
        raise ValueError(f"batch_objective must return a tensor, got {type(loss).__name__}")
    if loss.ndim or not loss.requires_grad:
        raise ValueError("batch_objective must return a differentiable scalar, got shape "
                         f"{tuple(loss.shape)} with requires_grad={loss.requires_grad}")
    return loss


def _inputs(normalizer, x, device):
    return tuple(torch.from_numpy(array).to(device) for array in normalizer.normalize(x))


def training_batches(recipe, seed, world_id):
    """Yield the PRETRAIN row index and ColumnMask of every update in the budget."""
    order, draws = _stream(_ORDER_KEY, seed, world_id), _stream(_MASK_KEY, seed, world_id)
    for _ in range(recipe.epochs):
        for rows in order.permutation(recipe.n_pretrain).reshape(-1, recipe.batch_size):
            yield rows, sample_mask(recipe.mask, draws)


def fixed_masks(recipe, seed, world_id):
    """The PRE_DEV masks that score every checkpoint candidate of one fit."""
    draws = _stream(_DEV_MASK_KEY, seed, world_id)
    return tuple(sample_mask(recipe.mask, draws) for _ in range(recipe.n_dev_masks))


def _chunks(values, missing, batch_size):
    return zip(values.split(batch_size), missing.split(batch_size))


@torch.no_grad()
def _encode(model, values, missing, batch_size):
    model.eval()
    parts = [model.encode(*chunk) for chunk in _chunks(values, missing, batch_size)]
    return torch.cat(parts).detach().cpu().numpy()


def embedding_rank(embedding):
    """Rank above VARIANCE_FLOOR and effective rank of the row-centered (n, d) embedding."""
    centered = np.asarray(embedding, dtype=np.float64)
    centered = centered - centered.mean(axis=0)
    if not np.isfinite(centered).all():
        return 0, math.nan
    spectrum = np.linalg.eigvalsh(centered.T @ centered / len(centered)).clip(min=0.0)
    rank = int((spectrum > VARIANCE_FLOOR).sum())
    return rank, float(spectrum.sum() ** 2 / (spectrum ** 2).sum()) if rank else 0.0


@torch.no_grad()
def score_checkpoint(model, values, missing, masks, *, epoch, batch_size):
    """Score one candidate on fixed rows and masks; leaves the model in eval mode."""
    model.eval()
    pooled = []
    # ponytail: the teacher reruns per mask; cache its full rows if scoring dominates the fit.
    for mask in masks:
        parts = [model(*chunk, mask) for chunk in _chunks(values, missing, batch_size)]
        prediction, target = (torch.cat(side).double() for side in zip(*parts))
        terms = ((prediction - target).square(), target.var(dim=0, unbiased=False),
                 prediction.var(dim=0, unbiased=False))
        pooled.append(torch.stack([term.mean() for term in terms]))
    pooled = torch.stack(pooled).cpu().numpy()
    mse, target_variance, prediction_variance = pooled.mean(axis=0).tolist()
    embedding = _encode(model, values, missing, batch_size)
    return Score(epoch, mse, target_variance, prediction_variance, *embedding_rank(embedding))


def fit_jepa(pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id,
             recipe=Recipe(), architecture=None, device="cpu", on_final=None, init_id=0,
             on_score=None, batch_objective=None):
    """Fit J0 on PRETRAIN for the whole budget and select one checkpoint on PRE_DEV."""
    started = time.perf_counter()
    device = resolve_device(device)
    if (pretrain_role, pre_dev_role) != (PRETRAIN, PRE_DEV):
        raise ValueError(f"roles must be {PRETRAIN} and {PRE_DEV}, "
                         f"got {pretrain_role!r} and {pre_dev_role!r}")
    pretrain, pre_dev = np.asarray(pretrain), np.asarray(pre_dev)
    expected = (recipe.n_pretrain, OBS_DIM), (recipe.n_pre_dev, OBS_DIM)
    if (pretrain.shape, pre_dev.shape) != expected:
        raise ValueError(f"expected shapes {expected}, got {pretrain.shape}, {pre_dev.shape}")
    if np.shares_memory(pretrain, pre_dev):
        raise ValueError(f"{PRETRAIN} and {PRE_DEV} must be independent arrays")
    normalizer = fit_normalizer(pretrain, pretrain_role)
    values, missing = _inputs(normalizer, pretrain, device)
    held_out = _inputs(normalizer, pre_dev, device)
    masks = fixed_masks(recipe, seed, world_id)
    architecture = dict(architecture or {})
    init_seed = int(_stream(_INIT_KEY, seed, world_id, init_id).integers(2 ** 63))
    model = MaskedJEPA(torch.Generator().manual_seed(init_seed), **architecture).to(device)
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(
        trainable, lr=recipe.learning_rate, weight_decay=recipe.weight_decay)
    per_epoch = recipe.updates // recipe.epochs
    status, checkpoint, scores = COMPLETE, None, []
    updates, best = 0, math.inf
    try:
        for rows, mask in training_batches(recipe, seed, world_id):
            rows = torch.from_numpy(rows).to(device)
            model.train()
            batch = values[rows], missing[rows]
            prediction, target = model(*batch, mask)
            loss = (prediction - target).square().mean()
            if batch_objective is not None:
                loss = _objective(batch_objective(loss, model, *batch, mask))
            optimizer.zero_grad()
            loss.backward()
            if not _finite([loss, *(p.grad for p in trainable)]):
                status = INCOMPLETE_NONFINITE
                break
            optimizer.step()
            if not _finite(trainable):
                status = INCOMPLETE_NONFINITE
                break
            model.ema_step(recipe.momentum)
            updates += 1
            if updates % per_epoch:
                continue
            score = score_checkpoint(model, *held_out, masks, epoch=updates // per_epoch,
                                     batch_size=recipe.batch_size)
            scores.append(score)
            if not _finite_score(score):
                status = INCOMPLETE_NONFINITE
                break
            if score.viable and score.mse < best:
                best = score.mse
                state = {name: tensor.detach().to("cpu", copy=True)
                         for name, tensor in model.state_dict().items()}
                checkpoint = Checkpoint(score.epoch, updates, architecture, normalizer, state)
            if on_score is not None:
                on_score(score, model, updates)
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


def restore(checkpoint, *, device="cpu"):
    """Frozen eval-mode MaskedJEPA holding the checkpoint state on the requested device."""
    if checkpoint is None:
        raise ValueError("no accepted checkpoint to restore; inspect FitResult.status")
    device = resolve_device(device)
    model = MaskedJEPA(torch.Generator(), **checkpoint.architecture)
    model.load_state_dict(checkpoint.state)
    return model.requires_grad_(False).eval().to(device)


def extract(model, normalizer, x, *, batch_size=256):
    """Detached representations of raw rows; leaves the model in eval mode."""
    values, missing = _inputs(normalizer, x, module_device(model))
    embedding = _encode(model, values, missing, batch_size)
    if not np.isfinite(embedding).all():
        raise ValueError("extracted representations are not finite")
    return embedding


def save_checkpoint(checkpoint, path):
    """Write one checkpoint to a new local file, refusing to overwrite."""
    payload = {"epoch": checkpoint.epoch, "update": checkpoint.update,
               "architecture": checkpoint.architecture, "state": checkpoint.state,
               "mean": checkpoint.normalizer.mean.tolist(),
               "scale": checkpoint.normalizer.scale.tolist()}
    with open(path, "xb") as file:
        torch.save(payload, file)


def load_checkpoint(path):
    """Read a checkpoint written by save_checkpoint, without unpickling arbitrary objects."""
    payload = torch.load(path, map_location="cpu", weights_only=True)
    normalizer = Normalizer(payload.pop("mean"), payload.pop("scale"))
    return Checkpoint(normalizer=normalizer, **payload)
