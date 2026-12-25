# Published ocd under finite-epoch calibration

## K20 Gaussian factor pilot

At nominal 5% in `RAW_FIXED`, ocd produced 4/128 useful detections compared with 16/128 for raw LR-JS and 93/128 for physical RMS LR-JS. The three scaled-stratum HOLD counts were 8, 9 and 6 out of 256, respectively. Relative to the two LR-JS bridges, ocd's paired capped loss increased by 3.08 days [0.92, 5.24] and 35.65 days [29.112, 42.185], respectively. These are pointwise intervals over 64 independent bases after sign averaging, conditional on one FIT, NORM and CAL. The comparison is at common nominal alpha with observed risks reported separately. [Outcomes](d1_gaussian_k20/OUTCOMES.csv) [Paired contrasts](d1_gaussian_k20/PAIRED.csv)

| Arm | HOLD CLEAN /256 | HOLD perturbation /256 | ALT early / useful / late / absent | Conditional useful delay | Capped loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw LR-JS | 0 | 9 | 0 / 16 / 50 / 62 | 91.56 | 120.82 |
| Physical RMS LR-JS | 4 | 6 | 0 / 93 / 34 / 1 | 74.42 | 88.25 |
| ocd | 0 | 8 | 0 / 4 / 78 / 46 | 89.75 | 123.90 |

Conditional delay uses only useful alarms. The early, useful, late and absent counts distinguish the endpoint tradeoffs. The ocd comparison here concerns a fitted K20 factor geometry and the stated nuisance. Identity and support-aligned geometries are separate comparisons. [HOLD](d1_gaussian_k20/HOLD.csv) [Outcomes](d1_gaussian_k20/OUTCOMES.csv)

## Calibration and exposure

The runner uses the published Algorithm 1 diagonal and two off-diagonal components. Beta is fixed at sqrt(2 × 0.05) in population-whitened reference units. The component scales are the largest stratum medians of their epoch maxima on 64 independent NORM bases per stratum. The detector takes their scaled maximum. An independent 128-base CAL stratum pair supplies one strict cutoff per arm at 1%, 2.5% and 5%. The theoretical patience levels remain diagnostic. The same 256 HOLD bases per stratum and 64 coupled ALT bases per scenario reach all arms. The RNG seed is distinct from P2. [Primary algorithm](https://academic.oup.com/jrsssb/article/84/1/234/7056123) [Design](d1_gaussian_k20/DESIGN.json) [NORM](d1_gaussian_k20/NORM.csv) [Calibration](d1_gaussian_k20/CALIBRATION.csv)

All arms start accumulated evidence at day 65, with target onset day 126 and useful days 126–250. The LR-JS bridges use days 1–64 for earlier-row direction estimates and divisors. The ocd recursion starts on day 65. K20 projected 15.09 seconds before NORM and recorded 14.78 seconds over source preparation and scoring. That profile qualified the K97 resource check. The wide run independently checks its projected budget before opening its NORM cohort. [Runner](../../experiments/ia_day_ocd_run.py) [Profile](d1_gaussian_k20/PROFILE.csv) [Cost](d1_gaussian_k20/COST.csv)
