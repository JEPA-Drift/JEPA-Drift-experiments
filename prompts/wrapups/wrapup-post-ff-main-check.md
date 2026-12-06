# Post-fast-forward maintenance qualification

## Context

The researcher authorized a local maintenance commit on `fix/post-ff-main-check` from `5357e701b683694c2a06b16717593b6efe0ca8aa`. The authorization covered the complete integrity suite with read-only D1–D3 inputs. EUROFIDAI data, new Stream 32 experiments, integration and push were outside the authorized scope. The four baseline failures and both missing artifact paths and hashes are recorded in the [maintenance plan](../plans/plan-post-ff-main-check.md).

## Validated Results

| Check | Result |
| --- | --- |
| RED on the isolated base | Four original failures reproduced |
| Targeted GREEN | 27 passed in 32.91 s |
| Seven native modules | 200 passed in 40.03 s |
| `make prompts-check` | 34/34 |
| `make check` | Exit 0, `pyflakes` passed |
| Pytest group 1 | 37 passed in 36.76 s |
| Pytest group 2 | 3,523 passed, 71 skipped in 1,600.01 s |

The full check used Python 3.12.9 from the pinned `.venv`, deterministic BLAS and seed settings, FD9 and two distinct external pytest temporary directories. It had zero failures, errors or deselections. All four original failing tests passed. D1–D3 integrity inputs were available, including the D3 cache for in-memory reconstruction and the sealed FULL2000 trials for read-only inspection. Read-only mounts protected `data/` and excluded EUROFIDAI.

The five D4 skips were `test_d4_shape`, `test_load_universe_matches_finite_returns[d4_eurofidai]`, `test_d4_loader_contract`, `test_d4_panel_layout` and `test_d4_splits`. They require D4 derived files that were absent from the test sandbox. The other 66 skips were all cases in `test_stream32_t7_launcher.py` because the legacy launcher artifacts are outside Git and absent from the isolated worktree. The six untracked slide tests collected earlier on `main` were absent from this worktree. The candidate adds one tracked VI2 test.

| External evidence | SHA-256 |
| --- | --- |
| `make-check.log` | `0a1f50c9d7778444e0c6196a6599219d66994b7af006c32488a77c8b2edad6a4` |
| `prompts-check.log` | `f44471f8d48edf0be4db94472391a60092c19f73afb35415005d5c3c8b6a11aa` |
| `tested-inputs.patch` | `39e59bf1263bf242db072d3607ac029d85564dea1340419b20ad854aeae3fc9b` |

## Errors and Dead Ends

The first sandbox attempt failed before pytest collection because `/dev/null` was inaccessible. The successful retry provided a private `/dev` and used fresh temporary directories. The qualification logs are outside both pytest basetemps. Test-created fixture files were moved out of those directories after the run.

The final reindex encountered duplicate local and git identities in the shared jCodeMunch store. The retry uses a worktree-specific store under the ignored `graphify-out` directory and preserves the existing indexes.

## Current State

The VI2 launcher emits `VI2_AUTHORITY_REFUSED` while retaining the historical branch, SHA and signed authorization checks. The production tests generate independent synthetic witnesses for the scoped source reader, the sealed backend, the mount fences and the resumed publication chain. The R negative control refuses a truncated frame before loading the QP backend. The five protected PCA publications were verified across 43 files. The archive design `1774bb08cb0a7b927b9238a4816c95f93d966ff4d42e6c84988030b11f970579`, realization `1e109b90bf84c00f2c337d2e10d4bc353c2bb9c17fa4d09a26e14aac5077970f` and historical executor and publication seals were preserved.

## Vigilance Points

The maintenance qualification belongs to the isolated branch. The local `main` and its remote-tracking ref remain at `5357e701b683694c2a06b16717593b6efe0ca8aa`. The commit uses `JEPA-Drift Authors <jepa.drift@gmail.com>` and contains only the launcher, tests and maintenance documents. Private archives, logs and data stay outside the commit.

## Recommendations

Await separate researcher authorization before integration or push. There is no deferred D1–D3 check due to data availability. Record the final branch and `main` state after any authorized integration.
