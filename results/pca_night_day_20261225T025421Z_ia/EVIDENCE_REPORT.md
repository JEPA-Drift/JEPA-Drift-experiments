# E0: fixed-start product, mixture of starts and Page maximum of one bounded factor (synthetic K20)

Exploratory, synthetic Gaussian only, seed 2026122541; CAL 1024, HOLD 4096 and ALT 512 bases. Tables and `DESIGN.json`: `e0_evidence_k20/`. Source: `experiments/ia_day_evidence.py`; tests: `tests/test_ia_day_evidence.py` (8 cases).

## Construction
The factor F = 2 / (1 + exp(-2u)) has conditional mean exactly 1 when the row is centrally symmetric about a **known** zero centre and the direction reads earlier rows only. The product from day 65 and the uniform mixture of 16 starts (every 16 days from 65) are test martingales, so Ville's inequality bounds by alpha their probability of ever reaching 1/alpha. The Page maximum over the same starts is not one and has a CAL cutoff only. These results do not compare with the arms of other items, which centre rows on a FIT estimate.

## HOLD crossing risk at nominal 5 %

| Reading | CLEAN | QUARTER_X2 |
|---|---|---|
| product, 1/alpha | 3.1 % | 3.4 % |
| mixture, 1/alpha | 2.2 % | 3.1 % |
| product, CAL cutoff | 3.7 % | 4.2 % |
| mixture, CAL cutoff | 3.2 % | 4.3 % |
| Page, CAL cutoff | 2.6 % | 4.2 % |

## Paired contrasts on ALT, nominal 5 %
Capped loss in days (positive: the first reading is worse) and useful recall, 95 % intervals over bases.

| Contrast | CLEAN loss / recall | QUARTER_X2 loss / recall |
|---|---|---|
| mixture minus product, both 1/alpha (primary) | +1.4 [0.4, 2.5] / +0.022 [0.009, 0.036] | +1.1 [-0.0, 2.2] / +0.030 [0.011, 0.050] |
| mixture minus Page, both CAL | -1.9 [-2.6, -1.2] / +0.021 [0.012, 0.031] | -1.1 [-1.8, -0.4] / +0.018 [0.003, 0.033] |
| product, 1/alpha minus CAL | +1.4 [1.1, 1.7] / -0.007 [-0.012, -0.002] | +0.9 [0.6, 1.2] / -0.012 [-0.018, -0.005] |
| mixture, 1/alpha minus CAL | +2.8 [2.3, 3.2] / -0.013 [-0.021, -0.004] | +2.5 [1.9, 3.1] / -0.046 [-0.059, -0.033] |

Against the product, the mixture trades delay for recall: it raises no alarm before the onset (days 65 to 125; the product raises 12 of 1024), misses fewer paths under the scaled quarter (212 against 316 of 1024) and does not reduce capped loss. All contrasts share a nominal alpha and not an attained risk.

## Limits
One frame, one FIT, one CAL panel and one start schedule; no multiplicity correction. The exact statement needs the true centre: an estimated centre breaks it. No ARL statement. Not run: estimated centre, K97, weak J, heavy tails, other schedules, native data.
