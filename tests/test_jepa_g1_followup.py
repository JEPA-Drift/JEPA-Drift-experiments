import numpy as np
import pytest

from experiments import jepa_g1_followup_metrics as metrics


def test_visible_neutralization_and_conditional_target():
    rows = np.array([[2., -1., 6.], [1., 4., -2.]])
    scale = np.array([2., 2., 6.])
    loading = np.array([.6, .8, 0.])
    mask = np.array([False, True, True])
    u = rows / scale
    expected = u - np.outer(u[:, 0] * .6 / (.36 + .001), loading)
    visible, masked = metrics.transforms((scale, loading), mask)
    np.testing.assert_allclose(rows @ visible.T, expected * ~mask, atol=1e-15)
    np.testing.assert_allclose(rows @ masked.T, expected * mask, atol=1e-15)


def test_gaussian_risk_and_train_intercept():
    u = np.eye(2)[[0]]
    targets = np.array([[[1., 1.]], [[2., 1.]]])
    rows = metrics.population_risks(np.stack([u, u]), targets, np.eye(2), np.ones((1, 1)),
                                   np.array([[2.], [2.]]), np.array([[3.], [3.]]), np.ones(1))
    np.testing.assert_allclose([r["irreducible"] for r in rows], 1.)
    np.testing.assert_allclose([r["shared_restriction"] for r in rows], .25)
    np.testing.assert_allclose([r["actual"] for r in rows], [5., 6.])
    np.testing.assert_allclose([r["identity"] for r in rows], [11., 14.])


def test_ols_shared_mask_and_singular():
    x = np.arange(8.).reshape(8, 1)
    blocks = [(x, 2*x + 7), (x + 2, 2*(x+2) - 3)]
    cutoff = 1e-12
    shared = metrics.ols(blocks, cutoff)
    np.testing.assert_allclose(shared["H"], [[2.]])
    np.testing.assert_allclose(shared["intercepts"], [[7.], [-3.]])
    rank_loss = metrics.ols([(np.column_stack([x, x]), x)], cutoff)
    assert rank_loss["rank"] == 1
    with pytest.raises(ValueError, match="scale"):
        metrics.ols([(np.ones_like(x), x)], cutoff)


def test_whitening_preserves_information():
    rows = np.arange(30.).reshape(10, 3)
    rows[:, 1] = rows[:, 1]**2
    z = rows[:, :2]
    transform = metrics.whitener(z)
    np.testing.assert_allclose(np.cov(z @ transform.T, rowvar=False), np.eye(2), atol=1e-12)
    basis = metrics.row_space(np.eye(3)[:2], np.eye(3))
    changed = metrics.row_space(transform @ np.eye(3)[:2], np.eye(3))
    np.testing.assert_allclose(basis.T @ basis, changed.T @ changed, atol=1e-12)
