from types import SimpleNamespace

import numpy as np
import pytest
import torch
from torch import nn

from experiments.jepa_cond import night_targets as tg
from experiments.jepa_cond import night_train as nt
from experiments.jepa_cond import p3, sources
from experiments.jepa_cond.forecasts import CommonFit
from experiments.jepa_cond.next_b import SpectralTemporal
from experiments.jepa_cond.sources import F1, F2, P, SyntheticSource
from experiments.jepa_cond.temporal import CONTEXT, STATE, TARGET, history, training_future


DAYS = 48


def _raw(n=6, days=DAYS, ar=.4, seed=3):
    rng = np.random.default_rng(seed)
    mixing = np.eye(P) + .2 * rng.standard_normal((P, P)) / np.sqrt(P)
    noise = rng.standard_normal((n, days, P)) @ mixing.T
    raw = noise.copy()
    for t in range(1, days):
        raw[:, t] = ar * raw[:, t - 1] + noise[:, t]
    return raw * np.linspace(.5, 2., P)


def _data(generator, raw):
    common = CommonFit.fit(raw, generator)
    return p3.TrainingData(SyntheticSource(generator, 0), common, None, 'STATIC', torch.device('cpu'), raw)


def _whitened(common, raw):
    return common.residual(raw) @ np.linalg.inv(np.linalg.cholesky(common.covariance)).T


def test_future_moment_uses_lagged_var_residuals_whitened_by_static_cholesky():
    data = _data(F2, _raw())
    common = data.common
    assert np.abs(common.coefficient).max() > .1
    target = tg.MomentTarget(common, data.raw)
    white = _whitened(common, data.raw)
    paths = torch.as_tensor(data.raw / common.scale)
    ids, times = torch.tensor([0, 3, 5, 2]), torch.tensor([CONTEXT, 40, DAYS - TARGET, 37])
    past, future = history(paths, ids, times), training_future(paths, ids, times, role='TRAIN')
    got = target.raw(past, future).numpy()
    for row, (i, t) in enumerate(zip(ids.tolist(), times.tolist(), strict=True)):
        expected = np.log(1e-4 + np.mean(white[i, t:t + TARGET] ** 2, axis=0))
        np.testing.assert_allclose(got[row], expected, rtol=1e-10, atol=1e-12)
        assert not np.allclose(got[row], np.log(1e-4 + np.mean(white[i, t - 1:t + TARGET - 1] ** 2, axis=0)))
    last = past.clone()
    last[:, -1] += 1.
    assert not np.allclose(target.raw(last, future).numpy(), got)
    earlier = past.clone()
    earlier[:, :-1] += 1.
    np.testing.assert_array_equal(target.raw(earlier, future).numpy(), got)
    standardized = target(past, future).numpy()
    np.testing.assert_allclose(standardized, (got - target.mean.numpy()) / target.scale.numpy(), rtol=1e-12)


