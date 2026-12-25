"""Kernel tests for predictable spatial location evidence."""
import numpy as np
import pytest

from experiments.pca_info_direction import gaussian_increments, page_path, predictable_direction
from experiments.pca_scale_invariant import (
    ARMS, WINDOWS, bank_paths, local_information_ratio, rolling_rms_rows, sign_increments, spatial_bank,
    spatial_rows, spatial_window, symmetric_increments)

Z = np.zeros((2, 4, 3))


def _draw(stream, shape):
    return np.random.default_rng(np.random.SeedSequence([20261225, stream])).standard_normal(shape)


def _paths(Y):
    return bank_paths(spatial_bank(Y))


def _assert_same(left, right):
    assert tuple(left) == tuple(right) == ARMS
    for arm in ARMS:
        np.testing.assert_allclose(left[arm], right[arm], rtol=0.0, atol=1e-9)


def test_spatial_rows_have_fixed_radius_and_keep_zero_rows():
    Y = _draw(1, (2, 6, 5))
    Y[1, 3] = 0.0
    rows = spatial_rows(Y)
    radius = np.linalg.norm(rows, axis=-1)
    expected = np.full((2, 6), np.sqrt(5.0))
    expected[1, 3] = 0.0
    np.testing.assert_allclose(radius, expected, rtol=1e-14, atol=0.0)
    np.testing.assert_array_equal(rows[1, 3], 0.0)
    np.testing.assert_array_equal(spatial_rows(-Y), -rows)


def test_spatial_rows_are_stable_for_huge_and_tiny_coordinates():
    base = np.array([0.75, -1.0, 0.0])
    Y = np.stack([np.ldexp(base, power) for power in (1023, 0, -600, -1040)])[None]
    expected = np.sqrt(3.0) * np.array([0.6, -0.8, 0.0])
    np.testing.assert_allclose(spatial_rows(Y), np.broadcast_to(expected, Y.shape), rtol=1e-14, atol=0.0)
    smallest = np.array([[[np.nextafter(0.0, 1.0), 0.0, 0.0]]])
    np.testing.assert_allclose(spatial_rows(smallest), [[[np.sqrt(3.0), 0.0, 0.0]]], rtol=1e-14, atol=0.0)
    mixed = np.array([[[1e300, 1e-300, 0.0]]])
    np.testing.assert_allclose(spatial_rows(mixed), [[[np.sqrt(3.0), 0.0, 0.0]]], rtol=1e-14, atol=0.0)


def test_window_and_bank_match_direct_formulas():
    Y = _draw(2, (3, 80, 5)) + 0.4
    rows = np.sqrt(5.0) * Y / np.linalg.norm(Y, axis=-1, keepdims=True)
    bank = spatial_bank(Y)
    paths = bank_paths(bank)
    for index, window in enumerate(WINDOWS):
        directions, increments = spatial_window(Y, window)
        js, mean = (predictable_direction(rows, window, name) for name in ("JS", "MEAN"))
        u = np.einsum("bhk,bhk->bh", js, rows)
        expected = {
            "SPATIAL_JS_GAUSS": gaussian_increments(rows, js),
            "SPATIAL_MEAN_GAUSS": gaussian_increments(rows, mean),
            "SPATIAL_JS_SYM": np.log1p(np.tanh(u)),
            "SPATIAL_SIGN_BET": np.log(np.where(u > 0.0, 1.5, np.where(u < 0.0, 0.5, 1.0))),
        }
        np.testing.assert_allclose(directions["JS"], js, rtol=0.0, atol=1e-11)
        np.testing.assert_allclose(directions["MEAN"], mean, rtol=0.0, atol=1e-11)
        _assert_same(increments, expected)
        for arm in ARMS:
            np.testing.assert_array_equal(bank[arm][index], increments[arm])
            np.testing.assert_array_equal(paths[arm][index], page_path(increments[arm], 65))
            assert not paths[arm][index][:, :64].any()


def test_paths_are_invariant_to_positive_row_scaling_about_the_exact_center():
    Y = _draw(3, (3, 100, 6)) + 0.3
    scales = np.exp(3.0 * _draw(4, (3, 100, 1)))
    reference = _paths(Y)
    _assert_same(_paths(scales * Y), reference)
    assert all(reference[arm].max() > 0.0 for arm in ARMS)


