# I10 conditional-symmetry failure controls

## Context

The scalar study uses raw tanh factors about known centre zero, seed 2026122610 and 2,048 independent paths per family. The IID fair-sign readings share paths and use fixed and lagged coefficients. The other readings use the fixed coefficient on IID zero-mean skewed data and the lagged sign on a stationary Markov sign chain with a 90% stay probability. Each product starts on day 65 and uses the same numeric threshold 20 through day 375.

## Validated Results

Twenty-five scoped tests passed and the worker exited 0. Twelve exact law, four HOLD and twenty-eight observed moment rows were checked. The exact mean factor was 1 for both IID fair-sign readings. The mean-zero skewed control had mean factor 1.17689 and expected log factor −0.36109. The stationary Markov sign control had a symmetric marginal and conditional mean factor 1.60928 after either previous sign. Its mean log factor was +0.36622.

| Reading | HOLD crossings | Wilson 95% interval |
|---|---:|---:|
| IID fair, fixed | 81/2,048 | [3.19%, 4.89%] |
| IID fair, lagged | 63/2,048 | [2.41%, 3.92%] |
| IID skewed, fixed | 457/2,048 | [20.56%, 24.17%] |
| Markov signs, lagged | 2,048/2,048 | [99.81%, 100.00%] |

| Output | SHA-256 |
|---|---|
| DESIGN.json | `953638d4e18c03bf6bf0621e83c0cc5eb40880c0a952363cc6e8dae93e672651` |
| LAW.csv | `a6395263e9231e3929bffcc8ecfcde1b79fc7f50495bf43d71f74b503291f839` |
| HOLD.csv | `392ed203d11956084da64b28dd69147b069b8af6bb2b515f8544c3e1b0c732f4` |
| MOMENTS.csv | `b7deb63dce20ad4140576743a095005ea6787ad1b298e10c94e03da2b028069f` |

## Errors and Dead Ends

The common threshold loses the stated 5% guarantee under either failure law. Negative expected log growth in the skewed control still yielded more than 20% observed crossing.

## Current State

The Opus patch SHA-256 is `2a392baf89a263d876f7b898d77175da0f85ef4c124998596f712313c04ae743`. The output tables map to `experiments/dec26_ia_i10.py` and `results/dec26_ia/i10_symmetry_controls_scalar/`.

## Vigilance Points

These are prespecified scalar counterexamples. Exact factor and log-factor expectations describe one-step behavior. Empirical crossing counts depend on the complete product over the selected horizon.

## Recommendations

State conditional central symmetry separately from marginal symmetry whenever reporting the analytic crossing bounds.
