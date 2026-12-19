# IA real-data transfer close

## Context

Exploratory branch created from the remote IA evidence tip cb47754f4705949bba67740a14d91d387216c72d. First public transfer published at 1a93c6010f74e66f0ca3b760857652c43f64f02b.

## Validated Results

HAPT, PAMAP2 Protocol and HAI 22.04 native adapters and held-out comparisons. HAPT 106 CAL and 87 HOLD quiet blocks, 89 eligible transitions at 2 s and 108 at 5 s. PAMAP2 194 quiet HOLD blocks and 8 eligible activity onsets at 5 s. HAI 4,136 quiet HOLD blocks and 58 eligible controlled-event onsets at 60 s. Financial bridge pilots completed for F1, F2 and public contiguous D1.

| Aggregate | Rows | SHA-256 |
|---|---:|---|
| metrics.csv | 309 | c68762ff38af96c51e5dfaf850c167f806142e5bc5e9bd0b73685f62c67ced8e |
| risk.csv | 103 | c16f032f193c45af93eae150fce58667720e2b4a08d57f2611d6423759fb56bd |
| financial_metrics.csv | 624 | 7d1e105aace921fc6fd10f053d37eda1357e96af87a647c6f17407a7c17fe2cd |

## Errors and Dead Ends

Owner callback probe wrote its receipt and enqueued metadata. The daemon rejected the resume request because the owner thread had an active writer. All three delegated reviews completed and were consumed using local terminal receipts.

## Current State

All three public adapters ready and science closed. Exact commands and provenance are in TRANSFER_JEPA.md. Aggregate CSVs and a risk-recall figure accompany the report.

## Vigilance Points

Subject, window and recording dependence limits quiet risk comparisons. HAPT annotations have one-sample indexing uncertainty. PAMAP2 scored EVAL exposure is 1,274 of 4,165 seconds. HAI transfer is retrospective by file. Public D1 FULL triggered on 48/48 overlapping HOLD windows.

## Recommendations

Use the published role and time schema with a common detector and matched dimension for the L4 representation comparison.
