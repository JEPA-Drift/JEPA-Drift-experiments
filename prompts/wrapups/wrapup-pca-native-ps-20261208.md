# P02 preservation checkpoint

## Context

P00 on `stream-pca-native-ps-20261208` preserves the finished synthetic P02 campaign under GO_PREPARE_AMENDMENT_8 and C01_READY. The pilot journal identifies a single P thread at base `754a14c37831f7ef380fe45fd7506236e5fb60ab`. The preflight found no competing P writer, active unit, pending reservation or holder of the scientific lock. P deposited its thread ID in C's local mailbox.

## Validated Results

- The CSV digest is `677e9e02244da0e67863cb9ad1d190fe51dd4caed50f1fa1f4bd9066c1a7eaa4`. Its 28 summaries match the sealed cohorts. The audit verified cohort file digests, design parents, path identities and counts of 3,840 null paths, 192 alternative paths, 240 true changes and 46 recoveries. Both length-level verdicts are `INCONCLUSIVE`.
- All 47 qualification source and contract digests match. The four differing profile originals match their profile descriptor and were recovered from the sealed W_C view. The archived profile and qualification retain separate design IDs. The historical qualification receipt records 28 scoped tests passing. P00 performed static checks and bounded artifact verification.
- The ignored archive holds 143 files listed in `SHA256SUMS`, with manifest digest `3ee92eb7e4edad1b81452a9e9c31aa177201d665121cd5e704395e4590f1fc63`. The checkpoint manifest binds local originals and synthetic evidence by relative path and digest.

## Errors and Dead Ends

All essential P02 evidence was recovered. The two older profile jobs have no standalone reservation file in the source directories. Their terminal receipts and worker preflights remain the accounting evidence. The sealed intermediates from the historical profile lack individual design-parent fields. Their payloads can be tied to the signed aggregate profile and, for the two replay chains, to each terminal audit seal.

## Current State

The local checkpoint preserves P02. The historical P02 CPU charge was 4,649.649422 s under a 6,900 s cap, leaving 2,250.350578 s and zero carryover. At P00 preflight the separate PREPARE ledger held 725.314129 s charged under a 3,600 s cap, with no pending jobs. The remainder was 2,874.685871 s before the controller, P00 and P10 envelopes of 10, 120 and 600 s. P00 is covered by its 120 s envelope. There was no new job reservation.

## Vigilance Points

- The profile-era reuse path loaded intermediates without a design binding. The amended source binds their design and expected parent and rejects foreign records. The signed historical profile is checked by receipt and aggregate hash on the qualification path.
- The amended `match_alarms` requires the full epoch set. The actual profile caller passes all replay rows for each cell and policy. Replay emits one row per fold epoch and the matcher rejects unknown, duplicate, unavailable or missing epochs.
- The historical launcher separates child and unit wall limits to leave finalization time. The P02 balance includes both profile attempts and qualification. An absent terminal receipt still requires a conservative reservation charge where recorded.
- The scan applies the mask to the cumulative counts and cumulative scores before evaluating crossings. The surrogate block signs are generated before chunking. A later change to layout or accumulation order would require binary parity of maxima, thresholds and events.

## Recommendations

Keep the two historical decisions and the unsigned draft with the checkpoint. Any later investigation of dependence or surrogate contamination requires its own scientific scope. P10 remains closed at P00.

## Publication on 19 December 2026

The 28-row P02 qualification table is published under [PCA Native PS results](../../results/pca-native-ps-20261208/README.md). Its bytes match the CSV hash in the historical checkpoint manifest. The 28 scoped fixture tests passed on the publication worktree. The local V3 specifications and implementation drafts are outside the P02 results publication.
