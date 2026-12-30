"""Focused checks of the matched training-target control on small CPU fixtures."""
import numpy as np
import pytest
import torch

from experiments import masked_night_target_control as c0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1
from experiments.masked_night_data import OBS_DIM, PRE_DEV, PRETRAIN
from experiments.masked_night_jepa import MaskedJEPA

SEED, BATCH = 20261225, 5
ARCHITECTURE = {"width": 16, "latent": 4, "depth": 1, "heads": 2, "predictor_width": 8}
CONFIG = m0.MaskConfig(m0.WHOLE_GROUPS, 16, 4)
MASK = m0.sample_mask(CONFIG, np.random.default_rng(SEED))
CONTEXT, TARGET = MASK.context.tolist(), MASK.target.tolist()
RECIPE = j1.Recipe(n_pretrain=32, n_pre_dev=16, batch_size=16, epochs=2, n_dev_masks=2,
                   mask=CONFIG)
ROLES = {"pretrain_role": PRETRAIN, "pre_dev_role": PRE_DEV}
each_arm = pytest.mark.parametrize("arm", c0.ARMS)


@pytest.fixture
def batch():
    generator = torch.Generator().manual_seed(1)
    values = torch.randn(BATCH, OBS_DIM, generator=generator)
    return values, torch.rand(BATCH, OBS_DIM, generator=generator) < 0.2


@pytest.fixture
def model():
    return MaskedJEPA(torch.Generator().manual_seed(SEED), **ARCHITECTURE)


def _rows():
    rng = np.random.default_rng(SEED)
    rows = rng.standard_normal((RECIPE.n_pretrain + RECIPE.n_pre_dev, OBS_DIM))
    rows[rng.random(rows.shape) < 0.1] = np.nan
    return rows[:RECIPE.n_pretrain].copy(), rows[RECIPE.n_pretrain:].copy()


def _pair(pretrain, pre_dev, init_id=0, **roles):
    return c0.fit_pair(pretrain, pre_dev, seed=SEED, world_id=0, init_id=init_id, recipe=RECIPE,
                       architecture=ARCHITECTURE, **{**ROLES, **roles})


def _loss_and_gradients(model, loss):
    trainable = [p for p in model.parameters() if p.requires_grad]
    return [loss.detach(), *torch.autograd.grad(loss, trainable)]


def test_full_row_matches_the_stock_objective_and_gradients(model, batch):
    prediction, target = model(*batch, MASK)
    stock = (prediction - target).square().mean()
    expected = _loss_and_gradients(model, stock)
    full, only = (
        _loss_and_gradients(model, c0.TargetObjective(arm)(stock, model, *batch, MASK))
        for arm in c0.ARMS)
    for found, reference in zip(full, expected):
        torch.testing.assert_close(found, reference, rtol=1e-6, atol=1e-7)
    assert not all(map(torch.allclose, only, expected))


@each_arm
def test_targets_are_detached_and_in_the_requested_order(model, batch, arm):
    target = c0.teacher_targets(arm, model, *batch, TARGET)
    backward = c0.teacher_targets(arm, model, *batch, TARGET[::-1])
    torch.testing.assert_close(backward.flip(1), target, rtol=1e-5, atol=1e-5)
    assert not torch.allclose(backward, target, atol=1e-3)
    assert not target.requires_grad
    c0.TargetObjective(arm)(None, model, *batch, MASK).backward()
    assert all(p.grad is None for p in model.teacher.parameters())
    assert all(p.grad is not None for p in model.online.parameters())


def test_only_the_full_row_target_sees_the_context(model, batch):
    values, missing = batch
    shifted, flipped, moved = values.clone(), missing.clone(), values.clone()
    shifted[:, CONTEXT] += 1.0
    flipped[:, CONTEXT] = ~missing[:, CONTEXT]
    moved[:, TARGET] += 1.0
    full, only = (c0.teacher_targets(arm, model, *batch, TARGET) for arm in c0.ARMS)
    for changed in ((shifted, missing), (values, flipped)):
        assert torch.equal(only, c0.teacher_targets(c0.TARGET_ONLY, model, *changed, TARGET))
        again = c0.teacher_targets(c0.FULL_ROW, model, *changed, TARGET)
        assert not torch.allclose(full, again, atol=1e-3)
    again = c0.teacher_targets(c0.TARGET_ONLY, model, moved, missing, TARGET)
    assert not torch.allclose(only, again, atol=1e-3)


