import numpy as np

from experiments.jepa_cond.next_l4_retention import gaussian_projection_kl, paired_effect, signed_proxy


def test_final_observation_perturbation_and_gaussian_linear_projection():
    rng = np.random.default_rng(np.random.SeedSequence(11))
    paths = rng.normal(size=(8, 5, 3))
    before = paths.copy()
    matrix = np.array([[1., 0., 0.], [0., 2., 0.]])
    result = paired_effect(paths, np.eye(3), lambda x: {'linear': (2 * x[:, 0] + x[:, -1]) @ matrix.T})
    np.testing.assert_allclose(result['linear'], np.broadcast_to(matrix.T, (8, 3, 2)), atol=1e-15)
    np.testing.assert_array_equal(paths, before)
    np.testing.assert_allclose(gaussian_projection_kl(matrix, np.array([1., 2., 5.])), 2.5)


def test_signed_proxy_keeps_negative_estimates_and_uncertainty():
    mean, sem = signed_proxy(np.array([[1., 0.], [2., 0.], [-1., 0.], [1., 0.]]))
    np.testing.assert_allclose((mean, sem), (.25, .75))
    mean, sem = signed_proxy(np.array([[1.], [2.], [-2.], [-1.]]))
    np.testing.assert_allclose((mean, sem), (-1., 0.))
