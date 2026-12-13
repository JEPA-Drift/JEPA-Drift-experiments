import argparse
import fcntl
import io
import json
import os
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

from experiments import jr03_diagnostic as diagnostic
from experiments import jr_gaussian_state as state
from jepadrift.pipelines import save_fair_csv


def same(actual, expected):
    if not np.isclose(actual, expected, rtol=2e-15, atol=2e-15):
        raise state.StageCorrupt(f'reduction differs: {actual!r} != {expected!r}')


def read_json(fd, name):
    return state.loads(state.read_regular(fd, name, state.PARTITION_CAP))


def csv_round_trip(frame):
    stream = io.StringIO()
    save_fair_csv(frame, stream)
    text = stream.getvalue()
    parsed = pd.read_csv(io.StringIO(text), float_precision='round_trip')
    stream = io.StringIO()
    save_fair_csv(parsed, stream)
    if stream.getvalue() != text:
        raise state.StageCorrupt('CSV bytes changed during the FAIR round trip')
    return text.encode(), parsed


def verified_jobs(logs, phases, design, go_sha256):
    jobs = {}
    for job in sorted(path for path in logs.iterdir() if path.is_dir() and state.SAFE_ID.fullmatch(path.name)):
        with diagnostic.directory(job) as fd:
            raw = state.read_regular(fd, 'reservation.json', 4 * 2**20)
            reservation = state.loads(raw)
            terminal = state.read_regular(fd, 'job.receipt.json', 4 * 2**20)
            receipt = state.loads(terminal)
            code = int(state.read_regular(fd, 'job.exit', 16))
        phase = reservation['phase']
        scratch = receipt['scratch']
        if (phase in jobs or reservation['design_id'] != design or reservation['go_sha256'] != go_sha256
                or not job.name == receipt['session'] == reservation['session'] or receipt['phase'] != phase
                or code != 0 or receipt['exit'] != code or receipt['reservation_sha256'] != diagnostic.sha(raw)
                or receipt['phase_sha256'] != phases[phase][0] or receipt['report_status'] != phases[phase][2]['status']
                or receipt['ledger'] != 'CLOSED' or receipt['drained'] is not True or receipt['fd9'] != 'HELD_DURING_RUN'
                or not 0 <= receipt['wall_seconds'] <= reservation['wall_seconds']
                or not 0 <= receipt['cpu_usage_us'] <= reservation['wall_seconds'] * 10**6
                or not 0 < receipt['memory_peak_bytes'] <= reservation['ram_bytes']
                or not 0 <= scratch['retained_bytes'] <= scratch['peak_bound_bytes'] <= scratch['capacity_bytes']
                or scratch['capacity_bytes'] + state.PARTITION_CAP > reservation['disk_bytes']):
            raise state.StageCorrupt(f'inconsistent scientific reservation or terminal receipt: {phase}')
        jobs[phase] = {**{key: receipt[key] for key in ('session', 'phase_sha256', 'reservation_sha256',
                        'wall_seconds', 'memory_peak_bytes', 'cpu_usage_us', 'report_status', 'fd9')},
                       'receipt_sha256': diagnostic.sha(terminal), 'disk_reserved_bytes': reservation['disk_bytes'],
                       'wall_reserved_seconds': reservation['wall_seconds'],
                       'scratch_peak_bound_bytes': scratch['peak_bound_bytes'], 'scratch_retained_bytes': scratch['retained_bytes']}
    if jobs.keys() != phases.keys():
        raise state.StageGap('missing a drained scientific receipt')
    return jobs


