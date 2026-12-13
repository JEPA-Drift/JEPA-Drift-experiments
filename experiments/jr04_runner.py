import argparse
import fcntl
import json
import math
import os
import re
import resource
import signal
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from experiments import jr03_diagnostic as shared
from experiments import jr_gaussian_diagnostics as diag
from experiments import jr_gaussian_state as state


ROOT, COORD = shared.ROOT, shared.COORD
DESCRIPTOR = 'prompts/DESCRIPTOR-JR04-TRAIN-DEV.json'
CONFIG = 'configs/jr04_train_dev.json'
SEAL = 'prompts/SOURCE-SEAL-JR04-TRAIN-DEV.json'
PROFILE = 'prompts/PROFILE-JR04-TRAIN-DEV.json'
PHASES = ('PRE_SCREEN', 'SCREEN', 'ABLACTIONS', 'FREEZE_RECIPE', 'REPLICATION',
          'DEV_READOUT', 'FROZEN_JR_EVAL', 'EXPORT')
SCIENCE_STOPS = {'SCREEN': 'NO_ELIGIBLE_CHECKPOINT', 'ABLACTIONS': 'NO_HEALTHY_MODEL',
                 'FREEZE_RECIPE': 'NO_HEALTHY_MODEL', 'REPLICATION': 'HEALTH_REPLICATION_FAILED',
                 'DEV_READOUT': 'NUMERIC_READOUT_UNSAFE'}
RECIPES = ('L0', 'T1', 'G1', 'G2')
RUNS = {phase: tuple((fit, seed) for fit in fits for seed in seeds) for phase, fits, seeds in
        (('SCREEN', (100,), range(11, 16)), ('REPLICATION', range(200, 203), range(21, 24)))}
MAX_REPORT = 4 * 2**20
FIT_REPORT_CAP = 12 * 2**20
directory = shared.directory


def read_stage(fd, design, phase, previous, phase_digests=None):
    raw = state.read_regular(fd, f'{phase}/manifest.json', MAX_REPORT)
    manifest = state._verify_manifest(fd, phase, raw, design, previous)
    entry = next((entry for entry in manifest['files'] if entry['path'] == 'report.json'), None)
    if entry is None:
        raise state.StageCorrupt('JR04 phase lacks a sealed report')
    report = state.loads(shared.bound(fd, f'{phase}/report.json', entry['sha256'], entry['size']))
    if report['status'] != manifest['status']:
        raise state.StageCorrupt('JR04 phase report differs from its manifest')
    if phase_digests is not None and (manifest['upstream'].get('phase_sha256') != phase_digests
            or any(manifest['counts'].get(key) != report.get(key) for key in
                   ('omitted_tables', 'omitted_sections', 'skipped_phases'))):
        raise state.StageCorrupt('JR04 export manifest disagrees with the verified prefix or omissions')
    return shared.sha(raw), report


def stages(fd, design):
    pending = set(os.listdir(fd)) & set(PHASES)
    records, previous = {}, None
    for phase in PHASES:
        if phase not in pending:
            if pending:
                raise state.StageGap(f'missing sealed prerequisite {phase}')
            return records, [phase]
        pending.remove(phase)
        phase_digests = {name: record[0] for name, record in records.items()} if phase == 'EXPORT' else None
        previous, report = read_stage(fd, design, phase, previous, phase_digests)
        records[phase] = (previous, report)
        status = report['status']
        if phase in SCIENCE_STOPS and status == SCIENCE_STOPS[phase]:
            if not pending:
                return records, ['EXPORT']
            if pending != {'EXPORT'}:
                raise state.StageCorrupt('JR04 continued scientific work after a terminal result')
            export_digest, exported = read_stage(fd, design, 'EXPORT', previous,
                                                 {name: record[0] for name, record in records.items()})
            if exported['status'] != status or exported.get('terminal_phase') != phase:
                raise state.StageCorrupt('JR04 export disagrees with the terminal scientific boundary')
            records['EXPORT'] = (export_digest, exported)
            return records, []
        if phase != 'EXPORT' and status != 'PASS':
            raise state.StageCorrupt('unexpected JR04 status for this phase')
    return records, []


def sequence(fd, design):
    return stages(fd, design)[1]


def seal(fd, design, phase, seed_digest, report, payloads):
    records, available = stages(fd, design)
    if available != [phase] or 'report.json' in payloads:
        raise state.StageGap('requested JR04 boundary is not open')
    if phase != 'EXPORT' and (not isinstance(report['status'], str) or report['status'] not in ('PASS', SCIENCE_STOPS.get(phase))):
        raise state.StageCorrupt('unexpected JR04 status for this phase')
    parent = next(reversed(records.values()))[0] if records else None
    phase_digests = None
    counts = {}
    if phase == 'EXPORT':
        last_phase = next(reversed(records))
        terminal = SCIENCE_STOPS.get(last_phase)
        if terminal == records[last_phase][1]['status'] and (report.get('terminal_phase') != last_phase or
                                                            report['status'] != terminal):
            raise state.StageCorrupt('JR04 cannot seal an export with a different terminal result')
        phase_digests = {name: record[0] for name, record in records.items()}
        counts = {key: report[key] for key in ('omitted_tables', 'omitted_sections', 'skipped_phases') if key in report}
    artifacts = {**payloads, 'report.json': state.dumps(report)}
    if sum(map(len, artifacts.values())) > state.PARTITION_CAP:
        raise state.AuthorityRefused('phase partition exceeds its disk limit')
    files = [{'path': name, 'size': len(raw), 'sha256': shared.sha(raw), 'schema': 'jr04/' + name}
             for name, raw in sorted(artifacts.items())]
    upstream = {'parent_sha256': parent, **{key: report[key] for key in
                ('checkpoint_id', 'preprocessor_sha256', 'readout_ids', 'calibration_ids',
                 'replication_sha256', 'dev_readout_sha256') if key in report}}
    if phase_digests is not None:
        upstream['phase_sha256'] = phase_digests
    core = {'design_id': design, 'phase': phase, 'shard': None, 'role': None, 'upstream': upstream,
            'seed_registry_sha256': seed_digest, 'status': report['status'], 'files': files, 'counts': counts}
    partial = f'.{phase}-{uuid4().hex}'
    os.mkdir(partial, 0o700, dir_fd=fd)
    child = state.open_dir(fd, partial)
    try:
        for name, raw in artifacts.items():
            state.write_new(child, name, raw)
        state.write_new(child, 'manifest.json', state.dumps({**core, 'realization_id': state.digest(core)}))
        os.fsync(child)
    finally:
        os.close(child)
    os.rename(partial, phase, src_dir_fd=fd, dst_dir_fd=fd)
    os.fsync(fd)
    return read_stage(fd, design, phase, parent, phase_digests)[0]


