import json
import os
import signal
import sys
from datetime import datetime, timedelta, timezone

import pytest

from experiments.jepa_cond.claude_proposals import correction_target
from experiments.jepa_cond.task_runner import create_task, notify, run_task


@pytest.mark.parametrize(('program', 'state', 'returncode', 'error'), [
    ('print(\'{"type":"result","result":"ok"}\')', 'SUCCEEDED', 0, None),
    ('raise SystemExit(7)', 'FAILED', 7, None),
    ('import time; time.sleep(20)', 'TIMED_OUT', -signal.SIGTERM, None),
    ('print("invalid JSON")', 'FAILED', 0, 'INVALID_RESULT'),
    ('import os, signal; os.kill(os.getpid(), signal.SIGUSR1)', 'FAILED', -signal.SIGUSR1, None),
    ('print("x" * 131072)', 'FAILED', None, 'OUTPUT_LIMIT'),
    ('import sys; sys.stderr.write("x" * 131072)', 'FAILED', None, 'OUTPUT_LIMIT'),
])
def test_terminal_receipt(tmp_path, program, state, returncode, error):
    task = create_task(tmp_path, 'FAKE', [sys.executable, '-c', program], tmp_path,
                       datetime.now(timezone.utc) + timedelta(seconds=1), output_bytes=4096)
    receipt = run_task(task)
    assert receipt['status'] == state
    if returncode is not None:
        assert receipt['returncode'] == returncode
    if error == 'OUTPUT_LIMIT':
        assert max((task / name).stat().st_size for name in ('stdout.log', 'stderr.log')) == 4096
    assert receipt['error'] == error
    assert json.loads((task / 'receipt.json').read_text()) == receipt
    assert json.loads((task / 'child_exit.json').read_text()) == receipt['returncode']
    assert run_task(task) == receipt


def test_log_limit_does_not_limit_other_child_files(tmp_path):
    program = 'from pathlib import Path; Path("internal").write_bytes(b"x" * 16384); print("ok")'
    task = create_task(tmp_path, 'FAKE', [sys.executable, '-c', program], tmp_path,
                       datetime.now(timezone.utc) + timedelta(seconds=10), output_bytes=4096, result_format='text')
    assert run_task(task)['status'] == 'SUCCEEDED'
    assert (tmp_path / 'internal').stat().st_size == 16384


def test_callback_duplicate_and_failure(tmp_path):
    output = tmp_path / 'callback'
    fake_callback = [sys.executable, '-c',
                     'import pathlib,sys; p=pathlib.Path(sys.argv[1]); '
                     'p.open("x").write(sys.argv[2])', str(output)]
    deadline = datetime.now(timezone.utc) + timedelta(seconds=15)
    task = create_task(tmp_path, 'FAKE', [sys.executable, '-c', 'print("ok")'], tmp_path,
                       deadline, result_format='text', callback=fake_callback)
    receipt = run_task(task)
    assert notify(task)['status'] == 'DELIVERED'
    assert json.loads(output.read_text())['uuid'] == task.name
    assert run_task(task) == receipt

    failing_callback = [sys.executable, '-c', 'print("warning: resume failed"); raise SystemExit(0)']
    task = create_task(tmp_path, 'FAKE', [sys.executable, '-c', 'print("ok")'], tmp_path,
                       deadline, result_format='text', callback=failing_callback)
    receipt = run_task(task)
    assert receipt['status'] == 'SUCCEEDED'
    assert notify(task)['status'] == 'BLOCKED_CALLBACK'
    assert json.loads((task / 'receipt.json').read_text()) == receipt


@pytest.mark.parametrize(('tools', 'expected'), [
    (['Read', 'Grep', 'Glob'], 'SUCCEEDED'),
    (['Read', 'Grep', 'Glob', 'Bash'], 'FAILED'),
])
def test_claude_stream_allowlist(tmp_path, tools, expected):
    init = dict(type='system', subtype='init', model='claude-sonnet-4-6', tools=tools, mcp_servers=[])
    result = dict(type='result', result='proposal')
    stdout = '\n'.join(map(json.dumps, (init, result)))
    task = create_task(tmp_path, 'FAKE', [sys.executable, '-c', f'print({stdout!r})'], tmp_path,
                       datetime.now(timezone.utc) + timedelta(seconds=10), result_format='claude-stream', model='sonnet')
    receipt = run_task(task)
    assert receipt['status'] == expected


def test_only_one_correction_for_a_failed_initial_receipt(tmp_path):
    argv = [sys.executable, '-c', 'raise SystemExit(7)']
    deadline = datetime.now(timezone.utc) + timedelta(seconds=10)
    original = create_task(tmp_path, 'C1', argv, tmp_path, deadline)
    with pytest.raises(ValueError, match='failed terminal initial receipt'):
        correction_target('C1', [original])
    assert run_task(original)['status'] == 'FAILED'
    assert correction_target('C1', [original]) == original
    correction = create_task(tmp_path, 'C1', argv, tmp_path, deadline, correction_of=original.name)
    assert run_task(correction)['status'] == 'FAILED'
    with pytest.raises(ValueError, match='exactly one initial attempt'):
        correction_target('C1', [original, correction])
    with pytest.raises(ValueError, match='failed terminal initial receipt'):
        correction_target('C1', [correction])


def test_interrupted_worker_identity_is_reconciled_without_running_payload(tmp_path):
    task = create_task(tmp_path, 'FAKE', [sys.executable, '-c', 'print("never execute")'], tmp_path,
                       datetime.now(timezone.utc) + timedelta(seconds=10), result_format='text')
    (task / 'worker.claim').write_text(json.dumps({'pid': os.getpid(), 'proc_start_ticks': 1, 'boot_id': 'old-boot'}))
    (task / 'stdout.log').write_text('preserved partial output')
    result = run_task(task)
    assert result['status'] == 'LOST_OR_INTERRUPTED'
    assert result['returncode'] is None
    assert (task / 'stdout.log').read_text() == 'preserved partial output'
    assert run_task(task) == result