def test_pair_is_matched_and_full_row_replays_the_stock_fit():
    pretrain, pre_dev = _rows()
    before = torch.get_rng_state()
    pair, other = _pair(pretrain, pre_dev), _pair(pretrain, pre_dev, init_id=1)
    assert torch.equal(before, torch.get_rng_state())
    full, only = (pair.arms[arm] for arm in c0.ARMS)
    assert pair.status == full.status == only.status == j1.COMPLETE
    for name in ("initial_sha256", "schedule_sha256"):
        assert full.provenance[name] == only.provenance[name] is not None
    assert full.provenance["final_sha256"] != only.provenance["final_sha256"]
    assert full.provenance["target_teacher_columns"] == OBS_DIM
    assert only.provenance["target_teacher_columns"] == len(TARGET)
    for found in (full, only):
        checkpoint = found.fit.checkpoint
        assert (checkpoint.epoch, checkpoint.update) == (RECIPE.epochs, RECIPE.updates)
    replicate = other.arms[c0.FULL_ROW].provenance
    assert replicate["schedule_sha256"] == full.provenance["schedule_sha256"]
    assert replicate["initial_sha256"] != full.provenance["initial_sha256"]
    stock = []
    j1.fit_jepa(pretrain, pre_dev, seed=SEED, world_id=0, recipe=RECIPE, **ROLES,
                architecture=ARCHITECTURE, on_final=lambda m: stock.append(m.state_dict()))
    for name, tensor in stock[0].items():
        torch.testing.assert_close(
            full.fit.checkpoint.state[name], tensor, rtol=1e-5, atol=1e-5)


def test_final_weights_are_kept_without_a_viable_score():
    pair = _pair(_rows()[0], np.zeros((RECIPE.n_pre_dev, OBS_DIM)))
    assert pair.status == j1.COMPLETE
    for found in pair.arms.values():
        assert found.provenance["selection_status"] == j1.NO_VIABLE_CHECKPOINT
        assert found.fit.checkpoint.update == RECIPE.updates


@each_arm
@pytest.mark.parametrize("status", [j1.INCOMPLETE_NONFINITE, j1.INCOMPLETE_INTERRUPTED])
def test_an_incomplete_arm_withholds_both(monkeypatch, arm, status):
    real, (other,) = c0.teacher_targets, set(c0.ARMS) - {arm}

    def failing(name, *args):
        if name == arm and status == j1.INCOMPLETE_INTERRUPTED:
            raise KeyboardInterrupt
        return real(name, *args) * (float("nan") if name == arm else 1.0)

    monkeypatch.setattr(c0, "teacher_targets", failing)
    pair = _pair(*_rows())
    skipped = status == j1.INCOMPLETE_INTERRUPTED and arm == c0.FULL_ROW
    assert pair.status == pair.arms[arm].status == status
    assert pair.arms[other].status == (c0.NOT_STARTED if skipped else j1.COMPLETE)
    assert all(not found.fit or found.fit.checkpoint is None for found in pair.arms.values())
    assert skipped or pair.arms[other].provenance["final_sha256"]


@pytest.mark.parametrize("name", ["initial_sha256", "schedule_sha256"])
def test_unmatched_arms_raise(name):
    shared = {"initial_sha256": "", "schedule_sha256": ""}
    arms = {arm: c0.ArmFit(arm, j1.COMPLETE, None, {**shared, name: arm}) for arm in c0.ARMS}
    with pytest.raises(RuntimeError, match=name):
        c0._check_matched(j1.COMPLETE, arms)


def test_wrong_roles_and_arms_are_rejected():
    for roles in ({"pretrain_role": PRE_DEV}, {"pre_dev_role": PRETRAIN}):
        with pytest.raises(ValueError, match="role"):
            _pair(*_rows(), **roles)
    with pytest.raises(ValueError, match="arm"):
        c0.TargetObjective("OTHER")
