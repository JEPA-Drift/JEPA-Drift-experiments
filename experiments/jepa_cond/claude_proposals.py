import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from .task_runner import BASE_SHA, CAMPAIGN, create_task, detach, now, read_json


FAST = Path('experiments/jepa_fast')
FILES = {
    'C1': tuple(FAST / name for name in ('financial_core.py', 'financial_run.py', 'benchmark.py',
                                        'trials.py', 'evaluate.py', 'causal_features.py'))
          + (Path('tests/test_jepa_gaussian_eval.py'), Path('tests/test_jepa_gaussian_data.py')),
    'C2': tuple(FAST / name for name in ('train.py', 'dense.py', 'attention.py', 'evaluate.py', 'benchmark.py')),
    'C3': tuple(FAST / name for name in ('train.py', 'dense.py', 'attention.py', 'financial_core.py',
                                        'financial_run.py', 'causal_features.py')),
    'C4': tuple(FAST / name for name in ('benchmark.py', 'trials.py', 'financial_core.py', 'decide.py', 'report.py')),
    'C5': (Path('tools/ops/run_jr_qual.sh'), Path('tools/ops/run_stream32_native.sh')),
}
POLICY = ('Use only Read, Grep and Glob on the staged files listed here. '
          'Return text proposals only. Never run code, use Git, write files, or use network or MCP tools.')
LAUNCH_CUTOFF = datetime.fromisoformat('2026-12-20T11:30:00+01:00')
JOB_DEADLINE = datetime.fromisoformat('2026-12-20T12:00:00+01:00')


def pinned_blob(root, path):
    return subprocess.check_output(['git', '--no-optional-locks', 'show', f'{BASE_SHA}:{path.as_posix()}'], cwd=root)


def inputs_for(role, root, review):
    sources = {path: pinned_blob(root, path) for path in FILES[role]}
    sources[Path('PLAN_JEPA_COND.md')] = (review / 'PLAN_JEPA_COND.md').read_bytes()
    if role == 'C4':
        published = Path('results/jepa_fast/l4')
        for name in ('detection.csv', 'paired.csv', 'financial/events_metrics.csv', 'financial/risk.csv', 'financial/paired.csv'):
            path = published / name
            sources[path.with_suffix('.header.txt')] = pinned_blob(root, path).split(b'\n', 1)[0] + b'\n'
    if role == 'C5':
        sources[Path('ORCHESTRATION_ASYNCHRONE.md')] = (review / 'ORCHESTRATION_ASYNCHRONE.md').read_bytes()
        path = Path('experiments/jepa_cond/task_runner.py')
        sources[path] = (root / path).read_bytes()
    return sources


def staged_launch(role, root, tasks, review, mission, callback, claude, correction=None):
    if now() >= LAUNCH_CUTOFF:
        raise ValueError('Claude launch cutoff reached')
    task_id = uuid4()
    snapshot = tasks / str(task_id) / 'source'
    sources = inputs_for(role, root, review)
    inputs = [{'path': str(path), 'sha256': hashlib.sha256(contents).hexdigest()} for path, contents in sources.items()]
    if correction is not None and read_json(correction / 'descriptor.json')['inputs'] != inputs:
        raise ValueError(f'Authorized inputs changed since the initial {role} attempt')
    prompt = (f'Campaign {CAMPAIGN}. Task UUID {task_id}. Approved base {BASE_SHA}.\n'
              f'Read-only repository snapshot: {snapshot}\n{POLICY}\n'
              f'Allowed relative files: {", ".join(str(path) for path in sources)}.\n'
              'Return at most 65536 UTF-8 bytes and respect the source/test line limit below.\n\n'
              f'{mission}')
    argv = ['/usr/bin/env', 'CLAUDE_CODE_DISABLE_CLAUDE_MD=1', 'CLAUDE_CODE_DISABLE_AUTO_MEMORY=1',
            claude, '--print', '--output-format', 'stream-json', '--verbose',
            '--restricted', '--tools', 'Read,Grep,Glob', '--allowedTools', 'Read,Grep,Glob',
            '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--disable-slash-commands',
            '--no-chrome', '--no-session-persistence', '--permission-mode', 'dontAsk', '--model', 'sonnet', '--', prompt]
    deadline = min(now() + timedelta(minutes=20), JOB_DEADLINE)
    task = create_task(tasks, role, argv, snapshot, deadline, inputs=inputs, result_format='claude-stream',
                       callback=callback, model='sonnet', task_id=task_id,
                       correction_of=correction.name if correction is not None else None)
    snapshot.mkdir(mode=0o700)
    for path, contents in sources.items():
        target = snapshot / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
        target.chmod(0o400)
    for directory, _, _ in os.walk(snapshot, topdown=False):
        Path(directory).chmod(0o500)
    if now() >= LAUNCH_CUTOFF:
        raise ValueError('Claude launch cutoff reached during staging')
    detach(task)
    return {'role': role, 'uuid': str(task_id), 'deadline': deadline.isoformat(),
            'receipt': str((task / 'receipt.json').relative_to(root)),
            **({'correction_of': correction.name} if correction is not None else {})}


