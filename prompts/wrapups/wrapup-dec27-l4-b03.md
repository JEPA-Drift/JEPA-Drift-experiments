# B03 calibration wrap-up

## Context

The B03 pilot compares three fixed detector families on four frozen L24 views, with B02 NORM diagonal geometry and a source-blind composite cutoff.

## Validated Results

Eighty-four B03-K/B02 tests and 107 B03-R/B03-K/B02 tests passed. The real DEV smoke passed 24 lineage, clock, shape and exact-prefix rows, SHA-256 `2b2950d95ef61db5e01897fd95268318209689165ae24c6dd3c6d147ce07f57e`. The seal audit passed all 24 cutoffs and independently reproduced the JEPA component rank selections. Seal digest is `5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe`. All 72 HOLD rows passed the cutoff, role, count and paired-risk audit. HOLD aggregate SHA-256 is `b8d6549148d02e17f1e3a2f06c15aac20edc03190e8e0e7bdcdff295e9fdb641`. All 84 ALT aggregate rows reproduced from 12,288 aligned local first hits. ALT digest is `823da5029bda8730f386e151a250d3bf03d71c401a4e65eb71d448da32026f0d`.

## Errors and Dead Ends

The focused tests emitted eight Pandas round-trip warnings. The accepted score source is the review-pinned IA R1 fallback.

## Current State

The unchanged effective Opus 5.6 deliveries, CAL seal and verified HOLD data were published before evaluating the predeclared ALT. Both ALT conditions used matched base and sign IDs. The verified ALT aggregate is ready for publication. The local first hits are reserved for the paired B07 analysis.

## Vigilance Points

The nominal rank size applies to the base-any reading. Report the sign-averaged risk separately and preserve first hits and prealarms. No calibrated arm selection uses HOLD or ALT.

## Recommendations

Use the local paired first hits for B07. Keep the C04 secondary reference and common-clock comparison separate from the primary factorial.