def select_recipe(runs):
    import numpy as np

    ranked = []
    for recipe in ('G1', 'G2', 'T1'):
        rows = [row for row in runs if row['recipe'] == recipe]
        if {(row['fit_id'], row['network_seed']) for row in rows} != set(RUNS['SCREEN']) or len(rows) != 5:
            raise state.StageGap(f'missing or duplicated SCREEN results for {recipe}')
        codes = [row['status'] for row in rows]
        if diag.repeatability_gate(codes) != 'PASS':
            continue
        scores = [row['score'] if row['status'] == 'PASS' else -math.inf for row in rows]
        if any(value is None or value == math.inf or math.isnan(value) for value in scores):
            raise state.StageCorrupt('eligible SCREEN result contains an invalid score')
        ranked.append({'recipe': recipe, 'screen_pass': codes.count('PASS'), 'median_masked_gain_id': float(np.median(scores)),
                       'median_cpu_ns': float(np.median([row['cpu_ns'] for row in rows]))})
    if not ranked:
        return {'status': 'NO_HEALTHY_MODEL', 'ranked': []}
    peak = max(row['median_masked_gain_id'] for row in ranked)
    chosen = min((row for row in ranked if row['median_masked_gain_id'] >= peak - 1e-12),
                 key=lambda row: (row['median_cpu_ns'], ('G1', 'G2', 'T1').index(row['recipe'])))
    return {'status': 'PASS', **chosen, 'ranked': ranked, 'primary': {'fit_id': 200, 'network_seed': 21}}


def replication_gate(chosen, rows):
    if (len(rows) != 9 or {(row['fit_id'], row['network_seed']) for row in rows} != set(RUNS['REPLICATION'])
            or any(row['recipe'] != chosen['recipe'] for row in rows)):
        return 'NOT_EVALUABLE'
    if any(row.get('health', {}).get('G0', 'PASS') != 'PASS' or row['status'] in ('BLOCKED_INTEGRITY', 'BLOCKED_G0')
           for row in rows):
        raise state.StageCorrupt('G0 or integrity failed in sealed replication evidence')
    for row in rows:
        if row['status'] == 'PASS' and 'readout_check' not in row:
            raise state.StageCorrupt('healthy replication evidence lacks an independent readout check')
    return 'PASS' if chosen['screen_pass'] >= 4 and all(
        row['status'] == 'PASS' and row['readout_check'] == 'PASS' for row in rows) else 'FAIL'


def authority():
    with directory(ROOT) as root_fd, directory(COORD) as coord_fd:
        registry = json.loads(state.read_regular(coord_fd, 'coordination.json', MAX_REPORT))
        raw = state.read_regular(root_fd, DESCRIPTOR, MAX_REPORT)
        design, desc = shared.sha(raw), state.loads(raw)
        entry = registry.get('scientific_gos', {}).get(design, {})
        if (entry.get('status') != 'REGISTERED_JR04_TRAIN_DEV_GO' or entry.get('writer_thread') != registry['threads']['c']
                or entry.get('go_path') != str(COORD / 'GO-JR04-TRAIN-DEV.json')
                or registry['threads']['jr'] != os.environ.get('CODEX_THREAD_ID')
                or entry.get('authorized_thread') != registry['threads']['jr']):
            raise state.NotGranted('a separately registered JR04_TRAIN_DEV_GO is required')
        try:
            grant = json.loads(shared.bound(coord_fd, 'GO-JR04-TRAIN-DEV.json', entry.get('go_sha256')))
        except (OSError, ValueError) as error:
            raise state.NotGranted('registered JR04_TRAIN_DEV_GO is unreadable or invalid') from error
        keys = ('source_manifest_sha256', 'source_seal_sha256', 'config_sha256', 'matrix_path', 'matrix_sha256', 'environment_id',
                'profile_path', 'profile_sha256',
                'seed_registry_sha256', 'phase_order', 'budget', 'gate_margins', 'retry', 'scope', 'upstream')
        if (grant.get('kind') != 'JR04_TRAIN_DEV_GO' or grant.get('decision') != 'GO' or not grant.get('authority')
                or grant.get('design_id') != design or grant.get('descriptor_sha256') != design
                or any(grant.get(key) != desc[key] for key in keys) or desc['phase_order'] != list(PHASES)):
            raise state.NotGranted('JR04 signed GO and descriptor disagree')
        config, matrix, environment = (state.loads(shared.bound(root_fd, path, desc[key])) for path, key in
                                       ((CONFIG, 'config_sha256'), (desc['matrix_path'], 'matrix_sha256'),
                                        (desc['environment_path'], 'environment_id')))
        if (matrix['seeds']['root'] != 2026121003 or state.digest(matrix['seeds']) != desc['seed_registry_sha256']
                or matrix['budget'] != desc['budget'] or config != {'schema': 'jepa_gaussian_repair/jr04_config/1',
                'mode': 'TRAIN_DEV', 'n': 239, 'seed_root': 2026121003, 'batch_days': 64, 'horizon': 250, 'tau': 1}
                or shared.runtime_environment() != environment):
            raise state.NotGranted('JR04 configuration, allocations or numerical environment changed')
        profile_ref = matrix['device_and_profile']
        if (desc['profile_path'] != profile_ref['profile_path'] or desc['profile_path'] != PROFILE
                or profile_ref['profile_sha256'] != desc['profile_sha256']):
            raise state.NotGranted('JR04 matrix does not bind the active profile')
        profile = state.loads(shared.bound(root_fd, PROFILE, desc['profile_sha256']))
        if profile['selected_workers'] != profile_ref['concurrent_scientific_units']:
            raise state.NotGranted('JR04 worker count differs from the active profile')
        seal_doc, manifest, _ = shared.attest(root_fd, SEAL, desc['source_seal_sha256'])
        if (seal_doc['source_manifest_sha256'] != desc['source_manifest_sha256'] or seal_doc['config_path'] != CONFIG
                or seal_doc['config_sha256'] != desc['config_sha256']):
            raise state.NotGranted('JR04 source seal differs from its signed descriptor')
    return design, desc, matrix, entry, manifest


