# ECB29-I01 common ECB contract

## Context

The IA run reconciled the common 26-column, 2008–2019 ECB EXR contract against pilot commit `2460645edcbeffe88505e42d8599b699a3d3725b`. Source admission is pinned at `2c774b6bddbf2d67550cadaa091a3d3c53126d13`. Source: ECB statistics. All contract counts and information settings are derived calculations.

## Validated Results

The reviewed offline run matched the complete archived exposure. The contract contains 769 TRAIN, 700 CAL, 446 HOLD and 444 SENSITIVITY eligible intervals in 26 columns. The registered grid contains 96 variants across two historical backgrounds, with onset at tick 81 and durations of 32 and 64 sessions. The raw TRAIN sample covariance supported the PCA8 and PCA20 information calculations. Results contain no detector outcomes from those backgrounds. The contract, archived pilot and bridge score suites passed 81 focused tests on Python 3.12.9 with NumPy 2.4.4.

- `results/ecb29_ia/i01/ECB_COMMON_READY.json` SHA-256 `0d9a977015e385ffe330d6319d7019912f386e81414ac80a059ff6d92c4d57e3`.
- `experiments/r29_ia_ecb_contract.py` SHA-256 `7d56eafde215c5735199117ac5e02fd789f44bd224c3bfcbacecd9750dd7a31e`.
- `tests/test_r29_ia_ecb_contract.py` SHA-256 `e8e6bbf0f3c88463b632a3c82d10040865be8a2b52cfd9729d92aeea58035ee9`.
- Native metadata SHA-256 `6ea0cebc1a39f596b998edbb3e3f18f46b1c4ef14919f1aeee597069f1e084e2`. Archive SHA-256 `b5d17f9c2054527565b99161bd77c00f5b848cec08b141a6b0eaf73ad588607a`.

## Errors and Dead Ends

The first Opus patch reported a pilot source digest mismatch without refusing the exposure receipt. An Opus correction made that mismatch terminal and added a synthetic regression. Bubblewrap 0.4.1 required launching with an empty environment from `env -i`. The read-only mount and separate network namespace were verified before native execution.

## Current State

The READY record binds the common runner, metadata and both patches authored by Claude Code with effective `claude-opus-5-6`. The exchange contains code and metadata. The archive and native arrays remain private.

## Vigilance Points

`FINANCE_TRANSFER_BLOCKED` remains in effect. L4 must independently admit the authenticated receive copy and reconcile its locally derived return digests. A mismatch leaves cross-host equivalence unestablished. The fitted Gaussian information quantities are TRAIN proxies. Reusing the two historical backgrounds is retrospective.

## Recommendations

Use the frozen target grid and episode clock for ECB29-I02. Preserve separate checks for retained information, direction estimation, covariance estimation and threshold cost.