def reduce_b(daily, report, ridge, design):
    controls = tuple(sorted(report['risk']))
    frames = []
    for regime, losses in sorted(daily.items()):
        if tuple(sorted(losses)) != controls or any(len(values) != report['n_days'] for values in losses.values()):
            raise state.StageCorrupt(f'unexpected loss columns or daily allocation: {regime}')
        block = pd.DataFrame(losses, columns=controls)
        if not np.isfinite(block.to_numpy()).all():
            raise state.StageCorrupt('nonfinite daily loss')
        block.insert(0, 'day', np.arange(len(block)))
        block.insert(0, 'regime', regime)
        block.insert(0, 'role', 'DIAG_TEST')
        block.insert(0, 'network_seed', 0)
        block.insert(0, 'fit_id', 2)
        block.insert(0, 'phase_id', 'B_TEST')
        block.insert(0, 'design_id', design)
        frames.append(block)
    if daily.keys() != report['regimes'].keys() or daily.keys() != ridge.keys():
        raise state.StageCorrupt('B roles differ across sealed partitions')
    raw, frame = csv_round_trip(pd.concat(frames, ignore_index=True))
    result = {}
    for regime, block in frame.groupby('regime', sort=True):
        original = report['regimes'][regime]
        arrays = {key: block[key].to_numpy() for key in controls}
        for key in controls:
            if not np.array_equal(arrays[key], daily[regime][key]):
                raise state.StageCorrupt(f'daily loss changed in CSV: {regime}/{key}')
        risk = {key: float(loss.mean()) for key, loss in arrays.items()}
        gain = {model: {reference: 1 - risk[model] / risk[reference] for reference in ('constant', 'id')}
                for model in ('exact', 'oracle', 'shared')}
        for key in controls:
            same(risk[key], original['risk'][key])
        for model, references in gain.items():
            for key, value in references.items():
                same(value, original['gain'][model][key])
        result[regime] = {'risk': risk, 'gain': gain, 'lower95': original['lower95'],
                          'gain_const_ci90': original['gain_const_ci90'], 'n_days': len(block),
                          'probe_coverage_ok': original['probe_coverage_ok'], 'eta': ridge[regime]['eta'],
                          'mean_difference': {key: float((arrays[key] - arrays['shared']).mean())
                                              for key in ('constant', 'id', 'shuffle')}}
    primary = result['primary']
    lower, upper = result['strict']['gain_const_ci90']
    gains = [primary['gain'][model]['id'] for model in ('oracle', 'exact', 'shared')]
    if not primary['probe_coverage_ok'] or not -.02 < lower <= upper < .02:
        status = 'B_INCONCLUSIVE'
    elif gains[0] < .10:
        status = 'PRETEXT_LIMIT_IDENTIFIED'
    elif gains[1] < .10:
        status = 'ESTIMATION_OR_INPUT_UNIDENTIFIED'
    elif gains[2] < .10 or min(primary['lower95'].values()) <= 0:
        status = 'BOTTLENECK_LIMIT_OR_TRAINING_UNIDENTIFIED'
    else:
        status = 'PRETEXT_FEASIBLE'
    if status != report['status']:
        raise state.StageCorrupt(f'B gate disagrees with sealed decision: {status}')
    return raw, result, status


