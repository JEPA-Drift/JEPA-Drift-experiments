"""Focused A0 checks; run `python -m pytest` from the repository root."""
import dataclasses

import numpy as np
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

SEED, WORLD = 20261225, 3
ARCHITECTURE = {"width": 16, "latent": 4, "depth": 1, "heads": 2, "predictor_width": 8}
RECIPE = j1.Recipe(n_pretrain=32, n_pre_dev=24, batch_size=8, epochs=3, n_dev_masks=2)
BATCHES = list(j1.training_batches(RECIPE, SEED, WORLD))
MASKS = j1.fixed_masks(RECIPE, SEED, WORLD)


def _rows(role, n):
    rows = d0.sample_rows(d0.make_world(SEED, WORLD), role, n)
    rows[::7, 5] = np.nan
    return rows


PRETRAIN_ROWS = _rows(d0.PRETRAIN, RECIPE.n_pretrain)
PRE_DEV_ROWS = _rows(d0.PRE_DEV, RECIPE.n_pre_dev)


def _fit(arm, pretrain=PRETRAIN_ROWS, pre_dev=PRE_DEV_ROWS, *, recipe=RECIPE, **changes):
    options = {"pretrain_role": d0.PRETRAIN, "pre_dev_role": d0.PRE_DEV, "seed": SEED,
               "world_id": WORLD, "architecture": ARCHITECTURE, **changes}
    return a0.fit_arm(arm, pretrain, pre_dev, recipe=recipe, **options)


def _model_and_inputs():
    model = a0.MaskedReconstruction(a0.initial_generator(SEED, WORLD), **ARCHITECTURE)
    arrays = m0.fit_normalizer(PRETRAIN_ROWS, d0.PRETRAIN).normalize(PRE_DEV_ROWS)
    return (model, *(torch.from_numpy(array) for array in arrays))


@pytest.fixture(scope="module")
def result():
    return _fit(a0.RECONSTRUCTION)


def test_arms_start_from_equal_weights():
    recipe = dataclasses.replace(RECIPE, epochs=1, learning_rate=0.0)
    arms = {arm: _fit(arm, recipe=recipe) for arm in a0.ARMS}
    states = {arm: arms[arm].fit.checkpoint.state for arm in a0.ARMS}
    jepa, reconstruction = states[a0.JEPA], states[a0.RECONSTRUCTION]
    head = {"value_head.weight", "value_head.bias"}
    trained = {name for name in jepa if not name.startswith("teacher.")}
    assert reconstruction.keys() - head == trained and head <= reconstruction.keys()
    assert all(torch.equal(jepa[name], reconstruction[name]) for name in trained)
    assert sum(reconstruction[name].numel() for name in head) == ARCHITECTURE["latent"] + 1
    for name, tensor in states[a0.FROZEN_RANDOM].items():
        assert torch.equal(tensor, jepa["online." + name])
    digests = [arms[arm].digests for arm in a0.ARMS]
    assert len({digest["initial_encoder"] for digest in digests}) == 1
    random = arms[a0.FROZEN_RANDOM]
    assert random.digests["checkpoint"] == random.digests["initial_encoder"]
    assert (random.fit.updates, random.fit.budget, random.selected_epoch) == (0, 0, 0)


def _logged_fit(monkeypatch, owner, arm, **changes):
    calls, forward = [], owner.forward

    def logged(model, values, missing, mask):
        calls.append((model.training, mask.target.tolist(), values.clone(), missing.clone()))
        return forward(model, values, missing, mask)

    with monkeypatch.context() as patch:
        patch.setattr(owner, "forward", logged)
        return _fit(arm, **changes), calls


