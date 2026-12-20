# Wrapup — L4 task extension (explore/jepa-task-extension-20261220)

## Context

Exploratory window opened 2026-12-20T10:44:20Z on worktree `~/JEPA-task-extension-20261220-l4`, branch
`explore/jepa-task-extension-20261220`, base `6122af0f`. Vibe is the integrator; Claude Code wrote the
scientific modules and tests. Five missions landed (C10b, C10c, C11a, C11b, C12); one died on its
runtime cap, one on a 429.

## Validated results

C10b, support blindness, GARCH-t, width 20, composite cutoff, declared mixing .6:

| bank | channel | inside C8 | outside C8 | random pair |
| --- | --- | --- | --- | --- |
| C8, 9 pairs, coverage .0526 | MAX | 0.612 | 0.034 | 0.031 |
| C8 | L2 | 0.440 | 0.057 | 0.055 |
| ALL, 171 pairs | MAX | 0.245 | 0.190 | 0.161 |

C10c, equal-information proxy: a diffuse break carrying the Gaussian information of one sparse pair at
rho .6 (rho_k = 0.0515 over 171 pairs) is detected at 5.2 % (MAX) and 11.5 % (L2) against a null of
2.5–5.5 %. The dense recall of 1.000 from the earlier construction carried a different information
content and is not a comparable reading. Width-50 ALL run: 97.8 s, 494 KB.

C11b, Student t3, width 50, 256/256/96:

| estimator | DIFFUSE clean | DIFFUSE rotated | TAIL clean | TAIL rotated | clean risk |
| --- | --- | --- | --- | --- | --- |
| CLASSICAL | 0.542 | 0.401 | 0.891 | 0.578 | 0.082 |
| WINSOR_RADIAL | 0.500 | 0.359 | 0.880 | 0.562 | 0.082 |
| ANGULAR | 0.245 | 0.167 | 0.891 | 0.531 | 0.074 |

C12, five arms under one common LOCATION statistic, GARCH-t, alpha .05, HEAD .05, composite cutoff:

| arm | recall | clean risk |
| --- | --- | --- |
| RAW_BANK_LOCATION | 0.578 | 0.043 |
| HALF_RAW_HALF_FULL | 0.578 | 0.035 |
| STUDENT_RANK | 0.500 | 0.051 |
| STANDALONE_ADAPTIVE | 0.448 | 0.043 |
| HUBER_SOFT | 0.448 | 0.039 |

At alpha .125 the order holds: raw bank 0.693, half/half 0.656, rank 0.594, adaptive 0.583, Huber 0.573.
The published C9 headline of 44.8 % against 2.1 % compared a LOCATION arm with an ANY_CHANGE control, so
it measured two different objectives. Under one objective the fixed raw bank equals the half-dense arm
and the adaptive direction alone is the worst of the five. `HUBER_SOFT` is not a duplicate of the
transfer arm: it differs on every row and loses 0.13 recall.

Output SHA-256 (selected): `c12_location/c12_location_metrics.csv`
9a2cdb6a458656d5f7dc58b58a79b11507b912123391012ca39a07fa4fe64a97; `c12_location/c12_any_change_metrics.csv`
2fe576b4de5316b95cc6c516e67489ace77125e3a1367dae4e9211e3b38c9b17; `c10c_ALL_garch_w50.csv`
48110534745733c58988d1e2cdfefa5e41b2edfed8cc9e6dbf52575716645dcc; `c11_shape_banks_t3_w50.csv`
600dd455208264b74ecef9b669c1f4735f6916636f0a710cea04ebcbf716fe15.

## Errors and dead ends

- `claude-c10` (780 s) hit its cap with no output: the brief asked three statistics, four banks, four
  target cases, a joint channel and six tests. One documented scope reduction followed.
- `claude-c10b` then died on a 429 after 6.7 s: recorded, not bypassed, one reminder armed. The owner
  later corrected the reset to 14:20Z, so a hard `CLAUDE_NOT_BEFORE` lock was added and verified with a
  probe unit returning rc 77.
- C10b shipped two defects, both fixed by C10c: plain-script launch failed on the `jepadrift` import,
  and the dense alternative was written twice, once `NOT_SPD` with `NaN` recall.
- The C12 reply arrived without fenced block and with prose appended; extraction by diff grammar was
  added. Claude's own claim that `HUBER_SOFT` would duplicate the transfer arm is refuted by the run.
- C11b and C12 both run slightly above nominal risk: 7.4–8.2 % and up to 7.4 % against a nominal 5 %,
  a binomial excursion at 256 paths that weakens any small contrast.

## Current state

Seven new files: four experiment modules with their tests. Results under
`results/jepa_task_extension_20261220/` with `STATUS.md`, `REPORT.md`, `NEXT.csv` and one directory per
pilot. Two commits on the exploratory branch. The old campaign tree was read only; its C9 publication
`c1081555` was read through `git show`, never rerun.

## Vigilance points

- Cross-bank recall is not comparable for free: the C8 maximum runs over 9 pairs, the ALL maximum over
  171, so composite cutoffs and risk headroom differ.
- `rho_k` equates a Gaussian proxy of the pair KL, not the exact KL under GARCH-t or the bootstrap.
- The C12 half-dense arm was rebuilt locally, so it is not the published `TRANSFER_FULL_SHRINKAGE`.

## Recommendations

- Widen CAL to 512 before reading any contrast below 0.10 in recall.
- Keep L2 for diffuse changes and MAX for sparse ones; the joint channel bought nothing at these sizes.
- Do not raise width to strengthen the support claim: coverage falls from 5.3 % to 2.0 % and shrinks the
  very contrast the claim rests on.
- The next useful question is not another arm but a calibration study: the composite rule needs enough
  CAL paths that its own granularity stops dominating the risk.
