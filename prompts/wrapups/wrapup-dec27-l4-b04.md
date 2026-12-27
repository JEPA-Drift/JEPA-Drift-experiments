# B04 conditional accumulation wrap-up

## Context

Compare accumulated and two-window statistics using the same conditional source, scalar direction, clock and paired cohorts.

## Validated Results

Thirty-four focused tests and Pyflakes passed. Both audits reproduced the strict first-hit rules and direct LR thresholds for privileged true-p0 fixed-start and Page comparisons. The 61-row pilot SHA-256 is `97d463f2cd2530839acc13668b0eb2032f6e5ad47fd642a84307a0aa86357ab7`. The true-p0 Page comparison improved capped loss by 15.789 ticks at nominal 0.05, with 58 versus 51 HOLD alarms out of 1,024.

## Errors and Dead Ends

The targeted tests emitted two Pandas round-trip warnings. The observed HOLD risks differ across statistics.

## Current State

The complete Opus 5.6 delivery and CPU pilot aggregate are integrated.

## Vigilance Points

The direction is privileged throughout. Fixed-start and Page consume the true shift magnitude. Fitted-p0 likelihood expressions define working scores with empirical thresholds.

## Recommendations

Use the joint tilt-bank result as a separate access point when developing scores with unknown direction.
