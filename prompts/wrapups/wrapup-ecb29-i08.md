# ECB29-I08 exposure and uncertainty audit

## Context

The original editorial audit used I01–I04 at `33449f14d1265ac070d5638f31cb0c126ef5d39c`. The pre-freeze revision adds the published I05 fitted-Gaussian and I06 covariance nuisance exposures. Source: ECB statistics. All detector measures are derived calculations.

## Validated Results

Role exposure was reconciled to the archived open sessions, embargoes, eligible intervals, 180-session epochs and unused tails. The historical HOLD record has two epochs and 232 scored sessions per width. The 96 registered variants per width reuse two SENSITIVITY backgrounds. For the fixed PC1 case, the audit independently reproduced the B1 and B2 paired loss differences and their mean across the historical, bootstrap and omit-third-epoch readings. The revision distinguishes the Gaussian 25/513 strict rank bound averaged over CAL simulation from attained HOLD risk at the realized cutoff. It also checks the 128-base simulated ALT denominator and the 24 dependent nuisance paths per width drawn from two historical backgrounds. All 19 evidence links and 11 exposure rows were checked.

`docs/sections/dec29_ia_ecb_exposure_audit.md` SHA-256 `b5b4d8c67029d874161eafc2d8e666b372d7ebdb3260c357696ef5b6a125bc99`. The original audit is pinned at `240e10ec6e236763966eac41741bfce58a6529a7` with SHA-256 `b03ed301a6081e48cd6a718e0b2d30b51de88f441d0956398121d34ca213dc01`.

## Errors and Dead Ends

The native evidence count remains two backgrounds for sensitivity and two distinct dated HOLD epochs for burden. A population 5% false-alarm reading remains unestablished.

## Current State

The audit contains one shared exposure and inference table and the paired PC1 point summaries. Its inputs are approved published aggregates. Historical detector results and operational thresholds remain pinned.

## Vigilance Points

Native burden, conditional surrogate calibration, fitted-model risk, ARL and anytime statements require different premises. Independent L4 receiving validation remains required. `FINANCE_TRANSFER_BLOCKED` stays in effect.

## Recommendations

Use the table as the exposure and uncertainty reference for the statistical fragment and avoid treating the 96 settings as independent market exposures.
