# FIN-READY-D3 | Synthetic reader preparation

**SYNTHETIC_READER_TESTS_PASSED. FINANCE_TRANSFER_BLOCKED remains in force.** D3 K239 is a technical reuse candidate. The new entry point creates its own synthetic files and accepts no input paths. No native reader or pilot is admitted by this qualification. [Typed preparation record](../manifests/FIN_READY_D3_PREPARATION.json)

## Reuse and proposed roles

The fixture reader reuses Stream 32 VI2's exact positioned read, file identity check and bounded offset iterator. The historical VI2 reader remains bound to its three signed ranges and its completed execution. December 14 MOSUM provides a separate precedent for exact NPY headers and a prefix-only calendar. Its reproduced kernel trace matched the declared value ranges, and its global trace audit retained `TRACE_INVALID`. Both historical authorizations retain their original scope. [VI2 audit](../../prompts/AUDIT-stream-32-native-pre2020.md) [MOSUM trace audit](../../results/exploratory-native-mosum-20261214/reproduction/TRACE_AUDIT.json)

The proposed contract is a 6,738 × 239 column-major float64 panel with a 128-byte NPY 1.0 header. A separate little-endian daily calendar has 6,738 entries and an allowed 5,031-row prefix through 2019-12-31. The published VI2 date-only calendar confirms the index and date bounds below. Each range excludes the first return of its nominal block because that return depends on the preceding close.

| Role | Value rows, zero-based half-open | Recorded dates of those rows |
|---|---|---|
| TRAIN | [1822,2571) | 2007-04-04 to 2010-03-24 |
| DEV | [3276,3525) | 2013-01-11 to 2014-01-07 |
| NORM | [3591,4025) | 2014-04-14 to 2015-12-31 |
| CAL 1 | [4091,4271) | 2016-04-08 to 2016-12-21 |
| CAL 2 | [4337,4517) | 2017-03-30 to 2017-12-13 |
| HOLD | [4594,4774) | 2018-04-09 to 2018-12-21 |
| Sensitivity background | [4840,5020) | 2019-04-01 to 2019-12-13 |

These are two 180-session CAL blocks, one 180-session HOLD block and one 180-session sensitivity background. Calendar separation gives limited exposure and establishes no independent known-null sample. D3 consists of selected long-history current constituents. Any future chronological replay would measure observed alarm burden. Paired injections would measure sensitivity on those particular historical backgrounds. F28-I02 illustrates why transporting a threshold across temporal laws requires a separate check. [F28-I02](dec28_ia_f28_i02.md)

## Physical qualification on synthetic files

The 56 focused tests cover malformed headers, shape, dtype, order, file length, fingerprints, calendar and role boundaries, links, short reads and poisoned gaps and suffixes. They intercept the requests actually passed to the positioned-read syscall. An independent `strace` run matched the ordered offsets for the two calendar requests, the panel header, and all 1,673 panel-value requests totaling 4,114,624 bytes. No request fell outside the synthetic role allowlist. [Fixture reader](../../tools/ops/fin_ready_d3_fixture.py) [Opus tests](../../tests/test_fin_ready_d3_fixture.py)

## Researcher checklist before any native admission

| Prerequisite | State | Evidence or action required |
|---|---|---|
| Provider/source use | Unverified | Identify the applicable dated terms or agreement, the covered source, and the researcher or institution covered. The terms must cover retained pre-2020 data for local research and the intended derived analysis. Existing documented terms suffice if they cover that use. |
| Researcher execution authority | Absent for this design | Provide an explicit experiment authorization naming the source and plan identities, IA, date and row limits, access and resource bounds, and permitted outputs. |
| Production reader compatibility | Synthetic scope verified | Reconcile the actual approved header, date prefix, ordered asset map, source identity and role plan through a separately reviewed admission and trace policy before opening values. |
| Host/schema and publication | Partial metadata, scope unverified | Confirm IA source custody, adjusted-price and missingness conventions, and permitted aggregate disclosure. Establish L4 access independently if ever needed. Keep agreements and sensitive evidence local and share only approved summaries and non-sensitive references. |

Native execution, post-2019 access, EUROFIDAI, live feeds, downloads and native cross-host copies remain outside this amendment. The L4 handoff contains the report and its metadata. It grants no data access.
