# P0 local replay

`JEPA_COND_DEV_20261218` · `EXPLORATORY_NOT_CONFIRMATORY` · `FINAL_GO_ABSENT`

The historical and development worktrees both resolved to `09bbcfb0ad24bb2c8adb54767673c3206d63d1da`. The audit used read-only access to the historical worktree, existing synthetic archives and saved weights. The replay script computed each statistic independently of the historical report generator. It reproduced 392 calibration thresholds from complete scanner maxima across 30 archives, 576 Gaussian and 5,784 financial detection rows, and 18,156 paired rows. It verified 58 distinct checkpoints against their registered fit specifications and model dimensions. [Replay script](../../../experiments/jepa_cond/p0_replay.py) · [Checks and SHA-256 manifest](../../../results/jepa_cond/JEPA_COND_DEV_20261218/audit_checks.json)

The Gaussian scan replay used PCA_TOP and the archived L_ADD checkpoint on both panels. For each of CAL, HOLD and Gaussian F1 ALT, 128 path checks matched the archived maxima or first hits. An independent segment-sum implementation agreed with the historical CPU and L4 scanners. The largest absolute CPU–GPU score difference was `2.66e-15`.

## Historical Gaussian FINAL replay

| Method | RMST at 250 days | Gaussian F1 power |
| --- | ---: | ---: |
| RANDOM_WHITE20, four-map mean | 115.36865 | 93.4814% |
| PCA_SPREAD20 | 119.81812 | 90.5273% |
| PCA_TOP | 126.37280 | 6.9336% |
| L_ADD | 127.72974 | 10.8398% |
| RMLP_GATE_SIG | 129.69629 | 20.8984% |
| RANDOM_FULL, four-map mean | 145.60065 | 54.2969% |
| T_MEAN | 155.22729 | 46.3867% |

RMLP minus the four-map RANDOM_WHITE20 reference was +14.32764 days. The Gaussian F1 power from the first hits and the independent arithmetic JSON is 93.4814% for the random reference. The audit narrative prints 93.5181%. The paired HOLD risk differences and historical 95% intervals are in percentage points, conditional on the fitted objects and banks. [Paired contrast CSV](../../../results/jepa_cond/JEPA_COND_DEV_20261218/p0_final_random_contrasts.csv)

| Panel | Draw 0 difference [95% interval] | Four-map mean difference [95% interval] |
| --- | ---: | ---: |
| 0 | −0.1375 [−0.7684, +0.4934] | −0.1156 [−0.6260, +0.3948] |
| 1 | +0.0750 [−0.5630, +0.7130] | −0.1750 [−0.6900, +0.3400] |

## Historical financial weak cell

For `F1_SYNTH_PARAM`, panel 0, `DIFFUSE`, `J=.002`, the first-hit window was `[126,251)`. The paired statistical unit was one base with two signed paths. Each full HOLD risk and matched HOLD interval incidence used the same first-hit rule as the corresponding ALT arm. Capped loss used zero-based lag and charged 125 days to all paths without an eligible first hit. [Disjoint event categories and other cells](../../../results/jepa_cond/JEPA_COND_DEV_20261218/p0_event_categories.csv)

| Method | Capped loss | ALT recall | HOLD incidence in window | HOLD full risk |
| --- | ---: | ---: | ---: | ---: |
| PCA_TOP | 123.93958 | 1.9792% | 1.7500% | 4.6250% |
| RMLP_GATE_SIG, seed 101 | 124.31563 | 1.7708% | 2.3333% | 5.9167% |
| RMLP_GATE_SIG, seed 102 | 123.94896 | 1.9792% | 2.0833% | 4.9583% |

## Replay limits

The first-hit archives retain array order. The pinned source defines common trajectory batches for all arms, separate CAL/HOLD/ALT keys and interleaved financial sign order. The archived paired rows and sampled Gaussian paths corroborated array order. Serialized path identifiers, a prior binary hash manifest, financial per-day scores, and historical learning and information proxies are `NOT_REPLAYED`. The audit JSON identifies each local archive by its historical-worktree-relative path and SHA-256. The original named handover was absent from the review package and local worktrees searched.

The first attempt applied the deployed dimension to attention target anchors. These anchors use the token width. The corrected audit reads that width from the pinned architecture and passed. Both attempts remain in the local resource ledger.
