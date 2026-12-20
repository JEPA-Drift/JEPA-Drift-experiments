import numpy as np
import pytest

from experiments.task_robust_directions import (
    BLOCK_SIZE, LOW_RANK, RESIDUAL_FLOOR, RIDGE, _draw, diagonal_target_shrinkage, direction_columns,
    directional_banks, low_rank_diagonal_parts, low_rank_diagonal_shrinkage, preconditioned_directions)


def test_student_paths_use_one_positive_scale_per_day():
    gaussian = next(_draw(3, 0, 0, 1, namespace=528))
    student = next(_draw(3, 0, 0, 1, namespace=528, student=True))
    scale = student[:, :1] / gaussian[:, :1]
    np.testing.assert_array_less(0., scale)
    np.testing.assert_allclose(student, gaussian * scale)
    np.testing.assert_array_equal(student, next(_draw(3, 0, 0, 2, namespace=528, student=True)))


def test_log_mixture_is_arithmetic_and_paths_are_independent():
    rng = np.random.default_rng(np.random.SeedSequence(611))
    draws = rng.normal(size=(3, 37, 20))
    banks = directional_banks(draws)
    assert all(value.shape == (3, 5) and np.isfinite(value).all() for value in banks.values())
    expected = (np.exp(banks["RAW_FULL"]) + np.exp(banks["PAST_DIRECTION"])) / 2
    np.testing.assert_allclose(np.exp(banks["FULL_HALF_PAST_HALF"]), expected)
    isolated = directional_banks(draws[:1])
    for arm, scores in banks.items():
        np.testing.assert_array_equal(isolated[arm][0], scores[0])


def test_standardized_direction_mixture_cannot_see_future_rows():
    rng = np.random.default_rng(np.random.SeedSequence(625))
    paths = rng.normal(size=(2, 60, 20))
    changed = paths.copy()
    changed[:, 45:] *= 25
    arm = "FULL_HALF_STANDARDIZED_PAST_HALF"
    original = directional_banks(paths, standardized=True)[arm]
    altered = directional_banks(changed, standardized=True)[arm]
    np.testing.assert_array_equal(original[:, :13], altered[:, :13])


def test_covariance_direction_matches_diagonal_direction_when_state_is_diagonal():
    paths = np.array([[[1., 0.], [0., 2.], [2., 0.], [0., -3.], [1., 0.]]])
    original = preconditioned_directions(paths)
    np.testing.assert_allclose(original[..., 0], original[..., 1])
    paths[:, 3:] *= 4
    np.testing.assert_array_equal(original[:, :3], preconditioned_directions(paths)[:, :3])


