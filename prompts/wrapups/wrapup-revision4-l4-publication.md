# L4 R4 and R5 results publication

## Context

Release the archived L4 results on worktree branch `explore/l4-jepa-revision4-20261231`, based on historical READY commit `6d72ba8afc7e87a462e249bc44d22e6936f9a7e8`.

## Validated Results

- The R4 supplement carries six table rows and the excluded CUDA canary verification. The R4 release manifest SHA-256 is `fc6cb8d05d3d5103e7aa6e5ecdd2d9ac93864378caa06d1ceeb3acffd7c07b29`.
- The R5 audit covers eight production pairs, 16 fits, 16 calibration readings, 48 comparison rows, and 84 nested contrast rows. The comparison table SHA-256 is `322ab9d76debbabc23bd9ed3973ffa8ed1d15636b7cdd539e655168b8d8f8305`. The R5 release manifest SHA-256 is `103d2cd9fe9fc3efdc91ab886ed2e3de41cb48cd26e791e1802fea42ac4ee107`.
- The released reports, B2 decision, tables, methods, and figures match their archived copies byte for byte. Both release manifests and all three source archive manifests pass `sha256sum -c`.

## Errors and Dead Ends

`make check` stopped at four existing Pyflakes findings in `experiments/jr03_diagnostic.py`, `experiments/masked_night_target_readout.py`, and `experiments/jepa_fast/trials.py`. The release contains only result and provenance files.

## Current State

B2 is `B2_UNAVAILABLE` for all three historical pairs. B4 is `UNQUALIFIED_NO_LIVE_MANDATE`. The publication used the closed R4 and R5 archives without running an experiment.

## Vigilance Points

The release manifests cover the files in their result directories. Each proof inventory records the corresponding source archive manifest digests. The original R4 report records the initial campaign cutoff, followed by the January production results in the R5 report.

## Recommendations

Use the R5 comparison table for production results and the nested table for within-design contrasts. Use the B2 archive decision for historical checkpoint custody.
