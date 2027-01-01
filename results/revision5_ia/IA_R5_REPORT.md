# IA revision 5 · Unknown onset and signed historical returns

The protocol, seed registry and scientific inputs were frozen for this isolated campaign. The previous IA benchmark stayed intact.

## C2 · Unknown onset under shared and independent scales

Under shared CAL1, C minus M in mean L125 was -2.53 days with a pointwise two-sided paired 95% t interval of [-3.02, -2.04] days across 4,096 alternative bases. This met the prespecified improvement criterion. The paired 90% Tango interval was [0.003, 0.382] pp across 32,768 held-out null bases. The one-sided exact 95% risk upper limits for C and M were 5.48% and 5.28%.

Law | Thresholds | ALT bases | HOLD bases | C−M L125 (days) | 95% paired interval | 90% risk interval | Risk match
--- | --- | --- | --- | --- | --- | --- | ---
shared | shared_cal1 | 4096 | 32768 | -2.53 | [-3.02, -2.04] | [0.003, 0.382] pp | met
shared | shared_cal2 | 4096 | 32768 | -2.54 | [-3.02, -2.06] | [-0.276, 0.104] pp | met
independent | independent_cal1 | 4096 | 32768 | 4.49 | [3.92, 5.06] | [-0.234, 0.179] pp | met
independent | independent_cal2 | 4096 | 32768 | 4.53 | [3.96, 5.10] | [-0.304, 0.109] pp | met
independent | shared_cal1 | 4096 | 32768 | 3.65 | [2.79, 4.50] | [13.528, 14.193] pp | not established

Under independent scales, transport of shared CAL1 yielded absolute null risks of 18.96% for C and 5.10% for M. After recalibration within the independent law, the risk criterion was met and mean loss for C remained higher. CAL2 used a different calibration sample and the same evaluation paths within each law.

The aggregate table retains four-way useful-hit counts for changed paths and their unchanged twins, paired intervals for L64, L125 and useful-hit differences, and first alarms on every day. It gives each threshold reading and its own risk. Intervals are pointwise.

## C3 · Delayed volatility increase

The reference and raised-volatility copies had identical first-alarm histories through day 80. The table shows held-out null results for the day-81 intervention. The counts in the two intervention columns use the same initial bases and the same day-81 risk set.

Policy | Arm | Initial bases | At risk on day 81 | Alarms by day 80 | Days 81–144 reference | Days 81–144 raised | Horizon risk reference | Horizon risk raised
--- | --- | --- | --- | --- | --- | --- | --- | ---
cal1 | M | 16384 | 16152 | 232 | 229 | 2324 | 4.79% | 19.04%
cal1 | C | 16384 | 16151 | 233 | 257 | 626 | 5.18% | 8.35%
cal1 | SM | 16384 | 16218 | 166 | 271 | 281 | 5.01% | 4.96%
cal1 | SC | 16384 | 16221 | 163 | 271 | 232 | 4.84% | 4.90%
cal1 | P | 16384 | 16216 | 168 | 274 | 261 | 4.94% | 5.01%
cal1 | G | 16384 | 16191 | 193 | 237 | 7193 | 4.88% | 47.75%
fixed20 | SM | 16384 | 16278 | 106 | 176 | 180 | 3.33% | 3.31%
fixed20 | SC | 16384 | 16277 | 107 | 175 | 156 | 3.19% | 3.25%
fixed20 | P | 16384 | 16277 | 107 | 177 | 162 | 3.23% | 3.19%
r4 | M | 16384 | 15580 | 804 | 3 | 4 | 4.93% | 4.93%
r4 | C | 16384 | 15602 | 782 | 3 | 3 | 4.79% | 4.79%
r4 | G | 16384 | 15569 | 815 | 6 | 62 | 5.01% | 5.37%

The table and CSV use first alarms. The CSV also records after-day-144 alarms, survivor denominators, daily at-risk counts and paired differences on original bases. The known-start R4 results are diagnostic and use their original thresholds. Unequal risk and reduced signal relative to volatility affect comparisons of later delays.

## C4 · Signed historical replay

The frozen US panel and PCA fit were verified locally. Each recorded result is conditional on randomization of the fixed pre-2020 histories. The same earlier signed calibration thresholds were transported to both later blocks. The 8,192 calibration paths used rank 409 and strict crossing, with ties retained. Each later block has 8,192 independent null randomizations and 2,048 changed bases with matched twins. The empirical reading has a chronological transport interpretation.

Block | Policy | Arm | Null alarms | Risk | 95% upper | Useful with injection | Useful without injection
--- | --- | --- | --- | --- | --- | --- | ---
2016–17 | cal1 | M | 1389/8192 | 16.96% | 17.65% | 1707/2048 | 0/2048
2016–17 | cal1 | C | 2267/8192 | 27.67% | 28.50% | 1495/2048 | 0/2048
2016–17 | cal1 | SM | 462/8192 | 5.64% | 6.08% | 2023/2048 | 33/2048
2016–17 | cal1 | SC | 424/8192 | 5.18% | 5.60% | 2016/2048 | 29/2048
2016–17 | cal1 | P | 429/8192 | 5.24% | 5.66% | 2018/2048 | 33/2048
2016–17 | cal1 | G | 1106/8192 | 13.50% | 14.14% | 1773/2048 | 0/2048
2016–17 | fixed20 | SM | 176/8192 | 2.15% | 2.43% | 2039/2048 | 13/2048
2016–17 | fixed20 | SC | 245/8192 | 2.99% | 3.32% | 2029/2048 | 20/2048
2016–17 | fixed20 | P | 202/8192 | 2.47% | 2.77% | 2034/2048 | 15/2048
2018–19 | cal1 | M | 977/8192 | 11.93% | 12.53% | 1816/2048 | 15/2048
2018–19 | cal1 | C | 1122/8192 | 13.70% | 14.34% | 1802/2048 | 21/2048
2018–19 | cal1 | SM | 514/8192 | 6.27% | 6.73% | 2015/2048 | 48/2048
2018–19 | cal1 | SC | 441/8192 | 5.38% | 5.81% | 2019/2048 | 44/2048
2018–19 | cal1 | P | 456/8192 | 5.57% | 6.00% | 2019/2048 | 49/2048
2018–19 | cal1 | G | 778/8192 | 9.50% | 10.05% | 1859/2048 | 0/2048
2018–19 | fixed20 | SM | 217/8192 | 2.65% | 2.96% | 2036/2048 | 30/2048
2018–19 | fixed20 | SC | 256/8192 | 3.12% | 3.46% | 2030/2048 | 26/2048
2018–19 | fixed20 | P | 238/8192 | 2.91% | 3.23% | 2032/2048 | 28/2048

An injection is a synthetic change in standardized coordinates. The randomization results do not characterize unsigned symmetry, native events or future-market risk.

## Review and provenance

The independent text review is recorded in `IA_R5_INDEPENDENT_REVIEW.md`. The production interpretation uses the upper endpoint of the two-sided 95% paired t interval. A day-250 alarm is useful only at onset day 187 in this design. The independent quadrature gives a null factor mean for C of 1.0710078621 under independent scales. The fixed protected threshold guarantees apply per arm under conditional sign symmetry.

Paired risk intervals use Tango (1998) and are asymptotic. Paired t intervals are approximate. Exact binomial limits use Clopper and Pearson (1934). The methods fragment, machine-readable aggregate table, figure and plan accompany this report.

Aggregate CSV SHA-256 `fe1b5703fe3adeb58e7ba4a71708dab0bc4daeb82b042a94ca7928ca2a380585`. Source and receipt digests are in the campaign manifest.
