import io
from pathlib import Path

import pandas as pd
import pytest

from experiments import jr04_runner as runner
from experiments import jr_gaussian_state as state
from jepadrift.pipelines import save_fair_csv


@pytest.mark.parametrize('status', ['NONFINITE', 'NO_ELIGIBLE_CHECKPOINT', 'NOT_EVALUABLE'])
def test_replication_aggregates_terminal_seed_once_with_all_neighbors(tmp_path, monkeypatch, status):
    results = {f'G1-{fit}-{seed}': {'fit_id': fit, 'network_seed': seed, 'recipe': 'G1',
                                    'status': 'PASS', 'readout_check': 'PASS'} for fit, seed in runner.RUNS['REPLICATION']}
    failed = results['G1-201-22']
    failed.update(status=status, checkpoint_id=None)
    del failed['readout_check']
    visited = []

    def evidence(path, binding):
        assert binding == state.digest(['fixture', 'REPLICATION', 'G1', *map(int, path.name.split('-')[1:])])
        return results[path.name] if path.name in visited else None

    def pool(commands, _cpus, _start):
        for command in commands:
            recipe, fit, seed = [command[command.index(key) + 1] for key in ('--recipe', '--fit', '--seed')]
            visited.append(f'{recipe}-{fit}-{seed}')

    monkeypatch.setattr(runner, 'checkpoint_path', lambda _design, _phase, *task: Path(runner.task_id(*task)))
    monkeypatch.setattr(runner, 'task_evidence', evidence)
    monkeypatch.setattr(runner, 'run_pool', pool)
    records = {'FREEZE_RECIPE': ('f' * 64, {'recipe': 'G1', 'screen_pass': 5})}
    report, _ = runner.phase_work('REPLICATION', 'fixture', records, {}, {}, {'cpu_jobs': 10}, tmp_path, '', tmp_path)
    assert report['status'] == 'HEALTH_REPLICATION_FAILED' and report['G5'] == 'FAIL'
    assert visited == list(results)
    assert report['runs'].count(failed) == 1
    assert [row['status'] for row in report['runs']].count('PASS') == 8
    failed.update(status='PASS', readout_check='PASS', health={'G0': 'FAIL'})
    with pytest.raises(state.StageCorrupt, match='G0'):
        runner.replication_gate(records['FREEZE_RECIPE'][1], list(results.values()))


