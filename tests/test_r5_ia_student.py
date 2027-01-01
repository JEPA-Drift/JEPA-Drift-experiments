"""Fixed-fixture unit tests for the R5 IA Student kernel."""

from itertools import product

import numpy as np
import pytest

from jepadrift.monitors.r5_ia_student import (
    ARMS,
    log_factors,
    patterns,
    score_oracle,
    score_paths,
)

LENGTHS = (1, 2, 7, 17, 64, 127, 250)


def fixture(horizon):
    day = np.arange(1, horizon + 1, dtype=np.float64)[:, None]
    x = 1.3 * np.sin(0.37 * day * np.arange(1, 5) + 0.2)
    v = 0.8 * np.cos(0.19 * day * np.arange(1, 17) - 0.4)
    return x, v


def test_arms_and_patterns():
    level = np.sqrt(0.125)
    expected = np.array(list(product((-level, level), repeat=4)))
    assert ARMS == ("M", "C", "SM", "SC", "P", "G")
    assert patterns().shape == (16, 4)
    assert patterns().dtype == np.float64
    np.testing.assert_allclose(patterns(), expected, rtol=0, atol=1e-16)


def test_log_factors_match_direct_formulas():
    x, v = fixture(7)
    a = patterns()
    base = 5 + np.sum(x**2, axis=-1)[:, None]
    minus = 5 + np.sum((x[:, None] - a) ** 2, axis=-1)
    plus = 5 + np.sum((x[:, None] + a) ** 2, axis=-1)
    extra = np.sum(v**2, axis=-1)[:, None]
    m, m_reflected = 5.5 * np.log(base / minus), 5.5 * np.log(base / plus)
    c = 13.5 * np.log((base + extra) / (minus + extra))
    c_reflected = 13.5 * np.log((base + extra) / (plus + extra))
    sm = np.log(2) + m - np.logaddexp(m, m_reflected)
    sc = np.log(2) + c - np.logaddexp(c, c_reflected)
    g = x @ a.T - 0.25
    expected = np.stack((m, c, sm, sc, g), axis=1)
    actual = log_factors(x, v)
    assert actual.shape == (7, 5, 16)
    assert actual.dtype == np.float64
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12)


@pytest.mark.parametrize("horizon", (1, 2, 7, 17))
def test_scores_match_explicit_oracle(horizon):
    x, v = fixture(horizon)
    actual = score_paths(x, v)
    assert actual.shape == (horizon, 6)
    np.testing.assert_allclose(actual, score_oracle(x, v), rtol=0, atol=1e-11)


def test_single_day_score_is_log_mean_factor():
    x, v = fixture(1)
    mean = np.exp(log_factors(x, v)).mean(axis=-1)[0]
    expected = np.log([*mean[:4], 0.5 * (mean[2] + mean[3]), mean[4]])
    np.testing.assert_allclose(score_paths(x, v)[0], expected, rtol=0, atol=2e-12)


@pytest.mark.parametrize("horizon", (64, 127, 250))
def test_long_scores_match_cumulative_products(horizon):
    x, v = fixture(horizon)
    growth = np.cumprod(np.exp(log_factors(x, v)), axis=0)
    before = np.concatenate((np.ones((1, 5, 16)), growth[:-1]))
    sums = growth * np.cumsum(1.0 / before, axis=0)
    waiting = (horizon - np.arange(1, horizon + 1))[:, None] / horizon
    values = waiting + sums.mean(axis=-1) / horizon
    pooled = 0.5 * (values[:, 2] + values[:, 3])
    expected = np.log(np.column_stack((values[:, :4], pooled, values[:, 4])))
    np.testing.assert_allclose(score_paths(x, v), expected, rtol=0, atol=1e-10)


