# R29-L07 fixed tangent comparison on two new worlds

The locked design uses W151 and W152, one I0 fixed-recipe linear fit per world, and the same positive mean episode at ticks 126–189. The JEPA8 tangent uses the derivative of the same frozen encoder and readout at the independently estimated FIT1024 center. The diagonal LR-JS Page detector uses each arm's own frozen normalization and strict composite CAL cut at nominal 0.05. Each world and condition uses 2,048 CAL, 4,096 HOLD and 256 ALT bases. CAL is sealed before HOLD and ALT.

## Primary and companion comparisons

Counts are tangent / odd. Useful hits and prealarms use 256 ALT bases. HOLD columns count alarms out of 4,096 per condition. A useful alarm contributes delay from onset, and every other path contributes 125 ticks. The contrast is tangent minus odd with pointwise paired 95% intervals over the bases within each world.

| World | Condition | Useful hits | Prealarms | Useful-loss contrast (ticks) | CLEAN HOLD | X2 HOLD | Maximum HOLD |
|---|---|---:|---:|---:|---:|---:|---:|
| W151 | **X2 primary** | 97 / 178 | 1 / 0 | +26.50 [21.98, 31.02] | 192 / 114 | 183 / 187 | 192 / 187 |
| W152 | **X2 primary** | 218 / 185 | 2 / 2 | −13.04 [−16.86, −9.23] | 197 / 146 | 195 / 227 | 197 / 227 |
| W151 | CLEAN companion | 98 / 174 | 1 / 0 | +25.26 [20.69, 29.82] | 192 / 114 | 183 / 187 | 192 / 187 |
| W152 | CLEAN companion | 218 / 156 | 2 / 2 | −23.69 [−28.00, −19.39] | 197 / 146 | 195 / 227 | 197 / 227 |

Tangent JEPA8 has higher useful loss in W151 and lower useful loss in W152, in both conditions. This inversion occurs under the same protocol and the separately realized fits and calibrations. In X2 the tangent has fewer observed HOLD alarms than the odd arm in both worlds. In CLEAN it has more. The contrast is conditional on each fit and CAL, and the attained differences leave the equal-population-risk ordering unresolved. The worlds supply two distinct readings without a pooled effect or world-level interval.

In X2, odd reconstruction8 / shuffled-target JEPA8 / frozen-random8 produce 168 / 179 / 150 before-offset detections in W151 and 123 / 158 / 141 in W152. Their X2 HOLD alarms are 225 / 185 / 184 and 194 / 204 / 179, respectively. Raw PCA4 is dimension-unmatched. It produces 219 and 221 useful hits in both conditions of W151 and W152, at 168 and 212 HOLD alarms per condition. All raw and odd controls remain in the tables, along with late hits, misses, conditional delays and episode-capped loss.

## Cost and lineage

Median code generation per 1,024 rows takes 22.42 ms for odd JEPA8 and 0.0897 ms for tangent JEPA8 in W151, and 22.35 ms and 0.0942 ms in W152. Odd uses two frozen encoder passes on the GPU including transfer. The CPU tangent uses 512 multiply-adds per row after the Jacobian fit. The final jobs take 554.45 and 555.61 seconds wall time.

Each audit matched the pinned fit and DEV receipt, 12 CAL ranks, 24 HOLD cells, 24 ALT partitions, 48 saved score paths and both paired loss contrasts. The lock pins the same 38 code files across worlds. The W151 final checkout is `0cca896a854f6801aa41da4554ac721aac8dd6f4`. The W152 final checkout is `745c0b20cd0aae481a4485807db7af7c345b50d6`, which also contains the independent R29-L10 publication. Private checkpoints and score paths stay local. [Protocol lock](LOCK.json), [W151 run](w151/RUN.json), [W151 ALT](w151/ALT.csv), [W151 HOLD](w151/HOLD.csv), [W152 run](w152/RUN.json), [W152 ALT](w152/ALT.csv) and [W152 HOLD](w152/HOLD.csv).
