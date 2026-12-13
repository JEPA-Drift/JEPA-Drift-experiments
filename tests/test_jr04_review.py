import io
import os
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import jr04_dev as dev
from experiments import jr04_runner as runner
from experiments import jr04_training as train
from experiments import jr_gaussian_eval as readout
from experiments import jr_gaussian_state as state
from experiments.jr03_kernels import plain
from jepadrift.pipelines import save_fair_csv


def test_nonfinite_seed_is_terminal_but_integrity_is_not_an_outcome(tmp_path, monkeypatch):
    rows, valid = train.fixture_rows(32, 32, 16, 0)
    original = train.model._losses
    result = []
    for index in range(3):
        path = tmp_path / str(index)
        path.mkdir()
        if index == 1:
            monkeypatch.setattr(train.model, '_losses', lambda *_: {
                'pretext': train.torch.tensor([float('nan')]), 'variance': 0., 'covariance': 0.})
        else:
            monkeypatch.setattr(train.model, '_losses', original)
        with runner.directory(path) as fd:
            _, outcome = train.fit(rows, valid, train.fixture_spec('G1', index, epochs=1), train.EpochStore(fd, str(index)))
        result.append(outcome['status'])
    assert result[1] == 'NONFINITE'
    assert all(result[index] in {'PASS', 'NO_ELIGIBLE_CHECKPOINT'} for index in (0, 2))

    path = tmp_path / 'integrity'
    path.mkdir()

    def broken(*_args, **_kwargs):
        raise state.StageCorrupt('fixture integrity failure')

    monkeypatch.setattr(train.model, 'precision_check', broken)
    with runner.directory(path) as fd, pytest.raises(state.StageCorrupt, match='fixture integrity failure'):
        train.fit(rows, valid, train.fixture_spec('G1', 3, epochs=1), train.EpochStore(fd, 'integrity'))


@pytest.fixture
def dev_lineage(tmp_path, monkeypatch):
    frozen = {'s': [1.25] * 239, 'b': [0.0] * 239}
    network = train.model.build('G1', 239, train.fixture_spec('G1', 0, epochs=1)['seeds']['init'], device='cpu')
    checkpoint = {'best': network.state_dict(), 'frozen': frozen}
    checkpoint_id = runner.checkpoint_identity(checkpoint)
    primary = {'status': 'PASS', 'recipe': 'G1', 'fit_id': 200, 'network_seed': 21, 'checkpoint_id': checkpoint_id,
               'frozen': frozen, 'epoch_header_sha256': 'e' * 64}
    evidence = dict(primary)
    records = {'FREEZE_RECIPE': ('f' * 64, {'recipe': 'G1'}),
               'REPLICATION': ('a' * 64, {'status': 'PASS', 'runs': [primary]})}
    features = np.random.default_rng(np.random.SeedSequence(13)).standard_normal((32, 8))
    cell = readout.fit_readout(features, 'D0', floor=1e-8)

    calibration = readout.calibrate(np.arange(20, dtype=float), .05)
    dev_result = {'status': 'PASS', 'readout_class': 'D0', 'policy': 'FULL', 'cells': {'primary': plain(cell)},
                  'thresholds': {'primary': calibration}, 'checks': {}, 'dev_metrics': {},
                  'paths': [{'role': 'DEV_CAL', 'family': 'NONE', 'path_id': i, 'cell': 'primary', 'maximum': float(i),
                             'first': None, 'censored': None, 'row_input_sha256': '7' * 64} for i in range(20)]}
    desc = dict(config_sha256='2' * 64, seed_registry_sha256='3' * 64, environment_id='4' * 64)
    matrix = {'training': {'mask_bank_size': 8}, 'dev_readout': {'squared_prior': .01}}

    class Store:
        def __init__(self, _fd, _binding):
            pass

        def load(self):
            return checkpoint

    def run_readout(_network, prep):
        np.testing.assert_array_equal(prep[0], evidence['frozen']['s'])
        np.testing.assert_array_equal(prep[1], evidence['frozen']['b'])
        return dev_result

    monkeypatch.setattr(runner, 'checkpoint_path', lambda *_: tmp_path)
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'task_evidence', lambda *_: evidence)
    monkeypatch.setattr(train, 'EpochStore', Store)
    monkeypatch.setattr(dev, 'dev_readout', run_readout)
    monkeypatch.setattr(train, 'panel', lambda *args: pytest.fail(f'DEV refitted the preprocessor: {args!r}'))
    return records, primary, evidence, checkpoint, desc, matrix


