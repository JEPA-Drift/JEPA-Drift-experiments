# C0: crossed FIT and CAL calibration variation (synthetic K20)

Exploratory, synthetic only (IID Gaussian, M2 factor spectrum, seed 2026123110). Tables and `DESIGN.json`: `c0_calibration_variation_k20/`. Source: `experiments/ia_day_calibration_variation.py`; tests: `tests/test_ia_day_calibration_variation.py` (11 cases).

## Design
- 4 FIT draws of 4096 days crossed with 8 CAL panels of 512 bases; one HOLD panel of 4096 bases shared by every cell, arm and stratum. The 32 cells are dependent and are not 32 replicates.
- Arms `STATIC_G0` and `DYNAMIC_G0` (causal 32-day RMS), fixed geometry within a FIT draw.
- Strict composite cutoff: maximum over the `CLEAN` and `QUARTER_X2` null strata, frozen per FIT, CAL, arm and nominal level.
- No ALT path: nothing here measures detection delay or power.

## Results at nominal 5 %
HOLD risk over the 32 cells (mean, minimum to maximum):

| Arm | CLEAN | QUARTER_X2 | Share of cells whose largest stratum risk exceeds 5 % |
|---|---|---|---|
| STATIC_G0 | 0 (all cells) | 0.044 (0.026 to 0.082) | 0.16 |
| DYNAMIC_G0 | 0.029 (0.017 to 0.041) | 0.052 (0.033 to 0.072) | 0.41 |

- `QUARTER_X2` sets the composite cutoff in every cell, for both arms and all three levels. For the static arm this leaves no HOLD alarm in `CLEAN`.
- Moment estimates of the cutoff variance (CAL, FIT, interaction): static 2.07, -0.007, 0.23 (mean cutoff 26.07); dynamic 0.058, 0.0024, 0.020 (mean cutoff 6.94). In this design the CAL panel is the larger component. The estimates rest on 4 FIT draws and 8 panels, are not truncated at zero and carry no interval.

## IID scalar control (2,000 panels, N = 512)
The single-stratum tail matches its Beta order-statistic law at 5 % (mean 0.0484 against 0.0487, KS 0.025). The maximum of two strata has a lower tail (mean 0.0434, share above 5 % 0.18 against 0.42). This control concerns scalar scores; no Beta law is claimed for the detector cutoffs.

## Limits
One population, one frame, one HOLD panel. HOLD intervals are pointwise Wilson intervals per stratum and cell; none is given for the largest stratum risk. Not run: ALT, K97, GARCH, other nuisances, several HOLD panels, native data.
