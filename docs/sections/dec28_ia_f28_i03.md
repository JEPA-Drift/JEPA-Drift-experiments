# F28-I03 | C15 RMS and Schur on two fresh frames

Physical RMS improved useful recall for the 64-day CLEAN and SYNCHRONOUS126 episodes in both Gaussian frames. Absolute recall stayed low, with at most 18 useful first alarms among 256 signed paths. Adding estimated Schur produced no extra useful hits in Frame 1 and at most three in any Frame 2 cell. The two frames support a limited RMS effect in these settings and give little evidence for incremental Schur benefit.

## Frozen design and null risk

The four scorers are the unchanged C15 factorial arms. Both fresh Gaussian K20 frames use one 4,096-day FIT center and static map each. The two frames share the prespecified spectrum and market axis, with distinct residual axes, FITs, shift vectors and role keys. Physical RMS uses only the preceding 32 days with FIT mean-square padding. Each Schur covariance freezes after observing its own transformed days 1–64. In START, that prefix includes nuisance already present on day 1. Scoring starts on day 65.

Each arm and frame uses the strict maximum of the schedule-specific rank-488 cutoffs from 512 CAL bases. BROAD5 covers CLEAN, START and the nuisance steps on days 96, 126 and 158. C15_SUBSET3 uses the same CAL paths and scores with only the three step schedules. START binds BROAD5 for both RMS-off arms and raises their cutoffs by 0.747 in Frame 1 and 0.553 in Frame 2. RMS-on cutoffs are identical across scopes. BEFORE and AFTER bind jointly in Frame 1 and BEFORE binds in Frame 2.

| Frame | BROAD5 maximum HOLD risk | C15_SUBSET3 maximum over all tested schedules | START RMS-off under BROAD5 / C15_SUBSET3 | START RMS-on under either scope |
|---|---:|---:|---:|---:|
| 1 | 65/1,024 | 73/1,024 | 65 / 73 | 19 |
| 2 | 49/1,024 | 55/1,024 | 49 / 55 | 15 |

C15_SUBSET3 excludes START from its calibration scope. The reported maxima include it as a stress check. The observed START rate under BROAD5 in Frame 1 was 6.35%. These are empirical frozen-cutoff risks at a nominal α of 0.05. CLEAN has zero HOLD crossings for the RMS-off arms on both frames, compared with 23 and 20 crossings for the RMS-on arms. Gains at that operating point therefore come with higher observed CLEAN risk. HOLD also retains the prealarms, Wilson intervals and counts within each detection window.

## Bounded shifts and paired effects

Each frame uses half the prespecified strong C15 MIXED shift vector from day 126, through day 157 or 189. Both durations use the same innovations and signed shifts before the first offset. Each sign has 128 paths, with 256 signed paths over 128 paired bases in each row. Any first hit before onset is a prealarm. Useful loss is inclusive delay, and every other path receives its episode duration as the loss cap. Conditional delay is computed on useful hits. No path had a different first hit before the first offset across the two durations.

| Frame | Schedule | Days | RMS off, Schur off | RMS off, Schur on | RMS on, Schur off | RMS on, Schur on |
|---|---|---:|---:|---:|---:|---:|
| 1 | CLEAN | 32 | 0 | 0 | 2 | 2 |
| 1 | CLEAN | 64 | 0 | 0 | 11 | 11 |
| 1 | START | 32 | 2 | 2 | 2 | 2 |
| 1 | START | 64 | 4 | 4 | 4 | 4 |
| 1 | SYNCHRONOUS126 | 32 | 1 | 1 | 6 | 6 |
| 1 | SYNCHRONOUS126 | 64 | 4 | 4 | 18 | 18 |
| 2 | CLEAN | 32 | 0 | 0 | 3 | 3 |
| 2 | CLEAN | 64 | 0 | 0 | 14 | 15 |
| 2 | START | 32 | 2 | 2 | 2 | 2 |
| 2 | START | 64 | 2 | 2 | 4 | 7 |
| 2 | SYNCHRONOUS126 | 32 | 0 | 0 | 8 | 8 |
| 2 | SYNCHRONOUS126 | 64 | 0 | 0 | 17 | 17 |

Entries are useful first hits out of 256 under BROAD5. Changing calibration scope left every useful count equal in this pilot. Under BROAD5, ALT prealarms reached 6/256 in Frame 1 START for the RMS-off arms, versus 2/256 with RMS. Frame 2 had at most 2/256. The aggregate outcomes retain both signs, all first-hit classes, attained HOLD risk and both loss readings for every cell.

At 64 days with Schur off, RMS increased CLEAN recall by 4.30 and 5.47 percentage points in Frames 1 and 2, and SYNCHRONOUS126 recall by 5.47 and 6.64 points. The intervals in these four cells exclude zero in this exploratory analysis. Under START the improvement was zero and 0.78 points, with intervals including zero. The only nonzero Schur gains in useful recall with RMS on were in Frame 2 at 64 days. CLEAN gained 0.39 points (paired 95% interval −0.38 to 1.16) and START gained 1.17 points (−0.14 to 2.49). The Schur-by-RMS recall interactions equal those gains because Schur alone changed no useful hit counts. Factorial intervals average the two signs within each base and condition on the frame, FIT, direction and thresholds. They do not address generalization to other frames or directions.

## Retained shift

The mean delivered shift norm with RMS was 1.069–1.213 times the raw norm in static G0 units, where one unit is one whitened FIT standard deviation per day. The largest relative norm occurred under START, where the detection gain was weak. This norm tracks the size of the delivered shift. Conditional Gaussian KL, computed separately from generator truth, was equal for the raw and RMS streams on the same histories. It was 0.055786 nats/day in CLEAN and about 0.07244/0.07260 in the nuisance cells of Frames 1/2. Neither shift-norm changes nor nominally calibrated score comparisons establish an information gain.

The unchanged score and small absolute recall support retaining the result as a two-frame pilot. No extension to GARCH-t7 is selected from this result.

[Runner](../../experiments/dec28_ia_f28_i03.py) · [DEV profile](../../results/dec28_ia/f28_i03_rms_schur_profile/) · [Pilot tables](../../results/dec28_ia/f28_i03_rms_schur_pilot/)
