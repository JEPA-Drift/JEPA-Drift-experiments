# Wrapup — L4 C10d-R completion

## Context

Campaign `l4-c10dr-completion-20261220T232352Z` used branch `explore/jepa-c10dr-completion-20261220T232352Z-l4` at pinned published base `9aa2c701dcbfb5162473c5536f00afd344c4e784`. The start, cutoff and hard deadline were `2026-12-20T23:26:05Z`, `2026-12-21T04:56:05Z` and `2026-12-21T05:26:05Z`. The scope was synthetic C10d-R with a Gaussian pilot and a coordinate-wise GARCH-t7 extension.

## Validated results

Claude authored the simulation, detector assembly, runner and targeted tests. The pinned angular kernel and its test file retained their published SHA-256 values `182c6e42a1dd2e36fecc4a152762eb49c0c5dd6fa09412a7d8c43569652f702b` and `46cdc75c7ccb77c9e0c9cc7a3cbb994dba0761abb9e732bb89e7494a9312b105`.

The final targeted suite passed 93 tests across the new modules, angular kernel and historical pair-scan contract. Pyflakes passed on the six new Python files. Python 3.12.9, NumPy 2.4.4, pandas 3.1.2, SciPy 1.17.1 and pytest 9.2.0 ran in the existing environment with one BLAS thread. Three pandas warnings record the deprecation of the FAIR round-trip read option.

Each pilot audited 128 risk rows, 96 outcome rows and 208 paired rows against 90,112 local first-hit records. For the fitted weak CLEAN primary cell, angular LR CUSUM minus rolling was +0.43 capped-loss days in Gaussian (95% interval 0.00 to 1.28) and +0.92 in GARCH (0.00 to 2.77). Raw-oracle headroom over the fitted LR bank was 37.80 and 38.93 days, with privileged geometry and support. The Gaussian DEV gate was negative. The scientific report records risk, recall, delay, capped loss and uncertainty.

| Published artifact in `results/jepa_c10dr_completion_l4_20261221/` | SHA-256 |
|---|---|
| `GAUSSIAN_DEV.json` | `b041f706a72bdeeab221906797d253e8f90bb1f18ecebfe52a2abb74a46d1420` |
| `GAUSSIAN_PILOT.csv` | `6c558e748b8c3d5ec50bf889f21551003fc5aebd0967b8ce1151a002df0ab0ad` |
| `GARCH_DEV.json` | `6f88ac501ed3b68e415b3634b02a647e7dba0b4cc7de78320231a67db3e12a34` |
| `GARCH_PILOT.csv` | `e48627088e1b0418054869a18db36b4e4e41bb6c6e55e3f7145aa83a5b69456f` |

## Errors and dead ends

L4-2B initially returned exit 1 with an explicit Claude five-hour quota rejection and no diff. A single native wake-up at the announced reset of `02:40:00Z` resumed the pinned owner and the next bounded admission delivered the detector diff. Review found a variable-width cohort key in L4-2A and an unavailable production writer path and missing oracle HOLD diagnostics in L4-2C. Claude supplied the corrections before dependent scientific execution. L4-2A's correction required extraction of exact code hunks from an imperfect patch envelope.

## Current state

Three distinct synthetic native callbacks were submitted, consumed and ACKed, including active-turn queuing and automatic waking at idle. All worker and quota receipts have matching ACKs. Scoped STOP was set after both pilots and the campaign's timers and slice were stopped at `2026-12-21T03:33:03Z`. No campaign units remained active. Immutable snapshots, terminal receipts and signed first-hit records remain in campaign-local state.

| Worker | Admission to durable receipt, seconds | Exit |
|---|---:|---:|
| L4-2A | 172 | 0 |
| L4-2A review | 66 | 0 |
| L4-2B initial | 1 | 1 |
| L4-2B after reset | 292 | 0 |
| L4-2C | 609 | 0 |
| L4-2C review | 299 | 0 |
| Test formatting | 17 | 0 |
| Gaussian DEV | 55 | 0 |
| Gaussian pilot | 549 | 0 |
| GARCH DEV | 62 | 0 |
| GARCH pilot | 585 | 0 |

## Vigilance points

Both experiments are exploratory at common nominal risk. Pilot thresholds may achieve different risks by procedure and null stratum. The raw Gaussian and angular oracle scores under GARCH are working quantities. Fitted-to-oracle headroom includes privilege on the geometry and signed support. A uniformly drawn support independent of history gives a pre-break bank of size $m$ coverage $m/171$.

## Recommendations

The predeclared DEV criterion foreclosed fresh reevaluation. Keep C13b training deferred. Any future conditional-dependence design needs a new gate and an oracle with an explicitly defined information set.