def cgroup():
    name = Path('/proc/self/cgroup').read_text().strip().removeprefix('0::')
    return Path('/sys/fs/cgroup' + name)


def parse_duration(value):
    units = {'y': 31557600, 'month': 2629800, 'w': 604800, 'd': 86400,
             'h': 3600, 'min': 60, 'ms': .001, 'us': 1e-6, 's': 1}
    parts = re.findall(r'([0-9]+)(y|month|w|d|h|min|ms|us|s)\b', value)
    if not parts or ' '.join(n + unit for n, unit in parts) != value:
        raise state.AuthorityRefused('systemd duration is unbounded or unsupported')
    return sum(int(number) * units[unit] for number, unit in parts)


def bound_reservation(job, digest, design, desc, matrix, entry):
    with directory(job) as fd:
        reservation = state.loads(shared.bound(fd, 'reservation.json', digest))
    unit = f'jepa-jr04-{job.name}.service'
    cg = cgroup()
    cap = matrix['device_and_profile']['concurrent_scientific_units']
    expected = {'state': 'RESERVED', 'session': job.name, 'unit': unit, 'design_id': design,
                'thread': entry['authorized_thread'], 'go_sha256': entry['go_sha256'],
                'source_seal_sha256': desc['source_seal_sha256']}
    if (job.parent != ROOT / 'logs/jepa-gaussian-repair/jr04' / design or not re.fullmatch(r'[0-9a-f-]{36}', job.name)
            or any(reservation.get(key) != value for key, value in expected.items()) or cg.name != unit
            or reservation.get('phase') not in PHASES or type(reservation.get('workers')) is not int
            or not 1 <= reservation['workers'] == len(os.sched_getaffinity(0)) <= cap or not sys.dont_write_bytecode):
        raise state.AuthorityRefused('work unit is outside the JR04 reservation')
    budget = desc['budget']
    wall = reservation['wall_seconds']
    phase = reservation['phase']
    parallel = reservation['workers']
    planned = budget['planned_jobs_by_phase'][phase]
    if (type(wall) is not int or not 0 < wall <= budget['wall_seconds_unit_by_phase'][phase] * math.ceil(planned / parallel)
            or any(type(reservation[key]) is not int or reservation[key] < 1 for key in ('cpu_jobs', 'cpu_seconds', 'disk_bytes'))
            or reservation['cpu_jobs'] > planned + 1 or reservation['cpu_seconds'] < parallel * wall
            or reservation['disk_bytes'] > budget['disk_bytes_total'] or
            reservation['disk_bytes'] < (2 * state.PARTITION_CAP * parallel + budget['scratch_bytes_per_unit'])):
        raise state.AuthorityRefused('invalid JR04 job budget')
    props = subprocess.run(['/usr/bin/systemctl', '--user', 'show', unit, '-p', 'RuntimeMaxUSec',
                            '-p', 'TimeoutStopUSec', '-p', 'KillMode'], check=True, capture_output=True, text=True, timeout=5)
    values = dict(line.split('=', 1) for line in props.stdout.splitlines())
    ram = (cg / 'memory.max').read_text().strip()
    if (values['KillMode'] != 'control-group' or parse_duration(values['RuntimeMaxUSec']) +
            parse_duration(values['TimeoutStopUSec']) > wall or not ram.isdigit()
            or not 0 < int(ram) <= min(budget['ram_bytes_per_unit'] * parallel, budget['ram_bytes_aggregate'])):
        raise state.AuthorityRefused('cgroup limits exceed the JR04 reservation')
    return reservation, cg


@contextmanager
def fd9():
    lock = COORD.parent / '.jepa_execution.lock'
    if Path('/proc/self/fd/9').exists():
        raise state.AuthorityRefused('FD9 is already open')
    holder = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(holder)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise state.PathRefused('untrusted compute lock')
        if holder != 9:
            os.dup2(holder, 9, inheritable=False)
            os.close(holder)
            holder = 9
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(holder)


def drained(cg):
    return (cg / 'cgroup.procs').read_text().split() == [str(os.getpid())] and not any(cg.glob('*/cgroup.procs'))


def notify(job, reservation, digest):
    with directory(job) as fd:
        receipt = state.loads(state.read_regular(fd, 'job.receipt.json', MAX_REPORT))
        exit_code = int(state.read_regular(fd, 'job.exit', 16))
        if receipt['reservation_sha256'] != digest or receipt['exit'] != exit_code or not receipt['drained']:
            raise state.StageCorrupt('callback would reference an incomplete JR04 receipt')
        text = f'JR04 {reservation["phase"]} {job.name} token={reservation["token"]} exit={exit_code} receipt={job}/job.receipt.json'
        code = 124
        try:
            result = subprocess.run(['codex', 'queue', '--resume', '--thread', reservation['thread'], '--message', text],
                                    capture_output=True, timeout=30)
            code = result.returncode
        except (OSError, subprocess.TimeoutExpired):
            pass
        shared.write_atomic(fd, 'job.notification', state.dumps({'queue_exit': code,
                            'status': 'QUEUE_REQUESTED' if code == 0 else 'MANUAL_FALLBACK'}))


