# ECB29-I07 numeraire reserve

## Context

The researcher authorized native execution on 29 December 2026 before the draft handoff, with results assigned to the dated reserve addendum. The runner used the frozen I01 EUR source contract and the archived I02 EUR calibration. Source: ECB statistics.

## Validated Results

The 26-dimensional map replaces the unique USD slot by the EUR-against-USD return and is its own inverse. The USD fit uses only transformed TRAIN returns. Full-coordinate fitted Gaussian information agrees at 0.125 nats for PC1 and PC8 in both frames. EUR and USD both support PCA8 and PCA20. The raw operational width of 26 fails the frozen conditioning rule in both frames.

The exact EUR replay matched the I02 HOLD aggregates, 16 selected PC1 and PC8 endpoints and four unchanged twin endpoints. USD used the same strict max-of-three rule on its transformed CAL epochs. On 232 scored HOLD sessions per frame and width, all four arms recorded zero alarms. PCA8 had four useful PC1 variants in each frame. Its useful PC8 variants increased from two to four, while PCA20 reported zero useful PC1 or PC8 variants in either frame. The PCA8 retained PC1 and PC8 model information moved from 0.125 nats each to 0.10915 and 0.12077 nats, respectively.

The two Opus diffs and combined patch reproduced the reviewed runner and tests. All 50 focused synthetic checks passed. The independent full-rank zero-centre TRAIN fixture passed and a deliberate centre mismatch was refused. The [READY record](../../results/ecb29_ia/i07/ECB_NUMERAIRE_READY.json) binds the source, cutoff seals and eight aggregate digests.

## Errors and Dead Ends

The first candidate rejected a valid zero-centre synthetic TRAIN fit because the comparison divided by the reference centre. The focused Opus correction uses transported TRAIN dispersion for the centre comparison and retains the fixed numerical tolerance.

## Current State

The [dated addendum](../../docs/sections/dec29_ia_ecb_reserve_20261229.md) carries the reserve findings separately from the core results. L4 published its ECB manuscript and its first two reserves at `07ead3b19ebf57b1dfcf4c493c3a5876bc296fd1`. The verified L4 receiving record establishes numerical interoperability within the prespecified bounds while preserving the original bitwise scope.

## Vigilance Points

Both signs and both frames reuse two historical backgrounds. Their attained score scales differ. The raw Gaussian information witness concerns the transported model and leaves market null risk, equal-risk dominance and cross-host equivalence unresolved. Independent L4 receiving validation and `FINANCE_TRANSFER_BLOCKED` remain in force.

## Recommendations

Integrate the reserve as a coordinate-dependence diagnostic, with the frozen EUR policy and the transformed USD CAL policy reported separately.