@pytest.mark.parametrize('tampering', ['none', 'weights', 'preprocessor', 'readout'])
def test_dev_checkpoint_preprocessor_and_readout_lineage(dev_lineage, tmp_path, tampering):
    records, primary, evidence, checkpoint, desc, matrix = dev_lineage

    def phase(name):
        return runner.phase_work(name, 'fixture', records, desc, matrix, {}, tmp_path, 'digest', tmp_path)

    if tampering == 'weights':
        key = next(iter(checkpoint['best']))
        checkpoint['best'][key] = checkpoint['best'][key] + 1
    if tampering == 'preprocessor':
        evidence['frozen'] = {**evidence['frozen'], 's': [2.0] * 239}
    if tampering in ('weights', 'preprocessor'):
        with pytest.raises(state.StageCorrupt):
            phase('DEV_READOUT')
        return
    result, payloads = phase('DEV_READOUT')
    assert result['checkpoint_id'] == primary['checkpoint_id']
    assert result['readout_ids']['primary'] and result['calibration_ids']['primary']
    assert 'dev-paths.json' in payloads
    dev_path = tmp_path / 'results/jr_gaussian/fixture/DEV_READOUT'
    dev_path.mkdir(parents=True)
    (dev_path / 'dev-paths.json').write_bytes(payloads['dev-paths.json'])
    records['DEV_READOUT'] = ('b' * 64, result)
    if tampering == 'readout':
        result['cells']['primary']['center'][0] += 1
        with pytest.raises(state.StageCorrupt):
            phase('FROZEN_JR_EVAL')
    else:
        _, payloads = phase('FROZEN_JR_EVAL')
        frozen = state.loads(payloads['FROZEN_JR_EVAL.json'])
        assert frozen['checkpoint_id'] == primary['checkpoint_id']
        assert frozen['replication_sha256'] == 'a' * 64 and frozen['dev_readout_sha256'] == 'b' * 64


def test_dev_comparators_and_paired_censor_vectors(tmp_path, monkeypatch):
    data = np.random.default_rng(np.random.SeedSequence(14)).standard_normal((32, 239))
    data *= np.linspace(.5, 3., data.shape[1])
    monkeypatch.setattr(train, 'panel', lambda *_: data)
    monkeypatch.setattr(train.model, 'extract', lambda _net, rows, *_args, **_kwargs: {'odd': rows[:, :8]})
    monkeypatch.setattr(dev.kernels, 'transforms', lambda fit, *_: ({'D1': {'readout_id': str(fit.shape[1])}},
                                                                   {'D1': {'status': 'PASS'}}))
    prep = np.ones(239), np.zeros(239)
    _, cells, _, _ = dev.readout_candidates(object(), prep, 200)
    assert set(cells) == {'primary', 'PCA_COMMON8', 'RANDOM_RES8', 'PCA_HIST20'}
    assert cells['PCA_HIST20']['readout_id'] == '20'
    monkeypatch.setitem(train.ROLES, 'DEV_READOUT', {'DEV_CAL': 3, 'DEV_NULL': 2, 'DEV_ALT': 2})
    monkeypatch.setattr(train, 'path_rows', lambda _role, _family, ordinal: data + ordinal)
    monkeypatch.setattr(dev.kernels, 'scores', lambda rows, *_: {
        'maxima': np.array([4.]), 'first': np.array([-1 if rows[0, 0] < 0 else 4])})
    monkeypatch.setattr(readout, 'calibrate', lambda *_: {'threshold': 3.})
    report = dev.dev_readout(object(), prep)
    paths = report['paths']
    assert len(paths) == len(cells) * (3 + 2 + 2 * len(train.FAMILIES))
    for row in paths:
        if row['role'] != 'DEV_CAL':
            assert row['censored'] == (row['first'] == -1)
        assert len(row['row_input_sha256']) == 64
    with runner.directory(tmp_path) as fd:
        for phase in runner.PHASES[:5]:
            runner.seal(fd, 'fixture', phase, 'seeds', {'status': 'PASS'}, {})
        runner.seal(fd, 'fixture', 'DEV_READOUT', 'seeds', {'status': 'PASS'}, {'dev-paths.json': state.dumps(paths)})
        assert state.loads(state.read_regular(fd, 'DEV_READOUT/dev-paths.json', 2**20)) == paths