def test_trained_arms_see_one_schedule_and_budget(monkeypatch):
    jepa, first = _logged_fit(monkeypatch, j0.MaskedJEPA, a0.JEPA)
    reconstruction, second = _logged_fit(monkeypatch, a0.MaskedReconstruction, a0.RECONSTRUCTION)
    assert jepa.fit.updates == reconstruction.fit.updates == RECIPE.updates
    assert jepa.fit.budget == reconstruction.fit.budget == RECIPE.updates
    assert len(first) == len(second) == 12 + 3 * 2 * 3
    for left, right in zip(first, second):
        assert left[:2] == right[:2]
        assert torch.equal(left[2], right[2]) and torch.equal(left[3], right[3])
    targets = [mask.target.tolist() for _, mask in BATCHES]
    assert [call[1] for call in second if call[0]] == targets


def test_predictions_exclude_hidden_inputs():
    model, values, missing = _model_and_inputs()
    mask, columns = MASKS[0], MASKS[0].target.tolist()
    prediction, target, observed = model(values, missing, mask)
    assert prediction.shape == target.shape == observed.shape == (24, RECIPE.mask.n_target)
    assert model.encode(values, missing).shape == (24, ARCHITECTURE["latent"])
    hidden_values, hidden_missing = values.clone(), missing.clone()
    hidden_values[:, columns] = 50.0
    hidden_missing[:, columns] = True
    changed, _, hidden = model(hidden_values, hidden_missing, mask)
    assert torch.equal(changed, prediction) and not hidden.any()
    hidden_values[:, mask.context.tolist()] += 1.0
    assert not torch.equal(model(hidden_values, hidden_missing, mask)[0], prediction)


def test_missing_targets_do_not_contribute():
    model, values, missing = _model_and_inputs()
    missing[::2, int(MASKS[0].target[0])] = True
    prediction, target, observed = model(values, missing, MASKS[0])
    loss = a0.reconstruction_loss(prediction, target, observed)
    torch.testing.assert_close(loss, (prediction - target)[observed].square().mean())
    for sentinel in (1e6, float("nan")):
        poisoned = target.masked_fill(~observed, sentinel).requires_grad_()
        poisoned_loss = a0.reconstruction_loss(prediction, poisoned, observed)
        assert torch.equal(poisoned_loss, loss)
        for gradient in torch.autograd.grad(poisoned_loss, (prediction, poisoned)):
            assert gradient.isfinite().all() and (gradient[~observed] == 0).all()
    gradient = torch.autograd.grad(loss, prediction)[0]
    assert not observed.all() and (gradient[~observed] == 0).all()
    assert (gradient[observed] != 0).all()
    with pytest.raises(a0.NoObservedTarget):
        a0.reconstruction_loss(prediction, target, torch.zeros_like(observed))


def test_all_missing_targets_end_the_fit():
    rows, mask = BATCHES[2]
    pretrain, pre_dev = PRETRAIN_ROWS.copy(), PRE_DEV_ROWS.copy()
    pretrain[np.ix_(rows, mask.target)] = np.nan
    pre_dev[:, MASKS[1].target] = np.nan
    for inputs, updates in (((pretrain, PRE_DEV_ROWS), 2), ((PRETRAIN_ROWS, pre_dev), 4)):
        fit = _fit(a0.RECONSTRUCTION, *inputs).fit
        assert fit.status == a0.INCOMPLETE_NO_OBSERVED_TARGET
        assert (fit.updates, fit.budget, fit.scores) == (updates, RECIPE.updates, ())
        assert fit.checkpoint is None


