# L4 campaign status

**Operational status `CLOSED_OWN_WORK`. Scientific status `PARTIAL_KERNEL_ONLY`.**

T0 was `2026-12-20T21:56:59Z`. Admission cutoff and hard deadline were `2026-12-21T03:26:59Z` and `2026-12-21T03:56:59Z`. The scoped STOP was set at the early close on December 20. The hard-close timer was cancelled before it fired. The unit ledger had zero active workers, timers or watchers at closure.

The sonde and L4-1 exited with code 0. The finalizer initially failed because its `jq` variable name collided with a keyword. Both receipts were recovered from systemd's recorded main process exit code and exit timestamp. The tmux bridge deposited events without awakening the owner. The final L4-2 receipt reached the same owner through `codex queue`.

The L4-2 worker and its single permitted retry both returned `124` before any complete unified diff. A live `allowed` five-hour rate-limit event was observed. The available request count was undisclosed. The result is a worker timeout and an incomplete scientific campaign.