def spend(job, reservation, budget, retry, *, storage=0):
    totals = {key: reservation[key] for key in ('cpu_jobs', 'cpu_seconds', 'wall_seconds', 'disk_bytes')}
    totals['disk_bytes'] += storage
    phase_attempts = {}
    sealed = {}
    for prior in job.parent.iterdir():
        if prior == job:
            continue
        with directory(prior) as fd:
            raw = state.read_regular(fd, 'reservation.json', MAX_REPORT)
            receipt = state.loads(state.read_regular(fd, 'job.receipt.json', MAX_REPORT))
            exit_code = int(state.read_regular(fd, 'job.exit', 16))
        saved = state.loads(raw)
        if (receipt['reservation_sha256'] != shared.sha(raw) or receipt['drained'] is not True or receipt['ledger'] != 'CLOSED'
                or receipt['exit'] != exit_code or saved['design_id'] != reservation['design_id'] or prior.name != saved['session']):
            raise state.StageGap('a prior JR04 reservation still requires drainage reconciliation')
        usage = {'cpu_jobs': receipt['cpu_jobs'], 'cpu_seconds': receipt['cpu_usage_us'] / 1e6,
                 'wall_seconds': receipt['wall_seconds'], 'disk_bytes': receipt['storage_bytes'] + receipt['scratch']['peak_bound_bytes']}
        if exit_code not in (0, 75) or any(not 0 <= quantity <= saved[key] for key, quantity in usage.items()):
            raise state.AuthorityRefused('prior JR04 unit exceeded its reservation or terminated with an integrity refusal')
        if not 0 < receipt['memory_peak_bytes'] <= receipt['memory_limit_bytes']:
            raise state.AuthorityRefused('prior JR04 unit exceeded its aggregate memory bound')
        same = saved['phase'] == reservation['phase']
        if same and exit_code == 0:
            raise state.AuthorityRefused('phase already has a closed successful reservation')
        if exit_code == 0:
            digest = receipt['phase_sha256']
            if saved['phase'] in sealed or not state.SHA256.fullmatch(digest):
                raise state.StageCorrupt('prior JR04 reservations disagree on a sealed boundary')
            sealed[saved['phase']] = digest
        phase_attempts[saved['phase']] = phase_attempts.get(saved['phase'], 0) + 1
        for key in ('cpu_jobs', 'cpu_seconds', 'wall_seconds'):
            totals[key] += usage[key]
        totals['disk_bytes'] += receipt['scratch'].get('retained_bytes', 0)
    caps = {'cpu_jobs': budget['cpu_jobs'], 'cpu_seconds': budget['cpu_seconds_total'],
            'wall_seconds': budget['wall_seconds_total'], 'disk_bytes': budget['disk_bytes_total']}
    prior_same = phase_attempts.get(reservation['phase'], 0)
    prior_retries = sum(count - 1 for count in phase_attempts.values()) + bool(prior_same)
    if (prior_same > retry['max_technical_retries_per_unit']
            or prior_retries > retry.get('max_technical_retries_campaign', math.inf)
            or any(total > caps[key] for key, total in totals.items())):
        raise state.AuthorityRefused('JR04 campaign budget or retry limit exhausted')
    return sealed


class PoolInterrupted(state.StageGap):
    pass


def run_pool(commands, cpus, start=None):
    interrupted_fits = False
    for first in range(0, len(commands), len(cpus)):
        processes = []
        try:
            for core, argv in zip(cpus, commands[first:first + len(cpus)]):
                try:
                    proc = subprocess.Popen(['/usr/bin/taskset', '-c', str(core), *argv], close_fds=True)
                except OSError:
                    interrupted_fits = True
                    continue
                processes.append(proc)
                if start is not None:
                    start(core, proc.pid)
            for proc in processes:
                code = proc.wait()
                if code == 75:
                    interrupted_fits = True
                elif code:
                    raise state.StageCorrupt(f'JR04 worker terminated with exit {code}')
        finally:
            for proc in processes:
                # ponytail: process-only cancellation; all runner workers are leaf processes in one cgroup.
                if proc.poll() is None:
                    proc.terminate()
            for proc in processes:
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    if interrupted_fits:
        raise PoolInterrupted('one or more JR04 fits require a drained technical retry')


def cli(*args):
    return [sys.executable, '-B', '-m', 'experiments.jr04_runner', *map(str, args)]


def task_id(recipe, fit, seed):
    return f'{recipe}-{fit}-{seed}'


def checkpoint_path(design, phase, recipe, fit, seed):
    return ROOT / 'logs/jepa-gaussian-repair/jr04-checkpoints' / design / phase / task_id(recipe, fit, seed)


def checkpoint_identity(checkpoint):
    weights = None if checkpoint is None else checkpoint['best']
    if weights is None:
        return None
    from jepadrift.jepa.jr_gaussian import _digest

    return _digest(list(weights), *(value.detach().numpy() for value in weights.values()))


def task_evidence(stage, binding):
    from experiments.jr04_training import EpochStore

    terminal = stage.with_suffix('.json')
    try:
        with directory(stage.parent) as parent_fd:
            record = state.loads(state.read_regular(parent_fd, terminal.name, FIT_REPORT_CAP))
    except FileNotFoundError:
        return None
    with directory(stage) as fd:
        store = EpochStore(fd, binding)
        checkpoint = store.load()
        latest = store._epochs()[0]
        header_id = shared.sha(state.read_regular(fd, f'{latest[-1]}/checkpoint.json', 16 * 2**20)) if latest else None
    content = {key: value for key, value in record.items() if key != 'outcome_sha256'}
    if (record.get('task_binding') != binding or record.get('outcome_sha256') != state.digest(content)
            or header_id != record['epoch_header_sha256'] or checkpoint_identity(checkpoint) != record['checkpoint_id']
            or (None if checkpoint is None else checkpoint['frozen']) != record['frozen']
            or (checkpoint is None and record['status'] != 'NONFINITE')):
        raise state.StageCorrupt('completed fit evidence differs from its durable checkpoint')
    return record


def checked_child(parent, name):
    lock = COORD.parent / '.jepa_execution.lock'
    if (os.getppid() != parent or cgroup().name != name or Path('/proc/self/fd/9').exists()
            or Path(f'/proc/{parent}/fd/9').resolve(strict=True) != lock or len(os.sched_getaffinity(0)) != 1):
        raise state.AuthorityRefused('JR04 child lacks its pinned, FD9-free launch context')


