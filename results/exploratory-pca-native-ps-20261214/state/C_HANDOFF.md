# R02 — C handoff

C 01a26871-0711-7d03-8fdb-94ddb7777718. P 01a26b06-2f2d-78c0-b4f2-a82c014101a4. D_R owns onward dispatch.

## Reproducible starting point

- `home:JEPA-Drift-experiments` on `main`, HEAD `49ef98eff7201d418b484ef4ba1d16073174495a`. Tracked diff 0, index diff 0, porcelain entries 0. The exact status is in SOURCES.json.
- `home:JEPA-pca-native-ps-20261208` on `stream-pca-native-ps-20261208`, HEAD `89cb4eaffe6efcc7381502aaa272f505fc23afb5`. Tracked diff 0, index diff 0, porcelain entries 13. The exact status is in SOURCES.json.
- `worktree-p:experiments/pca_native_ps_source.py`, SHA-256 `6fc28b16e74adf93540e9bdc8d938901eee91f96d50bef488dbca3523f6f79eb`. read_panel L91, read_calendar_prefix L122, read_price_prefix L146.
- `worktree-p:experiments/pca_native_ps_reference.py`, SHA-256 `f88a9b44114e09d985074470ae0bce9b79ad1ccb0cf7874171a1653cab7cfbd6`. equal_weight_log_levels L10, date_phases L127.
- `worktree-p:experiments/pca_native_ps.py`, SHA-256 `9f15fae97af660315584fb0724f5d334e3d9e89d17458838d83c5526e38bee7f`. build_walkforward L88, fit_calibrate_fold L211, replay_fold L237, eligible_events L284, match_alarms L320.
- `worktree-p:configs/pca_native_ps_v2.yaml`, SHA-256 `884518063410c4835f07e4f41367405e11294d5193f8e66c5c2cbab319464f9a`.
- Historical PS/MOSUM specifications, the v3 specifications and addendum, the R03 prompt, the P02 receipt and the P10 receipt are pinned in SOURCES.json.
- P must check the actual callers, imports and side effects under R03 before native reads. In particular `read_price_prefix` is the historical reader. Its presence does not confer SPY rights.

## Current A/B receipts and manifests

| Stage | Job UUID | State | Child exit | Manifest entries | JUnit cases/failures/errors |
| --- | --- | --- | ---: | ---: | ---: |
| A1.RED | `4d06812b-26e5-44dd-9b2a-c8fd819b2617` | COMPLETE | 1 | 43 | 34/34/0 |
| A1.GREEN | `a4a9457f-08a4-4a79-9f8f-3ab371d3ed55` | COMPLETE | 0 | 44 | 34/0/0 |
| A2.RED | `5478cf9f-fdc9-42dc-ab4d-3b4300eb551b` | COMPLETE | 1 | 44 | 52/52/0 |
| A2.GREEN | `216e3163-7298-46d3-ba80-f67e71679e76` | COMPLETE | 0 | 44 | 86/0/0 |
| B.RED | `b63442e8-20c4-4513-9c42-bf3a97f27838` | BLOCKED_RESOURCE | — | 45 | — |
| B.RED | `a0505a9c-f489-4cf6-beca-1208be9f2796` | COMPLETE | 1 | 45 | 44/44/0 |
| B.PATCH.r4 | `8d4808bf-d19f-4e6a-b1fa-46ed111301c8` | COMPLETE | — | 165 | — |
| B.GREEN | `7fccb463-3c14-409a-b38f-6365ace916a7` | COMPLETE | 0 | 48 | 130/0/0 |
| C.TESTS.r3 | `41a50d2d-2bac-468f-8537-8b5d43ed1083` | COMPLETE | — | 172 | — |

Each job row is linked to its exact `receipt.json` and `job.json` with the source manifest under `files`. SOURCES.json records the paths, verified digests, source digests and JUnit evidence. The applied A and B files currently match the A2.GREEN/B.GREEN manifests. The `C.TESTS.r3` job completed as a transport event. Its candidate remains unapplied and C.RED remains suspended.

## Admission, accounting and gate

- Current Direct P census. Pending jobs 0, active Direct P units 0. The full pending/active list is in SOURCES.json. For this read-only reduction, C temporarily held the existing lock with FD 9. No Direct P or C01 worker was launched.
- The historical baseline is 10 carried plus 16 Direct P REVIEW rows = 26. The legacy v11 carry gives 25, one lower. R02 is counted once from the dispatch even if its row has yet to be appended by D_R. Effective recovery missions 3/8 and aggregate 29/38 at this snapshot. Four official review slots remain reserved, with 5 recovery slots remaining under R01.
- FD 9 source budget. Gross charged 1,530,307,590 µs, signed restitution 1,200,000,000 µs and effective Direct P balance 1,469,692,410 µs before recovery. The existing recovery envelope is 600,000,000 µs, drawing on that balance. R02 60,000,000 µs claimed, R03 480,000,000 µs reserved and R04 plus closure 60,000,000 µs reserved. The historical P02 2,250-second figure has no standing for this run. See CPU_LEDGER.jsonl and C_EVIDENCE_RECEIPT.json for actual R02 use.
- Canonical lock `repo:logs/.jepa_execution.lock`. Direct P records a reservation before detached dispatch and enforces a one-CPU cgroup. The worker takes FD 9 and the finalizer measures cgroup CPU via `cpu.stat:usage_usec` through C01 v8, checking drainage before closing the receipt. The restitution adapter probes the existing inode before local admission. No qualification via the blocked PROFILE path.
- The only open eligibility checks for the separate satellite are the R03 conditional gates. P must attest native D3-239 read authority and actual calendar/header/span bounds, recheck FD 9 and enforce the reserved CPU limit, and seal the exploratory protocol before reading EVAL. C did not open native data or exercise the readers. No source or CPU obstruction beyond these as-yet-unattested local gates was established. SPY stays outside the authorized exploratory read scope. The official P21→P22 block remains in force.
