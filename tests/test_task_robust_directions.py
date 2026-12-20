import numpy as np

from experiments.task_robust_directions import _draw, directional_banks, preconditioned_directions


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
