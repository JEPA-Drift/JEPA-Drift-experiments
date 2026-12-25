"""Focused J1 fit checks; run `python -m pytest` from the repository root."""
import dataclasses

import numpy as np
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

SEED, WORLD = 20261225, 3
ARCHITECTURE = {"width": 16, "latent": 4, "depth": 1, "heads": 2, "predictor_width": 8}
RECIPE = j1.Recipe(n_pretrain=32, n_pre_dev=24, batch_size=8, epochs=3, n_dev_masks=2)
MASKS = j1.fixed_masks(RECIPE, SEED, WORLD)


def _rows(role, n):
    rows = d0.sample_rows(d0.make_world(SEED, WORLD), role, n)
    rows[::7, 5] = np.nan
    return rows


PRETRAIN_ROWS = _rows(d0.PRETRAIN, RECIPE.n_pretrain)
PRE_DEV_ROWS = _rows(d0.PRE_DEV, RECIPE.n_pre_dev)


def _fit(pretrain=PRETRAIN_ROWS, pre_dev=PRE_DEV_ROWS, *, epochs=RECIPE.epochs, **changes):
    options = {"pretrain_role": d0.PRETRAIN, "pre_dev_role": d0.PRE_DEV, "seed": SEED,
               "world_id": WORLD, "architecture": ARCHITECTURE, **changes}
    return j1.fit_jepa(
        pretrain, pre_dev, recipe=dataclasses.replace(RECIPE, epochs=epochs), **options)


def _same(first, second):
    return first.keys() == second.keys() and all(
        torch.equal(first[name], second[name]) for name in first)


def _targets(masks):
    return [mask.target.tolist() for mask in masks]


@pytest.fixture(scope="module")
def result():
    return _fit()


def test_default_recipe_and_bounds():
    recipe = j1.Recipe()
    assert recipe.updates == 1280 and recipe.mask == m0.MaskConfig(m0.WHOLE_GROUPS, 16, 4)
    for changes in ({"epochs": 41}, {"epochs": 0}, {"batch_size": 7}, {"n_dev_masks": 0}):
        with pytest.raises(ValueError):
            j1.Recipe(**changes)


def test_fit_spends_the_budget_and_replays(result):
    before = torch.get_rng_state()
    again, other = _fit(), _fit(seed=SEED + 1)
    assert torch.equal(before, torch.get_rng_state())
    assert result.status == j1.COMPLETE and result.updates == result.budget == 12
    assert [score.epoch for score in result.scores] == [1, 2, 3] and result.wall_seconds > 0
    best = min((s for s in result.scores if s.viable), key=lambda score: score.mse)
    assert (result.checkpoint.epoch, result.checkpoint.update) == (best.epoch, 4 * best.epoch)
    assert again.scores == result.scores
    assert _same(again.checkpoint.state, result.checkpoint.state)
    assert not _same(other.checkpoint.state, result.checkpoint.state)


def test_restored_checkpoint_reproduces_its_score(result):
    checkpoint = result.checkpoint
    model = j1.restore(checkpoint)
    inputs = [torch.from_numpy(a) for a in checkpoint.normalizer.normalize(PRE_DEV_ROWS)]
    score = j1.score_checkpoint(
        model, *inputs, MASKS, epoch=checkpoint.epoch, batch_size=RECIPE.batch_size)
    assert score == result.scores[checkpoint.epoch - 1]
    targets = [model(*inputs, mask)[1] for mask in MASKS]
    constant = np.mean([(t - t.mean(dim=0)).square().mean().item() for t in targets])
    assert score.skill == pytest.approx(1.0 - score.mse / constant, abs=1e-3)


def test_normalization_uses_pretrain_only():
    first = _fit(epochs=1)
    second = _fit(pre_dev=3.0 * PRE_DEV_ROWS + 5.0, epochs=1)
    expected = m0.fit_normalizer(PRETRAIN_ROWS, d0.PRETRAIN)
    for checkpoint in (first.checkpoint, second.checkpoint):
        np.testing.assert_array_equal(checkpoint.normalizer.mean, expected.mean)
        np.testing.assert_array_equal(checkpoint.normalizer.scale, expected.scale)
    assert _same(first.checkpoint.state, second.checkpoint.state)
    assert first.scores != second.scores


def test_schedules_replay_and_are_isolated():
    batches = list(j1.training_batches(RECIPE, SEED, WORLD))
    assert len(batches) == RECIPE.updates
    for start in range(0, RECIPE.updates, 4):
        rows = np.concatenate([rows for rows, _ in batches[start:start + 4]])
        assert sorted(rows) == list(range(RECIPE.n_pretrain))
    shorter = dataclasses.replace(RECIPE, epochs=1, n_dev_masks=5)
    prefix = list(j1.training_batches(shorter, SEED, WORLD))
    assert all(np.array_equal(a[0], b[0]) for a, b in zip(prefix, batches))
    assert _targets(mask for _, mask in prefix) == _targets(m for _, m in batches[:4])
    assert _targets(j1.fixed_masks(shorter, SEED, WORLD)[:2]) == _targets(MASKS)
    assert _targets(MASKS) != _targets(mask for _, mask in batches[:2])


