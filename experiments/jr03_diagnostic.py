import argparse
import fcntl
import hashlib
import json
import os
import re
import signal
import stat
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from uuid import uuid4

from experiments import jr_gaussian_state as state


ROOT = Path(__file__).absolute().parents[1]
COORD = Path('/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209')
LOCK = COORD.parent / '.jepa_execution.lock'
CONFIG = 'configs/jr03_diagnostic.json'
DESCRIPTOR = 'prompts/DESCRIPTOR-JR03-DIAGNOSTIC.json'
SEAL = 'prompts/SOURCE-SEAL-JR03-DIAGNOSTIC.json'
SEEDS = 'prompts/SEED-PLAN-JR03-DIAGNOSTIC.json'
ENVIRONMENT = 'prompts/ENVIRONMENT-JR03-DIAGNOSTIC.json'
PARENTS = {'PRE_DIAG': None, 'A': 'PRE_DIAG', 'B_TRAIN': 'A', 'B_VALID': 'B_TRAIN', 'B_TEST': 'B_VALID'}
ALLOCATION = {'DIAG_FROZEN_FIT': 1000, 'DIAG_FROZEN_CHECK': 1000, 'DIAG_CAL_DEV': 399,
              'DIAG_FROZEN_DEV': {'null': 200, 'per_family': 20, 'families': 4},
              'DIAG_TRAIN': 1000, 'DIAG_VALID': 500, 'DIAG_TEST': 1000}
SEAL_SCHEMA = 'jepa_gaussian_repair/jr03_source_seal/1'
MAX_SCRATCH = 64 * 2**20
SCIENCE_ENV = {'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
               'MKL_CBWR': 'COMPATIBLE', 'PYTHONHASHSEED': '42', 'MPLBACKEND': 'Agg', 'CUDA_VISIBLE_DEVICES': ''}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@contextmanager
def directory(path):
    fd = state.open_root(str(path))
    try:
        yield fd
    finally:
        os.close(fd)


def bound(fd, name, expected, limit=4 * 2**20):
    raw = state.read_regular(fd, name, limit)
    if not isinstance(expected, str) or sha(raw) != expected:
        raise state.AuthorityRefused(f'{name} differs from its registered digest')
    return raw


def attest(root_fd, path, digest):
    """Verify the configuration and complete source inventory against an external seal digest."""
    seal = state.loads(bound(root_fd, path, digest))
    if seal.get('schema') != SEAL_SCHEMA:
        raise state.AuthorityRefused('unrecognized source seal')
    name = seal['config_path']
    config = bound(root_fd, name, seal['config_sha256'])
    manifest = state.loads(bound(root_fd, seal['source_manifest_path'], seal['source_manifest_sha256']))
    if type(manifest) is not dict or manifest.get(name) != seal['config_sha256']:
        raise state.AuthorityRefused('source manifest does not bind the configuration')
    for source, expected in manifest.items():
        if source != name:
            bound(root_fd, source, expected)
    return seal, manifest, config


def checked_config(raw):
    config = state.loads(raw)
    fixed = dict(schema='jepa_gaussian_repair/jr03_config/1', n=239, horizon=250, tau=1,
                 root=2026121002, bootstrap_reps=10000, allocations=ALLOCATION)
    batch = config.get('batch_days')
    if type(batch) is not int or batch not in (64, 128) or raw != state.dumps({**fixed, 'batch_days': batch}):
        raise state.AuthorityRefused('DIAG configuration differs from the pre-draw allocations')
    return config


def write_atomic(fd, name, raw):
    temporary = f'.jr03-{uuid4().hex}'
    linked = False
    try:
        try:
            state.write_new(fd, temporary, raw)
            os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            linked = True
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=fd)
        os.fsync(fd)
    except BaseException:
        if linked:
            os.unlink(name, dir_fd=fd)
        raise


