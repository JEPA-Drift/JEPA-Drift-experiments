"""Focused L02 checks of the final-epoch exports; run `python -m pytest` from the root."""
from dataclasses import replace

import numpy as np
import pytest
import torch

from experiments import dec26_l4_l01 as l01
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1

SEED, WORLD = l01.PROTOCOL.seed, 3
ARCHITECTURE = {"width": 16, "latent": 4, "depth": 1, "heads": 2, "predictor_width": 8}
RECIPE = replace(l01.primary_recipe(), n_pretrain=32, n_pre_dev=24, batch_size=8, epochs=3,
                 n_dev_masks=2)
TRAINED = (a0.JEPA, a0.SHUFFLED_JEPA, a0.RECONSTRUCTION)


def _rows(role, n):
    rows = d0.sample_rows(d0.make_world(SEED, WORLD), role, n)
    rows[::7, 5] = np.nan
    return rows


PRETRAIN_ROWS = _rows(d0.PRETRAIN, RECIPE.n_pretrain)
PRE_DEV_ROWS = _rows(d0.PRE_DEV, RECIPE.n_pre_dev)


def _fit(arm, *, recipe=RECIPE, pre_dev=PRE_DEV_ROWS, **changes):
    options = {"pretrain_role": d0.PRETRAIN, "pre_dev_role": d0.PRE_DEV, "seed": SEED,
               "world_id": WORLD, "architecture": ARCHITECTURE, **changes}
    return a0.fit_arm(arm, PRETRAIN_ROWS[:recipe.n_pretrain], pre_dev[:recipe.n_pre_dev],
                      recipe=recipe, **options)


def _script_scores(monkeypatch, changes):
    """Overwrite score fields by epoch and log the state digest that each score saw."""
    seen = []
    for owner, name in ((j1, "score_checkpoint"), (a0, "score_reconstruction")):
        def scripted(model, *inputs, epoch, _score=getattr(owner, name), **options):
            seen.append((epoch, a0.state_sha256(model.state_dict())))
            return replace(_score(model, *inputs, epoch=epoch, **options), **changes(epoch))
        monkeypatch.setattr(owner, name, scripted)
    return seen


@pytest.mark.parametrize("arm", TRAINED)
@pytest.mark.parametrize("viable", [(1, 2, 3), (1,), ()])
def test_final_export_follows_the_last_epoch(arm, viable, monkeypatch):
    seen = _script_scores(monkeypatch, lambda epoch: {
        "mse": float(epoch), "target_variance": 1.0,
        "prediction_variance": float(epoch in viable)})
    selected, final = _fit(arm), _fit(arm, final=True)
    fit, states = final.fit, [digest for _, digest in seen]
    assert [epoch for epoch, _ in seen] == [1, 2, 3] * 2 and states[:3] == states[3:]
    assert len(set(states)) == 3 and selected.fit.scores == fit.scores
    assert selected.selected_epoch == (1 if viable else None)
    assert selected.digests["checkpoint"] == (states[0] if viable else None)
    assert fit.status == j1.COMPLETE and final.digests["checkpoint"] == states[-1]
    assert (fit.checkpoint.epoch, fit.checkpoint.update) == (RECIPE.epochs, RECIPE.updates)
    assert fit.updates == fit.budget == selected.fit.updates == RECIPE.updates


@pytest.mark.parametrize("arm", TRAINED)
def test_forty_epoch_export_restores(arm, tmp_path):
    assert (l01.primary_recipe().epochs, l01.primary_recipe().updates) == (40, 1280)
    recipe = replace(
        l01.primary_recipe(), n_pretrain=16, n_pre_dev=8, batch_size=8, n_dev_masks=1)
    result, path = _fit(arm, recipe=recipe, final=True), tmp_path / "final.pt"
    j1.save_checkpoint(result.fit.checkpoint, path)
    loaded = j1.load_checkpoint(path)
    assert (loaded.epoch, loaded.update) == (40, recipe.updates) == (40, 80)
    assert a0.state_sha256(loaded.state) == result.digests["checkpoint"]
    model, rows = a0.restore_arm(arm, loaded), PRE_DEV_ROWS[:recipe.n_pre_dev]
    inputs = [torch.from_numpy(array) for array in loaded.normalizer.normalize(rows)]
    scorer = a0.score_reconstruction if arm == a0.RECONSTRUCTION else j1.score_checkpoint
    masks = j1.fixed_masks(recipe, SEED, WORLD)
    score = scorer(model, *inputs, masks, epoch=40, batch_size=8)
    assert score == result.fit.scores[-1]
    assert np.isfinite(j1.extract(model, loaded.normalizer, rows)).all()


