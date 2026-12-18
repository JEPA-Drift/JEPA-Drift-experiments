import hashlib
import json
import os
import resource
import signal
import subprocess
import sys
import tempfile
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from selectors import EVENT_READ, DefaultSelector
from time import monotonic
from uuid import UUID, uuid4


CAMPAIGN = 'JEPA_COND_DEV_20261218'
BASE_SHA = '09bbcfb0ad24bb2c8adb54767673c3206d63d1da'
READ_TOOLS = {'Read', 'Grep', 'Glob'}


def now():
    return datetime.now(timezone.utc)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as staged:
        json.dump(value, staged, indent=2, allow_nan=False)
        staged.write('\n')
        staged.flush()
        os.fsync(staged.fileno())
    os.replace(staged.name, path)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def create_task(root, role, argv, cwd, deadline, *, inputs=(), output_bytes=1048576,
                result_format='json', callback=(), model=None, result_bytes=65536, task_id=None,
                correction_of=None, campaign=CAMPAIGN):
    if deadline.tzinfo is None or not argv or output_bytes <= 0 or result_bytes <= 0:
        raise ValueError('A task needs argv, positive limits and a timezone-aware deadline')
    task = root.absolute() / str(uuid4() if task_id is None else UUID(str(task_id)))
    task.mkdir(mode=0o700)
    atomic_json(task / 'descriptor.json', {
        'uuid': task.name, 'campaign': campaign, 'role': role, 'owner': 'Codex',
        'base_sha': BASE_SHA, 'created': now().isoformat(), 'status': 'CREATED', 'cwd': str(cwd),
        'argv': list(argv), 'inputs': list(inputs), 'deadline': deadline.isoformat(),
        'result_format': result_format, 'model': model, 'output_bytes': output_bytes,
        'result_bytes': result_bytes, 'callback_argv': list(callback),
        **({'correction_of': str(UUID(correction_of))} if correction_of is not None else {}),
    })
    atomic_json(task / 'notification.json', {'status': 'NOT_ATTEMPTED'})
    return task


def detach(task):
    argv = ['/usr/bin/setsid', '--fork', sys.executable, '-B', '-m',
            'experiments.jepa_cond.task_runner', str(task)]
    atomic_json(task / 'launch.json', {'argv': argv, 'cwd': os.getcwd(), 'at': now().isoformat()})
    with (task / 'launch.stdout').open('wb') as out, (task / 'launch.stderr').open('wb') as err:
        subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=5, check=True)


def result_details(stdout, descriptor):
    match descriptor['result_format']:
        case 'text':
            return {}
        case 'json':
            record = read_json(stdout)
            capability = {}
        case 'claude-stream':
            records = [json.loads(line) for line in stdout.read_text().splitlines()]
            init, = [item for item in records if item.get('type') == 'system' and item.get('subtype') == 'init']
            record, = [item for item in records if item.get('type') == 'result']
            tools = set(init['tools'])
            calls = {block['name'] for item in records if item.get('type') == 'assistant'
                     for block in item['message']['content'] if block.get('type') == 'tool_use'}
            if tools != READ_TOOLS or not calls <= READ_TOOLS or init.get('mcp_servers'):
                raise ValueError('Claude reported capabilities outside the approved allowlist')
            if descriptor['model'].lower() not in init['model'].lower():
                raise ValueError('Claude reported a model outside the selected alias')
            capability = {'model': init['model'], 'tools': sorted(tools), 'called_tools': sorted(calls)}
        case _:
            raise ValueError('Unknown result format')
    if record.get('type') != 'result' or record.get('is_error') or not isinstance(record.get('result'), str):
        raise ValueError('No successful result record')
    result_size = len(record['result'].encode())
    if not 0 < result_size <= descriptor['result_bytes']:
        raise ValueError('Result is empty or over its byte limit')
    return {**capability, 'result_bytes': result_size}


