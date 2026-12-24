"""Kernel tests for predictable PCA directions, Gaussian increments and Page paths."""
import numpy as np
import pytest

from experiments.pca_info_direction import first_hit, gaussian_increments, page_path, predictable_direction
from experiments.pca_info_online import online_masks

COST = 1.0 + 0.5 * np.arange(1, 5)
ARMS = [("MEAN", {}), ("JS", {}), ("SOFT", {"multiplier": 0.5}), ("SOFT", {"multiplier": 1.0}),
        ("INFO", {"cost": COST})]
PRECISION = np.linalg.inv(np.array([[1.5, 0.4, 0.0], [0.4, 1.0, -0.2], [0.0, -0.2, 0.8]]))
Z = np.zeros((2, 4, 3))


def _draw(stream, shape):
    return np.random.default_rng(np.random.SeedSequence([20261224, stream])).standard_normal(shape)


@pytest.mark.parametrize("estimator, options", ARMS)
def test_same_day_and_future_rows_are_unused(estimator, options):
    Y = _draw(1, (2, 12, 4))
    shifted = Y.copy()
    shifted[:, 5] += 50.0
    before = predictable_direction(Y, 3, estimator, **options)
    after = predictable_direction(shifted, 3, estimator, **options)
    np.testing.assert_array_equal(after[:, :6], before[:, :6])
    assert (np.abs(after[:, 6:9] - before[:, 6:9]).max(axis=-1) > 1.0).all()
    np.testing.assert_allclose(after[:, 9:], before[:, 9:], rtol=0.0, atol=1e-10)


@pytest.mark.parametrize("window", [1, 3, 20])
def test_window_indexing_matches_direct_formulas(window):
    Y = _draw(2, (3, 8, 4)) + 0.5
    mean, js = (predictable_direction(Y, window, name) for name in ("MEAN", "JS"))
    soft = predictable_direction(Y, window, "SOFT", multiplier=0.5)
    for theta in (mean, js, soft):
        np.testing.assert_array_equal(theta[:, 0], 0.0)
    for t in range(1, 8):
        past = Y[:, max(0, t - window):t]
        m, direct = past.shape[1], past.mean(axis=1)
        shrink = np.maximum(0.0, 1.0 - 2.0 / (m * (direct ** 2).sum(axis=1, keepdims=True)))
        threshold = 0.5 * np.sqrt(2.0 * np.log(4) / m)
        clipped = direct - np.clip(direct, -threshold, threshold)
        np.testing.assert_allclose(mean[:, t], direct, rtol=0.0, atol=1e-12)
        np.testing.assert_allclose(js[:, t], shrink * direct, rtol=0.0, atol=1e-12)
        np.testing.assert_allclose(soft[:, t], clipped, rtol=0.0, atol=1e-12)


def test_info_support_agrees_with_online_masks():
    Y = _draw(3, (3, 10, 4))
    theta = predictable_direction(Y, 4, "INFO", cost=COST)
    mask = online_masks(Y, 4, COST, "INFO")
    np.testing.assert_array_equal(theta[:, 1:] != 0.0, mask[:, 1:])
    np.testing.assert_array_equal(theta[:, 1:], np.where(mask, predictable_direction(Y, 4, "MEAN"), 0.0)[:, 1:])
    assert not theta[:, 0].any()


@pytest.mark.parametrize("K", [1, 2])
def test_js_low_dimension_falls_back_to_mean(K):
    Y = _draw(4, (2, 6, K))
    np.testing.assert_array_equal(predictable_direction(Y, 3, "JS"), predictable_direction(Y, 3, "MEAN"))


@pytest.mark.parametrize("cap", [None, 0.4])
@pytest.mark.parametrize("estimator, options", ARMS)
def test_zero_stability_oddness_and_shared_cap(estimator, options, cap):
    Y = _draw(5, (2, 9, 4)) + 2.0
    theta = predictable_direction(Y, 3, estimator, cap=cap, **options)
    mirrored = predictable_direction(-Y, 3, estimator, cap=cap, **options)
    np.testing.assert_array_equal(mirrored, -theta)
    np.testing.assert_array_equal(gaussian_increments(-Y, mirrored), gaussian_increments(Y, theta))
    assert not predictable_direction(np.zeros_like(Y), 3, estimator, cap=cap, **options).any()
    raw = predictable_direction(Y, 3, estimator, **options)
    radius = np.linalg.norm(raw, axis=-1, keepdims=True)
    expected = raw if cap is None else raw * np.minimum(1.0, cap / np.maximum(radius, 1e-300))
    np.testing.assert_allclose(theta, expected, rtol=1e-12, atol=0.0)
    assert cap is None or (radius > cap).any()


