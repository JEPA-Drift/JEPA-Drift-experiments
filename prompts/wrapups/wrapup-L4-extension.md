# Wrapup — L4 task extension (explore/jepa-task-extension-20261220)

## Context

Exploratory 8 h window opened 2026-12-20T10:44:20Z on worktree `~/JEPA-task-extension-20261220-l4`,
branch `explore/jepa-task-extension-20261220`, base `6122af0f`. Vibe is the integrator; Claude Code
writes the scientific modules and tests. Three missions landed (C10b, C11a, C11b) and one addendum
(C10c); one mission died on its runtime cap, one on a 429.

## Validated results

C10b, support blindness, GARCH-t, width 20, composite cutoff, declared mixing .6:

| bank | channel | inside C8 | outside C8 | random pair |
| --- | --- | --- | --- | --- |
| C8, 9 pairs, coverage .0526 | MAX | 0.612 | 0.034 | 0.031 |
| C8 | L2 | 0.440 | 0.057 | 0.055 |
| C8 | JOINT | 0.609 | 0.065 | 0.062 |
| ALL, 171 pairs | MAX | 0.245 | 0.190 | 0.161 |
| ALL | L2 | 0.042 | 0.049 | 0.055 |

C10c, equal-information proxy: a diffuse break carrying the Gaussian information of one sparse pair at
rho .6 (rho_k = 0.0515 over 171 pairs) is detected at 5.2 % (MAX) and 11.5 % (L2) at width 20, against
a null of 2.5–5.5 %. The dense recall of 1.000 seen with rho .3 on every pair is a different
information content, not a comparable construction.

C11b, Student t3, width 50, 256/256/96, composite cutoff:

| estimator | DIFFUSE clean | DIFFUSE rotated | TAIL clean | TAIL rotated | clean risk |
| --- | --- | --- | --- | --- | --- |
| CLASSICAL | 0.542 | 0.401 | 0.891 | 0.578 | 0.082 |
| WINSOR_RADIAL | 0.500 | 0.359 | 0.880 | 0.562 | 0.082 |
| ANGULAR | 0.245 | 0.167 | 0.891 | 0.531 | 0.074 |

Cost per trajectory over 1792 paths: 10.55, 11.04, 11.06 ms. No gain from radial winsorisation; the
angular estimate halves diffuse recall and matches the classical one on a direction-dominated break.

Scan cost model, one core, T=375: 0.62 ms per trajectory at 171 pairs, 3.93 ms at 1176, independent of
the window length. The complete width-50 ALL run takes 97.8 s including generation.

Output SHA-256 (selected): `c10c_ALL_garch_w50.csv` 48110534745733c58988d1e2cdfefa5e41b2edfed8cc9e6dbf52575716645dcc;
`c10c_C8_garch_w20.csv` 89c4b46a6f425f8ecbcdd99b1111a8f6dc5f3ad3287460e048d57dd5aa57b9ab;
`c11_shape_banks_t3_w50.csv` 600dd455208264b74ecef9b669c1f4735f6916636f0a710cea04ebcbf716fe15;
`c12_prior_location.csv` 0bb352a53566a91eeeb2ef84f41f97991eeb3fee5923f2206db31e920dff70fc.

## Errors and dead ends

- `claude-c10` (780 s) hit its cap with no result: the first brief asked three statistics, four banks,
  four target cases, a joint channel and six tests. One documented scope reduction followed.
- `claude-c10b` then died on a 429 after 6.7 s: recorded, not bypassed; a single reminder was armed for
  the announced reset. The owner later corrected the reset to 14:20Z, so a hard lock
  (`CLAUDE_NOT_BEFORE`) was added and verified with a probe unit that returned rc 77.
- C10b shipped with two defects, both fixed by C10c: plain-script launch failed on the `jepadrift`
  import, and the dense alternative was written twice, once flagged `NOT_SPD` with `NaN` recall.
- C11b ran at a permissive operating point: composite cutoffs sit at 2.04–2.19 in log against
  `-log(.05) = 2.996`, and the observed HOLD risk is 7.4–8.2 % for a nominal 5 %, a 1.8–2.4 sigma
  excursion at 256 paths.

## Current state

Six new files land with this commit: three experiment modules and their tests. Results live under
`results/jepa_task_extension_20261220/` with `STATUS.md`, `REPORT.md`, `NEXT.csv` and one directory per
pilot. HEAD was `6122af0f` and stays reachable. The old campaign tree was read only; its C9 publication
`c1081555` was read through `git show` and never rerun.

## Vigilance points

- Cross-bank recall comparisons are not free: the C8 maximum runs over 9 pairs, the ALL maximum over
  171, so the composite cutoffs differ and the risk headroom differs.
- `rho_k` equates a Gaussian proxy of the pair KL, not the exact KL under GARCH-t or the bootstrap.
- Risk at 8 % instead of 5 % weakens any 0.04-scale difference between estimators; only the 0.30 gap on
  ANGULAR is outside that noise.

## Recommendations

- Widen CAL to 512 before reading any small contrast between `CLASSICAL` and `WINSOR_RADIAL`.
- Keep L2 for diffuse changes and MAX for sparse ones; the joint channel bought nothing at these sizes.
- Do not raise the dimension to width 50 to strengthen the support-blindness claim: coverage falls
  from 5.3 % to 2.0 %, which shrinks the very contrast the claim rests on.
