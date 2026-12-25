# P7: FIT centre before or after the causal RMS, fixed G0 map (synthetic K20)

Exploratory, synthetic only, seed 2026123107. Tables and `DESIGN.json`: `p7_center_effect_k20/`. Source: `experiments/ia_day_center_effect.py`; tests: `tests/test_ia_day_center_effect.py`.

## Design
- Operator `DYNAMIC_G0`: v = (x - m0)/d0, divided by its past 32-day RMS, then the static FIT map G0. `POST_RMS_FIT_CENTER` also subtracts c1, the FIT mean of v / R, before G0. `POPULATION_CENTER` uses the true mean in the numerator and is a privileged offline diagnostic.
- FIT of 512 days (prefix) or 4096 days; one nested FIT draw. One composite cutoff per FIT length, arm and level over `CLEAN` and `QUARTER_X2`. HOLD 1024 bases per stratum, ALT 256 bases with both signs.
- A first candidate used the `G1` map; it was not integrated or run.

## Results at nominal 5 %
Paired `POST_RMS_FIT_CENTER` minus `PRE_RMS_FIT_CENTER`, 95 % intervals over ALT bases:

| FIT | Stratum | Capped loss (days) | Useful recall | HOLD risk, post / pre |
|---|---|---|---|---|
| 512 | CLEAN | +0.15 [-0.24, 0.54] | +0.014 [0.004, 0.024] | 3.6 % / 3.4 % |
| 512 | QUARTER_X2 | -0.17 [-0.51, 0.18] | -0.004 [-0.015, 0.007] | 3.8 % / 3.7 % |
| 4096 | CLEAN | +0.05 [-0.32, 0.41] | -0.004 [-0.009, 0.001] | 4.2 % / 4.3 % |
| 4096 | QUARTER_X2 | +0.06 [-0.12, 0.24] | 0.000 [-0.008, 0.008] | 7.1 % / 7.1 % |

Refitting the centre on RMS-normalized rows does not measurably change the capped loss in any of the four cells. The daily Gaussian error of the two fitted references is similar (512 days: 0.028 before, 0.029 after; 4096 days: 0.0021 and 0.0019 nats at unit divisors).

Privileged diagnostic, `PRE_RMS_FIT_CENTER` minus `POPULATION_CENTER`, capped loss: at 512 days +10.1 [7.8, 12.3] (CLEAN) and +13.3 [10.6, 16.0] (QUARTER_X2); at 4096 days +0.02 [-1.06, 1.11] and +1.14 [-0.04, 2.32]. These arms are not matched in risk: HOLD risk is higher with the population centre (5.2 % against 3.4 %, 6.6 % against 3.7 % at 512 days). The calibrated cutoff at 512 days is 10.11 with the fitted centre and 6.89 with the population centre.

## Limits
One FIT draw, one frame, one CAL panel; intervals are conditional on them and on the cutoffs, with no multiplicity correction. At 4096 days the attained HOLD risk in `QUARTER_X2` is above nominal for every arm. A contrast between FIT lengths moves m0, d0, G0, c1 and the RMS start together. Not run: K97, weak or equal J, G1 map, other nuisances, native data. K97 was not admitted because the primary contrast is null at K20.
