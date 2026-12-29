"""ML01 row-pair derangement: intact and deranged JEPA beside the two matched controls.

fit_matched(arm, pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, recipe,
            architecture=None, device="cpu", init_id=0) -> MatchedFit, from raw x (n, 64).
derangement(n, rng) -> (n,) permutation without a fixed point, uniform over all of them.
pair_targets(target, order) -> rows of target (b, n_target, d) in that order, columns intact.
teacher_overlap(config) -> column counts of the teacher input, the context and the targets.

Arms: JEPA keeps each context row with its own teacher target row. ROW_DERANGED_JEPA gives it
the complete target row of another base of the same batch. RECONSTRUCTION and FROZEN_RANDOM are
the A0 arms. SHUFFLED_JEPA permutes input columns, a different intervention, and is refused.

Matching: every arm has the A0 schedules, masks, initial encoder, AdamW settings, budget and
final-epoch checkpoint. One mask covers a whole batch, so the batch is the common mask group.
Both JEPA arms run the same code and differ only in the row order of the detached targets. The
orders have their own stream, keyed by seed and world_id like the schedules, not by init_id.

Bases: a row must be one independent draw, as from sample_rows. Repeated rows raise, also
between PRETRAIN and PRE_DEV, but dependence between distinct rows cannot be detected here.

Reading: the teachers follow their own online encoders and diverge after the first update, so a
contrast estimates the whole training intervention, not the effect at a fixed teacher. The
teacher reads all columns, the visible ones included. PRE_DEV scores keep the intact pairs, are
in units of their own teacher and do not compare arms.

Cost: the pairing uses the batch_objective hook of fit_jepa, which exposes no predictions, so
both JEPA arms repeat the training forward pass. The frozen modules stay unchanged because the
locks of F28-L04 and R29-L07 cover their source digests.
"""
import hashlib
from dataclasses import dataclass, replace

import numpy as np
import torch

from experiments import masked_night_reconstruction as a0
from experiments.masked_night_data import OBS_DIM, PRETRAIN, _integer
from experiments.masked_night_reconstruction import FROZEN_RANDOM, JEPA, RECONSTRUCTION
from experiments.masked_night_tokens import fit_normalizer
from experiments.masked_night_train import COMPLETE, Checkpoint, FitResult, _stream, fit_jepa

ROW_DERANGED_JEPA = "ROW_DERANGED_JEPA"
PAIRED = (JEPA, ROW_DERANGED_JEPA)
ARMS = (*PAIRED, RECONSTRUCTION, FROZEN_RANDOM)
FORWARDS = {
    JEPA: (2, 2), ROW_DERANGED_JEPA: (2, 2), RECONSTRUCTION: (1, 0), FROZEN_RANDOM: (0, 0)}

_PAIRING_KEY = 0x4D4C3031


@dataclass(frozen=True, eq=False)
class MatchedFit:
    """One arm; operations count the training passes of a COMPLETE fit and are else None."""
    arm: str
    init_id: int
    fit: FitResult
    digests: dict
    operations: dict


def derangement(n, rng):
    """Uniform permutation of n >= 2 rows that leaves no row in place, by rejection."""
    rows = np.arange(_integer("n", n, 2, 2 ** 31))
    while True:
        order = rng.permutation(rows)
        if (order != rows).all():
            return order


def pair_targets(target, order):
    """Target rows in the given order, which must be a permutation of all rows."""
    if not np.array_equal(np.sort(order), np.arange(len(target))):
        raise ValueError(f"order must be a permutation of {len(target)} rows")
    return target.index_select(0, torch.as_tensor(order, device=target.device))


def teacher_overlap(config):
    """Columns read by the teacher, and how many of them are visible context or targets."""
    return {"teacher": OBS_DIM, "visible": config.n_context, "target": config.n_target}


class PairedObjective:
    """batch_objective of one JEPA arm: masked MSE against intact or deranged teacher rows."""

    def __init__(self, arm, seed, world_id):
        if arm not in PAIRED:
            raise ValueError(f"unknown paired arm {arm!r}, expected one of {PAIRED}")
        self.arm, self._draws = arm, _stream(_PAIRING_KEY, seed, world_id)
        self._digest = hashlib.sha256()

    @property
    def sha256(self):
        """Digest of every row order used so far."""
        return self._digest.hexdigest()

    def __call__(self, loss, model, values, missing, mask):
        prediction, target = model(values, missing, mask)
        order = np.arange(len(target))
        if self.arm == ROW_DERANGED_JEPA:
            order = derangement(len(target), self._draws)
        self._digest.update(order.astype("<i8").tobytes())
        return (prediction - pair_targets(target, order)).square().mean()


def _check_bases(pretrain, pre_dev):
    rows = [row.tobytes() for x in (pretrain, pre_dev)
            for row in np.asarray(x, dtype=np.float64)]
    if len(set(rows)) != len(rows):
        raise ValueError("PRETRAIN and PRE_DEV rows must be distinct independent bases")


def _fit_paired(arm, pretrain, pre_dev, *, seed, world_id, init_id, architecture, **options):
    """(FitResult, digests) of one JEPA arm, with the final-epoch rule and digests of A0."""
    objective, states = PairedObjective(arm, seed, world_id), []
    fit = fit_jepa(
        pretrain, pre_dev, seed=seed, world_id=world_id, init_id=init_id,
        architecture=architecture, batch_objective=objective,
        on_final=lambda model: states.append(a0._cpu_state(model)), **options)
    if states:
        checkpoint = Checkpoint(fit.scores[-1].epoch, fit.updates, architecture,
                                fit_normalizer(pretrain, PRETRAIN), states[0])
        fit = replace(fit, status=COMPLETE, checkpoint=checkpoint)
    generator = a0.initial_generator(seed, world_id, init_id)
    initial = a0._cpu_state(a0._random_encoder(generator, architecture))
    return fit, {
        "pretrain": a0.array_sha256(pretrain), "fitted_pretrain": a0.array_sha256(pretrain),
        "pre_dev": a0.array_sha256(pre_dev), "initial_encoder": a0.state_sha256(initial),
        "checkpoint": fit.checkpoint and a0.state_sha256(fit.checkpoint.state),
        "pairing": objective.sha256}


def fit_matched(arm, pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, recipe,
                architecture=None, device="cpu", init_id=0):
    """Fit one matched arm for the whole budget and keep its state after the last epoch."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}, expected one of {ARMS}")
    _integer("batch_size", recipe.batch_size, 2, 2 ** 31)
    _check_bases(pretrain, pre_dev)
    options = {"pretrain_role": pretrain_role, "pre_dev_role": pre_dev_role, "seed": seed,
               "world_id": world_id, "init_id": init_id, "recipe": recipe, "device": device,
               "architecture": dict(architecture or {})}
    if arm in PAIRED:
        fit, digests = _fit_paired(arm, pretrain, pre_dev, **options)
    else:
        result = a0.fit_arm(arm, pretrain, pre_dev, final=True, **options)
        fit, digests = result.fit, result.digests
    operations = None
    if fit.status == COMPLETE:
        online, teacher = FORWARDS[arm]
        operations = {"optimizer_updates": fit.updates, "backward_passes": fit.updates,
                      "online_forwards": online * fit.updates,
                      "teacher_forwards": teacher * fit.updates}
    return MatchedFit(arm, init_id, fit, digests, operations)
