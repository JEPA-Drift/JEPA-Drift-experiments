"""Synthetic checks of the past-reveal logistic alternative; `-k null` runs the exact conditional-null fixtures."""
from itertools import product

import numpy as np
import pytest

from jepadrift.monitors.bernoulli_tilt import FROZEN_ESTIMATE, GENERATOR_TRUTH, PREDICTABLE, score_bernoulli_tilt
from jepadrift.monitors.prequential_bernoulli import (
    EMPIRICAL_EPOCH_ONLY, FEATURE_DIM, L2_VALUES, LOG_ODDS_LIMIT, NOT_REVEALED, Q_FLOOR, STEP_SIZE,
    TRUE_P0_CONDITIONAL_NULL, score_prequential_logistic)


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)


def sigmoid(value):
    return 1.0 / (1.0 + np.exp(-value))


def logit(value):
    return np.log(value) - np.log1p(-value)


def intercept(shape):
    features = np.zeros(shape + (FEATURE_DIM,))
    features[..., 0] = 1.0
    return features


def run(labels, **changes):
    labels = np.asarray(labels)
    days = np.arange(1, labels.shape[1] + 1)
    arguments = dict(
        p0=np.full(labels.shape, 0.5), features=intercept(labels.shape), event_days=days, arrival_days=days,
        horizon=days.size, mixture_starts=[1], p0_access=GENERATOR_TRUTH)
    arguments.update(changes)
    return score_prequential_logistic(labels, **arguments)


def random_inputs(paths, events, seed=0):
    rng = np.random.default_rng(seed)
    labels = rng.integers(0, 2, (paths, events)).astype(float)
    return labels, rng.uniform(0.1, 0.9, (paths, events)), rng.uniform(-1.0, 1.0, (paths, events, FEATURE_DIM))


def test_hand_computed_learner_and_staggered_capital():
    result = run([[1, 1, 0]], mixture_starts=[1, 3])
    weight = STEP_SIZE * 0.5
    second = sigmoid(weight)
    capitals = []
    for index, l2 in enumerate(L2_VALUES):
        third = sigmoid((1.0 - STEP_SIZE * l2) * weight + STEP_SIZE * (1.0 - second))
        close(result.q[index], [[0.5, second, third]])
        up, down = 2.0 * second, 2.0 * (1.0 - third)
        capitals.append([1.0, (up + 1.0) / 2.0, (up * down + down) / 2.0])
    close(np.exp(result.log_mixture_by_l2[:, 0]), capitals)
    close(np.exp(result.log_start_mixture), [np.mean(capitals, axis=0)])


@pytest.mark.parametrize("event", range(5))
def test_prediction_and_earlier_scores_precede_the_label(event):
    labels, p0, features = random_inputs(2, 5)
    arrivals = np.array([2, 4, 5, 8, 9])
    options = dict(p0=p0, features=features, arrival_days=arrivals, mixture_starts=[1, 4, 7])
    changed = labels.copy()
    changed[:, event] = 1.0 - changed[:, event]
    before, after = run(labels, horizon=10, **options), run(changed, horizon=10, **options)
    hidden = arrivals[event] - 1
    np.testing.assert_array_equal(before.q[:, :, :event + 1], after.q[:, :, :event + 1])
    np.testing.assert_array_equal(before.log_start_mixture[:, :hidden], after.log_start_mixture[:, :hidden])
    if event < 4:
        assert (before.q[:, :, event + 1] != after.q[:, :, event + 1]).all()
    options["mixture_starts"] = [1]
    full, prefix = run(labels, horizon=10, **options), run(labels, horizon=int(arrivals[event]), **options)
    close(prefix.q[:, :, :event + 1], full.q[:, :, :event + 1])
    close(prefix.log_start_mixture, full.log_start_mixture[:, :arrivals[event]])
    assert np.isnan(prefix.q[:, :, event + 1:]).all()


@pytest.mark.parametrize("arrivals, hidden", [
    ([2, 3, NOT_REVEALED, 6, 7], [2]), ([2, 3, 4, 6, 20], [4]), ([2, 3, NOT_REVEALED, 6, 20], [2, 4])])
def test_unrevealed_events_equal_deleted_events(arrivals, hidden):
    labels, p0, features = random_inputs(3, 5, seed=1)
    days, arrivals = np.arange(1, 6), np.array(arrivals)
    options = dict(horizon=8, mixture_starts=[1, 4])
    deleted = run(
        np.delete(labels, hidden, 1), p0=np.delete(p0, hidden, 1), features=np.delete(features, hidden, 1),
        event_days=np.delete(days, hidden), arrival_days=np.delete(arrivals, hidden), **options)
    for array in (labels, p0, features):
        array[:, hidden] = np.nan
    result = run(labels, p0=p0, features=features, event_days=days, arrival_days=arrivals, **options)
    close(result.log_start_mixture, deleted.log_start_mixture)
    close(np.delete(result.q, hidden, 2), deleted.q)
    assert np.isnan(result.q[:, :, hidden]).all()
    np.testing.assert_array_equal(np.flatnonzero(result.label_arrived) + 1, np.delete(arrivals, hidden))


