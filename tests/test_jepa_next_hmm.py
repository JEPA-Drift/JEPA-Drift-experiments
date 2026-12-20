from itertools import product

import numpy as np
from scipy.stats import multivariate_normal, multivariate_t

from experiments.jepa_cond import next_hmm as hm
from experiments.jepa_cond.next_emissions import (
    full_emission_covariances, full_emission_filter, full_emission_forecast, full_emission_log_density,
)


def test_hmm_filters_from_observed_past_and_restarts_each_trajectory():
    rng = np.random.default_rng(0)
    static = np.diag([4., 3., 2., 1.])
    scales = np.array([[.5, .8], [3., 1.5]])
    states = np.array([np.diag(static.diagonal() * row.repeat(2)) for row in scales])
    model = hm.HmmBaseline(static, [.7, .3], [[.9, .1], [.2, .8]], scales, 'GIVEN', {}, {})
    innovation = rng.normal(size=(2, 4, 4))
    predicted = model.predictive(innovation)
    for path, day in product(range(2), range(4)):
        weights = np.zeros(2)
        for candidate in product(range(2), repeat=day + 1):
            log_weight = np.log(model.initial[candidate[0]])
            log_weight += sum(np.log(model.transition[i, j]) for i, j in zip(candidate, candidate[1:]))
            log_weight += sum(multivariate_normal.logpdf(innovation[path, t], cov=states[s])
                              for t, s in enumerate(candidate[:-1]))
            weights[candidate[-1]] += np.exp(log_weight)
        np.testing.assert_allclose(predicted[path, day], weights / weights.sum(), rtol=1e-10)
    changed = innovation.copy()
    changed[0, 2] += 30.
    after = model.predictive(changed)
    np.testing.assert_array_equal(after[0, :3], predicted[0, :3])
    np.testing.assert_array_equal(after[1], predicted[1])
    assert not np.allclose(after[0, 3], predicted[0, 3])
    sigma = np.where((np.arange(120) // 15) % 2, 2., .5)
    train = sigma[:, None] * (rng.normal(size=(3, 120, 4)) * np.sqrt(static.diagonal()))
    fitted = hm.fit_hmm(train, static)
    assert tuple(fitted.nll_by_init) == hm.INITS
    assert fitted.nll_by_init[fitted.init] == min(fitted.nll_by_init.values())
    assert fitted.scales[0].max() < 1 < fitted.scales[1].min()
    np.testing.assert_allclose(fitted.transition.sum(axis=1), 1.)
    np.linalg.cholesky(fitted.forecast(train))


def test_full_emissions_fit_spd_matrices_and_filter_without_lookahead():
    rng = np.random.default_rng(42)
    static = np.eye(4)
    grouped = hm.HmmBaseline(static, [.5, .5], [[.95, .05], [.05, .95]], [[.5, .5], [2., 2.]], 'GIVEN', {}, {})
    train = rng.normal(size=(8, 120, 4))
    train[:, 60:] *= 2.
    train[..., 1] += .5 * train[..., 0]
    states = full_emission_covariances(train, grouped)
    assert np.min(np.linalg.eigvalsh(states)) > 0
    assert np.all(states[:, 0, 1] > .1)
    forecast = full_emission_forecast(grouped, states)
    path = train[:1, :6]
    covariances = forecast(path)
    posterior = np.empty(2)
    for k in range(2):
        posterior[k] = .5 * multivariate_normal.pdf(path[0, 0], cov=states[k])
    predictive = (posterior / posterior.sum()) @ grouped.transition
    np.testing.assert_allclose(covariances[0, 0], states.mean(axis=0))
    np.testing.assert_allclose(covariances[0, 1], np.einsum('k,kij->ij', predictive, states))
    changed = path.copy()
    changed[0, 3:] *= 50.
    np.testing.assert_allclose(forecast(changed)[0, :4], covariances[0, :4])


def test_student_emissions_match_density_and_keep_predictable_state():
    static = np.eye(4)
    grouped = hm.HmmBaseline(static, [.6, .4], [[.9, .1], [.2, .8]], [[.5, .5], [2., 2.]], 'GIVEN', {}, {})
    states = np.stack((.5 * static, 2 * static))
    innovation = np.arange(12, dtype=float).reshape(1, 3, 4) / 5
    predict = full_emission_filter(grouped, states, nu=7.)
    prior = predict(innovation)
    densities = np.array([multivariate_t.pdf(innovation[0, 0], shape=state * (5 / 7), df=7)
                          for state in states])
    np.testing.assert_allclose(np.exp(full_emission_log_density(states, nu=7.)(innovation)[0, 0]), densities)
    gaussian = [multivariate_normal.logpdf(innovation[0, 0], cov=state) for state in states]
    np.testing.assert_allclose(full_emission_log_density(states)(innovation)[0, 0], gaussian)
    weights = grouped.initial * densities
    np.testing.assert_allclose(prior[0, 1], (weights / weights.sum()) @ grouped.transition)
    changed = innovation.copy()
    changed[:, 1] *= 100
    np.testing.assert_array_equal(prior[:, :2], predict(changed)[:, :2])
