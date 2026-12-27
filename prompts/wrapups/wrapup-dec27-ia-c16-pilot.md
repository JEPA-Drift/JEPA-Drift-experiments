# C16 | Gaussian path and finite-window pilot

## Context

The pilot used the immutable Opus 5.6 tree and the DEV fingerprint published at `df4daf37630adcc85a48a8518d31acf3baac1c12`. The admitted RUN and PROJECTION digests are `7f0fa4156a740e572edd33a156086268b31a9c80c0260a9bd37bbcc07978c714` and `01f9f63b744490d4820876cff2960df5d53c238cdec741b3375dc0b261405997`.

## Validated Results

DESIGN, FIT, nine path-information rows, 7,830 window-response rows, 27 peak rows, two CAL cutoffs, two HOLD rows and independent resources were reconciled before ALT. The pilot has 18 signed and pooled ALT rows, 12 base-averaged estimates, 18 paired contrasts and 81 privileged log-LR rows. The process finished in 6.38 seconds wall at 257,044 KiB peak RSS.

| Published file | SHA-256 |
|---|---|
| `DESIGN.json` | `46c59d9a7b2e034b3ea48c3a68242c4054e94ffb3aabb323c937e32363a490e3` |
| `RUN.json` | `6b6b3ae56b0282d67fdbb837e2b8873a38f90e1d18062cf023b1ba8c2b971c05` |
| `FIT.csv` | `4e58b55b4a3b4b3d3e45c4cd4a82e29f3de0ca5de9b7a5311ecc1764b5ab61c9` |
| `INFORMATION.csv` | `bb03bd983e16b69a45d91f7b14523163c60a8a29fc358429e9461e20a5e17ed3` |
| `WINDOW_RESPONSE.csv` | `6ce9585c21d297e84c40f2accc209edbdd06b637c969c62b2148598002d3b7e2` |
| `WINDOW_PEAKS.csv` | `31ba19d10be37ce4b065a36ad264f032f4f2d924b168d97105b2e6a3e4bd691b` |
| `CUTOFFS.csv` | `7f483319c6f5a3716020ae480ecbb758925f76bb17b61d441d800794ea5ef7a5` |
| `HOLD.csv` | `b1c95b600461a06a9c0304d02d5eb7d246eda2efff9d4c5bd083867043822211` |
| `OUTCOMES.csv` | `4f32e5e5d58ca3ff5deae2c7583aa88e302f9f61a4322a5b76b51556014847f9` |
| `ESTIMATES.csv` | `1ea7f0f5d18ca220c4422ed96fdcfb83efb94eb8b7bb2a47b8b070bc1b2becd6` |
| `PAIRED.csv` | `ff46eae0ad8d03b372b7ddd2d58d3ef72cc5b3a8307ba630b9f863d8e292dfc4` |
| `ORACLE.csv` | `04c4a6b0e3491338614a339e55ba1af6419cb0ffb71587727efc4201b5993022` |

The local independent resource record has SHA-256 `05f123f04ecba62862830ae8d5edceb640091c8f01cde2caede63288b178cd2e`.

## Errors and Dead Ends

The pilot completed on its first admission. At equal full-path KL the recall interaction was −0.39 percentage point and its interval included zero.

## Current State

The [pilot report](../../docs/sections/dec27_ia_c16_pilot.md) retains the distinct onset-amplitude and full-path-KL comparisons, attained risk and signed denominators.

## Vigilance Points

The amplitude equality and the day-375 KL equality answer different comparisons. The known-law mixture uses generating-law amplitude and direction and includes the true start in its grid.

## Recommendations

Preserve the amplitude basis, observation horizon and information privileges with any cited result.
