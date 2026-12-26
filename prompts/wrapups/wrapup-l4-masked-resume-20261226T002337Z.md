# Wrap-up: L4 overnight continuation, 2026-12-26 (owner generation 4)

## Context

Bounded exploratory continuation authorized until 2026-12-26 08:00 UTC, admissions closing at 07:40 UTC, from the closure commit `6200d1aeeeae4efa2e0b9c94ddd77279a2eea93d` of the expired continuation. `main` is not touched. The CK1 confirmation rule failed and is not revised. Implementation and tests are written by `claude-opus-5-6`; the orchestrator applies reviewed diffs unchanged.

## Validated Results

- Transport: the quota-recovery correction of the campaign-scoped owner adapter (patch `f58de971`, delivered by `claude-opus-5-6`) passes its fake-executable tests twice (107 s each), and the previous adapter fails the new tests. A recovery after a real quota refusal has not been observed.
- CK2 code: `experiments/masked_night_checkpoint_information.py` and its test (`bfc7af4a`). With the I0 and CK1 tests: 27 passed in 425 s on CPU.
- CK2 results (GPU, both cells): `CK2_LINEAR.csv` `c8a7aaf0b35f0397bb7b8183fa31f1de19177f3f52fc4a7d28ae05e6f543844e`, `CK2_NONLINEAR.csv` `aa9d601f3e8809274a06f2205600ce485a9e673f5b1c54617274400717ecaccc`. Control, selected and no-selection rows equal I0 exactly. Retained share of the local score, linear and nonlinear: JEPA 0.190/0.185 at epoch 4 and 0.546/0.509 at epoch 40; epoch-40 shuffled 0.223/0.205; reconstruction 0.592/0.532; masked ridge 0.593/0.577.
- A3 code: `experiments/masked_night_readout_ablation.py`, its test, and one optional `pairs` argument on the CK2 `report`. With the CK2 tests: 9 passed in 550 s on CPU. The A3 smoke setup alone takes 392 s, over the 3 minutes asked in its brief.
- A3 results (GPU, both cells): `A3_LINEAR.csv` `1db3e3ba…`, `A3_NONLINEAR.csv` `68d1a7b1…`, `A3_HELDOUT_LINEAR.csv` `5e0130c3…`, `A3_HELDOUT_NONLINEAR.csv` `af934ec5…` (full digests in `A3.md`). `MEAN` rows equal CK2 and CK1 textually. With 8 principal components of the column latents every neural encoder, frozen random included, keeps 0.56 to 0.62 of the local score; several CK1 detection comparisons depend on the readout.
- T0 code: `experiments/masked_night_task_transfer.py` and its test. 4 passed in 279 s on CPU, over the 3 minutes asked in its brief.

## Errors and Dead Ends

- The expired continuation closed at 00:23:02 UTC, after its 22:00 UTC deadline: a five-hour quota refusal left no scheduled retry.
- The first CK2 delivery was refused by the same quota and produced no diff.
- The second CK2 snapshot was built with `git archive` and held 9 tracked non-code files (synthetic fixtures, `population.npz`, R scripts). The worker listed their names once and read none of their contents.

## Current State

Branch `explore/jepa-masked-resume-20261226T002337Z-l4`. CK2 is published in `results/masked_night_l4_resume_20261226T002337Z/`. Next: decide which of the A3, S1 and T0 briefs still answers an open question.

## Vigilance Points

- CK2 is post hoc on the screened world 0 and shares its DIAG rows with I0, so the two tables are dependent.
- The owner adapter lives in the private campaign state and is not versioned; its timers do not survive a reboot.

## Recommendations

- Put an interval on any CK2 difference of a few hundredths, by repeating it on independent DIAG draws, before relying on its sign.