def test_common_delay_shifts_capital_without_changing_predictions():
    labels, p0, features = random_inputs(2, 6, seed=2)
    prompt = run(labels, p0=p0, features=features)
    delayed = run(labels, p0=p0, features=features, arrival_days=np.arange(4, 10), horizon=9)
    close(delayed.q, prompt.q)
    close(delayed.log_start_mixture[:, :3], 0.0)
    close(delayed.log_start_mixture[:, 3:], prompt.log_start_mixture)


@pytest.mark.parametrize("events", [0, 3])
def test_window_without_arrivals_keeps_capital_one(events):
    result = run(np.full((2, events), np.nan), arrival_days=np.zeros(events, dtype=int), horizon=5,
                 mixture_starts=[1, 3])
    np.testing.assert_array_equal(result.log_start_mixture, np.zeros((2, 5)))
    np.testing.assert_array_equal(result.log_mixture_by_l2, np.zeros((len(L2_VALUES), 2, 5)))
    assert result.q.shape == (len(L2_VALUES), 2, events) and np.isnan(result.q).all()
    assert not result.label_arrived.any()


@pytest.mark.parametrize("event", range(6))
def test_null_next_label_expectation_is_the_previous_capital(event):
    labels, p0, features = random_inputs(1, 6, seed=3)
    arrivals = [2, 3, 6, 7, 9, 12]
    outcomes = []
    for label in (0.0, 1.0):
        labels[:, event] = label
        outcomes.append(run(labels, p0=p0, features=features, arrival_days=arrivals, horizon=12,
                            mixture_starts=[1, 5, 7]))
    zero, one = outcomes
    np.testing.assert_array_equal(zero.q[:, :, event], one.q[:, :, event])
    tick, p = arrivals[event], p0[0, event]
    for name in ("log_start_mixture", "log_mixture_by_l2"):
        low, high = np.exp(getattr(zero, name)), np.exp(getattr(one, name))
        close((1.0 - p) * low[..., tick - 1] + p * high[..., tick - 1], low[..., tick - 2])


def test_null_complete_capital_tree_has_mean_one_at_every_tick():
    tree = np.array(list(product((0.0, 1.0), repeat=4)))
    y0, y1, y2 = tree[:, 0], tree[:, 1], tree[:, 2]
    truth = np.column_stack([
        np.full(16, 0.3), np.where(y0 == 1, 0.6, 0.2), np.where(y1 == 1, 0.7, 0.4), np.where(y0 == y2, 0.15, 0.55)])
    probability = np.where(tree == 1, truth, 1.0 - truth).prod(axis=1)
    context = intercept(tree.shape)
    context[:, 1, 1], context[:, 2, 1], context[:, 3, 2] = y0, y0 - y1, 0.5 * y2
    context[:, :, 3] = [0.4, -0.8, 1.0, -1.0]
    revealed = [0, 1, 3, 4]
    labels, p0 = np.full((16, 5), np.nan), np.full((16, 5), np.nan)
    features = np.full((16, 5, FEATURE_DIM), np.nan)
    labels[:, revealed], p0[:, revealed], features[:, revealed] = tree, truth, context
    result = run(labels, p0=p0, features=features, event_days=[1, 2, 3, 5, 6],
                 arrival_days=[2, 3, NOT_REVEALED, 6, 7], horizon=8, mixture_starts=[1, 3, 7])
    close(probability @ np.exp(result.log_start_mixture), np.ones(8))
    close(np.einsum("p,lpt->lt", probability, np.exp(result.log_mixture_by_l2)), np.ones((len(L2_VALUES), 8)))
    assert np.ptp(result.log_start_mixture[:, -1]) > 0.0


def test_constant_predictor_equals_the_pinned_fixed_tilt():
    labels = np.array([[0, 1, 0, 0, 1], [0, 0, 0, 0, 0]])
    p0 = np.full(labels.shape, 1e-9)
    clock = dict(event_days=np.arange(1, 6), arrival_days=[2, 3, 5, 6, 8], horizon=9, mixture_starts=[1, 4, 7])
    result = run(labels, p0=p0, features=np.zeros(labels.shape + (FEATURE_DIM,)), **clock)
    pinned = score_bernoulli_tilt(
        labels, p0=p0, h=np.ones(labels.shape), eta=[-LOG_ODDS_LIMIT - logit(1e-9)], p0_access=GENERATOR_TRUTH,
        h_access=PREDICTABLE, **clock)
    close(result.q, np.full(result.q.shape, Q_FLOOR))
    close(result.log_start_mixture, pinned.log_start_mixture)
    np.testing.assert_array_equal(result.label_arrived, pinned.label_arrived)


