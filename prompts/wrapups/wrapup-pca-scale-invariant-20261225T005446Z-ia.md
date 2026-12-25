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

S2 finished at both widths. Exact-center path gaps were zero in all audited comparisons, and all FIT-center gaps exceeded the diagnostic tolerance. For factor K=97, the raw and spatial JS cutoff factors were 4.975 and 1.000, respectively. Strong CLEAN and SNR_FIXED yielded 64/128 and 60/128 useful hits for the spatial bank. Weak CLEAN and SNR_FIXED yielded 3/128 and 1/128. S2 aggregate audits checked cutoff sharing, CAL maxima, nested HOLD endpoints, projected J bounds and first-hit counts. C4 source and tests were authored by `claude-opus-5-6`. Including C4, 111 focused tests passed. The C4 diff SHA-256 is `602c4b1882e949992a29e3d7fe5555457e4b73c2a4ed9209ff42f03e010fc8e4`.

| S2 artifact | K=20 SHA-256 | K=97 SHA-256 |
|---|---|---|
| CALIBRATION.csv | `12db23794f5f919e5ed558f581156b3f457ada983942360a9799b2faff19add1` | `996f5feb4439accd65677e16197d004d77b5ff04e09ca6a651868f0dd39ce392` |
| CENTER_IDENTITIES.csv | `c298da147d679baedf6239b21152310a89413dba7cdedf9713fe798dcf10974b` | `83b90c6cef43ee3307870d531cc1797f35994bef3166728843763bf14249aee9` |
| COST.csv | `109a096a1229abfd4589fe539db4e89655cd96a2c91c198e666073ca9c5d2845` | `75c281c29c66e71e7216a475db9660dbea461bef3a4804f5776c17a9270d17cc` |
| DIAGNOSTICS.csv | `2a27d6538eda5f6ab1637561e7dfa9cd79d2b1d82b3d58ae721a756db5f5773d` | `d804ff7b02e1c28a3c7bb56ae4ffad9e93756b3edf947789158e80f02b9f3a5b` |
| FIT.csv | `a1ed550782005e7af2a3e1143794bb79aba91b0c4438a0e5e828e59f8ab0a516` | `92224319a051dd3398707aa0c5bd4a571209e39139834cd912c67953e41e672f` |
| HOLD.csv | `ed630c42353b32b028b755245af3d3cec17f290f105447cb1fc98b2b4a0578d9` | `8e2907cddace29b55f0be50c2f651d33f802fd491900d682c77607b83e5b56c8` |
| NP_REFERENCE.csv | `de7c7555f1e67205a7823ab85ece65ae3042274543f228933b21dd138434bfd3` | `de7c7555f1e67205a7823ab85ece65ae3042274543f228933b21dd138434bfd3` |
| OUTCOMES.csv | `d7fac977ad2bea00699dcd4cd29eaf0574f10b333df8f60862cf3a68602432bc` | `b0895f3afe2c15956ccb42bb40252d9fc9198ff58819f2c2af25594a4229179c` |
| DESIGN.json | `734c8d24dc5ff8849cf7721bc62febbdcb5b5eccaec38083163822bc79200862` | `abf76aeaff841daca8f449226f83b1e7a0b304f06bc9b6954eeb2d465f8e6964` |

S3 finished at both widths. The aggregate audit checked cutoff sharing, CAL maxima, nested HOLD endpoints, full projection KL and agreement between attribution and alarm counts. Strong clean market recall at K=97 was 128/128 for both joint arms, versus 69/128 and 72/128 for the full raw and spatial arms. The corresponding sparse residual counts were 60 and 66 versus 67 and 71. All risk and geometry tables condition on the respective FITs.

