# F28-L11 bounded nuisance dose and skewness map

## Context

This study reuses the frozen W121 fit and positive-orientation Page monitor. The registered comparison keeps raw JEPA8, privileged known-center odd JEPA8 and odd reconstruction8, and affine PCA8. It adds two scale doses and two moment-preserving skew doses in separate cells around CLEAN. The transported composite and condition-aware matched-null diagnostic are reported separately.

## Validated Results

The effective Opus 5.6 delivery has diff SHA-256 `98960d1a3f179b066e7d45fad52355806949591d54a18c81e81b2a158328c7ba`. Pyflakes and all 17 focused tests passed. The separate toy smoke replayed 20 cutoffs, 102 HOLD rows and 288 ALT rows. Design file SHA-256 `d052bd8ef9f30feea211732d97e034b47521e92ea57a04fe51d363e258af4cbd`. The W121 production designs and predecessor seals were checked before generation.

The production CAL replay regenerated all five dose inputs, each based on the same fresh 512 bases, and reproduced all 20 matched-null cutoffs from the saved code arrays. The four transported W121 cutoffs remain pinned. Under X2.5, matched-null thresholds are 109.6971 for raw JEPA8 and 8.2304 for known-center odd JEPA8. The transported values are 48.2735 and 8.6083. CAL file SHA-256 `21cf9afdce8749755f8b6f3d60f01a151b1b63ddf6f09ebee935462f4ae91dff`.

The HOLD replay regenerated all five inputs and verified every first hit and all 102 rows. Each condition uses the same 1,024 new bases across both policies, with zero invalid paths. At X2.5, the transported cutoffs yield 1,024, 35, 59 and 116 alarms for raw JEPA8, odd JEPA8, odd reconstruction8 and PCA8 respectively. Matched-null diagnostic counts are 40, 47, 45 and 69. With transported cutoffs, raw and odd JEPA8 count 0 and 38 alarms in CLEAN. The odd reflection witness has zero discrepancies. HOLD JSON SHA-256 `9079b2ab1718a5ec8de5619a508bd469eb01ca43e928075615f4ad33ae2f5ad3` and CSV SHA-256 `0bc5e13633142f2ddcbf331079c50a08b9d9ae47dac409867d7ae1f096c6622b`.

The full ALT replay regenerated the five shared inputs, verified all first hits and reconstructed 40 arm rows and 248 paired contrasts. At X2.5 the raw and known-center odd JEPA8 yield 0 and 54 before-offset hits on 128 bases with transported thresholds and 0 and 61 with matched-null thresholds. Matched-null odd-minus-raw useful loss is −37.12 ticks at X2.5 [−44.04, −30.19] and +12.04 in CLEAN [6.29, 17.79]. Both skew conditions also show an odd loss increase with matched-null calibration. The [report](../../results/dec28_l4_f28_l11/REPORT.md) retains the reconstruction and PCA controls alongside the attained risks. ALT JSON SHA-256 `983a79c40ba7f443759b997548bda33eb4db5f2871c8047fc6e5a97452ace3ba` and CSV SHA-256 `6192416dc251c828fe638ef603fbb2c2c344ab995dc7c2fa9265b190f4c1c052`.

## Errors and Dead Ends

The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

Production CAL, HOLD and ALT are complete for the registered doses and both policies.

## Vigilance Points

A new stress dose can shift the attained risk of transported thresholds. Each skew dose changes the centered private marginal law without changing its variance. Both policies use the same path for a base. The extra encoded reflection provides a diagnostic for oddness.

## Recommendations

Preserve the CLEAN and skew contrasts alongside the X2.5 result. The bounded dose study is complete.