def test_replaying_stored_predictions_through_the_pinned_kernel_is_equal():
    labels, p0, features = random_inputs(3, 7, seed=4)
    clock = dict(event_days=np.arange(1, 8), arrival_days=[1, 3, 4, 6, 9, 10, 12], horizon=13,
                 mixture_starts=[1, 5, 9])
    result = run(labels, p0=p0, features=features, **clock)
    replay = [np.exp(score_bernoulli_tilt(
        labels, p0=p0, h=logit(q) - logit(p0), eta=[1.0], p0_access=GENERATOR_TRUTH, h_access=PREDICTABLE,
        **clock).log_start_mixture) for q in result.q]
    close(np.exp(result.log_mixture_by_l2), replay)
    close(np.exp(result.log_start_mixture), np.mean(replay, axis=0))


def test_off_grid_onset_gains_and_alternating_labels_do_not():
    starts, delay, stable = [1, 17, 33], 2, 22
    labels = np.array([[1, 0] * 11 + [1] * 40, [1, 0] * 31])
    onset = stable + 1 + delay
    assert onset not in starts
    result = run(labels, arrival_days=np.arange(1, 63) + delay, horizon=64, mixture_starts=starts)
    assert (result.log_start_mixture[:, onset - 2] < 0.0).all()
    assert result.log_start_mixture[0, -1] > np.log(100.0)
    assert result.log_start_mixture[1, -1] < 0.0


@pytest.mark.parametrize("p0", [1e-300, 1e-9, 1.0 - 1e-9, np.nextafter(1.0, 0.0)])
def test_clipping_is_finite_and_preserves_the_null_mean(p0):
    labels = np.array([[0, 1, 0, 1], [1, 1, 0, 0]])
    result = run(labels, p0=np.full(labels.shape, p0))
    assert np.isfinite(result.log_start_mixture).all() and np.isfinite(result.q).all()
    assert (result.q > 0.99 * Q_FLOOR).all() and (1.0 - result.q > 0.99 * Q_FLOOR).all()
    first = np.exp(result.log_start_mixture[:, 0])
    close((1.0 - p0) * first[0] + p0 * first[1], 1.0)


def test_fitted_p0_is_empirical_only_and_can_break_mean_one():
    labels = [[1, 0], [1, 1]]
    assert run(labels).claim == TRUE_P0_CONDITIONAL_NULL
    assert run(labels, p0_access=PREDICTABLE).claim == EMPIRICAL_EPOCH_ONLY
    fitted = run(labels, p0_access=FROZEN_ESTIMATE)
    assert fitted.claim == "EMPIRICAL_EPOCH_ONLY" and fitted.p0_access == FROZEN_ESTIMATE
    assert np.array([0.3, 0.7]) @ np.exp(fitted.log_start_mixture[:, -1]) > 1.01


@pytest.mark.parametrize("changes", [
    dict(labels=[[1, 2]]), dict(labels=[[1, np.nan]]), dict(labels=[1, 0]), dict(labels=[["1", "0"]]),
    dict(p0=[[0.0, 0.5]]), dict(p0=[[0.5, 1.0]]), dict(p0=[[0.5, np.nan]]), dict(p0=[[0.5]]),
    dict(features=np.full((1, 2, 8), 1.01)), dict(features=np.full((1, 2, 8), np.nan)),
    dict(features=np.zeros((1, 2, 7))), dict(event_days=[2, 1]), dict(event_days=[0, 1]), dict(event_days=[1]),
    dict(arrival_days=[3, 3]), dict(arrival_days=[4, 3]), dict(arrival_days=[1, 1]), dict(arrival_days=[-1, 2]),
    dict(event_days=[2, 3], arrival_days=[1, 3]), dict(arrival_days=[1.0, 2.0]), dict(horizon=0),
    dict(mixture_starts=[]), dict(mixture_starts=[0]), dict(mixture_starts=[2, 2]), dict(mixture_starts=[5]),
    dict(p0_access="fitted")])
def test_invalid_inputs_are_rejected(changes):
    arguments = dict(
        labels=[[1, 0]], p0=[[0.5, 0.5]], features=intercept((1, 2)), event_days=[1, 2], arrival_days=[1, 2],
        horizon=4, mixture_starts=[1], p0_access=GENERATOR_TRUTH)
    arguments.update(changes)
    with pytest.raises(ValueError):
        score_prequential_logistic(arguments.pop("labels"), **arguments)
