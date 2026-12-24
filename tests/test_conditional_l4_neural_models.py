"""CPU tests of the neural L4 forecasters; none requires good predictive fit."""
import json

import numpy as np
import pytest
import torch

from experiments import conditional_l4_neural_models as M

OPTIONS = dict(latent_dim=4, width=16, batch_size=64, epochs=12, seed=7, device='cpu')
JEPA_ARMS = ('QUADRATIC_JEPA', 'SHUFFLED')


def sample(n, seed):
    rng = np.random.default_rng(seed)
    x, e = rng.standard_normal((n, 5)), rng.standard_normal((n, 2))
    r = .6 * np.sign(x[:, 0] * x[:, 1])
    return x, np.stack([e[:, 0], r * e[:, 0] + np.sqrt(1 - r * r) * e[:, 1]], 1)


@pytest.fixture(scope='module')
def data():
    return (*sample(193, 1), *sample(96, 2))


@pytest.fixture(scope='module', params=(2, 4), ids=('d2', 'd4'))
def options(request):
    return {**OPTIONS, 'latent_dim': request.param}


@pytest.fixture(scope='module')
def fitted(data, options):
    return M.fit_models(*data, **options)


def test_forecasts_are_bounded_and_keep_shape(fitted, monkeypatch):
    models, diagnostics = fitted
    assert set(models) == set(diagnostics) == set(M.ARMS)
    query = np.random.default_rng(3).standard_normal((3, 7, 5))
    for model in models.values():
        for c in (query, query[0], query[0, 0], query[:0], 100 * query):
            r = model(c)
            assert r.shape == c.shape[:-1]
            assert np.isfinite(r).all() and (np.abs(r) <= M.R_MAX).all()
        with pytest.raises(TypeError):
            model(query, query)
        with pytest.raises(ValueError):
            model(query[..., :4])
    expected = {arm: model(query) for arm, model in models.items()}
    monkeypatch.setattr(M, 'CHUNK', 4)
    for arm, model in models.items():
        np.testing.assert_allclose(model(query), expected[arm], atol=1e-5)


def test_dev_and_global_prng_do_not_affect_a_one_epoch_fit(data, options):
    x, y, x_dev, y_dev = data
    once = {**options, 'epochs': 1}
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()
    models, diagnostics = M.fit_models(*data, **once)
    others, _ = M.fit_models(x, y, 2 * x_dev + 1, y_dev * [1, -1], **once)
    assert torch.equal(torch_state, torch.get_rng_state())
    assert np.array_equal(numpy_state[1], np.random.get_state()[1]) and numpy_state[2] == np.random.get_state()[2]
    for arm, model in models.items():
        np.testing.assert_allclose(others[arm](x_dev), model(x_dev), atol=1e-5)
        assert diagnostics[arm]['epochs'] == diagnostics[arm]['chosen_epoch'] == int(arm in M.TRAINED)


def test_dev_only_chooses_among_train_checkpoints(data, options, fitted):
    x, y, x_dev, y_dev = data
    models, diagnostics = fitted
    others, changed = M.fit_models(x, y, x_dev, y_dev * [1, -1], **options)
    for arm in M.ARMS:
        if arm not in M.TRAINED:
            np.testing.assert_allclose(others[arm](x_dev), models[arm](x_dev), atol=1e-5)
            assert diagnostics[arm]['chosen_epoch'] == 0
        for key in (k for k in diagnostics[arm] if k.startswith('train_')):
            shared = min(len(changed[arm][key]), len(diagnostics[arm][key]))
            np.testing.assert_allclose(changed[arm][key][:shared], diagnostics[arm][key][:shared], atol=1e-5)
    for cap in {diagnostics[arm]['chosen_epoch'] for arm in M.TRAINED}:
        shorter, rows = M.fit_models(*data, **{**options, 'epochs': cap})
        for arm in M.TRAINED:
            if diagnostics[arm]['chosen_epoch'] == cap:
                assert rows[arm]['chosen_epoch'] == cap
                np.testing.assert_allclose(shorter[arm](x_dev), models[arm](x_dev), atol=1e-5)


def test_pair_shares_a_horizon_and_keeps_own_best_checkpoints(monkeypatch):
    monkeypatch.setattr(M, 'PATIENCE', 2)
    x, y = sample(32, 4)
    x, y, t = (torch.as_tensor(v, dtype=torch.float32) for v in (x, y, M.outcome_moments(y)))
    streams = np.random.SeedSequence(0).spawn(5)
    nets = {arm: M.build(arm, 5, 2, 16, streams, 'cpu') for arm in JEPA_ARMS}
    for a, b in zip(*(modules.parameters() for modules in nets.values())):
        assert torch.equal(a, b)
    scripted = dict(zip(JEPA_ARMS, ([3., 1., 2., 2., 2., 2.], [3., 2., 2., 1., 2., 2.])))
    seen = {arm: [] for arm in JEPA_ARMS}

    def score(arm):
        seen[arm].append([v.detach().clone() for v in nets[arm].parameters()])
        return scripted[arm][len(seen[arm]) - 1]
    runs = M.train(nets, x, y, dict.fromkeys(JEPA_ARMS, t), 2, 9, streams[3], score)
    for arm, chosen in zip(JEPA_ARMS, (2, 4)):
        assert (runs[arm]['chosen'], runs[arm]['epochs'], runs[arm]['reason']) == (chosen, 6, 'DEV patience')
        assert len(seen[arm]) == 6
        assert all(torch.equal(a, b) for a, b in zip(nets[arm].parameters(), seen[arm][chosen - 1]))
    torch.testing.assert_close(*(seen[arm][-1] for arm in JEPA_ARMS))


