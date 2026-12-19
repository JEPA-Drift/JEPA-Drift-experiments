# IA risk and exposure adapter checkpoint

## Context

Exploratory IA branch from `9eaafdd95cc3788d701523cb360339d9a8f39c6f`. L4 reference `a4ba735d5ff1c868dc3f5fe2acf759948be55b4d`. Deadline 2026-12-20 10:43 UTC.

## Validated Results

Claude I0 returned a complete proposal. The reviewed implementation passed 22 targeted tests of causal support, matching, exact CAL ranks and inherited contracts. The public baseline batch passed 13 tests and produced these aggregate file SHA-256 values.

| Output | SHA-256 |
|---|---|
| d1_baseline_risk_lag.csv | 997e08db02312b223520935e9d693a6847b6668d0842016b0bfd253716d180bc |
| d1_calendar_exposure.csv | d603b3306f1160315e854e306cab743cfd321f003b3abc2701dc860fba3bba29 |
| d1_role_year_moments.csv | baa8fd6d0be289898f154ecf577ffb2e01f918b6fe5b0fdf1e0e3c1331aaca32 |
| pamap2_baseline_exposure.csv | 439f6001593d768a0b184bd9cd6cdaff0f7c38f8c672f722a6d673caec422d04 |
| pamap2_baseline_missing_channels.csv | 86352d508eea981dbc72e2b5b66762dab3bb656f82a15c1ae268806349f512c4 |

## Errors and Dead Ends

The idle callback and single delayed retry encountered the active-writer refusal. Durable receipts provide manual recovery.

## Current State

Public evaluator and baseline runner are ready for branch transfer. The sensor study runner is prepared for HAPT and HAI. The I1 brief covers matched support and FIT-only feature policy selection.

## Vigilance Points

Quiet block occupancy, emitted quiet alarms and elapsed alarm burden are distinct measures. D1 HOLD has one disjoint 375-session interval.

## Recommendations

Compare HAPT and HAI achieved quiet risk, coverage-aware delay and count-preserving timing references before interpreting event recall gains. Report PAMAP2 common-support and all-annotated endpoints together.
