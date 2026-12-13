import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments import jr04_runner as runner
from experiments import jr_gaussian_state as state


@pytest.mark.parametrize(('value', 'seconds'), [
    ('2d 23h 54min', 258840),
    ('1w', 604800),
    ('23h 59min 59s', 86399),
    ('4w 2d', 2592000),
    ('11month 4w 2d 4h 30min', 31536000),
    ('1y 11month 2w 5d 22h 30min', 62208000),
])
def test_systemd_duration_matches_seconds(value, seconds):
    parser = getattr(runner, 'parse_duration', runner.shared.parse_duration)
    assert parser(value) == seconds


@pytest.mark.parametrize('value', ['infinity', '258840', '2d  23h', '1d '])
def test_systemd_duration_rejects_noncanonical_values(value):
    parser = getattr(runner, 'parse_duration', runner.shared.parse_duration)
    with pytest.raises(state.AuthorityRefused, match='unbounded or unsupported'):
        parser(value)


def test_runner_never_uses_the_jr03_duration_parser():
    assert 'shared.parse_duration' not in Path(runner.__file__).read_text()


@pytest.mark.parametrize(('phase', 'wall', 'runtime', 'over_budget'), [
    ('SCREEN', 259200, '2d 23h 54min', False),
    ('REPLICATION', 172800, '1d 23h 59min', False),
    ('SCREEN', 259200, '2d 23h 59min 1s', True),
])
def test_multiday_reservation_includes_stop_grace(tmp_path, monkeypatch, phase, wall, runtime, over_budget):
    design, session = 'fixture', '4b8c2c69-15f6-4d18-b8fe-11feceaff707'
    unit = f'jepa-jr04-{session}.service'
    job = tmp_path / 'logs/jepa-gaussian-repair/jr04' / design / session
    cgroup = tmp_path / unit
    job.mkdir(parents=True)
    cgroup.mkdir()
    (cgroup / 'memory.max').write_text(str(64 * 2**30))
    reservation = {'state': 'RESERVED', 'session': session, 'unit': unit, 'design_id': design,
                   'thread': 'jr', 'go_sha256': 'go', 'source_seal_sha256': 'seal', 'phase': phase, 'workers': 8,
                   'cpu_jobs': 21 if phase == 'SCREEN' else 10, 'cpu_seconds': 8 * wall,
                   'wall_seconds': wall, 'disk_bytes': 29 * 2**30}
    raw = state.dumps(reservation)
    (job / 'reservation.json').write_bytes(raw)
    budget = {'planned_jobs_by_phase': {'SCREEN': 20, 'REPLICATION': 9},
              'wall_seconds_unit_by_phase': {'SCREEN': 86400, 'REPLICATION': 86400},
              'ram_bytes_per_unit': 8 * 2**30, 'ram_bytes_aggregate': 64 * 2**30,
              'disk_bytes_total': 64 * 2**30, 'scratch_bytes_per_unit': 2**28}
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'cgroup', lambda: cgroup)
    monkeypatch.setattr(os, 'sched_getaffinity', lambda _pid: set(range(8)))
    monkeypatch.setattr(runner.subprocess, 'run', lambda *_a, **_k: SimpleNamespace(
        stdout=f'RuntimeMaxUSec={runtime}\nTimeoutStopUSec=1min\nKillMode=control-group\n'))
    args = (job, runner.shared.sha(raw), design, {'source_seal_sha256': 'seal', 'budget': budget},
            {'device_and_profile': {'concurrent_scientific_units': 8}}, {'authorized_thread': 'jr', 'go_sha256': 'go'})
    if over_budget:
        with pytest.raises(state.AuthorityRefused, match='cgroup limits exceed'):
            runner.bound_reservation(*args)
    else:
        assert runner.bound_reservation(*args) == (reservation, cgroup)


