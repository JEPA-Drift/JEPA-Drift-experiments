# Stream 32 · T7 P1+P4 launcher fixtures

Frozen copies of the three historical Stream 32 T7 P1+P4 runtime scripts. They exist so that
`tests/test_stream32_t7_p1_p4_launcher.py` runs without the gitignored `logs/stream-32-t7-p1-p4/`
directory.

**Test use only.** Do not edit these files, do not execute them as production launchers, do not
install them on a host. The live implementations belong in the gitignored `logs/` tree, where the
campaign seals expect them.

## Provenance

Source: the main checkout's `logs/stream-32-t7-p1-p4/` directory (excluded by `logs/` in
`.gitignore`). The three files are the runtime scripts pinned by the three signed GO documents of the
campaign, all of which record the same three hashes under `scope.files`:

| GO document | Decision |
| --- | --- |
| `prompts/GO-stream-32-t7-p1-p4-qual-smoke-continuous-20261128.json` | `RUNTIME_GO` |
| `prompts/GO-stream-32-t7-p1-p4-qual-cal10k-20261128.json` | `RUNTIME_GO` |
| `prompts/GO-stream-32-t7-p1-p4-full-20261128.json` | `FULL_GO` |

The source files carry mtimes of 2026-11-28, before the Full campaign; their hashes equal the
`FULL_GO` pins, so they are the Full-era scripts and were not modified afterwards.

## Hashes

Two deliberate series. The originals stay untouched on disk and keep their GO pins; the committed
copies carry the three redactions listed below.

| Fixture | Original SHA-256 (GO pin) | Committed SHA-256 | Bytes | Modified lines |
| --- | --- | --- | --- | --- |
| `t7-p1-p4-supervisor.py` | `b9316cbd859e67f8cfd04f222bff6b52a71e7288714877d7fe56aced3bf9fed0` | `1f06f6bf830b4e59825b8bc5f51d755681f6c6199a1be8277da695107e7c3d68` | 34235 | 2 |
| `t7-p1-p4-wall-guard.py` | `2e1ea82ff0d6a386098c296c74d2a9b61c94f406ba60d39eeb3a54ce6682ca53` | `2e1ea82ff0d6a386098c296c74d2a9b61c94f406ba60d39eeb3a54ce6682ca53` | 4723 | 0 |
| `t7-p1-p4-worker.sh` | `70d9e6fd0ed8f1b3a58362b0d8717a92f160e39ecff0c39b587316196c22fb7d` | `34945f526137897e27255d422a5207518c951d6664029e5d85b1e21258bbf5b8` | 925 | 1 |

`t7-p1-p4-wall-guard.py` is byte-identical to its original and is the reference for the other two:
only the lines tabulated below differ.

## Redactions

Three lines embedded absolute local paths that named the operator's account and machine. Each was
replaced by a non-resolvable placeholder built on the same convention in Python and Bash:

- `/__REDACTED_REPO_ROOT__` — prefix of the operator's local checkout;
- `/__REDACTED_HOME__` — prefix of the operator's home directory.

| File | Line | Placeholder value | Context |
| --- | --- | --- | --- |
| `t7-p1-p4-supervisor.py` | 445 | `Path("/__REDACTED_REPO_ROOT__/logs/.jepa_execution.lock")` | module constant `LOCK_PATH` |
| `t7-p1-p4-supervisor.py` | 646 | `"/__REDACTED_HOME__/.local/bin/codex"` | `argv[0]` built by `_notify` |
| `t7-p1-p4-worker.sh` | 20 | `lock="/__REDACTED_REPO_ROOT__/logs/.jepa_execution.lock"` | `lock` assignment in the main block |

The worker assignment is quoted; the original was unquoted. Quoting is defensive and changes nothing
to the expansion, the placeholder containing neither blanks nor glob characters.

The placeholders cannot resolve to an existing path: an accidental execution fails loudly instead of
touching a real lock file or spawning a real binary.

## Why the redactions are inert for the tests

- `LOCK_PATH` is read only by `_require_worker_lock`, which is reached only by the `held` sub-command.
  No test invokes `main(["held", ...])`.
- The `codex` path is read only by `_notify`, reached only by the `notify` sub-command. No test invokes
  `_notify` or `main(["notify", ...])`.
- The worker line sits inside `if [[ "${BASH_SOURCE[0]}" == "$0" ]]`. The test sources the script
  (`. "$1"`) and calls `worker_with_lock` directly, so the main block never runs.

## Reproducing the comparison

From the repository root, against a live `logs/` checkout:

```bash
diff logs/stream-32-t7-p1-p4/t7-p1-p4-supervisor.py tests/fixtures/stream32_t7_p1_p4/t7-p1-p4-supervisor.py
diff logs/stream-32-t7-p1-p4/t7-p1-p4-wall-guard.py tests/fixtures/stream32_t7_p1_p4/t7-p1-p4-wall-guard.py
diff logs/stream-32-t7-p1-p4/t7-p1-p4-worker.sh tests/fixtures/stream32_t7_p1_p4/t7-p1-p4-worker.sh
```

Expected: two changed lines, no output, one changed line.

## Checks

`bash -n` on the worker fixture and pyflakes 4.0.3 on both Python fixtures pass. Hashes above are
re-verified by `sha256sum` in the maintenance qualification run.
