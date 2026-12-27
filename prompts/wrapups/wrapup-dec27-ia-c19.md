# C19 | Detector evidence for Article C

## Context

The exporter and its tests came from effective Claude Code `claude-opus-5-6`. The initial diff SHA-256 is `c06e222cd97b13cba9b8d63e536d5c35b1b74a3a4d7e33fa94cd2941c680db93`. The incremental figure and test diff SHA-256 is `fcd4cab8906b054c441f49d4082dc13c32b9174d700cf5c085afdd7832335209`. Both applied with strict whitespace checks. The review used the frozen C05 and C14 aggregates and the reviewed B03 peer manifest.

## Validated Results

The matrix contains 144 distinct rows, including 24 C05 MARKET cells, 72 C14 cells and 48 B03 arms. The HOLD and ALT records retain source pins, observed risk, original denominators and prealarms. START has nuisance from day 1 and a mean shift from day 126. SYNCHRONOUS126 has both from day 126. The corrected export reproduced the original CSV byte for byte. All 39 targeted C19 and I24 tests passed. Each PDF has one page, and the corresponding PNGs were inspected.

| Published file | SHA-256 |
| --- | --- |
| `EVIDENCE.csv` | `dc9d7f65438802d4a01945b953ed443e1c49942f09aed628abc9a92be8680755` |
| `c05_market_timing.pdf` | `b17a24092c48d40c9f7815c08ce892262007a228f0dd14a9eb59ed10bb772475` |
| `c05_market_timing.png` | `92b2bcedd59acfc3209142024365baf0c1ec462630709e99fb2ebe50d0f19c1c` |
| `c14_scope_effects.pdf` | `9f770f8124178efd0fe2b23ee0dd9d1da97d452563ee0b1584477b6f66c5f163` |
| `c14_scope_effects.png` | `1e0ec0d7e68e68d08697a7447a6fbaec4f96b8a5119918fa575e423ccca0ccd7` |

## Errors and Dead Ends

The initial check had 38 passing tests and one failure because a caption assertion depended on line wrapping. Numeric point labels overlapped. The Opus correction made the assertion independent of wrapping and removed the crowded labels. Some symbols still overlap where their coordinates coincide or are close.

## Current State

The [article section](../../docs/sections/dec27_ia_c19.md) links the [matrix](../../results/dec27_ia/c19_evidence/EVIDENCE.csv) and [figures](../../figures/dec27_ia/c19_evidence/). The export used existing aggregate data and made no new scientific draws.

## Vigilance Points

The pilot comparisons use common nominal levels and report observed HOLD risk. The B03 HOLD unit is a base with a crossing in either sign layout. The ALT denominators count signed paths and the C05 and C14 intervals use independent bases. The native-market bridge remains unresolved.

## Recommendations

Use the matrix for exact coordinates and preserve timing, target class, privilege and source pins when quoting the article section.
