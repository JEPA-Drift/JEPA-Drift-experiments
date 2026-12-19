import numpy as np
import pytest
import torch

from experiments.jepa_cond import next_heads as heads
from experiments.jepa_cond.temporal import CONTEXT, STATE, TemporalCovariance, qml_loss


def test_group_features_are_train_standardized_and_causal_per_path():
    innovation = np.random.default_rng(1).normal(size=(3, CONTEXT + 8, 6))
    static = np.diag([6., 5., 4., 3., 2., 1.])
    fit = heads.HistoryFeatures.fit(innovation, static)
    original = fit.transform(innovation)
    changed = innovation.copy()
    changed[0, 20:] += 7.
    updated = fit.transform(changed)
    assert original.shape == (*innovation.shape[:2], STATE)
    np.testing.assert_array_equal(original[..., 2:], 0.)
    np.testing.assert_allclose(original[:, CONTEXT:, :2].mean(axis=(0, 1)), 0., atol=1e-12)
    np.testing.assert_allclose(original[:, CONTEXT:, :2].std(axis=(0, 1)), 1.)
    np.testing.assert_array_equal(original[0, :21], updated[0, :21])
    np.testing.assert_array_equal(original[1:], updated[1:])
    assert not np.allclose(original[0, 21], updated[0, 21])
    constant = np.broadcast_to(np.sqrt(np.diag(static)), innovation.shape)
    np.testing.assert_array_equal(heads.HistoryFeatures.fit(constant, static).scale, 1.)
    with pytest.raises(ValueError):
        heads.HistoryFeatures.fit(innovation[:, :CONTEXT], static)


def test_head_initialization_bounded_spectrum_and_historical_readout():
    static = torch.diag(torch.arange(1., 7., dtype=torch.float64))
    baseline = static.expand(2, 6, 6)
    state = torch.ones((2, STATE), dtype=torch.float64)
    old = TemporalCovariance(static.diagonal(), torch.eye(6)[:, :5], seed=101)
    new = heads.SpectralCovariance(static, seed=101)
    torch.testing.assert_close(old.readout(state, baseline), baseline)
    torch.testing.assert_close(new(state), baseline)
    qml_loss(new(state), torch.ones((2, 6))).backward()
    assert new.head.weight.grad.abs().sum() > 0
    with torch.no_grad():
        old.head.bias.fill_(.25)
        new.head.bias.copy_(torch.tensor([50., -50.]))
    context = torch.zeros((2, CONTEXT, 6))
    torch.testing.assert_close(old.readout(old.encoder(context), baseline), old(context, baseline))
    corrected = new(state)
    assert torch.linalg.cholesky_ex(corrected)[1].eq(0).all()
    expected = static.diagonal() * torch.tensor([-2., -2., -2., 2., 2., 2.], dtype=torch.float64).exp()
    torch.testing.assert_close(corrected.diagonal(dim1=-2, dim2=-1), expected.expand(2, 6))
    with pytest.raises(ValueError):
        old.readout(state[:, :-1], baseline)
    with pytest.raises(ValueError):
        new(state * torch.inf)