def test_trained_arms_share_schedule_budget_and_cohorts(monkeypatch):
    schedules, losses, backward = [], [], torch.Tensor.backward
    for owner in (j1, a0):
        def logged(*args, _batches=owner.training_batches):
            schedules.append([])
            for rows, mask in _batches(*args):
                schedules[-1].append((rows.tolist(), mask.context.tolist(), mask.target.tolist()))
                yield rows, mask
        monkeypatch.setattr(owner, "training_batches", logged)

    def logged_backward(loss, *args, **options):
        losses.append(loss.item())
        return backward(loss, *args, **options)

    monkeypatch.setattr(torch.Tensor, "backward", logged_backward)
    results = {(init_id, arm): _fit(arm, init_id=init_id, final=True)
               for init_id in l01.INIT_IDS for arm in TRAINED}
    assert len(schedules) == len(results) and len(schedules[0]) == RECIPE.updates
    assert all(schedule == schedules[0] for schedule in schedules)
    assert len(losses) == len(results) * RECIPE.updates and np.isfinite(losses).all()
    for (init_id, arm), result in results.items():
        log, digests = result.diagnostics, result.digests
        assert (result.init_id, result.world_id, result.final) == (init_id, WORLD, True)
        assert set(l01.PROTOCOL.logged_fields) <= log.keys()
        assert log["updates"] == log["budget_updates"] == RECIPE.updates
        assert log["epochs_scored"] == len(log["scores"]) == RECIPE.epochs
        assert log["loss_units"] == e0.CONTROLS[arm][1]
        assert digests["pretrain"] == a0.array_sha256(PRETRAIN_ROWS)
        assert digests["pre_dev"] == a0.array_sha256(PRE_DEV_ROWS)
        assert digests["fitted_pretrain"] == results[0, arm].digests["fitted_pretrain"]
        shuffled = digests["fitted_pretrain"] != digests["pretrain"]
        assert shuffled == (arm == a0.SHUFFLED_JEPA)


def test_init_id_keys_the_initial_weights_only():
    recipe, initial = replace(RECIPE, epochs=1, learning_rate=0.0), {}
    for init_id in l01.INIT_IDS:
        for arm in a0.ARMS:
            result = _fit(arm, recipe=recipe, init_id=init_id, final=True)
            prefix = "" if arm == a0.FROZEN_RANDOM else "online."
            state = {name[len(prefix):]: tensor for name, tensor
                     in result.fit.checkpoint.state.items() if name.startswith(prefix)}
            assert a0.state_sha256(state) == result.digests["initial_encoder"]
            initial.setdefault(init_id, set()).add(result.digests["initial_encoder"])
    assert all(len(digests) == 1 for digests in initial.values())
    assert initial[0] != initial[1]
    draw = int(d0._rng(SEED, j1._INIT_KEY, WORLD).integers(2 ** 63))
    historical = torch.Generator().manual_seed(draw).get_state()
    assert torch.equal(a0.initial_generator(SEED, WORLD).get_state(), historical)


@pytest.mark.parametrize("arm", TRAINED)
@pytest.mark.parametrize("factor, status", [
    (float("nan"), j1.INCOMPLETE_NONFINITE), (None, j1.INCOMPLETE_INTERRUPTED)])
def test_failed_last_update_exports_nothing(arm, factor, status, monkeypatch):
    calls = []
    for owner in (j0.MaskedJEPA, a0.MaskedReconstruction):
        def failing(model, *inputs, _forward=owner.forward):
            outputs = _forward(model, *inputs)
            calls.append(model.training)
            if sum(calls) < RECIPE.updates:
                return outputs
            if factor is None:
                raise KeyboardInterrupt
            return outputs[0] * factor, *outputs[1:]
        monkeypatch.setattr(owner, "forward", failing)
    result = _fit(arm, final=True)
    assert (result.fit.status, result.fit.updates) == (status, RECIPE.updates - 1)
    assert result.fit.budget == RECIPE.updates and len(result.fit.scores) == 2
    assert result.fit.checkpoint is None and result.digests["checkpoint"] is None
    with pytest.raises(ValueError, match="checkpoint"):
        a0.restore_arm(arm, result.fit.checkpoint)


@pytest.mark.parametrize("arm", TRAINED)
def test_nonfinite_last_score_exports_nothing(arm, monkeypatch):
    _script_scores(
        monkeypatch, lambda epoch: {"mse": float("nan")} if epoch == RECIPE.epochs else {})
    fit = _fit(arm, final=True).fit
    assert (fit.status, fit.updates) == (j1.INCOMPLETE_NONFINITE, RECIPE.updates)
    assert fit.checkpoint is None


def test_frozen_random_is_unchanged_by_final():
    plain, final = _fit(a0.FROZEN_RANDOM), _fit(a0.FROZEN_RANDOM, final=True)
    assert plain.digests == final.digests
    assert final.digests["checkpoint"] == final.digests["initial_encoder"]
    for result in (plain, final):
        fit = result.fit
        assert (fit.status, fit.updates, fit.budget, fit.scores) == (j1.COMPLETE, 0, 0, ())
        assert result.selected_epoch == 0


def test_invalid_final_requests_are_rejected():
    for arm in TRAINED:
        for changes in ({"on_final": print}, {"pretrain_role": d0.HOLD},
                        {"pre_dev_role": d0.PRETRAIN}, {"pre_dev": PRETRAIN_ROWS},
                        {"init_id": -1}, {"init_id": True}):
            with pytest.raises(ValueError):
                _fit(arm, final=True, **changes)
