"""Hand checks of the Bernoulli tilt kernel on synthetic labels; `-k known_shift` is a short smoke run."""
from itertools import product
from math import exp, log

import numpy as np
import pytest

from jepadrift.monitors.bernoulli_tilt import (
    FROZEN_ESTIMATE, GENERATOR_TRUTH, PREDICTABLE, SOURCE_ACCESS, log_bernoulli_factors, score_bernoulli_tilt)

SCORES = ("log_fixed_start", "log_start_mixture", "page_max_eta")


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)


def stream(base, **changes):
    base = np.asarray(base)
    days = np.arange(1, base.shape[1] + 1)
    arguments = dict(
        labels=base, p0=np.full(base.shape, 0.25), h=np.ones(base.shape), eta=[log(3.0)], event_days=days,
        arrival_days=days, horizon=days.size, p0_access=PREDICTABLE, h_access=PREDICTABLE, mixture_starts=[1])
    arguments.update(changes)
    return score_bernoulli_tilt(**arguments)


def test_null_factor_mean_is_one_for_signed_tilts():
    p0, h = np.meshgrid([1e-6, 0.03, 0.5, 0.9, 1.0 - 1e-6], [-2.0, -0.3, 0.0, 0.7, 3.0])
    eta = np.array([-1.5, -0.2, 0.0, 0.4, 2.0])
    zero, one = (log_bernoulli_factors(np.full(p0.shape, y), p0=p0, h=h, eta=eta) for y in (0, 1))
    close((1.0 - p0)[..., None] * np.exp(zero) + p0[..., None] * np.exp(one), 1.0)
    tilt = h[..., None] * eta
    normalizer = np.logaddexp(np.log1p(-p0)[..., None], np.log(p0)[..., None] + tilt)
    close(zero, -normalizer)
    close(one, tilt - normalizer)


def test_hand_computed_factors():
    factors = log_bernoulli_factors([[1, 0]], p0=[[0.25, 0.25]], h=[[1.0, 1.0]], eta=[log(3.0), -log(3.0)])
    close(np.exp(factors), [[[2.0, 0.4], [2.0 / 3.0, 1.2]]])


@pytest.mark.parametrize("size", [1e3, 1e6, 1e300])
def test_large_finite_tilts_are_stable_for_both_labels(size):
    factors = log_bernoulli_factors([[1], [0]], p0=[[0.2], [0.2]], h=[[1.0], [1.0]], eta=[-size, size])
    expected = [[[-size - log(0.8), -log(0.2)]], [[-log(0.8), -size - log(0.2)]]]
    np.testing.assert_allclose(factors, expected, rtol=1e-13, atol=0.0)


def test_hand_computed_fixed_start_and_staggered_mixture():
    first = stream([[1, 0]], horizon=3, mixture_starts=[1, 2, 3])
    close(np.exp(first.log_fixed_start), [[2.0, 4.0 / 3.0, 4.0 / 3.0]])
    close(np.exp(first.log_start_mixture), [[4.0 / 3.0, 1.0, 1.0]])
    second = stream([[1, 0]], horizon=3, start=2)
    close(np.exp(second.log_fixed_start), [[1.0, 2.0 / 3.0, 2.0 / 3.0]])


