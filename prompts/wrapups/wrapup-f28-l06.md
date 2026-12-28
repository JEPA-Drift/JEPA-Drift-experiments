# F28-L06 hybrid score attribution

## Context

The diagnostic uses frozen F28-L05 representations to compare recovery of the generator's shared and private scores. The fit and test splits are independent. Generator directions and scores are privileged diagnostic inputs.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and all eight focused tests. The standalone synthetic smoke produced 414 recovery rows with CSV SHA-256 `3587a8c8ba660bed89e68dd346ce24620d1ce4a9172a98c8331a3ccca74bb1c0`. The locked contract SHA-256 is `4bc9296585a7e1864a65a47e554118a2ad03a98f58337ef3870bb80f7e1ea67f`.

## Errors and Dead Ends

The focused tests emitted eight Pandas warnings about the inherited round-trip parser option.

## Current State

The source is qualified for aggregate attribution of the published F28-L05 outcomes and staged W101 synthetic diagnostics. The standalone smoke used its separate development split.

## Vigilance Points

Interpret recovery fractions as generator-side diagnostics. Preserve the width-matched controls and keep the raw test rows, probe coefficients and checkpoints private.

## Recommendations

Verify the production FIT receipt before independent TEST, and keep the attribution tied to the published F28-L05 operating points.