def test_shuffle_touches_pretrain_only_and_keeps_marginals(monkeypatch):
    seen, fit_jepa, original = [], a0.fit_jepa, PRETRAIN_ROWS.copy()

    def logged(pretrain, pre_dev, **options):
        seen.append((pretrain, pre_dev))
        return fit_jepa(pretrain, pre_dev, **options)

    monkeypatch.setattr(a0, "fit_jepa", logged)
    result = _fit(a0.SHUFFLED_JEPA)
    shuffled, pre_dev = seen[0]
    assert pre_dev is PRE_DEV_ROWS and result.fit.updates == RECIPE.updates
    np.testing.assert_array_equal(PRETRAIN_ROWS, original)
    np.testing.assert_array_equal(np.sort(shuffled, axis=0), np.sort(original, axis=0))
    sources = [(shuffled[:, None, c] == original[None, :, c]).argmax(axis=1) for c in (0, 1)]
    assert all(sorted(source) == list(range(RECIPE.n_pretrain)) for source in sources)
    assert not np.array_equal(*sources)
    again = a0.shuffle_columns(original, d0.PRETRAIN, SEED, WORLD)
    np.testing.assert_array_equal(again, shuffled)
    assert result.digests["pretrain"] == a0.array_sha256(original)
    assert result.digests["fitted_pretrain"] == a0.array_sha256(shuffled)
    with pytest.raises(ValueError, match="PRETRAIN"):
        a0.shuffle_columns(PRE_DEV_ROWS, d0.PRE_DEV, SEED, WORLD)


def test_tiny_fit_is_finite_and_restores(result, tmp_path):
    fit, checkpoint = result.fit, result.fit.checkpoint
    assert fit.status == j1.COMPLETE and fit.updates == fit.budget == 12
    assert len(fit.scores) == 3 and all(np.isfinite(score.mse) for score in fit.scores)
    best = min((s for s in fit.scores if s.viable), key=lambda score: score.mse)
    model = a0.restore_arm(result.arm, checkpoint)
    inputs = [torch.from_numpy(a) for a in checkpoint.normalizer.normalize(PRE_DEV_ROWS)]
    score = a0.score_reconstruction(model, *inputs, MASKS, epoch=best.epoch, batch_size=8)
    assert result.selected_epoch == best.epoch and score == best
    path = tmp_path / "checkpoint.pt"
    j1.save_checkpoint(checkpoint, path)
    loaded = j1.load_checkpoint(path)
    assert a0.state_sha256(loaded.state) == result.digests["checkpoint"]
    with pytest.raises(RuntimeError):
        j1.restore(loaded)


def test_every_arm_extracts_without_global_rng_use():
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()
    rows = _rows(d0.HEAD_TRAIN, 20)
    for arm in a0.ARMS:
        checkpoint = _fit(arm).fit.checkpoint
        model = a0.restore_arm(arm, checkpoint)
        embedding = j1.extract(model, checkpoint.normalizer, rows, batch_size=8)
        assert embedding.shape == (20, 4) and embedding.dtype == np.float32
        assert not any(p.requires_grad for p in model.parameters())
    assert torch.equal(torch_state, torch.get_rng_state())
    np.testing.assert_equal(np.random.get_state(), numpy_state)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA is not available")
def test_cuda_round_trip(monkeypatch):
    device = j1.resolve_device("cuda")
    result, calls = _logged_fit(
        monkeypatch, a0.MaskedReconstruction, a0.RECONSTRUCTION, device="cuda")
    fit, checkpoint = result.fit, result.fit.checkpoint
    assert {(call[0], call[2].device) for call in calls} == {(True, device), (False, device)}
    assert fit.status == j1.COMPLETE and fit.updates == fit.budget == RECIPE.updates
    assert len(fit.scores) == RECIPE.epochs and all(np.isfinite(s.mse) for s in fit.scores)
    assert all(tensor.device.type == "cpu" for tensor in checkpoint.state.values())
    model = a0.restore_arm(result.arm, checkpoint, device="cuda")
    assert j1.module_device(model) == device
    rows = _rows(d0.HEAD_TRAIN, 20)
    embedding = j1.extract(model, checkpoint.normalizer, rows, batch_size=8)
    assert isinstance(embedding, np.ndarray) and embedding.shape == (20, 4)
    assert np.isfinite(embedding).all()


def test_undeclared_or_shared_inputs_are_rejected():
    for arm in a0.ARMS:
        for changes in ({"pretrain_role": d0.HOLD}, {"pre_dev_role": d0.ALT},
                        {"pre_dev": PRETRAIN_ROWS[:24]}):
            with pytest.raises(ValueError):
                _fit(arm, **changes)
