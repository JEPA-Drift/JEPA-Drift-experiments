# F28-L11 bounded nuisance dose and skewness map

## Context

This study reuses the frozen W121 fit and positive-orientation Page monitor. The registered comparison keeps raw JEPA8, privileged known-center odd JEPA8 and odd reconstruction8, and affine PCA8. It adds two scale doses and two moment-preserving skew doses in separate cells around CLEAN. The transported composite and condition-aware matched-null diagnostic are reported separately.

## Validated Results

The effective Opus 5.6 delivery has diff SHA-256 `98960d1a3f179b066e7d45fad52355806949591d54a18c81e81b2a158328c7ba`. Pyflakes and all 17 focused tests passed. The separate toy smoke replayed 20 cutoffs, 102 HOLD rows and 288 ALT rows. Design file SHA-256 `d052bd8ef9f30feea211732d97e034b47521e92ea57a04fe51d363e258af4cbd`. The W121 production designs and predecessor seals were checked before generation.

## Errors and Dead Ends

The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

The registered protocol is ready for production CAL. HOLD requires an approved CAL seal and ALT also requires the approved HOLD seal.

## Vigilance Points

A new stress dose can shift the attained risk of transported thresholds. Each skew dose changes the centered private marginal law without changing its variance. Both policies use the same path for a base. The extra encoded reflection provides a diagnostic for oddness.

## Recommendations

Audit matched-null calibration on its independent cohort before opening HOLD. Carry CLEAN and adverse outcomes across both policies.
