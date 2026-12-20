import numpy as np

from experiments.jepa_cond.robust_signed import epoch_log_wealth, log_sr_wealth
from experiments.jepa_cond.task_robust_profiles import match_energy, mean_profiles
from experiments.jepa_cond.task_robust_sr import fixed_window_scores


def test_frozen_transient_and_ramp_profiles():
    profiles = mean_profiles(125)
    np.testing.assert_array_equal(profiles['ABRUPT'], np.ones(125))
    np.testing.assert_array_equal(profiles['TRANSIENT_16'], np.r_[np.ones(16), np.zeros(109)])
    np.testing.assert_array_equal(profiles['RAMP_64'][:64], np.arange(1, 65) / 64)
    np.testing.assert_array_equal(profiles['RAMP_64'][64:], np.ones(61))


def test_energy_match_uses_only_the_detection_window():
    horizon = 125
    for envelope in mean_profiles(200).values():
        normalized = match_energy(envelope, horizon)
        np.testing.assert_allclose(np.square(normalized[:horizon]).sum(), horizon)
        np.testing.assert_allclose(normalized[:horizon], match_energy(envelope[:horizon], horizon))
        np.testing.assert_array_equal(normalized == 0, envelope == 0)


def test_stopped_accounts_keep_finished_wealth_in_the_epoch_average():
    factors = np.array([[[1.5, .5], [2., .25], [.75, 4.], [1.1, .9]]])
    duration = 2
    expected = [(sum(np.prod(factors[0, start:min(day + 1, start + duration)], axis=0).sum()
                     for start in range(day + 1)) + (factors.shape[1] - day - 1) * factors.shape[2])
                / (factors.shape[1] * factors.shape[2]) for day in range(factors.shape[1])]
    np.testing.assert_allclose(np.exp(epoch_log_wealth(np.log(factors), duration=duration)[0]), expected)


def test_sr_averages_start_evidence_across_experts():
    factors = np.array([[[1.5, .5], [2., .25], [.75, 4.]]])
    expected = [sum(np.prod(factors[0, start:day + 1], axis=0).mean() for start in range(day + 1))
                for day in range(factors.shape[1])]
    np.testing.assert_allclose(np.exp(log_sr_wealth(np.log(factors))[0]), expected)
    short = fixed_window_scores(np.log(factors), 2)
    long = fixed_window_scores(np.log(factors), 3)
    np.testing.assert_array_equal(short['SR'], long['SR'][:, :2])
    np.testing.assert_allclose(np.exp(short['EPOCH'][0]), (np.array(expected[:2]) + [1, 0]) / 2)
