# F28-I07 | Conditional-symmetry boundary and power cost

## Context

Effective Claude Code `claude-opus-5-6` authored the two-file runner and tests. The strictly integrated patch SHA-256 is `2dedfbb252927b273dafd7a02155ef465d4f1acca321fa9eefe70ba70988a0fc`. The F28-I06 kernel and runner remain byte-identical to their published sources. The 80 scoped tests and pyflakes passed.

## Validated Results

The exact DEV binding and witness, information and scope tables matched. Independent audit verified the frozen FIT, response and strict CAL seal, 12 HOLD operating points, 26 paired HOLD contrasts, 36 signed and pooled ALT rows and 117 paired ALT contrasts. The pilot ran for 4.21 seconds with 219,444 KiB peak RSS. Capital 20 crossed in 418, 83 and 41 HOLD epochs out of 1,024 for the raw, fitted and true-center AR inputs respectively.

| Evidence | SHA-256 |
|---|---|
| `INFORMATION.csv` | `a0f032aa1dd22124b5b1dcd60d098d32bd3e1a340883b003186bd87888c8cdb8` |
| `HOLD.csv` | `f930b904c24aef1b45a3dc937fce68331bebbe22e81366466d8897de239c84fb` |
| `OUTCOMES.csv` | `50983b1b01ffc7732ced94467f274094c8b4834e5443fa378d1cffb8237ba5b4` |
| `PAIRED.csv` | `0fa144fbaa08f4c6bea5821a601c7b3b05d64d4ae2febed4d1dc530ab268c694` |

## Errors and Dead Ends

Raw AR and estimated centering fail the condition used for the lifetime bound. Their fixed capital-20 crossing counts are retained as descriptive controls. The matched-information arm difference is a paired identity check once both filters recover the same innovations.

## Current State

The negative controls, independent epoch cutoffs and signed paired records are ready for manuscript use. [Scientific report](../../docs/sections/dec28_ia_f28_i07.md)

## Vigilance Points

One FIT and one Gaussian design condition the numerical results. The true-center and martingale-difference arms share innovations and do not supply independent replication. This pilot does not estimate ARL.

## Recommendations

Keep the distinction between validity and detection performance in the manuscript. No expansion is selected.