@pytest.mark.parametrize("horizon", LENGTHS)
def test_zero_shift_is_neutral(horizon):
    x, v = fixture(horizon)
    zeros = np.zeros((2, 4))
    np.testing.assert_allclose(log_factors(x, v, zeros), 0, rtol=0, atol=2e-12)
    np.testing.assert_allclose(score_paths(x, v, zeros), 0, rtol=0, atol=2e-12)


def test_spikes_match_oracle():
    x, v = fixture(7)
    x[2] = (40.0, -25.0, 0.0, 10.0)
    v[4, 3] = -300.0
    np.testing.assert_allclose(
        score_paths(x, v), score_oracle(x, v), rtol=1e-12, atol=1e-10
    )


def test_huge_inputs_keep_asymptotic_accuracy():
    x = np.array([1e200, 0.0, 0.0, 0.0])
    v = np.zeros(16)
    actual = log_factors(x, v)
    slope = patterns()[:, 0] / 1e200
    np.testing.assert_allclose(actual[0], 11.0 * slope, rtol=1e-12, atol=0)
    np.testing.assert_allclose(actual[1], 27.0 * slope, rtol=1e-12, atol=0)
    np.testing.assert_allclose(actual[2:4], 0, rtol=0, atol=2e-12)
    np.testing.assert_allclose(actual[4], 1e200 * patterns()[:, 0], rtol=1e-12)


def test_huge_nuisance_and_paths_stay_finite():
    x, v = fixture(7)
    expected = log_factors(x, v)
    actual = log_factors(x, np.full_like(v, 1e308))
    np.testing.assert_allclose(actual[:, [1, 3]], 0, rtol=0, atol=2e-12)
    others = [0, 2, 4]
    np.testing.assert_allclose(actual[:, others], expected[:, others], atol=1e-13)
    x[3] = (1e200, -1e200, 1e200, 1e200)
    v[5] = 1e200
    assert np.isfinite(score_paths(x, v)).all()


@pytest.mark.parametrize("size", (100.0, 1e150))
def test_large_shift_cancels_large_input(size):
    x = np.array([size, 0.0, 0.0, 0.0])
    actual = log_factors(x, np.zeros(16), x[None])
    log_ratio = 2 * np.log(size) + np.log1p(5 / size**2) - np.log(5)
    np.testing.assert_allclose(actual[0, 0], 5.5 * log_ratio, rtol=1e-12)
    np.testing.assert_allclose(actual[1, 0], 13.5 * log_ratio, rtol=1e-12)


def test_unrepresentable_gaussian_score_is_rejected():
    with pytest.raises(OverflowError):
        score_paths(np.full((2, 4), 1e308), np.zeros((2, 16)))


def test_fixed_horizon_has_no_look_ahead():
    x, v = fixture(17)
    changed_x, changed_v = x.copy(), v.copy()
    changed_x[9:] = 3.0
    changed_v[9:] = -2.0
    original, changed = score_paths(x, v), score_paths(changed_x, changed_v)
    np.testing.assert_allclose(original[:9], changed[:9], rtol=0, atol=1e-13)
    assert np.all(np.abs(original[9:] - changed[9:]).max(axis=0) > 1e-3)


def test_batched_paths_match_single_paths():
    x, v = fixture(12)
    actual = score_paths(x.reshape(2, 2, 3, 4), v.reshape(2, 2, 3, 16))
    assert actual.shape == (2, 2, 3, 6)
    for i, j in product(range(2), repeat=2):
        start = 3 * (2 * i + j)
        expected = score_paths(x[start : start + 3], v[start : start + 3])
        np.testing.assert_allclose(actual[i, j], expected, rtol=0, atol=2e-12)


def test_reflected_symmetric_factors_sum_to_two():
    x, v = fixture(17)
    x[4] *= 1e6
    total = np.exp(log_factors(x, v)[:, 2:4]) + np.exp(log_factors(-x, -v)[:, 2:4])
    np.testing.assert_allclose(total, 2.0, rtol=0, atol=2e-12)


