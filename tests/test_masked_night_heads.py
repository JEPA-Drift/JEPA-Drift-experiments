"""Focused Y1 head checks; run `python -m pytest` from the repository root."""
import math
from dataclasses import replace

import numpy as np
import pytest
import torch
from scipy.special import expit

from experiments import masked_night_conditional_data as y0
from experiments import masked_night_data as d0
from experiments import masked_night_heads as h1

SEED, SMALL = 20261225, 4096
FITTED = (h1.LOGISTIC, h1.NONLINEAR)


def fit(kind, data, budget=512, **overrides):
    (train, y_train), (dev, y_dev) = data
    settings = {"train_role": d0.HEAD_TRAIN, "dev_role": d0.HEAD_DEV, "budget": budget,
                "seed": SEED, "world_id": 0, **overrides}
    return h1.fit_head(kind, train, y_train, dev, y_dev, **settings)


def synthetic(logit):
    rng = np.random.default_rng(7)
    x = rng.standard_normal((h1.TRAIN_ROWS + h1.DEV_ROWS, 4))
    y = (rng.random(len(x)) < expit(logit(x))).astype(np.int64)
    n = h1.TRAIN_ROWS
    return (x[:n], y[:n]), (x[n:], y[n:])


def same_head(a, b):
    pairs = zip((a.center, a.gain, *a.parameters), (b.center, b.gain, *b.parameters))
    return a.recipe == b.recipe and all(np.allclose(*p, rtol=0, atol=1e-8) for p in pairs)


@pytest.fixture(scope="module")
def concept():
    return y0.make_concept(d0.make_world(SEED, 0), 0.02, n_fit=SMALL, n_audit=SMALL)


@pytest.fixture(scope="module")
def observed(concept):
    return h1.sample_head_rows(concept)


@pytest.fixture(scope="module")
def linear():
    return synthetic(lambda x: 1.5 * x[:, 0])


def test_budgets_are_prefixes_of_one_y0_draw(concept, observed):
    assert h1.BUDGETS == (512, 2048, 8192) and h1.DEV_ROWS == 2048
    for role, n, sample in zip((d0.HEAD_TRAIN, d0.HEAD_DEV), (8192, 2048), observed):
        assert sample[0].shape == (n, 64)
        assert all(map(np.array_equal, sample, y0.sample_labeled(concept, role, n)))
    (x, y), (_, y_dev) = observed
    for budget in h1.BUDGETS:
        result = fit(h1.LOGISTIC, observed, budget)
        assert (result.status, result.budget) == (h1.COMPLETE, budget)
        assert result.train_counts == (budget - y[:budget].sum(), y[:budget].sum())
        assert result.dev_counts == (2048 - y_dev.sum(), y_dev.sum())
        np.testing.assert_allclose(result.head.center, x[:budget].mean(axis=0), atol=1e-12)


@pytest.mark.parametrize("kind", FITTED)
def test_rows_beyond_the_budget_have_no_effect(linear, kind):
    (x, y), dev = linear
    changed_x, changed_y = x.copy(), y.copy()
    changed_x[512:], changed_y[512:] = 50.0, 1
    first, second = fit(kind, linear), fit(kind, ((changed_x, changed_y), dev))
    assert same_head(first.head, second.head)
    assert first.labels_sha256 == second.labels_sha256
    assert first.dev_score.log_loss == pytest.approx(second.dev_score.log_loss, abs=1e-8)


@pytest.mark.parametrize("kind", FITTED)
def test_raw_and_compressed_inputs_share_one_selection_access(observed, kind):
    (x, y), (x_dev, y_dev) = observed
    mix = np.random.default_rng(1).standard_normal((64, 8))
    raw, small = fit(kind, observed), fit(kind, ((x @ mix, y), (x_dev @ mix, y_dev)))
    assert (raw.input_dim, small.input_dim) == (64, 8)
    for name in ("train_counts", "dev_counts", "labels_sha256", "budget"):
        assert getattr(raw, name) == getattr(small, name)
    for result in (raw, small):
        assert result.status == h1.COMPLETE
        assert tuple(c.recipe for c in result.candidates) == h1.CANDIDATES[kind]
        losses = [c.dev_score.log_loss for c in result.candidates]
        assert np.isfinite(losses).all() and result.dev_score.log_loss == min(losses)
        chosen = h1.CANDIDATES[kind][losses.index(min(losses))]
        assert result.selected == result.head.recipe == chosen


def test_both_kinds_learn_and_only_nonlinear_finds_an_interaction(linear):
    for kind in FITTED:
        result = fit(kind, linear)
        assert result.dev_score.log_loss < 0.65 and result.dev_score.brier < 0.23
        assert result.train_score.n_rows == 512 and result.dev_score.n_rows == 2048
    product = synthetic(lambda x: 3.0 * np.tanh(2.0 * x[:, 0]) * np.tanh(2.0 * x[:, 1]))
    logistic, nonlinear = (fit(kind, product).dev_score.log_loss for kind in FITTED)
    assert nonlinear < logistic - 0.05


def test_logistic_head_is_stationary_with_prefix_scaling(linear):
    (x, y), _ = linear
    head = fit(h1.LOGISTIC, linear).head
    z, (weights, bias) = (x[:512] - head.center) * head.gain, head.parameters
    np.testing.assert_allclose(z.std(axis=0), 1.0)
    residual = expit(z @ weights + bias) - y[:512]
    gradient = z.T @ residual / 512 + head.recipe.l2 * weights
    assert max(np.abs(gradient).max(), abs(residual.mean())) <= 2e-6


