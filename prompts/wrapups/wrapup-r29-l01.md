# R29-L01 frozen tangent control

## Context

R29-L01 qualifies the tangent of each frozen W101 representation at an operational input center fitted on independent historical CENTER_FIT rows. It includes a separately labeled privileged true-center control. The map includes input normalization, the encoder and the frozen token readout. It uses fresh NORM and DEV roles.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment, its tests and the first correction. The initial toy run qualified six view-by-center combinations in 41.5 seconds. The corrected focused suite passed all 49 tests in 60.54 seconds. The experiment source has SHA-256 `ff741a2bca5d15e433c176406773c66599aa90d213712c78d326d6b454894c7f`. The test file has SHA-256 `c81d6166d294d744c8f881ea5bf5d3c005ff998b9094b0c4aeecb558659b9ab3`.

The locked W101 job finished in 30.34 seconds and qualified all 15 view-by-center combinations. All Jacobians have numerical rank 8. At operational FIT1024, the relative RMS gap is 1.1792 for JEPA8, 0.4231 for reconstruction8 and `2.80e-16` for PCA8. The lock, qualification manifest and table have file SHA-256 `5cb76f0cadf6580f1a142a56d790b0fd03084871bb17642e4932a2b67d40843a`, `57e31929251dd4888aab3f188e0239e63e3cc8238ad73edcf9d7ecaeca420574` and `f169bb73d639190ce5330bb14ca61a8c498adf1f80038f5d77ee12469493859b` respectively.

## Errors and Dead Ends

The first focused run passed 48 tests. The provenance test found that the lock hashed the PyTorch decorator implementation instead of the actual column-token reader. The Opus correction unwraps the decorated function before locating its file. The test remained unchanged.

## Current State

The source and provenance test pass on the campaign branch. The W101 diagnostic completed under source commit `adb07660bdc5f86ec22000d0479dcded6d20983b`. The audited aggregates and report are in `results/dec28_l4_r29_l01/`. The private tangent arrays remain on L4. The manuscript evidence matrix includes the qualification.

## Vigilance Points

The W101 qualification concerns map geometry. Retain numerical and effective rank separately and label the true center and diagnostic generator shift as privileged. CAL, HOLD and ALT stayed closed in R29-L01. Financial transfer remains blocked.

## Recommendations

Use the qualified frozen tangents, paired odd views and independently normalized cohorts in R29-L02. Estimate useful detection and loss at the attained risks on fresh roles.
