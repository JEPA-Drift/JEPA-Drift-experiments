# C12 exact K239 pilot runner

## Context

The runner uses the exact three non-oracle I04 R1 operations on the C12 K239 GARCH-t7 workload. The initial and incremental implementations came from Claude Code Opus 5.6. Patch SHA-256 values are `52fa649d3000e991f5f8a7b92312d82895796440dfb8b7b22ca2314dd9d26f25` and `c2d308815eaf924281b80bc0f5625d5f0db39b1ee9ae00373047d79ec6415cb6`.

## Validated Results

21 focused tests passed. The driver gates on all seven verified DEV artifacts and the full frozen design. The role order is CAL, HOLD and ALT, with a complete unique HOLD reference roster required before ALT generation. The tests cover missing, duplicated and unexpected HOLD keys, round-trip precision and signed and base-paired first-hit counts. Runtime preflight verified 173 unchanged profile sources and the seven pinned DEV tables. The pilot ran in 28 min 59.70 s at 1,149,616 KiB peak RSS. The review joined nine CAL, 18 HOLD, 18 pooled outcome, 36 signed outcome and 108 paired rows. Hashes are recorded in `results/dec27_ia/c12_k239_pilot/SHA256SUMS`.

## Errors and Dead Ends

The initial source passed its tests but deferred the missing-HOLD-key failure until after ALT generation. The incremental patch moves that check before the draw and sets round-trip precision for the profile read.

## Current State

The exact K239 pilot is acknowledged and published. Full-minus-diagonal useful recall is +3.13 and +2.73 points in CLEAN and QUARTER_X2 at nominal 5%. Both paired intervals span zero. HOLD counts are 10 versus 18 and 16 versus 22 out of 512, respectively. All compared ALT arms have zero prealarms at this nominal level.

## Vigilance Points

Assess realized HOLD risk alongside outcomes. The Gaussian-reference information is not a GARCH-t7 likelihood, and the paired intervals condition on the realized FIT and CAL.

## Recommendations

Carry the unresolved K239 recall and capped-loss contrasts into the evidence synthesis with the paired denominators and observed HOLD risk.
