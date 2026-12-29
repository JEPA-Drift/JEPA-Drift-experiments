# ECB29-I03 CAL-only calibration sensitivity

## Context

The sensitivity uses the frozen common contract at `4a909c7b1c913ce758253aee6edfd2834b9e84ed` and the sealed I02 primary policy and endpoints at `92cb8ad3d78d81222543a735ed73731485d5014a`. Source: ECB statistics. All detector measures are derived calculations.

## Validated Results

The historical cutoffs matched I02 exactly. The secondary policy used 1,024 shared surrogate epochs of 180 sessions, drawn as whole vectors from the 700 eligible CAL intervals. Blocks had nominal mean length 21 and realized mean length 18.53, including 240 forced boundary restarts. The strict rank-974 cutoff left 50 surrogate maxima above it and one tied at it for each width. Both policy receipts were sealed before final scoring or access to the I02 final aggregates.

The bootstrap cutoff increased from 6.311 to 9.010 for PCA4, from 5.294 to 8.655 for PCA8, and from 38.698 to 42.994 for PCA20. Those are changes on each width's own score scale. Each policy produced zero alarms and zero above-cutoff sessions in two dated HOLD epochs and 232 scored sessions per width. The 96 variants per width remained paired to their original two backgrounds. PC1 useful hits fell from 12 to six for PCA4 and from eight to five for PCA8. PCA8 useful PC8 hits fell from three to zero. PCA20 recorded zero useful hits under either policy. The other targets recorded zero useful hits under both policies.

- `results/ecb29_ia/i03/ECB_CALIBRATION_READY.json` SHA-256 `55f9a5dc6fa3942e68090c841bbcf9056e3cab78af3ed77fb5e0382dd0f3dcbd`.
- `BOOTSTRAP_POLICY.json` SHA-256 `853a85c6cf44d1de15872137f7beb796fb085eb50c75a26a52e19517333183fd`.
- `HISTORICAL_POLICY.json` SHA-256 `5786397f2bfc6699c26cbd66973fa81f53249d87f6a999d21ea95d4374cb3389`.
- `experiments/r29_ia_ecb_calibration.py` SHA-256 `d22139d7d14160e0613cfb7566ee798c58f7aa24c44c6fbe5e4a31fca8302801`. The READY record pins all seven output files and the focused test source.

## Errors and Dead Ends

FULL26 remained unavailable under the inherited TRAIN condition rule. It has no bootstrap threshold or endpoint reading.

## Current State

Claude Code with effective `claude-opus-5-6` authored the typed policy runner and tests. The calibration, dimension, contract, pilot and bridge score suites passed 105 focused tests. Independent synthetic witnesses matched three scalar block paths and the strict order statistic.

## Vigilance Points

The empirical reference is conditional on the adopted CAL data and block rule. Surrogate epochs add no independent market history. Population false-alarm risk and native exchangeability remain unestablished. L4 use requires independent admission and numerical reconciliation. `FINANCE_TRANSFER_BLOCKED` remains in effect outside the authorized source-specific scope.

## Recommendations

Use the typed policies and the stored two-background endpoint comparisons when interpreting the calibration sensitivity. Keep the historical max-of-three reading as the primary descriptive reference.
