# F28-L03 short-episode detector controls

## Context

F28-L03 extends B15 with frozen raw and odd W101 encodings and paired fresh cohorts. It fixes a common first score tick of 65, the complete 375-tick null horizon, and independent cutoffs for the positive orientation and the historical base-any endpoint. The implementation uses diagonal Page across seven arms and adds adjacent windows for raw and odd JEPA8. PCA4 and PCA8 are dimension-unmatched references.

## Validated Results

The verified effective `claude-opus-5-6` patch has SHA-256 `c4ca2329a809e18758dd55eaf89ecf9c81b20c8367b56b5744e160ef222093d7`. Pyflakes and 87 focused tests passed. The test run reported 99 Pandas round-trip warnings. The tests cover the cohort roles, first-hit partitions at the episode boundaries, causal score prefixes, strict endpoint-specific calibration, and the DEV witness table. The current CLI keeps production CAL, HOLD and ALT closed.

## Errors and Dead Ends

The historical B15 capped-delay definition allows an after-offset hit to receive a loss below the cap. F28-L03 retains that historical field and separately reports useful loss with the full cap for every prealarm, late alarm or missed valid path. The before-offset endpoint and useful loss are the primary operational readings here.

## Current State

The frozen onsets are 126 and 189, with primary durations of 32 and 64 ticks and a 125-tick diagnostic at both onsets. The PRIVATE_SCALE_X2 nuisance still starts at tick 126. A nuisance alarm before the later target onset is a prealarm. Independent rank and risk DEV roles and target-role DEV episodes are scheduled for real-encoder qualification. F28-L02 source work is independent.

## Vigilance Points

Only positive orientation is primary. The historical base-any threshold ranks each base across its two signs and uses paired sign summaries for historical outcome comparisons. Production must preserve all failures and avoid interpreting invalid paths as operational capped-loss observations. DEV counts serve code qualification and do not estimate operational risk or power.

## Recommendations

Audit all W101 DEV rows, full-horizon cutoffs, prefix identities and first-hit partitions before authorizing a staged production outcome runner.