def test_prediction_is_detached_from_target():
    streams = np.random.SeedSequence(0).spawn(5)
    nets = M.build('QUADRATIC_JEPA', 5, 4, 16, streams, 'cpu')
    other = M.build('RANDOM_FROZEN', 5, 4, 16, streams, 'cpu')
    for a, b in zip(nets['encoder'].parameters(), other['encoder'].parameters()):
        assert torch.equal(a, b)
    x, y = sample(32, 4)
    x, y, t = (torch.as_tensor(v, dtype=torch.float32) for v in (x, y, M.outcome_moments(y)))
    terms = M.losses('QUADRATIC_JEPA', nets, x, y, t)
    terms['prediction'].backward()
    for name in ('target', 'decoder'):
        assert all(v.grad is None for v in nets[name].parameters())
    for name in ('encoder', 'head'):
        assert any(bool(v.grad.abs().max() > 0) for v in nets[name].parameters())
    nets.zero_grad()
    terms['reconstruction'].backward()
    for name in ('target', 'decoder'):
        assert any(bool(v.grad.abs().max() > 0) for v in nets[name].parameters())
    assert all(v.grad is None for v in nets['encoder'].parameters())
    error = (nets['decoder'](nets['target'](t)) - t).detach().square().mean(0)
    expected = float(error @ torch.tensor(M.PRIORITY)) / 3
    for arm in JEPA_ARMS:
        assert float(M.losses(arm, nets, x, y, t)['reconstruction']) == pytest.approx(expected, rel=1e-4)


def test_diagnostics_are_light_finite_and_nondegenerate(data, options, fitted):
    _, diagnostics = fitted
    json.dumps(diagnostics, allow_nan=False)
    for arm, row in diagnostics.items():
        assert min(row['dev_latent_sd']) > 1e-4
        assert 1 - 1e-6 <= row['dev_latent_participation'] <= len(row['dev_latent_sd']) + 1e-6
        assert row['fit_seconds'] > 0 and row['parameters_forecast'] > 0
        assert abs(row['dev_product_correlation']) <= 1 + 1e-9
        assert row['pretrain_rows_seen'] == row['epochs'] * len(data[0])
        assert row['chosen_epoch'] <= row['epochs'] <= row['epoch_cap']
        assert row['dev_evaluations'] == len(row['dev_objective_history']) == row['epochs']
        if arm in M.TRAINED:
            assert row['chosen_epoch'] >= 1 and row['epoch_cap'] == options['epochs']
            assert row['chosen_epoch'] == 1 + int(np.argmin(row['dev_objective_history']))
            assert row['dev_qml'] == pytest.approx(min(row['dev_objective_history']), abs=1e-6)
            assert row['stop_reason'] in ('epoch cap', 'DEV patience')
        terms = [k for k in M.WEIGHTS if f'train_{k}' in row]
        assert bool(terms) == (arm in M.TRAINED)
        assert all(len(row[f'train_{k}']) == row['epochs'] for k in terms)
    for arm in JEPA_ARMS:
        row = diagnostics[arm]
        assert row['train_reconstruction'][-1] < row['train_reconstruction'][0]
        assert min(row['dev_target_latent_sd']) > 1e-4
        assert 1 - 1e-6 <= row['dev_target_latent_participation'] <= options['latent_dim'] + 1e-6
        assert len(row['dev_reconstruction_r2']) == 3
    jepa, shuffled = (diagnostics[arm] for arm in JEPA_ARMS)
    for key in ('parameters_trained', 'steps', 'epochs', 'dev_evaluations', 'stop_reason'):
        assert jepa[key] == shuffled[key]
    assert jepa['train_prediction'] != shuffled['train_prediction']


def test_degenerate_probe_and_small_tail_are_finite():
    target = np.arange(10.)
    np.testing.assert_allclose(M.ridge_probe(np.ones((10, 4)), target)(np.zeros((2, 4))), target.mean())
    x, y = sample(9, 5)
    models, diagnostics = M.fit_models(x, y, x, y, **{**OPTIONS, 'batch_size': 4, 'epochs': 1})
    assert all(np.isfinite(model(x)).all() for model in models.values())
    json.dumps(diagnostics, allow_nan=False)


def test_invalid_shapes_are_rejected(data):
    with pytest.raises(ValueError):
        M.fit_models(data[0], data[1][:, :1], data[2], data[3], **OPTIONS)
    with pytest.raises(ValueError):
        M.fit_models(*data, **{**OPTIONS, 'latent_dim': 1})
