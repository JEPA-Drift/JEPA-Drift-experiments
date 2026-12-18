from importlib.util import find_spec

import pytest
import torch


def _module():
    assert find_spec('experiments.jepa_cond.temporal'), 'The shared causal covariance model is missing'
    from experiments.jepa_cond import temporal

    return temporal


def test_training_windows_stay_on_each_path_and_keep_eval_futures_out():
    temporal = _module()
    days = torch.arange(40, dtype=torch.float32)
    paths = torch.stack((days, 100 + days), dim=0).unsqueeze(-1)
    ids, times = torch.tensor([1, 0]), torch.tensor([32, 35])
    history = temporal.history(paths, ids, times)
    target = temporal.training_future(paths, ids, times, role='TRAIN')
    torch.testing.assert_close(history[:, :, 0], torch.stack((100 + days[:32], days[3:35])))
    torch.testing.assert_close(target[:, :, 0], torch.stack((100 + days[32:37], days[35:40])))
    with pytest.raises(ValueError):
        temporal.history(paths, torch.tensor([1]), torch.tensor([31]))
    with pytest.raises(ValueError):
        temporal.training_future(paths, ids, times, role='P3_ALT')
    with pytest.raises(ValueError):
        temporal.training_future(paths, ids, torch.tensor([32, 36]), role='TRAIN')


def test_covariance_is_predictable_and_recovers_spd_baseline_at_zero_correction():
    temporal = _module()
    p = 6
    model = temporal.TemporalCovariance(torch.ones(p), torch.eye(p)[:, :5], seed=101)
    generator = torch.Generator().manual_seed(7)
    paths = torch.randn((2, 40, p), generator=generator)
    ids, times = torch.arange(2), torch.full((2,), 32)
    baseline = torch.eye(p, dtype=torch.float64).repeat(2, 1, 1) + .1
    original = model(temporal.history(paths, ids, times), baseline)
    torch.testing.assert_close(original, baseline, atol=0., rtol=0.)
    with torch.no_grad():
        model.head.weight.fill_(1.)
        model.head.bias.copy_(torch.linspace(-2., 2., p + 5))
    changed = paths.clone()
    changed[:, 32:] *= 100
    covariance = model(temporal.history(paths, ids, times), baseline)
    torch.testing.assert_close(covariance, model(temporal.history(changed, ids, times), baseline))
    extreme = model(torch.full((2, 32, p), 1e30), baseline)
    assert torch.linalg.cholesky_ex(extreme)[1].eq(0).all()
    innovation = torch.ones((2, p), dtype=torch.float64)
    loss = temporal.qml_loss(baseline, innovation)
    expected = .5 * (torch.log(torch.tensor(1.6, dtype=torch.float64)) + p / 1.6)
    torch.testing.assert_close(loss, expected)


def test_teacher_is_sign_even_and_gradient_free_with_ema_updates():
    temporal = _module()
    model = temporal.TemporalCovariance(torch.ones(6), torch.eye(6)[:, :5], seed=102)
    generator = torch.Generator().manual_seed(8)
    context = torch.randn((2, 32, 6), generator=generator)
    future = torch.randn((2, 5, 6), generator=generator)
    torch.testing.assert_close(model.even_teacher(future), model.even_teacher(-future), rtol=0, atol=0)
    loss = model.pretrain_loss(context, future, torch.ones(16))
    loss.backward()
    assert all(parameter.grad is None for parameter in model.teacher.parameters())
    assert any(parameter.grad is not None for parameter in model.encoder.parameters())
    first = next(model.teacher.parameters())
    before = first.detach().clone()
    with torch.no_grad():
        next(model.encoder.parameters()).add_(1)
    model.ema_update(.75)
    torch.testing.assert_close(first, before + .25)
