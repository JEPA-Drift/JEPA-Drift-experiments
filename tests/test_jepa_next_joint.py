import numpy as np
import torch

from experiments.jepa_cond import night_run as night
from experiments.jepa_cond.next_joint import COMPONENTS, _union, correlation_cusum


def test_reflection_changes_cross_products_without_changing_marginal_squares():
    raw = np.ones((2, night.T, 4))
    output, _, signs = night.Panel.alternative(None, raw, None, night.CORR_REFLECT, 0)
    before = slice(night.ONSET - 1)
    np.testing.assert_array_equal(output[:, before], raw[:, before])
    np.testing.assert_array_equal(output**2, raw**2)
    np.testing.assert_array_equal(output[:, night.ONSET - 1], np.tile([-1., 1., -1., 1.], (2, 1)))
    assert signs == 1


def test_even_channel_is_sign_invariant_and_bank_uses_one_joint_maximum():
    covariance = torch.tensor([[2., .7], [.7, 1.]], dtype=torch.float64)
    values = torch.tensor([[[1., 2.], [2., 1.], [2., -2.]]], dtype=torch.float64)
    corr = correlation_cusum(values, covariance)
    np.testing.assert_array_equal(corr, correlation_cusum(-values, covariance))
    moved = values.clone()
    moved[:, -1] *= 3.
    np.testing.assert_array_equal(corr[:, :-1], correlation_cusum(moved, covariance)[:, :-1])
    scores = dict(zip(COMPONENTS, (np.array([[2., 0.]]), np.array([[0., 4.]]), np.array([[1., 0.]])), strict=True))
    scales = dict(zip(COMPONENTS, (2., 2., 1.), strict=True))
    np.testing.assert_array_equal(_union(scores, scales), [[1., 2.]])
