# F28-L02 input center and operational risk

## Context

F28-L02 reuses the L01 frozen W101 encoders and compares raw and center-estimated odd codes in two independent raw FIT panels, A and B. Each observed sign supplies its own actual reflected encoder input. Distinct endpoint cutoffs preserve the positive orientation as primary and base-any as historical secondary. The skew stress uses its own single-orientation null trajectories and both transported and matched cutoffs with the symmetric transforms fixed.

## Validated Results

The verified effective `claude-opus-5-6` patch has SHA-256 `6066714157324d11812636968e3e94d4a2e1b8f344d42a129572aa6afbec461e`. Pyflakes, 67 focused tests and the synthetic smoke passed, with nine Pandas round-trip warnings in the tests. The synthetic lock has content digest `184e03fd00e02f7a19ab23d999340a1be67ffd55a11423c0e5dd41385398ef68`. The reviewed source binds the published L01 lock exactly and gates HOLD on a published calibration seal. ALT remains closed in this implementation.

The real W101 trial completed in 27.56 seconds. An independent replay matched all 136 DEV rows, the two distinct raw FIT streams and four center digests, exact score-prefix invariance, and all four A-NORM code arrays. The [lock](../../results/dec28_l4_f28_l02/LOCK.json) has content SHA-256 `4999106a49882dd0e6c28e8bb1792dc86a9b3f0f0549840f589b1686ee0be116`. The [DEV table](../../results/dec28_l4_f28_l02/DEV.csv) has file SHA-256 `b5122e6600737fa8b245bc42aa3a86c4456f089e77fe1048774128da13c42a14`. The [A-NORM profile manifest](../../results/dec28_l4_f28_l02/A_NORM.json) has file SHA-256 `aba2badc102c96dc04ce7add41a5d85e301c36cd83d59bcd7d656422d3edd8cc`.

The eight production NORM/CAL manifests, all 32 finite code arrays and seven distinct raw path recipes passed independent audit. A separate score replay matched all 48 transforms and all 288 symmetric and 120 skew cutoff rows using the 25th highest rank among 512 bases and strict crossing. PRIVATE_SCALE_X2 binds 93 of 96 symmetric composite cutoffs. The [seal](../../results/dec28_l4_f28_l02/SEAL.json) has content SHA-256 `e5ebe064db6480522a943cb21542244c976e84d5c75c13f72e26280a5a93699b` and file SHA-256 `020c6d120944263e0c115327faf7039c418caff3cddab55afb8cf39650fc2a44`.

## Errors and Dead Ends

The real cache footprint is projected above current root-filesystem space for the full study. A private RAM-backed scratch directory is reserved for ephemeral arrays. Locks, receipts and audit outputs remain durable.

## Current State

The code and [decision rule](../../results/dec28_l4_f28_l02/DECISION.md) preceded the real W101 qualification and A-NORM profile. The production calibration has been sealed and independently verified. HOLD and ALT stayed closed through the cutoff replay.

## Vigilance Points

The two panels share the skew trajectories and have separate FIT and symmetric outcome roles. Use distinct signs correctly when an estimated center differs from the true center. Risk allowance is defined only for the composite positive-orientation operational comparison. Primary tables retain both panels and both null regimes separately.

## Recommendations

Use the frozen published CAL seal for the six HOLD caches and their outcome summaries. Publish the independent HOLD aggregate before ALT.
