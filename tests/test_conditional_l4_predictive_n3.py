"""Focused checks of the L4-N3 Hermite tensor, product objective, selection and export."""
import json

import numpy as np
import pytest
from numpy.polynomial.hermite_e import hermegauss

from experiments import conditional_l4_context as C
from experiments import conditional_l4_order_four as O
from experiments import conditional_l4_predictive_n3 as P


def test_unfolding_matches_explicit_hermite_tensor():
    rng = np.random.default_rng(3)
    x, product, eye = rng.standard_normal((5, 8)), rng.standard_normal(5), np.eye(8)
    expected = np.zeros((8,) * 4)
    for c, weight in zip(x, product):
        tensor = np.einsum('i,j,k,l->ijkl', c, c, c, c)
        for pattern in ('ij,k,l', 'ik,j,l', 'il,j,k', 'jk,i,l', 'jl,i,k', 'kl,i,j'):
            tensor -= np.einsum(f'{pattern}->ijkl', eye, c, c)
        for pattern in ('ij,kl', 'ik,jl', 'il,jk'):
            tensor += np.einsum(f'{pattern}->ijkl', eye, eye)
        expected += weight * tensor / len(x)
    np.testing.assert_allclose(P.hermite_unfolding(x, product), expected.reshape(8, -1), atol=1e-11)


def test_quadrature_recovers_product_plane_and_spectrum():
    nodes, weights = hermegauss(3)
    x = np.stack(np.meshgrid(*[nodes] * 8, indexing='ij'), -1).reshape(-1, 8)
    mass = np.stack(np.meshgrid(*[weights / weights.sum()] * 8, indexing='ij'), -1).reshape(-1, 8).prod(1)
    active = [1, 3, 4, 6]
    basis, singular = P.tensor_plane(x, len(x) * mass * x[:, active].prod(1))
    np.testing.assert_allclose(singular, [np.sqrt(6)] * 4 + [0] * 4, atol=1e-10)
    np.testing.assert_allclose(basis @ basis.T, np.diag(np.isin(np.arange(8), active).astype(float)), atol=1e-10)
    np.testing.assert_allclose(P.principal_angles(basis.T, np.eye(8)[active]), 0, atol=1e-4)


@pytest.mark.parametrize('width', [4, 8])
def test_gradient_and_bound(width):
    rng = np.random.default_rng(width)
    z, y = rng.standard_normal((40, width)), rng.standard_normal((40, 2))
    theta = np.concatenate([[.7], rng.standard_normal(4 * width)])
    gradient, step = P.objective(theta, z, y)[1], 1e-6
    numeric = [(P.objective(theta + step * e, z, y)[0] - P.objective(theta - step * e, z, y)[0]) / (2 * step)
               for e in np.eye(len(theta))]
    np.testing.assert_allclose(gradient, numeric, atol=1e-7)
    theta[0] = C.R_MAX
    assert np.abs(P.correlation(theta, 50 * z.reshape(4, 10, width))).max() <= C.R_MAX


def test_dev_selects_start_and_record_hides_vectors():
    axes = O.directions('n3-unit-test')
    x, y, _ = O.cohort('n3-unit-test', 'TRAIN', 1, .8, axes, 512)
    x_dev, y_dev, _ = O.cohort('n3-unit-test', 'DEV', 1, .8, axes, 256)
    starts = P.frames('n3-unit-test', 'STARTS', P.STARTS, O.AXES)
    np.testing.assert_allclose(starts @ starts.transpose(0, 2, 1), np.stack([np.eye(4)] * P.STARTS), atol=1e-12)
    models, private = P.fit_product(P.PLANE, None, starts, x[0], y[0], x_dev[0], y_dev[0])
    scores = [record['dev_qml'] for record in private['starts']]
    assert private['selected_start'] == int(np.argmin(scores))
    assert C.qml(y_dev[0], models[P.PLANE](x_dev[0])).mean() == pytest.approx(min(scores))
    public = P.public_record(axes, private)
    assert 'planes' not in public and len(public['singular_values']) == 8
    assert set(public['offline_principal_angles_deg']) == {'tensor', 'fitted'}


def test_world_names_are_separate():
    assert P.world_key(0, historical=True) == O.world_key(0)
    assert P.world_key(0) != O.world_key(0)
    with pytest.raises(ValueError):
        P.world_key(1, historical=True)


def test_small_comparator_run(tmp_path):
    saved, output = {}, tmp_path / 'n3.csv'
    argv = ['--world', '991', '--train', '256', '--dev', '128', '--cal', '128', '--hold', '4', '--alt', '4',
            '--comparators-only', '--privileged-plane', '--output', str(output)]
    assert P.main(argv, saver=lambda path, rows: saved.update({path: rows})) == 0
    rows = saved[str(output)]
    arms = {P.PLANE, P.RANDOM, P.HERMITE, P.KNOWN}
    assert {row['cell'] for row in rows if row['table'] == 'CELL'} == arms
    assert {row['arm'] for row in rows if row['table'] == 'FORECAST'} == {O.ORACLE, *arms}
    assert {row['world_origin'] for row in rows} == {'FRESH_N3_WORLD'}
    assert sum(row['table'] == 'POLICY' for row in rows) == 5 * 2 * 4
    records = {row['cell']: json.loads(row['value']) for row in rows if row['table'] == 'CELL'}
    assert [len(records[arm]['starts']) for arm in (P.PLANE, P.RANDOM, P.KNOWN)] == [4, 1, 4]
    output.write_text('occupied')
    with pytest.raises(SystemExit):
        P.main(argv, saver=lambda path, rows: None)
