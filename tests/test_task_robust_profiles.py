import numpy as np

from experiments.jepa_cond.task_robust_profiles import mean_profiles


def test_frozen_transient_and_ramp_profiles():
    profiles = mean_profiles(125)
    np.testing.assert_array_equal(profiles['ABRUPT'], np.ones(125))
    np.testing.assert_array_equal(profiles['TRANSIENT_16'], np.r_[np.ones(16), np.zeros(109)])
    np.testing.assert_array_equal(profiles['RAMP_64'][:64], np.arange(1, 65) / 64)
    np.testing.assert_array_equal(profiles['RAMP_64'][64:], np.ones(61))