def test_scores_match_hand_values_and_count_clipping():
    losses = -math.log(0.75), -math.log(0.5), -math.log(h1.EPSILON)
    briers = 0.0625, 0.25, (1.0 - h1.EPSILON) ** 2
    result = h1.score([0.25, 0.5, 1.0], [0, 1, 0])
    assert result.log_loss == pytest.approx(sum(losses) / 3)
    assert result.brier == pytest.approx(sum(briers) / 3)
    assert (result.n_rows, result.n_clipped) == (3, 1)
    for p in ([1.2], [float("nan")], [[0.5]], []):
        with pytest.raises(ValueError):
            h1.score(p, [1])


@pytest.mark.parametrize("kind", FITTED)
def test_predictions_are_bounded_and_heads_are_frozen(linear, kind):
    _, (x_dev, y_dev) = linear
    head = fit(kind, linear).head
    p = h1.predict_proba(head, 1e6 * x_dev)
    assert p.shape == (2048,) and h1.EPSILON <= p.min() and p.max() <= 1.0 - h1.EPSILON
    assert np.isfinite(h1.score(p, y_dev).log_loss)
    for x in (x_dev[:, :3], x_dev[0], np.full((2, 4), np.nan)):
        with pytest.raises(ValueError):
            h1.predict_proba(head, x)
    for array in (head.center, head.gain, *head.parameters):
        assert not array.flags.writeable


def test_nonlinear_initialization_is_local_and_deterministic(linear):
    np_state, torch_state = np.random.get_state(), torch.get_rng_state()
    first = fit(h1.NONLINEAR, linear).head
    now = np.random.get_state()
    assert np.array_equal(now[1], np_state[1]) and now[2] == np_state[2]
    assert torch.equal(torch.get_rng_state(), torch_state)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(1)
        assert same_head(first, fit(h1.NONLINEAR, linear).head)
    assert not same_head(first, fit(h1.NONLINEAR, linear, seed=SEED + 1).head)


def test_unfinished_solvers_never_yield_a_head(linear, monkeypatch):
    *finished, last = h1.CANDIDATES[h1.LOGISTIC]
    diverging = replace(h1.CANDIDATES[h1.NONLINEAR][0], iterations=2, learning_rate=1e300)
    monkeypatch.setitem(h1.CANDIDATES, h1.LOGISTIC, (*finished, replace(last, iterations=1)))
    monkeypatch.setitem(h1.CANDIDATES, h1.NONLINEAR, (diverging,))
    for kind, status in zip(FITTED, (h1.INCOMPLETE_SOLVER, h1.INCOMPLETE_NONFINITE)):
        result = fit(kind, linear)
        assert result.status == result.candidates[-1].status == status
        assert result.candidates[-1].dev_score is None
        assert {result.selected, result.head, result.train_score, result.dev_score} == {None}
    assert fit(h1.LOGISTIC, linear).candidates[0].status == h1.COMPLETE


def test_missing_tree_comparator_is_explicitly_unavailable(linear):
    result = fit(h1.TREE, linear)
    assert (result.status, result.candidates, result.head) == (h1.UNAVAILABLE, (), None)
    assert result.dev_score is None and result.input_dim == 4


def test_constant_columns_are_dropped(linear):
    (x, y), (x_dev, y_dev) = linear
    partial = x * [1, 1, 1, 0] + 0.1
    assert fit(h1.LOGISTIC, ((partial, y), (x_dev, y_dev))).active_dim == 3
    flat = (np.full_like(x, 0.1), y), (x_dev, y_dev)
    for kind in FITTED:
        result = fit(kind, flat)
        assert (result.status, result.active_dim) == (h1.COMPLETE, 0)
        p = h1.predict_proba(result.head, x_dev)
        assert np.ptp(p) < 1e-12 and np.isfinite(result.dev_score.log_loss)


def test_invalid_inputs_are_rejected(linear):
    (x, y), (x_dev, y_dev) = train, dev = linear
    nonfinite, infinite, single = x.copy(), x.copy(), y.copy()
    nonfinite[-1, 0], infinite[0, 0], single[:512] = np.nan, np.inf, 0
    data = [
        ((nonfinite, y), dev), ((infinite, y), dev), ((x[:, 0], y), dev), ((x[:, :3], y), dev),
        ((x[:512], y[:512]), dev), ((x.astype(str), y), dev), ((1e200 * x, y), dev),
        ((x, y[:-1]), dev), ((x, y + 1), dev), ((x, 1.0 * y), dev), ((x, single), dev),
        (train, (x_dev, 0 * y_dev)), (train, (x[:2048], y_dev))]
    settings = [
        {"budget": 100}, {"budget": True}, {"budget": 512.0}, {"train_role": d0.HOLD},
        {"train_role": d0.ALT}, {"dev_role": d0.NORM}, {"dev_role": d0.CAL},
        {"dev_role": d0.HEAD_TRAIN}, {"seed": -1}, {"world_id": None}]
    for kind in h1.KINDS:
        for bad in data:
            with pytest.raises(ValueError):
                fit(kind, bad)
        for bad in settings:
            with pytest.raises(ValueError):
                fit(kind, linear, **bad)
    with pytest.raises(ValueError, match="unknown head"):
        fit("GBM", linear)
