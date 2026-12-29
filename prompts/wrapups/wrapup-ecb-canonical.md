# ECB canonical numeric reference

## Context

The researcher authorized one private IA-to-L4 transfer to reconcile the derived numeric reference. L4 reported exact agreement on all 39 source digests and disagreement on the six derived return digests. The common reference at `4a909c7b1c913ce758253aee6edfd2834b9e84ed` remains frozen.

## Validated Results

Claude Code with effective `claude-opus-5-6` authored the local exporter. The exporter, contract and pilot passed 46 focused tests. The pinned IA offline run reproduced the published canonical digests for all six role-return arrays and ten fitted arrays before writing them. The 16 numeric files and their private manifest were independently read back from the archive and matched the original digests. The numeric format is little-endian float64 NPY with pickle disabled.

The private archive `ECB_COMMON_CANONICAL.tar.gz` is 505,908 bytes with SHA-256 `3242b59ebdf89336aa78ec480781afcc8cdec06cf8ef5490686224b3fa77545b`. The separate checksum notice is `results/ecb29_ia/exchange/ECB_CANONICAL_CHECKSUM.json`.

## Errors and Dead Ends

The first archive attempt could not invoke external gzip inside the sandbox. The approved tar layout was retained and compressed with the pinned Python standard library inside the same offline boundary. Only the verified archive was released to the private delivery directory.

## Current State

The private delivery directory contains the archive, `CANONICAL_READY.json` and `SHA256SUMS`. Git carries only the checksum notice and this operational summary. The source archive, original READY, target grid and completed IA science remain pinned.

## Vigilance Points

Receiving validation and cross-host numerical equivalence remain pending. The archive is authorized for one private delivery to L4. `FINANCE_TRANSFER_BLOCKED` remains in effect for other sources.

## Recommendations

Verify the archive against the separately authenticated checksum and recompute each published canonical digest inside the reviewed L4 sandbox.