def correction_target(role, attempts):
    if len(attempts) != 1:
        raise ValueError(f'{role} requires exactly one initial attempt to qualify for correction')
    original, = attempts
    receipt = original / 'receipt.json'
    if ('correction_of' in read_json(original / 'descriptor.json') or not receipt.is_file()
            or read_json(receipt)['status'] not in ('FAILED', 'TIMED_OUT')):
        raise ValueError(f'{role} has no failed terminal initial receipt')
    return original


def main():
    parser = argparse.ArgumentParser(description='Launch the next approved Claude Code proposal wave')
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--correct', choices=FILES, nargs='+', default=[])
    args = parser.parse_args()
    root = Path.cwd().resolve()
    base = subprocess.check_output(['git', '--no-optional-locks', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    if base != BASE_SHA:
        parser.error('Proposal dispatch requires the approved base SHA')
    logs = root / 'logs/jepa_cond'
    tasks = logs / 'tasks'
    claude = (logs / 'claude.path').read_text().strip()
    codex = (logs / 'codex.path').read_text().strip()
    if not all(Path(executable).is_absolute() and os.access(executable, os.X_OK) for executable in (claude, codex)):
        parser.error('Qualified CLI paths must resolve to installed executables')
    audit = read_json(root / 'results/jepa_cond' / CAMPAIGN / 'audit_checks.json')
    qualification = read_json(logs / 'callback_qualification.json')
    thread = str(UUID(os.environ['CODEX_THREAD_ID']))
    receipt_root = tasks / str(UUID(qualification['task']))
    if (audit['checks']['critical_replay_consistency']['status'] != 'PASS'
            or read_json(receipt_root / 'receipt.json')['status'] != 'SUCCEEDED'):
        parser.error('P0 and fake-child execution must complete successfully before dispatch')
    qualified = read_json(receipt_root / 'notification.json')['status'] == 'DELIVERED'
    callback = ([codex, 'queue', '--resume', '--thread', thread, '-C', str(root), '--message']
                if qualified and qualification['active_thread'] == thread else [])
    by_role = {role: [] for role in FILES}
    for path in tasks.glob('*/descriptor.json'):
        role = read_json(path)['role']
        if role in by_role:
            by_role[role].append(path.parent)
    active = sum(not (task / 'receipt.json').is_file() for attempts in by_role.values() for task in attempts)
    capacity = max(0, 2 - active)
    text = (args.review / 'PROMPTS_CLAUDE.md').read_text(encoding='utf-8')
    parts = re.split(r'^## (C[1-5]) -- ', text, flags=re.MULTILINE)
    missions = dict(zip(parts[1::2], parts[2::2], strict=True))
    if missions.keys() != FILES.keys():
        parser.error('The review package does not match the five authorized jobs')
    pending = [role for role, attempts in by_role.items() if not attempts]
    if args.correct:
        if len(set(args.correct)) != len(args.correct) or len(args.correct) > capacity:
            parser.error('Corrections require distinct roles and an available slot for each')
        try:
            jobs = {role: correction_target(role, by_role[role]) for role in args.correct}
        except ValueError as exc:
            parser.error(str(exc))
    else:
        jobs = dict.fromkeys(pending[:capacity])
    if jobs:
        auth = subprocess.run([claude, 'auth', 'status', '--json'],
                              capture_output=True, timeout=7, check=False)
        status = json.loads(auth.stdout) if auth.returncode == 0 else {}
        if not status.get('loggedIn') or status.get('apiProvider') != 'firstParty':
            parser.error('Claude Code requires first-party authentication before dispatch')
    started = [staged_launch(role, root, tasks, args.review, missions[role], callback, claude, original)
               for role, original in jobs.items()]
    print(json.dumps({'started': started, 'pending': [role for role in pending if role not in jobs],
                      'delivery': 'QUEUE' if callback else 'MANUAL_RETURN_REQUIRED'}), flush=True)


if __name__ == '__main__':
    main()
