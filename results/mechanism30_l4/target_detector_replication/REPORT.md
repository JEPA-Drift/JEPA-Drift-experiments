# Independent nonlinear teacher-target detector replications

Two independently seeded nonlinear cells completed before the 2026-12-30 14:30 UTC evidence freeze. Each cell used two matched 1,280-update fits, an identical 375-tick clock, and a single composite cut per arm. Each cut was the larger of the two condition-specific calibration cuts. The excluded timing cell selected the complete AIM tier before the production cell ran. Per condition and cell, the tier used 2,048 CAL trajectories, 4,096 HOLD pairs and 256 ALT pairs.

The primary comparison is TARGET_ONLY minus FULL_ROW on capped loss L125 under private scale ×2 (X2). CLEAN is the companion. L64 is secondary and is recorded in [READINGS.json](READINGS.json).

| Cell | Condition | L125 difference | Paired 95% interval | HOLD risks TARGET_ONLY / FULL_ROW | Tango 90% interval, percentage points |
|---|---|---:|---|---|---|
| Original | X2 | −17.72 | [−22.58, −12.86] | 4.86% / 4.76% | [−0.63, 0.82] |
| Original | CLEAN | −11.34 | [−15.67, −7.01] | 3.93% / 3.34% | [−0.04, 1.22] |
| Replication 1 | X2 | −30.18 | [−35.05, −25.30] | 4.35% / 3.78% | [−0.10, 1.23] |
| Replication 1 | CLEAN | −26.70 | [−31.53, −21.88] | 3.30% / 4.83% | [−2.18, −0.91] |
| Replication 2 | X2 | −14.30 | [−18.69, −9.92] | 3.91% / 3.52% | [−0.18, 0.96] |
| Replication 2 | CLEAN | −15.13 | [−19.45, −10.81] | 4.03% / 2.27% | [1.25, 2.29] |

The asymptotic pointwise Tango interval must lie strictly inside ±1 percentage point in both strata to establish the matched-risk criterion. Neither replication clears that criterion. The second replication clears it in X2 and shows a risk difference beyond the margin in CLEAN. The original cell also clears it in X2 only. The loss differences describe the separate cells, conditional on their paired fits and realized cuts. They support no matched-risk ordering.

The released aggregates include the two pre-outcome lock digests, independently reserved role streams, the measured tier projections, recomputed composite cuts, and the changed and same-innovation twin outcome partitions. The two cells are reported separately and support no claim about between-world uncertainty or field performance.
