# F28-I08 | Theory audit

## Context

This analytic review extends the initial IA manuscript fragment with an assumption ledger and small exact witnesses.

## Validated Results

The ledger gives parity orthogonality, preservation of the first location derivative, the supported linear-efficacy comparison and the input-center expansion with an integrable Hessian remainder bound. Four direct analytic witnesses cover covariance leakage, conditional symmetry failure, the working exponential and finite-shift information. The document SHA-256 is `eee100a6afc9c9dc319174758a36d99bd897a7ec247f38526538a1e97e92a5f6`. [Audit](../../docs/sections/dec28_ia_f28_i08.md)

## Errors and Dead Ends

The linear ratio requires a convention for zero-variance directions. Its finite regular-model form uses the covariance pseudoinverse on the relevant support.

## Current State

The ledger is complete for the stated analytic scope. Its proofs and witnesses use analytic verification, with no simulation or new test code.

## Vigilance Points

The exact representation information, best linear response and calibrated first-hit records have different access assumptions and endpoints.

## Recommendations

Use the assumption ledger with the F28-I14 fragment and keep operating points and endpoint scopes attached to any new results.
