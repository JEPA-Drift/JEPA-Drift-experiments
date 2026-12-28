# R29 IA ECB source admission

## Context

The researcher authorized independent validation of a sealed ECB EXR pre-2020 archive and one local pilot conditional on admission. Source: ECB statistics.

## Validated Results

The validator reconciled 39 acquired series and two absent keys, 185,640 rows in total, 183,558 numeric rows, 2,082 published missing rows and 5,437 proxy dates. The original READY matched SHA-256 `423fae3009cb83a78339d32ab627b95d62c50883565f8c5f1d613d82d440c591`. The independent aggregate receipt matched `70ddb9e015bf265863e8be56f76627b3315d69ed3d95c88b917e3c5ec6021f08`. The exact archived Opus diff matched `62c81462cfe05095790d81d079e8b989c95cccf578027c2bfcdda319deab3700`. All 11 focused synthetic tests passed.

## Errors and Dead Ends

The original acquisition validator can invalidate its own READY on a failure path. The independent verification used reviewed code in a read-only mount with network access disabled and diagnostics suppressed.

## Current State

The independent IA decision and callback ACK are durable. The pilot implementation was admitted to the existing supervised Opus route with a metadata-only snapshot. The admitted archive and campaign deadlines are pinned. The global finance transfer gate remains closed.

## Vigilance Points

The retrieval vintage is retrospective. The archive union is a publication proxy, separate from the TARGET session calendar. TRY and RON follow the prespecified exclusion rule. ILS falls outside the submitted freeze. The archive counts give neither the scientific panel width nor its complete-epoch capacity.

## Recommendations

Reconcile the scoped pilot callback against the frozen protocol before any detector run. Publish calendar feasibility and evaluated results as separate decisions, each tied to its source and aggregate receipts.
