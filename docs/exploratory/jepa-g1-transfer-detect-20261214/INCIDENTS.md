# Execution incidents

| Scope | Event | Disposition |
|---|---|---|
| Local detection v1 | The local container reached its wall cap. CAL was sealed but no HOLD or ALT rows were persisted. | The pack's complete v2 is the reproduction reference. The v1 directory remains intact. |
| Initial server profile | The historical KL table contained more than one epoch for a representation and returned multiple rows when indexed without epoch. This happened before opening CAL, HOLD or ALT. | The revised source explicitly selects epoch 200 for frozen networks and the TRAIN fit at epoch 0 for PCA8. The revised design requalified the shared-lock entrypoint, reran the tests and completed profiling. |

The initial server design is `680e55896ddf640d24c688f6158d68cde351fdecd5c23c7ab39858450adf5ccd`. The current design is `a1362d2a574c2c5ffbcb8bd07f63130e99bfb08df82aab0e48c88f9daae8ea8a`. Receipts for both designs enter the same cumulative ledger. The epoch query correction preserved the prescribed arms, fit identities, cohort seeds, sample sizes, prior and estimands.

The server and local v2 agree on the twelve epoch-200 checkpoint hashes and on both PCA monitor hashes. The twelve G1 monitor hashes differ from local v2. The parent analytic map divides by column scales after applying the weight to the residual projection. The local script divides the projection columns before applying the weight. The two evaluation orders are algebraically equivalent in exact arithmetic. T2-R reproduces the threshold values within tolerance and agrees on every first hit. T2-N uses the same server monitor seal as T2-R.
