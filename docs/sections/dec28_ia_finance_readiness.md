# FIN-READY | Historical finance access decision

**FINANCE_TRANSFER_BLOCKED.** The metadata audit found all three candidate panels on IA. None meets the joint source-rights and period-bounded-reader gate for the amended pilot. The work used provenance records, admitted source contracts, calendar summaries and file metadata. Native observation values were untouched. [Access manifest](../manifests/FINANCE_ACCESS_MANIFEST.json)

| Source | Evidence reviewed | Blocking condition |
|---|---|---|
| D1 ETF-4 | Article B pins derived daily FirstRate records and describes their use for reproducibility. The historical inventory slices the arrays at 2020-01-01. | No positive source-specific grant was found for this use. The inventory reader maps the full input before slicing and lacks a verified physical value boundary. |
| D2 US-97 | The Article B manifest identifies the R15 log-return panel and its 97 surviving equities. | No positive source-specific grant was found. The ordinary reader loads the full array and no qualified bounded reader was found. |
| D3 K239 | Stream 32 VI2 used a signed, isolated positioned reader with a dated limit and exactly three permitted spans. The universe uses current constituents with long histories. | The signed decision covers one completed historical realization. Its reader is pinned to that layout and those spans. No positive grant and compatible qualified reader were found for the new role split and recipe. |

These are readiness findings from the local records. The manifest preserves the distinction between historical permissions, data provenance and publication rights. Local existence, a repository checksum or a date filter alone supplies neither a grant to run this pilot nor independent time exposure.

## Historical D1 exposure

| Historical role | Dated span | Complete observations | Disjoint 375-session epochs | Overlapping candidate starts |
|---|---|---:|---:|---:|
| FIT | 2008-01-02 to 2012-12-31 | 1,255 | 3 | 824 |
| CAL | 2013-04-08 to 2015-12-31 | 691 | 1 | 317 |
| HOLD | 2016-04-07 to 2017-12-29 | 438 | 1 | 64 |
| ALT background | 2018-04-06 to 2019-12-31 | 438 | 1 | 64 |

Those counts come from the published exposure inventory. CAL, HOLD and ALT background starts already include the historical 65-session embargo. The 375-session counts are calendar capacity, with no claim of independence. Realized background changes, serial dependence and contemporaneous asset dependence limit inference. The old D3 VI2 audit similarly records a single 250-session evaluation epoch and a 188-session remainder, with no labeled rupture denominator. Its reported foreground and historical scope remain with that experiment. [D1 exposure](../../results/pca_audit_next_20261220T215208Z/EXPOSURE.csv) [D3 audit](../../prompts/AUDIT-stream-32-native-pre2020.md)

## Conditional historical protocol

If a later lawful gate is positively satisfied, the proposed D1 task is alert-only LOCATION monitoring of daily multivariate returns. The manifest records distinct TRAIN, DEV, NORM, CAL and HOLD calendar roles and a separate sensitivity background. Within a role, require two valid adjacent closes for a return and use a causal reference of at most 64 earlier returns from the same epoch. The first 64 usable rows establish reference state. Published embargo start dates already incorporate the separation. A four-coordinate analytical baseline uses causal centering and fixed identity or diagonal Page scoring. Any representation must use its actual declared input width and eligible training data.

The chronological track would tabulate alarm burden per observed exposure, clustered alarms, data refusals and reference refreshes. The separate sensitivity track would pair each eligible background and its injected twin on the same calendar. Freeze direction, onset and duration before the evaluation and derive shift amplitude from TRAIN or NORM. Preserve prealarms, first alarms before offset, late hits and misses. These tracks give historical feasibility and conditional injection sensitivity, respectively. Known-null FPR, population risk, and causal changes in conditional labels require additional evidence.

## Prospective shadow specification

Track eligible sessions, alert counts and cluster size per calendar period, delivery delay, reference age, data refusals, compute failures and restart gaps. A dated alarm is an observation for research review. Reject malformed or late timestamps, schema or constituent-order changes, missing support, nonfinite returns and inconsistent corporate-action flags before scoring. A rejection locks out scoring for that input and records the reason.

Freeze score and reference rules outside evaluation. If a data gap forces a restart, require a complete causal warm-up before the next alert and log the excluded exposure. Count every reset and any reference refresh in the workload. Halt shadow scoring on schema drift, integrity failures or unresolved alert-burden excursions against acceptance limits frozen independently. Restore the last reviewed configuration only after the underlying data issue is reconciled, with the intervening interval explicitly missing. Prospective data permission and adequate time exposure are prerequisites for executing this specification.

**DATA_READY** is blocked. **HISTORICAL_REPLAY**, **SEMISYNTHETIC_SENSITIVITY** and **SHADOW_NOT_RUN** record no execution under this amendment. The L4 handoff consists of this report, the manifest and the cited aggregate exposure. Neural transfer remains unavailable.
