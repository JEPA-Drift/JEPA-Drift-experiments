"""Contracts of the T1A task world, analytic representations, shared probes and aggregate export."""
import numpy as np
import pytest

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C
from experiments import conditional_l4_predictive_t1 as T

SPACE = 'test-l4-predictive-t1'
COUNTS = dict(aux=8192, aux_dev=128, train=(128,), dev=128, cal=2, hold=2, alt=3)


@pytest.fixture(scope='module')
def world():
    """One small p = 8 world."""
    return T.simulate(SPACE, 8, COUNTS)


def test_streams_are_separate_and_nested():
    """Every key has its own stream, reserved purposes are enforced, and row prefixes are stable."""
    keys = [(role, base, purpose) for role in T.ROLES for base in (0, 1)
            for purpose in T.RESERVED.get(role, ('CONTEXT', 'INNOVATION'))]
    draws = [T.stream(SPACE, *key).standard_normal() for key in keys]
    draws += [T.stream(SPACE + '-other', *key).standard_normal() for key in keys]
    assert len(set(draws)) == 2 * len(keys)
    for role, purpose in (('TRAIN', 'AXES'), ('GENERATOR', 'CONTEXT'), ('PRETRAIN', 'PROJECTION')):
        with pytest.raises(ValueError):
            T.stream(SPACE, role, 0, purpose)
    axes = np.eye(4, 8)
    for short, full in zip(T.target(SPACE, 'TRAIN', 1, 128, axes), T.target(SPACE, 'TRAIN', 1, 512, axes)):
        np.testing.assert_array_equal(short, full[:, :128])
    for short, full in zip(T.auxiliary(SPACE, 'PRETRAIN', 64, axes), T.auxiliary(SPACE, 'PRETRAIN', 256, axes)):
        np.testing.assert_array_equal(short, full[:64])


def test_pretrain_sees_only_the_five_observed_tasks(world):
    """Auxiliary outcomes are exactly the five listed pairs, and target arrays carry one pair."""
    aux, observed, privileged = world
    axes = privileged['axes']
    np.testing.assert_allclose(axes @ axes.T, np.eye(4), atol=1e-12)
    assert len(set(T.EDGES)) == 5 and T.HELD_OUT == (2, 3) and T.HELD_OUT not in T.EDGES
    for role, size in (('PRETRAIN', 8192), ('AUX_DEV', 128)):
        x, y = aux[role]
        e = T.stream(SPACE, role, 0, 'INNOVATION').standard_normal((size, 5, 2))
        r = np.stack([T.correlation(x, axes, edge) for edge in T.EDGES], -1)
        assert x.shape == (size, 8) and y.shape == (size, 5, 2)
        np.testing.assert_allclose(y[..., 1], r * e[..., 0] + np.sqrt(1 - r * r) * e[..., 1], atol=1e-12)
    assert set(aux) == {'PRETRAIN', 'AUX_DEV'} and not set(aux) & set(observed)
    assert all(len(data) == 2 and data[1].shape[2:] == (2,) for data in observed.values())
    for call in (lambda: T.auxiliary(SPACE, 'TRAIN', 4, axes), lambda: T.target(SPACE, 'PRETRAIN', 1, 4, axes)):
        with pytest.raises(ValueError):
            call()


def test_alt_and_twin_share_everything_but_the_flip(world):
    """ALT and TWIN share contexts and innovations; only r flips, from day 126, at the exact KL."""
    _, observed, privileged = world
    (x, alt), (twin_x, twin) = observed['ALT'], observed['TWIN']
    null_r, after = privileged['null_r']['ALT'], slice(125, None)
    np.testing.assert_array_equal(x, twin_x)
    np.testing.assert_array_equal(null_r, privileged['null_r']['TWIN'])
    np.testing.assert_array_equal(alt[..., 0], twin[..., 0])
    np.testing.assert_array_equal(alt[:, :125], twin[:, :125])
    np.testing.assert_allclose((alt - twin)[:, after, 1], (-2 * null_r * alt[..., 0])[:, after], atol=1e-12)
    for r in (T.RHO, -T.RHO):
        kl = K.gaussian_covariance_kl([[1., -r], [-r, 1.]], [[1., r], [r, 1.]])
        assert kl == pytest.approx(T.STRENGTH, abs=1e-12)
    with pytest.raises(ValueError):
        T.target(SPACE, 'HOLD', 1, 375, privileged['axes'], flip=True)


