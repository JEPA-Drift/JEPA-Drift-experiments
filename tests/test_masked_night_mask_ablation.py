"""Focused A1 checks; run `python -m pytest` from the repository root."""
import dataclasses

import numpy as np
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

SEED, WORLD = e0.SEED, e0.SMOKE.world_id
RECIPES = a1.matched_recipes(e0.SMOKE.recipe)
WHOLE, RANDOM = RECIPES[m0.WHOLE_GROUPS], RECIPES[m0.RANDOM_COLUMNS]


def _targets(masks):
    return [mask.target.tolist() for mask in masks]


@pytest.fixture(scope="module")
def ablation():
    roles = []

    def logged(world, role, n, **options):
        roles.append((world.world_id, role, n))
        return d0.sample_rows(world, role, n, **options)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(a1, "sample_rows", logged)
        table, fits = a1.run_ablation(d0.LINEAR_SHARED, e0.SMOKE, device="cpu")
    return table.set_index(["mode", "arm"]), fits, roles


def test_recipes_differ_only_in_mask_mode():
    whole, random = a1.matched_recipes(e0.PRIMARY.recipe).values()
    assert whole == e0.PRIMARY.recipe and whole.updates == random.updates == 1280
    assert random.mask.mode == m0.RANDOM_COLUMNS
    assert dataclasses.replace(random, mask=whole.mask) == whole
    assert dataclasses.replace(random.mask, mode=m0.WHOLE_GROUPS) == whole.mask


def test_every_mask_pair_has_matched_geometry():
    batches = [list(j1.training_batches(recipe, SEED, WORLD)) for recipe in (WHOLE, RANDOM)]
    assert len(batches[0]) == len(batches[1]) == WHOLE.updates
    for (rows, whole), (same_rows, random) in zip(*batches):
        np.testing.assert_array_equal(rows, same_rows)
        for mask in (whole, random):
            assert (mask.context.size, mask.target.size) == (44, 20)
            assert sorted([*mask.context, *mask.target]) == list(range(d0.OBS_DIM))
            assert np.isin(mask.target, d0.PRIVATE_COLUMNS).sum() == 4
        counts = [[np.isin(group, mask.target).sum() for group in d0.GROUPS]
                  for mask in (whole, random)]
        assert sorted(counts[0]) == [0, 0, 0, 0, 8, 8]
        assert sum(counts[1]) == 16 and not np.isin(counts[1], (0, 8)).all()


def test_mask_streams_are_local_and_independent():
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()
    alone = [[mask for _, mask in j1.training_batches(recipe, SEED, WORLD)]
             for recipe in (WHOLE, RANDOM)]
    interleaved = []
    for pair in zip(*(j1.training_batches(recipe, SEED, WORLD) for recipe in (WHOLE, RANDOM))):
        a1.ridge_groups(RANDOM.mask, SEED, WORLD)
        interleaved.append([mask for _, mask in pair])
    for recipe, masks, mixed in zip((WHOLE, RANDOM), alone, zip(*interleaved)):
        assert _targets(masks) == _targets(mixed)
        held_out = j1.fixed_masks(recipe, SEED, WORLD)
        assert _targets(held_out) != _targets(masks[:len(held_out)])
    assert torch.equal(torch_state, torch.get_rng_state())
    np.testing.assert_equal(np.random.get_state(), numpy_state)


def test_ridge_blocks_use_the_same_columns_and_sizes():
    assert a1.ridge_groups(WHOLE.mask, SEED, WORLD) == d0.GROUPS
    blocks = a1.ridge_groups(RANDOM.mask, SEED, WORLD)
    assert [len(block) for block in blocks] == [len(group) for group in d0.GROUPS]
    assert sorted(sum(blocks, ())) == list(range(d0.SHARED_DIM))
    assert not set(blocks) & set(d0.GROUPS)
    assert blocks == a1.ridge_groups(RANDOM.mask, SEED, WORLD)
    assert blocks != a1.ridge_groups(RANDOM.mask, SEED, WORLD + 1)


def test_worlds_are_labelled():
    assert a1.world_scope(e0.PRIMARY.world_id) == a1.E0_SOURCE_WORLD
    assert a1.world_scope(WORLD) == a1.SMOKE_WORLD
    assert a1.world_scope(1) == a1.FRESH_WORLD


def test_smoke_comparison_is_matched_end_to_end(ablation):
    table, fits, roles = ablation
    assert roles == [(WORLD, d0.PRETRAIN, 64), (WORLD, d0.PRE_DEV, 32)]
    assert list(table.index) == list(fits) == [(m, a) for m in a1.MODES for a in a1.ARMS]
    assert set(table["fit_status"]) == {j1.COMPLETE} and set(table["scope"]) == {a1.SMOKE_WORLD}
    for arm in a1.ARMS:
        whole, random = (table.loc[(mode, arm)] for mode in a1.MODES)
        for name in ("updates", "budget_updates", "n_target", "n_context", "pretrain_sha256"):
            assert whole[name] == random[name]
        assert whole["updates"] == whole["budget_updates"] == (0 if arm == a1.MASKED_RIDGE else 8)
        assert whole["state_sha256"] != random["state_sha256"]
    learned = table["initial_encoder_sha256"].dropna()
    assert len(learned) == 4 and learned.nunique() == 1


def test_whole_group_arms_reproduce_e0(ablation):
    table, _, _ = ablation
    world = d0.make_world(SEED, WORLD)
    rows = {role: d0.sample_rows(world, role, n)
            for role, n in ((d0.PRETRAIN, 64), (d0.PRE_DEV, 32))}
    jepa = e0._learned(a1.JEPA, rows, e0.SMOKE, torch.device("cpu"))[1]
    ridge = e0._linear(a1.MASKED_RIDGE, rows[d0.PRETRAIN])[0]
    for arm, fields in ((a1.JEPA, jepa), (a1.MASKED_RIDGE, ridge)):
        assert table.loc[(m0.WHOLE_GROUPS, arm), "state_sha256"] == fields["state_sha256"]


def test_bad_cells_and_interrupts_raise(monkeypatch):
    with pytest.raises(ValueError, match="unknown cell"):
        a1.run_ablation("OTHER", e0.SMOKE, device="cpu")
    fields = {"fit_status": j1.INCOMPLETE_INTERRUPTED}
    monkeypatch.setattr(e0, "_learned", lambda *args: (None, fields, None))
    with pytest.raises(KeyboardInterrupt):
        a1.run_ablation(d0.LINEAR_SHARED, e0.SMOKE, device="cpu")