def test_pool_preserves_neighbors_and_restarts_only_the_missing_fit(monkeypatch):
    visits, completed, integrity = [], set(), False

    class Process:
        def __init__(self, argv, **kwargs):
            self.name = argv[-1]
            visits.append(self.name)
            self.pid = len(visits)
            self.returncode = None
            assert kwargs['close_fds'] is True

        def wait(self, timeout=None):
            if self.returncode is None:
                self.returncode = (78 if integrity else 75) if self.name == 'interrupted' else 0
                if self.returncode == 0:
                    completed.add(self.name)
            return self.returncode

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = -15

    monkeypatch.setattr(runner.subprocess, 'Popen', Process)
    commands = [['launch', label] for label in ('before', 'interrupted', 'after', 'last')]
    with pytest.raises(state.StageGap):
        runner.run_pool(commands, [0, 1])
    assert completed == {'before', 'after', 'last'}
    missing = [command for command in commands if command[-1] not in completed]
    assert missing == [['launch', 'interrupted']]
    integrity = True
    before = len(visits)
    with pytest.raises(state.StageCorrupt):
        runner.run_pool(missing + [['launch', 'must-not-start']], [0])
    assert visits[before:] == ['interrupted']


@pytest.mark.parametrize('cpu', [60, 240])
def test_reservation_cpu_covers_real_concurrency(tmp_path, monkeypatch, cpu):
    design, session = 'fixture', '4b8c2c69-15f6-4d18-b8fe-11feceaff707'
    unit = f'jepa-jr04-{session}.service'
    job = tmp_path / 'logs/jepa-gaussian-repair/jr04' / design / session
    job.mkdir(parents=True)
    cgroup = tmp_path / unit
    cgroup.mkdir()
    (cgroup / 'memory.max').write_text(str(4 * 2**30))
    raw = state.dumps(dict(state='RESERVED', session=session, unit=unit, design_id=design, thread='jr',
                           go_sha256='go', source_seal_sha256='seal', phase='SCREEN', workers=4,
                           cpu_jobs=5, cpu_seconds=cpu, wall_seconds=60, disk_bytes=9 * 2**30))
    (job / 'reservation.json').write_bytes(raw)
    budget = {'planned_jobs_by_phase': {'SCREEN': 20}, 'wall_seconds_unit_by_phase': {'SCREEN': 100},
              'ram_bytes_per_unit': 2**30, 'ram_bytes_aggregate': 8 * 2**30, 'disk_bytes_total': 16 * 2**30,
              'scratch_bytes_per_unit': 2**20}
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'cgroup', lambda: cgroup)
    monkeypatch.setattr(os, 'sched_getaffinity', lambda _pid: {0, 1, 2, 3})
    monkeypatch.setattr(runner.subprocess, 'run', lambda *_a, **_k: SimpleNamespace(
        stdout='RuntimeMaxUSec=45s\nTimeoutStopUSec=15s\nKillMode=control-group\n'))

    def read():
        return runner.bound_reservation(job, runner.shared.sha(raw), design,
                                        {'source_seal_sha256': 'seal', 'budget': budget},
                                        {'device_and_profile': {'concurrent_scientific_units': 4}},
                                        {'authorized_thread': 'jr', 'go_sha256': 'go'})

    if cpu == 60:
        with pytest.raises(state.AuthorityRefused, match='budget'):
            read()
    else:
        assert read()[0]['cpu_seconds'] == 240


