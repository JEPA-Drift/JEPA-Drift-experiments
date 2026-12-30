"""ML05: deterministic and variational autoencoders beside the matched pooled JEPA8 and PCA8.

fit_matched(arm, pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, recipe,
            architecture=None, device="cpu", init_id=0) -> AutoencoderFit from complete raw rows
            (n, 64), or the ML01 MatchedFit for JEPA.
fit_world(recipe, *, device, init_id=0, architecture=e0.ARCHITECTURE) -> (rows, fits).
frozen_views(fits, pretrain, *, device="cpu") -> {name: View}, raw rows (n, 64) to codes (n, 8).
encode_paths(view, paths, center) -> ({RAW, ODD: (base, tick, 8)}, largest code (8,)).
draw_paths(world, role, condition, bases, target=None, twin=False) -> raw paths (base, 180, 64).

Objective, per row on standardized inputs, in nats: half the summed squared error plus the fixed
GAUSSIAN_CONSTANT, which is left out of the minimized loss, plus KL_WEIGHT times the KL of
N(mean, diag(exp(log variance))) from N(0, I). AE decodes the mean and has no variance head. VAE
and STOCHASTIC_AE decode one sample per row and update and differ only in the KL weight, 1 or 0.

Matching: arms share rows, row batches, initial encoder, AdamW settings, update budget and the
final-epoch state. Autoencoders share the initial decoder and read all columns; JEPA reads masked
columns and has its own predictor. Posterior noise is keyed by seed, world, role and update, so
it is equal in both stochastic arms and uses no global generator.

Reading: VAE minus AE changes sampling and penalty together and is a total recipe contrast. The
zero-weight control enters only if penalty_control accepts its final PRE_DEV variance, a rule
fixed here and applied before NORM and CAL. PRE_DEV never selects a state, arm or world. Active
units count code variances above ACTIVE_FLOOR, which depends on the code scale of AE arms.

Code: the posterior mean, the pooled position of the JEPA encoder. JEPA_POOLED8 is therefore not
the TOKEN_PCA8 readout of ML02. A collapsed coordinate stays in the code; it is never dropped.

Clock: custom, 180 ticks, first score at tick 65, change at ticks 81 to 144, loss L64. An ALT path
is ticks 46 to 225 of one D0 pair with the change removed after tick 144. X2 doubles the private
columns from tick 81, also in null roles.

Streams: one world outside ML02, so its tangent gate neither admits nor selects anything here.
"""
import math
import time
from dataclasses import dataclass
from functools import partial
from typing import Callable, NamedTuple

import numpy as np
import torch
from torch import nn

from experiments import dec29_l4_ml01 as ml01
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, OBS_DIM, ONSET, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2,
    ROLES, SHARED_DIM, _integer, _rng, make_world, sample_pair, sample_rows)
from experiments.masked_night_jepa import ALL_COLUMNS, FeatureEncoder, _linear
from experiments.masked_night_monitor import INVALID
from experiments.masked_night_reconstruction import FROZEN_RANDOM, JEPA, array_sha256
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, INCOMPLETE_NONFINITE, Checkpoint, FitResult, Score,
    _chunks, _finite, _inputs, embedding_rank, extract, resolve_device, training_batches)

AE, VAE, STOCHASTIC_AE = "AE", "VAE", "STOCHASTIC_AE"
KL_WEIGHT = {AE: None, VAE: 1.0, STOCHASTIC_AE: 0.0}
NAMES = {AE: "AE8", VAE: "VAE8", STOCHASTIC_AE: "STOCHASTIC_AE8", JEPA: "JEPA_POOLED8"}
PCA8, RAW, ODD = "PCA8", "RAW", "ODD"
PRIMARY_PAIR = ("ODD_VAE8", "ODD_AE8")
PAIRS = (
    PRIMARY_PAIR, ("RAW_VAE8", "RAW_AE8"), ("ODD_AE8", "ODD_JEPA_POOLED8"),
    ("ODD_VAE8", "ODD_JEPA_POOLED8"), ("ODD_AE8", "RAW_PCA8"), ("ODD_VAE8", "RAW_PCA8"))
CONTROL_PAIRS = (("ODD_VAE8", "ODD_STOCHASTIC_AE8"), ("ODD_STOCHASTIC_AE8", "ODD_AE8"))
USABLE, TOTAL_RECIPE = "PENALTY_CONTROL_USABLE", "TOTAL_RECIPE_ONLY"
GAUSSIAN_CONSTANT = 0.5 * OBS_DIM * math.log(2.0 * math.pi)
ACTIVE_FLOOR, NOISE_FLOOR = 0.01, 0.01

