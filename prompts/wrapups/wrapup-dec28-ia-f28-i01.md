# F28-I01 | C08 operating-point pilot and READY

## Context

Effective Claude Code `claude-opus-5-6` authored the two-file runner and tests at requested high effort. The accepted patch SHA-256 is `c1c510399a959e801afac3eadacfb529173ddc94da764968f878faaec38ceefa`. The existing C08 score and notice are byte-identical to their source pin. The 84 scoped tests passed and the modified files passed pyflakes.

## Validated Results

C08 and Page recorded 50 and 51 HOLD crossings out of 1,024. C08 and Page detected 20 and 1 LOCATION cases out of 256, and 5 and 45 SHAPE cases out of 256. The 12 outcome rows retain both orientations and pooled denominators. The 18 paired ALT rows retain the observed risk for each arm. HOLD SHA-256 is `377c6e5f96d9bf8cb79738549d7f6967e39051e1277176322152e23e6e32df74`, OUTCOMES SHA-256 is `f6271fcf49b9eceeb07d43a500971ef2291a35fe917442c830d15ff2a1b2794a` and READY SHA-256 is `c10cb06b6b4303b861497e35244446f399f0ad4f4dbd274ffab851a2c00c12cd`. [Scientific report](../../docs/sections/dec28_ia_f28_i01.md)

## Errors and Dead Ends

The default user-daemon PATH lacked Git. Independent byte and commit verification matched using the existing Trading Git binary. The final scoped pilot used that binary and recorded MATCH in its own receipt.

## Current State

The DEV profile and final pilot have durable ACKs. The verified initial L4 interface and aggregate evidence are included in this delivery.

## Vigilance Points

The kernel and moment comparison is conditional on the realized FIT and uses separate empirical epoch cutoffs. The signed arms differ substantially for some targets. Measured HOLD counts have finite-sample uncertainty.

## Recommendations

Retain the target definitions, signs, prealarms and risk points in manuscript comparisons. Use an independent calibration when applying C08 to another representation.
