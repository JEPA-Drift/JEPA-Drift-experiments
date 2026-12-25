"""Focused checks of the N2 predictive-objective screen."""
import hashlib
import json

import numpy as np
import pytest
import torch

from experiments import conditional_l4_predictive_n1 as N1
from experiments import conditional_l4_predictive_n2 as P

SETTINGS = dict(width=8, batch_size=32, epochs=3, init_key=1, order_key=2, device='cpu')


def sample(seed, n):
    """Draw small paired contexts and outcomes."""
    rng = np.random.default_rng(seed)
    return rng.standard_normal((n, 8)), rng.standard_normal((n, 2))


def gradients(term):
    """Name the JEPA modules that receive gradient from one term."""
    nets = P.build(P.JEPA, 8, 1, 8, 3, 'cpu')
    x, y = sample(0, 32)
    target = torch.as_tensor(P.scale_targets(P.JEPA, y, y)[0], dtype=torch.float32)
    x, y = (torch.as_tensor(v, dtype=torch.float32) for v in (x, y))
    P.objective_terms(P.JEPA, nets, x, y, target)[term].backward()
    return {name for name, net in nets.items() if any(v.grad is not None for v in net.parameters())}


def test_jepa_gradient_boundary():
    """Prediction trains only the context path and reconstruction only the target path."""
    assert gradients('prediction') == {'encoder', 'head'}
    assert gradients('reconstruction') == {'target', 'decoder'}
    assert gradients('target_variance') == {'target'}


def test_only_on_arm_regularizes_context():
    """The fixed-product pair differs only by the context variance and covariance terms."""
    x, y = sample(0, 32)
    target = torch.as_tensor(P.scale_targets('FIXED_PRODUCT_PRED_ON', y, y)[0], dtype=torch.float32)
    x, y = (torch.as_tensor(v, dtype=torch.float32) for v in (x, y))
    terms = [P.objective_terms(arm, P.build(arm, 8, 1, 8, 3, 'cpu'), x, y, target)
             for arm in ('FIXED_PRODUCT_PRED_ON', 'FIXED_PRODUCT_PRED_OFF')]
    assert set(terms[0]) - set(terms[1]) == {'context_variance', 'context_covariance'}
    assert float(terms[0]['prediction']) == pytest.approx(float(terms[1]['prediction']))
    assert float(terms[0]['context_covariance']) == 0


@pytest.mark.parametrize('latent_dim', (1, 2))
def test_matched_budget_checkpoint_and_bounded_inference(latent_dim):
    """Arms share initialization, order and updates, deploy the best checkpoint and stay bounded."""
    train, dev = sample(1, 128), sample(2, 64)
    records = []
    for arm in P.ARMS:
        model, record = P.fit_arm(arm, *train, *dev, latent_dim=latent_dim, **SETTINGS)
        forecast = model(100 * dev[0].reshape(4, 16, 8))
        assert forecast.shape == (4, 16) and np.isfinite(forecast).all() and np.abs(forecast).max() <= P.T.R_MAX
        deployed = P.T.gaussian_qml(dev[1], model(dev[0]))
        assert deployed == pytest.approx(min(record['dev_qml_history'])) == record['dev_qml']
        assert record['chosen_epoch'] == 1 + int(np.argmin(record['dev_qml_history']))
        records.append(record)
    for key in ('encoder_init_sha256', 'batch_order_sha256', 'updates', 'epochs'):
        assert len({record[key] for record in records}) == 1
    assert records[0]['updates'] == 12


def test_streams_match_n1():
    """Raw keys reproduce the N1 p=8, d=2 encoder initialization and batch order."""
    init, order = 3, 5
    keys = N1.seed_streams(init, order, 0)
    reference = N1.M.build('QUADRATIC_JEPA', 8, 2, 8, keys['nets'], 'cpu')['encoder'].state_dict()
    settings = dict(SETTINGS, init_key=init, order_key=order)
    for arm in P.ARMS:
        initial = P.build(arm, 8, 2, 8, init, 'cpu')['encoder'].state_dict()
        assert initial.keys() == reference.keys()
        assert all(torch.equal(initial[k], v) for k, v in reference.items())
    rng, digest = np.random.default_rng(keys['order']), hashlib.sha256()
    for _ in range(settings['epochs']):
        digest.update(rng.permutation(128).astype('<i8').tobytes())
    record = P.fit_arm('DIRECT_QML', *sample(1, 128), *sample(2, 64), latent_dim=2, **settings)[1]
    assert record['batch_order_sha256'] == digest.hexdigest()[:16]
    assert (record['init_key'], record['order_key']) == (init, order)


def test_scaling_reads_train_only():
    """DEV outcomes leave the TRAIN targets and decoding unchanged."""
    y = sample(1, 64)[1]
    for arm in P.ARMS:
        first, second = (P.scale_targets(arm, y, sample(seed, 32)[1]) for seed in (2, 3))
        assert np.array_equal(first[0], second[0]) and first[2:] == second[2:]


def test_cli_keeps_every_arm_and_rejects_overwrite(tmp_path):
    """A small run exports every arm on the full alpha grid, and an existing output is refused."""
    saved, path = {}, tmp_path / 'n2.csv'
    argv = ['--world', '97', '--latent-dim', '1', '--train', '256', '--dev', '128', '--cal', '99', '--hold', '4',
            '--alt', '4', '--width', '4', '--epochs', '1', '--device', 'cpu', '--output', str(path)]
    assert P.main(argv, saver=saved.__setitem__) == 0
    rows = saved[str(path)]
    expected = {P.ORACLE, P.M.ARM, *P.ARMS}
    assert {row['arm'] for row in rows if row['table'] == 'CELL'} == expected
    for arm in expected:
        policies = [row for row in rows if row['table'] == 'POLICY' and row['arm'] == arm]
        assert {(row['readout'], row['alpha']) for row in policies} == {
            (readout, alpha) for readout in P.C.READOUTS for alpha in P.N.ALPHAS}
    assert all(json.loads(row['value']) for row in rows if row['table'] == 'CELL')
    keys = next(json.loads(row['value']) for row in rows if row['table'] == 'DESIGN' and row['item'] == 'keys')
    assert keys == dict(init=[0], order=0, streams=P.STREAMS)
    records = [json.loads(row['value']) for row in rows if row['table'] == 'CELL' and row['arm'] in P.ARMS]
    assert {(record['init_key'], record['order_key']) for record in records} == {(0, 0)}
    path.touch()
    with pytest.raises(SystemExit):
        P.main(argv, saver=saved.__setitem__)
