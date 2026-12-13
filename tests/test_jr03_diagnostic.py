import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

from experiments import jr03_diagnostic as diagnostic
from experiments import jr_gaussian_state as state


ROOT = Path(__file__).resolve().parents[1]
RUNNER = 'experiments.jr03_diagnostic'


def command(*args):
    module = RUNNER if importlib.util.find_spec(RUNNER) else 'experiments.jr_gaussian'
    return subprocess.run([sys.executable, '-B', '-m', module, *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)


def test_diag_config_preserves_exact_scientific_allocations():
    result = command('inspect', '--config', ROOT / 'configs/jr03_diagnostic.json')
    assert result.returncode == 0, result.stderr
    config = json.loads(result.stdout)
    assert (config['n'], config['horizon'], config['tau'], config['root'], config['batch_days']) == (
        239, 250, 1, 2026121002, 64)
    assert config['allocations'] == {
        'DIAG_FROZEN_FIT': 1000, 'DIAG_FROZEN_CHECK': 1000, 'DIAG_CAL_DEV': 399,
        'DIAG_FROZEN_DEV': {'null': 200, 'per_family': 20, 'families': 4},
        'DIAG_TRAIN': 1000, 'DIAG_VALID': 500, 'DIAG_TEST': 1000,
    }


@pytest.mark.parametrize(('branch', 'phases'), [
    ('A', ['PRE_DIAG', 'A']), ('B', ['PRE_DIAG', 'B_TRAIN', 'B_VALID', 'B_TEST']),
])
def test_n32_fixture_executes_branch_and_accounts_external_scratch(tmp_path, branch, phases):
    result = command('fixture', '--branch', branch, '--scratch', tmp_path, '--scratch-cap', 2**20)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['n'] == 32 and report['scientific'] is False
    assert [row['phase'] for row in report['phases']] == phases
    assert report['scratch']['peak_bound_bytes'] <= 2**20
    assert report['scratch']['retained_bytes'] <= report['scratch']['peak_bound_bytes']
    if branch == 'A':
        assert report['phases'][-1]['status'] == 'FIXTURE_CHECKPOINT'
        assert report['phases'][-1]['variants'] == ['D0', 'D1', 'D2_001', 'D2_010']
    else:
        assert report['phases'][-1]['n_days'] == 96
        assert {'constant', 'id', 'exact', 'shared', 'shuffle', 'oracle'} <= set(report['phases'][-1]['risk'])


def test_b_can_follow_pre_diag_without_historical_checkpoint(tmp_path):
    result = command('fixture', '--branch', 'both', '--missing-a', '--scratch', tmp_path, '--scratch-cap', 2**20)
    assert result.returncode == 0, result.stderr
    rows = json.loads(result.stdout)['phases']
    assert [row['phase'] for row in rows] == ['PRE_DIAG', 'A', 'B_TRAIN', 'B_VALID', 'B_TEST']
    assert rows[1]['status'] == 'HISTORICAL_CHECKPOINT_UNAVAILABLE'
    assert rows[-1]['n_days'] == 96


def test_scratch_limit_refuses_before_writing(tmp_path):
    result = command('fixture', '--branch', 'B', '--scratch', tmp_path, '--scratch-cap', 1)
    assert result.returncode == 78 and 'scratch' in result.stderr.lower(), result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('registration', ['absent', 'missing-file', 'unsigned'])
def test_jr03_i1_refuses_without_valid_go(tmp_path, monkeypatch, capfd, registration):
    root, coord = tmp_path / 'root', tmp_path / 'coordination'
    descriptor = root / diagnostic.DESCRIPTOR
    descriptor.parent.mkdir(parents=True)
    raw = state.dumps({'schema': 'jr03-test-fixture'})
    descriptor.write_bytes(raw)
    coord.mkdir()
    signed = coord / 'GO-JR03-DIAGNOSTIC.json'
    proposal = state.dumps({'kind': 'JR03_DIAGNOSTIC_GO', 'decision': 'PROPOSED_NOT_GRANTED'})
    registry = {'threads': {'c': 'fixture-c', 'jr': 'fixture-jr'}, 'scientific_gos': {}}
    if registration != 'absent':
        registry['scientific_gos'][diagnostic.sha(raw)] = {
            'status': 'REGISTERED_JR03_DIAGNOSTIC_GO', 'writer_thread': 'fixture-c',
            'go_path': str(signed), 'go_sha256': diagnostic.sha(proposal),
        }
    if registration == 'unsigned':
        signed.write_bytes(proposal)
    (coord / 'coordination.json').write_bytes(state.dumps(registry))
    monkeypatch.setattr(diagnostic, 'ROOT', root)
    monkeypatch.setattr(diagnostic, 'COORD', coord)
    monkeypatch.setattr(diagnostic, 'LOCK', coord / 'must-not-open')
    monkeypatch.setenv('CODEX_THREAD_ID', 'fixture-jr')
    baseline = {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}

    result = diagnostic.main(['run', '--phase', 'A', '--job', str(tmp_path / 'absent-job'),
                              '--reservation-sha256', '1' * 64])

    output = capfd.readouterr()
    assert result == 78 and output.err.startswith('NOT_GRANTED:'), (result, output)
    assert output.out == ''
    assert {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()} == baseline
    assert not (tmp_path / 'absent-job').exists() and not (root / 'results').exists()


def test_registered_source_seal_refuses_edited_config_even_with_rewritten_manifest(tmp_path):
    config = tmp_path / 'diag.json'
    manifest = tmp_path / 'sources.json'
    seal = tmp_path / 'seal.json'
    config.write_bytes(b'{"n":239}\n')

    def write_seal():
        manifest.write_bytes(state.dumps({'diag.json': hashlib.sha256(config.read_bytes()).hexdigest()}))
        seal.write_bytes(state.dumps({'schema': 'jepa_gaussian_repair/jr03_source_seal/1',
                                      'config_path': 'diag.json',
                                      'config_sha256': hashlib.sha256(config.read_bytes()).hexdigest(),
                                      'source_manifest_path': 'sources.json',
                                      'source_manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}))
        return hashlib.sha256(seal.read_bytes()).hexdigest()

    registered = write_seal()
    args = ('attest', '--root', tmp_path, '--seal', 'seal.json', '--seal-sha256', registered)
    accepted = command(*args)
    assert accepted.returncode == 0, accepted.stderr
    config.write_bytes(b'{"n":238}\n')
    refused = command(*args)
    assert refused.returncode == 78 and 'diag.json' in refused.stderr, refused.stderr
    write_seal()
    refused = command(*args)
    assert refused.returncode == 78 and 'seal.json' in refused.stderr, refused.stderr


@pytest.mark.parametrize(('parity_error', 'expected'), [(0.0, 'PASS'), (1e-3, 'NUMERIC_READOUT_UNSAFE')])
def test_prep_regressions_a_parity_uses_live_fit_coordinates(monkeypatch, parity_error, expected):
    from experiments import jr03_kernels as kernels

    rows = np.array([[-1.0], [1.0]])
    fit, check = rows.copy(), rows.copy()
    roles = dict(zip(kernels.A_ROLES[:2], (fit, check), strict=True))
    calls = []

    def features(_net, values, _prep, batch, dtype=kernels.torch.float32):
        calls.append((batch, dtype))
        z = np.column_stack((values[:, 0], np.full(len(values), 1e-5)))
        if values[0, 0] > 0:
            z[:, 0] += parity_error
        return z, np.ones_like(z), values[:, 0]

    monkeypatch.setattr(kernels, 'checkpoint', lambda *_: (kernels.torch.nn.Identity(), {'frozen': {'s': 1, 'b': [1]}}))
    monkeypatch.setattr(kernels, 'a_rows', lambda _config, _plan, role, _days: roles[role])
    monkeypatch.setattr(kernels, 'features', features)
    monkeypatch.setattr(kernels, 'transforms', lambda *_: ({}, {}))
    config = {'n': 239, 'batch_days': 64, 'allocations': dict.fromkeys(roles, 2)}

    report, _ = kernels.a_phase(config, {}, {}, None, False)

    assert report['precision']['status'] == expected, report['precision']
    assert calls.count((64, kernels.torch.float32)) == 3, calls
    assert calls.count((64, kernels.torch.float64)) == calls.count((1, kernels.torch.float32)) == 1, calls


def test_prep_regressions_scratch_failed_write_leaves_no_partial_file(tmp_path, monkeypatch):
    scratch = diagnostic.Scratch(tmp_path, 2**20)
    baseline = scratch.report()

    def partial_write(fd, name, raw):
        original(fd, name, raw[:1])
        assert not (tmp_path / 'nested/target').exists()
        raise OSError('injected partial write')

    original = state.write_new
    with monkeypatch.context() as patch:
        patch.setattr(state, 'write_new', partial_write)
        with pytest.raises(OSError, match='injected partial write'):
            scratch.write('nested/target', b'complete')

    assert scratch.report() == baseline
    assert not list(tmp_path.iterdir())
    assert scratch.write('nested/target', b'complete').read_bytes() == b'complete'


def test_prep_regressions_failed_scratch_report_keeps_terminal_receipt(tmp_path, monkeypatch):
    source, campaign, job, cgroup = (tmp_path / name for name in ('source', 'campaign', 'job', 'cgroup'))
    for path in (source, campaign, job, cgroup):
        path.mkdir()
    (cgroup / 'cgroup.procs').write_text(f'{os.getpid()}\n')
    (cgroup / 'cpu.stat').write_text('usage_usec 13\n')
    (cgroup / 'memory.peak').write_text('1024\n')
    reservation = {'phase': 'A', 'design_id': 'design', 'session': str(uuid4())}
    work = Path('/var/tmp') / f'jepa-jr03-{reservation["session"]}'

    def broken_report(_scratch):
        raise state.StageCorrupt('injected scratch audit failure')

    monkeypatch.setattr(diagnostic.Scratch, 'report', broken_report)
    try:
        with diagnostic.directory(source) as root_fd, diagnostic.directory(campaign) as stage_fd:
            with pytest.raises(FileNotFoundError):
                diagnostic.run_phase(root_fd, stage_fd, job, 'reservation', {'missing.py': 'digest'},
                                     {}, {}, {}, reservation, cgroup)
        receipt = state.loads((job / 'job.receipt.json').read_bytes())
        assert receipt['exit'] == int((job / 'job.exit').read_text()) == 78, receipt
        assert receipt['drained'] is True and receipt['ledger'] == 'CLOSED', receipt
        assert receipt['scratch']['peak_bound_bytes'] > 0 and 'scratch' in receipt['errors'], receipt
    finally:
        if work.exists():
            shutil.rmtree(work)


@pytest.mark.parametrize('status', ['HISTORICAL_CHECKPOINT_UNAVAILABLE', 'BLOCKED_HISTORICAL_INTEGRITY'])
def test_prep_regressions_phase_chain_checks_a_before_b(tmp_path, status):
    scratch_dir, stage_dir = tmp_path / 'scratch', tmp_path / 'stage'
    for path in (scratch_dir, stage_dir):
        path.mkdir(mode=0o700)
    scratch = diagnostic.Scratch(scratch_dir, 2**20)
    with diagnostic.directory(stage_dir) as stage_fd:
        def append(phase, report_status='PASS'):
            diagnostic.commit(stage_fd, 'design', phase, 'seeds', {'status': report_status}, {},
                              scratch, session='test')

        assert diagnostic.next_phases(stage_fd, 'design') == ['PRE_DIAG']
        append('PRE_DIAG')
        assert diagnostic.next_phases(stage_fd, 'design') == ['A']
        if status == 'BLOCKED_HISTORICAL_INTEGRITY':
            append('A', status)
            assert diagnostic.next_phases(stage_fd, 'design') == []
            append('B_TRAIN')
            with pytest.raises(state.StageGap):
                diagnostic.next_phases(stage_fd, 'design')
        else:
            append('A', status)
            for phase in ('B_TRAIN', 'B_VALID', 'B_TEST'):
                assert diagnostic.next_phases(stage_fd, 'design') == [phase]
                append(phase)
            assert diagnostic.next_phases(stage_fd, 'design') == []


@pytest.fixture
def jr03_checkpoint_fixture(tmp_path):
    from experiments import jr03_kernels as kernels

    historical = tmp_path / 'historical'
    (historical / 'TRAIN').mkdir(parents=True)
    (historical / 'READOUT').mkdir()
    models = dict(d_model=4, heads=1, layers=1, ffn=8, d=2, pred_hidden=4)
    with kernels.torch.random.fork_rng(devices=[]):
        net = kernels.ca_tjepa.CATJEPANet(**models)
    config = {'config': {'model': models}, 'frozen': {'s': [1.0] * 32, 'b': [0.0] * 32}}
    saved = kernels.ca_tjepa.save_checkpoint(tmp_path / 'fixture-weights', config, net)
    return historical, (saved / 'config.json').read_bytes(), (saved / 'weights.npy').read_bytes()


@pytest.mark.parametrize('case', ['digest', 'manifest-schema', 'config-schema', 'missing',
                                  'path-policy', 'scratch-capacity', 'io-error', 'loader-runtime', 'valid'])
def test_jr03_i2_checkpoint_refusal_keeps_technical_retry_available(tmp_path, monkeypatch,
                                                                     jr03_checkpoint_fixture, case):
    from experiments import jr03_kernels as kernels

    historical, config, weights = jr03_checkpoint_fixture
    if case == 'config-schema':
        config = b'{}'
    files = {'primary.config.json': diagnostic.sha(config), 'primary.weights.npy': diagnostic.sha(weights)}
    train = state.dumps({'files': [] if case == 'manifest-schema' else files})
    readout = state.dumps({'previous': diagnostic.sha(train)})
    (historical / 'TRAIN/manifest.json').write_bytes(train)
    (historical / 'READOUT/manifest.json').write_bytes(readout)
    (historical / 'TRAIN/primary.config.json').write_bytes(config)
    weights_path = historical / 'TRAIN/primary.weights.npy'
    if case == 'path-policy':
        weights_path.symlink_to(tmp_path / 'unreadable-link-target')
    elif case != 'missing':
        weights_path.write_bytes(weights + b'altered' if case == 'digest' else weights)
    desc = {'historical_checkpoint': {'stage_root': str(historical), 'train_manifest_sha256': diagnostic.sha(train),
                                      'readout_manifest_sha256': diagnostic.sha(readout),
                                      'primary_config_sha256': files['primary.config.json'],
                                      'primary_weights_sha256': files['primary.weights.npy'],
                                      'primary_checkpoint_sha256': diagnostic.sha(config + weights)}}
    stage, scratch_path = tmp_path / 'stage', tmp_path / 'scratch'
    stage.mkdir(mode=0o700)
    scratch_path.mkdir(mode=0o700)
    scratch = diagnostic.Scratch(scratch_path, 4096 if case == 'scratch-capacity' else 2**20)
    original_read = state.read_regular

    def failing_read(fd, path, limit):
        if path == 'TRAIN/primary.weights.npy':
            raise OSError('fixture I/O failure')
        return original_read(fd, path, limit)

    def failing_load(_path):
        raise RuntimeError('fixture allocator failure')

    if case == 'io-error':
        monkeypatch.setattr(state, 'read_regular', failing_read)
    if case == 'loader-runtime':
        monkeypatch.setattr(kernels.ca_tjepa, 'load_checkpoint', failing_load)

    if case == 'valid':
        network, record = kernels.checkpoint(desc, scratch)
        assert not network.training and record['frozen']['s'] == [1.0] * 32
        return

    errors = {'path-policy': state.PathRefused, 'scratch-capacity': state.AuthorityRefused,
              'io-error': OSError, 'loader-runtime': RuntimeError}
    with diagnostic.directory(stage) as stage_fd:
        diagnostic.commit(stage_fd, 'fixture', 'PRE_DIAG', 'seeds', {'status': 'SEALED'}, {}, scratch, session='pre')
        if case in errors:
            with pytest.raises(errors[case]):
                kernels.a_phase({'n': 239}, {}, desc, scratch, False)
            assert diagnostic.next_phases(stage_fd, 'fixture') == ['A']
            assert not (stage / 'A').exists()
        else:
            report, payloads = kernels.a_phase({'n': 239}, {}, desc, scratch, False)
            expected = 'HISTORICAL_CHECKPOINT_UNAVAILABLE' if case == 'missing' else 'BLOCKED_HISTORICAL_INTEGRITY'
            assert report['status'] == expected, report
            diagnostic.commit(stage_fd, 'fixture', 'A', 'seeds', report, payloads, scratch, session='a')
            assert diagnostic.next_phases(stage_fd, 'fixture') == (['B_TRAIN'] if case == 'missing' else [])
