# F28-L02 input center and operational risk

## Context

F28-L02 reuses the L01 frozen W101 encoders and compares raw and center-estimated odd codes in two independent raw FIT panels, A and B. Each observed sign supplies its own actual reflected encoder input. Distinct endpoint cutoffs preserve the positive orientation as primary and base-any as historical secondary. The skew stress uses its own single-orientation null trajectories and both transported and matched cutoffs with the symmetric transforms fixed.

## Validated Results

The verified effective `claude-opus-5-6` patch has SHA-256 `6066714157324d11812636968e3e94d4a2e1b8f344d42a129572aa6afbec461e`. Pyflakes, 67 focused tests and the synthetic smoke passed, with nine Pandas round-trip warnings in the tests. The synthetic lock has content digest `184e03fd00e02f7a19ab23d999340a1be67ffd55a11423c0e5dd41385398ef68`. The reviewed source binds the published L01 lock exactly and gates HOLD on a published calibration seal. ALT remains closed in this implementation.

## Errors and Dead Ends

The real cache footprint is projected above current root-filesystem space for the full study. A private RAM-backed scratch directory is reserved for ephemeral arrays. Locks, receipts and audit outputs remain durable.

## Current State

The code and [decision rule](../../results/dec28_l4_f28_l02/DECISION.md) are ready for a bounded real W101 FIT/NORM/DEV trial and an initial NORM-cache timing. No production calibration or evaluation data were generated for this source delivery.

## Vigilance Points

The two panels share the skew trajectories and have separate FIT and symmetric outcome roles. Use distinct signs correctly when an estimated center differs from the true center. Risk allowance is defined only for the composite positive-orientation operational comparison. Primary tables retain both panels and both null regimes separately.

## Recommendations

Verify both real FIT identities, actual signed-input reflections, known-center isolation and the timed NORM cache before opening CAL. Verify and publish the exact CAL seal before HOLD, then publish the independent HOLD aggregate before ALT.