TRAIN_SEED, WORLD_ID, BAND = 20261229, 153, range(18500000, 18500000 + 100000)
CENTER_FIT, CENTER_ROWS = "CENTER_FIT", 1024
OFFSETS = {PRETRAIN: 0, PRE_DEV: 10, CENTER_FIT: 20, NORM: 100, CAL: 1000, HOLD: 10000,
           ALT: 20000}
PATH_TICKS, FIRST_SCORE, FIRST_CHANGED, LAST_CHANGED, CAP = 180, 65, 81, 144, 64

_NOISE_KEY = 0x4D4C3035


@dataclass(frozen=True, eq=False)
class AutoencoderFit(ml01.MatchedFit):
    """MatchedFit of ML01 with one PRE_DEV diagnostic record per epoch."""
    log: tuple


class View(NamedTuple):
    """Frozen map of raw rows (n, 64) to float64 codes (n, 8) with the digest of its state."""
    name: str
    state_sha256: str
    transform: Callable

    def __call__(self, rows):
        return np.asarray(self.transform(rows), dtype=np.float64)


class Autoencoder(nn.Module):
    """J0 encoder with a pooled posterior and a one-hidden-layer decoder of all columns."""

    def __init__(self, generator, *, stochastic, width=64, latent=8, depth=2, heads=4,
                 predictor_width=32, use_reg=True):
        super().__init__()
        self.online = FeatureEncoder(
            generator, width=width, latent=latent, depth=depth, heads=heads, use_reg=use_reg)
        self.decoder = nn.Sequential(
            _linear(latent, predictor_width, generator), nn.GELU(),
            _linear(predictor_width, OBS_DIM, generator))
        self.log_variance = _linear(width, latent, generator) if stochastic else None

    def posterior(self, values, missing):
        """(mean, log variance) of every row, (b, latent); the second is None without a head."""
        online = self.online
        tokens = online.tokenizer(values, missing, ALL_COLUMNS)
        if online.reg is not None:
            tokens = torch.cat([online.reg.expand(len(tokens), -1, -1), tokens], dim=1)
        hidden = online.blocks(tokens)[:, -OBS_DIM:]
        mean = online.projection(hidden).mean(dim=1)
        if self.log_variance is None:
            return mean, None
        return mean, self.log_variance(hidden).mean(dim=1)

    def encode(self, values, missing):
        """Posterior mean (batch, latent), the pooled extraction of every J0 arm."""
        return self.online.encode(values, missing)


def posterior_noise(seed, world_id, role, update, shape):
    """Float32 standard normal draws of one update, a pure function of its arguments."""
    rng = _rng(seed, _NOISE_KEY, world_id, update, ROLES.index(role))
    return torch.from_numpy(rng.standard_normal(shape).astype(np.float32))


def sample_code(mean, log_variance, noise):
    """Posterior sample by reparameterization, or the mean without a variance."""
    return mean if log_variance is None else mean + (0.5 * log_variance).exp() * noise


def objective_terms(prediction, values, mean, log_variance):
    """Half squared error (b,) without the constant and KL by coordinate (b, latent) or None."""
    reconstruction = 0.5 * (prediction - values).square().sum(dim=1)
    if log_variance is None:
        return reconstruction, None
    return reconstruction, 0.5 * (mean.square() + torch.expm1(log_variance) - log_variance)


def batch_loss(arm, model, values, missing, noise):
    """Mean minimized loss of one batch."""
    mean, log_variance = model.posterior(values, missing)
    prediction = model.decoder(sample_code(mean, log_variance, noise))
    reconstruction, kl = objective_terms(prediction, values, mean, log_variance)
    if not KL_WEIGHT[arm]:
        return reconstruction.mean()
    return (reconstruction + KL_WEIGHT[arm] * kl.sum(dim=1)).mean()


@torch.no_grad()
def evaluate(model, values, missing, noise, *, epoch, batch_size):
    """(Score, record) of all PRE_DEV rows at the posterior mean; noise adds one keyed sample."""
    model.eval()
    parts = [model.posterior(*chunk) for chunk in _chunks(values, missing, batch_size)]
    mean = torch.cat([part[0] for part in parts])
    log_variance = None if noise is None else torch.cat([part[1] for part in parts])
    prediction, target = model.decoder(mean).double(), values.double()
    reconstruction, kl = objective_terms(prediction, target, mean, log_variance)
    spread = mean.double().var(dim=0, unbiased=False)
    rank, effective_rank = embedding_rank(mean.cpu().numpy())
    record = {
        "epoch": epoch, "reconstruction": reconstruction.mean().item(),
        "gaussian_constant": GAUSSIAN_CONSTANT, "code_variance": spread.tolist(),
        "active_units": int((spread > ACTIVE_FLOOR).sum()), "rank": rank,
        "effective_rank": effective_rank, "sampled_reconstruction": None, "kl": None,
        "posterior_variance": None, "noise_fraction": None}
    if noise is not None:
        sampled = model.decoder(sample_code(mean, log_variance, noise)).double()
        variance = log_variance.double().exp().mean(dim=0)
        record.update(
            sampled_reconstruction=objective_terms(sampled, target, mean, None)[0].mean().item(),
            kl=kl.double().mean(dim=0).tolist(), posterior_variance=variance.tolist(),
            noise_fraction=(variance / (variance + spread)).tolist())
    score = Score(
        epoch, 2.0 * record["reconstruction"] / OBS_DIM,
        target.var(dim=0, unbiased=False).mean().item(),
        prediction.var(dim=0, unbiased=False).mean().item(), rank, effective_rank)
    return score, record