def test_moment_plane_recovers_the_axes(world):
    """The five-task moment plane is near the true plane, unlike PCA and a random plane."""
    aux, _, privileged = world
    arms = T.analytic_representations(aux['PRETRAIN'], SPACE)
    errors = {arm: T.plane_error(item.basis, privileged['axes']) for arm, item in arms.items()}
    assert errors['MOMENT_PLANE'] < .3 < min(errors['PCA'], errors['RANDOM'])
    assert errors[T.REFERENCE] < 1e-7
    assert {item.basis.shape for arm, item in arms.items() if arm != T.REFERENCE} == {(T.DIM, 8)}


def test_quadratic_probe_learns_a_bounded_forecast(world):
    """On the true plane the quadratic probe beats r = 0 and stays clipped far outside TRAIN."""
    axes = world[2]['axes']
    (x, y, _), (dev_x, dev_y, _) = T.target(SPACE, 'TRAIN', 1, 2048, axes), T.target(SPACE, 'DEV', 1, 4096, axes)
    z, dev_z = x[0] @ axes.T, dev_x[0] @ axes.T
    model, fit = T.fit_probe(T.quadratic, z, y[0], dev_z, dev_y[0])
    assert fit['penalty'] in T.PENALTIES and fit['probe_parameters'] == 15
    assert T.qml_gain(dev_y[0], model(dev_z)).mean() > 0
    assert np.abs(model(1e3 * z)).max() <= C.R_MAX


def test_smoke_exports_aggregates_through_the_shared_hook(tmp_path):
    """A follow-on identity encoder sees auxiliary data only and ties the raw reference in every contrast."""
    saved, received = [], []

    def follow_on(pretrain, aux_dev, dim, seed):
        received.extend([pretrain[1].shape, aux_dev[1].shape, dim])
        return dict(FOLLOW_ON=T.Representation(lambda x: x, 'h1', 'TEST', 0, 0, 0., {}))
    argv = ['--smoke', '--context-dim', '8', '--output', str(tmp_path / 'new.csv')]
    assert T.main(argv, lambda path, rows: saved.append(rows), follow_on) == 0
    rows = saved[0]
    tables = {name: [row for row in rows if row['table'] == name] for name in {row['table'] for row in rows}}
    assert received == [(1024, 5, 2), (256, 5, 2), T.DIM]
    assert {name: len(tables[name]) for name in tables if name != 'DESIGN'} == dict(
        FORECAST=11, POLICY=88, CONTRAST=264, DIAGNOSTIC=5)
    assert all(value is None or isinstance(value, (str, int, float)) for row in rows for value in row.values())
    assert {row['alpha'] for row in tables['POLICY']} == set(T.ALPHAS)
    twin = [row for row in tables['CONTRAST'] if row['arm'] == 'FOLLOW_ON']
    assert len(twin) == 66 and all(row['layer'] == 'h1' and abs(row['delta']) < 1e-9 for row in twin)
    sizes = {(row['arm'], row['probe']): row['probe_parameters'] for row in tables['FORECAST']}
    assert {sizes[arm, 'QUADRATIC'] for arm in ('MOMENT_PLANE', 'PCA', 'RANDOM')} == {15}


def test_existing_output_is_rejected_before_any_work(tmp_path):
    """An existing file stops the run and stays untouched."""
    path, saved = tmp_path / 'old.csv', []
    path.write_text('keep')
    with pytest.raises(SystemExit):
        T.main(['--smoke', '--output', str(path)], lambda *args: saved.append(args))
    assert path.read_text() == 'keep' and not saved
