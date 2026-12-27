# B11 type-blind joint bank wrap-up

## Context

B11 joins the accepted location and second-moment scores on the four frozen W101 views. The members are fixed before CAL. The type-blind rule uses a scaled maximum and one joint cutoff per view. The separately calibrated original members are privileged matched-type references.

## Validated Results

The effective Opus 5.6 delivery SHA-256 is `4d3083bc3e4873f3c7af2e53f84c2b67245d73a2ccc891f46a49e9c6391c6d94`. Both counts match the delivered 301 source and 271 test lines. Pyflakes and 113 focused tests passed with 14 pre-existing Pandas round-trip warnings in the B05 suite.

The real four-base W101 DEV freeze finished in 2.94 seconds. A separate computation reproduced all eight scales, the two established member scores and the joint maximum on all views. The 12 DEV checks passed. The [locked scale artifact](../../results/dec27_l4_b11/SCALES.json) has content digest `88581ca017858a3d73133782aa45169a52760143d8d1360e003443eeec3f12f3` and file SHA-256 `2dd76b71613bb4eaf642901c8848fc3485f82b77e2fdc2c20d7cec682168f5db`.

The Opus 5.6 outcome-runner patch SHA-256 is `7cd24be02737c4a09d4deec1e0da4d47c3374b1def42c51f4d9404073ff3b2f7`. The two corrective patches have SHA-256 `80b14ecd2b7cb3c191fb047e12b222c3497ec81d261e0798f653d7a7c4402d35` and `68bb2844d6bca1281bb5945ffc0ada2912e29f662ceeaa8b142fc79719644d96`. The corrected runner preserves lexical provenance and the previous exact stage guards. The second correction removes one unused test import. Pyflakes and all 105 focused tests passed with 185 Pandas round-trip deprecation warnings.

Production CAL finished in 20.81 seconds. An independent replay computed the two accepted member scores, joint maximum and eight sorted rank-25 statistics and reproduced all four composite cutoffs exactly. PRIVATE_SCALE_X2 binds for every view. The [CAL seal](../../results/dec27_l4_b11/SEAL.json) has content digest `c4213b5a7d85c9766e05191a5335ec4264e701b58bf852f02895f1a3f7280594` and file SHA-256 `94541a79b5891b0ee3df54fa2ef5473df2714dc7223832fb661a87fe7e5213cc`.

The [56 HOLD rows](../../results/dec27_l4_b11/HOLD.csv) match independent counts, paired contrasts and 49,152 private first hits. All paths were valid. Each original member repeats its published reference risks. The file SHA-256 is `f400c2a930550550f7496bdd09fda3af303e805f1c3b1e1d9cd61d2d7ba8a0a8`. At the four fixed joint cutoffs, CLEAN has zero base-any alarms, and PRIVATE_SCALE_X2 counts are 37, 44, 40 and 33 per 1,024 bases in JEPA, reconstruction, shuffled JEPA and PCA order.

The [80 ALT rows](../../results/dec27_l4_b11/ALT.csv) matched independent counts, all 48 paired intervals, all attained risks and 8,192 private first hits. The strict replay reproduced every hit in all 32 cells. All 16 matched references repeat the published B03 or B05 results. File SHA-256 `aff248c13795e0246f4104b711649e5ad56cef761308d53ac7c324582f95aeb9`. Under PRIVATE_SCALE_X2 the joint test matched the MEAN references for the three learned views and the COVARIANCE reference for PCA8. The reconstruction8 COVARIANCE and PCA8 MEAN loss penalties were +24.20 and +47.04 ticks on observed risks of 44 versus 48 and 33 versus 41 HOLD alarms per 1,024, respectively. All CLEAN, nuisance and negative comparisons remain in the table.

## Errors and Dead Ends

The revision-2 B11 attempt was refused with a five-hour HTTP 429 before source delivery. Revision 3 admitted the exact preserved brief and snapshot after the stated reset, and effective Opus 5.6 returned the patch.

The first outcome candidate inferred a digit-only Git object ID as a number when reading CSV. The original fixture blocked the downstream checks until the provenance-only correction. The regression keeps leading zeros and rejects a different identity.

## Current State

B11 is complete through verified paired ALT. The source-linked aggregates and report are ready for the bridge handover.

## Vigilance Points

Both members share tick 65 but keep their own accepted window bank. A missing or nonfinite member invalidates the future joint path. The earlier finite scores and any first alarm remain observable. The scales depend on four DEV bases and do not estimate false-alarm risk. Comparative claims are conditional on the fixed sampled risks.
