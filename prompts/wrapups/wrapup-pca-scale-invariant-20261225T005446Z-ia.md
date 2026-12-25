# IA location monitoring under scale nuisance

## Context

The exploratory branch `explore/pca-scale-invariant-20261225T005446Z-ia` began at `aa9530e5cabd28df08b9634c725d1570af21732c`. The campaign distinguishes loss of Gaussian location information after a scale step from the effects of fitting a scale-inclusive calibration cutoff. Claude Code 2.1.358 produced C1 and its tests from an immutable code snapshot. The CLI and result metadata both reported `claude-opus-5-6`. Codex integrated, verified and executed the diff.

## Validated Results

All 63 targeted tests passed. The K=20 process returned successfully. The aggregate audit checked table sizes, first-hit counts, shared cutoffs, composite maxima, population KL labels and nested HOLD endpoints. At nominal .05, the factor FIT-center raw LR-JS composite cutoff was 4.74 times the clean cutoff and reduced scaled null alarms from 256/256 to 18/256. Under the weak shift, the known-scale Page diagnostic returned 82/128 useful hits for CLEAN and SNR_FIXED and 12/128 for RAW_FIXED.

| K=20 artifact | SHA-256 |
|---|---|
| CALIBRATION.csv | `83bfe72fa35c154601640220adb1e3fe18a722b0da25390d1cf53c32c4111cfe` |
| COST.csv | `b3fac0218fb6484ca085ae0e9bc35bc77534e174611b7eaa206f0093a6be4bb0` |
| FIT.csv | `019ed711221f3df4eb6e0f432486bdacb1c2cf4d1f77e605f94db585d5fb3f7d` |
| HOLD.csv | `a68935fa5b56c3202184f2777751dee3a06968c1a9cf86f8d43d485ad412a445` |
| NP_REFERENCE.csv | `de7c7555f1e67205a7823ab85ece65ae3042274543f228933b21dd138434bfd3` |
| OUTCOMES.csv | `ea2f230ce090f571b8ae9f224befdf1c7c39f21bff671756822ce21ce88e4807` |
| DESIGN.json | `61ae93efb5b62bb0a865b251539477221179d19e340c090f35ec5b503a7a071a` |

## Errors and Dead Ends

The VI.2 fixture path was absent. The campaign uses synthetic generators. The first C1 service submission was rejected in the shell before launch because a terminal-status variable expanded early. The corrected submission created the only C1 worker.

## Current State

The native queue idle probe created a fresh owner turn and received a durable ACK at 01:00:36 UTC. C1 is integrated and acknowledged. K=97 is a separate worker and C2 is an independent Claude kernel mission. Admissions close at 08:30 UTC and an independent hard stop is armed for 08:45 UTC. The pinned Python is 3.12.9 with NumPy 2.4.4 and single-thread BLAS.

## Vigilance Points

The composite threshold produced differing risks across strata. The theoretical Neyman–Pearson power refers to a known-onset, known-signed-direction Gaussian experiment. The Page oracle has access to a true scale path and direction up to sign. Pilot risks condition on FIT and CAL. The populations within a width share latent draws.

## Recommendations

Compare K=97 at the same operating points, then measure whether causal spatial normalization stabilizes the cutoff while retaining power at equal Gaussian information.
