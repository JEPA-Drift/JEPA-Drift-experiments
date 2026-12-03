# Wrap-up — Stream 32 T7 P1+P4 launcher fixtures maintenance

## Context

Maintenance on `main`, not a stream. The 85 tests of `tests/test_stream32_t7_p1_p4_launcher.py`
loaded the T7 P1+P4 supervisor, wall guard and worker from `logs/stream-32-t7-p1-p4/`, a directory
excluded by `logs/` in `.gitignore`. A clean install or a `HEAD` extraction therefore could not run
the suite. Objective: make the tests self-contained without touching the historical scripts, the
scientific results, the manifests or the seals.

Decision taken by the researcher before implementation: redact the three local absolute paths rather
than version them, and add this dedicated wrap-up instead of refreshing the historical T7 ones.

## Validated Results

- Baseline before the change: `85 passed in 1.85s` in the working tree.
- After the change, in place: `85 passed in 1.99s`.
- After the change, from a `git archive HEAD` extraction where
  `logs/stream-32-t7-p1-p4/` is absent: `85 passed in 2.31s`. The archive still carries the 14 tracked
  legacy `.log` files under `logs/`, none of which is a T7 script, so the negative control targets the
  old fixture directory and the absence of any `t7-p1-p4-*` file under `logs/`. The run does not
  recreate that directory.
- Tests collected by the file: 85, unchanged in count and in assertions. No assertion body was edited.
- `bash -n` on `t7-p1-p4-worker.sh`: clean. pyflakes 4.0.3 on both Python fixtures: clean. pyflakes on
  the modified test file: clean.
- `diff` against the live `logs/` originals: 2 changed lines in the supervisor, 0 in the wall guard,
  1 in the worker — exactly the three documented redactions.

Fixture artefacts:

| Fixture | Original SHA-256 (GO pin) | Committed SHA-256 |
| --- | --- | --- |
| `t7-p1-p4-supervisor.py` | `b9316cbd859e67f8cfd04f222bff6b52a71e7288714877d7fe56aced3bf9fed0` | `1f06f6bf830b4e59825b8bc5f51d755681f6c6199a1be8277da695107e7c3d68` |
| `t7-p1-p4-wall-guard.py` | `2e1ea82ff0d6a386098c296c74d2a9b61c94f406ba60d39eeb3a54ce6682ca53` | `2e1ea82ff0d6a386098c296c74d2a9b61c94f406ba60d39eeb3a54ce6682ca53` |
| `t7-p1-p4-worker.sh` | `70d9e6fd0ed8f1b3a58362b0d8717a92f160e39ecff0c39b587316196c22fb7d` | `34945f526137897e27255d422a5207518c951d6664029e5d85b1e21258bbf5b8` |

The three original hashes equal the pins recorded under `scope.files` of the three signed GO documents
of 2026-11-28 (`qual-smoke-continuous`, `qual-cal10k`, `full` with decision `FULL_GO`), which
establishes that the checkout copies are the Full-era scripts.

## Errors and Dead Ends

- First redaction proposal wrapped placeholders in angle brackets (`<REDACTED_REPO_ROOT>`). In Bash,
  `lock=<REDACTED_REPO_ROOT>/...` parses `<` and `>` as redirections. Caught during plan review; the
  convention became `/__REDACTED_REPO_ROOT__` and `/__REDACTED_HOME__`, identical in Python and Bash,
  with the worker assignment quoted.
- The supervisor resolves `ROOT = Path(__file__).resolve().parents[2]`. At the fixture depth that
  yields `tests/`, not the repository root. Fixing it by changing the fixture layout would have
  required a directory outside the requested `tests/fixtures/stream32_t7_p1_p4/`; the loader instead
  pins `module.ROOT` back to the repository root.
- A first verification plan copied the whole checkout into a temporary tree. Rejected: it duplicated
  local data for no gain. The gate now extracts `git archive HEAD` into a private temporary directory.

## Current State

New files: the three fixtures and their `README.md` under `tests/fixtures/stream32_t7_p1_p4/`, plus this
wrap-up. Modified files: `tests/test_stream32_t7_p1_p4_launcher.py` (three loader lines and one
reassignment) and `docs/DEVIATIONS.md` (entry `C-t7-launcher-fixtures`).

The three originals under `logs/stream-32-t7-p1-p4/` are byte-identical to their pre-maintenance state.
No result, manifest or seal was touched. No campaign was relaunched. No local artefact was deleted.

## Vigilance Points

- Two fixtures are not byte-identical to their originals. Any future audit that compares a fixture hash
  with a GO pin will see a mismatch by design. The README records both series and the exact three
  substituted lines; the pinned originals remain the reference.
- `module.ROOT` is a deployment constant, not logic under test. No assertion reads it, and the two CLI
  tests monkeypatch it. A future test that depends on `ROOT` resolving from `__file__` will see the
  repository root, which is the historical behaviour.
- The placeholders are deliberately non-resolvable. Code paths that use them (`held`, `notify`) cannot
  run from the fixtures, by design.
- The fixture set covers only the three scripts the suite needs. `run-t7-p1-p4.sh` and
  `check-t7-p1-p4-status.sh` keep living in the gitignored tree and are not versioned here.

## Recommendations

- Keep the fixtures frozen. When the T7 runtime scripts change, capture a new fixture set rather than
  editing the copies.
- If the suite later needs `run-t7-p1-p4.sh` or `check-t7-p1-p4-status.sh`, extend the same directory
  and the same README table instead of reintroducing a `logs/` dependency.
- Run the file's 85 tests from a `HEAD` extraction at least once per environment change: that is the
  cheapest guard against a reintroduced external dependency.