def test_scale_changes_reduce_to_clean_shifts_on_common_paths():
    noise, delta = _draw(5, (3, 120, 20)), np.full(20, 0.3)
    active = (np.arange(120) >= 80)[:, None]
    half, full = (_paths(noise + active * shift) for shift in (0.5 * delta, delta))
    fixed_delta = _paths(np.where(active, 2.0 * noise + delta, noise))
    fixed_snr = _paths(np.where(active, 2.0 * (noise + delta), noise))
    _assert_same(fixed_delta, half)
    _assert_same(fixed_snr, full)
    for arm in ARMS:
        assert full[arm].max() > 0.0
        assert np.abs(full[arm] - half[arm]).max() > 1e-3


def test_center_error_breaks_row_scaling_invariance():
    centered, error = _draw(6, (3, 100, 5)), np.ones(5)
    _assert_same(_paths(8.0 * centered), _paths(centered))
    clean, scaled = _paths(centered + error), _paths(8.0 * centered + error)
    for arm in ARMS:
        assert (np.abs(clean[arm] - scaled[arm]).max(axis=(1, 2)) > 0.5).all()


def test_zero_rows_give_no_evidence():
    silent = spatial_bank(np.zeros((2, 70, 4)))
    for arm, paths in bank_paths(silent).items():
        assert not silent[arm].any()
        assert not paths.any()
    Y = _draw(7, (2, 40, 4)) + 1.0
    Y[:, 30] = 0.0
    directions, increments = spatial_window(Y, 16)
    assert directions["JS"][:, 30].any(axis=-1).all()
    for arm in ("SPATIAL_JS_SYM", "SPATIAL_SIGN_BET"):
        np.testing.assert_array_equal(increments[arm][:, 30], 0.0)
    penalty = -0.5 * np.sum(directions["JS"][:, 30] ** 2, axis=-1)
    np.testing.assert_allclose(increments["SPATIAL_JS_GAUSS"][:, 30], penalty, rtol=1e-12, atol=0.0)


@pytest.mark.parametrize("window", WINDOWS)
def test_directions_and_increments_ignore_same_day_and_future_rows(window):
    Y = _draw(8, (2, 90, 4)) + 1.0
    changed = Y.copy()
    changed[:, 70:] *= -3.0
    (before, old), (after, new) = spatial_window(Y, window), spatial_window(changed, window)
    for name in ("JS", "MEAN"):
        np.testing.assert_array_equal(after[name][:, :71], before[name][:, :71])
        assert (np.abs(after[name][:, 71] - before[name][:, 71]).max(axis=-1) > 1e-3).all()
    for arm in ARMS:
        np.testing.assert_array_equal(new[arm][:, :70], old[arm][:, :70])


def test_rms_state_ignores_same_day_and_future_rows():
    Y = _draw(9, (2, 90, 4))
    changed = Y.copy()
    changed[:, 70:] *= 100.0
    (rows, scale), (new_rows, new_scale) = (rolling_rms_rows(value, 1.0, floor=1e-12) for value in (Y, changed))
    np.testing.assert_array_equal(new_scale[:, :71], scale[:, :71])
    np.testing.assert_array_equal(new_rows[:, :70], rows[:, :70])
    np.testing.assert_allclose(new_rows[:, 70], 100.0 * rows[:, 70], rtol=1e-12, atol=0.0)
    assert (new_scale[:, 71] > scale[:, 71]).all()


@pytest.mark.parametrize("fit", [2.0, np.array([0.5, 3.0])])
def test_rms_matches_fit_padded_history(fit):
    Y = _draw(10, (2, 9, 3))
    rows, scale = rolling_rms_rows(Y, fit, floor=1e-12, window=4)
    for t in range(9):
        past = Y[:, max(0, t - 4):t]
        expected = ((past ** 2).sum(axis=(1, 2)) / 3.0 + (4 - past.shape[1]) * fit) / 4.0
        np.testing.assert_allclose(scale[:, t] ** 2, expected, rtol=1e-12, atol=0.0)
    np.testing.assert_allclose(rows * scale[:, :, None], Y, rtol=1e-12, atol=0.0)


