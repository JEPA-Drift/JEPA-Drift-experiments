# Continuous alarm risk, exposure and transport

**EXPLORATORY_NOT_CONFIRMATORY**

Initial evidence and recording roles are pinned to IA commit `9eaafdd95cc3788d701523cb360339d9a8f39c6f`. L4 reference `a4ba735d5ff1c868dc3f5fe2acf759948be55b4d`.

The sensor contrast holds recording roles and feature availability fixed across clock resets and continuous scores. Labels supply offline event and buffered quiet exposure. The first compute batch passed 13 inherited adapter and matched-path tests.

## Public D1 baseline

After the 65-session embargo, CAL has 691 eligible sessions and HOLD has 438. Each role accommodates one disjoint 375-session interval. The 48 sampled HOLD windows overlap by a mean 373.66 of 375 sessions between adjacent starts. Under both the old inclusive cutoff and the strict finite-sample rank convention, HOLD excursions occur in 40/48 INFO windows, 43/48 PREFIX, 48/48 FULL and 0/48 FIXED. The threshold tie convention therefore leaves the 375-session risk transport failure intact. Descriptive 125-session and 60-session counts allow at most three and seven disjoint HOLD intervals and retain the original score prior.

## PAMAP2 baseline

The two EVAL subjects have 4,165.08 seconds elapsed. Complete-case screening loses 2,621 of 20,824 complete 200 ms bins to missing values. Scored EVAL time is 1,274.0 seconds at the historical 10-second clock and 1,778.4 seconds with burn charged only after invalid-bin gaps. This is a support calculation before scoring, policy calibration or event matching. The same complete-case bins are used in both exposure calculations.
