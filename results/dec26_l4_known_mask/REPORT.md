# L4 known-mask loss interactions

The linear and nonlinear cells share world 101, initialization 0, the L01 training recipe and two preselected 16-column masks. The masks overlap in four positions. The encoder weights and normalizers are frozen across the complete and masked conditions. MEAN pools observed tokens, and masked TOKEN_PCA fits its basis on visible PRETRAIN tokens. Each condition sets its monitor reference on NORM and its own threshold on CLEAN CAL. The fresh cohorts use NORM replicate 4 and CAL, HOLD and ALT base indices starting at 30,000. The drift is the fixed strong mean shift with observed target KL 0.22314.

## Nominal 5% loss interactions

The interaction measures the added capped loss under a mask for JEPA minus the added loss for its reference. Negative values favor JEPA on this interaction. Each comparison combines the four losses of the same 64 ALT bases. Headroom counts bases with at least one full-condition loss below the cap. The HOLD column gives percentages in the order JEPA full / JEPA masked / reference full / reference masked. Each risk uses 256 HOLD bases for its condition.

### Linear

| Mask | Readout | Reference | Interaction, ticks | Bases with headroom | Attained HOLD risk, % |
|---|---|---|---:|---:|---|
| PATTERN_0 | TOKEN_PCA | Reconstruction | −3.77 | 26 | 2.34 / 2.73 / 6.64 / 3.52 |
| PATTERN_0 | TOKEN_PCA | Frozen random | +5.42 | 21 | 2.34 / 2.73 / 2.73 / 3.52 |
| PATTERN_0 | TOKEN_PCA | Shuffled JEPA | −4.70 | 23 | 2.34 / 2.73 / 4.69 / 2.34 |
| PATTERN_0 | MEAN | Reconstruction | −1.75 | 4 | 5.08 / 8.59 / 4.69 / 5.08 |
| PATTERN_0 | MEAN | Frozen random | +0.53 | 2 | 5.08 / 8.59 / 4.69 / 5.08 |
| PATTERN_0 | MEAN | Shuffled JEPA | +0.98 | 2 | 5.08 / 8.59 / 5.08 / 3.52 |
| PATTERN_1 | TOKEN_PCA | Reconstruction | −0.30 | 26 | 2.34 / 5.08 / 6.64 / 3.91 |
| PATTERN_1 | TOKEN_PCA | Frozen random | +7.72 | 21 | 2.34 / 5.08 / 2.73 / 3.91 |
| PATTERN_1 | TOKEN_PCA | Shuffled JEPA | +2.33 | 23 | 2.34 / 5.08 / 4.69 / 7.42 |
| PATTERN_1 | MEAN | Reconstruction | −1.64 | 4 | 5.08 / 8.20 / 4.69 / 3.91 |
| PATTERN_1 | MEAN | Frozen random | −0.41 | 2 | 5.08 / 8.20 / 4.69 / 5.47 |
| PATTERN_1 | MEAN | Shuffled JEPA | −0.31 | 2 | 5.08 / 8.20 / 5.08 / 8.20 |

### Nonlinear

| Mask | Readout | Reference | Interaction, ticks | Bases with headroom | Attained HOLD risk, % |
|---|---|---|---:|---:|---|
| PATTERN_0 | TOKEN_PCA | Reconstruction | +1.84 | 21 | 2.34 / 2.73 / 5.86 / 4.69 |
| PATTERN_0 | TOKEN_PCA | Frozen random | +0.02 | 19 | 2.34 / 2.73 / 2.73 / 3.12 |
| PATTERN_0 | TOKEN_PCA | Shuffled JEPA | +0.83 | 18 | 2.34 / 2.73 / 3.52 / 3.91 |
| PATTERN_0 | MEAN | Reconstruction | +8.94 | 6 | 6.25 / 6.64 / 5.08 / 7.42 |
| PATTERN_0 | MEAN | Frozen random | +2.38 | 4 | 6.25 / 6.64 / 5.47 / 5.86 |
| PATTERN_0 | MEAN | Shuffled JEPA | +2.39 | 4 | 6.25 / 6.64 / 5.08 / 6.25 |
| PATTERN_1 | TOKEN_PCA | Reconstruction | −4.28 | 21 | 2.34 / 4.69 / 5.86 / 7.03 |
| PATTERN_1 | TOKEN_PCA | Frozen random | −5.91 | 19 | 2.34 / 4.69 / 2.73 / 5.08 |
| PATTERN_1 | TOKEN_PCA | Shuffled JEPA | −9.39 | 18 | 2.34 / 4.69 / 3.52 / 4.30 |
| PATTERN_1 | MEAN | Reconstruction | +2.14 | 6 | 6.25 / 8.20 / 5.08 / 5.08 |
| PATTERN_1 | MEAN | Frozen random | +1.67 | 4 | 6.25 / 8.20 / 5.47 / 7.03 |
| PATTERN_1 | MEAN | Shuffled JEPA | +0.34 | 4 | 6.25 / 8.20 / 5.08 / 7.03 |

Seven of 12 linear interactions are negative and five are positive. Three of 12 nonlinear interactions are negative and nine are positive. Two nonlinear paired intervals exclude zero, with opposing directions. The MEAN rows have at most six bases with full-condition detection headroom. The comparisons share one world, initialization and path bank. Their different attained risks and the limited full-condition headroom constrain interpretation to these operating points.

## Traceability

Each [linear](W101_I0_LINEAR.csv) or [nonlinear](W101_I0_NONLINEAR.csv) aggregate contains 24 `FIT`, 72 `ARM`, 36 `INTERACTION` and 2,304 `BASE` rows. The [producer](../../experiments/dec26_l4_l08.py) retains all 3 nominal levels, first-hit categories, paired loss contributions, cap counts, intervals and attained risks. The full-condition fits match the published L04 encoders and readouts. Twelve focused tests and both CPU smokes passed.

| Aggregate | SHA-256 |
|---|---|
| Linear | `4d5646f34aff483143a7036ab5974861f20539f6c6c1fe9efa307d6bf389b6dd` |
| Nonlinear | `2b98f598c27f7116fb1b34294fbfa344013260bddd4a0ba2df242416ff72eb92` |
