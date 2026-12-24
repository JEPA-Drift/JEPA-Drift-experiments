# Exploratory robust sensors and PCA transfer wrap-up

## Context

The campaign began from `ef87aaaca54a8a966dbf41eb977f1a5c9092b7ec` on `explore/pca-robust-sensors-20261224T184854Z-ia`. The parent campaign was closed and its remote commit was verified. Claude Code 2.1.358 reported `claude-opus-5-6` for all six source missions. Claude authored the source and tests from immutable snapshots with Read, Grep and Glob. Codex reviewed and applied the complete diffs, executed the tests and experiments, and wrote the reporting artifacts.

## Validated Results

The bivariate expanded pilot used 512 CAL, 1,024 HOLD and 256 paired ALT bases. In the weak scale ×2 cell at nominal composite 0.05, EWMA product and Kendall64 attained 4.69% and 4.79% stratum risk, respectively. Their useful recall was 22.27% and 34.38%, and capped loss was 110.85 and 114.49 days. The twofold late scale increase produced 20/256 EWMA-product alerts with a clean-only cutoff, versus 9/256 when present from day 1. The transfer and bounded-location screens found no stable improvement. See the [campaign report](../../results/pca_robust_sensors_20261224T184854Z_ia/REPORT.md) for the controls, contrasts and figure links.

| Bundle | `RISK.csv` SHA-256 | `POWER.csv` SHA-256 |
|---|---|---|
| Pilot | `c9a193caa011f6ce3fab9d5a09cbd1b7bf0e7124026dc1592b01397f60568e7f` | `af1490b02638250338fed458af9fade5b9358bb74edbd47d1aa4e07d5b23b821` |
| Expanded | `4246587240717c9e5eef1e88b46093599edf18f3cc0f3f9b982dd8ea59cf658c` | `084c5265a1bc31d05133fe9278a8f84d31790f78c8281f9f16577b8a186f612a` |
| Stress | `d420a939b9a99c77a5637d3368b52be64fb2bfed3568720a8c64ee6a5f545469` | `ecc9063e2669656af85570ba4439b22715c16e83e20b0027259100150a873493` |
| Transfer | `dfbb9c804d5a624a1e92c583d518504fb86722547a2b7d3d96695a09a85b24f2` | `0913008fbf6769983f5bdfacdac5567ec71f143b5d49e2a4533ab3212073badf` |
| Bounded location | `f2c5e41a952c636ee4752ae79718143ed2e72a99f49a730ed3b3702033b63862` | `7a73ff7fd1c6e30d2f0c88e14652097fac0aeb2f1d791c2ee5b7e6dde3482883` |

## Errors and Dead Ends

The initial plot assumed `_mean` point-column suffixes. A Claude-authored correction adopted the existing `_estimate` schema. Both PNG/PDF pairs rendered from the frozen expanded CSVs. The larger bivariate run used fresh cohorts after exploratory candidate inspection. No historical pilot was replayed. No 429 or mission timeout occurred.

## Current State

The bounded-location screen completes the scientific scope. Targeted pytest returned 87 passes including the previous shape checks. Pyflakes and Git whitespace checks passed. The project environment used Python 3.12.9, NumPy 2.4.4, SciPy 1.17.1, pandas 3.0.6 and Matplotlib 3.11.2. All five numerical jobs exited 0. The idle probe started a fresh owner turn, durable receipts were consumed and acknowledged, and deadline enforcement was armed independently. Operational receipt and push verification belong to the ignored campaign state.

## Vigilance Points

Risk is a finite-epoch HOLD reading conditional on CAL. The all-strata maximum is descriptive and its selected-stratum Wilson interval is pointwise. Variants share paired bases and windows remain dependent. The GARCH-t7 transfer uses Gaussian KL only as a design reference. Only synthetic paths and published D1 exposure metadata were read.

## Recommendations

Use the direct Kendall bank as the bivariate timing baseline in future exploratory comparisons. An improvement in useful delay should be read alongside recall, capped loss and attained risk. The transfer results support stopping this screen at the tested geometry and hazard levels.