def _finite_record(record):
    found = [value for value in record.values() if value is not None]
    return bool(np.isfinite(np.hstack(found)).all())


def _train(arm, pretrain, pre_dev, normalizer, *, seed, world_id, init_id, recipe, architecture,
           device):
    """(FitResult, records) of the whole budget with the state after the last epoch."""
    started, device = time.perf_counter(), resolve_device(device)
    values, missing = _inputs(normalizer, pretrain, device)
    held_out = _inputs(normalizer, pre_dev, device)
    if missing.any() or held_out[1].any():
        raise ValueError("the reconstruction loss needs complete rows")
    architecture = {**architecture, "stochastic": KL_WEIGHT[arm] is not None}
    generator = a0.initial_generator(seed, world_id, init_id)
    model = Autoencoder(generator, **architecture).to(device)
    trainable = list(model.parameters())
    optimizer = torch.optim.AdamW(
        trainable, lr=recipe.learning_rate, weight_decay=recipe.weight_decay)

    def noise(role, update, n):
        """Keyed draws of a stochastic arm on the model device."""
        if not architecture["stochastic"]:
            return None
        shape = n, model.online.projection.out_features
        return posterior_noise(seed, world_id, role, update, shape).to(device)

    dev_noise, per_epoch = noise(PRE_DEV, 0, len(pre_dev)), recipe.updates // recipe.epochs
    status, checkpoint, scores, log, updates = COMPLETE, None, [], [], 0
    try:
        for rows, _ in training_batches(recipe, seed, world_id):
            rows = torch.from_numpy(rows).to(device)
            model.train()
            loss = batch_loss(arm, model, values[rows], missing[rows],
                              noise(PRETRAIN, updates, len(rows)))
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
            score, record = evaluate(model, *held_out, dev_noise, epoch=updates // per_epoch,
                                     batch_size=recipe.batch_size)
            scores.append(score)
            log.append(record)
            if not _finite_record(record):
                status = INCOMPLETE_NONFINITE
                break
    except KeyboardInterrupt:
        status = INCOMPLETE_INTERRUPTED
    if status == COMPLETE:
        checkpoint = Checkpoint(
            recipe.epochs, updates, architecture, normalizer, a0._cpu_state(model))
    return FitResult(status, checkpoint, tuple(scores), updates, recipe.updates,
                     time.perf_counter() - started), tuple(log)


def fit_matched(arm, pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, recipe,
                architecture=None, device="cpu", init_id=0):
    """Fit one arm for the whole budget, with the input checks and digests of ML01."""
    if arm not in (*KL_WEIGHT, JEPA):
        raise ValueError(f"unknown arm {arm!r}, expected one of {(*KL_WEIGHT, JEPA)}")
    options = {"seed": seed, "world_id": world_id, "init_id": init_id, "recipe": recipe,
               "architecture": dict(architecture or {}), "device": device}
    matched = ml01.fit_matched(
        JEPA if arm == JEPA else FROZEN_RANDOM, pretrain, pre_dev, pretrain_role=pretrain_role,
        pre_dev_role=pre_dev_role, **options)
    if arm == JEPA:
        return matched
    fit, log = _train(
        arm, pretrain, pre_dev, matched.fit.checkpoint.normalizer, **options)
    operations = None
    if fit.status == COMPLETE:
        operations = {"optimizer_updates": fit.updates, "backward_passes": fit.updates,
                      "online_forwards": fit.updates, "teacher_forwards": 0}
    digests = {**matched.digests,
               "checkpoint": fit.checkpoint and a0.state_sha256(fit.checkpoint.state)}
    return AutoencoderFit(arm, init_id, fit, digests, operations, log)


def null_rows(role, n):
    """Raw CLEAN rows (n, 64) of PRETRAIN, PRE_DEV or CENTER_FIT in the declared world."""
    world, kind = make_world(e0.SEED, WORLD_ID), DIAG if role == CENTER_FIT else role
    return sample_rows(world, kind, n, replicate=bases_of(role, 1)[0])


def input_center():
    """Mean (64,) of the CENTER_FIT rows, the reflection center of every odd code."""
    return null_rows(CENTER_FIT, CENTER_ROWS).mean(axis=0)


