"""Focused ML01 pairing checks on small synthetic fits; run `python -m pytest`."""
import dataclasses

import numpy as np
import pytest
import torch

from experiments import dec29_l4_ml01 as ml01
from experiments import masked_night_data as d0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_train as j1
from experiments.masked_night_jepa import MaskedJEPA

SEED, WORLD = 20261225, 3
ARCHITECTURE = {"width": 16, "latent": 8, "depth": 1, "heads": 2, "predictor_width": 8}
RECIPE = j1.Recipe(n_pretrain=32, n_pre_dev=24, batch_size=8, epochs=2, n_dev_masks=2)
SOURCE = d0.make_world(SEED, WORLD)
PRETRAIN = d0.sample_rows(SOURCE, d0.PRETRAIN, RECIPE.n_pretrain, replicate=1)
PRE_DEV = d0.sample_rows(SOURCE, d0.PRE_DEV, RECIPE.n_pre_dev, replicate=1)
OPTIONS = {"pretrain_role": d0.PRETRAIN, "pre_dev_role": d0.PRE_DEV, "seed": SEED,
           "world_id": WORLD, "recipe": RECIPE, "architecture": ARCHITECTURE}


def _fit(arm, pretrain=PRETRAIN, pre_dev=PRE_DEV, **changes):
    return ml01.fit_matched(arm, pretrain, pre_dev, **{**OPTIONS, **changes})


@pytest.fixture
def batch():
    """One model with a normalized batch and its common mask."""
    model = MaskedJEPA(torch.Generator().manual_seed(0), **ARCHITECTURE)
    normalizer = j1.fit_normalizer(PRETRAIN, d0.PRETRAIN)
    values, missing = j1._inputs(normalizer, PRETRAIN[:8], "cpu")
    return model, values, missing, j1.fixed_masks(RECIPE, SEED, WORLD)[0]


def test_derangements_are_permutations_without_self_pairs():
    rng = np.random.default_rng(0)
    for n in (2, 3, 8, 256):
        for _ in range(50):
            order = ml01.derangement(n, rng)
            assert sorted(order) == list(range(n)) and (order != np.arange(n)).all()
    assert {tuple(ml01.derangement(3, rng)) for _ in range(50)} == {(1, 2, 0), (2, 0, 1)}
    for n in (0, 1):
        with pytest.raises(ValueError):
            ml01.derangement(n, rng)


def test_pairing_moves_complete_target_rows_and_keeps_the_multiset(batch):
    model, values, missing, mask = batch
    target = model(values, missing, mask)[1]
    order = ml01.derangement(len(target), np.random.default_rng(1))
    moved = ml01.pair_targets(target, order)
    assert moved.shape == target.shape == (8, RECIPE.mask.n_target, 8)
    for row, source in enumerate(order):
        assert torch.equal(moved[row], target[source])
        assert not torch.equal(moved[row], target[row])
    rows, again = (sorted(row.numpy().tobytes() for row in part) for part in (target, moved))
    assert rows == again
    for bad in (order[:-1], np.zeros(8, dtype=int), order + 1):
        with pytest.raises(ValueError, match="permutation"):
            ml01.pair_targets(target, bad)


def test_deranged_loss_keeps_predictions_and_stops_teacher_gradients(batch):
    model, *inputs = batch
    kept, state = [part.clone() for part in inputs[:2]], a0._cpu_state(model)
    prediction, target = model(*inputs)
    order = ml01.derangement(8, j1._stream(ml01._PAIRING_KEY, SEED, WORLD))
    intact = (prediction - target).square().mean()
    deranged = (prediction - target[torch.from_numpy(order)]).square().mean()
    found = {arm: ml01.PairedObjective(arm, SEED, WORLD)(intact, model, *inputs)
             for arm in ml01.PAIRED}
    torch.testing.assert_close(found[ml01.JEPA], intact)
    torch.testing.assert_close(found[ml01.ROW_DERANGED_JEPA], deranged)
    assert found[ml01.ROW_DERANGED_JEPA] != found[ml01.JEPA]
    found[ml01.ROW_DERANGED_JEPA].backward()
    assert all(p.grad is None and not p.requires_grad for p in model.teacher.parameters())
    assert all(p.grad is not None for p in model.parameters() if p.requires_grad)
    assert all(torch.equal(old, new) for old, new in zip(kept, inputs))
    assert a0.state_sha256(model.state_dict()) == a0.state_sha256(state)


