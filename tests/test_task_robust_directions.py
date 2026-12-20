import numpy as np

from experiments.task_robust_directions import directional_banks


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
