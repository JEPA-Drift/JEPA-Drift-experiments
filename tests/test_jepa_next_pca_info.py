import numpy as np
import pytest
import torch

from experiments.jepa_cond.night_info import BANK, BASES, FULL, GAMMA, PC1, SCALED, info_scores, scale_bank, train_frame, whiten
from experiments.jepa_cond.night_run import Arm, NONE
from experiments.jepa_cond.score import prior_variance
from experiments.pca_info_online import cost_vectors, masked_scan


@pytest.mark.parametrize('dynamic', [False, True])
def test_pca_information_bank_is_predictable_and_keeps_pc1(dynamic):
    rng = np.random.default_rng(20261219)
    n, horizon, p, day = 4, 48, 20, 30
    a = rng.standard_normal((p, p))
    static = a @ a.T / p + np.diag(np.linspace(4., .5, p))
    frame = torch.as_tensor(train_frame(static))
    covariance = static
    if dynamic:
        loading = rng.standard_normal((n, horizon, p, 1))
        covariance = static + loading @ loading.swapaxes(-1, -2)
    innovation = rng.standard_normal((n, horizon, p)) @ np.linalg.cholesky(static).T
    cost = cost_vectors(GAMMA, p)['MIX']
    scores, mask = info_scores(innovation, covariance, frame, cost)
    moved = innovation.copy()
    moved[:, day] += rng.standard_normal((n, p)) * 10
    revised, revised_mask = info_scores(moved, covariance, frame, cost)
    np.testing.assert_array_equal(revised_mask[:, :day + 1], mask[:, :day + 1])
    for member in BASES:
        np.testing.assert_allclose(revised[member][:, :day], scores[member][:, :day], atol=1e-12, rtol=1e-12)
    np.testing.assert_array_equal(scores[BANK], np.maximum.reduce([scores[member] for member in BASES[:-1]]))
    y = whiten(innovation, covariance, frame).numpy()
    np.testing.assert_allclose(scores[FULL], masked_scan(y, np.ones_like(mask), prior_variance(horizon, p))[0], atol=1e-10)
    orthogonal = innovation + rng.standard_normal((n, horizon, p - 1)) @ frame[:, 1:].numpy().T
    np.testing.assert_allclose(info_scores(orthogonal, covariance, frame, cost)[0][PC1], scores[PC1], atol=1e-10)


def test_positive_guard_scales_preserve_all_members_and_calibrate_joint_maxima():
    members = [np.array([[1., 3.], [2., 1.]]), np.array([[5., 2.], [1., 7.]]), np.array([[6., 0.], [3., 1.]])]
    scores = dict(zip(BASES, (*members, np.maximum.reduce(members)), strict=True))
    arm = Arm('TEST', NONE, BASES, scan=lambda batch, covariance: scores)
    scales = (1., 2., 3.)
    with pytest.raises(ValueError, match='positive scale'):
        scale_bank(arm, (1., 0., 1.))
    scaled = scale_bank(arm, scales).scan(None, None)
    for basis in BASES:
        np.testing.assert_array_equal(scaled[basis], scores[basis])
    expected = np.maximum.reduce([values.max(axis=1) / scale for values, scale in zip(members, scales, strict=True)])
    np.testing.assert_array_equal(scaled[SCALED].max(axis=1), expected)