def test_rms_floor_and_recovery_after_a_huge_row():
    rows, scale = rolling_rms_rows(np.zeros((1, 4, 3)), 1.0, floor=0.25, window=2)
    np.testing.assert_allclose(scale, [[1.0, np.sqrt(0.5), 0.5, 0.5]], rtol=1e-14, atol=0.0)
    assert not rows.any()
    Y = np.ones((1, 6, 3))
    Y[:, 1] = 1e12
    np.testing.assert_allclose(rolling_rms_rows(Y, 1.0, floor=1e-12, window=2)[1][:, 4:], 1.0, rtol=1e-14)


def test_paired_rows_have_unit_mean_for_arbitrary_predictable_projections():
    Y = _draw(11, (3, 90, 5)) + 1.0
    theta = 3.0 * _draw(12, Y.shape)
    plus, minus = (np.sum(theta * spatial_rows(value), axis=-1) for value in (Y, -Y))
    for kernel in (symmetric_increments, sign_increments):
        pair = 0.5 * (np.exp(kernel(plus)) + np.exp(kernel(minus)))
        np.testing.assert_allclose(pair, 1.0, rtol=0.0, atol=1e-12)
    reflected = Y.copy()
    reflected[:, 80] *= -1.0
    left, right = spatial_bank(Y), spatial_bank(reflected)
    for arm in ("SPATIAL_JS_SYM", "SPATIAL_SIGN_BET"):
        assert left[arm][:, :, 80].all()
        pair = 0.5 * (np.exp(left[arm][:, :, 80]) + np.exp(right[arm][:, :, 80]))
        np.testing.assert_allclose(pair, 1.0, rtol=0.0, atol=1e-12)


def test_mean_zero_skewed_rows_are_not_exact():
    atoms, weights = np.array([[[2.0, 0.0, 0.0]], [[-1.0, 0.0, 0.0]]]), np.array([1.0, 2.0]) / 3.0
    np.testing.assert_allclose(weights @ atoms[:, 0], 0.0, rtol=0.0, atol=1e-15)
    u = spatial_rows(atoms)[:, 0] @ np.array([-0.5, 0.0, 0.0])
    symmetric, sign = (weights @ np.exp(kernel(u)) for kernel in (symmetric_increments, sign_increments))
    np.testing.assert_allclose(symmetric, 1.0 + np.tanh(0.5 * np.sqrt(3.0)) / 3.0, rtol=1e-12)
    np.testing.assert_allclose(sign, 7.0 / 6.0, rtol=1e-12)


def test_gaussian_working_score_is_not_normalized_on_spatial_rows():
    increments = gaussian_increments(spatial_rows(np.array([[[0.3]], [[-0.3]]])), np.array([0.8]))
    np.testing.assert_allclose(np.exp(increments).mean(), np.cosh(0.8) * np.exp(-0.32), rtol=1e-12)
    assert np.exp(increments).mean() < 0.98


def test_evidence_limits():
    largest = np.finfo(np.float64).max
    actual = symmetric_increments(np.array([0.0, 400.0, -400.0, largest]))
    np.testing.assert_allclose(actual, np.log(2.0) + np.array([-np.log(2.0), 0.0, -800.0, 0.0]), rtol=0.0, atol=1e-12)
    assert np.isfinite(symmetric_increments(np.array([-largest, -1e300]))).all()
    signs = sign_increments(np.array([-largest, -0.0, 0.0, np.nextafter(0.0, 1.0)]))
    np.testing.assert_allclose(signs, [np.log(0.5), 0.0, 0.0, np.log(1.5)], rtol=1e-14, atol=0.0)


def test_local_information_ratio_values():
    np.testing.assert_allclose(local_information_ratio(1), 2.0 / np.pi, rtol=1e-12)
    np.testing.assert_allclose(local_information_ratio(2), np.pi / 4.0, rtol=1e-12)
    np.testing.assert_allclose(local_information_ratio(20), 0.975320, rtol=0.0, atol=1e-6)
    np.testing.assert_allclose(local_information_ratio(97), 0.994859, rtol=0.0, atol=1e-6)
