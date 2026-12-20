# Wrapup — PCA counter-audit F15-R

## Context

The new IA GO pinned `a3488c3d9e7f1488a5cd1f187d461f3b963b0106` and authorized the
`explore/pca-audit-next-20261220T215208Z` branch. The bootstrap clock started at
2026-12-20T21:52:10Z, with admission cutoff at 2026-12-21T03:22:10Z and hard deadline
at 2026-12-21T03:52:10Z.

## Validated Results

The D1 inventory replay was byte-identical. An independent scan reproduced the complete session
and disjoint window counts in each role. Disjoint 375-session epoch counts for FIT, CAL, HOLD and
ALT are 3, 1, 1 and 1. Details are in the [publication](../../results/pca_audit_next_20261220T215208Z/).

| CSV | SHA-256 |
| --- | --- |
| COST.csv | `665b52bea09615d838572eed2f73db6349e88d9dfbf0b5d540b9c0f36db19096` |
| EXPOSURE.csv | `8599894a33d3c7b78b88d2675e39461505a5e1d96a6aeef60adc36e176f59126` |
| NEXT.csv | `0b0ca85ea6679b0eb8a32ae4a4b9a7d9e44d6c6b74e82afbdcad3597ef242c43` |
| OUTCOMES.csv | `5437c4996ffdf7abaa7efed4b209e6de260bc001c3a141214abc9833be621ae9` |
| PAIRED.csv | `1715bf28656293787fd266f37f7c58e37e2674f2cca707f1b7ef373ab6b8eb17` |
| RISK.csv | `6f0b04cbfe0e48ac24cd7e0d4a3af1d9710ecc5a65952a36699072e289f9bf43` |

## Errors and Dead Ends

The archived GO copy differed from its manifest. The explicit GO supplied by the researcher
controlled execution. The referenced scientific and operational protocol files matched their
manifest. Claude admission returned the local guard code 77 before dispatch due to unverified
capacity and L4-1 coordination. No API attempt or reset time was recorded.

## Current State

The Codex queue probe and D1 inventory produced successful terminal receipts in the campaign's
local spool. The IA-1 code-only snapshot and brief are retained there. The inventory ran with
Python 3.12.9, NumPy 2.4.4, SciPy 1.17.1 and pandas 3.0.6 under single-thread BLAS settings.
Scientific status is `PARTIAL`.

## Vigilance Points

The native null is unidentified. Cohorts for the proposed F15-R pilot were ungenerated.
The score and intervention contracts, attained risk and paired performance remain unverified.

## Recommendations

F15-R requires a reviewed IA-1 kernel and IA-2 harness before any pilot. D1 exposure supports
descriptive reporting. Any bootstrap experiment would retain the donor-conditional qualification.