| S3 artifact | K=20 SHA-256 | K=97 SHA-256 |
|---|---|---|
| ATTRIBUTION.csv | `f206833562471da376288a3b246ede6008db57c08ef58d0f848447624a9512fc` | `7b1f91c7f223006f2b0e2624042a0f2fda07e967ac0bca2ad67d3794d75ef8b6` |
| CALIBRATION.csv | `d429137ae2002f76e6b50ee7dfa47ac2e2a37e906ebc4fb138b7faac1ac1a643` | `da5dd7b60b5be8d7cd6fc44de58177dfddec27bfa61f3726be93911a37f9db05` |
| COST.csv | `715950018c5aec9c38f209b126a183be2659ec3e9a62dc419f1a3af9fc684498` | `cff3123d0c2b4efd2b7955904f19bd4b7c46b586acd4b569c1fc47a03eaa02b7` |
| FIT.csv | `a09d9754d5f4b7bbf2a07a7ee6639da5e9bd50b23504bcdd083ea76a84aeaa1b` | `e92a8ec3f59c5f06748359c515a01a77e5f0a26d7d2a017837e17144ff8c2fdc` |
| GEOMETRY.csv | `2110edf3e1ceb4113bc4c783160193d8f933ffeffb19328e5fcd51e63ca54e05` | `ec193aa730b5b099cea8ef0796f615d5fe9c0ed648e3a3bcd41de10398923bc2` |
| HOLD.csv | `4b61762b109cb0e6bc12dada6376358f1df585d7ce254d490ebe04adb83ddd62` | `b92777a2099325744898fae3a01fdc2706cc0f744f8b9a61e0038a5ed40b905a` |
| LOCAL_FISHER.csv | `39fe513d4604802370e86f47ede57e37490b07d84276d7c7ed5c614574cf8406` | `a1a14cb96424bb5ba14ff2d8dc4d9bacdc29eae9354eaaf9028947e7d591ed89` |
| OUTCOMES.csv | `fff2939bc2437ab1d466e81b44ba18e89c98a1e652191c2c9e1c148275a9f4e4` | `f4af4098b10ad15f9cb6f97d228f4e89aa42f9d18ce540f970549f32223abd51` |
| PAIRED.csv | `575831fbef4ae9b846b8753b4431da27bbf4e5c6d5b0ddab0bf5beb5b442d68c` | `e648a69e33d358f6ea1e6eaeb61ad32dbaa607da6a536fe5e6129dcb29e9b78a` |
| DESIGN.json | `aa5c87deeca051f37db6413352a569eb3d297445f199c18a9d20db30109aab31` | `6a728be45802114a07a785251c57fd21f3691b3ea901a73c4846a6178c528604` |

C5 was authored by Claude Code `claude-opus-5-6`. Including C5, 123 focused tests passed. Its diff SHA-256 is `795deedc2754bcaca62c27a62b55176bc83da760423f954344183be218dd1da1`. In the Gaussian coordinate pilot, the achieved composite cutoff factors were 6.359 for raw, 2.726 for spatial, 3.176 for postprojection RMS and 1.091 for physical RMS. Under RAW_FIXED, physical RMS gave 46/128 useful hits with 16/256 scaled HOLD alarms, versus 2/128 useful hits and 2/256 scaled HOLD alarms for raw. Exact mean J under the post-step covariance was .18718. A single fresh coordinate replication with 256 CAL, 512 HOLD and 128 ALT bases was admitted in response.

| Coordinate pilot artifact | SHA-256 |
|---|---|
| CALIBRATION.csv | `8a335e827a768ada184e34d96b105ff7fa6c51faff7f44c6a15d24411c0d420d` |
| COST.csv | `52e528ac4e37ff02e8504d1e2a96206b26893c02adbf4367d0df277194cf00a0` |
| FIT.csv | `5606eead528370469508e24ac4b9d2dabaac8e4bd2194616851040e4e4ac9df5` |
| HOLD.csv | `f4c48c12ccdcdf252935b3689387fb27ba10f19512e151d75c9c197937974333` |
| OUTCOMES.csv | `f134248a48a0300958407555e8a50867544a63f951cbf84fa2f96b3873cbb3b7` |
| PAIRED.csv | `8b32cc07a8080961ea99d9b5659c1d505e4e6a6bf28015423dbd0427d69a4caa` |
| POPULATION_J.csv | `b4dd2a4229439247e890c5c139a39773edc086646354815850f18ec04905c64e` |
| DESIGN.json | `344c5f61118d0ebe92fc6e73c3ced6c9eb87b71e3d48bb1fdc9419c6bc2f6e6c` |

The fresh coordinate replication gave 76/256 useful RAW_FIXED hits for physical RMS and 3/256 for raw, with scaled HOLD alarm counts of 11/512 and 12/512. Paired capped loss differed by −11.34 days [−14.98, −7.70]. The initial coordinate pilot at `3006cb8a4c6e456abf5dc1f2a470f3ede367530c` was remotely verified at 01:51:47 UTC. In GARCH-t7 and synthetic bootstrap, spatial cutoff inflation was 1.000, with 12/256 and 22/256 scaled HOLD alarms. Spatial RAW_FIXED useful hits at strong reference J were 2/128 and 5/128. No stress claim transfers to native data.