def test_block_directions_reduce_to_diagonal_and_full_without_moving_default_columns():
    rng = np.random.default_rng(np.random.SeedSequence(631))
    paths = rng.normal(size=(2, 40, 6)) + .3
    default = preconditioned_directions(paths)
    singles, pairs, whole = (preconditioned_directions(paths, block=size) for size in (1, 3, 6))
    for extended in (singles, pairs, whole):
        assert extended.shape == (2, 40, 3)
        np.testing.assert_array_equal(extended[..., :2], default)
    np.testing.assert_allclose(singles[..., 2], default[..., 0], rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(whole[..., 2], default[..., 1], rtol=1e-12, atol=1e-12)
    assert not np.allclose(pairs[..., 2], default[..., 0]) and not np.allclose(pairs[..., 2], default[..., 1])


def test_block_directions_cannot_see_future_rows():
    rng = np.random.default_rng(np.random.SeedSequence(632))
    paths = rng.normal(size=(2, 30, 6))
    changed = paths.copy()
    changed[:, 20:] *= 25
    original, altered = preconditioned_directions(paths, block=3), preconditioned_directions(changed, block=3)
    np.testing.assert_array_equal(original[:, :20], altered[:, :20])
    assert not np.array_equal(original[:, 20], altered[:, 20])


def test_block_bank_keeps_matched_arms_and_rejects_unfixed_blocks():
    rng = np.random.default_rng(np.random.SeedSequence(633))
    paths = rng.normal(size=(2, 60, 6))
    arm = "FULL_HALF_BLOCK_PAST_HALF"
    banks = directional_banks(paths, covariance=True, block=3)
    default = directional_banks(paths, covariance=True)
    assert list(banks) == ["FULL_HALF_DIAGONAL_PAST_HALF", "FULL_HALF_COVARIANCE_PAST_HALF", arm]
    assert list(default) == ["RAW_FULL", "FULL_HALF_DIAGONAL_PAST_HALF", "FULL_HALF_COVARIANCE_PAST_HALF"]
    for name in banks.keys() & default.keys():
        np.testing.assert_array_equal(banks[name], default[name])
    assert banks[arm].shape == (2, 28) and np.isfinite(banks[arm]).all()
    changed = paths.copy()
    changed[:, 45:] *= 25
    altered = directional_banks(changed, covariance=True, block=3)[arm]
    np.testing.assert_array_equal(banks[arm][:, :13], altered[:, :13])
    for bad in (0, 4, 2., True):
        with pytest.raises(ValueError):
            preconditioned_directions(paths, block=bad)
    with pytest.raises(ValueError):
        directional_banks(paths, block=3)
    assert BLOCK_SIZE == 10


def _random_covariances():
    rng = np.random.default_rng(np.random.SeedSequence(641))
    samples = rng.normal(size=(4, 80, 50))
    observations = rng.normal(size=(3, 50))
    deficient = observations.T @ observations / 3
    assert np.linalg.matrix_rank(deficient) == 3
    return np.swapaxes(samples, -1, -2) @ samples / 80, deficient, 1e-6 * deficient[None]


def test_regularized_matrices_are_symmetric_positive_definite_even_when_rank_deficient():
    for covariance in _random_covariances():
        for build in (diagonal_target_shrinkage, low_rank_diagonal_shrinkage):
            matrix = build(covariance)
            assert matrix.shape == covariance.shape and np.isfinite(matrix).all()
            np.testing.assert_array_equal(matrix, np.swapaxes(matrix, -1, -2))
            np.linalg.cholesky(matrix)
            assert np.linalg.eigvalsh(matrix).min() > 0


def test_regularized_directions_start_from_the_initial_state_and_ignore_later_days():
    rng = np.random.default_rng(np.random.SeedSequence(642))
    paths = rng.normal(size=(3, 30, 12)) + .2
    options = dict(block=3, diagonal_target=True, low_rank_diagonal=True)
    columns = direction_columns(**options)
    assert columns == ("DIAGONAL", "COVARIANCE", "BLOCK", "DIAGONAL_TARGET", "LOW_RANK_DIAGONAL")
    forecast = preconditioned_directions(paths, **options)
    assert forecast.shape == (3, 30, 5) and np.isfinite(forecast).all()
    covariance, mean = np.broadcast_to(np.eye(12), (3, 12, 12)), np.zeros((3, 12))
    for day in range(3):
        for column, build in (("DIAGONAL_TARGET", diagonal_target_shrinkage),
                              ("LOW_RANK_DIAGONAL", low_rank_diagonal_shrinkage)):
            direction = np.linalg.solve(build(covariance), mean[..., None])[..., 0]
            variance = (direction * mean).sum(axis=-1)
            expected = np.divide((direction * paths[:, day]).sum(axis=-1), np.sqrt(np.maximum(variance, 1e-12)),
                                 out=np.zeros(3), where=variance > 0)
            np.testing.assert_allclose(forecast[:, day, columns.index(column)], expected, rtol=1e-10, atol=0)
        covariance = .95 * covariance + .05 * paths[:, day, :, None] * paths[:, day, None, :]
        mean = .95 * mean + .05 * paths[:, day]
    np.testing.assert_array_equal(forecast[:, 0], 0.)
    for day in (0, 7, 20):
        changed = paths.copy()
        changed[:, day + 1] = 25 * rng.normal(size=(3, 12))
        altered = preconditioned_directions(changed, **options)
        np.testing.assert_array_equal(forecast[:, :day + 1], altered[:, :day + 1])
        assert not np.array_equal(forecast[:, day + 1], altered[:, day + 1])


def test_low_rank_diagonal_is_fixed_rank_eigen_part_plus_positive_residual_diagonal():
    assert (LOW_RANK, RIDGE, RESIDUAL_FLOOR) == (5, 1e-8, 1e-3)
    rng = np.random.default_rng(np.random.SeedSequence(643))
    samples = rng.normal(size=(40, 12)) * np.linspace(.5, 3., 12)
    covariance = samples.T @ samples / 40
    low, residual, ridge = low_rank_diagonal_parts(covariance)
    np.testing.assert_array_equal(low_rank_diagonal_shrinkage(covariance), low + np.diag(residual) + ridge * np.eye(12))
    np.testing.assert_allclose(ridge, RIDGE * np.trace(covariance) / 12, rtol=1e-14)
    values, vectors = np.linalg.eigh(covariance)
    reference = vectors[:, -5:] @ np.diag(values[-5:]) @ vectors[:, -5:].T
    np.testing.assert_allclose(low, reference, rtol=1e-10, atol=1e-12)
    assert np.linalg.matrix_rank(low) == 5
    floor = RESIDUAL_FLOOR * np.diag(covariance).mean()
    np.testing.assert_allclose(residual, np.maximum(np.diag(covariance) - np.diag(reference), floor),
                               rtol=1e-10, atol=1e-12)
    assert (residual > 0).all()
    observations = rng.normal(size=(3, 50))
    deficient = observations.T @ observations / 3
    low, residual, _ = low_rank_diagonal_parts(deficient)
    np.testing.assert_allclose(low, deficient, rtol=0, atol=1e-12)
    np.testing.assert_allclose(residual, RESIDUAL_FLOOR * np.trace(deficient) / 50, rtol=1e-12)
    assert (residual > 0).all()


def test_diagonal_target_reduces_to_its_closed_form():
    variances = np.array([.5, 2., 3.5, 1e-3, 7.])
    ridged = variances + RIDGE * variances.mean()
    matrix = diagonal_target_shrinkage(np.diag(variances))
    np.testing.assert_allclose(matrix, np.diag(ridged), rtol=1e-14, atol=0)
    mean = np.array([1., -2., .5, .25, 3.])
    np.testing.assert_allclose(np.linalg.solve(matrix, mean), mean / ridged, rtol=1e-13)
    rng = np.random.default_rng(np.random.SeedSequence(644))
    samples = rng.normal(size=(9, 6))
    covariance = samples.T @ samples / 9
    covariance = .5 * (covariance + covariance.T)
    expected = .9 * covariance + .1 * np.diag(np.diag(covariance)) + RIDGE * np.trace(covariance) / 6 * np.eye(6)
    np.testing.assert_allclose(diagonal_target_shrinkage(covariance), expected, rtol=1e-14, atol=1e-15)


def test_regularized_arms_extend_bank_keys_without_moving_matched_arms():
    rng = np.random.default_rng(np.random.SeedSequence(645))
    paths = rng.normal(size=(2, 60, 6))
    matched = ["FULL_HALF_DIAGONAL_PAST_HALF", "FULL_HALF_COVARIANCE_PAST_HALF"]
    new = ["FULL_HALF_DIAGONAL_TARGET_PAST_HALF", "FULL_HALF_LOW_RANK_DIAGONAL_PAST_HALF"]
    default = directional_banks(paths, covariance=True)
    extended = directional_banks(paths, covariance=True, diagonal_target=True, low_rank_diagonal=True)
    blocked = directional_banks(paths, covariance=True, block=3, diagonal_target=True, low_rank_diagonal=True)
    assert list(default) == ["RAW_FULL", *matched]
    assert list(extended) == ["RAW_FULL", *matched, *new]
    assert list(blocked) == [*matched, "FULL_HALF_BLOCK_PAST_HALF", *new]
    for name in default:
        np.testing.assert_array_equal(extended[name], default[name])
    for name in new:
        assert extended[name].shape == (2, 28) and np.isfinite(extended[name]).all()
        np.testing.assert_allclose(blocked[name], extended[name], rtol=1e-12)
    for flag in ("diagonal_target", "low_rank_diagonal"):
        with pytest.raises(ValueError):
            directional_banks(paths, **{flag: True})
