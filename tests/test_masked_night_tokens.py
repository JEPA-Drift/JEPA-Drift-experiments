"""Focused M0 tokenization and mask checks; run `python -m pytest` from the repository root."""
import dataclasses

import numpy as np
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_tokens as m0

SEED, WIDTH = 20261225, 16
WHOLE = m0.MaskConfig(m0.WHOLE_GROUPS, 16, 4)
RANDOM = dataclasses.replace(WHOLE, mode=m0.RANDOM_COLUMNS)
both_modes = pytest.mark.parametrize("config", [WHOLE, RANDOM], ids=["whole", "random"])


@pytest.fixture(scope="module")
def rows():
    x = d0.sample_rows(d0.make_world(SEED, 0), d0.PRETRAIN, 200)
    x[np.random.default_rng(1).random(x.shape) < 0.1] = np.nan
    x.setflags(write=False)
    return x


@pytest.fixture(scope="module")
def normalizer(rows):
    return m0.fit_normalizer(rows, d0.PRETRAIN)


@pytest.fixture
def tokenizer():
    return m0.ColumnTokenizer(WIDTH, torch.Generator().manual_seed(SEED))


def _inputs(normalizer, x):
    return [torch.from_numpy(array) for array in normalizer.normalize(x)]


def _mask(config):
    return m0.sample_mask(config, np.random.default_rng(SEED))


def test_normalizer_uses_observed_entries_only(rows, normalizer):
    values, missing = normalizer.normalize(rows)
    assert values.dtype == np.float32 and values.shape == missing.shape == rows.shape
    assert np.array_equal(missing, np.isnan(rows)) and missing.any()
    assert not values[missing].any() and np.isfinite(values).all()
    for column in (0, 50):
        seen = ~missing[:, column]
        observed = rows[seen, column]
        assert normalizer.mean[column] == pytest.approx(observed.mean())
        assert normalizer.scale[column] == pytest.approx(observed.std())
        expected = (observed - observed.mean()) / observed.std()
        np.testing.assert_allclose(values[seen, column], expected, atol=1e-5)


def test_normalizer_is_frozen_and_outside_the_optimizer(normalizer, tokenizer):
    with pytest.raises(dataclasses.FrozenInstanceError):
        normalizer.mean = np.zeros(d0.OBS_DIM)
    with pytest.raises(ValueError):
        normalizer.scale[0] = 2.0
    names = {name for name, _ in tokenizer.named_parameters()}
    assert names == {"observation.weight", "observation.bias", "identity.weight"}


@pytest.mark.parametrize("role", [r for r in d0.ROLES if r != d0.PRETRAIN] + ["pretrain", None])
def test_fit_rejects_every_other_role(rows, role):
    with pytest.raises(ValueError, match="PRETRAIN only"):
        m0.fit_normalizer(rows, role)


def test_constant_and_single_value_columns_have_unit_scale(rows):
    x = rows.copy()
    x[:, 3], x[:, 4], x[1:, 5], x[0, 5] = 0.1, 0.0, np.nan, 2.0
    normalizer = m0.fit_normalizer(x, d0.PRETRAIN)
    assert (normalizer.scale[3:6] == m0.CONSTANT_SCALE).all()
    np.testing.assert_allclose(normalizer.mean[3:6], [0.1, 0.0, 2.0])
    shifted = np.tile(normalizer.mean + 1.5, (2, 1))
    np.testing.assert_allclose(normalizer.normalize(shifted)[0][:, 3:6], 1.5, rtol=1e-6)


def test_unobserved_and_empty_fits_fail_but_missing_inputs_normalize(rows, normalizer):
    x = rows.copy()
    x[:, 9] = np.nan
    with pytest.raises(ValueError, match=r"columns \[9\]"):
        m0.fit_normalizer(x, d0.PRETRAIN)
    with pytest.raises(ValueError, match="no observed"):
        m0.fit_normalizer(x[:0], d0.PRETRAIN)
    values, missing = normalizer.normalize(np.full((2, d0.OBS_DIM), np.nan))
    assert missing.all() and not values.any()


