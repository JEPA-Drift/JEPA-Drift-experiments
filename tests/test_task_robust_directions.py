import numpy as np
import pytest

from experiments.task_robust_directions import BLOCK_SIZE, _draw, directional_banks, preconditioned_directions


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
