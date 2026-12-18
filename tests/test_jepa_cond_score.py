from importlib.util import find_spec

import numpy as np
import pytest
import torch


def test_conditional_score_cancels_the_working_covariance():
    assert find_spec('experiments.jepa_cond.score'), 'The conditional score module is missing'
    from experiments.jepa_cond.score import conditional_moments

    residual = torch.tensor([[[6., -3.], [1., 8.]]], dtype=torch.float64)
    covariance = torch.diag_embed(torch.tensor([[[2., 3.], [1., 4.]]], dtype=residual.dtype))
    basis = torch.tensor([[2.], [1.]], dtype=residual.dtype)
    score, information = conditional_moments(residual, covariance, basis)
    torch.testing.assert_close(score.flatten(), residual.new_tensor([5., 4.]))
    torch.testing.assert_close(information.flatten(), residual.new_tensor([7 / 3, 4.25]))
    with pytest.raises(ValueError, match='rank'):
        conditional_moments(residual, covariance, basis.repeat(1, 2))


def test_ties_and_a_known_onset_use_one_based_days():
    assert find_spec('experiments.jepa_cond.score'), 'The conditional score module is missing'
    from experiments.jepa_cond.audit_metrics import first_hits
    from experiments.jepa_cond.score import scan

    scores = torch.tensor([[[1.], [1.], [1.]]], dtype=torch.float64)
    information = torch.eye(1, dtype=scores.dtype)
    actual = scan(scores, information, .5, known_onset=3)
    expected_last = .5 / 3 - .5 * np.log(1.5)
    np.testing.assert_allclose(actual.numpy(), [[-np.inf, -np.inf, expected_last]])
    assert first_hits(actual.numpy(), float(actual[0, 2])).tolist() == [-1]
    assert first_hits(actual.numpy(), float(actual[0, 2]) - .001).tolist() == [3]


def test_dynamic_scan_matches_direct_segment_calculation_and_ignores_future():
    assert find_spec('experiments.jepa_cond.score'), 'The conditional score module is missing'
    from experiments.jepa_cond.score import scan

    scores = np.array([[[1., -2.], [0., 1.], [3., 1.], [-1., 3.]]])
    information = np.array([[[[2., .1], [.1, 4.]], [[1., .3], [.3, 2.]],
                             [[3., -.2], [-.2, 1.]], [[1., .5], [.5, 2.]]]])
    scales = (.125, .5, 2.)
    expected = []
    for end in range(scores.shape[1]):
        candidates = []
        for start in range(end + 1):
            s = scores[0, start:end + 1].sum(axis=0)
            a = information[0, start:end + 1].sum(axis=0)
            marginal = [np.exp(.5 * s @ np.linalg.solve(a + np.eye(2) / v, s)
                               - .5 * np.linalg.slogdet(np.eye(2) + v * a)[1]) for v in scales]
            candidates.append(np.log(np.mean(marginal)))
        expected.append(max(candidates))
    s, a = map(torch.as_tensor, (scores, information))
    actual = scan(s, a, scales, end_chunk=2)
    np.testing.assert_allclose(actual.numpy(), [expected], atol=1e-12)
    changed = s.clone()
    changed[:, 2:] *= 20
    torch.testing.assert_close(scan(changed, a, scales)[:, :2], actual[:, :2])
    if torch.cuda.is_available():
        torch.testing.assert_close(scan(s.cuda(), a.cuda(), scales, end_chunk=2).cpu(), actual,
                                   rtol=1e-10, atol=1e-12)
