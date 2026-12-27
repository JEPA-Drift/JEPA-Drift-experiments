# B03 calibration wrap-up

## Context

The B03 pilot compares three fixed detector families on four frozen L24 views, with B02 NORM diagonal geometry and a source-blind composite cutoff.

## Validated Results

Eighty-four B03-K/B02 tests and 107 B03-R/B03-K/B02 tests passed. The real DEV smoke passed 24 lineage, clock, shape and exact-prefix rows, SHA-256 `2b2950d95ef61db5e01897fd95268318209689165ae24c6dd3c6d147ce07f57e`. The seal audit passed all 24 cutoffs and independently reproduced the JEPA component rank selections. Seal digest is `5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe`.

## Errors and Dead Ends

The focused tests emitted eight Pandas round-trip warnings. The accepted score source is the review-pinned IA R1 fallback.

## Current State

The two unchanged effective Opus 5.6 deliveries and the verified CAL seal are ready for publication. The two HOLD conditions use independent bases from CAL, with matched base and sign IDs across conditions.

## Vigilance Points

The nominal rank size applies to the base-any reading. Report the sign-averaged risk separately and preserve first hits and prealarms. No calibrated arm selection uses HOLD or ALT.

## Recommendations

Publish all fixed HOLD risk readings before admitting ALT scoring.
