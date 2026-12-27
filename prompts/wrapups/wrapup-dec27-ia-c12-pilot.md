# C12 exact K239 pilot runner

## Context

The runner uses the exact three non-oracle I04 R1 operations on the C12 K239 GARCH-t7 workload. The initial and incremental implementations came from Claude Code Opus 5.6. Patch SHA-256 values are `52fa649d3000e991f5f8a7b92312d82895796440dfb8b7b22ca2314dd9d26f25` and `c2d308815eaf924281b80bc0f5625d5f0db39b1ee9ae00373047d79ec6415cb6`.

## Validated Results

21 focused tests passed. The driver gates on all seven verified DEV artifacts and the full frozen design. The role order is CAL, HOLD and ALT, with a complete unique HOLD reference roster required before ALT generation. The tests cover missing, duplicated and unexpected HOLD keys, round-trip precision and signed and base-paired first-hit counts. Runtime preflight verified 173 unchanged profile sources and the seven pinned DEV tables.

## Errors and Dead Ends

The initial source passed its tests but deferred the missing-HOLD-key failure until after ALT generation. The incremental patch moves that check before the draw and sets round-trip precision for the profile read.

## Current State

The pilot runner passed source review and preflight for CAL256, HOLD512 and signed ALT128 bases per stratum. The DEV cost evidence supports a proposed 2,400-second limit.

## Vigilance Points

Assess realized HOLD risk alongside outcomes. The Gaussian-reference information is not a GARCH-t7 likelihood, and the paired intervals condition on the realized FIT and CAL.

## Recommendations

Reconcile CALIBRATION and HOLD before reading signed and pooled ALT outcomes. Retain the full-minus-diagonal contrast even if it is weak or negative.
