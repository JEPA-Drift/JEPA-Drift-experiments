"""Contracts of T2B: paired starts and seeds, frozen planes, shapes and bounds, role isolation and one smoke cell."""
import inspect

import numpy as np
import pytest
import torch

from experiments import conditional_l4_context as C
from experiments import conditional_l4_predictive_t1 as T
from experiments import conditional_l4_transfer_t2a as X
from experiments import conditional_l4_transfer_t2b as Y

WIDTH = 8


@pytest.fixture(scope='module')
def auxiliary():
    """Small PRETRAIN and AUX_DEV draws with their pooled moment plane."""
    axes = T.orthonormal(np.random.default_rng(3), WIDTH, T.AXES)
    data = [T.auxiliary('test-l4-transfer-t2b', role, n, axes) for role, n in (('PRETRAIN', 512), ('AUX_DEV', 256))]
    return (*data, T.moment_plane(*data[0])[0])


@pytest.fixture(scope='module')
def fitted(auxiliary):
    """All nine arms after two CPU epochs."""
    return Y.fit_arms(*auxiliary, 0, Y.ARMS, 2, 'cpu')


@pytest.fixture(scope='module')
def smoke(tmp_path_factory):
    """One smoke cell through main, logging every fit, the AUX_TEST load and every T1 stream role in call order."""
    saved, events = [], []

    def logged(original, name):
        def call(*args, **kwargs):
            events.append(name or args[1])
            return original(*args, **kwargs)
        return call
    with pytest.MonkeyPatch.context() as patch:
        for module, attribute, name in ((Y, 'fit', 'fit'), (X, 'load_aux_test', 'aux_test'), (T, 'stream', None)):
            patch.setattr(module, attribute, logged(getattr(module, attribute), name))
        path = tmp_path_factory.mktemp('t2b') / 'cell.csv'
        assert Y.main(['--smoke', '--output', str(path)], lambda *args: saved.append(args)) == 0
    return saved[0][1], events


def test_starts_heads_and_batches_are_paired(auxiliary, fitted):
    """Heads and batches match in all arms, bottlenecks within a start; a new init changes all but the order."""
    records = {arm: r.metadata for arm, (_, r) in fitted.items()}
    for key in ('initial_head_sha256', 'batch_order_sha256'):
        assert len({record[key] for record in records.values()}) == 1
    for start in Y.STARTS:
        assert len({records[f'{start}_{o}']['initial_encoder_sha256'] for o in Y.OBJECTIVES}) == 1
    assert len({records[f'{start}_JEPA']['initial_target_sha256'] for start in Y.STARTS}) == 1
    assert records['POOLED_JEPA']['initial_encoder_sha256'] == records['POOLED_FROZEN_JEPA']['initial_encoder_sha256']
    other = Y.fit_arms(*auxiliary, 1, ('RANDOM_DIRECT',), 2, 'cpu')['RANDOM_DIRECT'][1].metadata
    same = [other[k] == records['RANDOM_DIRECT'][k]
            for k in ('initial_encoder_sha256', 'initial_head_sha256', 'batch_order_sha256')]
    assert same == [False, False, True]
    plane = Y.random_plane(0, WIDTH)
    np.testing.assert_allclose(plane @ plane.T, np.eye(T.DIM), atol=1e-12)


def test_only_trainable_planes_move(auxiliary, fitted):
    """Frozen arms keep the pooled plane exactly; every trainable bottleneck leaves its start."""
    for arm, (z, r) in fitted.items():
        frozen = not Y.STARTS[Y.ARMS[arm][0]]
        assert (r.metadata['encoder_sha256'] == r.metadata['initial_encoder_sha256']) == frozen
        assert np.array_equal(z.basis, auxiliary[2]) == frozen


