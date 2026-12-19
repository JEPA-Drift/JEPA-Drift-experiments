import numpy as np
import pytest
import torch

from experiments.jepa_cond.next_l1_selector import (DEV_PRIOR, MLP, POLICIES, RANDOM, RIDGE, SPREAD, TOPK, _outside,
                                                    dev_labels, learn_selectors, main, policy_masks, priority,
                                                    random_masks, selector_inputs, topk_mask)
from experiments.pca_info_online import masked_scan


ONSET, RANK, WIDTH = 24, 2, 6


def _signed(rng, bases, days=72, size=1.2):
    noise = rng.standard_normal((bases, days, WIDTH))
    drift = np.zeros((bases, WIDTH))
    np.put_along_axis(drift, np.argsort(rng.random((bases, WIDTH)), axis=1)[:, :RANK], size, axis=1)
    step = drift[:, None] * (np.arange(days) >= ONSET)[None, :, None]
    return np.stack((noise - step, noise + step), axis=1).reshape(-1, days, WIDTH)


@pytest.fixture(scope='module')
def learned():
    rng = np.random.default_rng(11)
    fit, held = _signed(rng, 48), _signed(rng, 24)
    random_state = torch.get_rng_state()
    selectors, report = learn_selectors(fit, held, RANK, onset=ONSET, key=(0, 0), ridge_grid=(1e-2, 1.),
                                        mlp_grid=((8, 1e-4),), steps=200)
    torch.testing.assert_close(torch.get_rng_state(), random_state)
    return selectors, report, held


def test_every_policy_is_prefix_and_cross_path_causal_with_exact_rank(learned):
    selectors, _, held = learned
    values = held[:6]
    masks = policy_masks(values, RANK, selectors, (0, 0))
    assert set(masks) == set(POLICIES)
    for policy in POLICIES:
        assert masks[policy].dtype == bool and (masks[policy].sum(-1) == RANK).all()
    for day in (0, 1, ONSET, 50):
        changed = values.copy()
        changed[:, day:] = 1e3 * np.random.default_rng(day).standard_normal(changed[:, day:].shape)
        np.testing.assert_array_equal(selector_inputs(changed)[:, :day + 1], selector_inputs(values)[:, :day + 1])
        after = policy_masks(changed, RANK, selectors, (0, 0))
        for policy in POLICIES:
            np.testing.assert_array_equal(after[policy][:, :day + 1], masks[policy][:, :day + 1])
    crossed = values.copy()
    crossed[0] = 7 - 50 * values[0]
    other = policy_masks(crossed, RANK, selectors, (0, 0))
    for policy in POLICIES:
        np.testing.assert_array_equal(other[policy][1:], masks[policy][1:])


def test_ties_follow_the_fixed_spread_priority(learned):
    selectors, _, _ = learned
    flat = np.zeros((2, 30, WIDTH))
    masks = policy_masks(flat, RANK, selectors, (0, 0))
    spread = np.isin(np.arange(WIDTH), priority(WIDTH, RANK)[:RANK])
    np.testing.assert_array_equal(masks[SPREAD], np.broadcast_to(spread, flat.shape))
    np.testing.assert_array_equal(masks[TOPK], masks[SPREAD])
    np.testing.assert_array_equal(masks[DEV_PRIOR], np.broadcast_to(masks[DEV_PRIOR][0, 0], flat.shape))
    np.testing.assert_array_equal(topk_mask(np.ones((1, 1, WIDTH)), RANK)[0, 0], spread)
    np.testing.assert_array_equal(masks[RANDOM], random_masks(flat.shape, RANK, (0, 0, RANK)))
    with pytest.raises(ValueError):
        topk_mask(np.full((1, 1, WIDTH), np.nan), RANK)


def test_dev_labels_use_signed_pairs_and_the_exact_onset():
    values = _signed(np.random.default_rng(3), 4)
    labels = dev_labels(values, ONSET)
    pair = values.reshape(4, 2, *values.shape[1:])
    np.testing.assert_array_equal(labels[:, :ONSET], 0.)
    np.testing.assert_array_equal(labels[::2], labels[1::2])
    np.testing.assert_allclose(labels[::2, ONSET:], (((pair[:, 1] - pair[:, 0]) / 2) ** 2)[:, ONSET:])
    broken = values.copy()
    broken[1, ONSET - 1] += 1.
    with pytest.raises(ValueError):
        dev_labels(broken, ONSET)


def test_learned_selectors_report_one_shared_heldout_choice(learned):
    _, report, _ = learned
    chosen = [row for row in report if row['policy'] in (RIDGE, MLP) and row['selected']]
    assert sorted(row['policy'] for row in chosen) == [MLP, RIDGE]
    baseline = {row['policy']: row['heldout_capture'] for row in report if row['config'] == 'NONE'}
    assert set(baseline) == {SPREAD, TOPK, RANDOM}
    for row in chosen:
        assert row['heldout_capture'] > baseline[RANDOM] + .15


def test_masked_days_add_no_count_or_sum():
    rng = np.random.default_rng(5)
    values = rng.standard_normal((3, 30, 4))
    mask = topk_mask(rng.random((3, 30, 4)), 2)
    altered = np.where(mask, values, 1e6 * rng.standard_normal(values.shape))
    np.testing.assert_array_equal(masked_scan(values, mask, .1)[0], masked_scan(altered, mask, .1)[0])


def test_outputs_never_enter_the_fixed_run(tmp_path):
    fixed = tmp_path / 'fixed'
    fixed.mkdir()
    for target in (fixed, fixed / 'tables'):
        with pytest.raises(ValueError):
            _outside(fixed, target)
    with pytest.raises(ValueError):
        _outside(tmp_path / 'root' / 'receipts' / 'old', tmp_path / 'root')
    _outside(fixed, tmp_path / 'tables', tmp_path / 'artifacts')
    with pytest.raises(SystemExit):
        main(['--fixed-run', 'fixed', '--root', str(tmp_path / 'a'), '--output', str(tmp_path / 'b')])
