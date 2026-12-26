"""Focused L21 checks of the fit_jepa batch objective; run `python -m pytest` from the root."""
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_train as j1
from experiments.masked_night_tokens import fit_normalizer

SEED, WORLD = 20261225, 3
ARCHITECTURE = {"width": 16, "latent": 4, "depth": 1, "heads": 2, "predictor_width": 8}
RECIPE = j1.Recipe(n_pretrain=32, n_pre_dev=24, batch_size=8, epochs=3, n_dev_masks=2)
UPDATE, SCORE, FINAL = "UPDATE", "SCORE", "FINAL"


def sample(role, n):
    """Fixture rows of one role with some missing entries."""
    rows = d0.sample_rows(d0.make_world(SEED, WORLD), role, n)
    rows[::7, 5] = np.nan
    return rows


ROWS = {d0.PRETRAIN: sample(d0.PRETRAIN, RECIPE.n_pretrain),
        d0.PRE_DEV: sample(d0.PRE_DEV, RECIPE.n_pre_dev)}
NORMALIZER = fit_normalizer(ROWS[d0.PRETRAIN], d0.PRETRAIN)
INPUTS = {role: j1._inputs(NORMALIZER, rows, "cpu") for role, rows in ROWS.items()}


def fit(log=None, **options):
    """One bounded fit with its epoch and final state digests and a final-state rescore."""
    log, states, final = [] if log is None else log, [], []

    def on_score(score, model, updates):
        log.append(SCORE)
        states.append(a0.state_sha256(model.state_dict()))

    def on_final(model):
        log.append(FINAL)
        masks = j1.fixed_masks(RECIPE, SEED, WORLD)
        final.extend([a0.state_sha256(model.state_dict()), j1.score_checkpoint(
            model, *INPUTS[d0.PRE_DEV], masks, epoch=RECIPE.epochs,
            batch_size=RECIPE.batch_size)])

    result = j1.fit_jepa(
        ROWS[d0.PRETRAIN], ROWS[d0.PRE_DEV], pretrain_role=d0.PRETRAIN,
        pre_dev_role=d0.PRE_DEV, seed=SEED, world_id=WORLD, recipe=RECIPE,
        architecture=ARCHITECTURE, on_final=on_final, on_score=on_score, **options)
    return SimpleNamespace(result=result, states=states, final=final, log=log)


def summary(run):
    """Everything a fit reports except its wall time."""
    found, checkpoint = run.result, run.result.checkpoint
    return (found.status, found.updates, found.budget, found.scores, checkpoint.epoch,
            checkpoint.update, a0.state_sha256(checkpoint.state), run.states, run.final, run.log)


@pytest.fixture(scope="module")
def plain():
    """The fit of the call signature without batch_objective."""
    return fit()


def test_identity_objective_reproduces_the_default_fit(plain):
    """Returning prediction_loss gives equal states, budget, scores and callbacks."""
    assert plain.result.status == j1.COMPLETE
    assert plain.result.updates == plain.result.budget == RECIPE.updates == 12
    assert summary(fit(batch_objective=lambda loss, *_: loss)) == summary(plain)


def test_objective_sees_each_scheduled_pretrain_batch_once(plain):
    """Calls follow the PRETRAIN schedule exactly and never coincide with scoring."""
    log, calls = [], []

    def recorded(loss, model, values, missing, mask):
        log.append(UPDATE)
        calls.append((values, missing, mask))
        prediction, target = model(values, missing, mask)
        assert model.training and loss.requires_grad
        assert torch.equal(loss, (prediction - target).square().mean())
        return loss

    run = fit(log, batch_objective=recorded)
    assert log == ([UPDATE] * 4 + [SCORE]) * RECIPE.epochs + [FINAL]
    assert run.states == plain.states
    schedule = list(j1.training_batches(RECIPE, SEED, WORLD))
    assert len(calls) == len(schedule) == RECIPE.updates
    for (*batch, mask), (rows, expected) in zip(calls, schedule):
        rows = torch.from_numpy(rows)
        for found, source in zip(batch, INPUTS[d0.PRETRAIN]):
            assert torch.equal(found, source[rows])
        np.testing.assert_array_equal(mask.context, expected.context)
        np.testing.assert_array_equal(mask.target, expected.target)


def test_differentiable_contribution_changes_the_fit_only(plain):
    """A context penalty moves every state, while scoring stays the fixed masked MSE."""
    def penalized(loss, model, values, missing, mask):
        latents = model.online(values, missing, mask.context)
        return loss + 0.1 * latents.square().mean()

    run = fit(batch_objective=penalized)
    result, checkpoint = run.result, run.result.checkpoint
    assert (result.status, result.updates, run.log) == (j1.COMPLETE, RECIPE.updates, plain.log)
    assert all(new != old for new, old in zip(run.states, plain.states))
    assert [score.epoch for score in result.scores] == [1, 2, 3]
    assert result.scores != plain.result.scores
    assert run.final == [run.states[-1], result.scores[-1]]
    assert a0.state_sha256(checkpoint.state) == run.states[checkpoint.epoch - 1]


@pytest.mark.parametrize("change, message", (
    (lambda loss: None, "got NoneType"), (lambda loss: loss.item(), "got float"),
    (lambda loss: loss.reshape(1), r"shape \(1,\)"),
    (lambda loss: loss.detach(), "requires_grad=False")))
def test_malformed_objective_is_rejected(change, message):
    """A non-tensor, nonscalar or detached return stops the fit before any score."""
    log = []
    with pytest.raises(ValueError, match=message):
        fit(log, batch_objective=lambda loss, *_: change(loss))
    assert log == []


@pytest.mark.parametrize("poison, finite", (
    (lambda loss: loss * np.nan, False), (lambda loss: loss + (0.0 * loss).sqrt(), True)))
def test_nonfinite_objective_or_gradient_is_incomplete(plain, poison, finite):
    """A nonfinite value, or a finite value with a nonfinite gradient, ends at its update."""
    objectives = []

    def poisoned(loss, *_):
        objectives.append(poison(loss) if len(objectives) == 5 else loss)
        return objectives[-1]

    run = fit(batch_objective=poisoned)
    result = run.result
    assert len(objectives) == 6 and bool(objectives[-1].isfinite()) == finite
    assert (result.status, result.updates) == (j1.INCOMPLETE_NONFINITE, 5)
    assert result.scores == plain.result.scores[:1] and result.checkpoint is None
    assert run.log == [SCORE] and run.final == []