@pytest.mark.parametrize("bad", [np.inf, -np.inf])
def test_infinities_are_rejected(rows, normalizer, bad):
    x = rows.copy()
    x[0, 0] = bad
    with pytest.raises(ValueError, match="infinite"):
        m0.fit_normalizer(x, d0.PRETRAIN)
    with pytest.raises(ValueError, match="infinite"):
        normalizer.normalize(x)


@both_modes
def test_context_tokens_ignore_everything_hidden(rows, normalizer, tokenizer, config):
    mask = _mask(config)
    context, target = mask.context.tolist(), mask.target.tolist()
    values, missing = _inputs(normalizer, rows)
    base = tokenizer(values, missing, mask.context)
    assert base.shape == (len(rows), config.n_context, WIDTH)
    for hidden in (1e6, np.nan):
        x = rows.copy()
        x[:, target] = hidden
        assert torch.equal(base, tokenizer(*_inputs(normalizer, x), mask.context))
    hidden_values, hidden_missing = values.clone(), missing.clone()
    hidden_values[:, target] = float("nan")
    hidden_missing[:, target] = ~missing[:, target]
    assert torch.equal(base, tokenizer(hidden_values, missing, mask.context))
    assert torch.equal(base, tokenizer(values, hidden_missing, mask.context))
    with torch.no_grad():
        tokenizer.identity.weight[target] = float("nan")
    assert torch.equal(base, tokenizer(values, missing, mask.context))
    hidden_missing[:, context[0]] = ~missing[:, context[0]]
    assert not torch.equal(base, tokenizer(values, hidden_missing, mask.context))
    assert not torch.equal(base, tokenizer(values + 1.0, missing, mask.context))


@both_modes
def test_context_gradients_never_reach_targets(rows, normalizer, tokenizer, config):
    mask = _mask(config)
    context, target = mask.context.tolist(), mask.target.tolist()
    values, missing = _inputs(normalizer, rows)
    tokenizer(values.requires_grad_(), missing, mask.context).square().sum().backward()
    identity_grad = tokenizer.identity.weight.grad
    assert not values.grad[:, target].any() and values.grad[:, context].any()
    assert not identity_grad[target].any() and identity_grad[context].any(dim=1).all()


def test_missing_tokens_are_value_neutral_and_explicit(tokenizer):
    values = torch.zeros(1, d0.OBS_DIM)
    missing = torch.ones(1, d0.OBS_DIM, dtype=torch.bool)
    absent = tokenizer(values, missing, [2, 50])
    assert torch.equal(absent, tokenizer(values + 9.0, missing, [2, 50]))
    assert not torch.allclose(absent, tokenizer(values, ~missing, [2, 50]))


def test_tokenizer_shapes_and_column_order(tokenizer):
    values = torch.randn(2, 3, d0.OBS_DIM, generator=torch.Generator().manual_seed(SEED))
    missing = values > 1.0
    columns = [60, 1, 7]
    full = tokenizer(values, missing, np.arange(d0.OBS_DIM))
    assert full.shape == (2, 3, d0.OBS_DIM, WIDTH)
    torch.testing.assert_close(tokenizer(values, missing, columns), full[:, :, columns])
    assert torch.equal(tokenizer.column_identity(columns), tokenizer.identity.weight[columns])


def test_tokenizer_initialization_replays_without_the_process_rng():
    before = torch.get_rng_state()
    first, second = (m0.ColumnTokenizer(WIDTH, torch.Generator().manual_seed(SEED))
                     for _ in range(2))
    assert torch.equal(before, torch.get_rng_state())
    for parameter, replay in zip(first.parameters(), second.parameters()):
        assert torch.equal(parameter, replay)


@both_modes
def test_masks_replay_with_declared_cardinalities(config):
    first, second = np.random.default_rng(SEED), np.random.default_rng(SEED)
    drawn = set()
    for _ in range(200):
        mask, again = m0.sample_mask(config, first), m0.sample_mask(config, second)
        assert np.array_equal(mask.target, again.target)
        assert np.array_equal(mask.context, again.context)
        assert mask.context.dtype == mask.target.dtype == np.int64 and mask.config is config
        assert (mask.context.size, mask.target.size) == (config.n_context, config.n_target)
        assert sorted([*mask.context, *mask.target]) == list(range(d0.OBS_DIM))
        assert np.isin(d0.PRIVATE_COLUMNS, mask.target).sum() == config.n_private_target
        drawn.add(tuple(mask.target.tolist()))
    assert (config.n_context, config.n_target) == (44, 20) and len(drawn) > 1
    assert set().union(*drawn) == set(range(d0.OBS_DIM))