def science_child(args):
    from experiments import jr04_dev as dev
    from experiments import jr04_training as train
    from experiments.jr03_kernels import plain

    design, desc, matrix, entry, _ = authority()
    job = args.job
    checked_child(args.parent, f'jepa-jr04-{job.name}.service')
    with directory(job) as fd:
        reservation = state.loads(shared.bound(fd, 'reservation.json', args.reservation_sha256))
    phase = reservation['phase']
    if reservation['design_id'] != design or reservation['go_sha256'] != entry['go_sha256'] or phase not in RUNS:
        raise state.AuthorityRefused('child request differs from the signed reservation')
    recipe, fit_id, seed = args.recipe, args.fit, args.seed
    if (fit_id, seed) not in RUNS[phase] or recipe not in RECIPES:
        raise state.AuthorityRefused('child logical fit is outside the frozen matrix')
    if phase == 'REPLICATION':
        with directory(ROOT / 'results/jr_gaussian' / design) as fd:
            records, available = stages(fd, design)
        if available != [phase] or records['FREEZE_RECIPE'][1]['recipe'] != recipe:
            raise state.NotGranted('replication requires the sealed primary recipe')
    else:
        with directory(ROOT / 'results/jr_gaussian' / design) as fd:
            if sequence(fd, design) != [phase]:
                raise state.NotGranted('SCREEN requires sealed PRE_SCREEN')
    scratch = Path('/var/tmp') / f'jepa-jr04-{job.name}'
    if scratch.resolve(strict=True) != scratch or scratch.stat().st_mode & 0o077:
        raise state.PathRefused('untrusted JR04 scratch path')
    stage = checkpoint_path(design, phase, recipe, fit_id, seed)
    stage.mkdir(mode=0o700, parents=True, exist_ok=True)
    options = train.scientific_options(phase, fit_id, seed, recipe)
    rows, valid = (train.panel(phase, role, fit_id) for role in ('REP_TRAIN', 'REP_VALID'))
    with directory(stage) as directory_fd:
        binding = state.digest([design, phase, recipe, fit_id, seed])
        store = train.EpochStore(directory_fd, binding)
        network, record = train.fit(rows, valid, options, store)
        checkpoint = store.load()
        latest = store._epochs()[0]
        header_id = shared.sha(state.read_regular(directory_fd, f'{latest[-1]}/checkpoint.json', 16 * 2**20)) if latest else None
    outcome = {**record, 'fit_id': fit_id, 'network_seed': seed, 'score': None,
               'cpu_ns': sum(row['cpu_ns'] for row in record['history']),
               'epoch_header_sha256': header_id, 'checkpoint_id': checkpoint_identity(checkpoint), 'task_binding': binding}
    if network is not None and recipe != 'L0':
        prep = tuple(train.np.asarray(record['frozen'][key]) for key in ('s', 'b'))
        role = 'DEV_MODEL' if phase == 'SCREEN' else 'PROBE_TEST'
        probes = dev.probe(network, prep, rows, options, phase, fit_id, seed, role)
        outcome.update(status=probes['status'], probes=probes, score=probes.get('masked_gain_id'))
        if phase == 'REPLICATION':
            health = dev.replication_health(network, prep, rows, options, fit_id, seed)
            chosen, _, checks, _ = dev.readout_candidates(network, prep, fit_id)
            outcome.update(health=health, readout_check='PASS' if chosen else 'FAIL', readout_checks=plain(checks))
            if health['G0'] != 'PASS':
                raise state.StageCorrupt('G0 failed on REP_TEST')
            if any(health[key] != 'PASS' for key in ('G1', 'G2', 'G3')):
                outcome['status'] = 'FAIL'
    outcome = plain(outcome)
    raw = state.dumps({**outcome, 'outcome_sha256': state.digest(outcome)})
    if len(raw) > FIT_REPORT_CAP:
        raise state.AuthorityRefused('checkpoint diagnostic report exceeds its output partition')
    with directory(stage.parent) as fd:
        shared.write_atomic(fd, stage.with_suffix('.json').name, raw)


def primary_checkpoint(design, reports):
    from experiments import jr04_training as train

    recipe = reports['FREEZE_RECIPE']['recipe']
    fit, seed = 200, 21
    primary = next((row for row in reports['REPLICATION']['runs']
                    if (row['fit_id'], row['network_seed']) == (fit, seed)), None)
    stage = checkpoint_path(design, 'REPLICATION', recipe, fit, seed)
    binding = state.digest([design, 'REPLICATION', recipe, fit, seed])
    if not primary or primary['status'] != 'PASS' or primary['recipe'] != recipe or task_evidence(stage, binding) != primary:
        raise state.StageCorrupt('primary fit differs from sealed REPLICATION evidence')
    with directory(stage) as fd:
        checkpoint = train.EpochStore(fd, binding).load()
    if (checkpoint is None or primary['checkpoint_id'] is None or checkpoint_identity(checkpoint) != primary['checkpoint_id']
            or checkpoint['frozen'] != primary['frozen']):
        raise state.StageCorrupt('primary weights or preprocessing differ from sealed REPLICATION')
    prep = tuple(train.np.asarray(primary['frozen'][key], dtype=train.np.float64) for key in ('s', 'b'))
    if any(array.shape != (239,) or not train.np.isfinite(array).all() for array in prep) or (prep[0] <= 0).any():
        raise state.StageCorrupt('invalid sealed primary preprocessing')
    return primary, checkpoint, prep


def dev_lineage(design, replication_digest, primary, report, paths):
    import numpy as np
    from experiments import jr_gaussian_eval as readout

    readout_ids, calibration_ids = {}, {}
    if not report['cells'] or report['cells'].keys() != report['thresholds'].keys():
        raise state.StageCorrupt('invalid DEV cell set')
    pairing = {}
    for row in paths:
        role, family, ordinal, cell = (row[key] for key in ('role', 'family', 'path_id', 'cell'))
        key = (role, family, ordinal)
        digest, seen = pairing.setdefault(key, (row['row_input_sha256'], set()))
        if (role not in ('DEV_CAL', 'DEV_NULL', 'DEV_ALT') or (family != 'NONE') != (role == 'DEV_ALT')
                or type(ordinal) is not int or ordinal < 0 or cell not in report['cells'] or cell in seen
                or not state.SHA256.fullmatch(digest) or row['row_input_sha256'] != digest
                or not math.isfinite(row['maximum'])):
            raise state.StageCorrupt('invalid DEV pairing or path maximum')
        seen.add(cell)
        first, censored = row['first'], row['censored']
        if role == 'DEV_CAL':
            if first is not None or censored is not None:
                raise state.StageCorrupt('DEV calibration contains a threshold-dependent crossing')
        elif (type(first) is not int or (first != -1 and not 1 <= first <= 250)
              or censored is not (first == -1)
              or (first != -1) != (row['maximum'] >= report['thresholds'][cell]['threshold'])):
            raise state.StageCorrupt('DEV first crossing disagrees with censoring or path maximum')
    if any(seen != report['cells'].keys() for _, seen in pairing.values()):
        raise state.StageCorrupt('incomplete paired DEV paths')
    if 'cohorts' in report:
        counts = report['cohorts']
        from experiments.jr04_training import FAMILIES, ROLES

        expected = {(role, family, ordinal) for role, count in counts.items()
                    for family in (FAMILIES if role == 'DEV_ALT' else ('NONE',)) for ordinal in range(count)}
        if counts != ROLES['DEV_READOUT'] or pairing.keys() != expected:
            raise state.StageCorrupt('DEV paths differ from the frozen cohort allocation')
    for cell, params in report['cells'].items():
        arrays = ('center', 'W', 'fit_cov', 'fit_sd', 'fit_axes')
        normalized = {**params, **{key: np.asarray(params[key], dtype=np.float64) for key in arrays}}
        claimed = params['readout_id']
        if readout._readout_id(normalized) != claimed:
            raise state.StageCorrupt('DEV readout identity differs from sealed parameters')
        readout_ids[cell] = claimed
        rows = [row for row in paths if row['role'] == 'DEV_CAL' and row['cell'] == cell]
        if [row['path_id'] for row in rows] != list(range(len(rows))):
            raise state.StageCorrupt('DEV calibration paths are incomplete or out of order')
        observed = readout.calibrate(np.asarray([row['maximum'] for row in rows], dtype=np.float64), .05)
        if observed != report['thresholds'][cell] or observed['status'] != 'CALIBRATED':
            raise state.StageCorrupt('DEV threshold differs from sealed calibration maxima')
        calibration_ids[cell] = state.digest([design, 'DEV_CAL', cell, claimed, [1, 20], observed])
    return {'checkpoint_id': primary['checkpoint_id'], 'preprocessor_sha256': state.digest(primary['frozen']),
            'replication_sha256': replication_digest, 'readout_ids': readout_ids, 'calibration_ids': calibration_ids,
            'dev_paths_sha256': state.digest(paths), 'comparator_checks_sha256': state.digest(report['checks'])}


