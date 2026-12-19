from importlib.util import find_spec

import numpy as np
import pytest


def _module():
    assert find_spec('experiments.jepa_cond.night_forecasts'), 'The NIGHT C3 covariance forecasts are missing'
    from experiments.jepa_cond import night_forecasts

    return night_forecasts


def _static(p=6, seed=0):
    rng = np.random.default_rng(seed)
    a = rng.normal(size=(p, p))
    c = a @ a.T / p + .5 * np.eye(p)
    return (c + c.T) / 2


def _regime(nf, c, paths=4, days=None, seed=1, high=3.):
    days = nf.CONTEXT + 40 if days is None else days
    rng = np.random.default_rng(seed)
    sigma = np.where((np.arange(days) // 12) % 2 == 1, high, 1 / high)
    e = sigma[:, None] * (rng.normal(size=(paths, days, len(c))) @ np.linalg.cholesky(c).T)
    truth = np.broadcast_to(sigma[:, None, None] ** 2 * c, (paths, days, *c.shape)).copy()
    return e, truth


def test_shrinkage_formula_endpoints_and_ties_favor_smaller_weight():
    nf = _module()
    c, candidate = _static(), _static(seed=3)
    np.testing.assert_array_equal(nf.shrink_covariance(c, candidate, 0.), c)
    np.testing.assert_array_equal(nf.shrink_covariance(c, candidate, 1.), candidate)
    np.testing.assert_allclose(nf.shrink_covariance(c, candidate, .25), .75 * c + .25 * candidate, rtol=1e-14, atol=1e-14)
    with pytest.raises(ValueError):
        nf.shrink_covariance(c, candidate, 1.5)
    e = np.random.default_rng(2).normal(size=(3, nf.CONTEXT + 10, 6))
    summary = nf.correction_summary(e, c, 2 * c)
    assert summary == pytest.approx(dict(relative_eigenvalue_p05=2, relative_eigenvalue_p95=2,
                                         relative_eigenvalue_rms_change=1))
    for same in (c, np.broadcast_to(c, (*e.shape, 6))):
        table, weight = nf.select_shrinkage(e, c, same)
        assert tuple(table) == nf.WEIGHTS and weight == 0.
        np.testing.assert_allclose(list(table.values()), table[0.], rtol=1e-12)
    with pytest.raises(ValueError):
        nf.select_shrinkage(e[:, :nf.CONTEXT], c, c)
    with pytest.raises(ValueError):
        nf.select_shrinkage(e, c, np.broadcast_to(c, (3, 5, 6, 6)))
    with pytest.raises(ValueError):
        nf.select_baselines(e[:, :nf.CONTEXT], c)


def test_valid_qml_scores_only_context_days_and_prefers_true_dynamic_covariance():
    nf = _module()
    c = _static()
    e, truth = _regime(nf, c)
    scored = e[:, nf.CONTEXT:]
    quad = np.einsum('ntp,pq,ntq->nt', scored, np.linalg.inv(c), scored)
    expected = (.5 * (np.linalg.slogdet(c)[1] + quad)).mean()
    assert nf.valid_qml(e, c) == pytest.approx(expected, rel=1e-10)
    assert nf.valid_qml(e, np.broadcast_to(c, truth.shape)) == pytest.approx(expected, rel=1e-10)
    early = e.copy()
    early[:, :nf.CONTEXT] *= 100
    assert nf.valid_qml(early, c) == nf.valid_qml(e, c)
    assert nf.valid_qml(early, truth) == nf.valid_qml(e, truth)
    table, weight = nf.select_shrinkage(e, c, truth)
    assert weight == 1. and table[1.] < table[.5] < table[0.]
    for w, value in table.items():
        assert value == pytest.approx(nf.valid_qml(e, nf.shrink_covariance(c, truth, w)), rel=1e-12)


def test_forecasts_start_at_static_and_use_only_the_previous_day():
    nf = _module()
    c = _static()
    e = 2 * np.random.default_rng(4).normal(size=(2, 9, 6))
    decay = .97
    nu, vectors = np.linalg.eigh(c)
    nu, vectors = nu[::-1], vectors[:, ::-1]
    white = (e[:, 0] @ vectors) ** 2 / nu
    quad = np.einsum('np,pq,nq->n', e[:, 0], np.linalg.inv(c), e[:, 0])
    scale = decay + (1 - decay) * quad / 6
    top = decay + (1 - decay) * white[:, :3].mean(axis=-1)
    bottom = decay + (1 - decay) * white[:, 3:].mean(axis=-1)
    spectrum = np.where(np.arange(6) < 3, top[:, None], bottom[:, None]) * nu
    expected = {nf.SCALAR: scale[:, None, None] * c,
                nf.FULL: decay * c + (1 - decay) * e[:, 0, :, None] * e[:, 0, None, :],
                nf.GROUPED: (vectors[None] * spectrum[:, None, :]) @ vectors.T}
    for family, day_one in expected.items():
        for weight in (.25, 1.):
            forecast = nf.ewma_forecast(e, c, family, decay, weight)
            assert forecast.shape == (2, 9, 6, 6)
            np.testing.assert_array_equal(forecast[:, 0], np.broadcast_to(c, (2, 6, 6)))
            np.testing.assert_allclose(forecast[:, 1], c + weight * (day_one - c), rtol=1e-10, atol=1e-12)


def test_future_perturbations_leave_forecasts_through_the_changed_day_unchanged():
    nf = _module()
    c = _static()
    e = np.random.default_rng(5).normal(size=(3, 30, 6))
    changed = e.copy()
    changed[:, 12] *= 40
    changed[:, 20:] += 5
    for family in nf.FAMILIES:
        for weight in (.1, 1.):
            before = nf.ewma_forecast(e, c, family, .9, weight)
            after = nf.ewma_forecast(changed, c, family, .9, weight)
            np.testing.assert_allclose(after[:, :13], before[:, :13], rtol=1e-13, atol=1e-13)
            assert not np.allclose(after[:, 13], before[:, 13])


def test_zero_weight_is_the_constant_static_covariance():
    nf = _module()
    c = _static()
    e = 1e3 * np.random.default_rng(6).normal(size=(2, 15, 6))
    for family in nf.FAMILIES:
        for decay in nf.DECAYS:
            forecast = nf.ewma_forecast(e, c, family, decay, 0.)
            np.testing.assert_array_equal(forecast, np.broadcast_to(c, forecast.shape))


def test_forecasts_are_spd_with_a_scale_floor_that_preserves_initialization():
    nf = _module()
    c = _static()
    e = np.random.default_rng(7).normal(size=(2, 260, 6))
    e[:, 10:250] = 0
    e[1, 255] = 1e3
    inverse = np.linalg.inv(np.linalg.cholesky(c))
    for family in nf.FAMILIES:
        for weight in nf.WEIGHTS:
            forecast = nf.ewma_forecast(e, c, family, .9, weight)
            assert np.isfinite(forecast).all()
            np.testing.assert_allclose(forecast, forecast.swapaxes(-1, -2), rtol=1e-10, atol=1e-12)
            np.testing.assert_array_equal(forecast[:, 0], np.broadcast_to(c, (2, 6, 6)))
            spectrum = np.linalg.eigvalsh(inverse @ forecast @ inverse.T)
            assert spectrum.min() >= nf.SCALE_FLOOR * (1 - 1e-6)
            np.linalg.cholesky(forecast)
            if weight == 1.:
                assert spectrum[:, 200].min() == pytest.approx(nf.SCALE_FLOOR, rel=1e-6)
            if family == nf.GROUPED:
                tolerance = 1e-10 * np.abs(forecast).max()
                np.testing.assert_allclose(forecast @ c, c @ forecast, rtol=1e-9, atol=tolerance)


def test_select_baselines_records_grid_matches_generic_qml_and_forecasts_new_residuals():
    nf = _module()
    c = _static()
    e, _ = _regime(nf, c, paths=3, days=nf.CONTEXT + 36)
    fresh, _ = _regime(nf, c, paths=2, days=50, seed=9)
    fitted = nf.select_baselines(e, c)
    assert tuple(fitted) == nf.FAMILIES
    static_qml = nf.valid_qml(e, c)
    grid = {(d, w) for d in nf.DECAYS for w in nf.WEIGHTS}
    for family, baseline in fitted.items():
        assert set(baseline.table) == grid
        assert all(baseline.table[(d, 0.)] == static_qml for d in nf.DECAYS)
        for decay in nf.DECAYS:
            generic, _ = nf.select_shrinkage(e, c, nf.ewma_forecast(e, c, family, decay))
            np.testing.assert_allclose([baseline.table[(decay, w)] for w in nf.WEIGHTS],
                                       [generic[w] for w in nf.WEIGHTS], rtol=1e-9)
        best = min(baseline.table.values())
        assert baseline.table[(baseline.decay, baseline.weight)] == pytest.approx(best, rel=1e-12, abs=1e-12)
        pair = baseline.forecasts(fresh, (.25, 1.))
        assert tuple(pair) == (.25, 1.)
        np.testing.assert_array_equal(pair[1.], nf.ewma_forecast(fresh, c, family, baseline.decay, 1.))
        np.testing.assert_array_equal(pair[.25], nf.ewma_forecast(fresh, c, family, baseline.decay, .25))
        np.testing.assert_array_equal(baseline.forecast(fresh),
                                      nf.ewma_forecast(fresh, c, family, baseline.decay, baseline.weight))
    for family in (nf.SCALAR, nf.GROUPED):
        assert fitted[family].weight > 0 and min(fitted[family].table.values()) < static_qml


def test_f1_observed_parameter_forecast_follows_the_known_simulator_recursion():
    nf = _module()
    from experiments.jepa_fast import financial_core as legacy

    model = legacy.synthetic_model(20)
    u, lam, k = model['U'], model['lam'], len(model['factors'])
    om, al, ga, be = (np.array([f[key] for f in model['factors']]) for key in ('omega', 'alpha', 'gamma', 'beta'))
    ra, rb = model['resid']['alpha'], model['resid']['beta']
    correlation = model['factor_innov_corr'] + 1e-10 * np.eye(k)
    x = np.random.default_rng(8).normal(size=(2, 5, 20))
    x[0, 0, :k] = [1., -1., 2., -.5, 0.]
    raw = x @ u.T
    forecast = nf.f1_observed_parameter_forecast(raw)
    assert forecast.shape == (2, 5, 20, 20) and np.isfinite(forecast).all()
    np.testing.assert_array_equal(forecast, forecast.swapaxes(-1, -2))
    np.linalg.cholesky(forecast)
    stationary = om / (1 - al - ga / 2 - be)
    first = om + (al + ga * (x[:, 0, :k] < 0)) * x[:, 0, :k] ** 2 + be * stationary
    resid = (1 - ra - rb) + ra * (x[:, 0, k:] ** 2 / lam[k:]).mean(axis=-1) + rb
    for day, hf, he in ((0, np.broadcast_to(stationary, (2, k)), np.ones(2)), (1, first, resid)):
        expected = np.zeros((2, 20, 20))
        expected[:, :k, :k] = np.sqrt(hf)[:, :, None] * correlation * np.sqrt(hf)[:, None, :]
        expected[:, k:, k:] = he[:, None, None] * np.diag(lam[k:])
        np.testing.assert_allclose(u.T @ forecast[:, day] @ u, expected, rtol=1e-10, atol=1e-10)
    scale = np.linspace(.5, 2., 20)
    scaled = nf.f1_observed_parameter_forecast(raw, scale)
    np.testing.assert_allclose(scaled, forecast / np.outer(scale, scale), rtol=1e-14, atol=0)
    np.linalg.cholesky(scaled)
    changed = raw.copy()
    changed[:, 2] = 10 * raw[:, 2] - 3
    after = nf.f1_observed_parameter_forecast(changed)
    np.testing.assert_allclose(after[:, :3], forecast[:, :3], rtol=1e-13, atol=1e-13)
    assert not np.allclose(after[:, 3], forecast[:, 3])
    bad = raw.copy()
    bad[1, 4, 7] = np.inf
    for values, factor in ((bad, None), (raw[..., :6], None), (raw, scale[:6]), (raw, -scale), (raw, 0 * scale)):
        with pytest.raises(ValueError):
            nf.f1_observed_parameter_forecast(values, factor)
