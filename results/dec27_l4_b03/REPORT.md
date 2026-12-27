# B03 representation by accumulator

## Locked calibration

The three detector families share four frozen L24 views on linear MTAB world 101/init 0 and the fixed B02 NORM diagonal transforms. The historical two-window mean bank uses windows 16, 32 and 64. The identity and predictable diagonal R1 Page arms use windows 16, 32, 64 and 128 from the pinned IA source. Their increments are Gaussian working scores on neural codes.

The CAL seal uses 512 independent bases shared across CLEAN and PRIVATE_SCALE_X2. The two sign paths are paired within base. The maximum over signs, ticks and detector windows is reduced to one null reading per base before selecting each strict cutoff. At nominal 0.05 and 0.025 the rank levels are 25/513 and 12/513. The composite cutoff for each view and detector is the larger of the two stratum-specific cutoffs. The rank level concerns base-any false alarms. The sign-averaged risk is reported separately.

The [seal](SEAL.json) has digest `5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe`. Audit verified all 24 cutoffs, the exact source identities and shared base keys, the component maxima and binding strata, and independently reproduced rank selection for all three JEPA detectors in both strata. The seal completed in 22.46 seconds with 753,048 KiB peak host RSS. All 107 focused tests and all 24 real DEV checks passed. The [runner](../../experiments/dec27_l4_b03.py) and [R1 adapter](../../experiments/dec27_l4_b03_scores.py) were delivered by verified Opus 5.6. HOLD and ALT are evaluated in distinct subsequent stages.
