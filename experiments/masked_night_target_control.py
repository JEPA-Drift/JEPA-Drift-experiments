"""Matched training-target control: full-row against target-only EMA teacher latents.

fit_pair(pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, init_id, recipe,
         architecture=None, device="cpu") -> PairedFit, from raw x (n, 64), NaN is missing.
teacher_targets(arm, model, values, missing, columns) -> detached (b, k, d), in columns order.
TargetObjective(arm) -> batch_objective of fit_jepa for one arm, which also digests its inputs.

Arms: the FULL_ROW teacher encodes all columns and then the targets are selected, as in the
stock objective. The TARGET_ONLY teacher reads the target columns alone, in target order. The
online context pass, predictor and loss are the same code in both arms.

Matching: the arms share rows, masks, order, normalization, the whole initial model,
architecture, AdamW settings, EMA momentum, update budget and the final-epoch rule. Digests of
the initial model and of every batch and mask are taken inside each fit; a mismatch raises.

Differences: the teacher attention context, hence target geometry and scale, the teacher cost
and, after the first update, the online weights and EMA trajectories. A contrast estimates the
whole training intervention, not the effect of teacher context at a fixed teacher.

Scores: fit_jepa scores PRE_DEV against the stock full-row target of each arm's own teacher.
For TARGET_ONLY that is not the training objective. The scores do not compare arms and do not
choose the retained weights.

Stop policy: arms run in ARMS order for the whole budget, and finite scores never stop a fit.
After a nonfinite arm the other arm still runs, so both outcomes are recorded. After an
interrupted arm no further arm starts. Unless both arms are COMPLETE, the pair is incomplete
and no weights of either arm are returned, while statuses, scores and digests are kept. Any
exception, or an interrupt outside the update loop, propagates and returns no pair.

Seeds: seed, world_id and init_id are required and key the streams of fit_jepa. This module
draws nothing and registers nothing. The earlier unregistered range [18700000, 18800000)
overlaps ML04 [18740000, 18750000), so production seeds, storage and time await a separately
reviewed canary.

Cost: the hook of fit_jepa runs after the stock forward pass, so every update has two online
and two teacher passes in both arms. Only the second teacher pass differs, reading all columns
or the targets. Batches are copied to the CPU for their digest.

Future detector reading, a proposal that nothing here computes: the episode starts at tick 126
and lasts 64 ticks with H = 375. For a first alarm T, the loss is T - 126 + 1 if
126 <= T < 190 and 125 otherwise, with the cap 64 alongside. It needs exact pairing and a risk
assessment, and stays separate from prediction.
"""
import hashlib
from dataclasses import dataclass, replace
from typing import Optional

import numpy as np
import torch

from experiments.masked_night_data import OBS_DIM
from experiments.masked_night_jepa import ALL_COLUMNS
from experiments.masked_night_tokens import _column_index, fit_normalizer
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, INCOMPLETE_NONFINITE, Checkpoint, FitResult, fit_jepa)

FULL_ROW, TARGET_ONLY = "FULL_ROW", "TARGET_ONLY"
ARMS = (FULL_ROW, TARGET_ONLY)
NOT_STARTED = "NOT_STARTED"


@dataclass(frozen=True, eq=False)
class ArmFit:
    """One arm; fit is None if NOT_STARTED, and its checkpoint is None in an incomplete pair."""
    arm: str
    status: str
    fit: Optional[FitResult]
    provenance: dict


@dataclass(frozen=True, eq=False)
class PairedFit:
    """Both arms in ARMS order with their shared provenance; usable only if COMPLETE."""
    status: str
    arms: dict
    provenance: dict


def _absorb(digest, name, array):
    array = np.asarray(array)
    digest.update(f"{name} {array.dtype.str} {array.shape}\n".encode())
    digest.update(array.tobytes())


def _sha256(arrays):
    digest = hashlib.sha256()
    for name, array in arrays.items():
        _absorb(digest, name, array)
    return digest.hexdigest()


def _cpu_state(model):
    return {name: tensor.detach().to("cpu", copy=True)
            for name, tensor in model.state_dict().items()}


def _check_arm(arm):
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}, expected one of {ARMS}")


@torch.no_grad()
def teacher_targets(arm, model, values, missing, columns):
    """Teacher latents of the given columns, read from the full row or from them alone."""
    _check_arm(arm)
    columns = _column_index("target", columns)
    if arm == TARGET_ONLY:
        return model.teacher(values, missing, columns)
    full_row = model.teacher(values, missing, ALL_COLUMNS)
    return full_row[:, torch.as_tensor(columns, device=full_row.device)]