def phase_work(phase, design, records, desc, matrix, reservation, job, digest, scratch, *, start=None):
    from experiments import jr04_dev as dev
    from experiments import jr04_training as train

    reports = {key: value[1] for key, value in records.items()}
    if phase == 'PRE_SCREEN':
        return {'status': 'PASS', 'matrix_sha256': desc['matrix_sha256'], 'seed_registry_sha256': desc['seed_registry_sha256']}, {}
    if phase in RUNS:
        recipes = RECIPES if phase == 'SCREEN' else (reports['FREEZE_RECIPE']['recipe'],)
        tasks = [(recipe, fit, seed) for recipe in recipes for fit, seed in RUNS[phase]]
        pending = [task for task in tasks if task_evidence(checkpoint_path(design, phase, *task),
                                                          state.digest([design, phase, *task])) is None]
        if reservation['cpu_jobs'] != 1 + len(pending):
            raise state.AuthorityRefused('reservation must count the coordinator and every launched fit')
        commands = [cli('child', '--job', job, '--reservation-sha256', digest, '--parent', os.getpid(),
                        '--recipe', recipe, '--fit', fit, '--seed', seed) for recipe, fit, seed in pending]
        run_pool(commands, sorted(os.sched_getaffinity(0)), start)
        runs = [task_evidence(checkpoint_path(design, phase, *task), state.digest([design, phase, *task])) for task in tasks]
        if any(run is None for run in runs):
            raise PoolInterrupted('JR04 fit results are incomplete')
        if any((run['recipe'], run['fit_id'], run['network_seed']) != task for run, task in zip(runs, tasks, strict=True)):
            raise state.StageCorrupt('terminal fit coordinates differ from the frozen task')
        if phase == 'SCREEN':
            no_checkpoint = all(row['status'] == 'NO_ELIGIBLE_CHECKPOINT' for row in runs if row['recipe'] != 'L0')
            return {'status': 'NO_ELIGIBLE_CHECKPOINT' if no_checkpoint else 'PASS', 'runs': runs}, {}
        g5 = replication_gate(reports['FREEZE_RECIPE'], runs)
        return {'status': 'PASS' if g5 == 'PASS' else 'HEALTH_REPLICATION_FAILED', 'G5': g5, 'runs': runs}, {}
    if phase == 'ABLACTIONS':
        contrasts = [{key: row.get(key) for key in ('recipe', 'fit_id', 'network_seed', 'best_epoch', 'best_raw_epoch')}
                     for row in reports['SCREEN']['runs'] if row['recipe'] != 'L0']
        selection = select_recipe(reports['SCREEN']['runs'])
        return {'status': selection['status'], 'ranked': selection['ranked'], 'kind': 'SELECTION_ONLY',
                'additional_fits': 0, 'contrasts': contrasts}, {}
    if phase == 'FREEZE_RECIPE':
        return select_recipe(reports['SCREEN']['runs']), {}
    if phase == 'DEV_READOUT':
        primary, checkpoint, prep = primary_checkpoint(design, reports)
        recipe = primary['recipe']
        net = train.model.build(recipe, 239, train.scientific_options('REPLICATION', 200, 21, recipe)['seeds']['init'], device='cpu')
        train.model._checkpoint_model(net, checkpoint['best'])
        report = dict(dev.dev_readout(net.eval().requires_grad_(False), prep))
        if report['status'] == 'NUMERIC_READOUT_UNSAFE':
            report.update(checkpoint_id=primary['checkpoint_id'], preprocessor_sha256=state.digest(primary['frozen']),
                          replication_sha256=records['REPLICATION'][0])
            return report, {}
        paths = report.pop('paths')
        report.update(dev_lineage(design, records['REPLICATION'][0], primary, report, paths))
        return report, {'dev-paths.json': state.dumps(paths)}
    if phase == 'FROZEN_JR_EVAL':
        primary, _, _ = primary_checkpoint(design, reports)
        dev_report = reports['DEV_READOUT']
        with directory(ROOT / 'results/jr_gaussian' / design) as campaign:
            paths = state.loads(state.read_regular(campaign, 'DEV_READOUT/dev-paths.json', state.PARTITION_CAP))
        lineage = dev_lineage(design, records['REPLICATION'][0], primary, dev_report, paths)
        if any(dev_report.get(key) != value for key, value in lineage.items()):
            raise state.StageCorrupt('DEV lineage changed before make-ready')
        frozen = {'design_id': design, 'recipe': reports['FREEZE_RECIPE']['recipe'], 'fit_id': 200, 'network_seed': 21,
                  **lineage, 'preprocessor': primary['frozen'], 'config_sha256': desc['config_sha256'],
                  'seed_registry_sha256': desc['seed_registry_sha256'], 'environment_id': desc['environment_id'],
                  'dev_readout_sha256': records['DEV_READOUT'][0], 'readout_class': dev_report['readout_class'],
                  'cells': dev_report['cells'], 'thresholds': dev_report['thresholds'],
                  'projections': {name: cell['projection'] for name, cell in dev_report['checks'].items() if 'projection' in cell},
                  'policy': 'FULL', 'next_authority': 'JR05_EVAL_GO', 'mask_contract': matrix['training']['mask_bank_size'],
                  'squared_prior': matrix['dev_readout']['squared_prior'], 'jr05_roles_authorized': False}
        return {'status': 'PASS', **lineage, 'dev_readout_sha256': records['DEV_READOUT'][0],
                'frozen_sha256': state.digest(frozen)}, {'FROZEN_JR_EVAL.json': state.dumps(frozen)}
    from experiments import jr04_export

    last_phase, last_report = next(reversed(reports.items()))
    status = last_report['status']
    stopped = status == SCIENCE_STOPS.get(last_phase)
    if phase != 'EXPORT' or (not stopped and (last_phase != 'FROZEN_JR_EVAL' or status != 'PASS')):
        raise state.StageCorrupt('invalid JR04 export boundary')
    terminal = (last_phase, status) if stopped else None
    tables, omitted, sections = jr04_export.export(design, reports, matrix, terminal)
    result = {'status': status if stopped else 'HEALTH_PASSED_DETECTION_NOT_TESTED',
              'fits': sum(len(reports[key]['runs']) for key in RUNS if key in reports)}
    if stopped:
        result.update(terminal_phase=last_phase, skipped_phases=list(PHASES[PHASES.index(last_phase) + 1:-1]),
                      omitted_tables=omitted, omitted_sections=sections)
    return result, tables


