# C15 | RMS and Schur source qualification and DEV profile

## Context

The two-file source delivery and the test-only repair came from effective Claude Code `claude-opus-5-6`. Their exact diff SHA-256 digests are `7108d31250bac58fd2b73934a4822a67fa63a04b9390f501027ad164972afebc` and `51bacf5277688c2e995d2e171aec15844bbe8104f8dcb314adc6c6201831745a`. The repaired scorer remains byte-identical with SHA-256 `db62706bc38973e4df2ed691970321f923253710407caabd1cdbbcda19e3d4e5`. The immutable runtime manifest SHA-256 is `55defd312f95114d2ba6feaa7af463abee457aca95a4d0cfbd29a9a1c4f90af9`.

## Validated Results

All 47 targeted C15, C05 and C06 tests passed. The DEV receipt `3f934145-3654-488a-8b12-7740d485002c` reports a 2.76-second wall time and peak RSS of 234,692 KiB. Six RMS-off DEV comparisons exactly restore the historical prefix-centred C05 paths. The CAL, HOLD and ALT workload projections are 3.79, 7.60 and 3.56 seconds, totalling 14.99 seconds including FIT setup.

| Artifact | SHA-256 |
|---|---|
| `DESIGN.json` | `4d45b09056f71e003051933843a3553aba81a50a13726fb655a05ddda8a279e0` |
| `CENTRE.csv` | `6c7b95ad642f1ce07b6fee497dd5d5452ed0b84b8286f5ac5ddd9df4dae54aa0` |
| `PROFILE.csv` | `3e33ee7ca73a0ee7e7c5377f8066c8482bfb86bab3d7e04d02501db40edbef0c` |
| `STATUS.json` | `69f0ad38f38dbf006a2a2ee558c47d29cd957fd79eff6c3638fb0f3a35781c21` |

The local independent resource record has SHA-256 `fe0e96fc56073c5143a05e7f24aaf56908332c1793d13515a9793baaf1dbcbf4`.

## Errors and Dead Ends

The first Opus attempt was interrupted by subscription quota. The source retry delivered the exact scorer. The initial test required a strict change on all small fixtures. The RMS-on fixture supported a zero Schur coefficient and exact ties. The test-only delivery checks those ties and uses deterministic components to exercise strict dominance.

## Current State

The [DEV report](../../docs/sections/dec27_ia_c15_profile.md) binds the reviewed profile and centres. The default 512 CAL, 1,024 HOLD and 128 ALT bases fit the 90-second ceiling.

## Vigilance Points

The fixed Schur fit precedes all three nuisance dates. The four complete pipelines have separate frozen cutoffs and potentially different attained risks. The empirical factorial measures their interaction under this design.

## Recommendations

Review complete HOLD counts and independent resources before signed ALT outcomes. Retain the original risk and sign denominators beside every contrast.
