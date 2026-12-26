# I06 calibration tolerance ranks

## Context

The K20 pilot fixes DYNAMIC_G0 and crosses two FIT draws with two disjoint CAL panels. The first 512 epochs of each 1,024-epoch panel give the nested size comparison. Both FIT operators and all readings share 1,024 HOLD and 128 signed ALT bases per stratum from independent role streams. The two null strata are CLEAN and QUARTER_X2. The standard rank controls marginal false-alarm risk over CAL. Tolerance ranks allocate the failure probability equally across strata and take the largest cutoff.

## Validated Results

The unchanged Opus patch passed 34 scoped tests. All 21 scalar rows match the independent binomial calculation, including the two infeasible CAL256 tolerance ranks at nominal 1%. The worker exited 0 with 72 cutoff, 144 HOLD, 144 ALT and 192 paired rows verified.

The observed maximum stratum HOLD risk exceeded nominal in 15 of 24 standard cells and 0 of 48 tolerance cells. These are counts of dependent cells. At nominal 1% with CAL512, maximum-stratum HOLD counts ranged from 7 to 11 per 1,024 under the standard rank and from 0 to 1 under delta .05. At CAL1024 the corresponding ranges were 10 to 18 and 6 to 9.

At nominal 1%, delta .05 reduced useful recall by 26.56 to 37.89 percentage points on CLEAN and 25.39 to 33.98 on QUARTER_X2 with CAL512. The CAL1024 reductions ranged from 5.47 to 11.72 and 3.52 to 11.33 points. Each range spans the four crossed FIT/CAL cells. At nominal 5% and CAL1024, the capped-loss increases ranged from 1.96 to 3.02 days on CLEAN and 2.74 to 4.46 on QUARTER_X2.

| Output | SHA-256 |
|---|---|
| DESIGN.json | `bff8af093ee9f6edd35605e898aa7fc346f69032d57c1dee8d4248ef10442e77` |
| RANKS.csv | `2569f8721d4d0263c8dfedecb6837914c0262a53fc6f74e72142157e475802e1` |
| CALIBRATION.csv | `011ac526cef6507c55aece630683bc056c3d43471c52623b5678692ed31ab404` |
| HOLD.csv | `56146333189809a3804d746bb85943c6b213f6d32d7ffb34a182a5e4e269878c` |
| OUTCOMES.csv | `5b33c49d3b8c32f8440a276be8057dd207fbe9cab4c24333df9b16ae986495b2` |
| PAIRED.csv | `77b63eb2d2f136f75d90d74918156f1f099337e6964ed9c0304eda26cc02466f` |

## Errors and Dead Ends

At CAL256 and nominal 1%, the sample maximum exceeds both Bonferroni tail allocations in the continuous reference. Infinity records an infeasible tolerance rank. The pilot scored the prespecified CAL512 and CAL1024 panels.

## Current State

The Opus patch SHA-256 is `9d28bd767f25b134ba99410c364751610218c43675be759287ec9e787976fcc5`. The output tables map to `experiments/dec26_ia_i06.py` and `results/dec26_ia/i06_tolerance_ranks_k20/`.

## Vigilance Points

The exact Beta law concerns each continuous stratum at its own rank. The composite uses a union bound, and the HOLD estimates condition on each frozen FIT/CAL cell. Crossed cells share HOLD and ALT, and sizes share CAL prefixes. Power contrasts compare attained risks that differ. Ranges across cells are descriptive.

## Recommendations

Use fresh crossed FIT/CAL panels in I07 to describe calibration-conditional variation and quantify the power cost with the same detector.