def notify(task):
    path = task / 'notification.json'
    prior = read_json(path)
    if prior['status'] != 'NOT_ATTEMPTED':
        return prior
    descriptor = read_json(task / 'descriptor.json')
    callback = descriptor['callback_argv']
    if not callback:
        state = {'status': 'NOT_ATTEMPTED', 'mode': 'MANUAL_RETURN_REQUIRED'}
        atomic_json(path, state)
        return state
    receipt = task / 'receipt.json'
    terminal = read_json(receipt)
    message = json.dumps({'campaign': terminal['campaign'], 'uuid': task.name, 'status': terminal['status'],
                          'receipt': str(receipt), 'sha256': digest(receipt)})
    try:
        with (task / 'notification.claim').open('x'):
            pass
    except FileExistsError:
        prior = read_json(path)
        if prior['status'] != 'NOT_ATTEMPTED':
            return prior
        return {'status': 'BLOCKED_CALLBACK', 'error': 'DELIVERY_UNCONFIRMED', 'mode': 'MANUAL_RETURN_REQUIRED'}
    argv = [*callback, message]
    atomic_json(path, {'status': 'BLOCKED_CALLBACK', 'error': 'DELIVERY_UNCONFIRMED', 'argv': argv,
                       'mode': 'MANUAL_RETURN_REQUIRED', 'at': now().isoformat()})
    stdout = task / 'notify.stdout'
    stderr = task / 'notify.stderr'
    try:
        with stdout.open('wb') as out, stderr.open('wb') as err:
            completed = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=10)
        returncode = completed.returncode
        response = (stdout.read_text(errors='replace') + stderr.read_text(errors='replace')).lower()
        error = 'QUEUE_REJECTED_OR_RESUME_UNVERIFIED' if returncode or any(
            term in response for term in ('warn', 'fail', 'error')) else None
    except (OSError, subprocess.TimeoutExpired) as exc:
        returncode = None
        error = type(exc).__name__
    state = {'status': 'BLOCKED_CALLBACK' if error else 'DELIVERED', 'argv': argv,
             'returncode': returncode, 'error': error, 'at': now().isoformat()}
    atomic_json(path, state)
    return state


def _capture_output(child, stdout, stderr, limit, seconds):
    deadline = monotonic() + seconds
    with DefaultSelector() as selector:
        selector.register(child.stdout, EVENT_READ, stdout)
        selector.register(child.stderr, EVENT_READ, stderr)
        while selector.get_map():
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(child.args, seconds)
            for key, _ in selector.select(remaining):
                allowed = limit - key.data.tell()
                chunk = os.read(key.fd, min(65536, allowed + 1))
                if not chunk:
                    selector.unregister(key.fileobj)
                else:
                    key.data.write(chunk[:allowed])
                    if len(chunk) > allowed:
                        return 'OUTPUT_LIMIT'
    child.wait(timeout=max(0, deadline - monotonic()))
    return None


def _stop_child_group(child):
    with suppress(ProcessLookupError):
        os.killpg(child.pid, signal.SIGTERM)
    with suppress(subprocess.TimeoutExpired):
        child.wait(timeout=1)
    with suppress(ProcessLookupError):
        os.killpg(child.pid, signal.SIGKILL)
    child.wait()


