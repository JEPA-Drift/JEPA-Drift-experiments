from types import SimpleNamespace

import numpy as np
import pytest

from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as M
from experiments import conditional_l4_neural as N


def synthetic(n, rho, seed=0, width=C.WIDTH):
    """Contexts, outcomes, true correlations and axes of one deterministic product law."""
    rng = np.random.default_rng(seed)
    axes = np.linalg.qr(rng.standard_normal((width, 2)))[0].T
    x, e = rng.standard_normal((n, width)), rng.standard_normal((n, 2))
    r = C.null_correlation(x, 'nonlinear', rho, axes)
    return x, np.stack([e[:, 0], r * e[:, 0] + np.sqrt(1 - r * r) * e[:, 1]], -1), r, axes


@pytest.mark.parametrize('width', (8, 32))
def test_gradient_matches_central_differences(width):
    x, y, _, _ = synthetic(256, .6, width=width)
    theta = M.spectral_start(x, y)
    numeric = [(M.objective(theta + step, x, y)[0] - M.objective(theta - step, x, y)[0]) / 2e-6
               for step in 1e-6 * np.eye(len(theta))]
    np.testing.assert_allclose(M.objective(theta, x, y)[1], numeric, atol=1e-7)


@pytest.mark.parametrize('rho', (.6, -.6))
def test_recovery_of_a_known_product_law(rho):
    x, y, r, axes = synthetic(12288, rho)
    predict, weights, record = M.fit_matched(x[:8192], y[:8192])
    fitted = N.recovery(weights['fitted'], axes)
    assert fitted['subspace_error'] < .2 and fitted['worst_axis_cosine'] > .95
    assert record['final_objective'] < record['start_objective'] and record['parameter_count'] == 17
    y, r, forecast = y[8192:], r[8192:], predict(x[8192:])
    assert (np.sign(forecast) == np.sign(r)).mean() > .9
    gain, oracle = (C.qml(y, 0 * r) - C.qml(y, v) for v in (forecast, r))
    assert gain.mean() > .5 * oracle.mean()


def test_wide_fit_infers_the_context_width():
    x, y, _, axes = synthetic(8192, .6, width=32)
    _, weights, record = M.fit_matched(x, y)
    assert weights['fitted'].shape == (2, 32) and record['parameter_count'] == 65
    assert N.recovery(weights['fitted'], axes)['subspace_error'] < .5


def test_forecasts_are_finite_bounded_and_shape_preserving():
    x, y, _, _ = synthetic(128, .999)
    predict, _, _ = M.fit_matched(x, y)
    for shape in ((), (5,), (2, 3)):
        for scale in (0., 1., 1e6):
            r = predict(scale * np.random.default_rng(1).standard_normal((*shape, C.WIDTH)))
            assert r.shape == shape and np.isfinite(r).all() and np.abs(r).max() <= C.R_MAX
    with pytest.raises(ValueError, match='finite'):
        M.fit_matched(x, np.full_like(y, np.nan))


def test_eigenvector_signs_do_not_change_the_start(monkeypatch):
    x, y, _, _ = synthetic(512, .6)
    expected, eigh = M.correlation(M.spectral_start(x, y), x), np.linalg.eigh
    for signs in ((1, -1), (-1, 1), (-1, -1)):
        flip = np.array([signs[0], *[1] * (C.WIDTH - 2), signs[1]])
        monkeypatch.setattr(np.linalg, 'eigh', lambda a: (eigh(a)[0], eigh(a)[1] * flip))
        np.testing.assert_allclose(M.correlation(M.spectral_start(x, y), x), expected, atol=1e-12)


def test_unusable_optimizer_result_falls_back_to_the_start(monkeypatch):
    x, y, _, _ = synthetic(256, .6)
    bad = SimpleNamespace(x=np.full(M.PARAMETER_COUNT, np.nan), fun=np.nan, success=False, nit=0, nfev=1)
    monkeypatch.setattr(M, 'minimize', lambda *args, **kwargs: bad)
    predict, weights, record = M.fit_matched(x, y)
    assert record['status'] == 'SPECTRAL_START_FALLBACK' and not record['converged']
    assert record['final_objective'] == record['start_objective']
    np.testing.assert_array_equal(weights['fitted'], weights['start'])
    np.testing.assert_array_equal(predict(x), M.correlation(M.spectral_start(x, y), x))
