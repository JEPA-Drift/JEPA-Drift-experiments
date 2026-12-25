# Evidence export

The frozen manifest selects 14 evidence entries for the campaign. The export contains 20 numeric cells from nine published aggregate tables and three nonnumeric markers. The numeric entries are exploratory synthetic results. Each cell traces to a table path relative to this results directory, its SHA-256, a unique row key and the named metric. The source cell is preserved verbatim. Intervals, attained risks and study context are carried over where requested and available in the source row. `DECLARED:` fields record context supplied by the manifest. [Requests](w1_evidence/REQUESTS.json) [Evidence CSV](w1_evidence/EVIDENCE.csv) [Exporter](../../experiments/ia_day_evidence_export.py)

The I1 exact-identity marker links to the finite-prior information decomposition. The P4 unresolved-mechanism marker records that the Gaussian, Student and GARCH comparison leaves the individual contribution of marginal tails and volatility dependence open. Numeric operating-point entries retain their attained-risk context, including comparisons made at common nominal alpha with different achieved risks. [I1 report](INFORMATION_REPORT.md#information-after-125-post-change-observations) [P4 report](TAIL_REPORT.md)

The 19 exporter tests passed after the W1 corrections. An independent check matched each numeric cell and digest to its source. Re-exporting the frozen manifest reproduced the candidate CSV byte for byte. Its SHA-256 is `3a114f77099bac24a2523790d0c07e80916e238ee50451824eb9efb95b8dd9c0`.

## Native evidence

The authorized VI.2 fixture was absent when the bounded metadata reader checked availability at 03:30 UTC on 25 December 2026. The export records `NATIVE_UNAVAILABLE`. No native returns were opened.
