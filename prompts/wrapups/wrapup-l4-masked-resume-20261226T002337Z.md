# Wrap-up: L4 overnight continuation, 2026-12-26 (owner generation 4)

## Context

Bounded exploratory continuation authorized until 2026-12-26 08:00 UTC, admissions closing at 07:40 UTC, from the closure commit `6200d1aeeeae4efa2e0b9c94ddd77279a2eea93d` of the expired continuation. `main` is not touched. The CK1 confirmation rule failed and is not revised. Implementation and tests are written by `claude-opus-5-6`; the orchestrator applies reviewed diffs unchanged.

## Validated Results

- Transport: the quota-recovery correction of the campaign-scoped owner adapter (patch `f58de971`, delivered by `claude-opus-5-6`) passes its fake-executable tests twice (107 s each), and the previous adapter fails the new tests. A recovery after a real quota refusal has not been observed.
- CK2 code: `experiments/masked_night_checkpoint_information.py` and its test (`bfc7af4a`). With the I0 and CK1 tests: 27 passed in 425 s on CPU.
- CK2 results (GPU, both cells): `CK2_LINEAR.csv` `c8a7aaf0b35f0397bb7b8183fa31f1de19177f3f52fc4a7d28ae05e6f543844e`, `CK2_NONLINEAR.csv` `aa9d601f3e8809274a06f2205600ce485a9e673f5b1c54617274400717ecaccc`. Control, selected and no-selection rows equal I0 exactly. Retained share of the local score, linear and nonlinear: JEPA 0.190/0.185 at epoch 4 and 0.546/0.509 at epoch 40; epoch-40 shuffled 0.223/0.205; reconstruction 0.592/0.532; masked ridge 0.593/0.577.
- A3 code: `experiments/masked_night_readout_ablation.py`, its test, and one optional `pairs` argument on the CK2 `report`. With the CK2 tests: 9 passed in 550 s on CPU. The A3 smoke setup alone takes 392 s, over the 3 minutes asked in its brief.
- A3 results (GPU, both cells): `A3_LINEAR.csv` `1db3e3ba…`, `A3_NONLINEAR.csv` `68d1a7b1…`, `A3_HELDOUT_LINEAR.csv` `5e0130c3…`, `A3_HELDOUT_NONLINEAR.csv` `af934ec5…` (full digests in `A3.md`). `MEAN` rows equal CK2 and CK1 textually. With 8 principal components of the column latents every neural encoder, frozen random included, keeps 0.56 to 0.62 of the local score; several CK1 detection comparisons depend on the readout.
- T0 code: `experiments/masked_night_task_transfer.py` and its test (`19d9905c`). 4 passed in 279 s on CPU, over the 3 minutes asked in its brief.
- T0 results (GPU, both cells): `T0_LINEAR.csv` `849e412b364fdeed501dca252e5ed6db917f9606d5ada1046bc55c5a5464d279`, `T0_NONLINEAR.csv` `4335e5b37d423ab602b5cc5b527c5293358daf83c90aee76df708c873fe6c790`, every status `COMPLETE`. Six held-out smooth tasks, heads at 512 to 8192 labels. With the nonlinear head and the `TOKEN_PCA` readout, the lowest losses of the neural codes come from the untrained and epoch-4 encoders; epoch-40 JEPA is 12 to 19 thousandths of excess log loss above the untrained encoder. With `MEAN`, or with a logistic head, epoch-40 JEPA is below it.
- S1 code (missing-feature half): `experiments/masked_night_missing_stress.py` and its test (`bc832dce`). 4 passed in 560 s on CPU, of which 555 s of setup, over the 3 minutes asked in its brief.
- S1 results (GPU, both cells): `S1_LINEAR.csv` `10abf1143c82cbd6cc68be4839afec4276c24646e467d4910f1a113cef97c547`, `S1_NONLINEAR.csv` `20e05b8d8cf6ce891bd3282c827893629302c3f0db279b2385b2a70f2e2e4bfb`. Complete-data rows equal the A3 and CK1 held-out rows textually. With 16 fixed columns absent, the covariance advantage of reconstruction under `TOKEN_PCA` largely disappears; no evidence that training on column masks makes an encoder tolerate their absence better.
- Predictor-view code (the unmeasured half of the A3 brief): `experiments/masked_night_predictor_view.py` and its test. 5 passed in 274 s on CPU, over the 3 minutes asked in its brief. Views: predictor output of every column, and that output minus the training target, each reduced to 8 principal components fitted on PRETRAIN.
- Predictor-view results (GPU, both cells): `A3B_LINEAR.csv` `27c281c4…`, `A3B_NONLINEAR.csv` `f235f04a…`, `A3B_HELDOUT_LINEAR.csv` `49d3afb4…`, `A3B_HELDOUT_NONLINEAR.csv` `9b3d1b55…` (full digests in `A3B.md`). `MEAN` and `TOKEN_PCA` rows equal A3 textually. Predictor outputs of epoch-40 JEPA are faster than the masked ridge forecast under all four drifts in both cells at the three alpha levels; the epoch-4 predictor detects neither clean drift; residual views detect little.

## Errors and Dead Ends

- The expired continuation closed at 00:23:02 UTC, after its 22:00 UTC deadline: a five-hour quota refusal left no scheduled retry.
- The first CK2 delivery was refused by the same quota and produced no diff.
- The second CK2 snapshot was built with `git archive` and held 9 tracked non-code files (synthetic fixtures, `population.npz`, R scripts). The worker listed their names once and read none of their contents.
- The S1 delivery held two diffs: the first announced 144 lines for a 148-line test file. The second, designated by the worker as complete and differing in that header only, was applied unchanged.
- `bc832dce` was committed without refreshing this file.
- S1 was first deferred because it does not settle the readout question. That criterion was narrower than the one of the authorization, distinct open questions, and it was admitted afterwards.

## Current State

Branch `explore/jepa-masked-resume-20261226T002337Z-l4`. CK2, A3, T0, S1 and the predictor views are published in `results/masked_night_l4_resume_20261226T002337Z/`. The continuation is closed with no further mission. Not run: the AR(1) stress of S1, the REG contrast of A3, conditional-drift delay and private endpoint at epoch 40, F0.

## Vigilance Points

- CK2, A3, T0, S1 and the predictor views are post hoc on the screened world 0. CK2 shares its DIAG rows with I0, so the two tables are dependent.
- The A3, T0, S1 and predictor-view tests take several minutes each; merged as they are, they would take `make check` over its 5-minute budget.
- Quota recovery of the owner adapter is tested on fake executables only; no real refusal occurred in this continuation.
- `auto_wake_codex.sh` (PID 218653) is still suspended by SIGSTOP since the first takeover.
- The owner adapter lives in the private campaign state and is not versioned; its timers do not survive a reboot.

## Recommendations

- Put an interval on any CK2 difference of a few hundredths, by repeating it on independent DIAG draws, before relying on its sign.
- Fix the readout, the head and the checkpoint rule before drawing an unused world; on world 0 the order of epoch-40 JEPA and the untrained encoder changes with the first two.
- The candidate for such a test is the predictor view of epoch-40 JEPA against the masked ridge forecast, with the rule written in `REPORT.md`. It is the researcher's decision.
