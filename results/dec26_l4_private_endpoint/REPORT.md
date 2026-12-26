# L4 frozen private-endpoint pilot

The S0 design uses the linear transformation of world 101 at initialization 0. All 11 encoder and readout identities match the [L04 factorial](../dec26_l4_factorial/REPORT.md) and its fixed training budget. Both alternative mechanisms share the same 64 null-base trajectories. NORM uses replicate 3, and CAL, HOLD and ALT use base indices starting at 20,000. The full pre-onset prefix matches the null twin exactly. Under the private target only the endpoint coordinate changes. Under shared nuisance, all private coordinates are unchanged. Both changes have observed-X KL 0.22314. Endpoint KL is 0.22314 for the private target and zero for shared nuisance.

## First-hit results

The table gives the named primary and reference arms at nominal alpha 0.05. It pairs private-target useful recall and capped loss with task-irrelevant flags under the shared nuisance. HOLD risk uses 256 independent bases. The aggregate retains early, useful, late and missed first hits, all other arms and all three nominal levels.

| Arm | Readout | Private useful recall | Private capped loss, ticks | Shared nuisance flags | Attained HOLD risk |
|---|---|---:|---:|---:|---:|
| JEPA | TOKEN_PCA | 3.13% | 122.00 | 35.94% | 5.08% |
| JEPA | MEAN | 1.56% | 123.63 | 0.00% | 2.34% |
| Reconstruction | TOKEN_PCA | 3.13% | 122.39 | 34.38% | 4.30% |
| Reconstruction | MEAN | 7.81% | 119.89 | 7.81% | 8.20% |
| Shuffled JEPA | TOKEN_PCA | 9.38% | 118.48 | 31.25% | 7.42% |
| Shuffled JEPA | MEAN | 4.69% | 121.86 | 4.69% | 4.69% |
| RAW (64 dimensions) | Direct | 4.69% | 120.45 | 28.13% | 4.30% |
| Privileged endpoint (1 dimension) | Direct | 79.69% | 62.22 | 1.56% | 4.69% |

The privileged monitor detects 51 of 64 private alternatives in the useful window. Its first hits under shared nuisance are identical to those on the paired null stream at every alpha. The single in-window nuisance flag at nominal alpha 0.05 also occurs on the corresponding null twin.

The two JEPA readouts share the same frozen encoder. TOKEN_PCA flags the shared nuisance on 23 of 64 paths and usefully detects the private change on two. MEAN yields no in-window nuisance flags and one useful private detection. Their distinct attained HOLD risks matter for interpreting the readout difference. The result is a one-world linear counterexample at the operating points shown.

## Traceability

The [aggregate](W101_I0_LINEAR.csv) has 11 `FIT`, 72 `ARM` and 63 paired `CONTRAST` rows. All are complete. The [producer](../../experiments/dec26_l4_l07.py) writes distinct mechanism and access labels, fitted encoder and readout hashes, and both sides of each paired attained-risk comparison. The displayed values read the `ARM` rows at alpha 0.05. SHA-256 `f41d3d017a95f504ddde2827bc638d6879f5de92aa38170d94d3552b17b58c30`.
