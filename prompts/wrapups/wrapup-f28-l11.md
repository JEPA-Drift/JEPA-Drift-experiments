# F28-L11 bounded nuisance dose and skewness map

## Context

This study reuses the frozen W121 fit and positive-orientation Page monitor. The registered comparison keeps raw JEPA8, privileged known-center odd JEPA8 and odd reconstruction8, and affine PCA8. It adds two scale doses and two moment-preserving skew doses in separate cells around CLEAN. The transported composite and condition-aware matched-null diagnostic are reported separately.

## Validated Results

The effective Opus 5.6 delivery has diff SHA-256 `98960d1a3f179b066e7d45fad52355806949591d54a18c81e81b2a158328c7ba`. Pyflakes and all 17 focused tests passed. The separate toy smoke replayed 20 cutoffs, 102 HOLD rows and 288 ALT rows. Design file SHA-256 `d052bd8ef9f30feea211732d97e034b47521e92ea57a04fe51d363e258af4cbd`. The W121 production designs and predecessor seals were checked before generation.

The production CAL replay regenerated all five dose inputs, each based on the same fresh 512 bases, and reproduced all 20 matched-null cutoffs from the saved code arrays. The four transported W121 cutoffs remain pinned. Under X2.5, matched-null thresholds are 109.6971 for raw JEPA8 and 8.2304 for known-center odd JEPA8. The transported values are 48.2735 and 8.6083. CAL file SHA-256 `21cf9afdce8749755f8b6f3d60f01a151b1b63ddf6f09ebee935462f4ae91dff`.

## Errors and Dead Ends

The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

The production CAL seal is verified for both policies. HOLD requires the approved CAL seal and ALT also requires the approved HOLD seal.

## Vigilance Points

A new stress dose can shift the attained risk of transported thresholds. Each skew dose changes the centered private marginal law without changing its variance. Both policies use the same path for a base. The extra encoded reflection provides a diagnostic for oddness.

## Recommendations

Compare attained HOLD risk under both policies on the same fresh bases. Preserve CLEAN and adverse outcomes before opening ALT.
