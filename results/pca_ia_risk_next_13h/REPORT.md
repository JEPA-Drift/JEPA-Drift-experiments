# Continuous alarm risk, exposure and transport

**EXPLORATORY_NOT_CONFIRMATORY**

Initial evidence and recording roles are pinned to IA commit `9eaafdd95cc3788d701523cb360339d9a8f39c6f`. L4 reference `a4ba735d5ff1c868dc3f5fe2acf759948be55b4d`.

The sensor contrast holds recording roles and feature availability fixed across clock resets and continuous scores. Labels supply offline event and buffered quiet exposure. The first compute batch passed 13 inherited adapter and matched-path tests.

## Public continuous monitoring

HAPT EVAL covers 19 recordings of nine subjects, with 1,756.4 s of unlabelled recorded time. Scored time rises from 4,006.8 to 6,431.8 of 6,505.8 s as resets decrease from 661 to 19. HAI EVAL covers four controlled test files. Scored time rises from 183,610 to 360,964 of 361,200 s as resets decrease from 3,010 to four. Event follow-up is complete for all original annotated onsets at the horizons below. HAPT HOLD has four subjects. HAI HOLD has two normal files from one testbed.

The table uses the nominal 5% CAL setting and repeated crossings. HOLD columns show blocks with a score above threshold and blocks with an emitted alarm, respectively. EVAL precision counts all one-to-one event associations. The last column is mean covered hits over 16 count-preserving timing draws per recording.

| Dataset and statistic | Clock | HOLD above / alarmed | EVAL covered hits | Precision | Unmatched / elapsed h | Timing reference hits |
|---|---|---:|---:|---:|---:|---:|
| HAPT mean, 5 s | Fixed | 2 / 2 of 87 | 97/108 | 21.0% | 202.5 | 34.8 |
| HAPT mean, 5 s | Continuous | 3 / 0 of 87 | 102/108 | 19.3% | 235.7 | 37.0 |
| HAPT mixture, 5 s | Fixed | 2 / 2 of 87 | 6/108 | 15.0% | 18.8 | 4.0 |
| HAPT mixture, 5 s | Continuous | 2 / 0 of 87 | 2/108 | 11.8% | 8.3 | 1.9 |
| HAI mean, 60 s | Fixed | 150 / 150 of 4,136 | 13/58 | 12.4% | 0.92 | 1.06 |
| HAI mean, 60 s | Continuous | 141 / 131 of 4,136 | 15/58 | 15.3% | 0.83 | 1.12 |
| HAI mixture, 60 s | Fixed | 4 / 4 of 4,136 | 4/58 | 30.8% | 0.09 | 0.12 |
| HAI mixture, 60 s | Continuous | 9 / 6 of 4,136 | 4/58 | 44.4% | 0.05 | 0.19 |

HAPT continuous mean raises covered hits by five and unmatched alarms by 60. Its unmatched burden per scored hour falls from 328.8 to 238.4 as more time is scored. Per elapsed hour the burden rises. HAI mixture preserves four hits and cuts its unmatched count from nine to five while raising observed HOLD quiet alarmed blocks from four to six. Under the fixed clock the downcross policy preserves the HAI mean's 13 hits and removes ten unmatched alarms. Continuous mean and energy have identical alarm counts under both rearming policies in these two cohorts. Unmatched counts can include unlabelled transitions, and quiet blocks within a group remain dependent.

Detailed CSVs report all three CAL settings, horizons, clocks, policies and statistics by recording and pooled. HAPT's named sustained-interval starts are a separate target. [Event operating points](../../figures/pca_ia_risk_next_13h/event_operating_points.pdf).

## Public D1 baseline

After the 65-session embargo, CAL has 691 eligible sessions and HOLD has 438. Each role accommodates one disjoint 375-session interval. The 48 sampled HOLD windows overlap by a mean 373.66 of 375 sessions between adjacent starts. Under both the old inclusive cutoff and the strict finite-sample rank convention, HOLD excursions occur in 40/48 INFO windows, 43/48 PREFIX, 48/48 FULL and 0/48 FIXED. The threshold tie convention therefore leaves the 375-session risk transport failure intact. Descriptive 125-session and 60-session counts allow at most three and seven disjoint HOLD intervals and retain the original score prior.

## Financial nuisance transport and portable paired sources

The public F1-like parametric source uses GARCH(1,1)-t7. The public F2 source resamples whole vectors from the public D1 FIT panel in stationary blocks with mean length 21 sessions. Both use four physical input channels, 400 CAL paths, 1,000 HOLD paths and 128 ALT bases at 375 sessions. CAL fixes a strict 5% threshold separately for each arm. Location alternatives pair signs at onset day 126 and charge early exits the horizon. Each source shares its FIT geometry across arms. The historical IA F1/F2 sources and historical 2,400 HOLD benchmark have separate private-fit provenance.

