# R29-I04 wrapup

## Context

Compare the pinned R29-I03 learner, the fixed 17-direction bank and a privileged true-direction arm on the synthetic stand-in. The researcher limited execution to the prespecified true-p0 DEV gate.

## Validated Results

The learner recorded 8 useful positive-orientation hits of 128 and the bank recorded 2. The difference of 4.6875 percentage points fell below the preregistered five-point minimum. Attained DEV HOLD crossings were 6 and 14 of 256. The privileged reference recorded 38 useful hits and 17 HOLD crossings. The status is `CLOSED_AT_THE_DEV_GATE`; READY SHA-256 is `e79528bf66b8a0e993c8499dfe19c7dbb9fd0c18706b83f37ac988d61944eefc`. [Report](../../docs/sections/dec28_ia_r29_i04.md) [READY](../../results/r29_ia/i04/dev/READY.json)

## Errors and Dead Ends

The first Opus implementation scored both p0 strata in its DEV command. The scoped Opus correction restricted DEV scoring and reporting to true p0 before any production draw. Nine focused fixtures passed after correction. The attained first-hit gain did not clear the fixed continuation criterion.

## Current State

The audit reconciled all artifact and source hashes, frozen cutoff order, 12 signed outcome cells and 24 paired contrasts. A direct sample recomputation matched the fixed bank's complete capital. Only NORM, FIT and the declared DEV roles appear in the ledger. Runtime was 5.19 seconds with 226.90 MiB peak RSS. [Role ledger](../../results/r29_ia/i04/dev/ORDER.csv) [Runner](../../experiments/r29_ia_i04.py)

## Vigilance Points

The learner and bank operated at different attained HOLD risks. The synthetic stand-in and privileged reference define the scope of the result. The final pilot, latency and a larger bank remain closed under this decision. `FINANCE_TRANSFER_BLOCKED` remains effective.

## Recommendations

Carry the closed gate, exact base counts and attained risks into the manuscript. Report the privileged direction reference separately.