class Scratch:
    def __init__(self, path, limit):
        if (path.resolve(strict=True) != path or Path('/var/tmp') not in path.parents or path.is_symlink()
                or not path.is_dir() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077
                or any(path.iterdir())):
            raise state.PathRefused('scratch must be a new private directory below /var/tmp')
        if not 4096 <= limit <= MAX_SCRATCH:
            raise state.AuthorityRefused('scratch capacity outside the authorized bound')
        self.path, self.limit = path, limit
        self.files = {}
        self.folders = {path}
        self.reserved = 4096

    def write(self, name, raw):
        parts = state.rel_parts(name)
        target = self.path.joinpath(*parts)
        folders = {self.path.joinpath(*parts[:i]) for i in range(1, len(parts))}
        new_folders = folders - self.folders
        charge = 4096 * (2 + (len(raw) + 4095) // 4096 + len(new_folders))
        if target in self.files or self.reserved + charge > self.limit:
            raise state.AuthorityRefused('scratch file would duplicate or exceed its reserved bound')
        try:
            with directory(self.path) as root_fd:
                fd = state.open_dir(root_fd, '/'.join(parts[:-1]), create=True) if folders else os.dup(root_fd)
                try:
                    write_atomic(fd, target.name, raw)
                finally:
                    os.close(fd)
        except BaseException:
            for folder in sorted(new_folders, key=lambda path: len(path.parts), reverse=True):
                with suppress(FileNotFoundError):
                    folder.rmdir()
            raise
        self.reserved += charge
        self.folders.update(folders)
        self.files[target] = len(raw)
        return target

    def report(self):
        files = {path: path.stat().st_size for path in self.path.rglob('*') if path.is_file()}
        if files != self.files or set(path for path in self.path.rglob('*') if path.is_dir()) | {self.path} != self.folders:
            raise state.StageCorrupt('scratch contains an unaccounted write')
        return {'path': str(self.path), 'method': 'write_before_allocation', 'peak_bound_bytes': self.reserved,
                'retained_bytes': sum(files.values()), 'capacity_bytes': self.limit}


def read_phase(fd, design, phase):
    parent = PARENTS[phase]
    parent_digest = read_phase(fd, design, parent)[0] if parent else None
    raw = state.read_regular(fd, f'{phase}/manifest.json', 4 * 2**20)
    manifest = state._verify_manifest(fd, phase, raw, design, parent_digest)
    report = state.loads(state.read_regular(fd, f'{phase}/report.json', 4 * 2**20))
    return sha(raw), manifest, report


def next_phases(fd, design):
    """Advance only from a contiguous sealed chain and stop after historical corruption."""
    existing = set(os.listdir(fd)) & PARENTS.keys()
    for phase in PARENTS:
        if phase not in existing:
            if existing:
                raise state.StageGap(f'phase exists without sealed predecessor {phase}')
            return [phase]
        existing.remove(phase)
        _, _, report = read_phase(fd, design, phase)
        if phase == 'A' and report['status'] == 'BLOCKED_HISTORICAL_INTEGRITY':
            if existing:
                raise state.StageGap('B phase exists after historical integrity blocked A')
            return []
    return []


def commit(fd, design, phase, seed_digest, report, payloads, scratch, *, session):
    parent = PARENTS[phase]
    upstream = read_phase(fd, design, parent)[0] if parent else None
    payloads = {**payloads, 'report.json': state.dumps(report), 'scratch.json': state.dumps(scratch.report())}
    files = [{'path': name, 'size': len(raw), 'sha256': sha(raw), 'schema': 'jr03/' + name}
             for name, raw in sorted(payloads.items())]
    if sum(entry['size'] for entry in files) > state.PARTITION_CAP or phase in os.listdir(fd):
        raise state.StageGap('phase is already committed or exceeds the partition cap')
    core = {'design_id': design, 'phase': phase, 'role': None, 'shard': None,
            'upstream': {'parent_sha256': upstream}, 'seed_registry_sha256': seed_digest,
            'counts': {}, 'files': files, 'status': report['status']}
    partial = f'.{phase}-{session}'
    os.mkdir(partial, mode=0o700, dir_fd=fd)
    child = state.open_dir(fd, partial)
    try:
        for name, raw in payloads.items():
            state.write_new(child, name, raw)
        state.write_new(child, 'manifest.json', state.dumps({**core, 'realization_id': state.digest(core)}))
        os.fsync(child)
        os.rename(partial, phase, src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        os.close(child)


def authority(root_fd, job, phase, digest):
    """Bind a scientific worker to C's signed design and to its sealed reservation."""
    with directory(COORD) as coord_fd:
        registry = json.loads(state.read_regular(coord_fd, 'coordination.json', 4 * 2**20))
        raw_descriptor = state.read_regular(root_fd, DESCRIPTOR, 4 * 2**20)
        desc = state.loads(raw_descriptor)
        design = sha(raw_descriptor)
        entry = registry.get('scientific_gos', {}).get(design, {})
        if (entry.get('status') != 'REGISTERED_JR03_DIAGNOSTIC_GO' or entry.get('writer_thread') != registry['threads']['c']
                or entry.get('go_path') != str(COORD / 'GO-JR03-DIAGNOSTIC.json')
                or registry.get('threads', {}).get('jr') != os.environ.get('CODEX_THREAD_ID')):
            raise state.NotGranted('a separate JR03_DIAGNOSTIC_GO registered by C is required')
        try:
            signed = json.loads(bound(coord_fd, 'GO-JR03-DIAGNOSTIC.json', entry.get('go_sha256')))
        except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError, state.AuthorityRefused,
                state.StageCorrupt) as error:
            raise state.NotGranted('the registered JR03_DIAGNOSTIC_GO is missing or invalid') from error
    if (type(signed) is not dict or signed.get('decision') != 'GO' or signed.get('kind') != 'JR03_DIAGNOSTIC_GO'
            or signed.get('design_id') != design or signed.get('descriptor_sha256') != design
            or not isinstance(signed.get('authority'), str) or not signed['authority'].strip()
            or any(signed.get(key) != desc[key] for key in ('source_seal_sha256', 'source_manifest_sha256',
                   'config_sha256', 'seed_plan_sha256', 'environment_id', 'budget', 'wall_seconds_by_phase',
                   'retry', 'retry_policy', 'mechanical_transitions', 'review_budget'))):
        raise state.NotGranted('signed GO and registered descriptor do not agree')
    parent = ROOT / 'logs/jepa-gaussian-repair/jr03' / design
    if job.parent != parent or not re.fullmatch(r'[0-9a-f-]{36}', job.name):
        raise state.PathRefused('reservation must be in the registered JR03 job tree')
    with directory(job) as job_fd:
        reservation = state.loads(bound(job_fd, 'reservation.json', digest))
    unit = f'jepa-jr03-{job.name}.service'
    cgroup = Path('/sys/fs/cgroup' + Path('/proc/self/cgroup').read_text().strip().removeprefix('0::'))
    expected = dict(state='RESERVED', phase=phase, session=job.name, unit=unit, go_sha256=entry['go_sha256'],
                    design_id=design, thread=registry['threads']['jr'], source_seal_sha256=desc['source_seal_sha256'])
    if (any(reservation.get(key) != value for key, value in expected.items()) or cgroup.name != unit
            or len(os.sched_getaffinity(0)) != 1 or not sys.dont_write_bytecode):
        raise state.AuthorityRefused('reservation or systemd worker identity disagrees')
    wall = reservation['wall_seconds']
    allowed = desc['wall_seconds_by_phase'].get(phase, 60)
    ram = (cgroup / 'memory.max').read_text().strip()
    if (type(wall) is not int or not 1 <= wall <= allowed or not ram.isdigit()
            or not 0 < int(ram) <= desc['budget']['ram_bytes']):
        raise state.AuthorityRefused('reservation exceeds the authorized systemd limits')
    raw_props = subprocess.run(['/usr/bin/systemctl', '--user', 'show', unit, '-p', 'RuntimeMaxUSec',
                                '-p', 'TimeoutStopUSec', '-p', 'KillMode'], check=True,
                               capture_output=True, text=True, timeout=5).stdout.splitlines()
    props = dict(line.split('=', 1) for line in raw_props)
    runtime = parse_duration(props['RuntimeMaxUSec'])
    stopping = parse_duration(props['TimeoutStopUSec'])
    if props['KillMode'] != 'control-group' or runtime + stopping > wall:
        raise state.AuthorityRefused('systemd runtime and stop bounds exceed the reservation')
    seal, manifest, raw_config = attest(root_fd, SEAL, desc['source_seal_sha256'])
    if (seal['config_path'] != CONFIG or seal['config_sha256'] != desc['config_sha256']
            or seal['source_manifest_sha256'] != desc['source_manifest_sha256']):
        raise state.AuthorityRefused('source seal differs from the signed design')
    seeds = state.loads(bound(root_fd, SEEDS, desc['seed_plan_sha256']))
    env = state.loads(bound(root_fd, ENVIRONMENT, desc['environment_id']))
    if env != runtime_environment():
        raise state.AuthorityRefused('runtime environment changed')
    return desc, reservation, registry, manifest, checked_config(raw_config), seeds, cgroup


def parse_duration(value):
    units = {'h': 3600, 'min': 60, 's': 1, 'ms': .001, 'us': 1e-6}
    parts = re.findall(r'([0-9]+)(h|min|ms|us|s)\b', value)
    if not parts or ' '.join(n + unit for n, unit in parts) != value:
        raise state.AuthorityRefused('systemd duration is unbounded or unsupported')
    return sum(int(number) * units[unit] for number, unit in parts)


def runtime_environment():
    """Record the pinned interpreter, route and numerical packages without importing them."""
    import platform
    from importlib.metadata import version

    return {'route': 'C00_JR_LOCAL_CPU', 'python': platform.python_version(), 'implementation': platform.python_implementation(),
            'platform': platform.system(), 'machine': platform.machine(), 'byteorder': sys.byteorder,
            'packages': {name: version(name) for name in ('numpy', 'scipy', 'torch', 'pandas', 'PyYAML')},
            'env': {name: os.environ.get(name) for name in SCIENCE_ENV}, 'threads': 1}


def spend(job, reservation, design, budget, registry, retry_limit):
    cpu = wall = count = disk = retries = 0
    for sibling in sorted(job.parent.iterdir()):
        if sibling == job:
            continue
        with directory(sibling) as fd:
            raw = state.read_regular(fd, 'reservation.json', 4 * 2**20)
            previous = state.loads(raw)
            if previous.get('design_id') != design or previous.get('session') != sibling.name:
                raise state.StageCorrupt('prior reservation disagrees with the campaign')
            try:
                receipt = state.loads(state.read_regular(fd, 'job.receipt.json', 4 * 2**20))
            except FileNotFoundError:
                receipt = registry.get('job_ledger', {}).get(sibling.name, {}).get('jr03_receipt', {})
            if (receipt.get('ledger') != 'CLOSED' or receipt.get('drained') is not True
                    or receipt.get('reservation_sha256') != sha(raw)):
                raise state.StageGap('a prior reservation still needs drainage reconciliation')
            count += 1
            cpu += previous['wall_seconds']
            wall += previous['wall_seconds']
            disk += previous['disk_bytes']
            retries += previous['phase'] == reservation['phase']
    wall += reservation['wall_seconds']
    cpu += reservation['wall_seconds']
    disk += reservation['disk_bytes']
    if (count + 1 > budget['cpu_jobs'] or cpu > budget['cpu_seconds_total'] or wall > budget['wall_seconds_total']
            or disk > budget['disk_bytes_total'] or retries > retry_limit
            or reservation['disk_bytes'] < MAX_SCRATCH + state.PARTITION_CAP):
        raise state.AuthorityRefused('campaign budget or retry limit exhausted')


def scientific(phase, job, digest):
    with directory(ROOT) as root_fd:
        desc, reservation, registry, manifest, config, seeds, cgroup = authority(root_fd, job, phase, digest)
        design, session = reservation['design_id'], job.name
        lock_fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        lock_stat = os.fstat(lock_fd)
        if not stat.S_ISREG(lock_stat.st_mode) or lock_stat.st_uid != os.getuid():
            os.close(lock_fd)
            raise state.PathRefused('untrusted FD9 lock')
        if lock_fd != 9:
            if Path('/proc/self/fd/9').exists():
                os.close(lock_fd)
                raise state.AuthorityRefused('FD9 is already in use')
            os.dup2(lock_fd, 9, inheritable=False)
            os.close(lock_fd)
        try:
            fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
            spend(job, reservation, design, desc['budget'], registry, desc['retry_policy']['max_technical_retries'])
            campaign = state.open_dir(root_fd, f'results/jr_gaussian/{design}', create=True)
            try:
                if phase not in next_phases(campaign, design):
                    raise state.StageGap('requested phase has an unsealed predecessor or already exists')
                return run_phase(root_fd, campaign, job, digest, manifest, config, seeds, desc, reservation, cgroup)
            finally:
                os.close(campaign)
        finally:
            os.close(9)
            notify(job, reservation, digest)


def notify(job, reservation, digest):
    with directory(job) as fd:
        try:
            terminal = state.loads(state.read_regular(fd, 'job.receipt.json', 4 * 2**20))
            exit_code = int(state.read_regular(fd, 'job.exit', 16))
        except FileNotFoundError:
            return
        if terminal.get('reservation_sha256') != digest or terminal.get('exit') != exit_code or not terminal.get('drained'):
            raise state.StageCorrupt('notification would reference an incomplete receipt')
        code = 124
        text = f'JR03 {reservation["phase"]} {job.name} token={reservation["token"]} exit={exit_code} receipt={job}/job.receipt.json'
        try:
            result = subprocess.run(['codex', 'queue', '--resume', '--thread', reservation['thread'], '--message', text],
                                    capture_output=True, timeout=30)
            code = result.returncode
        except (OSError, subprocess.TimeoutExpired):
            pass
        state.write_new(fd, 'job.notification', state.dumps({'queue_exit': code,
                        'status': 'QUEUE_REQUESTED' if code == 0 else 'MANUAL_FALLBACK'}))
        os.fsync(fd)


def run_phase(root_fd, campaign, job, digest, manifest, config, seeds, desc, reservation, cgroup):
    phase, design, session = reservation['phase'], reservation['design_id'], reservation['session']
    work = Path('/var/tmp') / f'jepa-jr03-{session}'
    started = time.monotonic()
    scratch, report, status = None, {}, 78
    with directory(job) as job_fd:
        try:
            write_atomic(job_fd, 'job.started', state.dumps({'phase': phase, 'session': session}))
            work.mkdir(mode=0o700)
            scratch = Scratch(work, MAX_SCRATCH)
            for name, expected in manifest.items():
                if name.endswith(('.py', '.yaml', '.json')):
                    scratch.write('sources/' + name, bound(root_fd, name, expected))
            snapshot = scratch.path / 'sources'
            sys.path.insert(0, str(snapshot))
            import experiments

            experiments.__path__ = [str(snapshot / 'experiments'), *experiments.__path__]
            from experiments import jr03_kernels

            report, payloads = jr03_kernels.phase_payloads(phase, config, seeds, campaign, desc, scratch)
            for name, expected in manifest.items():
                bound(root_fd, name, expected)
            commit(campaign, design, phase, desc['seed_plan_sha256'], report, payloads, scratch, session=session)
            following = next_phases(campaign, design)
            status = 0
            return {**report, 'next': following}
        finally:
            failure = sys.exc_info()[1]
            errors = {'phase': str(failure)} if failure is not None else {}
            receipt = {'session': session, 'phase': phase, 'fd9': 'HELD_DURING_RUN',
                       'reservation_sha256': digest, 'wall_seconds': time.monotonic() - started,
                       'report_status': report.get('status', 'FAILED')}
            try:
                members = (cgroup / 'cgroup.procs').read_text().split()
                if members != [str(os.getpid())] or any(cgroup.glob('*/cgroup.procs')):
                    raise state.StageGap('compute cgroup has additional members')
                drained = True
            except (OSError, ValueError) as error:
                drained = False
                errors['drainage'] = str(error)
            try:
                receipt['scratch'] = scratch.report() if scratch is not None else None
            except (OSError, ValueError) as error:
                receipt['scratch'] = {'path': str(work), 'method': 'reserved_capacity',
                                      'peak_bound_bytes': scratch.limit, 'retained_bytes': None,
                                      'capacity_bytes': scratch.limit}
                errors['scratch'] = str(error)
            try:
                cpu = dict(row.split() for row in (cgroup / 'cpu.stat').read_text().splitlines())
                receipt['cpu_usage_us'] = int(cpu['usage_usec'])
                receipt['memory_peak_bytes'] = int((cgroup / 'memory.peak').read_text())
            except (OSError, ValueError, KeyError) as error:
                errors['resources'] = str(error)
            try:
                receipt['phase_sha256'] = read_phase(campaign, design, phase)[0]
            except FileNotFoundError:
                pass
            except (OSError, ValueError, KeyError) as error:
                errors['phase_attestation'] = str(error)
            exit_code = 78 if errors else status
            receipt.update(exit=exit_code, ledger='CLOSED' if drained else 'RESERVED', drained=drained, errors=errors)
            write_atomic(job_fd, 'job.receipt.json', state.dumps(receipt))
            write_atomic(job_fd, 'job.exit', f'{exit_code}\n'.encode())
            if errors and failure is None:
                raise state.StageGap(f'job finalization failed: {errors}')


def fixture(branch, missing_a, scratch):
    """Exercise the shared A/B kernels with the isolated N=32 seed root."""
    from experiments import jr03_kernels

    config, seeds = jr03_kernels.fixture_inputs()
    design = state.digest(config)
    phases = ['PRE_DIAG']
    if branch in ('A', 'both'):
        phases.append('A')
    if branch in ('B', 'both'):
        phases.extend(('B_TRAIN', 'B_VALID', 'B_TEST'))
    rows = []
    with directory(scratch.path) as fd:
        for phase in phases:
            report, payloads = jr03_kernels.phase_payloads(phase, config, seeds, fd, {}, scratch, missing_a=missing_a)
            if payloads:
                for name, raw in payloads.items():
                    scratch.write(f'{phase}/{name}', raw)
            rows.append({'phase': phase, **report})
    return {'n': 32, 'scientific': False, 'phases': rows, 'scratch': scratch.report()}


def _interrupted(signum, _frame):
    raise InterruptedError(f'interrupted by signal {signum}')


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('inspect').add_argument('--config', required=True, type=Path)
    commands.add_parser('environment')
    check = commands.add_parser('attest')
    check.add_argument('--root', required=True, type=Path)
    check.add_argument('--seal', required=True)
    check.add_argument('--seal-sha256', required=True)
    unit = commands.add_parser('run')
    unit.add_argument('--phase', choices=PARENTS, required=True)
    unit.add_argument('--job', required=True, type=Path)
    unit.add_argument('--reservation-sha256', required=True)
    trial = commands.add_parser('fixture')
    trial.add_argument('--branch', choices=('A', 'B', 'both'), required=True)
    trial.add_argument('--missing-a', action='store_true')
    trial.add_argument('--scratch', required=True, type=Path)
    trial.add_argument('--scratch-cap', required=True, type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == 'inspect':
            outcome = checked_config(args.config.read_bytes())
        elif args.command == 'environment':
            outcome = runtime_environment()
        elif args.command == 'attest':
            with directory(args.root) as fd:
                _, manifest, _ = attest(fd, args.seal, args.seal_sha256)
            outcome = {'sources': len(manifest), 'status': 'VERIFIED'}
        elif args.command == 'fixture':
            outcome = fixture(args.branch, args.missing_a, Scratch(args.scratch, args.scratch_cap))
        else:
            signal.signal(signal.SIGTERM, _interrupted)
            outcome = scientific(args.phase, args.job, args.reservation_sha256)
        sys.stdout.buffer.write(state.dumps(outcome))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'{getattr(error, "code", "AUTHORITY_REFUSED")}: {error}', file=sys.stderr)
        return 78


if __name__ == '__main__':
    raise SystemExit(main())
