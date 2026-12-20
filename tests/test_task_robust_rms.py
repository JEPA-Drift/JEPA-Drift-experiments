import numpy as np

from experiments.jepa_cond.robust_evidence import RANK, STUDENT, family_log_factors
from experiments.jepa_cond.task_robust_rms import draw, rms_stake_scale


def test_stake_matching_preserves_reflected_mean_one():
    fit, dev = draw(0, 0, 4)[..., None], draw(1, 0, 4)[..., None]
    for family in (RANK, STUDENT):
        logs = family_log_factors(family, dev, fit)
        matched = np.expm1(logs) * rms_stake_scale(logs, .12)
        np.testing.assert_allclose(np.sqrt(np.mean(matched**2)), .12)
        np.testing.assert_allclose(matched.sum(axis=-1), 0., atol=1e-14)
        np.testing.assert_array_less(0., 1 + matched)
    np.testing.assert_array_equal(draw(1, 0, 2), dev[:2, :, 0])
    np.testing.assert_array_equal(draw(1, 1, 2), draw(1, 1, 4)[:2])
