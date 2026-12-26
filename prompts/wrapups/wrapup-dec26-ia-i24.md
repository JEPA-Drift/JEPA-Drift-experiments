# I24 | IA evidence synthesis and article export

## Context

I24 consolidates previously published IA outcomes under `JEPA_AUDIT_UPDATE_20261226`. The two-file implementation and figure source came from effective Claude Code `claude-opus-5-6` at requested `xhigh`. The unchanged delivery SHA-256 was `0e90a715f3ba1f5891f3e02a7abe3217374b511c4b9e7d414125ca21888fd86c`. The exporter read published aggregates. Its frozen execution snapshot SHA-256 was `69d085748b80eb4821b51553d098a89c7158a37b96de43b94f2819a506cd446b`.

## Validated Results

All 305 distinct evidence rows were checked against the indexed source rows. Study counts were 72 I02, 24 IA-RISK, 144 IA-SCHUR, 54 I19, 4 IA-CENTER and 7 IA-PAIR. The matrix retained 304 rows with HOLD and ALT endpoints and one HOLD-only reference-shift failure with 2,045 crossings in 2,048 paths. Source counts, denominators, risk and outcomes round-trip into the export. Short episodes retain their by-offset fields. Each figure uses 24 normalized points, four groups and two outcomes. Both PNGs are 3280 × 1480 and both PDFs contain one page. The export took 3.87 seconds with peak RSS 243,764 KiB. The scoped I24 and shared figure tests passed 33/33 on the unchanged delivery.

| Published file | SHA-256 |
|---|---|
| `EVIDENCE.csv` | `6fffc3d068daf860ab68f63b907e8a39844af5e0621b047d6029ee3746d8eaa7` |
| `r1_risk_power.png` | `06a6728de975bed18b57d1ce53a5289232797e3b6326e291bcb00f73ebe5da0d` |
| `r1_risk_power.pdf` | `eb1c5de6053d2af08c73f61e6dba996dfbd51e92a04c9752465c54a3f28d1502` |
| `schur_market_risk_power.png` | `b51501949b9181f91ab8c46a0fff476c06ed6774aa848c41957d3672017b2cca` |
| `schur_market_risk_power.pdf` | `8e8829c3c2e2f77dd9f1660d90789d4e042840c468423bd0f4a50361e46e1009` |

## Errors and Dead Ends

The export completed on its first admitted run. Matched risk remains unresolved where the evidence supports common nominal levels alone. The fixed-direction centre correction and IID reference bounds apply under their respective stated access and law assumptions.

## Current State

The boundary for the published evidence is documented in the [article synthesis](../../docs/sections/dec26_ia_evidence.md). Published artifacts are the [matrix](../../results/dec26_ia/i24_evidence/EVIDENCE.csv) and [figures](../../figures/dec26_ia/i24_evidence/).

## Vigilance Points

Retain nominal and observed risk, source law, role counts and timing definitions together when quoting a comparison. The reference-shift sensitivity control has no ALT endpoint. Keep generator-access calculations distinct from empirical deployment.

## Recommendations

Use the fresh R1 and Schur results for the corresponding synthetic comparisons. Use the I19 by-offset columns for economic episode endpoints and preserve the exceptions recorded in the synthesis.