def bases_of(role, n_base):
    """Replicates of one role, which must end before the first one of the next role."""
    first = OFFSETS[role]
    room = min([start for start in OFFSETS.values() if start > first], default=len(BAND)) - first
    return BAND[first:first + _integer("n_base", n_base, 1, room + 1)]


def fit_world(recipe, *, device, init_id=0, architecture=e0.ARCHITECTURE):
    """({role: rows}, {arm: fit}) of every arm in the one declared world."""
    rows = {PRETRAIN: null_rows(PRETRAIN, recipe.n_pretrain),
            PRE_DEV: null_rows(PRE_DEV, recipe.n_pre_dev)}
    return rows, {arm: fit_matched(
        arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=TRAIN_SEED, world_id=WORLD_ID, recipe=recipe, architecture=architecture,
        device=device, init_id=init_id) for arm in (*KL_WEIGHT, JEPA)}


def penalty_control(control):
    """Whether the zero-weight control has a usable variance on PRE_DEV after its last epoch."""
    usable = control.fit.status == COMPLETE and (
        min(control.log[-1]["noise_fraction"]) >= NOISE_FLOOR)
    return USABLE if usable else TOTAL_RECIPE


def frozen_view(arm, checkpoint, *, device="cpu"):
    """View of one final state, also after save_checkpoint and load_checkpoint of J1."""
    if checkpoint is None:
        raise ValueError(f"{arm} has no final state")
    if arm in KL_WEIGHT:
        model = Autoencoder(torch.Generator(), **checkpoint.architecture)
        model.load_state_dict(checkpoint.state)
        model.requires_grad_(False).eval().to(resolve_device(device))
    else:
        model = a0.restore_arm(arm, checkpoint, device=device)
    return View(NAMES[arm], a0.state_sha256(checkpoint.state),
                partial(extract, model, checkpoint.normalizer))


def frozen_views(fits, pretrain, *, device="cpu"):
    """Views of AE, VAE, JEPA and PCA8, then of the zero-weight control if it is usable."""
    shared = {(found.digests["pretrain"], found.digests["initial_encoder"])
              for found in fits.values()}
    if len(shared) != 1 or shared.pop()[0] != array_sha256(pretrain):
        raise ValueError("arms must share the PRETRAIN rows and the initial encoder")
    views = {NAMES[arm]: frozen_view(arm, fits[arm].fit.checkpoint, device=device)
             for arm in (AE, VAE, JEPA)}
    fields, transform = e0._linear(e0.PCA, pretrain)
    views[PCA8] = View(PCA8, fields["state_sha256"], transform)
    if penalty_control(fits[STOCHASTIC_AE]) == USABLE:
        views[NAMES[STOCHASTIC_AE]] = frozen_view(
            STOCHASTIC_AE, fits[STOCHASTIC_AE].fit.checkpoint, device=device)
    return views


def encode_paths(view, paths, center):
    """RAW and ODD codes of raw paths, and the largest code of x and 2 center - x by column."""
    rows = np.asarray(paths).reshape(-1, OBS_DIM)
    raw, reflected = view(rows), view(2.0 * center - rows)
    codes = {RAW: raw, ODD: (raw - reflected) / 2.0}
    return ({kind: found.reshape(*np.shape(paths)[:2], -1) for kind, found in codes.items()},
            np.maximum(np.abs(raw), np.abs(reflected)).max(axis=0))


def draw_paths(world, role, condition, bases, target=None, twin=False):
    """Raw paths on the custom clock; target and twin concern ALT alone."""
    if condition not in (CLEAN, PRIVATE_SCALE_X2):
        raise ValueError(f"unknown condition {condition!r}")
    if role == ALT:
        start, episode = ONSET + 1 - FIRST_CHANGED, slice(FIRST_CHANGED - 1, LAST_CHANGED)
        null, alt = (np.stack(side)[:, start:start + PATH_TICKS] for side in zip(
            *(sample_pair(world, target, replicate=base) for base in bases)))
        paths = null
        if not twin:
            paths[:, episode] = alt[:, episode]
    else:
        paths = np.stack([
            sample_rows(world, role, PATH_TICKS, replicate=base) for base in bases])
    if condition == PRIVATE_SCALE_X2:
        paths[:, FIRST_CHANGED - 1:, SHARED_DIM:] *= 2.0
    return paths


def useful_loss(hits):
    """L64 of first alarms on the custom clock: delay from 1, else 64, and NaN if invalid."""
    hits = np.asarray(hits)
    useful = (hits >= FIRST_CHANGED) & (hits <= LAST_CHANGED)
    loss = np.where(useful, hits - FIRST_CHANGED + 1.0, float(CAP))
    return np.where(hits == INVALID, np.nan, loss)
