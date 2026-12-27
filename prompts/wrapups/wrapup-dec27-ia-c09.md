# C09 | Scored toy fixture and L4 manifest consumption

## Context

C09 extends the C02 peer contract with a tiny reproducible d8 example. Effective Claude Code `claude-opus-5-6` at requested high effort delivered the generator and its tests using only the permitted read-only tools. The original patch SHA-256 is `71599d1ad83ea24618f488f8ecf68b52c97c0c9dfe59a9e7991877e5d34e3281`.

## Validated Results

C09 and the C02 regression suite passed 53 tests. The standalone fixture took 0.62 seconds with 163,968 KiB peak RSS. The files total 31,434 bytes and keep all 144 input and 432 metric-score rows in order. The [scientific handoff](../../docs/sections/dec27_ia_c09.md) identifies the day-65 checks and the bounded L4 HOLD review.

| File | SHA-256 |
|---|---|
| inputs.csv | `63e382fbd3515f329755981bed1bed2aeae45e8d3fe97e2012da20809c55f960` |
| scores.csv | `af1b4a93cccc735b9e57b1762ed9b69174fa99a7d940bcdeecebc129bc50e801` |
| manifest.json | `8e6391b53723f831348d05937ae6cd9debba32286142fbd5e5f18ab0a254a150` |

## Errors and Dead Ends

The two new-file hunk counts in the provider diff were inaccurate. Git applied the original artifact with `--recount`. Reverse applicability verified the body.

## Current State

The fixture and peer manifest checks are complete. L4 B03 at the reviewed commit contains calibration and HOLD evidence. The ALT aggregate is pending at that pin.

## Vigilance Points

The toy carries no threshold. The L4 base-any HOLD risk counts independent base epochs and its sign-average risk counts the two paired signs. The historical R1 version on L4 and the C02 scorer each retain their exact provenance.

## Recommendations

Use the toy manifest to check local score consumption before interpreting new peer aggregates. Keep the two risk denominators in any representation-by-accumulator comparison.
