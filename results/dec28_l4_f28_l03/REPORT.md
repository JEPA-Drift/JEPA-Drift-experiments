# F28-L03 — Short-episode DEV qualification

F28-L03 checks whether odd codes help detect a location episode before it ends. The W101 trial uses seven representation arms and nine representation–detector tracks. Diagonal Page is evaluated for all seven arms. The adjacent-window detector is included for raw and odd JEPA8. The 4- and 8-dimensional PCA arms remain explicitly dimension-unmatched. Both detectors follow the common 375-tick horizon and no monitor restarts at the target onset. The first score tick is 65.

| Qualification | Audited scope |
|---|---|
| Independent DEV roles | 32 NORM bases, 40 ranking bases, eight null-audit bases, and four episode bases. The production CAL, HOLD and ALT roles were reserved and stayed closed. |
| Separate endpoints | 18 composite cutoffs over nine tracks and two endpoints, reproduced from sorted maxima. The primary endpoint ranks a prespecified positive orientation. The historical secondary endpoint ranks the larger score across the two signs of each base and reports paired-sign outcomes. |
| Causality | Re-encoded all twelve DEV episode cells and both null twins. Reproduced their input and code digests, and exact score prefixes up to the first changed row. The nuisance starts at tick 126 for targets at both onsets. |
| Outcomes | Reproduced 36 DEV null risk cells, 216 arm rows and 672 paired-contrast rows. The strict first-hit partitions distinguish prealarms, detections from onset through the last changed tick, late hits and misses. |

The primary durations are 32 and 64 ticks. A 125-tick diagnostic is included at both fixed onsets, 126 and 189. Useful loss charges the full cap of 125 ticks to a valid path without a before-offset detection. The separate historical B15 capped delay remains available. The conditional delay averages useful hits within each base. The 17.07-second L4 run and independent score replay qualify the implementation only. The small DEV cohorts supply no operational risk or power estimate.

The [contract](CONTRACT.json) has content SHA-256 `4cb346154165271dcfa1adaf6417f3aeec60f3387a0a775ad4a7893f400c4bf4` and file SHA-256 `d97026b5d2f33ae63cbb297a8b06115f156978851312e27dc243f974de592a8d`. The [DEV receipt](DEV.json) and [DEV table](DEV.csv) have file SHA-256 `524bd7dcef0c1e1251a8f4664eeb42a77a2a6c13c1b7d0f677223460d516ad72` and `73c65e4834be304cebb19e23bb915f080f32bbe3c4110010e0c64c8ef116b2d7`. The [source](../../experiments/dec27_l4_f28_l03.py) is pinned at `3bac8675ec9e3f1f0428b546f6fec714349f0bfe`. Per-path arrays and weights remain local.
