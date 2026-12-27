# F28-L03 short-episode detector controls

## Context

F28-L03 extends B15 with frozen raw and odd W101 encodings and paired fresh cohorts. It fixes a common first score tick of 65, the complete 375-tick null horizon, and independent cutoffs for the positive orientation and the historical base-any endpoint. The implementation uses diagonal Page across seven arms and adds adjacent windows for raw and odd JEPA8. PCA4 and PCA8 are dimension-unmatched references.

## Validated Results

The verified effective `claude-opus-5-6` patch has SHA-256 `c4ca2329a809e18758dd55eaf89ecf9c81b20c8367b56b5744e160ef222093d7`. Pyflakes and 87 focused tests passed. The test run reported 99 Pandas round-trip warnings. The tests cover the cohort roles, first-hit partitions at the episode boundaries, causal score prefixes, strict endpoint-specific calibration, and the DEV witness table. The current CLI keeps production CAL, HOLD and ALT closed.

The real W101 DEV job completed in 17.07 seconds. The independent replay matched all 18 cutoffs, 36 DEV null risk cells, and exact score prefixes across all 14 episode and null-twin cells. It independently reconstructed strict first hits and all 216 arm rows and 672 paired contrast point estimates. The [contract](../../results/dec28_l4_f28_l03/CONTRACT.json) has content SHA-256 `4cb346154165271dcfa1adaf6417f3aeec60f3387a0a775ad4a7893f400c4bf4`. The [DEV table](../../results/dec28_l4_f28_l03/DEV.csv) has file SHA-256 `73c65e4834be304cebb19e23bb915f080f32bbe3c4110010e0c64c8ef116b2d7`.

The production outcome runner and tests were delivered by verified effective `claude-opus-5-6` after targeted quota recovery. Patch SHA-256 `30998ede5ee6f930a4a8293acf76faf72258eba7af21e6b0e4ed59c6581f7327`. Pyflakes and 55 focused tests passed, with 29 Pandas round-trip warnings. The toy end-to-end checks verified the staged publication gates, strict first hits, invalid-path withholding and local replay.

Production CAL completed on the L4 in 48.54 seconds. Independent replay reproduced all 18 composite and 36 constituent cutoffs at strict rank 25 / 513, both raw cohort identities, all eight CAL code hashes and all seven locked NORM transforms. The [calibration seal](../../results/dec28_l4_f28_l03_outcomes/CAL.json) has file SHA-256 `6d720ec18f50bb121144472a5618c1c599cc53c3be9da84abfa865df85d88a5c`.

Production HOLD completed in 91.87 seconds. Independent replay matched 73,728 signed first-hit entries and 36 risk rows, with zero invalid bases. At the primary positive orientation the odd versus raw JEPA8 Page cells have 57 versus 0 CLEAN alarms and 67 versus 52 X2 alarms per 1,024 bases. The [HOLD receipt](../../results/dec28_l4_f28_l03_outcomes/HOLD.json) has file SHA-256 `7a212b0839930065d4354e99839ec490f12549c7ac984bc734c9eca99a91aaa3`; the [aggregate](../../results/dec28_l4_f28_l03_outcomes/HOLD.csv) has SHA-256 `c8a5b87bd30a569a39343b667972fe31bebf93e9feb747a8f9674a3187f11b3b`.

Production ALT finished in 79.86 seconds. Independent replay matched the 14 raw and encoded identities and every checked causal prefix, 55,296 signed first-hit entries, all 216 arm rows and 672 paired contrasts, their intervals and the HOLD links. In X2 and the primary positive orientation, odd versus raw Page JEPA8 yields 34 versus 0 and 102 versus 0 useful hits per 128 bases at onset 126 and durations 32 and 64. At onset 189, it yields 37 versus 0 and 93 versus 0. HOLD counts are 67 versus 52 per 1,024. The [ALT receipt](../../results/dec28_l4_f28_l03_outcomes/ALT.json) has file SHA-256 `c0b0991d2bdd6e6312a775cb4283bac9d25804a8ec360d6ee5ef82c193e1e35a`; the [aggregate](../../results/dec28_l4_f28_l03_outcomes/ALT.csv) has SHA-256 `8e6ddd830eec6be88df4eb01439622ad04a87f98213286d9bd73454c73ffd5a1`.

## Errors and Dead Ends

The historical B15 capped-delay definition allows an after-offset hit to receive a loss below the cap. F28-L03 retains that historical field and separately reports useful loss with the full cap for every prealarm, late alarm or missed valid path. The before-offset endpoint and useful loss are the primary operational readings here.

The first production source admission received a provider HTTP 429 before a patch was produced. The exact brief and snapshot were reused after the provider reset. The retry returned one complete additive patch.

## Current State

The frozen onsets are 126 and 189, with primary durations of 32 and 64 ticks and a 125-tick diagnostic at both onsets. The PRIVATE_SCALE_X2 nuisance starts at tick 126, so a nuisance alarm before the later target onset is a prealarm. Production CAL, HOLD and ALT passed independent replay. The full F28-L03 comparison is complete.

## Vigilance Points

Only positive orientation is primary. The historical base-any threshold ranks each base across its two signs and uses paired sign summaries for historical outcome comparisons. Production must preserve all failures and avoid interpreting invalid paths as operational capped-loss observations. DEV counts serve code qualification and do not estimate operational risk or power.

## Recommendations

Carry the observed risk trade-off, dimension-unmatched PCA4 reference and adverse adjacent-window 64-tick result into the manuscript. Keep the known-zero reflection scope separate from the F28-L02 estimated input-center results.