def _process_identity(pid):
    try:
        stat = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    except FileNotFoundError:
        return None
    if stat[0] == 'Z':
        return None
    return {'pid': pid, 'proc_start_ticks': int(stat[19]),
            'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip()}


def _exclusive_json(path, value):
    staged = path.with_name(f'.{path.name}.{uuid4()}')
    try:
        atomic_json(staged, value)
        os.link(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def reconcile(task):
    """Record an interrupted task after checking worker and child start identities."""
    terminal = task / 'receipt.json'
    if terminal.is_file():
        return read_json(terminal)
    claim = task / 'worker.claim'
    if not claim.is_file():
        raise ValueError('recovery requires an original worker claim')
    for path in (claim, task / 'child.identity.json'):
        if path.is_file():
            identity = read_json(path)
            if identity == _process_identity(identity['pid']):
                raise RuntimeError(f'the existing {path.name} process identity is active')
    descriptor_path = task / 'descriptor.json'
    descriptor = read_json(descriptor_path)
    saved_exit = task / 'child_exit.json'
    returncode = read_json(saved_exit) if saved_exit.is_file() else None
    receipt = {'uuid': task.name, 'campaign': descriptor['campaign'], 'role': descriptor['role'],
               'status': 'LOST_OR_INTERRUPTED', 'returncode': returncode, 'error': 'PROCESS_IDENTITIES_ABSENT',
               'ended': now().isoformat(), 'deadline': descriptor['deadline'], 'argv': descriptor['argv'],
               'cwd': descriptor['cwd'], 'descriptor_sha256': digest(descriptor_path),
               'wall_seconds': None, 'child_cpu_seconds': None}
    for name in ('stdout', 'stderr'):
        path = task / f'{name}.log'
        receipt[name] = path.name if path.is_file() else None
        receipt[f'{name}_sha256'] = digest(path) if path.is_file() else None
    with suppress(FileExistsError):
        _exclusive_json(terminal, receipt)
    return read_json(terminal)


def run_task(task):
    terminal = task / 'receipt.json'
    if terminal.exists():
        receipt = read_json(terminal)
        notify(task)
        return receipt
    descriptor_path = task / 'descriptor.json'
    descriptor = read_json(descriptor_path)
    try:
        _exclusive_json(task / 'worker.claim', _process_identity(os.getpid()))
    except FileExistsError:
        receipt = reconcile(task)
        notify(task)
        return receipt
    started = now()
    atomic_json(task / 'running.json', {'started': started.isoformat(), 'status': 'RUNNING'})
    stdout = task / 'stdout.log'
    stderr = task / 'stderr.log'
    limit = descriptor['output_bytes']
    deadline = datetime.fromisoformat(descriptor['deadline'])
    argv = descriptor['argv']
    returncode = None
    state, error, details = 'FAILED', None, {}
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    with stdout.open('wb') as out, stderr.open('wb') as err:
        remaining = (deadline - now()).total_seconds()
        if remaining <= 0:
            state = 'TIMED_OUT'
        else:
            try:
                with subprocess.Popen(argv, cwd=descriptor['cwd'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, start_new_session=True) as child:
                    try:
                        identity = _process_identity(child.pid)
                        if identity is not None:
                            atomic_json(task / 'child.identity.json', identity)
                        error = _capture_output(child, out, err, limit, remaining)
                    except subprocess.TimeoutExpired:
                        state = 'TIMED_OUT'
                    except OSError as exc:
                        error = type(exc).__name__
                    if state == 'TIMED_OUT' or error:
                        _stop_child_group(child)
                    returncode = child.returncode
            except OSError as exc:
                error = type(exc).__name__
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    if state != 'TIMED_OUT' and not error and returncode == 0:
        try:
            details = result_details(stdout, descriptor)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            error = 'INVALID_RESULT'
            atomic_json(task / 'result_error.json', {'type': type(exc).__name__, 'detail': str(exc)})
        else:
            state = 'SUCCEEDED'
    ended = now()
    receipt = {
        'uuid': task.name, 'campaign': descriptor['campaign'], 'role': descriptor['role'], 'status': state,
        'started': started.isoformat(), 'ended': ended.isoformat(), 'deadline': descriptor['deadline'],
        'argv': argv, 'cwd': descriptor['cwd'], 'descriptor_sha256': digest(descriptor_path),
        'returncode': returncode, 'error': error, 'signal': -returncode if returncode is not None and returncode < 0 else None,
        'stdout': stdout.name, 'stdout_sha256': digest(stdout), 'stderr': stderr.name, 'stderr_sha256': digest(stderr),
        'wall_seconds': (ended - started).total_seconds(),
        'child_cpu_seconds': after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
        **details,
    }
    atomic_json(task / 'child_exit.json', returncode)
    atomic_json(terminal, receipt)
    notify(task)
    return receipt


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('task', type=Path)
    parser.add_argument('--reconcile', action='store_true')
    arguments = parser.parse_args()
    if arguments.reconcile:
        print(json.dumps(reconcile(arguments.task)))
        sys.exit(0)
    receipt = run_task(arguments.task)
    sys.exit(0 if receipt['status'] == 'SUCCEEDED' else 1)