@pytest.mark.parametrize('excess', ['cpu', 'disk', 'count'])
def test_prior_reservation_rejects_excess_cgroup_or_storage(tmp_path, excess):
    old, job = tmp_path / 'old', tmp_path / 'new'
    old.mkdir()
    reservation = {'session': 'old', 'design_id': 'design', 'phase': 'SCREEN', 'cpu_jobs': 3,
                   'cpu_seconds': 100, 'wall_seconds': 50, 'disk_bytes': 400}
    raw = state.dumps(reservation)
    (old / 'reservation.json').write_bytes(raw)
    receipt = {'reservation_sha256': runner.shared.sha(raw), 'ledger': 'CLOSED', 'drained': True, 'exit': 75,
               'cpu_usage_us': 100_000_001 if excess == 'cpu' else 90_000_000, 'wall_seconds': 45,
               'cpu_jobs': 4 if excess == 'count' else 3, 'storage_bytes': 370 if excess == 'disk' else 100,
               'scratch': {'peak_bound_bytes': 50}}
    (old / 'job.receipt.json').write_bytes(state.dumps(receipt))
    (old / 'job.exit').write_text('75\n')
    request = {**reservation, 'session': 'new'}
    budget = {'cpu_jobs': 10, 'cpu_seconds_total': 500, 'wall_seconds_total': 500, 'disk_bytes_total': 2000}
    with pytest.raises(state.AuthorityRefused):
        runner.spend(job, request, budget, {'max_technical_retries_per_unit': 1})


def test_export_has_ten_fair_roundtrip_tables_with_failure_rows(tmp_path):
    healthy = {'recipe': 'G1', 'fit_id': 200, 'network_seed': 21, 'status': 'PASS', 'checkpoint_id': 'model',
               'history': [{'epoch': 1, 'step': 2, 'objective': .5, 'raw_mse': .6, 'gates': {'G0': 'PASS'},
                            'target_controls': {'risk_means': {'model': .5}}, 'gradients': {'pretext': {'norm': 1.}}}],
               'moments': {'n': 32, 'mean': [0.]}, 'probes': {'status': 'PASS', 'masked_gain_id': .2}}
    failed = {'recipe': 'G1', 'fit_id': 100, 'network_seed': 12, 'status': 'NONFINITE', 'reason': 'objective', 'history': []}
    records = {'SCREEN': ('s', {'runs': [failed]}), 'REPLICATION': ('r', {'runs': [healthy]}),
               'ABLACTIONS': ('a', {'contrasts': []}), 'FREEZE_RECIPE': ('f', {'recipe': 'G1', 'ranked': []}),
               'DEV_READOUT': ('d', {'status': 'PASS', 'checks': {}, 'dev_metrics': {}, 'readout_ids': {}, 'calibration_ids': {}}),
               'FROZEN_JR_EVAL': ('e', {'status': 'PASS'})}
    _, payloads = runner.phase_work('EXPORT', 'fixture', records, {}, {}, {}, tmp_path, '', tmp_path)
    names = {'training_metrics.csv', 'target_diagnostics.csv', 'gradient_diagnostics.csv', 'representation_diagnostics.csv',
             'readout_comparisons.csv', 'probe_metrics.csv', 'shift_sensitivity.csv', 'health_gates.csv',
             'candidate_selection.csv', 'issues.csv'}
    assert set(payloads) == names
    common = {'design_id', 'phase_id', 'fit_id', 'network_seed', 'recipe', 'role', 'checkpoint_id', 'readout_id', 'calibration_id'}
    for name in sorted(names):
        text = payloads[name].decode()
        table = pd.read_csv(io.StringIO(text), float_precision='round_trip')
        assert common <= set(table.columns)
        stream = io.StringIO()
        save_fair_csv(table, stream)
        assert stream.getvalue() == text
    assert 'NONFINITE' in payloads['issues.csv'].decode()