@pytest.mark.parametrize("starts", [[1, 4, 7, 9], [6], list(range(1, 10))])
def test_scores_match_explicit_enumeration(starts):
    labels = np.array([[1, 0, 1, 1], [0, 0, 1, 0]])
    p0 = np.array([[0.2, 0.5, 0.7, 0.4], [0.6, 0.1, 0.3, 0.8]])
    h = np.array([[1.0, -0.5, 2.0, 0.3], [-1.2, 0.8, 0.0, 1.5]])
    eta, arrivals, horizon, start = [-0.8, 0.5, 1.1], [2, 4, 5, 8], 9, 4

    def capital(path, opening, bet, tick):
        value = 1.0
        for s, arrival in enumerate(arrivals):
            if opening <= arrival <= tick:
                p, a = p0[path, s], bet * h[path, s]
                value *= exp(a * labels[path, s]) / (1.0 - p + p * exp(a))
        return value

    def average(openings):
        return [[np.mean([capital(path, opening, bet, tick) for opening in openings for bet in eta])
                 for tick in range(1, horizon + 1)] for path in range(2)]

    result = stream(labels, p0=p0, h=h, eta=eta, event_days=[1, 2, 4, 6], arrival_days=arrivals, horizon=horizon,
                    start=start, mixture_starts=starts)
    close(np.exp(result.log_fixed_start), average([start]))
    close(np.exp(result.log_start_mixture), average(starts))


def test_complete_capitals_have_null_mean_one_with_predictable_inputs():
    labels = np.array(list(product((0, 1), repeat=3)))
    y0, y1 = labels[:, 0], labels[:, 1]
    p0 = np.column_stack([np.full(8, 0.3), np.where(y0 == 1, 0.6, 0.2), np.where(y1 == 1, 0.7, 0.4)])
    h = np.column_stack([np.ones(8), np.where(y0 == 1, -1.5, 0.5), y0 - y1])
    probability = np.where(labels == 1, p0, 1.0 - p0).prod(axis=1)
    result = stream(labels, p0=p0, h=h, eta=[-1.0, 0.6], arrival_days=[2, 3, 6], horizon=7, start=2,
                    mixture_starts=[1, 3, 5])
    close(probability @ np.exp(result.log_fixed_start), np.ones(7))
    close(probability @ np.exp(result.log_start_mixture), np.ones(7))


def test_page_leaves_a_negative_prefix_that_the_fixed_start_keeps():
    labels = [[0, 0, 1, 1]]
    single = stream(labels)
    close(single.page_max_eta, [[0.0, 0.0, log(2.0), log(4.0)]])
    close(np.exp(single.log_fixed_start), [[2.0 / 3.0, 4.0 / 9.0, 8.0 / 9.0, 16.0 / 9.0]])
    signed = stream(labels, eta=[-log(3.0), log(3.0)])
    close(signed.page_max_eta, [[log(1.2), log(1.44), log(2.0), log(4.0)]])


@pytest.mark.parametrize("event", range(4))
def test_unrevealed_label_cannot_change_an_earlier_score(event):
    labels, arrivals = np.array([[1, 0, 1, 0], [0, 1, 1, 1]]), [3, 5, 6, 9]
    changed = labels.copy()
    changed[:, event] = 1 - changed[:, event]
    options = dict(event_days=[1, 2, 4, 5], arrival_days=arrivals, horizon=10, mixture_starts=[1, 4, 8])
    before, after = stream(labels, **options), stream(changed, **options)
    hidden = arrivals[event] - 1
    for name in SCORES:
        np.testing.assert_array_equal(getattr(before, name)[:, :hidden], getattr(after, name)[:, :hidden])
    assert (before.log_fixed_start[:, hidden] != after.log_fixed_start[:, hidden]).all()
    assert (before.log_start_mixture[:, hidden] != after.log_start_mixture[:, hidden]).all()


def test_days_without_arrivals_add_nothing():
    options = dict(arrival_days=[3, 6], horizon=8, mixture_starts=[1, 5])
    result = stream([[1, 0]], event_days=[1, 5], **options)
    path = [1.0, 1.0, 2.0, 2.0, 2.0, 4.0 / 3.0, 4.0 / 3.0, 4.0 / 3.0]
    np.testing.assert_array_equal(np.flatnonzero(result.label_arrived) + 1, [3, 6])
    close(np.exp(result.log_fixed_start), [path])
    close(np.exp(result.page_max_eta), [path])
    close(np.exp(result.log_start_mixture), [[1.0, 1.0, 1.5, 1.5, 1.5, 1.0, 1.0, 1.0]])
    moved = stream([[1, 0]], event_days=[2, 6], **options)
    for name in SCORES:
        np.testing.assert_array_equal(getattr(result, name), getattr(moved, name))


