# Wrap-up: L4 overnight continuation, 2026-12-26 (owner generation 4)

## Context

Bounded exploratory continuation authorized until 2026-12-26 08:00 UTC, admissions closing at 07:40 UTC, from the closure commit `6200d1aeeeae4efa2e0b9c94ddd77279a2eea93d` of the expired continuation. `main` is not touched. The CK1 confirmation rule failed and is not revised. Implementation and tests are written by `claude-opus-5-6`; the orchestrator applies reviewed diffs unchanged.

## Validated Results

- Transport: the quota-recovery correction of the campaign-scoped owner adapter (patch `f58de971`, delivered by `claude-opus-5-6`) passes its fake-executable tests twice (107 s each), and the previous adapter fails the new tests. A recovery after a real quota refusal has not been observed.
- CK2 code: `experiments/masked_night_checkpoint_information.py` and its test. With the I0 and CK1 tests: 27 passed in 425 s on CPU. No scientific CK2 number is reported at this commit.

## Errors and Dead Ends

- The expired continuation closed at 00:23:02 UTC, after its 22:00 UTC deadline: a five-hour quota refusal left no scheduled retry.
- The first CK2 delivery was refused by the same quota and produced no diff.
- The second CK2 snapshot was built with `git archive` and held 9 tracked non-code files (synthetic fixtures, `population.npz`, R scripts). The worker listed their names once and read none of their contents.

## Current State

Branch `explore/jepa-masked-resume-20261226T002337Z-l4`. Next: one GPU job computing CK2 for both cells on the frozen CK1 encoders.

## Vigilance Points

- CK2 is post hoc on the screened world 0 and shares its DIAG rows with I0, so the two tables are dependent.
- The owner adapter lives in the private campaign state and is not versioned; its timers do not survive a reboot.

## Recommendations

- Check that the SELECTED and control rows of CK2 reproduce the published I0 rows before reading the FINAL_EPOCH rows.
