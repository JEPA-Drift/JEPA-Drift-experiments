# L4 masked-feature continuation checkpoint

## Context

Continuation of campaign `l4-masked-night-20261225T023500Z` under a new researcher authorization of 25 December 2026, on branch `explore/jepa-masked-resume-20261225T181147Z-l4` from `c9fcc279711c5d5f3cea584cc7f68fc2fad4a134`. Admission ends at 21:40 UTC and the hard stop is 22:00 UTC. The original campaign clock is not extended. Orchestration is Claude Code `claude-sonnet-5-6`; all source is authored by `claude-opus-5-6`.

## Validated Results

- The A1 mask-geometry delivery, admitted in the previous campaign at 10:18:08 UTC and recovered after its deadline, is integrated unchanged as `experiments/masked_night_mask_ablation.py` and `tests/test_masked_night_mask_ablation.py`. Patch SHA-256 `a4cca68f641701205f5b1aaa4a8d8886dff88cbf9d63b03aa2b6d1f78085acb5`. Its eight focused tests passed on CPU and Pyflakes passed.
- No numerical A1 result exists yet.
- The common-dimension readout of published R0 and I0 aggregates is in `results/masked_night_l4_resume_20261225T181147Z/COMMON_DIMENSION.md`; its 112 quoted values match the source tables. Under private scale the shuffled control matches or exceeds EMA-JEPA (JEPA minus shuffled capped loss +4.95 and +5.25 ticks), a negative result for attributing the advantage over reconstruction to predictive structure.
- The A1 runner from effective `claude-opus-5-6` (patch SHA-256 `39553d14d1632f261a4be5a221e5a608b640399dd3453f8e14e6ce2336543573`) is applied unchanged: shuffled arm, command line, private checkpoints and a held-out R0 screen of both mask modes. The only change to an existing module is an optional `pairs` argument of the R0 contrast builder, default behaviour unchanged. 349 masked-night tests and Pyflakes passed; a CUDA smoke on the smoke world completed all arms.

## Errors and Dead Ends

The recovered delivery had no command-line runner or export and omitted the shuffled arm; the second delivery adds them. A held-out failure would leave checkpoints without the top-level manifest, so a rerun needs new paths.

## Current State

The Claude owner transport was qualified at 18:40:26 UTC by an adapter-delivered turn and durable ACK. The A1 runner is integrated. The two primary cells are submitted as one GPU job.

## Vigilance Points

The mask comparison selects each neural fit on PRE_DEV masks of its own mode, so selected reconstruction errors do not compare modes. World 0 is the screened source world and is exploratory. The ridge control keeps an 8-target, 56-context split, unlike the neural 20/44 split.

## Recommendations

Read the mask comparison against the shuffled control and attained HOLD risk at all three levels. Check that the whole-group arms reproduce the E0 state digests. No mask selection from HOLD or ALT.
