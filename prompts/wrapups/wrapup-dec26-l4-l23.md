# L23

## Context

This fixed synthetic comparison gives the same L06 labels delays of zero, five and twenty ticks. It keeps two fitted residual scores and one privileged likelihood comparator, each calibrated for its wall-time exposure.

## Validated Results

All 46 focused tests passed. The smoke and production each emitted 54 complete rows. The production digest is `e276c6f872461038ff3659df04cbfe69083399f011021929d3f17d33af866a06`. Audit checked nine cutoffs, both clocks, matched twins, exposure and all 24 paired contrasts. See the [report](../../results/dec26_l4_l23/REPORT.md).

## Errors and Dead Ends

No production path failed. The fitted residuals stayed near the loss cap at every delay.

## Current State

The privileged likelihood detector had 111, 110 and 89 useful first hits out of 256. HOLD counts were 207, 210 and 214 out of 4,096. At twenty ticks the paired capped loss increase was 6.992 ticks [5.755, 8.229].

## Vigilance Points

The likelihood comparator uses true null and alternative probabilities. Pre-onset evidence remains a prealarm even when it arrives after onset. The comparison conditions on one frozen world and separate realized calibration for each delay.

## Recommendations

Retain the finite-horizon label-exposure conclusion with the fitted residual non-gains and the distinct privileged access.
