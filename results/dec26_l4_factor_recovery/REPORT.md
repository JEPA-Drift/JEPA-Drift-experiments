# L16 recovery of shared factors and private innovations

On the frozen JEPA8 view, adding coordinatewise squares increased shared-factor recovery from 0.900218 to 0.918479. The paired change was 0.018261 with conditional SEM 0.000625. Average private-innovation recovery was 0.000481 with the linear probe and −0.000195 with squares. The matched reconstruction, frozen random and raw-input PCA views had higher shared-factor recovery and retained some private-innovation signal.

The pilot uses linear world 101, initialization 0, and fixed L05/L13 representation states verified through L12. It uses 8,192 diagnostic fit rows from DIAG replicate 81000 and 8,192 independent assessment rows from replicate 81001. The four shared factors and 16 private innovations are independent, zero-mean, unit-variance generator targets. The two fixed ridge probes use standardized view coordinates and, for the restricted nonlinear rung, their coordinatewise squares. Both use a free intercept and fixed penalty 0.001. The encoders receive observations and the sealed probes receive frozen features.

| View | Shared linear | Shared with squares | Private linear | Private with squares |
|---|---:|---:|---:|---:|
| JEPA8 | 0.900218 | 0.918479 | 0.000481 | −0.000195 |
| Shuffled JEPA8 | 0.954999 | 0.955412 | 0.196305 | 0.203012 |
| Reconstruction8 | 0.973948 | 0.974095 | 0.115631 | 0.124137 |
| Frozen random8 | 0.974217 | 0.974247 | 0.241628 | 0.241517 |
| Raw-input PCA8 | 0.977833 | 0.977820 | 0.250542 | 0.250113 |
| RAW64 | 0.979546 | 0.979389 | 0.999999 | 0.999999 |

Recovery is one minus mean squared prediction error relative to the generator's unit variance. The Gaussian raw-X conditional mean attained 0.979697 on the shared factors and 1.000000 on the private innovations in assessment, versus population values of 48/49 and 1. RAW64 is dimension-unmatched. Family metrics and paired conditional SEMs first average across coordinates within each independent assessment row, with design effect 1.

The [aggregate](W101_LINEAR.csv) includes per-coordinate and family losses, both rungs, all paired family changes and the analytic population risks. The [producer](../../experiments/dec26_l4_l16.py) checks observation and target stream provenance and seals probes before assessment. This comparison concerns the recoverability of the generator quantities from one world and these fixed probe classes.
