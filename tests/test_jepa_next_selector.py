import numpy as np

from experiments.jepa_cond.next_selector import selector_masks


def test_equal_rank_masks_keep_a_stable_frame_and_are_predictable():
    values = np.zeros((2, 8, 5))
    values[:, 3:5, 1] = 4.
    values[:, 3:5, 3] = 3.
    fixed, adaptive = selector_masks(values, rank=2, window=2)
    np.testing.assert_array_equal(adaptive[:, :4], fixed[:, :4])
    np.testing.assert_array_equal(adaptive.sum(-1), fixed.sum(-1))
    np.testing.assert_array_equal(adaptive[0, 4], [False, True, False, True, False])
    shifted = values.copy()
    shifted[:, 5:] += 100 * np.arange(5)
    np.testing.assert_array_equal(selector_masks(shifted, rank=2, window=2)[1][:, :6], adaptive[:, :6])