def allocated(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return 0
    if stat.S_ISDIR(info.st_mode):
        return info.st_blocks * 512 + sum(allocated(child) for child in path.iterdir())
    if not stat.S_ISREG(info.st_mode):
        raise state.PathRefused('nonregular entry in JR04 resource accounting')
    return info.st_blocks * 512


def scientific(args):
    design, desc, matrix, entry, manifest = authority()
    job, digest = args.job, args.reservation_sha256
    reservation, cg = bound_reservation(job, digest, design, desc, matrix, entry)
    phase = reservation['phase']
    scratch = Path('/var/tmp') / f'jepa-jr04-{job.name}'
    status, boundary, failure = 78, None, None
    campaign_path = ROOT / 'results/jr_gaussian' / design
    checkpoint_root = checkpoint_path(design, phase, 'G1', 200, 21).parents[1]
    memory_limit = int((cg / 'memory.max').read_text())

    def storage():
        return allocated(campaign_path) + allocated(checkpoint_root) + allocated(job.parent)

    with fd9(), directory(job) as job_fd, directory(ROOT) as root_fd:
        started = time.monotonic()
        initial_storage = storage()
        sealed = spend(job, reservation, desc['budget'], desc['retry'], storage=initial_storage)
        cpu_jobs = 1

        def launched(_core, _pid):
            nonlocal cpu_jobs
            cpu_jobs += 1

        def consumption():
            return (int(dict(row.split() for row in (cg / 'cpu.stat').read_text().splitlines())['usage_usec']),
                    int((cg / 'memory.peak').read_text()), time.monotonic() - started)

        def within_bounds(cpu, ram, wall, disk):
            return (cpu <= reservation['cpu_seconds'] * 1_000_000 and 0 < ram <= memory_limit
                    and wall <= reservation['wall_seconds'] and disk <= reservation['disk_bytes']
                    and cpu_jobs <= reservation['cpu_jobs'])

        scratch_bound = desc['budget']['scratch_bytes_per_unit']
        campaign = state.open_dir(root_fd, f'results/jr_gaussian/{design}', create=True)
        try:
            records, opened = stages(campaign, design)
            if sealed != {name: record[0] for name, record in records.items()}:
                raise state.StageCorrupt('phase manifests differ from the closed campaign receipts')
            if opened != [phase]:
                raise state.StageGap('JR04 phase does not follow the sealed boundary')
            scratch.mkdir(mode=0o700)
            if phase not in RUNS and reservation['cpu_jobs'] != 1:
                raise state.AuthorityRefused('administrative phases reserve exactly one coordinator')
            report, payloads = phase_work(phase, design, records, desc, matrix, reservation, job, digest, scratch,
                                          start=launched)
            for name, expected in manifest.items():
                shared.bound(root_fd, name, expected)
            output_bound = (64 << 10) + len(state.dumps(report)) + sum(len(raw) + 4096 for raw in payloads.values())
            disk_bound = max(0, storage() - initial_storage) + scratch_bound + output_bound
            if not drained(cg) or allocated(scratch) > scratch_bound or not within_bounds(*consumption(), disk_bound):
                raise state.AuthorityRefused('JR04 reservation exhausted before phase seal')
            boundary = seal(campaign, design, phase, desc['seed_registry_sha256'], report, payloads)
            status = 0
        except (PoolInterrupted, InterruptedError) as error:
            status, failure = 75, error
        except BaseException as error:
            failure = error
        finally:
            os.close(campaign)
            while not drained(cg):
                time.sleep(.05)
            retained = allocated(scratch)
            used_storage = max(0, storage() - initial_storage)
            cpu, ram, wall = consumption()
            if retained > scratch_bound or not within_bounds(cpu, ram, wall, used_storage + scratch_bound):
                status = 78
                failure = state.AuthorityRefused('JR04 measured resource envelope exceeded')
            receipt = {'session': job.name, 'phase': phase, 'exit': status, 'ledger': 'CLOSED',
                       'drained': True, 'fd9': 'HELD_DURING_RUN', 'reservation_sha256': digest, 'phase_sha256': boundary,
                       'cgroup': str(cg), 'cpu_jobs': cpu_jobs, 'storage_bytes': used_storage,
                       'scratch': {'path': str(scratch), 'peak_bound_bytes': scratch_bound, 'retained_bytes': retained,
                                   'method': 'reserved private directory; no writes below scientific scratch'},
                       'cpu_usage_us': cpu, 'memory_peak_bytes': ram, 'memory_limit_bytes': memory_limit,
                       'wall_seconds': wall, 'failure': str(failure) if failure else None}
            shared.write_atomic(job_fd, 'job.receipt.json', state.dumps(receipt))
            shared.write_atomic(job_fd, 'job.exit', f'{status}\n'.encode())
    notify(job, reservation, digest)
    return status


def profile(args):
    coord_path = COORD / 'coordination.json'
    registry = json.loads(coord_path.read_bytes())
    entry = registry['jr04_preparation']
    if (entry['status'] != 'REGISTERED_JR04_PREP_GO_AMENDMENT_3' or entry.get('active_amendment') != 'amendment_3'
            or entry.get('scientific_authority') is not False
            or entry['authorized_thread'] != os.environ.get('CODEX_THREAD_ID') or args.workers not in (1, 4, 8)
            or args.job.parent != ROOT / 'logs/jepa-gaussian-repair/jr04-prep/amendment-3'
            or args.scratch != Path('/var/tmp') / f'jepa-jr-prep-{args.job.name}'
            or cgroup().name != f'jepa-jr04-prep-{args.job.name}.service'):
        raise state.NotGranted('profile is restricted to the registered JR04 preparation worker')
    reservation = json.loads((args.job / 'reservation.json').read_bytes())
    if (reservation['state'] != 'RESERVED' or reservation['phase'] != 'PROFILE' or reservation['workers'] != args.workers
            or reservation['go_sha256'] != entry['sha256'] or reservation['coordination_sha256'] != shared.sha(coord_path.read_bytes())):
        raise state.NotGranted('profile worker reservation does not match the execution topology')
    if Path(f'/proc/{os.getppid()}/fd/9').resolve(strict=True) != COORD.parent / '.jepa_execution.lock':
        raise state.NotGranted('profile launcher does not own FD9')
    cpus = sorted(os.sched_getaffinity(0))[:args.workers]
    if len(cpus) != args.workers:
        raise state.AuthorityRefused('not enough distinct CPUs for the requested profile')
    started = time.monotonic()
    with (args.job / 'profile-workers.log').open('x') as log:
        def record(core, pid):
            log.write(f'{core}\t{pid}\n')
            log.flush()
            os.fsync(log.fileno())

        commands = [cli('profile-child', '--job', args.job, '--scratch', args.scratch, '--parent', os.getpid(),
                        '--index', index) for index in range(args.workers)]
        run_pool(commands, cpus, record)
    wall = time.monotonic() - started
    with directory(args.scratch) as fd:
        reports = [state.loads(state.read_regular(fd, f'profile-{index}.json', MAX_REPORT)) for index in range(args.workers)]
    result = {'schema': 'jepa_gaussian_repair/jr04_profile/1', 'N': 239, 'steps_per_worker': 2, 'workers': args.workers,
              'logical_cpus': cpus, 'wall_seconds': wall, 'steps_per_second': sum(row['steps'] for row in reports) / wall,
              'namespace': 'QUAL', 'workers_evidence': reports}
    print(state.dumps(result).decode().rstrip())
    return 0


def profile_child(args):
    from experiments import jr04_training as train

    unit = f'jepa-jr04-prep-{args.job.name}.service'
    if (os.getppid() != args.parent or cgroup().name != unit or Path('/proc/self/fd/9').exists()
            or len(os.sched_getaffinity(0)) != 1 or train.torch.get_num_threads() != 1 or train.torch.cuda.is_available()
            or Path(f'/proc/{os.getppid()}/status').stat().st_uid != os.getuid()):
        raise state.NotGranted('profile child is not an isolated single-thread CPU worker')
    parent = int(next(line.split()[1] for line in Path(f'/proc/{args.parent}/status').read_text().splitlines() if line.startswith('PPid:')))
    if Path(f'/proc/{parent}/fd/9').resolve(strict=True) != COORD.parent / '.jepa_execution.lock':
        raise state.NotGranted('profile child has no attested FD9 owner')
    start, cpu = time.monotonic(), time.process_time_ns()
    train_rows, valid = train.fixture_rows(239, 128, 64, args.index)
    checkpoint = args.scratch / f'epoch-profile-{args.index}'
    checkpoint.mkdir(mode=0o700)
    with directory(checkpoint) as fd:
        _, fit = train.fit(train_rows, valid, train.fixture_spec('T1', args.index, epochs=1),
                           train.EpochStore(fd, f'QUAL-profile-{args.index}'))
    if fit['steps'] != 2:
        raise state.StageCorrupt('profile did not execute exactly two QUAL steps')
    result = {'index': args.index, 'steps': fit['steps'], 'scope': fit['scope'], 'cpu': next(iter(os.sched_getaffinity(0))),
              'threads': train.torch.get_num_threads(), 'fd9': 'CLOSED', 'cpu_ns': time.process_time_ns() - cpu,
              'wall_seconds': time.monotonic() - start, 'peak_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}
    with directory(args.scratch) as fd:
        shared.write_atomic(fd, f'profile-{args.index}.json', state.dumps(result))
    return 0


def interrupted(signum, _frame):
    raise InterruptedError(f'interrupted by signal {signum}')


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('run', 'child', 'profile', 'profile-child'):
        command = commands.add_parser(name)
        command.add_argument('--job', type=Path, required=True)
        if name in ('run', 'child'):
            command.add_argument('--reservation-sha256', required=True)
        else:
            command.add_argument('--scratch', type=Path, required=True)
        if name in ('child', 'profile-child'):
            command.add_argument('--parent', type=int, required=True)
        if name == 'child':
            command.add_argument('--recipe', choices=RECIPES, required=True)
            command.add_argument('--fit', type=int, required=True)
            command.add_argument('--seed', type=int, required=True)
        if name == 'profile':
            command.add_argument('--workers', type=int, choices=(1, 4, 8), required=True)
        if name == 'profile-child':
            command.add_argument('--index', type=int, choices=range(8), required=True)
    args = parser.parse_args(argv)
    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        return {'run': scientific, 'child': science_child, 'profile': profile, 'profile-child': profile_child}[args.command](args) or 0
    except (InterruptedError, TimeoutError) as error:
        print(f'TECHNICAL_INTERRUPTION: {error}', file=sys.stderr)
        return 75
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f'{getattr(error, "code", "AUTHORITY_REFUSED")}: {error}', file=sys.stderr)
        return 78
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == '__main__':
    raise SystemExit(main())
