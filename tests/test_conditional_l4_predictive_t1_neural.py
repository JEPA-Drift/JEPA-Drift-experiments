"""Contracts of the T1B auxiliary-only pretraining, frozen encoders, target-only MLP and shared export."""
import inspect
import json

import numpy as np
import pytest
import torch

from experiments import conditional_l4_context as C
from experiments import conditional_l4_predictive_t1 as T
from experiments import conditional_l4_predictive_t1_neural as B

SPACE = 'test-l4-predictive-t1-neural'
COUNTS = dict(aux=512, aux_dev=128, train=(128,), dev=128, cal=2, hold=2, alt=2)


@pytest.fixture(scope='module')
def world():
    """One small p = 8 world."""
    return T.simulate(SPACE, 8, COUNTS)


@pytest.fixture(scope='module')
def arms(world):
    """Four briefly pretrained arms."""
    return B.fit_pretrained(world[0]['PRETRAIN'], world[0]['AUX_DEV'], T.DIM, 7, epochs=2)


def test_pretraining_accepts_auxiliary_rows_only(world, arms):
    """The fitter has no target, axes or rho input, rejects target shapes, and normalizes on PRETRAIN."""
    aux, observed, _ = world
    assert list(inspect.signature(B.fit_pretrained).parameters) == [
        'pretrain', 'aux_dev', 'dim', 'seed', 'epochs', 'device']
    x, y = observed['TRAIN']
    for bad in ((x, y), (x[0], y[0]), (x[0], y[0][:, None])):
        for pair in ((bad, aux['AUX_DEV']), (aux['PRETRAIN'], bad)):
            with pytest.raises(ValueError):
                B.fit_pretrained(*pair, T.DIM, 7, epochs=1)
    for item in arms.values():
        np.testing.assert_array_equal(item.encode.mean, aux['PRETRAIN'][0].mean(0))
        np.testing.assert_array_equal(item.encode.sd, aux['PRETRAIN'][0].std(0))
        assert item.metadata['source_roles'] == dict(
            fit='PRETRAIN', normalizers='PRETRAIN', epoch_selection='AUX_DEV')


def test_arms_share_initialization_and_schedule(arms):
    """Initial encoder, batch order, updates and deployed encoder size match, and training moves each encoder."""
    assert tuple(arms) == B.PRETRAINED
    records = [item.metadata for item in arms.values()]
    for key in ('initial_encoder_sha256', 'batch_order_sha256', 'optimizer_updates', 'parameters_encoder'):
        assert len({record[key] for record in records}) == 1
    for record in records:
        assert record['optimizer_updates'] == 4 and record['chosen_epoch'] in (1, 2)
        assert record['encoder_sha256'] != record['initial_encoder_sha256']
        assert record['dev_qml'] == min(record['dev_qml_history'])
    streams = np.random.SeedSequence(7).spawn(5)
    heads = {B.digest(B.build(arm, 8, T.DIM, B.TASKS, streams, 'cpu')['head']) for arm in B.PRETRAINED}
    assert len(heads) == 1
    learned, shuffled = arms[B.LEARNED].metadata, arms[B.SHUFFLED].metadata
    assert learned['parameters_trained'] == shuffled['parameters_trained']
    assert learned['encoder_sha256'] != shuffled['encoder_sha256']


def test_latent_prediction_is_stopped_at_the_target():
    """The prediction term reaches the encoder and never the target network or decoder."""
    nets = B.build(B.LEARNED, 8, T.DIM, B.TASKS, np.random.SeedSequence(0).spawn(5), 'cpu')
    rng = np.random.default_rng(0)
    x, y, t = (torch.as_tensor(rng.standard_normal(shape), dtype=torch.float32)
               for shape in ((16, 8), (16, B.TASKS, 2), (16, B.TASKS)))
    B.losses(B.LEARNED, nets, x, y, t)['prediction'].backward()
    assert all(v.grad is not None for v in nets['encoder'].parameters())
    assert all(v.grad is None for k in ('target', 'decoder') for v in nets[k].parameters())