def test_intact_arm_reproduces_the_a0_jepa_fit():
    found = _fit(ml01.JEPA)
    expected = a0.fit_arm(a0.JEPA, PRETRAIN, PRE_DEV, final=True, **OPTIONS)
    assert found.fit.status == expected.fit.status == j1.COMPLETE
    assert found.fit.scores == expected.fit.scores
    assert found.fit.checkpoint.epoch == expected.fit.checkpoint.epoch == RECIPE.epochs
    assert {name: found.digests[name] for name in expected.digests} == expected.digests
    model = a0.restore_arm(a0.JEPA, found.fit.checkpoint)
    assert j1.extract(model, found.fit.checkpoint.normalizer, PRE_DEV).shape == (24, 8)


def test_arms_share_everything_but_the_pairing(monkeypatch):
    calls = []

    def logged(forward):
        def call(model, values, missing, mask):
            if model.training:
                calls.append((values.numpy().tobytes(), missing.numpy().tobytes(),
                              mask.context.tobytes(), mask.target.tobytes()))
            return forward(model, values, missing, mask)
        return call

    for owner in (MaskedJEPA, a0.MaskedReconstruction):
        monkeypatch.setattr(owner, "forward", logged(owner.forward))
    fits, seen = {}, {}
    for arm in ml01.ARMS:
        del calls[:]
        fits[arm] = _fit(arm)
        seen[arm] = list(calls)
    assert seen[ml01.JEPA] == seen[ml01.ROW_DERANGED_JEPA]
    assert seen[ml01.JEPA][::2] == seen[ml01.JEPA][1::2] == seen[ml01.RECONSTRUCTION]
    mean = fits[ml01.JEPA].fit.checkpoint.normalizer.mean
    for arm, found in fits.items():
        updates = 0 if arm == ml01.FROZEN_RANDOM else RECIPE.updates
        assert (found.fit.status, found.fit.updates) == (j1.COMPLETE, updates)
        assert found.operations["online_forwards"] == len(seen[arm])
        assert np.array_equal(found.fit.checkpoint.normalizer.mean, mean)
    assert len({found.digests["initial_encoder"] for found in fits.values()}) == 1
    assert len({found.digests["checkpoint"] for found in fits.values()}) == 4


def test_pairings_replay_and_ignore_the_initialization():
    first, again, other = (
        _fit(ml01.ROW_DERANGED_JEPA, init_id=init_id) for init_id in (0, 0, 1))
    assert first.digests == again.digests
    assert first.digests["pairing"] == other.digests["pairing"]
    assert first.digests["initial_encoder"] != other.digests["initial_encoder"]
    assert first.digests["pairing"] != _fit(ml01.JEPA).digests["pairing"]


def test_an_interrupted_fit_has_no_checkpoint_or_operations(monkeypatch):
    pair, calls = ml01.pair_targets, []

    def failing(target, order):
        calls.append(order)
        if len(calls) == 3:
            raise KeyboardInterrupt
        return pair(target, order)

    monkeypatch.setattr(ml01, "pair_targets", failing)
    found = _fit(ml01.ROW_DERANGED_JEPA)
    assert (found.fit.status, found.fit.updates) == (j1.INCOMPLETE_INTERRUPTED, 2)
    assert found.fit.checkpoint is None and found.operations is None


def test_invalid_designs_are_refused():
    repeated = np.concatenate([PRETRAIN[:-1], PRETRAIN[:1]])
    leaked = np.concatenate([PRE_DEV[:-1], PRETRAIN[:1]])
    single = dataclasses.replace(RECIPE, batch_size=1)
    for changes in ({"pretrain": repeated}, {"pre_dev": leaked}, {"recipe": single},
                    {"pretrain_role": d0.HOLD}):
        with pytest.raises(ValueError):
            _fit(ml01.ROW_DERANGED_JEPA, **changes)
    with pytest.raises(ValueError, match="unknown arm"):
        _fit(a0.SHUFFLED_JEPA)


def test_teacher_overlap_counts_the_visible_columns():
    assert ml01.teacher_overlap(j1.Recipe().mask) == {
        "teacher": 64, "visible": 44, "target": 20}
