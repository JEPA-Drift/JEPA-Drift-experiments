from itertools import product

import numpy as np
from scipy.stats import multivariate_normal

from experiments.jepa_cond import next_hmm as hm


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
