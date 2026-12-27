# C15 | DEV qualification of the RMS and Schur factorial

C15 crosses causal coordinate RMS with a fixed Schur market channel. All four banks use one frozen FIT centre and one static geometry. Within each RMS setting the marginal and residual score paths are shared. The extra channel uses a covariance fitted on days 1–64 and frozen before scoring begins on day 65. The three quarter-scale nuisance steps are at days 96, 126 and 158. The MARKET and MIXED mean shifts begin on day 126. [Design](../../results/dec27_ia/c15_rms_schur_profile/DESIGN.json) [Runner](../../experiments/dec27_ia_c15.py)

The DEV centre check has 12 rows, one per nuisance schedule and arm. At the historical C05 prefix centre, the RMS-off banks reproduce the C05 score paths exactly in all six comparisons. Using the fixed FIT centre changes the path maximum for zero or one of 16 DEV bases per RMS-off cell and 12 or 14 of 16 per RMS-on cell. The centre diagnostic uses DEV_NULL to quantify the change in score construction. [Centre readings](../../results/dec27_ia/c15_rms_schur_profile/CENTRE.csv)

| Projected role | Profile input | Planned bases | Projected seconds |
|---|---|---:|---:|
| CAL | DEV_NULL | 512 | 3.79 |
| HOLD | DEV_NULL | 1,024 | 7.60 |
| ALT | DEV_ALT | 128 | 3.56 |

The profile finished in 2.76 seconds at 234,692 KiB peak RSS. The full projection is 14.99 seconds including FIT setup. It supports the prespecified pilot with a 90-second program ceiling. The profile uses DEV keys and its cutoffs are discarded. The pilot takes one strict composite CAL cutoff per arm at nominal 0.05 across the three schedules. Its HOLD risks, first hits and prealarms remain separate measurements. [Profile](../../results/dec27_ia/c15_rms_schur_profile/PROFILE.csv) [Status](../../results/dec27_ia/c15_rms_schur_profile/STATUS.json)
