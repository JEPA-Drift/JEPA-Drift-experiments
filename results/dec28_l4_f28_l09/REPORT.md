# F28-L09 kernel reference on frozen views

The [design](DESIGN.json) fixes the W101 location and shared-covariance interventions, raw and known-zero odd views, and independent calibration for the historical base-any and positive-orientation endpoints. Diagonal Page and C08 receive the same mapped observations within each arm. The known-zero center is specific to the synthetic model.

The [FIT table](FIT.csv) and [receipt](FIT.json) bind 32 NORM bases and a separate 128-row kernel FIT. All six C08 states have positive variance estimates at block sizes 4, 8 and 16 on the first attempt. Each uses 48 reference rows and a 15-row warm-up. The fitted bandwidths range from 3.818 to 4.016 in the common arm-specific NORM coordinates. FIT file SHA-256 `bbd1b3f435f7dcb1e9bb78b8fa6789890e1b49c8a804d7bcf724f0ea2d6d3e73`. DEV will repeat these digests and profile the path scoring cost.

## DEV profile and batch lock

The [DEV table](DEV.csv) records the exact FIT repeat, 72 completed score checks, 198 timing rows and nine projections. Null and alternative paths matched over the first 125 ticks in every score check. Batch sizes 4, 8 and 16 gave identical scores in the DEV timing witness. These scores were discarded before calibration.

The production batch is fixed at 16 independent bases. It had the lowest projected total cost, about 884 seconds against 904 and 897 seconds for batches of 4 and 8. The 16-base peak traced allocation was 22.56 MB and observed process peak RSS was about 1.04 GiB. Projected stage times are 253 seconds for CAL, 505 for HOLD and 126 for ALT. The [DEV receipt](DEV.json) file SHA-256 is `d8e08442355fa280a669bbd82d529b0cc95fdb130705ab60fe9b750a3cd770f2`.

## Production calibration

The [CAL seal](CAL.json) fixes 24 composite thresholds across six raw/odd arms, two detectors and two endpoints. Each condition contributes 512 independent bases with paired signs. X2 binds every cutoff. The verifier reproduced the CAL cohort digests, reconstructed the 48 condition-specific thresholds from the complete saved maxima and independently rescored the first two bases per cell. CAL took 275.89 seconds, including 233.35 seconds in C08 after the role opened. The CAL file SHA-256 is `870d625aab493f2099d1aeaeb6088066096415153b2e6feaa1d51278606e9be5`.

## Attained HOLD risk

The [HOLD table](HOLD.csv) contains 48 risk rows and 60 paired contrasts, with 1,024 bases in each of CLEAN and X2. The verification rebuilt all rows from sealed first hits and independently rescored two bases per cell. For the primary base-any endpoint under X2, raw and odd JEPA8 yield 45 and 49 Page alarms, and 49 and 59 C08 alarms, all out of 1,024. The corresponding CLEAN counts are 0 and 42 for Page, and 15 and 25 for C08. These risks accompany each ALT comparison. HOLD took 554.52 seconds, including 485.30 seconds in C08 after the role opened. The [HOLD record](HOLD.json) file SHA-256 is `6304d3493df7f9c9064ad4c2a48e5273c025489a9160d6e03012b806f2462cc9`.

## Independent ALT

The [ALT table](ALT.csv) contains 96 arm rows and 480 paired contrasts. There are 128 independent bases and 256 signed paths per target and condition. The audit rebuilt the whole table from the sealed first hits, verified the registered shared raw prefixes, and independently rescored two bases per cell. The [ALT record](ALT.json) file SHA-256 is `1f8f6da68c8d84c20cfaf78eb9c53001eb80067b7534635c81144ae6acbdcfa9`. ALT took 150.54 seconds, including 119.79 seconds in C08 after the role opened.

| X2 arm, primary base-any calibration | Location useful / 256 | Shared-covariance useful / 256 | HOLD alarms / 1,024 | Location capped loss |
|---|---:|---:|---:|---:|
| Raw JEPA8 Page | 0 | 0 | 45 | 125.00 |
| Odd JEPA8 Page | 178 | 6 | 49 | 65.36 |
| Raw JEPA8 C08 | 70 | 29 | 49 | 100.17 |
| Odd JEPA8 C08 | 14 | 5 | 59 | 120.52 |
| Raw PCA8 Page | 94 | 12 | 58 | 94.36 |
| Raw PCA8 C08 | 2 | 3 | 42 | 124.29 |

Odd extraction changes JEPA location loss by −59.64 ticks under Page and +20.35 under C08. The interaction is +79.99 ticks, with a pointwise paired 95% interval of 69.50 to 90.47. Reconstruction shows the same direction of interaction at its four attained risks. The raw and odd PCA arms have the same X2 outcomes within each detector. C08 improves the raw JEPA location and shared-covariance results relative to Page at the attained risks shown. The odd repair's effect depends on the detector even when each detector reads exactly the same mapped observations per arm. C08 uses 128 independent FIT rows, including 48 reference rows and a 15-row warm-up. These scope and cost differences accompany the empirical operating points.
