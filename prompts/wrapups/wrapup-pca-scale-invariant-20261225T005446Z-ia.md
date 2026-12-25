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

The K=97 worker returned successfully and passed the same aggregate audit. The factor FIT-center raw LR-JS composite cutoff was 4.70 times the clean cutoff and reduced scaled null alarms from 256/256 to 13/256. At weak J, its scaled useful hits were 4/128 under RAW_FIXED and 6/128 under SNR_FIXED. The privileged bank returned 16/128 and 78/128. The theoretical reference CSV was byte-identical across widths.

| K=97 artifact | SHA-256 |
|---|---|
| CALIBRATION.csv | `5e3b2ec2661c8d6b6bed8a3b5771e304b1e01b9321975dedd567143ad822e6d9` |
| COST.csv | `c4e36dcf20b98e559655708e3a18d769596be127e13e1858e73c61773f36529e` |
| FIT.csv | `ba36ff10f18a510ccf3748bfc6ccc753219c24a0ae7c56e42a0dfd3bd348d583` |
| HOLD.csv | `f07e3d0cb6a43bae9b7849b805887900d9c28d3f097401dac79fa36013b80402` |
| NP_REFERENCE.csv | `de7c7555f1e67205a7823ab85ece65ae3042274543f228933b21dd138434bfd3` |
| OUTCOMES.csv | `06f3efcb4b30a299b6a73fa3a8d183461c4bd537a8786ef396b5ad70bb95b5dd` |
| DESIGN.json | `9a8c5bbc27e9617471f4fe3865b4293a5491558f20f1728d563756966627c1bf` |

C2's angular kernel and focused tests were authored by Claude Code 2.1.358 with effective model `claude-opus-5-6`. Including C2, 83 targeted tests passed. They cover predictable state, positive common-scale path identities at the exact center, failure under center error, zero and extreme angular norms, and conditional symmetry with a skewed counterexample. The reviewed diff SHA-256 is `004f4c8e692c32874b1cc444ad7ae11c27f781cf52aa250786aac104b38996b2`.

C3, from the same declared model, added the Gaussian angular runner and a DEV-only mode. All 95 targeted tests passed. DEV selected SPATIAL_JS_GAUSS, with 114.10 days of capped loss versus 118.52 for raw LR-JS on the equally weighted cells. The selection preceded final Gaussian admissions. The reviewed C3 diff SHA-256 is `993564c2d4e109f51f199f157b47687a7b29463dec3f5717560b1d079e369779`.

| DEV artifact | SHA-256 |
|---|---|
| DESIGN.json | `7a8d0d3bb9c91d3a3dafeb5914ea8dd205fb60d606491dcb78277a0851f6f765` |
| DEV.csv | `21d1bb25b75d8e2de997784e4d05ef0bda26dcecd2232420bbe9198da329c258` |
| SHORTLIST.csv | `5b7d42937122cd82a008e25173707a028fa10c6d792c223332ee148d0b3dd262` |
| FIT.csv | `84ccb7f8265a68bc4be693cfc3006d716726199dcb7ef54e3ddca07244e09e17` |
| COST.csv | `acfd1691f67a399af27331e94903220638ee1f8509195bf232293cafc45aa678` |

## Errors and Dead Ends

The VI.2 fixture path was absent. The campaign uses synthetic generators. The first C1 service submission was rejected in the shell before launch because a terminal-status variable expanded early. The corrected submission created the only C1 worker.

## Current State

The native queue idle probe created a fresh owner turn and received a durable ACK at 01:00:36 UTC. The S1 widths were remotely verified at 01:08:04 and 01:10:20 UTC. C2 was published at `5275d95c99b5992081798d4ee31891427ec28a7f` and remotely verified at 01:12:59 UTC. The final Gaussian angular runs were admitted after the DEV selection. C3 was acknowledged at 01:40:50 UTC. The C4 delivery is ready for review. Admissions close at 08:30 UTC and an independent hard stop is armed for 08:45 UTC. The pinned Python is 3.12.9 with NumPy 2.4.4 and single-thread BLAS.

## Vigilance Points

The composite threshold produced differing risks across strata. The theoretical Neyman–Pearson power refers to a known-onset, known-signed-direction Gaussian experiment. The Page oracle has access to a true scale path and direction up to sign. Pilot risks condition on FIT and CAL. The populations within a width share latent draws.

C3 removed the trailing blank line flagged in C2. The angular results use fitted working scores and independent finite-epoch calibration. The offline raw-projection Gaussian KL describes the direction of a fitted vector and does not measure the KL of its angular statistic.

## Recommendations

Measure whether causal spatial normalization stabilizes the cutoff while retaining power at equal Gaussian information. Keep exact and FIT center comparisons paired.