def test_shapes_bounds_and_counts(auxiliary, fitted):
    """z has 4 columns, r has 5 bounded ones, and the reported parameter and update counts are the real ones."""
    x = auxiliary[1][0]
    sample = np.random.default_rng(0).standard_normal((6, T.DIM))
    np.testing.assert_allclose(Y.Quadratic()(torch.as_tensor(sample)).numpy(), T.quadratic(sample))
    for arm, (z, r) in fitted.items():
        jepa, trainable = arm.endswith('JEPA'), Y.STARTS[Y.ARMS[arm][0]]
        assert z.encode(x).shape == (len(x), 4) and r.encode(x).shape == (len(x), 5)
        assert np.abs(r.encode(1e3 * x)).max() <= C.R_MAX
        record = r.metadata
        assert record['parameters_trainable'] == 32 * trainable + 645 + 387 * jepa
        assert (record['parameters_deployed_z'], record['parameters_deployed_r']) == (32, 677 + 30 * jepa)
        assert record['optimizer_updates'] == 4 and 1 <= record['selected_epoch'] <= 2


def test_training_reaches_no_evaluation_role(smoke):
    """Fitters accept no axes, world or evaluation data; AUX_TEST and target streams open only after the last fit."""
    for function in (Y.build, Y.fit, Y.fit_arms):
        assert not {'axes', 'observed', 'aux_test', 'namespace', 'world'} & set(inspect.signature(function).parameters)
    events = smoke[1]
    last, test = max(i for i, event in enumerate(events) if event == 'fit'), events.index('aux_test')
    assert events.count('fit') == 9 and events.count('aux_test') == 1 and last < test
    assert set(events[:test]) == {'GENERATOR', 'PRETRAIN', 'AUX_DEV', 'fit'}
    assert {'TRAIN', 'DEV', 'CAL', 'HOLD', 'ALT'} <= set(events[test:])


def test_smoke_rows_are_complete_and_aggregate(smoke):
    """Every arm has both probe inputs, probe sizes match within an input, and frozen z equals the T1 plane."""
    rows, tables = smoke[0], {}
    for row in rows:
        tables.setdefault(row['table'], []).append(row)
    assert {k: len(tables[k]) for k in ('DIAGNOSTIC', 'FORECAST', 'POLICY', 'CONTRAST')} == dict(
        DIAGNOSTIC=21, FORECAST=44, POLICY=88, CONTRAST=900)
    assert 'FAILURE' not in tables and {row['alpha'] for row in tables['POLICY']} == {X.ALPHA}
    assert all(v is None or isinstance(v, (str, int, float)) for row in rows for v in row.values())
    sizes = {(row['probe_input'], row['probe']): row['target_fitted_parameters']
             for row in tables['FORECAST'] if row['probe_input']}
    assert sizes == {('z4', 'LINEAR'): 5, ('z4', 'QUADRATIC'): 15, ('r5', 'LINEAR'): 6, ('r5', 'QUADRATIC'): 21}
    same = [row['delta'] for row in tables['CONTRAST'] if row['arm'] == 'POOLED_FROZEN_JEPA.z4'
            and row['reference'] == Y.PLANE and row['count_matched']]
    assert len(same) == 9 and not any(same)


def test_cli_refuses_overwrite_and_off_plan_arms(tmp_path):
    """Existing outputs and arm selections outside the A32768 diagnostic subset stop before any work."""
    path, saved = tmp_path / 'old.csv', []
    path.write_text('keep')
    new = str(tmp_path / 'new.csv')
    for argv in (['--smoke', '--output', str(path)], ['--arms', 'POOLED_JEPA', '--output', new],
                 ['--smoke', '--aux', '32768', '--output', new],
                 ['--aux', '32768', '--arms', 'RANDOM_JEPA', '--output', new]):
        with pytest.raises(SystemExit):
            Y.main(argv, lambda *args: saved.append(args))
    assert path.read_text() == 'keep' and not saved
    assert set(Y.DIAGNOSTIC) < set(Y.ARMS) and Y.parser().parse_args(['--output', new]).device is None
