"""Focused CPU regressions of the predictive readout intervention on small synthetic splits."""
import numpy as np
import pytest
import torch

from experiments import conditional_l4_predictive_n1 as P

SETTINGS = dict(latent_dim=2, width=8, batch_size=64, epochs=3)
PROBE = dict(width=8, batch_size=64, epochs=3)


def sample(n, seed):
    rng = np.random.default_rng(seed)
    x, e = rng.standard_normal((n, 5)), rng.standard_normal((n, 2))
    r = .6 * np.sign(x[:, 0] * x[:, 1])
    return x, np.stack([e[:, 0], r * e[:, 0] + np.sqrt(1 - r * r) * e[:, 1]], 1)


def test_init_order_and_shuffle_streams_are_separate():
    def state(sequence):
        return tuple(sequence.generate_state(4))
    a, b, c = P.seed_streams(0, 5, 6), P.seed_streams(1, 5, 6), P.seed_streams(0, 7, 8)
    for name in ('order', 'probe_order', 'shuffle'):
        assert state(a[name]) == state(b[name]) != state(c[name])
    assert state(a['probe']) == state(c['probe']) != state(b['probe'])
    for first, second, third in zip(a['nets'], b['nets'], c['nets']):
        assert state(first) == state(third) != state(second)
    same = P.seed_streams(5, 5, 5)
    flat = [*same.pop('nets'), *same.values()]
    assert len({state(s) for s in flat}) == len(flat)


def test_readouts_share_the_selected_checkpoint_and_are_context_only():
    data = P.prepare(*sample(193, 1), *sample(96, 2), torch.device('cpu'))
    keys, updates = P.seed_streams(0, 0, 0), set()
    query = 10 * np.random.default_rng(3).standard_normal((3, 7, 5))
    for group in P.GROUPS:
        nets, records = P.fit_group(data, group, keys, **SETTINGS)
        for arm in group:
            before = {k: v.clone() for k, v in nets[arm].state_dict().items()}
            for readout in P.READOUTS[arm]:
                model, record = P.fit_readout(data, readout, nets[arm], keys, PROBE)
                r = model(query)
                assert r.shape == query.shape[:-1] and (np.abs(r) <= P.M.R_MAX).all()
                with pytest.raises(TypeError):
                    model(query, query)
                score = P.M.gaussian_qml(data.y_dev, model(data.x_dev))
                if readout == ('ORIGINAL_HEAD' if arm == 'DIRECT_MLP' else 'Z_RIDGE') and arm in P.M.TRAINED:
                    assert score == pytest.approx(records[arm]['dev_objective'], abs=1e-6)
                if readout == 'Z_NONLINEAR_PROBE':
                    assert score == pytest.approx(record['probe_dev_objective'], abs=1e-6)
                    updates.add((record['probe_updates'], record['probe_candidates'], record['parameters_readout']))
            assert all(torch.equal(v, before[k]) for k, v in nets[arm].state_dict().items())
    assert len(updates) == 1


def test_smoke_output_keeps_failed_cells_and_rejects_overwrite(tmp_path, monkeypatch):
    fit_group, saved = P.fit_group, {}

    def failing(data, group, keys, **settings):
        if group == ('FIXED_MOMENT_PREDICTOR',):
            raise FloatingPointError('scripted')
        return fit_group(data, group, keys, **settings)
    monkeypatch.setattr(P, 'fit_group', failing)
    monkeypatch.setattr(P.T, 'fit_matched', lambda x, y: (lambda c, _: np.full(c.shape[:-1], .1), {}, {}))
    path = tmp_path / 'new.csv'
    argv = ['--smoke', '--device', 'cpu', '--output', str(path)]
    assert P.main(argv, saver=lambda name, rows: saved.update({name: rows})) == 1
    rows = saved[str(path)]
    cells = [row for row in rows if row['table'] == 'CELL']
    failed = {(row['arm'], row['readout'], row['init_key']) for row in cells if row['status'] == 'FAILED'}
    assert failed == {('FIXED_MOMENT_PREDICTOR', name, 0) for name in ('Z_RIDGE', 'PRED_PRODUCT', 'ARM_DIAGNOSTICS')}
    expected = {(arm, name) for arm, names in P.READOUTS.items() for name in names if arm != 'FIXED_MOMENT_PREDICTOR'}
    expected |= {('ORACLE_C1', 'NATIVE'), ('MATCHED_PRODUCT', 'NATIVE')}
    forecasts = [row for row in rows if row['table'] == 'FORECAST']
    assert len(forecasts) == len(expected) and {(row['arm'], row['readout']) for row in forecasts} == expected
    assert all(np.isfinite([row['hold_true_r_mse'], row['hold_product_r2']]).all() for row in forecasts)
    policies = [row for row in rows if row['table'] == 'POLICY']
    assert len(policies) == len(expected) * len(P.C.READOUTS) * len(P.N.ALPHAS)
    assert {row['monitor'] for row in policies} == set(P.C.READOUTS)
    assert {(row['arm'], row['readout']) for row in policies} == expected
    latent = [row for row in rows if row['table'] == 'LATENT' and row['arm'] == 'QUADRATIC_JEPA']
    assert {row['role'] for row in latent} == {'DEV', 'HOLD'}
    assert all(row['predicted_target_spectrum'] and row['target_prediction_r2'] is not None for row in latent)
    path.write_text('existing')
    with pytest.raises(SystemExit):
        P.main(argv, saver=lambda *_: pytest.fail('overwrite'))