@pytest.mark.parametrize(
    'terminal_phase, terminal_status',
    [('SCREEN', 'NO_ELIGIBLE_CHECKPOINT'), ('ABLACTIONS', 'NO_HEALTHY_MODEL'),
     ('FREEZE_RECIPE', 'NO_HEALTHY_MODEL'), ('REPLICATION', 'HEALTH_REPLICATION_FAILED'),
     ('DEV_READOUT', 'NUMERIC_READOUT_UNSAFE')],
)
def test_science_stop_exports_verified_prefix_without_running_downstream(tmp_path, terminal_phase, terminal_status):
    def fit(identifier, seed, status):
        return {'recipe': 'G1', 'fit_id': identifier, 'network_seed': seed, 'status': status,
                'history': [{'epoch': 1, 'step': 1, 'objective': .7, 'raw_mse': .8, 'gates': {'G0': 'PASS'}}]}

    reports = {
        'PRE_SCREEN': {'status': 'PASS'},
        'SCREEN': {'status': 'PASS', 'runs': [fit(100, 11, 'NO_ELIGIBLE_CHECKPOINT')]},
        'ABLACTIONS': {'status': 'PASS', 'contrasts': [{'recipe': 'G1', 'fit_id': 100, 'network_seed': 11,
                                                      'best_epoch': None, 'best_raw_epoch': 1}]},
        'FREEZE_RECIPE': {'status': 'PASS', 'ranked': [], 'recipe': 'G1'},
        'REPLICATION': {'status': 'PASS', 'G5': 'PASS', 'runs': [fit(200, 21, 'PASS'), fit(201, 22, 'NONFINITE')]},
        'DEV_READOUT': {'status': 'NUMERIC_READOUT_UNSAFE',
                        'checks': {'primary': {'D1': {'status': 'NUMERIC_READOUT_UNSAFE', 'center_error': .62}}}},
    }
    reports[terminal_phase]['status'] = terminal_status
    prefix = runner.PHASES[:runner.PHASES.index(terminal_phase) + 1]
    with runner.directory(tmp_path) as fd:
        digests = {phase: runner.seal(fd, 'fixture', phase, 'seeds', reports[phase], {}) for phase in prefix}
        records, available = runner.stages(fd, 'fixture')
        assert available == ['EXPORT']
        for downstream in set(runner.PHASES) - set(prefix) - {'EXPORT'}:
            with pytest.raises(state.StageGap):
                runner.seal(fd, 'fixture', downstream, 'seeds', {'status': 'PASS'}, {})
        report, tables = runner.phase_work('EXPORT', 'fixture', records, {}, {}, {}, tmp_path, '', tmp_path)
        runner.seal(fd, 'fixture', 'EXPORT', 'seeds', report, tables)
        assert runner.sequence(fd, 'fixture') == []
        assert set(tmp_path.iterdir()) == {tmp_path / phase for phase in (*prefix, 'EXPORT')}
        manifest = state.loads(state.read_regular(fd, 'EXPORT/manifest.json', 2**20))
        assert report['status'] == manifest['status'] == terminal_status
        assert manifest['upstream']['phase_sha256'] == digests
        assert manifest['upstream']['parent_sha256'] == digests[terminal_phase]
        omitted = manifest['counts']['omitted_tables']
        assert omitted and 'training_metrics.csv' in tables
        assert all(name not in tables and reason == terminal_status for name, reason in omitted.items())
        assert sorted(file['path'] for file in manifest['files']) == sorted((*tables, 'report.json'))
        assert ('readout_comparisons.csv' in tables) == (terminal_phase == 'DEV_READOUT')
        for name, raw in tables.items():
            saved = state.read_regular(fd, f'EXPORT/{name}', 2**20)
            assert saved == raw
            table = pd.read_csv(io.BytesIO(saved), float_precision='round_trip')
            stream = io.StringIO()
            save_fair_csv(table, stream)
            assert stream.getvalue().encode() == saved
        issues = pd.read_csv(io.BytesIO(tables['issues.csv']), float_precision='round_trip')
        assert set(issues.loc[issues['severity'] == 'OMITTED_TABLE', 'unit']) == omitted.keys()
        assert terminal_status in set(issues['code'])
        if terminal_phase == 'DEV_READOUT':
            assert 'DEV_TRAJECTORIES' in issues['detail'].str.cat(sep=' ')
        (tmp_path / terminal_phase / 'report.json').write_bytes(b'{}\n')
        with pytest.raises(state.StageCorrupt):
            runner.stages(fd, 'fixture')


def test_screen_and_ablations_emit_the_scientific_stop_from_fit_records(tmp_path, monkeypatch):
    results = {f'{recipe}-{fit}-{seed}': {'fit_id': fit, 'network_seed': seed, 'recipe': recipe,
                                          'status': 'PASS' if recipe == 'L0' else 'NO_ELIGIBLE_CHECKPOINT',
                                          'best_raw_epoch': 1}
               for recipe in runner.RECIPES for fit, seed in runner.RUNS['SCREEN']}
    monkeypatch.setattr(runner, 'checkpoint_path', lambda _design, _phase, *task: Path(runner.task_id(*task)))
    monkeypatch.setattr(runner, 'task_evidence', lambda path, _binding: results[path.name])
    monkeypatch.setattr(runner, 'run_pool', lambda commands, *_: commands == [] or pytest.fail('sealed fit relaunched'))
    report, _ = runner.phase_work('SCREEN', 'fixture', {}, {}, {}, {'cpu_jobs': 1}, tmp_path, '', tmp_path)
    assert report['status'] == 'NO_ELIGIBLE_CHECKPOINT'
    results['G1-100-11'].update(status='PASS', best_epoch=1)
    report, _ = runner.phase_work('SCREEN', 'fixture', {}, {}, {}, {'cpu_jobs': 1}, tmp_path, '', tmp_path)
    assert report['status'] == 'PASS'
    ablations, _ = runner.phase_work('ABLACTIONS', 'fixture', {'SCREEN': ('s' * 64, report)},
                                    {}, {}, {}, tmp_path, '', tmp_path)
    assert ablations['status'] == 'NO_HEALTHY_MODEL' and len(ablations['contrasts']) == 15
    with runner.directory(tmp_path) as fd:
        runner.seal(fd, 'fixture', 'PRE_SCREEN', 'seeds', {'status': 'PASS'}, {})
        with pytest.raises(state.StageCorrupt):
            runner.seal(fd, 'fixture', 'SCREEN', 'seeds', {'status': 'BLOCKED_INTEGRITY'}, {})
        assert runner.sequence(fd, 'fixture') == ['SCREEN']
