import numpy as np
import pytest

from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors


def _rademacher(days, directions):
    bits = (np.arange(2 ** (days * directions))[:, None] >> np.arange(days * directions)) & 1
    return (2. * bits - 1).reshape(-1, days, directions)


def test_all_fair_rademacher_paths_keep_mixture_wealth_one_each_day():
    x = _rademacher(4, 2)
    scaled, directional = predictable_projections(x, decay=.8)
    for projected in (x, scaled, directional, np.concatenate((scaled, directional), axis=-1)):
        for soft in (None, .7):
            wealth = np.exp(epoch_log_wealth(signed_log_factors(projected, soft=soft, stake=.4)))
            np.testing.assert_allclose(wealth.mean(axis=0), 1., rtol=1e-12)
            assert wealth[:, -1].std() > 0


def test_signed_experts_follow_direction_and_ties_are_neutral():
    a = np.array([[[1., -2.]]])
    np.testing.assert_allclose(signed_log_factors(a), np.log1p([[[.15, -.15, -.15, .15]]]))
    np.testing.assert_allclose(signed_log_factors(a, soft=.5), np.log1p(np.tanh([[[.5, -1., -.5, 1.]]])))
    zero = np.zeros((2, 5, 3))
    for soft in (None, 2.):
        np.testing.assert_array_equal(signed_log_factors(zero, soft=soft), 0.)
    np.testing.assert_allclose(epoch_log_wealth(signed_log_factors(zero)), 0., atol=1e-12)
    for sign in (1., -1.):
        assert epoch_log_wealth(signed_log_factors(np.full((1, 60, 1), sign)))[0, -1] > -np.log(.05)


def test_large_finite_projections_reach_zero_factor_without_warnings():
    with np.errstate(all='raise'):
        factors = signed_log_factors(np.array([[[1e308, -1e308]]]), soft=10.)
        wealth = epoch_log_wealth(np.array([[[-np.inf], [0.]]]))
    np.testing.assert_array_equal(factors, [[[np.log(2.), -np.inf, -np.inf, np.log(2.)]]])
    np.testing.assert_allclose(wealth, np.log([[.5, .5]]))


def test_epoch_wealth_is_causal_within_fixed_epoch_and_pathwise():
    rng = np.random.default_rng(np.random.SeedSequence(69))
    factors = signed_log_factors(rng.standard_normal((3, 20, 2)), soft=1.)
    wealth = epoch_log_wealth(factors)
    changed = factors.copy()
    changed[:, 11:] = -np.inf
    np.testing.assert_array_equal(epoch_log_wealth(changed)[:, :11], wealth[:, :11])
    np.testing.assert_array_equal(epoch_log_wealth(factors[[0, 2]]), wealth[[0, 2]])


def test_predictable_projections_are_causal_pathwise_and_sign_equivariant():
    rng = np.random.default_rng(np.random.SeedSequence(70))
    x = rng.standard_normal((3, 12, 4))
    scaled, directional = predictable_projections(x)
    flipped = x.copy()
    flipped[:, 7] *= -1
    flipped[:, 8:] = 10 * rng.standard_normal((3, 4, 4))
    for full, other in zip((scaled, directional), predictable_projections(flipped), strict=True):
        np.testing.assert_array_equal(other[:, :7], full[:, :7])
        np.testing.assert_array_equal(other[:, 7], -full[:, 7])
    for full, subset in zip((scaled, directional), predictable_projections(x[[0, 2]]), strict=True):
        np.testing.assert_array_equal(subset, full[[0, 2]])
    assert directional.shape == (3, 12, 1)
    np.testing.assert_array_equal(scaled[:, 0], x[:, 0])
    np.testing.assert_array_equal(directional[:, 0], 0.)


def test_invalid_inputs_are_rejected():
    good = np.zeros((1, 2, 1))
    for bad in (np.full((1, 2, 1), np.nan), np.full((1, 2, 1), np.inf), np.zeros((2, 1)), np.zeros((1, 0, 1))):
        for function in (signed_log_factors, predictable_projections, epoch_log_wealth):
            with pytest.raises(ValueError):
                function(bad)
    for kwargs in (dict(stake=0.), dict(stake=1.), dict(stake=True), dict(soft=0.), dict(soft=np.inf)):
        with pytest.raises(ValueError):
            signed_log_factors(good, **kwargs)
    with pytest.raises(ValueError):
        predictable_projections(good, decay=1.)
    with pytest.raises(FloatingPointError):
        predictable_projections(np.full((1, 2, 1), 1e308))
    np.testing.assert_allclose(epoch_log_wealth(np.full((1, 2, 1), -np.inf)), [[-np.log(2.), -np.inf]])
