# Wrapup — L4 exploratory geometry and conditional dependence

## Context

Campaign `l4-conditional-20261224T184815Z` used the researcher-created `explore/jepa-conditional-20261224T184815Z-l4` worktree on `scw-ai-gpu1`, at exact base `d900ca245e9662e8c7ada4c8fb087cf73b4880c9`. The previous C10d-R campaign had a verified CLOSED marker. The new admission cutoff was December 25 at 02:25 UTC and the hard stop was 02:40 UTC. New roles and seed namespaces kept this campaign distinct from prior published work.

## Validated Results

G1 isolated a loss in coordinate concentration without loss of Gaussian KL in residual PCA. The strongest sparse alternative had 85.16% CLEAN recall in FIT diagonal coordinates and 2.34% in residual PCA for the angular LR CUSUM. In G2, the correlation Frobenius score recalled 22.66% of the diffuse alternatives against 5.47% for MAX_PRODUCT at identical observed 3.52% CLEAN risk. In the factor extension, a composite cutoff against scale after rotation removed useful CLEAN hits at nominal 0.05. Under GARCH with aligned scale, correlation Frobenius recorded 19.53% diffuse recall at 4.69% HOLD risk. The nonlinear C1 product moment narrowed the causal-oracle gap. On the 32,768-row sensitivity screen the gap was 10.58 capped days at observed risks of 2.34% and 1.56%. [Campaign report](../../results/jepa_conditional_l4_20261224/REPORT.md)

The campaign's four test modules passed 46 targeted tests. Pyflakes passed on the four experiment modules and four test modules. Small clean CLI runs verified the FAIR export path before full screens.

| Aggregate under `results/jepa_conditional_l4_20261224/` | SHA-256 |
| --- | --- |
| `g1/GEOMETRY.csv` | `f42f347149ab1de07a51408983b138b889429e7d1f11a9141ce3bc9f1feee53f` |
| `g1/CLEAN.csv` | `a9f98863cc720b74e0d3a70c4a9b8b8dbcc60c914faefaed2011a523a007303f` |
| `g1/COMPOSITE.csv` | `e6a4ec94be82137e6cb0183aead9e13039c863694f7ab3b7f9c7f3f1f0dfc58d` |
| `g2/CLEAN.csv` | `661d7ced89d2b721f1c7701909aa25143c740bf72d0d59281b1f4ab690446a15` |
| `g2/COMPOSITE.csv` | `a5cd9b0a872a6d37a2f2467a1d47b5e7c158771775ee5717699f8ceb044fa601` |
| `g2/FACTOR_CLEAN.csv` | `9d3120d91604a0ab37d39d078be190115e59955f0f9d6a510a92f78ff87f5141` |
| `g2/FACTOR_COMPOSITE.csv` | `ff87d9f12a298e6f656ac9bd363c9cf877637cb24ea83eed5c297b48ae1bf560` |
| `g2/GARCH_CLEAN.csv` | `74a56a1743b5c86433a434f8b2583427935def58ad04859eafd83af64453610a` |
| `g2/GARCH_COMPOSITE.csv` | `dbf0926fa240610d65c15a02a2fad74b2391f744de17a36dde4d91272490c73a` |
| `c1/NONLINEAR.csv` | `fc04fc3870697293d9870b31c29ece4073f806664ec656cc9eeb93fefa44c548` |
| `c1/LINEAR.csv` | `fcaf002174e22d609875b2fffc45bfba65414d1725ae5e692602dd089e58af27` |
| `c1/MOMENTS_NONLINEAR.csv` | `0b15a6f2d9a05fe03ead23b7598a88d008146708b3da4c2d2404fee5d724c819` |
| `c1/MOMENTS_LINEAR.csv` | `cc17cb7f9912952e2af9f44f9b6a364bfe3eaeca9734e43034085dcd09b14fc7` |
| `c1/MOMENTS_TRAIN_SENSITIVITY.csv` | `33b2c0d4b2d80f4e1d6d36a0ba9a414ead634bacf0da6e5bc10ac31e54d6c133` |

## Errors and Dead Ends

The G1 Claude patch required recounting its hunk lengths. The first GARCH proposal overlapped the factor delivery's score-selection interface. A bounded Claude rebase retained that interface and applied cleanly. The campaign's C2 work stopped at runtime qualification. The existing historical environment sees the L4 GPU with pip Torch `2.6.0+cu124`, while the project pins the conda-forge Torch `2.14.1` prefix, absent on this host.

## Current State

The implementation and tests were authored by Claude Code 2.1.358 with the live model identifier `claude-opus-5-6`, using immutable code-only snapshots and only Read, Grep and Glob. Codex reviewed and applied the patches, executed the screens and wrote the reports. Python 3.12.9 ran with NumPy 2.4.4, pandas 3.1.2, SciPy 1.17.1 and pytest 9.2.0. The execution environment uses single-threaded BLAS and `MPLBACKEND=Agg`.

The native `codex queue --resume` probe created a new idle turn and a durable ACK in the new campaign state. The same pointer-only transport was used for worker receipts. Science workers are bounded by independent process deadlines. Operational receipts and ACKs stay in campaign-local state. The publication target is the current exploratory branch.

## Vigilance Points

Comparisons are exploratory and at common nominal level. Compare observed HOLD risk by stratum and retain the stated differences. The GARCH values are Gaussian covariance proxies and working scores. The rotated-factor scale stratum changes correlations in the monitored frame. Neither the old C10d-R reevaluation nor the old C13b gate was reopened.

## Recommendations

Qualify the pinned Torch environment for C2. The nonlinear observed-context law retains a predictive and monitoring gap after the strongest fitted moment control. Use the same observed quadratic target, calibration split and readout budget across a future neural comparison and its analytic controls.
