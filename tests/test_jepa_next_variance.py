import numpy as np
import torch

from experiments.jepa_cond import night_run as night
from experiments.jepa_cond.next_variance import match_determinant, variance_cusum


def test_joint_variance_scores_detect_both_directions_and_keep_the_onset_causal():
    p = 20
    energy = np.full((2, 20), float(p))
    energy[0, 10:] *= night.VAR_TARGETS[night.VAR_UP]
    energy[1, 10:] *= night.VAR_TARGETS[night.VAR_DOWN]
    scores = variance_cusum(energy, p)
    np.testing.assert_array_equal(scores[:, :10], 0.)
    assert np.all(scores[:, 10] > 0)
    assert np.all(np.diff(scores[:, 10:], axis=1) > 0)

    background = np.ones((1, night.T, p))
    for scenario, ratio in night.VAR_TARGETS.items():
        changed, _, signs = night.Panel.alternative(None, background, None, scenario, 0)
        np.testing.assert_array_equal(changed[:, :night.ONSET - 1], 1.)
        np.testing.assert_allclose(changed[:, night.ONSET - 1:] ** 2, ratio)
        assert signs == 1


def test_determinant_anchor_preserves_shape_and_removes_global_scale_adaptation():
    anchor = torch.diag(torch.tensor([2., 3.], dtype=torch.float64))
    shapes = torch.tensor([[[2., .8], [.8, 1.]], [[1., -.3], [-.3, 5.]]], dtype=torch.float64)
    changed = shapes * torch.tensor([2., .6])[:, None, None]
    matched = match_determinant(shapes, anchor)
    torch.testing.assert_close(match_determinant(changed, anchor), matched)
    torch.testing.assert_close(torch.linalg.det(matched), torch.linalg.det(anchor).expand(2))
    torch.testing.assert_close(shapes[:, 0, 1] / shapes[:, 0, 0], matched[:, 0, 1] / matched[:, 0, 0])
    torch.linalg.cholesky(matched)