@both_modes
def test_only_whole_group_masks_keep_groups_intact(config):
    rng = np.random.default_rng(SEED)
    targets = [m0.sample_mask(config, rng).target for _ in range(50)]
    counts = np.array([[np.isin(group, t).sum() for group in d0.GROUPS] for t in targets])
    intact = np.isin(counts, (0, 8)).all(axis=1)
    assert (counts.sum(axis=1) == config.n_grouped_target).all()
    assert intact.all() if config is WHOLE else not intact.any()


@both_modes
@pytest.mark.parametrize("counts", [
    (0, 0), (48, 16), (56, 0), (0, 17), (-8, 4), (8.0, 4), (True, 4)])
def test_infeasible_counts_are_rejected(config, counts):
    with pytest.raises(ValueError):
        m0.MaskConfig(config.mode, *counts)


def test_mixed_numpy_integer_counts_give_integer_cardinalities():
    config = m0.MaskConfig(m0.WHOLE_GROUPS, np.uint64(16), np.int64(4))
    counts = (config.n_grouped_target, config.n_private_target, config.n_target, config.n_context)
    assert counts == (16, 4, 20, 44) and {type(count) for count in counts} == {int}


@both_modes
@pytest.mark.parametrize("metadata", [
    {"groups": ()},
    {"groups": (*d0.GROUPS, ())},
    {"groups": d0.GROUPS[:-1]},
    {"groups": (*d0.GROUPS[:-1], tuple(range(39, 47)))},
    {"groups": (*d0.GROUPS[:-1], (40,) * 8)},
    {"groups": np.array(d0.GROUPS, dtype=float)},
    {"private_columns": tuple(range(47, 63))},
    {"private_columns": (*range(48, 63), 64)},
    {"private_columns": (*range(49, 64), -1)},
])
def test_invalid_metadata_is_rejected(config, metadata):
    with pytest.raises(ValueError):
        dataclasses.replace(config, **metadata)


def test_whole_groups_need_equal_sizes_and_exact_multiples():
    unequal = (d0.GROUPS[0] + d0.GROUPS[1], *d0.GROUPS[2:])
    for changes in ({"n_grouped_target": 12}, {"groups": unequal}):
        with pytest.raises(ValueError):
            dataclasses.replace(WHOLE, **changes)
        config = dataclasses.replace(RANDOM, **changes)
        assert _mask(config).target.size == config.n_target


def test_invalid_calls_are_rejected(rows, normalizer, tokenizer):
    values, missing = _inputs(normalizer, rows)
    calls = [
        lambda: m0.MaskConfig("BLOCK", 16, 4),
        lambda: m0.sample_mask(WHOLE, np.random.RandomState(0)),
        lambda: m0.sample_mask(WHOLE, SEED),
        lambda: m0.fit_normalizer(rows[0], d0.PRETRAIN),
        lambda: normalizer.normalize(rows[:, :-1]),
        lambda: normalizer.normalize(np.full(d0.OBS_DIM, 1e300)),
        lambda: m0.Normalizer(np.zeros(d0.OBS_DIM), np.zeros(d0.OBS_DIM)),
        lambda: m0.ColumnTokenizer(0, torch.Generator()),
        lambda: m0.ColumnTokenizer(WIDTH, None),
        lambda: tokenizer(values, missing.float(), [0]),
        lambda: tokenizer(values, missing[:-1], [0]),
        lambda: tokenizer(values[:, :-1], missing[:, :-1], [0]),
    ]
    calls += [lambda columns=columns: tokenizer(values, missing, columns)
              for columns in ([], [64], [-1], [1, 1], [0.5], [[0, 1]])]
    for call in calls:
        with pytest.raises(ValueError):
            call()