@pytest.mark.parametrize("horizon", LENGTHS)
def test_p_mixes_complete_processes(horizon):
    scores = score_paths(*fixture(horizon))
    sm, sc, p = scores[:, 2], scores[:, 3], scores[:, 4]
    expected = np.logaddexp(sm, sc) - np.log(2)
    np.testing.assert_allclose(p, expected, rtol=0, atol=2e-12)
    larger = np.maximum(sm, sc)
    assert np.all(p <= larger + 2e-12)
    assert np.all(p >= larger - np.log(2) - 2e-12)


def test_daily_sign_averaging_is_not_persistent_accumulation():
    horizon = 8
    x, v = np.ones((horizon, 4)), np.full((horizon, 16), 0.5)
    pair = patterns()[[0, -1]]
    daily_mean = np.exp(log_factors(x, v, pair)[:, 2:4]).mean(axis=-1)
    illegal, state = [], np.zeros(2)
    for day in range(1, horizon + 1):
        state = daily_mean[day - 1] * (1 + state)
        illegal.append(np.log((horizon - day) / horizon + state / horizon))
    persistent = score_paths(x, v, pair)[:, 2:4]
    np.testing.assert_allclose(illegal, 0, rtol=0, atol=2e-12)
    np.testing.assert_allclose(persistent[0], illegal[0], rtol=0, atol=2e-12)
    assert np.all(persistent[-1] > 1.0)


def test_joint_sign_enumeration_mean_and_crossing_bound():
    day_scale = np.array([1.0, 1.2, 0.9, 1.1, 1.3, 1.0])
    raw_x = np.outer(day_scale, [1.0, 1.1, 0.9, 1.05])
    raw_v = fixture(6)[1]
    signs = np.array(list(product((-1.0, 1.0), repeat=6)))[:, :, None]
    values = np.exp(score_paths(signs * raw_x, signs * raw_v)[..., 2:5])
    np.testing.assert_allclose(values.mean(axis=0), 1.0, rtol=0, atol=2e-12)
    for threshold in (1.5, 2.0):
        crossed = (values.max(axis=1) >= threshold).mean(axis=0)
        assert np.all(crossed > 0)
        assert np.all(crossed <= 1 / threshold)


@pytest.mark.parametrize("function", (log_factors, score_paths, score_oracle))
@pytest.mark.parametrize(
    ("x_shape", "v_shape", "candidate_shape"),
    (
        ((), (16,), (1, 4)),
        ((2, 3), (2, 16), (1, 4)),
        ((2, 4), (2, 15), (1, 4)),
        ((2, 4), (3, 16), (1, 4)),
        ((2, 4), (2, 16), (0, 4)),
        ((2, 4), (2, 16), (1, 3)),
        ((2, 4), (2, 16), (4,)),
    ),
)
def test_invalid_shapes_are_rejected(function, x_shape, v_shape, candidate_shape):
    with pytest.raises(ValueError):
        function(np.zeros(x_shape), np.zeros(v_shape), np.zeros(candidate_shape))


@pytest.mark.parametrize("function", (score_paths, score_oracle))
@pytest.mark.parametrize("lead", ((), (0,), (251,)))
def test_invalid_horizons_are_rejected(function, lead):
    with pytest.raises(ValueError):
        function(np.zeros(lead + (4,)), np.zeros(lead + (16,)))


def test_oracle_rejects_batches():
    with pytest.raises(ValueError):
        score_oracle(np.zeros((1, 2, 4)), np.zeros((1, 2, 16)))


@pytest.mark.parametrize("function", (log_factors, score_paths, score_oracle))
@pytest.mark.parametrize("position", range(3))
@pytest.mark.parametrize("bad", (np.nan, np.inf, -np.inf))
def test_nonfinite_inputs_are_rejected(function, position, bad):
    inputs = [np.zeros((2, 4)), np.zeros((2, 16)), np.zeros((1, 4))]
    inputs[position][0, 0] = bad
    with pytest.raises(ValueError):
        function(*inputs)
