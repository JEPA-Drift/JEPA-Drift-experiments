# C14 calibration-scope DEV profile

## Context

C14 compares a known-family and broad composite using identical frozen C02 score paths in new Gaussian and GARCH-t7 panels. Claude Code Opus 5.6 delivered the exact patch `a8d2133c87471035506454d78b086aed5db6fdfa09b3010c58646235207f110a`.

## Validated Results

58 focused tests passed. The DEV process ran for 21.86 seconds at 221,280 KiB peak RSS. The 12 workload rows project 156.57 seconds including FIT setup. The C02 source matches its original reviewed pin. The pilot ran for 157.19 seconds at 219,480 KiB peak RSS. Review joined 72 CAL, 72 HOLD, 72 ALT and 108 paired ALT scope rows. The profile and pilot output directories each contain a SHA256SUMS manifest.

## Errors and Dead Ends

The DEV profile contains timing and design only.

## Current State

The Opus, profile and pilot receipts are acknowledged. At nominal 5%, the broad cutoff reduces full-score useful recall by 5.86 points in CLEAN and 9.38 in QUARTER_X2 for GARCH-t7, with fewer HOLD crossings in each case. The first-ranked arm by useful recall remains full across both scopes.

## Vigilance Points

Compare cutoffs and binding strata before outcomes. Preserve attained HOLD risk in every scope and retain both signs per ALT base.

## Recommendations

Carry both calibration scopes and every binding cell into the evidence synthesis. Keep observed risk beside useful recall and capped loss.