class TargetObjective:
    """batch_objective of one arm: masked MSE against its own detached teacher targets."""

    def __init__(self, arm):
        _check_arm(arm)
        self.arm, self.initial_sha256 = arm, None
        self._schedule = hashlib.sha256()

    @property
    def schedule_sha256(self):
        """Digest of every normalized batch and mask seen so far, in order."""
        return self._schedule.hexdigest()

    def __call__(self, loss, model, values, missing, mask):
        if self.initial_sha256 is None:
            self.initial_sha256 = _sha256(_cpu_state(model))
        for name, array in (("values", values.cpu()), ("missing", missing.cpu()),
                            ("context", mask.context), ("target", mask.target)):
            _absorb(self._schedule, name, array)
        latents = model.online(values, missing, mask.context)
        identities = model.online.tokenizer.column_identity(mask.target)
        prediction = model.predictor(latents, identities)
        target = teacher_targets(self.arm, model, values, missing, mask.target)
        return (prediction - target).square().mean()


def _fit_arm(arm, pretrain, pre_dev, normalizer, options):
    """ArmFit holding the final-epoch state, whether or not PRE_DEV found it viable."""
    objective, finals = TargetObjective(arm), []
    fit = fit_jepa(pretrain, pre_dev, batch_objective=objective,
                   on_final=lambda model: finals.append(_cpu_state(model)), **options)
    provenance = {
        "initial_sha256": objective.initial_sha256, "schedule_sha256": objective.schedule_sha256,
        "final_sha256": _sha256(finals[0]) if finals else None, "selection_status": fit.status,
        "target_teacher_columns": (
            OBS_DIM if arm == FULL_ROW else options["recipe"].mask.n_target)}
    if finals:
        checkpoint = Checkpoint(fit.scores[-1].epoch, fit.updates, dict(options["architecture"]),
                                normalizer, finals[0])
        fit = replace(fit, status=COMPLETE, checkpoint=checkpoint)
    return ArmFit(arm, fit.status, fit, provenance)


def _check_matched(status, arms):
    """Raise unless the fits saw equal initial models and, once complete, equal schedules."""
    names = ("initial_sha256", "schedule_sha256") if status == COMPLETE else ("initial_sha256",)
    for name in names:
        found = {arm.provenance.get(name) for arm in arms.values()} - {None}
        if len(found) > 1:
            raise RuntimeError(f"arms are not matched: {name} differs")


def fit_pair(pretrain, pre_dev, *, pretrain_role, pre_dev_role, seed, world_id, init_id, recipe,
             architecture=None, device="cpu"):
    """Fit both arms on the same declared PRETRAIN and PRE_DEV rows under the stop policy."""
    pretrain, pre_dev = np.asarray(pretrain), np.asarray(pre_dev)
    options = {"pretrain_role": pretrain_role, "pre_dev_role": pre_dev_role, "seed": seed,
               "world_id": world_id, "init_id": init_id, "recipe": recipe, "device": device,
               "architecture": dict(architecture or {})}
    normalizer, arms = fit_normalizer(pretrain, pretrain_role), {}
    for arm in ARMS:
        if INCOMPLETE_INTERRUPTED in [found.status for found in arms.values()]:
            arms[arm] = ArmFit(arm, NOT_STARTED, None, {})
        else:
            arms[arm] = _fit_arm(arm, pretrain, pre_dev, normalizer, options)
    statuses = [found.status for found in arms.values()]
    status = next((stop for stop in (INCOMPLETE_INTERRUPTED, INCOMPLETE_NONFINITE)
                   if stop in statuses), COMPLETE)
    _check_matched(status, arms)
    if status != COMPLETE:
        arms = {arm: replace(found, fit=found.fit and replace(found.fit, checkpoint=None))
                for arm, found in arms.items()}
    moments = {"mean": normalizer.mean, "scale": normalizer.scale}
    return PairedFit(status, arms, {
        **options, "device": str(device), "arm_order": ARMS, "torch": str(torch.__version__),
        "pretrain_sha256": _sha256({"x": pretrain}), "pre_dev_sha256": _sha256({"x": pre_dev}),
        "normalizer_sha256": _sha256(moments)})