@pytest.mark.parametrize("p0_access, h_access", list(product(SOURCE_ACCESS, repeat=2)))
def test_access_tags_mark_oracles_without_changing_scores(p0_access, h_access):
    reference = stream([[1, 0]])
    result = stream([[1, 0]], p0_access=p0_access, h_access=h_access)
    assert set(SOURCE_ACCESS) == {PREDICTABLE, FROZEN_ESTIMATE, GENERATOR_TRUTH}
    assert (result.p0_access, result.h_access) == (p0_access, h_access)
    assert result.oracle_access is (p0_access == GENERATOR_TRUTH or h_access == GENERATOR_TRUTH)
    for name in SCORES:
        np.testing.assert_array_equal(getattr(reference, name), getattr(result, name))


@pytest.mark.parametrize("changes", [
    dict(labels=[[1, 2]]), dict(labels=[[1, 0.5]]), dict(labels=[[1, np.nan]]), dict(labels=[1, 0]),
    dict(labels=[["1", "0"]]), dict(labels=[[]]), dict(labels=[[1, 0], [0, 1]]),
    dict(p0=[[0.0, 0.5]]), dict(p0=[[0.5, 1.0]]), dict(p0=[[np.nan, 0.5]]), dict(p0=[[0.5]]),
    dict(h=[[np.inf, 1.0]]), dict(h=[[1.0]]), dict(eta=[]), dict(eta=0.5), dict(eta=[[0.5]]), dict(eta=[np.nan]),
    dict(eta=[1e200], h=[[1e200, 1.0]]), dict(eta=[1e308], labels=[[0, 0]]),
    dict(p0_access="oracle"), dict(h_access=None)])
def test_invalid_data_are_rejected(changes):
    with pytest.raises(ValueError):
        stream([[1, 0]], **changes)


@pytest.mark.parametrize("changes", [
    dict(event_days=[0, 1]), dict(event_days=[2, 2]), dict(event_days=[2, 1]), dict(event_days=[1.0, 2.0]),
    dict(event_days=[1]), dict(event_days=[[1, 2]]), dict(event_days=[1, 3]),
    dict(arrival_days=[2, 2]), dict(arrival_days=[3, 2]), dict(arrival_days=[2, 5]), dict(arrival_days=[1, 2, 3]),
    dict(horizon=0), dict(horizon=-1), dict(horizon=4.0), dict(horizon=True), dict(horizon=1),
    dict(start=0), dict(start=5), dict(start=1.0),
    dict(mixture_starts=[]), dict(mixture_starts=[0, 1]), dict(mixture_starts=[1, 1]), dict(mixture_starts=[1, 5])])
def test_invalid_clocks_are_rejected(changes):
    with pytest.raises(ValueError):
        stream([[1, 0]], **{"horizon": 4, **changes})


def test_known_shift_positive_control():
    shifted, unshifted = [0, 1] * 20 + [1, 1, 1, 1, 0] * 8, [0, 1] * 40
    days = np.arange(1, 81)
    result = stream([shifted, unshifted], p0=np.full((2, 80), 0.5), eta=[-log(4.0), log(4.0)], event_days=days,
                    arrival_days=days + 2, horizon=84, mixture_starts=[1, 43])
    gain = 32 * log(1.6) + 8 * log(0.4)
    close(result.page_max_eta[:, -1], [gain + log(1.6), log(1.6)])
    close(result.page_max_eta[1].max(), log(1.6))
    assert result.log_fixed_start[0, -1] < 0.0
    assert result.log_start_mixture[0, -1] > gain - log(4.0)
    assert result.log_start_mixture[1, -1] < 0.0
    assert not result.oracle_access
