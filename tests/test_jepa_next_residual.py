import numpy as np
import torch

from experiments.jepa_cond.next_d import PENALTY, residual_objective
from experiments.jepa_cond.night_forecasts import GROUPED, ewma_forecast, shrink_covariance
from experiments.jepa_cond.temporal import CONTEXT, TemporalCovariance, history, qml_loss


def test_grouped_residual_has_identity_penalty_and_causal_anchor():
    p = 6
    rng = np.random.default_rng(11)
    mixing = rng.normal(size=(p, p))
    static = mixing @ mixing.T / p + np.eye(p)
    innovations = rng.normal(size=(2, 40, p)) @ np.linalg.cholesky(static).T
    anchor = ewma_forecast(innovations, static, GROUPED, .90, .50)
    changed = innovations.copy()
    changed[:, 32:] += 20
    np.testing.assert_array_equal(anchor[:, :33], ewma_forecast(changed, static, GROUPED, .90, .50)[:, :33])

    paths = torch.as_tensor(innovations)
    ids, times = torch.arange(2), torch.tensor([CONTEXT, 39])
    past, base, target = history(paths, ids, times), torch.as_tensor(anchor)[ids, times], paths[ids, times]
    axes = np.linalg.eigh(static)[1][:, -5:].copy()
    model = TemporalCovariance(np.diag(static).copy(), axes, seed=101)
    torch.testing.assert_close(model(past, base), base)
    torch.testing.assert_close(residual_objective(model, past, base, target), qml_loss(base, target))
    with torch.no_grad():
        model.head.bias.copy_(torch.linspace(-2., 2., p + 5))
        corrected = model(past, base)
        cost = PENALTY * model.bounded_correction(model.encoder(past)).square().sum(-1).mean()
        torch.testing.assert_close(residual_objective(model, past, base, target), qml_loss(corrected, target) + cost)
    for weight in (0., .25, 1.):
        forecast = shrink_covariance(base.numpy(), corrected.numpy(), weight)
        np.linalg.cholesky(forecast)
        np.testing.assert_allclose(forecast, (1 - weight) * base.numpy() + weight * corrected.numpy())
