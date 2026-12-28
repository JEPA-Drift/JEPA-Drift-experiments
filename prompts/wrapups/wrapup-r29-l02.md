# R29-L02 frozen odd and tangent screen

## Context

R29-L02 compares raw, odd and tangent codes of three matched frozen neural fits in W101 I0. It uses PCA8 and the width-unmatched PCA4 as affine controls. The detector is the accepted diagonal LR-JS Page kernel with a continuous clock and a 64-tick episodic mean target. The positive orientation is primary.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment and tests. The focused suite passed all 56 tests in 8.58 seconds, including the source acceptance gate, strict calibration, no final-role access from DEV, paired base accounting and episode boundaries. The experiment source has SHA-256 `4a632e8e08d7c90674b10ea5c58711b2aebb71822a2ec268bb0a87de4bf24222`. The test file has SHA-256 `6f9ac80c419739c5f08d5bd95393ba97d9070c5b69ae35ce7d9826a3c30bcf73`.

The final W101 job finished in 119.43 seconds. The independent audit matched 11 composite cuts, 22 HOLD risks, 22 ALT partitions, primary paired contrasts and four saved score paths. Odd and tangent JEPA8 record 103 and 105 useful hits in CLEAN, and 108 and 104 in X2, out of 128. Their HOLD counts are 51 and 44 in CLEAN, and 54 and 42 in X2, out of 1,024. `HOLD.csv` has SHA-256 `d20e52f02e5df6be45e5bdee2a87f8e2a0a4d71b0c69ab9af2db5376b007dbcd` and `ALT.csv` has SHA-256 `dc59d5bf98410340c3c598dd0fcec30bcf249313476e67539e3e713f8e82e7de`.

## Errors and Dead Ends

No source or test repairs were required at this checkpoint.

## Current State

The DEV audit passed and the final run completed under source commit `124bb8e5f8ebe2630d23ac30bf02af98089d81e7`. The audit, aggregate tables and cost results are recorded in `results/dec28_l4_r29_l02/`. The private score samples and tangent arrays remain local to L4. The manuscript evidence matrix includes the primary JEPA comparison.

## Vigilance Points

Each arm uses its own CLEAN NORM and one common threshold for both conditions, obtained from the larger of its two CAL cuts. Report both attained risks beside each paired contrast. Keep useful loss capped at 125 ticks, and report the 64-tick episode-capped loss separately. The fixed screen has no prespecified numerical noninferiority margin. Financial transfer remains blocked.

## Recommendations

Carry the observed risk–loss trade-off into the prespecified operating-point frontier. Schedule no architecture sweep from this screen.
