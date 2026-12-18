from importlib.util import find_spec

import numpy as np


def test_ewma_uses_past_innovations_and_starts_from_the_training_covariance():
    assert find_spec('experiments.jepa_cond.forecasts'), 'The causal covariance forecasts module is missing'
    from experiments.jepa_cond.forecasts import ewma_covariance

    covariance = np.array([[2., .4], [.4, 1.]])
    e = np.array([[[3., -2.], [1., 5.], [2., 4.]]])
    forecasts = ewma_covariance(e, covariance)
    np.testing.assert_array_equal(forecasts[0, 0], covariance)
    np.testing.assert_allclose(forecasts[0, 1], [[2.42, .016], [.016, 1.18]])
    changed = e.copy()
    changed[:, 1:] += 20
    np.testing.assert_array_equal(ewma_covariance(changed, covariance)[:, :2], forecasts[:, :2])


def test_training_basis_and_factor_forecasts_are_spd_and_causal():
    assert find_spec('experiments.jepa_cond.forecasts'), 'The causal covariance forecasts module is missing'
    from experiments.jepa_cond.forecasts import CommonFit, FactorGarch

    rng = np.random.default_rng(np.random.SeedSequence(8))
    train = rng.standard_normal((5, 48, 20))
    train[:, 1:] += .3 * train[:, :-1]
    common = CommonFit.fit(train, 'F2_SBOOT_SYNTH')
    gram = common.basis.T @ np.linalg.solve(common.covariance, common.basis)
    np.testing.assert_allclose(gram, np.eye(8), atol=1e-12)
    train_e = common.residual(train)
    factor = FactorGarch.fit(train_e)
    forecast = factor.forecast(train_e[:1, :8])
    perturbed = train_e[:1, :8].copy()
    perturbed[:, 4:] += 25
    np.testing.assert_array_equal(factor.forecast(perturbed)[:, :5], forecast[:, :5])
    assert np.min(np.linalg.eigvalsh(forecast)) > 0
    np.testing.assert_array_equal(common.residual(train)[:, :1], common.residual(np.concatenate((train[:, :1], train[:, 1:] * 2), axis=1))[:, :1])
