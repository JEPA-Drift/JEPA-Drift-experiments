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
