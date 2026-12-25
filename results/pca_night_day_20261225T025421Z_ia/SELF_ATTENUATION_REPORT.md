# Mean self-attenuation in causal RMS at K20

The synthetic pilot crossed clean and quarter ×2 scale paths with persistent, 32-day and 64-day residual shifts. Static G0, observable physical-coordinate RMS and an oracle variance-only state all scored the same injected numerator about the frozen FIT center. The oracle uses the injected shift solely to remove its contribution from the past RMS update. All arms retain their state through episode onset and offset. The two RMS arms share identical CAL cutoffs and HOLD outcomes under zero injection at all nominal levels. The run uses 512 CAL, 1,024 HOLD and 256 ALT bases per stratum, with the two ALT signs averaged within each base for intervals. [Design](p6_self_attenuation_k20/DESIGN.json) [Calibration](p6_self_attenuation_k20/CALIBRATION.csv) [HOLD](p6_self_attenuation_k20/HOLD.csv)

## State and shift size

The difference between squared RMS divisors decomposes into the trailing mean of the squared shift, the signed noise–shift cross term and the floor term. The cross term cancels under opposite-sign averaging on the shared noise. The fitted states agree at onset because they use strictly prior rows. Under the scale nuisance, the squared-shift contribution averaged 0.01238 in squared FIT units on the first day after the 32-day episode, day 158. It returned to zero by day 190 as those rows left the 32-day window. For a persistent shift under that nuisance, the mean ratio of the observable to oracle whitened shift norm was 0.98484 on day 158 [0.98388, 0.98580]. [State decomposition](p6_self_attenuation_k20/NORMALIZER.csv) [Shift attenuation](p6_self_attenuation_k20/ATTENUATION.csv)

## Paired performance at nominal 5%

Positive capped-loss differences indicate a penalty for the observable RMS relative to the privileged state. The clean and scaled strata had 23 and 51 HOLD alarms per 1,024 under either RMS state. The useful window is days 126–250 for all episodes. The by-offset counts use the last shifted day for the two finite episodes. [Outcomes](p6_self_attenuation_k20/OUTCOMES.csv) [Paired arm contrasts](p6_self_attenuation_k20/PAIRED.csv) [Episode contrasts](p6_self_attenuation_k20/EPISODE_CONTRASTS.csv)

| Stratum | Episode | Observable minus oracle capped loss, days (pointwise 95% interval) | Useful first hits, observable / oracle | By-offset hits, observable / oracle |
| --- | --- | ---: | ---: | ---: |
| Clean | Persistent | +2.23 [1.66, 2.80] | 453 / 458 | — |
| Clean | 32 days | +1.53 [0.57, 2.48] | 60 / 69 | 37 / 41 |
| Clean | 64 days | +2.46 [1.51, 3.41] | 222 / 236 | 189 / 207 |
| Quarter ×2 | Persistent | +2.33 [1.65, 3.00] | 402 / 414 | — |
| Quarter ×2 | 32 days | +1.15 [0.31, 1.98] | 62 / 69 | 46 / 50 |
| Quarter ×2 | 64 days | +2.60 [1.50, 3.70] | 184 / 201 | 154 / 165 |

The observable RMS reduced capped loss relative to static G0 across all six designs at nominal 5%. In the scaled persistent case the reduction was 35.91 days [32.74, 39.08], with 51 HOLD alarms against 62 for static G0. This contrast uses separately calibrated arms. The observable-to-oracle contrast isolates state contamination by the mean at identical cutoffs and HOLD outcomes for the declared simulation. [Paired contrasts](p6_self_attenuation_k20/PAIRED.csv)