@pytest.mark.parametrize('scenario', ['matching', 'budget', 'digest', 'go_path'])
def test_authority_binds_replacement_matrix_path_and_budget(tmp_path, monkeypatch, scenario):
    coord = tmp_path / 'coord'
    coord.mkdir()

    def write(path, value):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = state.dumps(value)
        target.write_bytes(raw)
        return runner.shared.sha(raw)

    config = {'schema': 'jepa_gaussian_repair/jr04_config/1', 'mode': 'TRAIN_DEV', 'n': 239,
              'seed_root': 2026121003, 'batch_days': 64, 'horizon': 250, 'tau': 1}
    env_path = 'prompts/ENVIRONMENT.json'
    environment = {'threads': 1}
    matrix_path = 'prompts/MATRIX-JR04-TRAIN-DEV-AMENDMENT.json'
    profile = {'profile_path': runner.PROFILE, 'profile_sha256': write(runner.PROFILE, {'selected_workers': 8})}
    budget = {'cpu_jobs': 47, 'cpu_seconds_total': 4857297, 'wall_seconds_total': 623699}
    matrix = {'seeds': {'root': 2026121003}, 'budget': budget,
              'device_and_profile': {**profile, 'concurrent_scientific_units': 8}}
    historical = 'prompts/MATRIX-JR04-TRAIN-DEV.json'
    write(historical, {**matrix, 'budget': {**budget, 'cpu_jobs': 48}})
    if scenario == 'budget':
        matrix['budget'] = {**budget, 'cpu_jobs': 48}
    matrix_sha = write(matrix_path, matrix)
    config_sha = write(runner.CONFIG, config)
    manifest_path = 'prompts/SOURCE-MANIFEST-JR04-TRAIN-DEV.json'
    manifest = {runner.CONFIG: config_sha}
    manifest_sha = write(manifest_path, manifest)
    seal_sha = write(runner.SEAL, {'schema': runner.shared.SEAL_SCHEMA, 'config_path': runner.CONFIG,
                                  'config_sha256': config_sha, 'source_manifest_path': manifest_path,
                                  'source_manifest_sha256': manifest_sha})
    desc = {**profile, 'config_sha256': config_sha, 'matrix_path': matrix_path, 'matrix_sha256': matrix_sha,
            'environment_path': env_path, 'environment_id': write(env_path, environment),
            'source_manifest_sha256': manifest_sha, 'source_seal_sha256': seal_sha, 'budget': budget,
            'seed_registry_sha256': state.digest(matrix['seeds']), 'phase_order': list(runner.PHASES),
            'gate_margins': {}, 'retry': {}, 'scope': {}, 'upstream': {}}
    design = write(runner.DESCRIPTOR, desc)
    grant = {**desc, 'kind': 'JR04_TRAIN_DEV_GO', 'decision': 'GO', 'authority': 'fixture',
             'design_id': design, 'descriptor_sha256': design}
    if scenario == 'go_path':
        grant['matrix_path'] = historical
    go_path = coord / 'GO-JR04-TRAIN-DEV.json'
    go_sha = write(go_path, grant)
    write(coord / 'coordination.json', {'threads': {'c': 'c', 'jr': 'jr'}, 'scientific_gos': {design: {
        'status': 'REGISTERED_JR04_TRAIN_DEV_GO', 'writer_thread': 'c', 'authorized_thread': 'jr',
        'go_path': str(go_path), 'go_sha256': go_sha}}})
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'COORD', coord)
    monkeypatch.setenv('CODEX_THREAD_ID', 'jr')
    monkeypatch.setattr(runner.shared, 'runtime_environment', lambda: environment)
    if scenario == 'matching':
        loaded_design, loaded_desc, loaded_matrix, _, loaded_manifest = runner.authority()
        assert (loaded_design, loaded_desc, loaded_matrix, loaded_manifest) == (design, desc, matrix, manifest)
    elif scenario == 'budget':
        with pytest.raises(state.NotGranted, match='allocations'):
            runner.authority()
    elif scenario == 'go_path':
        with pytest.raises(state.NotGranted, match='signed GO and descriptor disagree'):
            runner.authority()
    else:
        write(matrix_path, {**matrix, 'tampered': True})
        with pytest.raises(state.AuthorityRefused, match='MATRIX-JR04-TRAIN-DEV-AMENDMENT.json differs'):
            runner.authority()
