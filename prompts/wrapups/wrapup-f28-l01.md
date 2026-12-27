# F28-L01 input reflection center

## Context

F28-L01 estimates the input reflection center from raw, unreflected W101 FIT rows. The earlier W113 assay estimated a latent mean while retaining input reflection about raw zero. The new comparison keeps the four frozen W101 encoders and separates input centering from subsequent NORM latent recentering.

## Validated Results

The corrective patch from effective `claude-opus-5-6` has SHA-256 `a7bbf55dd4b8038d81389deede8823b48f91154358671a1665f876f14e3bb999`. The accepted source checks fresh generator coordinates and isolates an operational arm's validity, fitted moments and transformed codes from the privileged endpoint. Pyflakes, 127 focused tests and the synthetic smoke passed. The test run reported 57 Pandas round-trip deprecation warnings. The synthetic lock has content digest `890561a5e33df76a58ed7bcb665499a1fe4c1da257203d9c87d21ca8bcc2994d`.

The W101 GPU job completed in 15.41 seconds and all 48 qualification rows passed. The independent audit matched the generator coordinates and raw FIT prefixes, exact source and encoder hashes, and the 8 privileged versus 40 deployable access rows. The [smoke aggregate](../../results/dec28_l4_f28_l01/SMOKE.csv) has file SHA-256 `da9e1f534e9b1cf24932c96f19d7dd4027873903db81282c2778029405390978`. The [lock](../../results/dec28_l4_f28_l01/LOCK.json) has content SHA-256 `c02b3e4fcabbdf3d56dac04e0f4af281a2b3aa4fe434440188429b3168d054a2` and file SHA-256 `a8eafc735f73a58b1e2a4a88bb566cc7f669b2b0c214cdbf6646326bc7bbb1a7`.

## Errors and Dead Ends

The initial patch reused a C04 W101 DEV generator stream for raw CENTER_FIT and let the true-center endpoint influence operational normalization eligibility. It was rejected before integration. No evaluation rows were generated or read.

## Current State

The source and focused tests are integrated, and the bounded FIT/NORM/DEV qualification is complete. F28-L02 supplies the independent outcome-role comparison.

## Vigilance Points

The FIT128 estimate is nested within the FIT1024 estimate. The known-center arm is a privileged synthetic control. The translated null checks access and floating-point identities. It supplies no operational risk or power estimate.

## Recommendations

For F28-L02, use the audited lock to keep all outcome roles disjoint. Keep positive orientation primary and historical base-any as a separate calibrated endpoint.
