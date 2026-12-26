# IA I03 predictable coefficient and quadratic penalty

## Context

The focused K20 GARCH-t7 pilot uses seed `2026122603`, the strong RAW_FIXED shift, CAL256, HOLD512 and ALT128 paired bases in CLEAN and QUARTER_X2. The working increment is the predictable coefficient times the transformed row, minus one half of its quadratic form under the chosen penalty matrix. The two-by-two factorial crosses the identity and R1 coefficients with identity and R1 penalties. The staged arm preconditions the identity-capped direction by the full metric while retaining the identity shrink and cap. Each arm uses a strict cutoff formed by the within-family maximum of the two null CAL cutoffs.

## Validated Results

HOLD false alarms at nominal 5%, out of 512 bases per cell.

| Arm | CLEAN | QUARTER_X2 |
| --- | ---: | ---: |
| Identity coefficient, identity penalty | 17 | 20 |
| Identity coefficient, full penalty | 9 | 18 |
| R1 coefficient, identity penalty | 11 | 17 |
| R1 coefficient, full penalty | 17 | 25 |
| Staged coefficient, full penalty | 22 | 30 |

Across all 30 HOLD cells, 11 attained risks exceeded nominal. The 15 CAL cutoffs matched the declared ranks and within-family maxima. All 10 causal prefix differences were zero. The maximum absolute identity gap was `1.78e-15` across the eight corner and linear-term checks. The 30 ALT cells retained all 256 signed first-hit classifications, with 128 bases per paired contrast.

At nominal 5%, replacing the identity coefficient with the R1 coefficient while holding the identity penalty fixed reduced capped loss by 7.58 days on CLEAN (pointwise 95% interval [4.24, 10.92]) and 5.91 days on QUARTER_X2 ([2.18, 9.64]). Useful recall rose by 13.28 and 13.67 percentage points. The observed HOLD false alarm counts fell from 17 to 11 and from 20 to 17, respectively.

At a fixed R1 coefficient, replacing the identity penalty with the full penalty reduced capped loss by 5.83 days in CLEAN and 4.82 days in QUARTER_X2 while increasing HOLD false alarms from 11 to 17 and from 17 to 25. At the identity coefficient, the corresponding capped-loss intervals include zero in both strata. Staged minus full reduced useful recall in CLEAN by 2.73 percentage points (pointwise 95% interval [0.23, 5.24] for the loss), with 22 versus 17 HOLD false alarms. The remaining staged contrasts at nominal 5% were unresolved.

These are paired contrasts at common nominal levels on one fitted synthetic world. Each arm uses its own cutoff. The interaction describes how the penalty contrast changes with the coefficient and includes these calibration differences. The working scores have an empirical fixed-epoch calibration.

## Errors and Dead Ends

The first Opus attempt was refused under the five-hour quota. The targeted wake after the observed reset recovered one complete delivery as effective `claude-opus-5-6`. Codex applied the diff unchanged and ran 20 targeted attribution and historical R1 tests. The pilot completed with exit 0.

## Current State

The source and test are `experiments/dec26_ia_i03.py` and `tests/test_dec26_ia_i03.py`. The Opus diff SHA-256 is `f82ee512a6668da6c3ea3ed4cf295d6f59d960dac0afd12e64891e0f78bb3326`. The published aggregate directory is `results/dec26_ia/i03_attribution_k20/`.

| Artifact | SHA-256 |
| --- | --- |
| DESIGN.json | `0e733519f53478c3a02e5697da0a396be4c31202e757730dbc74955d8f7a8b38` |
| PROFILE.csv | `a68da6d13553c32cec5a7db037427a9567ba0870559df51f593a3ba84219475f` |
| CAUSALITY.csv | `5aa147800dfb9afd309a0533a0b65710a27f8502c008cbb54f1f019c794f9afb` |
| IDENTITIES.csv | `9bf358936be82d2031f3b57eb0629c95e0b966071c7476222bc2648d798b6b5c` |
| CALIBRATION.csv | `fd0130138af8e8c19960ee7fa5892cd1edb89f4fc86d9413ff9d53c431d25f79` |
| HOLD.csv | `cea863a915ad37af04a33bfdd79b56105c214dea786ce3cd7b98f2fbbbe6e76c` |
| OUTCOMES.csv | `f9297b0a0650f9ec16c9cbcd96358be592afb2efb6cc2c58005ea1b8e69c0e81` |
| PAIRED.csv | `cd62746487d9f2534a16aa52052e5203617df070c9a36156de171dc1d4d9c9c6` |
| COST.csv | `034f8f7a7f82b862b48c1f3419efed53b27accfe63a385adcbd3b10a0c01ac56` |

## Vigilance Points

This calculation isolates the algebraic coefficient and penalty terms in the score. It does not impose equal attained risk or identify a causal effect outside the fixed simulation and calibration design. The staged comparison alters both the coefficient magnitude and its associated penalty on the same ray. It combines shrinkage and capping.

## Recommendations

Use the selected K97 GARCH-t7 extension to check whether the practical three-arm pattern persists at larger width. Review the predeclared covariance self-attenuation question separately before adding further broad grids.
