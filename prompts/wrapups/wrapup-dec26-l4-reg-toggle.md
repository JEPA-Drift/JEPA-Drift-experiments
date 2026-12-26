# L20 REG token control

## Context

L20 ran the predeclared compact JEPA REG toggle in linear world 101, initialization 0. The comparison reused the verified REG-on checkpoint and fit one REG-off trajectory through epoch 40 at 1,280 updates.

## Validated Results

All 36 focused tests passed. The 72-row FAIR aggregate has SHA-256 `5b2b438656121e6e2bc6296d82ee67eac5fe97f5de514fc1fdbf65f6a1f8c8f8`. Both models completed with viable rank-8 readouts. At nominal alpha 0.05 there were 13 and 14 HOLD alarms out of 256 and 25 and 28 useful ALT hits out of 64, in REG-on and REG-off order. The paired capped-loss difference was +1.625 ticks [−7.288, +10.538].

## Errors and Dead Ends

The first Opus request returned HTTP 429. The pre-existing targeted quota timer admitted a single retry, which completed under effective `claude-opus-5-6`. The existing Pandas round-trip reader raised ten deprecation warnings during the focused test run.

## Current State

The [L20 report](../../results/dec26_l4_reg_toggle/REPORT.md) and aggregate record the fixed pilot and method lineage. The source delivery passed provenance, scope and targeted behavioral checks.

## Vigilance Points

The intervals condition on one world, one initialization and the fitted cutoffs. The 40-row trajectory applies only to REG-off. The experiment evaluates a compact fixed-epoch encoder, fixed CLEAN mean target and fixed readout.

## Recommendations

Continue with the amended L4-RISK comparison on the frozen world-101 states using fresh calibration and final cohorts.