def test_each_step_is_followed_by_one_exact_ema(monkeypatch):
    events, optimizers, ema_step = [], [], j1.MaskedJEPA.ema_step

    class Logged(torch.optim.AdamW):
        def step(self, closure=None):
            events.append("step")
            optimizers.append(self)
            return super().step(closure)

    def logged_ema(model, momentum):
        teacher = [p.clone() for p in model.teacher.parameters()]
        ema_step(model, momentum)
        events.append("ema")
        online = [p.detach() for p in model.online.parameters()]
        for old, new, source in zip(teacher, model.teacher.parameters(), online):
            torch.testing.assert_close(new, momentum * old + (1.0 - momentum) * source)
        optimized = {id(p) for p in optimizers[-1].param_groups[0]["params"]}
        assert optimized == {id(p) for p in model.parameters() if p.requires_grad}
        assert optimized.isdisjoint(map(id, model.teacher.parameters()))

    monkeypatch.setattr(torch.optim, "AdamW", Logged)
    monkeypatch.setattr(j1.MaskedJEPA, "ema_step", logged_ema)
    assert _fit().updates == 12 and events == ["step", "ema"] * 12
    defaults = optimizers[-1].defaults
    assert (defaults["lr"], defaults["weight_decay"]) == (1e-3, 0.01)


def test_collapsed_candidate_is_not_selected(monkeypatch):
    score_checkpoint, seen = j1.score_checkpoint, []
    scripted = [{"mse": 0.5}, {"mse": 0.1, "prediction_variance": 0.0}, {"mse": 0.6}]

    def scripted_score(model, values, missing, masks, **options):
        seen.append(_targets(masks))
        score = score_checkpoint(model, values, missing, masks, **options)
        return dataclasses.replace(score, **scripted[options["epoch"] - 1])

    expected = _fit(epochs=1).checkpoint
    monkeypatch.setattr(j1, "score_checkpoint", scripted_score)
    result = _fit()
    assert seen == [_targets(MASKS)] * 3
    assert [score.viable for score in result.scores] == [True, False, True]
    assert result.updates == 12 and result.checkpoint.epoch == 1
    assert _same(result.checkpoint.state, expected.state)


def test_scores_ignore_column_identity_and_flag_collapse(result):
    model = j1.restore(result.checkpoint)
    arrays = result.checkpoint.normalizer.normalize(PRE_DEV_ROWS)
    inputs = [torch.from_numpy(array) for array in arrays]
    repeated = [array[:1].repeat(len(array), 1) for array in inputs]
    assert model(*repeated, MASKS[0])[1][0].std(dim=0).min() > 1e-2
    score = j1.score_checkpoint(model, *repeated, MASKS, epoch=1, batch_size=8)
    assert np.isfinite(score.mse) and score.target_variance < 1e-10 and score.rank == 0
    assert score.degenerate_constant and score.skill is None and not score.viable
    torch.nn.init.zeros_(model.predictor.output.weight)
    score = j1.score_checkpoint(model, *inputs, MASKS, epoch=1, batch_size=8)
    assert score.prediction_variance < 1e-10 and score.target_variance > j1.VARIANCE_FLOOR
    assert score.skill <= 0.0 and not score.degenerate_constant and not score.viable


def test_missing_viable_checkpoint_is_reported(monkeypatch):
    monkeypatch.setattr(j1, "VARIANCE_FLOOR", float("inf"))
    result = _fit(epochs=1)
    assert (result.status, result.updates) == (j1.NO_VIABLE_CHECKPOINT, 4)
    assert result.checkpoint is None and result.scores[0].degenerate_constant
    with pytest.raises(ValueError, match="checkpoint"):
        j1.restore(result.checkpoint)


@pytest.mark.parametrize("failure, status", [
    (float("nan"), j1.INCOMPLETE_NONFINITE), (None, j1.INCOMPLETE_INTERRUPTED)])
def test_failed_fits_are_incomplete(monkeypatch, failure, status):
    forward, calls = j1.MaskedJEPA.forward, []

    def failing(model, values, missing, mask):
        prediction, target = forward(model, values, missing, mask)
        calls.append(model.training)
        if sum(calls) == 6:
            if failure is None:
                raise KeyboardInterrupt
            prediction = prediction * failure
        return prediction, target

    monkeypatch.setattr(j1.MaskedJEPA, "forward", failing)
    result = _fit()
    assert (result.status, result.updates, result.budget) == (status, 5, 12)
    assert len(result.scores) == 1 and result.checkpoint is None