| Transfer artifact | Global stress SHA-256 | Fresh coordinate SHA-256 |
|---|---|---|
| CALIBRATION.csv | `4fd06c05a7f9b032612cf2946943ef180b777c463808306075f6b5fe5a433350` | `d066bf89504135715083e84c7427dadc85e1dda15d99fc687cf23de029fea524` |
| COST.csv | `b599b7ff0d6b5ce4461e46bfc7ced25cf283a7aa60cee9f1406ea4baacc2fb7f` | `e9c0ae53f3cc1cded2fe821b950e2bd143729f490a19ead2ec4fe53db5a946bb` |
| FIT.csv | `7aeb4349d180b9900c06f37c941237ce820a0204ae89d579894462141cb1f089` | `a6a52cd7ef6b31365c373d62401a9acf907841d453543d14491d58a9d5a393ac` |
| HOLD.csv | `deaeb8cdfc2c558e50c8ae21d3f150b3cdf337cb863e24f842e9aecaf36657b3` | `0a86480350c26753c13bac6f6c7a076be5ecb8ea0e4042ccdedac789d8e2aa9b` |
| OUTCOMES.csv | `8757f73ffaf25f4fa6c634b2191c133be3e47e6865ddb3c5e685f3878b4308f9` | `2a98e9f68a7f07fe12a8a991dc4bc9f1723a1c0648cf65b7abee6a287b81a598` |
| PAIRED.csv | `5a3a92f11cf3a5ad990dace709be4e31d6bb6beed052b15636c2e87b0da927d4` | `c3e4fc54b6bbf7ee7dfe07761261a744e645949ffd94f54a66c5a41cf4d14ab2` |
| POPULATION_J.csv | `88a6d0211aa18109009b773e7a90ea5a972e689f561bec5bf8d5fdd3102326cb` | `5f780ff33afcbdf5c046dbd5649ad612e6c0e9f7929cb536e4b4eac515cdd3db` |
| DESIGN.json | `c106a2a3aa91097b807e22e703d49a43c10be18edee2e3c184ae159be7f1959e` | `263366f318b838f590b82b45f0e7e27b306d4e2277cb86529cb531035275b940` |

C6 used Claude Code `claude-opus-5-6`, with diff SHA-256 `e376300707c2ece1ba5cabee9406aa2f04e87750c43d1f689a3abbf2f766a616`. All 128 focused campaign tests passed. The S4 K=97 multiscale addition gave identical cutoffs, HOLD counts and paired results to the two-channel raw bank at both tested nominal levels. The aggregate audit checked cutoff sharing, nesting of HOLD horizons, first-hit counts and exact population J. No extension of the estimator grid was admitted.

| S4 artifact | SHA-256 |
|---|---|
| CALIBRATION.csv | `1b6e81532328730b2e94df5ebc0af33df31287f6678660d739c37f034fa1515d` |
| COST.csv | `73e694db7bb5d21b6f8f1a4ae8c82f625e65166a1232201f73c1eb42063e0afa` |
| FIT.csv | `faeb91bcff4f9750a0a8513f1f4775220c37c7b29cab43816ac983cca0282222` |
| FITTED_SPARSITY.csv | `82c2a8690284125de1613339a260e6c5381dd148fe6c036a0420c8148665e251` |
| GEOMETRY.csv | `6ecc9660bb993a2776b12258b2e62a90a17324fda847fb552c2c5b526cb20aa8` |
| HOLD.csv | `83d63ea94d245de1d29a6a2ae43c501f3310f61bd2b19245f1ce6ab0cb36ec50` |
| OUTCOMES.csv | `cc84319c3c4c1e4c377703b95c4d14a89429c0a1731eaae9a10d1adc682a058d` |
| PAIRED.csv | `a6a8ddaf4eedbb24420bfb224a2b141d5817f158ee9246b4eee85595fef9ae31` |
| DESIGN.json | `abf5b654d7df8672c81540b3695cea89d6df71b4b2ba5c1ba69e4bef3415fa4e` |

## Errors and Dead Ends

The VI.2 fixture path was absent. The campaign uses synthetic generators. The first C1 service submission was rejected in the shell before launch because a terminal-status variable expanded early. The corrected submission created the only C1 worker.

One S4 service submission omitted its executable and was rejected before launch. The corrected command created the only S4 worker. A turn interruption delayed integration of C3 and C4, and the owner reconciled their existing terminal receipts when the session resumed. No job was repeated after a callback.

## Current State

The native queue idle probe created a fresh owner turn and received a durable ACK at 01:00:36 UTC. The S1 widths were remotely verified at 01:08:04 and 01:10:20 UTC. DEV and C3 were remotely verified at 01:41:49 UTC. Final Gaussian angular results were remotely verified at 01:45:04 UTC. Joint results were remotely verified at 01:47:14 UTC. Global stress and coordinate replication were remotely verified at 01:53:33 UTC. The S4 worker returned successfully before STOP. Early STOP was issued at 01:56:03 UTC, then the owner verified zero active campaign units and canceled the independent 08:45 UTC timer and deadline wake. Final publication, S4 ACK and closure verification are recorded separately in local atomic receipts. The pinned Python was 3.12.9 with NumPy 2.4.4 and single-thread BLAS.

## Vigilance Points

The composite threshold produced differing risks across strata. The theoretical Neyman–Pearson power refers to a known-onset, known-signed-direction Gaussian experiment. The Page oracle has access to a true scale path and direction up to sign. Pilot risks condition on FIT and CAL. The populations within a width share latent draws.

C3 removed the trailing blank line flagged in C2. The angular results use fitted working scores and independent finite-epoch calibration. The offline raw-projection Gaussian KL describes the direction of a fitted vector and does not measure the KL of its angular statistic.

## Recommendations

Carry the physical RMS replication forward as a specific coordinate-step result. Retain the joint PC1 and residual design when market shifts matter, with the observed residual penalty reported alongside it. Keep the angular result scoped to common scaling and its centering assumptions. The multiscale null result closes this sparse-member comparison.