def test_increments_match_gaussian_log_likelihood_ratio():
    Y, path = _draw(6, (2, 4, 3)), _draw(7, (2, 4, 3))
    center = np.array([0.3, -0.1, 0.2])
    for theta in (np.array([0.5, -0.4, 0.2]), path[:1, :1], path):
        for options in ({}, {"precision": PRECISION, "center": center}):
            P, x = options.get("precision", np.eye(3)), Y - options.get("center", 0.0)
            null, shifted = (np.einsum("bhi,ij,bhj->bh", r, P, r) for r in (x, x - theta))
            actual = gaussian_increments(Y, theta, **options)
            np.testing.assert_allclose(actual, 0.5 * (null - shifted), rtol=0.0, atol=1e-12)


def test_unit_null_mean_and_drift_identity():
    nodes, weights = np.polynomial.hermite_e.hermegauss(40)
    increments = gaussian_increments(nodes[:, None, None], np.array([0.8]))
    np.testing.assert_allclose(weights @ np.exp(increments[:, 0]) / weights.sum(), 1.0, rtol=1e-12)
    truth, theta = np.array([0.6, -0.3, 0.1]), _draw(8, (2, 5, 3))
    expected = 0.5 * (truth @ truth) - 0.5 * ((theta - truth) ** 2).sum(axis=-1)
    drift = gaussian_increments(np.broadcast_to(truth, theta.shape), theta)
    np.testing.assert_allclose(drift, expected, rtol=0.0, atol=1e-12)


def test_page_recursion_start_and_no_onset_reset():
    increments = np.array([[9.0, 9.0, 1.0, -2.0, 0.5, 0.5, -0.25]])
    np.testing.assert_array_equal(page_path(increments, 3), [[0.0, 0.0, 1.0, 0.0, 0.5, 1.0, 0.75]])
    shifted = np.array([[0.0, 0.0, 1.0, 1.0, 1.0, 1.0]])
    shifted[:, 4:] += 2.0
    np.testing.assert_array_equal(page_path(shifted, 3), [[0.0, 0.0, 1.0, 2.0, 5.0, 8.0]])


def test_first_hit_is_strict_and_ignores_the_prefix():
    path = np.array([[5.0, 5.0, 1.0, 2.0], [5.0, 5.0, 1.0, 1.0], [0.0, 0.0, 3.0, 0.0]])
    np.testing.assert_array_equal(first_hit(path, 1.0, 3), [4, -1, 3])
    np.testing.assert_array_equal(first_hit(path, 1.0, 1), [1, 1, 3])


def test_default_start_scores_day_65_from_days_1_to_64():
    Y = _draw(9, (2, 70, 3)) + 1.0
    theta = predictable_direction(Y, 64, "MEAN")
    increments = gaussian_increments(Y, theta)
    path = page_path(increments)
    np.testing.assert_allclose(theta[:, 64], Y[:, :64].mean(axis=1), rtol=0.0, atol=1e-12)
    assert not path[:, :64].any()
    np.testing.assert_array_equal(path[:, 64], np.maximum(0.0, increments[:, 64]))
    np.testing.assert_array_equal(first_hit(np.ones((2, 70)), 0.5), [65, 65])


@pytest.mark.parametrize("call", [
    lambda: predictable_direction(np.full((1, 2, 3), np.nan), 2, "MEAN"),
    lambda: predictable_direction(Z[0], 2, "MEAN"),
    lambda: predictable_direction(Z[:0], 2, "MEAN"),
    lambda: predictable_direction(Z.astype(complex), 2, "MEAN"),
    lambda: predictable_direction(Z, 0, "MEAN"),
    lambda: predictable_direction(Z, True, "MEAN"),
    lambda: predictable_direction(Z, 2, "OTHER"),
    lambda: predictable_direction(Z, 2, "SOFT"),
    lambda: predictable_direction(Z, 2, "SOFT", multiplier=-1.0),
    lambda: predictable_direction(Z, 2, "INFO"),
    lambda: predictable_direction(Z, 2, "INFO", cost=COST),
    lambda: predictable_direction(Z, 2, "MEAN", cap=0.0),
    lambda: predictable_direction(Z, 2, "MEAN", cap=np.inf),
    lambda: gaussian_increments(Z, np.zeros(2)),
    lambda: gaussian_increments(Z, np.zeros((4, 3))),
    lambda: gaussian_increments(Z, np.zeros((2, 3, 3))),
    lambda: gaussian_increments(Z, np.zeros(3), precision=np.triu(np.ones((3, 3)))),
    lambda: gaussian_increments(Z, np.zeros(3), precision=-np.eye(3)),
    lambda: gaussian_increments(Z, np.zeros(3), center=np.zeros(2)),
    lambda: page_path(np.array([[0.0, np.nan]]), 1),
    lambda: page_path(np.zeros(4), 1),
    lambda: page_path(np.zeros((1, 4)), 0),
    lambda: page_path(np.zeros((1, 4)), 5),
    lambda: first_hit(np.array([[0.0, np.inf]]), 1.0, 1),
    lambda: first_hit(np.zeros((1, 4)), np.nan, 1),
])
def test_invalid_inputs_are_rejected(call):
    with pytest.raises(ValueError):
        call()