def rows_a(report, scan, geometry, horizon, config, checkpoint, add):
    for role, channels in sorted(geometry.items()):
        allocation = config['allocations'][f'DIAG_FROZEN_{role}']
        for channel, (skew, excess, degenerate) in sorted(channels.items()):
            for coord, (s, e, na) in enumerate(zip(skew, excess, degenerate, strict=True)):
                for metric, value in (('skewness', s), ('excess_kurtosis', e)):
                    add('A', 1, f'DIAG_FROZEN_{role}', 'J03', channel, metric, value, 'A/geometry.json',
                        status='NOT_EVALUABLE' if na else 'COMPUTED', n=allocation, coord=coord, checkpoint=checkpoint)
    for variant, check in sorted(report['check'].items()):
        add('A', 1, 'DIAG_FROZEN_CHECK', variant, 'odd', 'condition', check.get('condition'), 'A/report.json',
            status=check['status'], checkpoint=checkpoint, readout=check.get('readout_id'))
    for cell, calibration in sorted(scan['calibration'].items()):
        maxima = np.asarray(scan['maxima'][cell])
        ordered = np.sort(maxima)
        same(ordered[calibration['order_index']], calibration['order_stat'])
        if (len(maxima) != calibration['n'] or int(np.sum(maxima >= calibration['threshold'])) != calibration['alarms']
                or np.nextafter(calibration['order_stat'], np.inf) != calibration['threshold']):
            raise state.StageCorrupt(f'CAL_DEV order is inconsistent: {cell}')
        add('A', 1, 'DIAG_CAL_DEV', cell, 'NONE', 'threshold', calibration['threshold'],
            'A/scan.json', status=calibration['status'], n=len(maxima), checkpoint=checkpoint,
            calibration=state.digest(calibration))
    rmst = {}
    for family, cells in sorted(scan['first'].items()):
        for cell, first in sorted(cells.items()):
            first = np.asarray(first)
            hit = first != -1
            if not np.all((first[hit] >= 1) & (first[hit] <= horizon)):
                raise state.StageCorrupt(f'alarm outside the sealed DEV horizon: {family}/{cell}')
            rmst[family, cell] = float(np.where(hit, first, horizon).mean())
            for metric, value in (('hit_rate', float(hit.mean())), ('rmst_days', rmst[family, cell])):
                add('A', 1, 'DIAG_FROZEN_DEV', cell, family, metric, value, 'A/scan.json', status='EXPLORATORY',
                    n=len(first), checkpoint=checkpoint, calibration=state.digest(scan['calibration'][cell]))
    f2 = 'F2_STRUCTURED_RESIDUAL'
    for variant, contrast in sorted(report['f2_full_rmst'].items()):
        same(rmst[f2, variant + '_FULL'] - rmst[f2, 'D0_FULL'], contrast['estimate'])
        for metric, value in (('rmst_difference_vs_D0', contrast['estimate']), ('rmst_difference_upper95', contrast['upper95'])):
            add('A', 1, 'DIAG_FROZEN_DEV', variant + '_FULL', f2, metric, value, 'A/report.json',
                status='EXPLORATORY', n=len(scan['first'][f2][variant + '_FULL']), checkpoint=checkpoint,
                calibration=state.digest(scan['calibration'][variant + '_FULL']))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--design', required=True)
    parser.add_argument('--go-sha256', required=True)
    args = parser.parse_args(argv)
    root = diagnostic.ROOT
    raw_desc = (root / diagnostic.DESCRIPTOR).read_bytes()
    if diagnostic.sha(raw_desc) != args.design:
        raise state.NotGranted('export does not belong to the sealed design')
    desc = state.loads(raw_desc)
    campaign = root / 'results/jr_gaussian' / args.design
    logs = root / 'logs/jepa-gaussian-repair/jr03' / args.design
    with diagnostic.directory(campaign) as fd:
        phases = {phase: diagnostic.read_phase(fd, args.design, phase) for phase in diagnostic.PARENTS}
        daily = read_json(fd, 'B_TEST/daily-losses.json')
        ridge = read_json(fd, 'B_VALID/ridge.json')
        scan = read_json(fd, 'A/scan.json')
        geometry = read_json(fd, 'A/geometry.json')
    jobs = verified_jobs(logs, phases, args.design, args.go_sha256)
    day_csv, b, status = reduce_b(daily, phases['B_TEST'][2], ridge, args.design)
    primary = b['primary']
    a_report = phases['A'][2]
    paths = {f'{phase}/{entry["path"]}': entry['sha256']
             for phase, (_, manifest, _) in phases.items() for entry in manifest['files']}
    rows = []

    def add(phase, fit, role, recipe, group, metric, value, source, *, status='COMPUTED', n=None, coord=-1,
            checkpoint=None, readout=None, calibration=None):
        rows.append(dict(design_id=args.design, phase_id=phase, fit_id=fit, network_seed=0, role=role, recipe=recipe,
                         checkpoint_id=checkpoint, readout_id=readout, calibration_id=calibration, group=group,
                         metric=metric, coord=coord, n=n, value=value,
                         status='NOT_EVALUABLE' if value is None and status == 'COMPUTED' else status,
                         source_path=source, source_sha256=paths[source]))

    config = diagnostic.checked_config((root / diagnostic.CONFIG).read_bytes())
    rows_a(a_report, scan, geometry, config['horizon'], config, desc['historical_checkpoint']['primary_checkpoint_sha256'], add)
    for regime, result in b.items():
        for arm, risk in result['risk'].items():
            add('B_TEST', 2, 'DIAG_TEST', arm, regime, 'mse_day', risk, 'B_TEST/daily-losses.json', n=result['n_days'])
        for arm, gains in result['gain'].items():
            for reference, value in gains.items():
                add('B_TEST', 2, 'DIAG_TEST', arm, regime, f'gain_vs_{reference}', value, 'B_TEST/daily-losses.json', n=result['n_days'])
        for key, bound in result['lower95'].items():
            add('B_TEST', 2, 'DIAG_TEST', 'shared', regime, f'delta_vs_{key}_lower95', bound, 'B_TEST/report.json', n=result['n_days'])
        for index, name in enumerate(('gain_vs_constant_lower90', 'gain_vs_constant_upper90')):
            add('B_TEST', 2, 'DIAG_TEST', 'shared', regime, name, result['gain_const_ci90'][index], 'B_TEST/report.json', n=result['n_days'])
        add('B_VALID', 2, 'DIAG_VALID', 'exact', regime, 'selected_ridge_eta', result['eta'], 'B_VALID/ridge.json', n=500)
    keys = ['phase_id', 'role', 'recipe', 'group', 'metric', 'coord']
    frame = pd.DataFrame(rows).sort_values(keys, ignore_index=True)
    if frame.duplicated(keys).any():
        raise state.StageCorrupt('duplicate diagnostic CSV key')
    data_csv, _ = csv_round_trip(frame)
    rank_bounds = phases['B_TEST'][2]['regimes']['primary']['rank_bounds']
    rank8_risk = float(np.mean([mask['8'] for mask in rank_bounds]))
    rank8_gain = 1 - rank8_risk / primary['risk']['id']
    audit = {'schema': 'jepa_gaussian_repair/jr03_export_audit/1', 'design_id': args.design, 'go_sha256': args.go_sha256,
             'A_status': a_report['status'], 'B_status': status, 'B': b, 'A_f2_full_rmst': a_report['f2_full_rmst'],
             'B_primary_rank8_risk_lower_bound': rank8_risk, 'B_primary_rank8_gain_upper_bound_vs_empirical_ID': rank8_gain,
             'rank8_bound_basis': 'mean of eight population mask-specific lower risk bounds; empirical ID denominator',
             'interval_basis': 'sealed paired bootstrap by day or DEV path; CSV replay verifies point reductions',
             'diagnostics_rows': len(frame), 'daily_csv_sha256': diagnostic.sha(day_csv),
             'audit_source_sha256': diagnostic.sha(Path(__file__).read_bytes()), 'jobs': jobs}
    payloads = {'diagnostics.csv': data_csv, 'audit.json': state.dumps(audit)}
    reserved = sum(job['disk_reserved_bytes'] for job in jobs.values())
    if reserved + len(day_csv) + sum(map(len, payloads.values())) > desc['budget']['disk_bytes_total']:
        raise state.AuthorityRefused('export exceeds the scientific disk envelope')
    entries = [{'path': name, 'size': len(raw), 'sha256': diagnostic.sha(raw), 'schema': 'jr03/export/' + name}
               for name, raw in sorted(payloads.items())]
    core = {'design_id': args.design, 'phase': 'EXPORT', 'shard': None, 'role': None, 'status': status,
            'upstream': {'parent_sha256': phases['B_TEST'][0], 'phase_sha256': {phase: row[0] for phase, row in phases.items()}},
            'seed_registry_sha256': desc['seed_plan_sha256'], 'counts': {'diagnostics_rows': len(frame)}, 'files': entries}
    raw_manifest = state.dumps({**core, 'realization_id': state.digest(core)})
    with (diagnostic.COORD / '.authority.lock').open('rb') as guard, diagnostic.directory(campaign) as fd:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if 'EXPORT' in os.listdir(fd):
            raise state.StageGap('diagnostic exports are already sealed')
        partial = f'.jr03-export-{uuid4().hex}'
        os.mkdir(partial, 0o700, dir_fd=fd)
        temporary = state.open_dir(fd, partial)
        try:
            for name, raw in {**payloads, 'manifest.json': raw_manifest}.items():
                state.write_new(temporary, name, raw)
            os.fsync(temporary)
        finally:
            os.close(temporary)
        with diagnostic.directory(logs) as logs_fd:
            diagnostic.write_atomic(logs_fd, 'daily-losses.csv', day_csv)
        os.rename(partial, 'EXPORT', src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
        state._verify_manifest(fd, 'EXPORT', raw_manifest, args.design, phases['B_TEST'][0])
    print(json.dumps({'status': status, 'diagnostics_rows': len(frame), 'manifest_sha256': diagnostic.sha(raw_manifest),
                      'diagnostics_sha256': diagnostic.sha(data_csv), 'audit_sha256': diagnostic.sha(payloads['audit.json']),
                      'daily_csv_sha256': diagnostic.sha(day_csv)}, sort_keys=True))


if __name__ == '__main__':
    main()
