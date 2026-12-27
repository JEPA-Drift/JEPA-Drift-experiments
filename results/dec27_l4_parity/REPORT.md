# B-PARITY-1 | Frozen representation and scale-induced location

The original B03 embeddings were decomposed as `odd = (phi(x) - phi(-x)) / 2` and `even = (phi(x) + phi(-x)) / 2`. The replay reproduced the raw input and prefix digests, including exact raw sign reflections after the stratum transform. The cached codes matched their committed digests and prefix identities. PCA also matched the frozen affine map numerically. Orientation evidence for the three nonlinear encoders comes from a per-base NORM projection check and the original cache lineage. Data access covered one world and one frozen fit, 32 NORM bases, 512 common CAL bases per stratum and the 128 paired, previously generated strong-MEAN ALT bases per stratum.

| View | Raw latent mean shift norm | Odd shift norm | Even shift norm | Raw cutoff multiplier | Odd cutoff multiplier |
|---|---:|---:|---:|---:|---:|
| JEPA8 | 0.652 | 0.00063 | 0.652 | 9.24 | 1.04 |
| Reconstruction8 | 0.606 | 0.00346 | 0.606 | 6.45 | 1.50 |
| Shuffled-label JEPA8 | 0.421 | 0.00190 | 0.422 | 3.95 | 1.22 |
| PCA8 | 0.00720 | 0.00720 | < 0.00001 | 1.51 | 1.51 |

Mean shift is the PRIVATE_SCALE_X2 minus CLEAN post-change contrast within equal base, orientation and tick, for sign +, in historical raw NORM standard deviations. Cutoff multiplier is composite divided by CLEAN for diagonal LR-JS at nominal 5%, calibrated by independent base using the maximum across the two signs. Each score uses its own NORM scale, with synthetic known-zero centering on odd codes. Historical raw cutoffs match B03 exactly. The even component alone has multiplier 12.41 for JEPA and is constant in PCA.

For JEPA, the odd component still has a relative covariance change of 0.223, compared with 0.214 for raw codes. For the 64-tick predictor in PRIVATE_SCALE_X2 CAL at sign +, mean location match is +0.308 for raw and +0.00033 for odd. Mean unreset increment is +0.152 and −0.0118, respectively. This pattern supports location leakage as a contributor to composite threshold inflation and leaves residual covariance and tail effects in scope. The three nonlinear encoders show reduced inflation. The PCA control retains substantial inflation even with a constant even component.

The signed ALT responses use the previously viewed strong-MEAN caches. The nonlinear within-path contrasts contain nuisance and sampling effects. Only the affine PCA control has valid same-innovation null codes in this diagnostic. Generator-side linear information uses empirical CAL moments and remains privileged. It can exceed the population bound in the sample, as observed for PCA. Equal-risk detection gains and exact KL remain unestimated. The controlled comparison must measure attained risks on fresh HOLD, score both separately calibrated endpoints and report the two-pass inference cost.

[Aggregate diagnostics](PARITY.csv) and [lineage receipt](PARITY.json) retain the negative controls, unavailable comparisons and degenerate cases. Aggregate SHA-256 `cea23e279b45824e42ed756657150d1d45a372680e55a1482b74aaad6b6e7fc1`. Receipt SHA-256 `2826cf15bc259a0b023cff032d3937a751e6ab64d78860b47dce75c0b4a40148`. Source in `experiments/dec27_l4_parity.py`.