def test_encoders_stay_frozen_under_target_probes(world, arms):
    """Target probes leave weights unchanged, and features, forecasts and predictive ranks are finite."""
    observed = world[1]
    for item in arms.values():
        assert not any(v.requires_grad for v in item.encode.net.parameters())
        z = {role: T.embed(item, observed[role][0]) for role in ('TRAIN', 'DEV', 'HOLD')}
        assert z['DEV'].shape == (1, 128, T.DIM) and z['HOLD'].shape == (2, C.DAYS, T.DIM)
        for features in T.PROBES.values():
            model, _ = T.fit_probe(features, z['TRAIN'][0], observed['TRAIN'][1][0], z['DEV'], observed['DEV'][1])
            r = model(z['HOLD'])
            assert r.shape == (2, C.DAYS) and np.isfinite(r).all() and np.abs(r).max() <= C.R_MAX
        assert B.digest(item.encode.net) == item.metadata['encoder_sha256']
        assert 0 <= item.metadata['aux_dev_effective_rank'] <= B.TASKS + 1e-9
        assert len(item.metadata['aux_dev_forecast_eigenvalues']) == B.TASKS


def test_target_only_mlp_returns_one_bounded_forecast(world):
    """The target-only fit uses its own schedule and maps each context to one bounded correlation."""
    (x, y), (dev_x, dev_y) = world[1]['TRAIN'], world[1]['DEV']
    model = B.fit_target((x[0], y[0]), (dev_x[0], dev_y[0]), T.DIM, 7, epochs=2)
    r = T.embed(model, world[1]['HOLD'][0])
    assert r.shape == (2, C.DAYS, 1) and np.abs(r).max() <= C.R_MAX
    assert model.access == 'TARGET_ONLY' and model.metadata['optimizer_updates'] == 4


def test_divergence_is_kept_per_arm(world, monkeypatch):
    """A non-finite loss returns an exception for its arm and leaves the other arms usable."""
    original = B.losses

    def broken(arm, *args):
        return {k: v * (float('nan') if arm == B.FIXED else 1.) for k, v in original(arm, *args).items()}
    monkeypatch.setattr(B, 'losses', broken)
    arms = B.fit_pretrained(world[0]['PRETRAIN'], world[0]['AUX_DEV'], T.DIM, 7, epochs=1)
    assert isinstance(arms[B.FIXED], FloatingPointError)
    assert all(isinstance(item, T.Representation) for arm, item in arms.items() if arm != B.FIXED)


def test_runner_records_failures_only_on_request():
    """A failed arm becomes one FAILURE row when requested and stops the default runner."""
    def fitter(pretrain, aux_dev, dim, seed):
        return dict(BROKEN=FloatingPointError('diverged'))
    argv = (0, 8, T.SMOKE, (.05,), True, fitter)
    rows = T.run(*argv, T.Extension(record_failures=True))
    failed = [row for row in rows if row['table'] == 'FAILURE']
    assert [row['arm'] for row in failed] == ['BROKEN']
    assert json.loads(failed[0]['value']) == dict(error='FloatingPointError', message='diverged')
    with pytest.raises(FloatingPointError):
        T.run(*argv)


def test_cpu_smoke_exports_all_arms_and_both_references(tmp_path):
    """The reduced run exports aggregate rows for every arm, with contrasts against both references."""
    saved = []
    argv = ['--smoke', '--context-dim', '8', '--epochs', '1', '--target-epochs', '1',
            '--output', str(tmp_path / 'new.csv')]
    assert B.main(argv, lambda path, rows: saved.append(rows)) == 0
    rows = saved[0]
    tables = {name: [row for row in rows if row['table'] == name] for name in {row['table'] for row in rows}}
    assert {name: len(tables[name]) for name in tables if name != 'DESIGN'} == dict(
        FORECAST=18, POLICY=144, CONTRAST=990, DIAGNOSTIC=9)
    assert {row['namespace'] for row in rows} == {T.world_key(0, 8, True)}
    assert all(value is None or isinstance(value, (str, int, float)) for row in rows for value in row.values())
    for arm in (*B.PRETRAINED, B.TARGET_ONLY):
        assert {row['reference'] for row in tables['CONTRAST'] if row['arm'] == arm} == {T.REFERENCE, 'MOMENT_PLANE'}
    direct = [row for row in tables['CONTRAST'] if row['arm'] == B.TARGET_ONLY]
    assert {row['reference_probe'] for row in direct} == set(T.PROBES)
    design = {row['item']: json.loads(row['value']) for row in tables['DESIGN']}
    assert design['failures'] == 0 and design['neural_schedule']['epochs'] == 1


def test_existing_output_is_rejected_before_any_work(tmp_path):
    """An existing file stops the neural run and stays untouched."""
    path, saved = tmp_path / 'old.csv', []
    path.write_text('keep')
    with pytest.raises(SystemExit):
        B.main(['--smoke', '--output', str(path)], lambda *args: saved.append(args))
    assert path.read_text() == 'keep' and not saved