@pytest.mark.parametrize("method, poison", [
    ("forward", lambda pair: (pair[0] * np.nan, pair[1])),
    ("encode", lambda latents: latents * np.nan)])
def test_nonfinite_evaluation_is_incomplete(monkeypatch, method, poison):
    score_checkpoint, original = j1.score_checkpoint, getattr(j1.MaskedJEPA, method)

    def poisoned_score(*inputs, epoch, **options):
        with monkeypatch.context() as patch:
            if epoch == 2:
                patch.setattr(j1.MaskedJEPA, method, lambda *args: poison(original(*args)))
            return score_checkpoint(*inputs, epoch=epoch, **options)

    monkeypatch.setattr(j1, "score_checkpoint", poisoned_score)
    result = _fit()
    assert (result.status, result.updates) == (j1.INCOMPLETE_NONFINITE, 8)
    assert [score.viable for score in result.scores] == [True, False]
    assert result.checkpoint is None


def test_finite_check_covers_every_tensor():
    good = torch.ones(3)
    assert j1._finite([good, good])
    for bad in (np.nan, np.inf):
        assert not j1._finite([good, torch.tensor([1.0, bad]), good])


def test_extraction_is_frozen_finite_and_survives_saving(result, tmp_path):
    checkpoint, path = result.checkpoint, tmp_path / "checkpoint.pt"
    model, rows = j1.restore(checkpoint), _rows(d0.HEAD_TRAIN, 20)
    embedding = j1.extract(model, checkpoint.normalizer, rows, batch_size=8)
    assert embedding.shape == (20, 4) and embedding.dtype == np.float32
    assert np.isfinite(embedding).all() and embedding.std(axis=0).min() > 0
    assert not model.training and not any(p.requires_grad for p in model.parameters())
    assert _same(model.state_dict(), checkpoint.state)
    j1.save_checkpoint(checkpoint, path)
    loaded = j1.load_checkpoint(path)
    again = j1.extract(j1.restore(loaded), loaded.normalizer, rows, batch_size=8)
    np.testing.assert_array_equal(embedding, again)
    assert (loaded.epoch, loaded.update) == (checkpoint.epoch, checkpoint.update)
    with pytest.raises(FileExistsError):
        j1.save_checkpoint(checkpoint, path)


def test_undeclared_or_shared_inputs_are_rejected():
    for changes in ({"pretrain_role": d0.HOLD}, {"pre_dev_role": d0.HOLD},
                    {"pre_dev": PRETRAIN_ROWS[:24]}, {"pre_dev": PRE_DEV_ROWS[:8]}):
        with pytest.raises(ValueError):
            _fit(**changes)


def test_extract_accepts_a_cpu_feature_encoder(result):
    encoder = j0.FeatureEncoder(
        torch.Generator().manual_seed(0), width=16, latent=4, depth=1, heads=2)
    embedding = j1.extract(encoder, result.checkpoint.normalizer, PRE_DEV_ROWS, batch_size=8)
    assert embedding.shape == (24, 4) and embedding.dtype == np.float32


def test_cuda_requests_never_fall_back(monkeypatch, result):
    assert j1.resolve_device() == j1.module_device(j1.restore(result.checkpoint))
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    for request in (lambda: _fit(device="cuda"),
                    lambda: j1.restore(result.checkpoint, device="cuda:0")):
        with pytest.raises(RuntimeError, match="CUDA"):
            request()
    with pytest.raises(ValueError, match="cpu or cuda"):
        j1.resolve_device("meta")


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs a CUDA device")
def test_cuda_round_trip(monkeypatch, tmp_path):
    forward, seen = j1.MaskedJEPA.forward, set()

    def logged(model, values, missing, mask):
        prediction, target = forward(model, values, missing, mask)
        tensors = values, missing, prediction, target
        seen.update((model.training, tensor.device.type) for tensor in tensors)
        return prediction, target

    monkeypatch.setattr(j1.MaskedJEPA, "forward", logged)
    result = _fit(device="cuda")
    checkpoint, path = result.checkpoint, tmp_path / "checkpoint.pt"
    assert result.status == j1.COMPLETE and result.updates == result.budget == 12
    assert len(result.scores) == 3 and seen == {(True, "cuda"), (False, "cuda")}
    assert all(t.device.type == "cpu" and not t.requires_grad for t in checkpoint.state.values())
    j1.save_checkpoint(checkpoint, path)
    loaded = j1.load_checkpoint(path)
    assert _same(loaded.state, checkpoint.state)
    for device in ("cuda", "cpu"):
        model = j1.restore(loaded, device=device)
        assert j1.module_device(model) == j1.resolve_device(device)
        embedding = j1.extract(model, loaded.normalizer, _rows(d0.HEAD_TRAIN, 20), batch_size=8)
        assert embedding.shape == (20, 4) and embedding.dtype == np.float32
        assert np.isfinite(embedding).all() and embedding.std(axis=0).min() > 0