def test_cross_targets_add_whitened_products_and_preserve_diagonal_targets():
    data = _data(F2, _raw())
    diagonal = tg.MomentTarget(data.common, data.raw)
    cross = tg.MomentTarget(data.common, data.raw, cross_products=True)
    normalized = torch.as_tensor(data.raw / data.common.scale)
    paths, times = torch.tensor([0, 2]), torch.tensor([CONTEXT, 38])
    past, future = history(normalized, paths, times), training_future(normalized, paths, times, role='TRAIN')
    target = cross.raw(past, future)
    assert target.shape == (len(paths), P * (P + 1) // 2)
    torch.testing.assert_close(target[:, :P], diagonal.raw(past, future))
    torch.testing.assert_close(cross.mean[:P], diagonal.mean)
    white = _whitened(data.common, data.raw)
    i, j = np.triu_indices(P, k=1)
    windows = (white[path, time:time + TARGET] for path, time in zip(paths.tolist(), times.tolist(), strict=True))
    expected = [(window[:, i] * window[:, j]).mean(axis=0) for window in windows]
    np.testing.assert_allclose(target[:, P:].numpy(), np.asarray(expected), rtol=1e-10, atol=1e-12)


def test_spectral_training_saves_encoder_before_qml_and_honors_clock(tmp_path, monkeypatch):
    data = _data(F1, _raw(n=4, ar=0., seed=6))
    valid = _raw(n=2, ar=0., seed=7)
    model = SpectralTemporal(data.common.covariance, seed=101)
    initial = {key: value.clone() for key, value in model.encoder.state_dict().items()}
    checkpoint = tmp_path / 'pre_qml.pt'
    ticks = 0
    original_update = nt._update

    def update(*args):
        nonlocal ticks
        result = original_update(*args)
        ticks += 1
        return result

    monkeypatch.setattr(nt, 'time', SimpleNamespace(perf_counter=lambda: ticks, process_time=lambda: ticks))
    monkeypatch.setattr(nt, '_update', update)
    _, rows = nt.train_arm(data, data.raw, valid, nt.TEMP_800, 101, tmp_path, steps=7, batch_size=4,
                           model=model, pre_qml_checkpoint=checkpoint, wall_deadline=2.)
    saved = torch.load(checkpoint, weights_only=True)
    for key, value in saved.items():
        torch.testing.assert_close(value, initial[key])
    assert rows[-1]['fixed'] and rows[-1]['valid_selected'] and rows[-1]['qml_step'] == 2
    assert any(not torch.equal(initial[key], value) for key, value in model.encoder.state_dict().items())


def test_standardization_is_fitted_once_on_every_eligible_prefix_window(monkeypatch):
    data = _data(F1, _raw(ar=0., seed=8))
    prefix = data.raw[:4, :45]
    ids, times = tg.eligible_windows(4, 45)
    assert len(set(zip(ids.tolist(), times.tolist(), strict=True))) == len(ids) == 4 * (45 - CONTEXT - TARGET + 1)
    assert times.min() == CONTEXT and times.max() == 45 - TARGET
    builder = tg.moment_builder(data, prefix)
    target = builder.target
    assert target.windows == len(ids)
    white = _whitened(data.common, prefix)
    raw = np.stack([np.log(1e-4 + np.mean(white[i, t:t + TARGET] ** 2, axis=0)) for i, t in zip(ids, times, strict=True)])
    np.testing.assert_allclose(target.mean.numpy(), raw.mean(axis=0), rtol=1e-10)
    np.testing.assert_allclose(target.scale.numpy(), raw.std(axis=0), rtol=1e-10)
    standardized = (raw - target.mean.numpy()) / target.scale.numpy()
    np.testing.assert_allclose(standardized.mean(axis=0), 0, atol=1e-10)
    np.testing.assert_allclose(standardized.std(axis=0), 1, rtol=1e-10)

    def forbidden(*args, **kwargs):
        raise AssertionError('MOMENT statistics were recomputed')

    monkeypatch.setattr(tg, 'training_future', forbidden)
    model = data.model(101)
    first, second = builder(model, np.random.default_rng(0)), builder(model, np.random.default_rng(1))
    assert isinstance(first.predictor, nn.Linear) and first.predictor.in_features == STATE
    assert first.predictor.out_features == P and first.sequence_steps == CONTEXT
    paths = torch.as_tensor(prefix / data.common.scale)
    i, t = torch.tensor([0, 1]), torch.tensor([CONTEXT, 39])
    past, future = history(paths, i, t), paths[i[:, None], t[:, None] + torch.arange(TARGET)]
    assert first.loss(past, future).ndim == second.loss(past, future).ndim == 0
    with pytest.raises(ValueError):
        tg.moment_builder(data, _raw(n=4, days=45, seed=9))


def test_context_encoder_never_sees_the_future():
    data = _data(F2, _raw())
    model = data.model(101)
    pretext = tg.moment_builder(data, data.raw)(model, np.random.default_rng(0))
    seen = []
    model.encoder.register_forward_hook(lambda module, inputs, output: seen.append((inputs[0].detach().clone(),
                                                                                     output.detach().clone())))
    paths = torch.as_tensor(data.raw / data.common.scale)
    ids, times = torch.tensor([0, 1, 4]), torch.tensor([CONTEXT, 39, DAYS - TARGET])
    past, future = history(paths, ids, times), training_future(paths, ids, times, role='TRAIN')
    first = pretext.loss(past, future)
    second = pretext.loss(past, 3 * future + 1)
    assert len(seen) == 2
    for inputs, _ in seen:
        torch.testing.assert_close(inputs, past, rtol=0, atol=0)
    torch.testing.assert_close(seen[0][1], seen[1][1], rtol=0, atol=0)
    assert not torch.isclose(first, second)
    first.backward()
    assert all(parameter.grad is None for parameter in model.head.parameters())
    assert all(parameter.grad is None for parameter in model.teacher.parameters())
    assert model.encoder.state.weight.grad is not None and pretext.predictor.weight.grad is not None


def test_moment_arm_trains_from_train_prefix_without_donors_or_new_draws(tmp_path, monkeypatch):
    data = _data(F1, _raw(ar=0., seed=5))

    def forbidden(*args, **kwargs):
        raise AssertionError('MOMENT touched a synthetic source draw or donor')

    for name in ('draw', 'oracle_batch', 'delta', 'donor'):
        monkeypatch.setattr(sources.SyntheticSource, name, forbidden)
    prefix = data.raw[:5]
    valid = np.random.default_rng(4).standard_normal((3, DAYS, P))
    _, rows = nt.train_arm(data, prefix, valid, nt.MOMENT, 101, tmp_path, steps=2, batch_size=4,
                           snapshot_steps=(1, 2), moment=tg.moment_builder(data, prefix))
    assert [row['objective'] for row in rows] == ['MOMENT', 'QML', 'QML']
    assert [row['encoder_sequence_steps'] for row in rows] == [4 * CONTEXT * k for k in (2, 3, 4)]
    assert all(np.isfinite([row['loss'], row['valid_qml']]).all() for row in rows)
