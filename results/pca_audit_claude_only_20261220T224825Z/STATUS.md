# Status

Operational state `CLOSED`. Campaign result `COMPLETE` within the exploratory scope. The synthetic pilot is `AUDITED_COMMON_NOMINAL_ONLY`. The preregistered gates declined reevaluation and native D1 follow-up.

Claude Code delivered IA-1 and IA-2. The first IA-2 attempt timed out at 900 seconds. Its bounded recovery produced the initial runner. The correction received API status 429 at 23:37:46 UTC on 2026-12-20. Claude reported a 02:40 UTC reset. The single 02:42 UTC reminder was acknowledged, and the same correction resumed at 02:55:03 UTC and exited successfully at 03:03:54 UTC. Its synthetic results were reproduced exactly. An explicitly authorized follow-on mission corrected the D1 metadata validator at 03:19:19 UTC. The validator accepted the pinned public inventory with byte-identical aggregate output. The last Claude response succeeded.

The callback bridge was qualified by an idle probe and durable ACK. The window opened at 22:50:51 UTC on 2026-12-20 and admission ended at 04:20:51 UTC on 2026-12-21. The campaign stop file was created on schedule at 04:50:51 UTC. Closeout handling resumed at 21:03 UTC, when all eight worker receipts were reconciled and no campaign worker, watcher or timer remained active. Publication is confined to `explore/pca-audit-claude-only-20261220T224825Z`.

The four Python files pass targeted Pyflakes checks. The combined IA-1, IA-2, F9, F12, matched-transfer, continuous and angular-financial regression suite passed 82 tests. Publication includes the original pilot cost and replay aggregate additions. Shared scientific outputs reproduce exactly.
