# F28-I13 wrapup

## Context

Compare identity, diagonal and shrunk-full metrics after the same causal RMS policy in a paired K20 reference and correlation rotation.

## Validated Results

Full minus diagonal changes mean capped loss by −0.359 and −0.273 days in reference and rotation. The interaction is +0.086 days with pointwise 95% interval [−1.178, +1.349]. Rotated HOLD counts are 42, 40 and 51 out of 1,024. The final STATUS SHA-256 is `631c7fcfad6c69ddc7d20d7086cd69bd96bb6ca107289d4ef2807b33130964f8` and the pre-ALT seal SHA-256 is `b91467fcc4bce2d071e8d17198d8af5d31246f56ed07087d2a97f4accef1f4f8`. [Report](../../docs/sections/dec28_ia_f28_i13.md)

## Errors and Dead Ends

The fitted map turns most of the raw off-diagonal perturbation into diagonal variation. This limits the covered geometry after preprocessing.

## Current State

The exact two-file Opus diff passed pyflakes and 105 targeted tests. The DEV gate, FIT lineage, sealed calibration, HOLD and signed ALT aggregates are reviewed.

## Vigilance Points

The two frames have equal raw shifts and different generator-law KL. Preserve this distinction and the attained risk alongside every metric contrast.

## Recommendations

Retain the K20 result as a bounded comparison of the stated transform, shift and rotation.