| Arm | GARCH-t HOLD | FIT bootstrap HOLD | D1 overlapping HOLD |
|---|---:|---:|---:|
| INFO | 74/1,000 | 34/1,000 | 40/48 |
| PREFIX | 60/1,000 | 47/1,000 | 43/48 |
| FULL | 58/1,000 | 55/1,000 | 48/48 |
| FIXED | 80/1,000 | 37/1,000 | 0/48 |
| EWMA FULL | 53/1,000 | 51/1,000 | 48/48 |
| Clipped EWMA FULL | 58/1,000 | 43/1,000 | 30/48 |
| Tail moments | 63/1,000 | 55/1,000 | 20/48 |
| Hybrid | 63/1,000 | 55/1,000 | 20/48 |

At J = 0.05 and a 125-session post-onset horizon, the paired capped-delay differences below are in sessions relative to FULL. The order is HEAD, TAIL and DIFFUSE. Negative values favor the listed arm at its achieved HOLD risk.

| Source | EWMA FULL | Clipped EWMA FULL | Hybrid |
|---|---:|---:|---:|
| GARCH-t | −5.74 / −6.52 / −4.98 | −11.75 / −12.63 / −10.50 | +12.28 / +10.34 / +11.57 |
| FIT bootstrap | −0.23 / +1.60 / +0.54 | −17.04 / −18.02 / −19.71 | +12.91 / +7.30 / +10.21 |

At 125 sessions the clipped arm reduces post-onset alarms under the global variance nuisance from 11.7% to 3.9% in GARCH-t and from 24.2% to 7.0% in the bootstrap. The hybrid reproduces the tail moment arm's aggregate outcomes in the exported comparisons. It detects 4.7% and 8.6% of tail correlation shifts inside that horizon in the two sources, compared with FULL at 0.8% and 4.7%. The raw maximum combination sacrifices location sensitivity while retaining the tail moment response. A follow-up test can calibrate component scales on CAL before combining them and then evaluate on fresh independent runs.

On contiguous D1, FULL exits before day 126 on 22/48 windows, EWMA FULL on 9/48 and the clipped arm on 0/48. Total HOLD excursions in the clipped arm remain 30/48. The one earliest disjoint HOLD epoch alarms under FULL, EWMA and clipped EWMA. Native D1 results therefore end at HOLD risk. The source and window tables identify independent simulation draws, FIT-resampled draws and overlapping native windows.

## PAMAP2 baseline

The two EVAL subjects have 4,165.08 seconds elapsed. Complete-case screening loses 2,621 of 20,824 complete 200 ms bins to missing values. Scored EVAL time is 1,274.0 seconds at the historical 10-second clock and 1,778.4 seconds with burn charged only after invalid-bin gaps. This is a support calculation before scoring, policy calibration or event matching. The same complete-case bins are used in both exposure calculations.

The 27-axis complete-case mixture at nominal 5% CAL has eight covered of 15 annotated onsets at 5 s under both clocks and detects three of those eight. Repeated-crossing alarms fall from 75 to 32, including four annotation associations per clock when censored onsets may use spare alarms. Unmatched burden falls from 61.37 to 24.20 per elapsed hour. Neither clock emits an alarm in the 194 HOLD quiet blocks across two subjects. Both two-window statistics detect zero covered onsets at this operating point. The 9-D matched policy study is a separate comparison.

## PAMAP2 at a common output dimension

FIT selects the accelerometer triad at all three sites. Complete-case input has numerical FIT rank 27 on all channels and rank 9 on accelerometers. Both retain 37,034 FIT bins and exactly the same EVAL support. The available-sample floor of 16/20 raises FIT support to 40,851 bins at rank 9. On EVAL it reduces missing bins from 2,621 to 170 and burn loss from 9,311 to 1,873. Scored time rises from 1,778.4 to 3,756.2 s, and covered 5 s onsets rise from 8 to 12 of 15.

At the 5% CAL setting, the three continuous 9-D mixtures detect 0, 2 and 2 covered onsets on their full supports, with 1, 14 and 32 alarms. Their all-annotated capped mean delays are 5.000, 4.708 and 4.537 s. On shared support they detect 0, 2 and 1 of the same eight covered onsets, with 1, 14 and 15 alarms. More input coverage therefore expands observable follow-up while the matched results still favor the complete accelerometer subset on covered hits. Both complete policies have 364 scored HOLD quiet blocks in the raw-grid protocol. The 80% policy has 453 on its full support and 364 on common support. Quiet occupancy and policy emissions are both reported.

## Campaign scope

Five scientific CPU jobs used 522 worker seconds. Three Claude missions used 1,517 worker seconds and produced two reviewed patches. The PAMAP2 Claude mission expired without a patch, then the local implementation completed the study. The headless callback delivered five terminal receipts after the TUI writer released the thread. Twenty-seven targeted tests and lint passed.

The I4 dataset addition was deferred. The checked local caches had no EEG recordings or EDF reader ready for this campaign. No L4 scorer was used in the public paired financial run. The public results release includes source roles, support, alarm and paired delay aggregates.
