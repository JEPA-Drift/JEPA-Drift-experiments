# Fixed-geometry physical RMS under nuisance transport

## K97 Gaussian results

At nominal 5%, adding physical RMS at G0 reduced capped loss by 10.59 days in the fresh quarter-x2 anchor, 6.31 days with one coordinate doubled at a hidden time, and 23.41 days when a quarter of coordinates were halved. In the compound all-coordinate x1.5 stress already active on day 1, the estimate was +1.21 days with a pointwise interval spanning zero. The one-coordinate and all-coordinate configurations also change timing. The quarter-x0.5 comparison changes only the factor relative to the anchor. [Design](p3_gaussian_k97/DESIGN.json) [Paired contrasts](p3_gaussian_k97/PAIRED.csv)

| Nuisance | Capped loss change, days [95% interval] | Useful hits /128 static→RMS | CLEAN alarms /256 | Nuisance alarms /256 |
| --- | ---: | ---: | ---: | ---: |
| Quarter ×2, day 126 | −10.59 [−15.92, −5.27] | 4→34 | 0→5 | 8→13 |
| One ×2, hidden day | −6.31 [−10.16, −2.46] | 35→45 | 0→8 | 5→8 |
| All ×1.5, day 1 | +1.21 [−1.06, +3.48] | 13→8 | 0→8 | 6→7 |
| Quarter ×0.5, day 126 | −23.41 [−27.70, −19.13] | 42→106 | 8→8 | 10→10 |

For quarter ×0.5 the mean delay among useful detections moved from 93.76 to 84.35 days, while late detections moved from 78 to 22 and misses from 8 to 0. For one coordinate at a hidden day the corresponding useful delays were 98.26 and 86.24 days. The counts come from coupled signed paths. Intervals use 64 independent bases after averaging their two signs, with design effect one at the base level. Identical HOLD counts in the contraction cell are sample observations. [HOLD](p3_gaussian_k97/HOLD.csv) [Paired HOLD](p3_gaussian_k97/HOLD_PAIRED.csv) [Outcomes](p3_gaussian_k97/OUTCOMES.csv)

## Access and design limits

Each arm and cell is calibrated independently at a strict path-max cutoff using the larger of CLEAN and nuisance thresholds from 128 CAL bases per stratum. Both arms share the same fresh base paths and the same G0 and LR-JS bank. HOLD uses 256 fresh bases per stratum. Methods receive canonical observations and their frozen FIT. Nuisance support, timing and shift information stay on the generator side. The private file with 15,360 first-hit records remains local. [Runner](../../experiments/ia_day_nuisance.py) [Calibration](p3_gaussian_k97/CALIBRATION.csv)

The hidden onset ranges from days 65 to 250, with 32.8% of its bases active before the target. In canonical units, the mean share of target energy on nuisance coordinates is 0.00945 for one coordinate and 0.24502 for a quarter. The quarter x0.5 world raises mean cumulative exact Gaussian J in the useful window from 23.50 to 50.67 relative to the quarter x2 anchor under the same raw shift. The paired arm contrasts hold the data law fixed within each cell. The contrasts across cells also reflect their different information and attained risks. [Overlap](p3_gaussian_k97/OVERLAP.csv) [Daily J](p3_gaussian_k97/DAILY_J.csv) [Cell contrasts](p3_gaussian_k97/CELL_CONTRASTS.csv)

The results support carrying the fixed-G0 RMS comparison into the heavy-tail and volatility-dependence study. The all-coordinate day-1 result constrains the claim to the tested nuisance worlds and leaves amplitude, support, and timing attribution open for that compound cell.
