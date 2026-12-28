# F28-L06 hybrid score attribution

## Context

The diagnostic uses frozen F28-L05 representations to compare recovery of the generator's shared and private scores. The fit and test splits are independent. Generator directions and scores are privileged diagnostic inputs.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and all eight focused tests. The standalone synthetic smoke produced 414 recovery rows with CSV SHA-256 `3587a8c8ba660bed89e68dd346ce24620d1ce4a9172a98c8331a3ccca74bb1c0`. The locked contract SHA-256 is `4bc9296585a7e1864a65a47e554118a2ad03a98f58337ef3870bb80f7e1ea67f`.

The aggregate attribution replay reproduced all 304 rows byte for byte. CSV SHA-256 `6b96978f48a156c8b6759e895d4a56e6a7ae6e6d97c3272cfc24ee07ffaa5037`. All five CAL, HOLD and ALT input file digests matched their pins. The report retains the shared-target loss and private-target gains at the original attained risks.

Production FIT completed in 4.88 seconds. Verification reopened the sealed 16 finite probes, checked their digests and matched the F28-L05 study, NORM and transform lineage. FIT used 4,096 independent raw rows paired across CLEAN and X2. The independent TEST role was closed. FIT file SHA-256 `933da963fa6584c8bd3acb6dadc2660485ce0298c8c707b4170d7086bb854da2`.

Production TEST completed in 4.98 seconds. The audit reconstructed estimates and intervals on all 414 rows, with maximum numerical difference `2.2e-16`. TEST key 7310000 was disjoint from FIT key 7300000. RECOVERY CSV SHA-256 `b51b0c33f97ce88726fa76a3a09f1e08448b1489312f1957e710dc77a9533a29`.

## Errors and Dead Ends

The focused tests emitted eight Pandas warnings about the inherited round-trip parser option.

## Current State

The aggregate detector attribution and W101 production diagnostics are complete. The standalone smoke used its separate development split.

## Vigilance Points

Interpret recovery fractions as generator-side diagnostics. Preserve the width-matched controls and keep the raw test rows, probe coefficients and checkpoints private.

## Recommendations

Use both parts of the result together, preserving the privileged diagnostic access and the original F28-L05 detector operating points.
