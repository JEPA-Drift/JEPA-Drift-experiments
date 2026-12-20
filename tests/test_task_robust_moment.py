import numpy as np

from experiments.task_robust_moment import asymmetric_contamination, moment_log_factors


def test_catoni_factor_bound_and_prefix():
    values = np.array([[-3., -1., 0., 1., 3., 1e300]])
    stake = .15
    log_factors = moment_log_factors(values, stake, 1.)
    assert np.isfinite(log_factors).all()
    np.testing.assert_array_equal(log_factors[:, :3], moment_log_factors(values[:, :3], stake, 1.))
    x = stake * np.stack((values[0, :5], -values[0, :5]), axis=-1)
    upper = (1 + x + x**2 / 2) / (1 + stake**2 / 2)
    assert (np.exp(log_factors[0, :5]) <= upper + 1e-14).all()
    assert (np.exp(log_factors[0, [1, 3]]).mean(axis=0) <= 1.).all()
    variance = np.array([4., 1., 1., 1., .25, 4.])
    time_varying = moment_log_factors(values, stake, variance)
    np.testing.assert_array_equal(time_varying[:, :3], moment_log_factors(values[:, :3], stake, variance[:3]))


def test_nonzero_mean_bound_covers_each_reflected_expert():
    tolerance = .12
    values = np.array([[-1., 1.]]) + tolerance
    logs = moment_log_factors(values, .15, 1 + tolerance**2, tolerance)
    assert (np.exp(logs).mean(axis=1) <= 1.).all()


def test_asymmetric_contamination_has_centered_unit_variance():
    rng = np.random.default_rng(np.random.SeedSequence([20261220, 501, 6]))
    draws = asymmetric_contamination(rng, (250, 400))
    np.testing.assert_allclose([draws.mean(), draws.var()], [0., 1.], atol=.04)
    assert (draws**3).mean() > 2., (draws**3).mean()


def test_quadratic_envelope_matches_the_polynomial_and_stays_finite():
    values = np.array([[-3., -1., 0., 1., 3., 1e300]])
    stake, tolerance = .15, .12
    observed = moment_log_factors(values, stake, 1., mean_bound=tolerance, quadratic=True)
    x = stake * np.stack((values[0, :-1], -values[0, :-1]), axis=-1)
    expected = (1 + x + x**2 / 2) / (1 + stake * tolerance + stake**2 / 2)
    np.testing.assert_allclose(np.exp(observed[0, :-1]), expected)
    np.testing.assert_equal(np.isfinite(observed).all(), True)
    np.testing.assert_array_equal(observed[:, :3],
                                  moment_log_factors(values[:, :3], stake, 1., mean_bound=tolerance, quadratic=True))
