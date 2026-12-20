# STATUS — JEPA task extension (explore/jepa-task-extension-20261220)

owner_token ae4fb3b3-a7da-4a6e-8bb1-1bc5a38ab8b0 (Vibe TUI, pane %6) | started 10:44:20Z
deadline 18:44:20Z | cutoff 18:14:20Z | base commit 6122af0f | state space logs/jepa_task_extension_8h/

## Runs

| id | kind | state |
| --- | --- | --- |
| c0f98ddb… | probe-wake | delivered 10:45:30Z |
| 276f611e… | claude-c10 | rc 143, mission too large |
| 5179192d… | claude-c10b | rc 1, api 429 |
| 202fd2f0… | claude-guardtest | rc 77, temporal guard verified |
| 999ff1d9… | science-c8w20 | rc 0, width-20 C8 reference |
| ec02d490… | claude-c10b | rc 0, applied, 5 tests pass, pilot 12.4 s |
| 59fbfa98… | claude-c11a | rc 0, applied, 5 tests pass |
| fe034b8f… | claude-c11b | rc 0, applied, 4 tests pass, pilot 74 s |
| c48e0777… | claude-c10c | rc 0, applied, 8 tests pass, joint channel and equal-information proxy |
| b3b4ad7e… | claude-c12 | rc 0, applied, 4 tests pass |
| 5a446c03… | science-c12run | rc 0, 480 LOCATION rows and 96 ANY_CHANGE rows |

Published: commit `ac55a78b` on `origin/explore/jepa-task-extension-20261220`.

## C12 — one objective, five arms

GARCH-t, composite cutoff, alpha .05, HEAD .05: `RAW_BANK_LOCATION` 0.578, `HALF_RAW_HALF_FULL` 0.578,
`STUDENT_RANK` 0.500, `STANDALONE_ADAPTIVE` 0.448, `HUBER_SOFT` 0.448. At alpha .125: 0.693, 0.656,
0.594, 0.583, 0.573. The fixed raw bank equals the half-dense arm and the adaptive direction alone is
last, so the published C9 headline compared two objectives rather than two estimators. `HUBER_SOFT`
differs from the transfer arm on every row, so it is a separate arm that loses 0.13 recall — not the
duplicate Claude predicted.

ANY_CHANGE endpoint kept separate: `FLAT_Q95_JOINT_ORIGINAL` at 0.000 (alpha .05) and 0.016 (alpha .125),
never labelled a false alarm under shape change.

## Campaign state

All five missions landed and were verified with targeted tests only. C11 stopped on its own criterion
(no gain), C13 deferred for lack of a qualified torch environment, nothing installed. No timer or worker
of this campaign remains armed.


## C10b — support blindness measured

GARCH-t, composite cutoff, declared mixing .6, width 20:

| bank | channel | inside C8 | outside C8 | random | clean / nuisance |
| --- | --- | --- | --- | --- | --- |
| C8, 9 pairs, coverage .053 | MAX | 0.612 | 0.034 | 0.031 | 0.012 / 0.037 |
| C8 | L2 | 0.440 | 0.057 | 0.055 | 0.045 / 0.047 |
| C8 | JOINT | 0.609 | 0.065 | 0.062 | 0.051 / 0.053 |
| ALL, 171 pairs | MAX | 0.245 | 0.190 | 0.161 | 0.055 / 0.029 |
| ALL | L2 | 0.042 | 0.049 | 0.055 | 0.025 / 0.021 |

Dense break, ALL bank: L2 1.000 against MAX 0.786. A break outside the 5.26 % covered support is
indistinguishable from the null whatever the channel; the ALL bank removes the dependence. Caveat:
the C8 maximum runs over 9 pairs and the ALL maximum over 171, so their composite cutoffs sit at
different levels and risk headroom is not comparable across banks.

Known defects carried to C10c: plain-script launch fails on `jepadrift`; dense Gaussian alternative
written twice, once `NOT_SPD` with `NaN` recall (171 pairs at rho .3 with unit diagonal is impossible).

## C11b — no gain from robustification, line stopped

Student t3, width 50, 256/256/96, namespace 6150, composite cutoff. Recall by target and nuisance:

| estimator | DIFFUSE clean | DIFFUSE rotated | TAIL clean | TAIL rotated | clean risk |
| --- | --- | --- | --- | --- | --- |
| CLASSICAL | 0.542 | 0.401 | 0.891 | 0.578 | 0.082 |
| WINSOR_RADIAL | 0.500 | 0.359 | 0.880 | 0.562 | 0.082 |
| ANGULAR | 0.245 | 0.167 | 0.891 | 0.531 | 0.074 |

WINSOR_RADIAL is within 0.04 of CLASSICAL everywhere: no gain. ANGULAR halves diffuse recall because
it discards magnitude, while it matches CLASSICAL on the tail-axis break, which is direction dominated.
Cost is identical for the three arms (10.55, 11.04, 11.06 ms per trajectory over 1792 paths).

Risk control caveat: composite cutoffs sit at 2.04–2.19 in log scale, i.e. below `-log(.05) = 2.996`,
and the observed HOLD clean risk is 7.4–8.2 % against a nominal 5 %. That is a 1.8–2.4 sigma binomial
excursion with 256 paths, not a proof of miscalibration, but it means the pilot ran at a more
permissive operating point than its nominal alpha and every recall above carries that handicap.

Decision per mandate: the C11 line stops here. No p97 transfer, no extra cohorts, no mean
robustification mission.

## C8 width-20 anchor

`c8_reference/c8_w20_ns540_t3.csv`, 64 rows, effectifs 400/600/128, 9 pairs, namespace 540: same
harness settings as the C10b C8 rows, so a harness difference cannot be mistaken for a support effect.
