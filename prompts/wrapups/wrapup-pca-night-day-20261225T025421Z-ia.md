# IA night and day campaign

## Context

The campaign started at 02:56:15 UTC on 25 December 2026 from `4c0b65cc2d68632cb5c7848dcf6b390a76090447`. P0 defines the synthetic design and P1 implements the intervention that crosses physical-coordinate past RMS with fitted geometry. Claude Code `claude-opus-5-6` authored all source and tests in read-only snapshots. The local owner integrated the complete diffs and ran the targeted tests.

## Validated Results

P0 declares independent FIT, DEV, NORM, CAL, HOLD and ALT roles, with iteration-order-independent signed bases. The initial strong Gaussian K97 cell doubles a random physical quarter of the coordinates per base. `RAW_FIXED` and `GAUSSIAN_EQUAL_J` are separate alternatives. Calibration uses strict path maxima at nominal 0.01, 0.025 and 0.05. P1 uses G0 and G1 in the same canonical FIT units, with strictly lagged 32-row normalizers. The four crossed arms and the two postprojection controls share the frozen LR-JS bank. The FIT replay reports transformed means without subtracting them.

P2 passed 27 targeted tests over the design, kernel and runner, including positive and negative score controls. The frozen aggregate K97 Gaussian pilot completed at 03:22:08 UTC with 128 CAL and 256 HOLD bases per stratum and 64 coupled ALT bases per scenario. All 18 CAL thresholds matched the maximum of the two-stratum strict ranks and all first-hit classes summed to their declared denominators. At nominal 5% in `RAW_FIXED`, the paired RMS effects were −15.35 days [−23.48, −7.22] at G0 and −13.09 [−20.21, −5.96] at G1. Scaled-stratum HOLD counts fell 19→13 and 19→11 out of 256. CLEAN counts rose 0→7 and 0→5. The static geometry edge was −0.02 days [−0.09, 0.06]. [Pilot report](../../results/pca_night_day_20261225T025421Z_ia/REPORT.md)

| File | SHA-256 |
| --- | --- |
| `experiments/ia_day_design.py` | `017c078e040937c690c4c7fdb80d02d55ef74f9685a735a305ff715a9bad17d2` |
| `tests/test_ia_day_design.py` | `7ba84ec6e3debf233265e0aa2e5c9b486446620259686b438ff2ac896ea03944` |
| `experiments/ia_day_precondition.py` | `87bd27b09871552acfa8294234b8cb30ef0358d46fc80587f145aea2aac227b5` |
| `tests/test_ia_day_precondition.py` | `15e473501d2949b7de973d5bd3f3aec020547c48b845c7f610564b1912183022` |

P2 source hashes are `6c1a6bbd15b80df544f01b0695232c4a45ec758d3b38b450fcec869953a48f4c` for `experiments/ia_day_precondition_run.py` and `741c77c8fdf1196a712fecdfd5796bfc3a2209e94244806e99af298e5412a5ab` for `tests/test_ia_day_precondition_run.py`. The following paths are relative to `results/pca_night_day_20261225T025421Z_ia/p2_gaussian_k97/`.

| Output | SHA-256 |
| --- | --- |
| `CALIBRATION.csv` | `054fa2b0a354d0110ea4801385a15924d116fbe1723f734c18737550d4fd2f4b` |
| `COST.csv` | `b6ec8750870cf0143d96e180223e536ceab8d180e3c1edb6bd8de87352ad6a00` |
| `DESIGN.json` | `9a7e66b640c4a4484387c70657c26d5a33e20d915cdd89f1dd3408a4a3f9ee2a` |
| `HOLD.csv` | `f9be3f8174af983cb07bb5bd84d75f5027c2c00cfbd76dc421dc935f628b5e8a` |
| `MAPS.csv` | `daf3061051c37b70f22cc610e47df5359575e039ca26063e624b390da361e290` |
| `OUTCOMES.csv` | `958af720172c4f15d3052c6edff3eee0eae032b4a59816311c3219d4afd4bc4f` |
| `PAIRED.csv` | `e7b0dca82c7b916ad1a48315c3a712e7bf9e764905274607966c100b4a60afc4` |
| `PAST_RMS.csv` | `a915d5da4a9bbac337d21c682f421259396080da8536407f52a47bcabaa25474` |
| `TARGET.csv` | `5036412c435141fed4930667766a1406d1dd46bdb912e0eaa11954961fd383c1` |

## D0 source qualification

D0 implements Chen, Wang and Samworth's Algorithm 1 with the practical sparse threshold from Section 4.1. Seven tests passed, including hand-computed scores, a tail reset at zero, and equality against an independent suffix-sum reference on short streams. The scorer exports diagonal, dense off-diagonal and sparse off-diagonal components, and requires a fixed family beta. The empirical finite-epoch calibration and timing profile are pending in D1. [Primary source](https://academic.oup.com/jrsssb/article/84/1/234/7056123)

| D0 file | SHA-256 |
| --- | --- |
| `experiments/ia_day_ocd.py` | `0a2354ffb09f3dfffb86b60904c01a3a9444a52b249788aed53f7a763340a10f` |
| `tests/test_ia_day_ocd.py` | `a31068809315075ee70ea261a5e8616945c99291bab9e15a09fa382d386502c8` |

## D1 K20 qualification and pilot

The D1 runner passed 19 targeted tests. The K20 pilot completed at 05:17:54 UTC. At nominal 5% under RAW_FIXED, ocd gave 4/128 useful hits with 8/256 scaled HOLD alarms, raw LR-JS gave 16/128 with 9/256, and physical RMS LR-JS gave 93/128 with 6/256. The ocd-minus-RMS capped loss was +35.65 [29.112, 42.185] days. The K20 DEV profile projected 15.09 seconds and the full runner recorded 14.78 seconds of source and score time. K97 was admitted with an independent resource gate and the same frozen design. [Pilot report](../../results/pca_night_day_20261225T025421Z_ia/OCD_REPORT.md)

| D1 source or K20 output | SHA-256 |
| --- | --- |
| `experiments/ia_day_ocd_run.py` | `c598a35251ac039ae96b033b2db2b9c7cb1861b1de373bdbce8e48e7eb92ba3c` |
| `tests/test_ia_day_ocd_run.py` | `59bd6c687941716c2600d0e10058a9f539443d5162d152e88d516245f56326f8` |
| `CALIBRATION.csv` | `ff59f01256475e7da94cf56b4885d52e80fc6c172e9b70a373b746248b9cd6b2` |
| `COST.csv` | `b057a02f5e9e859be93a4f698fe3bbf273816974f37b75c0821c664bfa751bce` |
| `DESIGN.json` | `2ba8446c61a93f1df602192cc983f07c4bbae3f3ebb1c50727994727f9125108` |
| `HOLD.csv` | `34893f2cc8c68d8ec7720c35ba1c5f84e646c342e4c85a98e37ccc047a989520` |
| `NORM.csv` | `40d89f188d3472cd7acbbf6d8f17ae5ef400b74549f6919cf97580d0c90b2ea6` |
| `OUTCOMES.csv` | `3b793761791f513b40d240cb5459643e83d08495ea7afe906b0cb99f9113e36c` |
| `PAIRED.csv` | `c0ba89b9593ef0e37567381f9564101308546c8b95ddb0a0dca7d65c560d9c4b` |
| `PATIENCE.csv` | `384e137fcdf678ab72947e4dc6de1d111674d80e2ebbea5ab28ee2f28c5bce24` |
| `PROFILE.csv` | `7f4336af25c8aa057f92368c184b1fb1c470e4af94696814247a4c469b34a0ca` |

## D1 K97 pilot

K97 completed at 05:24:25 UTC after a 354.98-second projection passed the 900-second gate. The measured source and score time was 257.85 seconds. At nominal 5% under RAW_FIXED, ocd gave 1/128 useful hits with 9/256 scaled HOLD alarms, raw LR-JS gave 3/128 with 14/256, and physical RMS LR-JS gave 28/128 with 4/256. The ocd-minus-RMS capped loss was +11.31 days [4.55, 18.08]. The one useful ocd hit cannot support a comparison of conditional useful delays. [Report](../../results/pca_night_day_20261225T025421Z_ia/OCD_REPORT.md)

| K97 output | SHA-256 |
| --- | --- |
| `CALIBRATION.csv` | `97649aaafaee60ba6450dd285868cb676d6762fe1bb9d85c39147febe66bad6b` |
| `COST.csv` | `a15ff7acc6cb2100a01849df08192c2cc9b10f1952c1ae236ddf4b26f6459f52` |
| `DESIGN.json` | `577f892db6de977e3bb5d6896dad3dde10df4f5b932cabcb84df3f871d1ca88a` |
| `HOLD.csv` | `63c0888560d37a8db7996f534881f92b61d17ab542dc6903d32d9273b5d910a2` |
| `NORM.csv` | `29ebba0b5417b77683e87895cf77e743147943ce93cdf1301eedd4c562fe54a0` |
| `OUTCOMES.csv` | `486bda4619838fc70cc705c0c414c1516ccc68bd684d613af4aa80f89b0d7806` |
| `PAIRED.csv` | `68163971e1998a8242cd75f6ca19bfc34710c6383addfc96475f99bc4dba652f` |
| `PATIENCE.csv` | `da56413ec8cf42e67b9fe601b6e0b06a095009157d824f52330c6c6b606162a0` |
| `PROFILE.csv` | `4e7dd94ba1d514472509e8e32c5f358e1e81197550e91e70824e3cd0cbd4fef0` |

## P3 pilot and I0 kernel

The P3 pilot completed at 05:26:16 UTC after 11 targeted tests passed. At nominal 5%, fixed-G0 RMS changed capped loss by −10.59 days in the quarter x2 anchor, −6.31 days with one coordinate doubled at a hidden time, +1.21 days in the all-coordinate x1.5 day-1 stress, and −23.41 days in the quarter x0.5 cell. The future heavy-tail comparison should retain the nuisance and CLEAN risks independently. The 15,360 path-level first hits are private. I0's finite-prior known-onset mixture kernel passed six tests. It uses a prior independent of evaluation randomness and separate direction-known and energy controls. [P3 report](../../results/pca_night_day_20261225T025421Z_ia/NUISANCE_REPORT.md)

| P3 or I0 source | SHA-256 |
| --- | --- |
| `experiments/ia_day_nuisance.py` | `5d6d2dc32098f5f992243f5ba7de43fc3c77c520a5843b8a0da02fa7bd543ff3` |
| `tests/test_ia_day_nuisance.py` | `0d9dc176a034238af2e994f808ab45220d5cd8a7beb9dec158efbf1dd9c57cbf` |
| `experiments/ia_day_prior_lr.py` | `126e270f4f900e54bfac82a8d08f0ab950467a270410f901baf051afe30eed34` |
| `tests/test_ia_day_prior_lr.py` | `47cb4ce98e44d28fe3c15d9368b8f0a80cc884904bf89cc8cf1f7f19b3560bac` |

| P3 output | SHA-256 |
| --- | --- |
| `CALIBRATION.csv` | `952c1836035403c87120538990d090b3176dc6a4c6bee0a13b9961dff5e7defc` |
| `CELL_CONTRASTS.csv` | `aa177e47b464b44597d4eef23ec8dfae0734b44ca36bdd17035e5935014268e0` |
| `COST.csv` | `00a38de7b8094a04012cf6f049a0a4f64db07d7436c42cf14ada6036e0937784` |
| `DAILY_J.csv` | `1531c9010b57f976fdfd17caeb9eb000430d8ec6c1874dcb553eb390b98591c1` |
| `DESIGN.json` | `8f4928051a012798fc51fb57ca1152b6806c74a630fc42b502bf9f58c875ebb0` |
| `HOLD.csv` | `aef615376f1081ca18a3e659e741800cee71d13542bd4ed238e5482bc3d199b8` |
| `HOLD_PAIRED.csv` | `70323d0bd491af930fb648450f0e01d09858fea98472640595775dc79ad1bf0e` |
| `MAPS.csv` | `53fbd42093721591fa82d99751482514cc2293ab5839750c3c8582e6bbb47177` |
| `OUTCOMES.csv` | `7d2565a3e78f16c404497785640e6ca1fa0b59493dd9829c0f9c366e90407f37` |
| `OVERLAP.csv` | `5c7a6a005370ed36c1cd850d2bda0fe4bf031eab4faa57a39670ba7df8c1ef29` |
| `PAIRED.csv` | `e264ace0d4066bb17086dd813acceb04a72c4d49969ec175b66a0a625edf1f4c` |
| `PAST_RMS.csv` | `e1713432ba71f4d31217832543fa7fb82c758212777fdbc5c2b8106970c3c7d2` |
| `TARGET.csv` | `bc2a163ba0bbafd0b005be705d3b96064905d6f05b7ea3d5c60ba95f22fdeaf7` |

## I1 access ladder pilot

The runner passed 13 targeted tests and the pilot completed at 05:42:48 UTC. At n = 125, K97 weak estimated 3.01 nats of mixture KL and 3.52 nats of index information, against nJ = 6.25. Its fixed-look mixture detected 42/64 at nominal 5% and its bounded scan detected 31/64 in the useful window, with 10 and 15 HOLD alarms out of 256 under their distinct exposures. The sample identity residual was at most 1.78 × 10⁻¹⁴. Fourteen of 15 pointwise intervals contained nJ. All 15 were consistent under a secondary simultaneous Gaussian audit using the exact sampling variance. [Report](../../results/pca_night_day_20261225T025421Z_ia/INFORMATION_REPORT.md)

| I1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_information_run.py` | `a040e5c64d53de901057f629143c01ce757c1a506e8c0ce58c36fa18f421881e` |
| `tests/test_ia_day_information_run.py` | `44d26fc582da802ed1de0267e71feb2968b76c2d2d2b709b10a0587b97d97450` |
| `CALIBRATION.csv` | `346943c3f280d0059ae44c95e9214f56a3f46c0f657c07e19e3697e3b34f3b34` |
| `CONTRASTS.csv` | `3877d0c3eb0972b25ad28e8ac208964dc02beb1d1263e7594cfe330721b3139c` |
| `COST.csv` | `787f8272f0bf70127c5164f90a00b7b5c79adcdd8c353185c18b77d145f03922` |
| `DESIGN.json` | `fe359ccc94b7b8a970c0b5ba28b770ed837da0001f0af4c41c8f230df027250e` |
| `INFORMATION.csv` | `6b780fd80046e0098db7b358f75e9018e5eb34c8a7b56c21b4f1688cd6e94b2f` |
| `OUTCOMES.csv` | `89c6ae164652745eb576aad4ba02d5e805a41b25610b66cf8a254e1a1d664154` |

## P4 Gaussian, Student and GARCH transport

P4 passed 10 targeted tests and the pilot completed at 05:51:11 UTC. At nominal 5% in RAW_FIXED, the static-to-RMS capped-loss effects were −15.31 days in Gaussian, −9.30 in iid t7, and −1.95 in GARCH-t7, whose interval spanned zero. The GARCH-minus-iid change in the paired RMS effect was +7.35 days [2.12, 12.59]. That contrast changes both volatility dynamics and marginal tails. The t7 results use Gaussian covariance-reference J. [Report](../../results/pca_night_day_20261225T025421Z_ia/TAIL_REPORT.md)

| P4 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_tail_transport.py` | `c9ffffaa08638357739ecf34839c20223ac04ada219b6b95060eab986c902472` |
| `tests/test_ia_day_tail_transport.py` | `d6ab1f34b510bcc7520f3a2d42af38d816bc9bc428b7e53047434e001df9d948` |
| `ATTENUATION.csv` | `e8f71496f1d0b12edd553efed8d1d4d24111cc02677c9f311e0cdcf5985387d8` |
| `CALIBRATION.csv` | `f966de0ead5f7e14e40ab83f3678023322ec926d4f4c84ad0cee8963e638e650` |
| `COST.csv` | `dcf5b2d159fd114b5862f0d0c92537f84014b8065b4a96bf560a5a46b0085c59` |
| `DESIGN.json` | `5bf6ee27ab53a2b96761d1e0ff7f064b13a4b71690138702b734c3fc0bc63e18` |
| `HOLD.csv` | `0260dd6a33a922407ff45f4be7464a688bedb9c983d6feaa34ac03607783ae24` |
| `MAPS.csv` | `422406ac4f45ee299f159e5c4ee5a8cd02298c707d0e81edb7a74b4220db6e14` |
| `OUTCOMES.csv` | `50ea9c382f72d20b6e4418e0f25eacd9e36d5e3277be6415941aa5bcf10bfbf7` |
| `PAIRED.csv` | `b80381566f6c518695bc0326d14fe47aebf04dad85c18784253a9c17d099fc89` |
| `SOURCES.csv` | `0ca49cacda4adce6aae131f316dc14c8fb3daa9c3881e3358e92e8e26257e90a` |
| `TRANSPORT.csv` | `3450e41f92198c44ba916ccd5a0777ffdabd3e587378ac46f16b6b68f17aa590` |

## D2 weak support and fitted geometry

D2 passed 17 targeted tests and the K20 pilot completed at 06:03:31 UTC. Full Gaussian J remained 0.05 across all cells and frames. The mean effective FIT-PCA support of a population residual PC increased from 2.06 under the separated factor spectrum to 7.14 with near-degenerate residual eigenvalues. The full mixture had the most useful hits in all six cells, with no clear capped-loss difference from raw LR-JS in the paired pointwise intervals. Changing ocd axes in the separated PC-sparse cell reduced useful hits from 9/128 to 2/128 and HOLD alarms from 15/256 to 6/256. [Report](../../results/pca_night_day_20261225T025421Z_ia/GEOMETRY_REPORT.md)

| D2 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_support_comparison.py` | `afabeaa8f02a55249bf95be335e3df7fd66f21ff4b7d6a78751e85128f985076` |
| `tests/test_ia_day_support_comparison.py` | `040d1ce8a7499c0b62c2cb49b1fe5631769c4fbcab788c9567258eb5f50559a5` |
| `CALIBRATION.csv` | `3ea48fbf920c8cd14d58879b4c33b2339544236e7aadd94e65c2d2ba9b557554` |
| `COST.csv` | `1a62bf5bd5b1b59720c339cf0fd70bb3793939f30bb4a23fd1aa3a006519d874` |
| `DESIGN.json` | `e7120878190d9daf810056f9a3dfcb34749ffc10922319dc64ed1f620c2370a6` |
| `HOLD.csv` | `846d2df202dc4a37793e051d1b615bc6933e846d06e7aec425d8c986c8bb1d2f` |
| `NORM.csv` | `6f293d29cd628059c64af0caead31d2a3bb50f9cfa658ccaf5f144de95264383` |
| `OUTCOMES.csv` | `a5a6d1cb7953599671484dd1df445fa39258dd681cc8bcbdf12f8586c065d06e` |
| `PAIRED.csv` | `3e5e3ef442649256afc9d00f4c65a0142130643fbd5e6e514095abce3ccc3b11` |
| `PROFILE.csv` | `779b89297e1f51185099c32ead2bd40d7fb74e82349c2bfd27a9e419adc278ac` |
| `SUPPORT.csv` | `67789a1d6ce800321950841714acc4af38f7ad0a4029be8913ec26b8a1c6130f` |
| `WORLDS.csv` | `e951e20aa256ff926d0c23b29fcbb5f940842d321f7f1e3627b30309c2e4d3a7` |

## C1 joint market and residual calibration

C1 passed five targeted tests under the frozen candidate from effective model `claude-opus-5-6`. The K97 pilot completed at 06:10:03 UTC. At nominal 5%, NORM balancing of the same raw joint members raised useful market alarms from 0 to 128 and from 2 to 127 out of 128 in CLEAN and QUARTER_X2. Sparse residual counts were 0 to 0 and 5 to 4. HOLD alarms were 0 to 0 and 2 to 6 out of 256. Joint RMS improved observed residual recall and had 21/256 scaled HOLD alarms. The report retains the realized Gaussian J under scaling for both targets and the per-arm achieved risks. [Report](../../results/pca_night_day_20261225T025421Z_ia/JOINT_REPORT.md)

| C1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_joint.py` | `262e5cdc7f46cf3775112a14a3445cc797caaaf80be8e92000fa1505e8c37bea` |
| `tests/test_ia_day_joint.py` | `8438c07cde90410259c10b4d08efcf46af82ed7af206c924f15faca7b4051543` |
| `CALIBRATION.csv` | `6cf3c0d035a325d6ad2a6b9c089a9ea9077ae823174e67d88f3af404c09de6af` |
| `COST.csv` | `f0bc7f4f586e123b5c55acd9432207380d1cb911e19cfbf3510866343e10b73c` |
| `CROSSINGS.csv` | `ea9a5856f7c7950ce9ebc79596f2eef81a32a40027ab426e057484b7b2f76b43` |
| `DESIGN.json` | `30ad3a04b7593102820c3483218a075d13e00412da2b712c03b5b8d0cfea7b9f` |
| `FRAME.csv` | `50c5aa3c95beb9f602548c30e3f8fb0543f8b5df6ce9968e7c1180aeb2245895` |
| `HOLD.csv` | `739d046be0f10f14b4c01830c2c9cbf9ad06e3f56705a73e7ae7a0583f17fdbe` |
| `NORM.csv` | `13796f9e49d2e35a514def6256519b3c5d490d5e060a3111e0d78dc2073d2dae` |
| `OUTCOMES.csv` | `e01f209eeba47a6003ddb402c959e7b9a7b7bc467c104320782a833637854d60` |
| `PAIRED.csv` | `ad1ab9032f326f3ce34194239c007d016aeb54189b89e0315571d30cd7bbcc1c` |

## C2 factor rank and eigengap

C2 returned a complete diff under effective `claude-opus-5-6` and passed 12 targeted tests. The frozen K20 pilot completed at 09:24:30 UTC. FIT chose ranks 1 and 3 on the separated designs and rank 3 on both weak designs. The leading block retained 99.03% of market J in separated rank 3 and 79.98% in weak rank 3. At nominal 5%, balancing the same joint bank increased market capped loss by 3.70 to 7.63 days across four designs. The residual loss fell in three designs with pointwise intervals below zero. Reported risks differ across arms. [Report](../../results/pca_night_day_20261225T025421Z_ia/FACTOR_RANK_REPORT.md)

| C2 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_factor_rank.py` | `2ae7c2ae8224e007c755aa8098063f19157ac25088861581844ee98f70b0d9d1` |
| `tests/test_ia_day_factor_rank.py` | `51c5d60d2a5c841bc25882808c452064efae9d1af18c87423ae5449f7ef0ff4d` |
| `CALIBRATION.csv` | `7fc6756b2c0c3fdf6a50fb82f19ec0e96abac35d6b450bd958e680fa7ef9bd3e` |
| `COST.csv` | `fafffb3a814ae643234d62eb0a138503102f879516d02991fe16a177cbf17993` |
| `CROSSINGS.csv` | `424c1b7b35b99912d8ba025c2ef34f87000daadf605a6d8bbe2b98620abd12f0` |
| `DESIGN.json` | `dd2308d109749e7f54b513260eee00f4a5423068c552af4989aa4856ebf3f659` |
| `GEOMETRY.csv` | `6d5c720526cb630b869437000ba8389d42e54c9626cde2f1e1aa58213ecd55cc` |
| `HOLD.csv` | `81e22d701a91b886266c361f75a640d1beda7901b0fefa1a5ceb788832444a31` |
| `INTERACTION.csv` | `ec0b74f446eea2abe1d72269eb88ba6eb616462e453a0d393591089dbfbadad6` |
| `NORM.csv` | `1d7ba300f8baebe366b1e438a9879c09fb54790cb6329ebdee85ad6982496053` |
| `OUTCOMES.csv` | `85abe2f425c4abb16ca14e5af60830f6308d8435750b41e65733d9c59ccd272f` |
| `PAIRED.csv` | `8b42e4d69d485c2fa736dbeb9bb09d8e4680457feb4492ce48d6fc59866bca91` |
| `SELECTION.csv` | `cd5e0640cc5db1672a028800c166d82aaad4e196111476391a377da1bc0aa0aa` |

## B0 frozen-representation bridge

B0 and B0-R1 were delivered under effective `claude-opus-5-6`. The bridge compares identity, PCA, seeded random projection and imported frozen latent panels with one causal LR-JS scorer and per-representation strict CAL epoch thresholds. Cohort pairing checks source and access, ordered input paths, FIT, CAL and clocks, with a retained-dimension policy. Raw panel digests are computed from the current input values. The supported latent import factory verifies the original cohort digests and availability bounds. Its caller supplies the upstream encoder and causality contract.

The authored regression failed at the digest comparison on original B0, then passed with B0-R1. All 19 targeted tests passed, including 12 for the bridge and seven for the shared design. Tests used synthetic fixtures. The result qualifies the CPU interface.

| B0 source or patch | SHA-256 |
| --- | --- |
| `experiments/ia_day_representation_bridge.py` | `54825b891b69afe4ed01b40f50577bd376946e35cfc606ac44a3c8f84c284673` |
| `tests/test_ia_day_representation_bridge.py` | `fb4f5dd5c8219f65a16164c2cc4cc73a1b4f28defd852304a63d4a4e3b767d38` |
| Original B0 diff | `1ac6ec42c4b7e6adea381a3edac999cf7134485b759f0dc52f86d739852a9198` |
| Incremental B0-R1 diff | `dcb57b0320253034690f774c752e948698c02edc5958655b54808ca47809619f` |

## Q0 fresh operating matrix

The Q0 diff came from effective `claude-opus-5-6` and passed seven mission tests within 39 targeted tests. The K97 run completed at 09:35:41 UTC. Independent DEV selected the balanced raw joint and physical RMS, and excluded the full mixture at a +0.13-day loss change on its claimed cells. At nominal 5% the balanced joint reached 512/512 useful market alarms in each Gaussian stratum. The scaled HOLD rates were 61/1,024 for full raw LR-JS and 63/1,024 for the balanced joint. RMS lowered capped loss by 5.20 and 5.48 days in the clean and scaled GARCH-t7 residual cells, with more HOLD alarms in both. The comparison preserves distinct achieved risks and the original three CAL operating points. [Report](../../results/pca_night_day_20261225T025421Z_ia/FINALISTS_REPORT.md)

| Q0 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_finalists.py` | `6ba0632c1f3347f4a2a5d4ed78f160d92a718d9987ecc2161306d48bb4e15a89` |
| `tests/test_ia_day_finalists.py` | `243960cf3eb2595a1a1bf889a63c919ddbc30c8764930fa427cc3b9c5859ec66` |
| `CALIBRATION.csv` | `3e38f5719195806f33667a549f903b9b9a0fa1cce4ca5eceb44b43ace178ad4e` |
| `COST.csv` | `9364c3239b1787facf6313e7813e47a6d35c4970b89aa993ec0b04c2f8bb1553` |
| `DESIGN.json` | `3140ca7933b0e00135d674fd51193b817bafa9907414b54b0ba7875215958ef3` |
| `DEV.csv` | `dbb9ad64dea07fbf7aacaadcc52c9fe29593ff694edbdede29c7338ee04bdc43` |
| `DEV_NORM.csv` | `6461ace5c7ae6e08de8107a67a49820babe4f42bd57051e1400c8ba2b9819e45` |
| `HOLD.csv` | `05aae29867f1a0e5047f65c6c2de80cb7dd08cf1866647742edde0f25b1b08f5` |
| `HOLD_PAIRED.csv` | `f3bff60602868b95f01c5a0bb3bd4e4fd6bb4a9c2cdff19ce7d6daed3bb020dc` |
| `NORM.csv` | `ccbf093538431bd4017e7bf1c90d7977f8fc16def6adc71a35271b42ae103bb1` |
| `OUTCOMES.csv` | `f4b0445bd3556c5b67533631aefca30302a291c472c822ee25eaba89f1c5e67a` |
| `PAIRED.csv` | `9ac337a77b7854df754f481c54c79ac79fd497be359294a73571717bd34d96c2` |
| `PROFILE.csv` | `53f6fec3066e7cb1295cf068a8b927728309ab412a86694e86d7877535f5e548` |
| `SELECTION.csv` | `90100e285abac5c7f61158ddb789209453adb1a081cce609e0b74016672fd61c` |

## T0 AR dependence and causal residualization

T0 returned a complete diff under verified `claude-opus-5-6` and passed 18 mission tests within 28 scoped tests. The K20 run completed at 09:42:51 UTC. At nominal 5% and coefficient 0.3 the residualized arm changed innovation-target capped loss by −11.36 days under Gaussian innovations and +5.30 under GARCH-t7. HOLD alarms fell from 14 to 11/256 and from 13 to 9/256, respectively. At zero AR the two targets gave identical outcomes. The nonzero-AR observed-level target changes path J, and the GARCH-t7 J readings are Gaussian references. The comparison combines AR filtering and a separate FIT residual whitener. [Report](../../results/pca_night_day_20261225T025421Z_ia/DEPENDENCE_REPORT.md)

| T0 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_dependence.py` | `d0d9243f0590ac5cb5f113c8426706ad07e95333ca18deb949351836e6e6b0a5` |
| `tests/test_ia_day_dependence.py` | `cae6a7ed79baa64d223e8bb466ec08e466be4f29b8d5effcc5bb78ab0e75edf2` |
| `CALIBRATION.csv` | `9da9fac6f9cdf5d8cfc5713655d1615a5a556f9cd36414fff2eece98514714d4` |
| `COST.csv` | `16c9927fad72cfee96c0fc92669f4a13f20ce845b76206d5c1519bb3935da8fe` |
| `DEPENDENCE.csv` | `f1e03c64d173ee592bb42eb7b7ce3d9074f8e7352fc8a3ae017b127429df0972` |
| `DESIGN.json` | `7a5c2f6abce3831b01571a58197887bb9130e5079d216abb68b39c30ebf1d80f` |
| `FITS.csv` | `141e307a9bbf307e4daf5532ab930deb9dde0b83bd57ca72b1022c40d8db47fa` |
| `HOLD.csv` | `751baf3b35213a5d7f19c262eab7990aa955762713e5f0954f2562fb93cfc04a` |
| `OUTCOMES.csv` | `1e8ca8d5d24f066117a871c0e9ed5a6c9bb7f07aac3ee192975118bc0ba4fd71` |
| `PAIRED.csv` | `c2a07cb15568cf916217cbcbe560deaaad5972461de205743dd32bc681cc45d0` |

## F0 bounded K97 and K239 extension

F0 returned a complete diff under verified `claude-opus-5-6` and passed nine mission tests within 21 scoped tests. The full evaluation completed at 09:52:46 UTC in 88.94 seconds, with 364.82 MiB peak process RSS under a 2 GiB cgroup limit. Both cohorts retained clean full J = 0.22314. At nominal 5%, the K239 balanced bank had 256/256 useful market alerts per stratum. Under scale its HOLD count was 31/512 versus 40/512 for full raw. The scaled residual RMS loss change was −10.21 days at K97 and −0.12 days at K239. The cross-width change was +10.10 days [5.62, 14.57] with independent cohorts at common nominal points. [Report](../../results/pca_night_day_20261225T025421Z_ia/DIMENSION_REPORT.md)

| F0 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_large_dimension.py` | `b98a5608a4288eccf1b58938d19696df0fed1e1cff01a921225b6bf13d041167` |
| `tests/test_ia_day_large_dimension.py` | `db330d3dc0935b4b13da9f4151574eefc60e78f52922e066f41937df5714562d` |
| `CALIBRATION.csv` | `ad9cca5e736d505a806b3a780e3a76595c2bc30aa2d75e016345906f3a8d0897` |
| `COST.csv` | `9d0790ce8199cf61f5b04ea9adfa8ad98fef78b0fa6448a8bf79697bcdc3039b` |
| `DESIGN.json` | `1e7c2843a1085176065fe986b51a64c2d0133466d4ef635ee2ce907502bdd86f` |
| `DIMENSIONS.csv` | `657e4aa78002fce943d5b6849d1803587c65afd88e185179244472df2be0cbd7` |
| `DIMENSION_CONTRAST.csv` | `a479c676ee7845d1b9165aecdee81ed9d12e01173478a88dc1111746b4890bbd` |
| `FRAME.csv` | `0cc295872cfbee6e97005df9459d35aeb77600f63b27e28e9b934cc063f435f1` |
| `HOLD.csv` | `e700af52b5e17c878403a3ca0d2d16be445f59be34bdacbeb6d0c69f784774a3` |
| `NORM.csv` | `c5b010f4d703e84b3c46f9771933c561eb883908ddce2ee7fe99aca2a0494971` |
| `OUTCOMES.csv` | `37af71539a728c92fce2366551efe77b8a832a2d126c6b6373dd23bc1b47e36b` |
| `PAIRED.csv` | `8b1491b35127688648c32979a280c4fa28a062a33bbdc87b6ecf1b36308ab372` |
| `PROFILE.csv` | `22a6988a256fa9485428842dee57d90832452439b1a2f50425d4a841aeb0a982` |
| `TARGETS.csv` | `5b059f896671341b03008b9b7678fd5eb7ccc10c0cf20d0d47c06c6e85c45dff` |

## Q1 transient duration and first-hit endpoints

Q1 returned a complete diff under verified `claude-opus-5-6` and passed eight mission tests within 15 scoped tests. The K97 run completed at 10:00:39 UTC. At nominal 5% the balanced joint had 39, 367 and 512 first alerts by offset in 512 QUARTER_X2 Gaussian market paths of duration 32, 64 and 125. The historical useful window counted 90, 404 and 512. The 32-day scaled market shift added 55.58 capped days [52.91, 58.26] over duration 125 within the joint arm. RMS changes on the 32-day GARCH-t7 residual target had intervals spanning zero. Common thresholds, the early-hit denominator and the per-class loss sum were verified. [Report](../../results/pca_night_day_20261225T025421Z_ia/ENDPOINT_REPORT.md)

| Q1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_endpoints.py` | `0e3b0e807f5b6ff186d3be52d4c36db226935665157e6d6a012f77022637da51` |
| `tests/test_ia_day_endpoints.py` | `56c42b976faf72cb8964d8c0fe54effe339e4bba67b4f7af4f12088b1f46c6e7` |
| `CALIBRATION.csv` | `b8eecc858ccf1ccac1b4a6eab7b9bbd324889c07a5943d5dba2af23c974685f3` |
| `COST.csv` | `ffd2d3980aa3d3946f24a6d0cd8cbfd88ad027ae2b750c5495dee1a4cf8e785a` |
| `DESIGN.json` | `aa1b686d217a84b3a8f5784d0f24d3dcd183b7de2555ad030b9f890d26c9c8ba` |
| `HOLD.csv` | `eeb79fb7c735db781c717fac79b7534ae9391a599a7347cb56590ab5acceba00` |
| `HOLD_PAIRED.csv` | `813a808b9fb396f85099b51206820942c15cd724cbb2d484fd49fdf2aec190e2` |
| `HOLD_SURVIVAL.csv` | `7be5cacac83173811740ceef720c1ed903bda8adb7796340d1a7de8704e950b0` |
| `NORM.csv` | `3dd1c2f57c8dc82e5cbf7e3b50efcadee110129d34da4d07bc81dfe273afe82a` |
| `OUTCOMES.csv` | `9e19d3089338889d959fa2aee1689c8fbe17b2f6331b6221f4ee09be79953744` |
| `PAIRED.csv` | `a55e8856728af592b7d6c2d0e95f286d93304ca925e792eb9c6a6e84502576d2` |
| `PROFILE.csv` | `60f9fdac0231cacc3a385a03beeee0c8674296a7a36389a90117208f5c4cb484` |
| `SURVIVAL.csv` | `2aa282c79e67132279e21764b4d2b0674633aacf760815088503c47bad864d91` |

## T1 prediction and physical RMS

T1 returned a complete diff under verified `claude-opus-5-6` and passed 19 mission tests within 37 scoped tests. The K20 run completed at 10:06:42 UTC. At nominal 5% and AR 0.3, the scaled RMS-by-residualization loss interactions were −16.48 days for Gaussian and −6.63 for GARCH-t7 under same-stratum calibration. CLEAN-cutoff HOLD tests on scaled fitted residuals had 253→19/256 and 177→12/256 alarms when RMS was added. The corresponding matched risks were 12→15/256 and 8→11/256. Oracle comparisons are labelled as offline. [Report](../../results/pca_night_day_20261225T025421Z_ia/INNOVATION_REPORT.md)

| T1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_innovation_run.py` | `24e0d8d067721bbcae4e0ad4e487f027434ffb4c3e9c505d7d77a04cfdffef1f` |
| `tests/test_ia_day_innovation_run.py` | `6f0c82b392ad2b62c106b57bf792760700ac10e71fd5e9e1bddf7157454aff56` |
| `CALIBRATION.csv` | `eabf1b87a0eb8e101e9f14fec3edcfb5ec398213abb2006d0c0be6d3e5ec7e87` |
| `COST.csv` | `076d91bd17bb59bc3da575f3b30db07b9dcbf4e45f7a41a2c4dfce525bdd3c11` |
| `DESIGN.json` | `b731fe6d1992b4911cfc956dadcab2fc7a37702a39c6c972227a0e43af0b3967` |
| `FITS.csv` | `fe5f6a66d644f594cbe0a23dc98538bec819f0113889ca453e1477b44945f5a5` |
| `HOLD.csv` | `2d1109ac8f27173866a8cad713805daba2f48b63b75e7b4a967e5794a46a1d1e` |
| `ORACLE_DIAGNOSTIC.csv` | `ffb402fdec19b2126264c73b21a6ce86463aca4a33de1f1103534f671b32c83b` |
| `OUTCOMES.csv` | `9f077b518ee7380bb06d96d226ec62ac45e2b7370efd72ce598048da35e8d5a0` |
| `PAIRED.csv` | `8597e8df031e8a608afe7e422872b433b8cb57859a62158f1d155b3dd5158e16` |

## F1 fixed-map retained information

F1 returned a complete diff under verified `claude-opus-5-6` and passed 14 mission tests within 23 scoped tests. The offline run completed at 10:12:20 UTC. Full-map relative retention deviated by less than 9.8e-15, and the 72-row F0 join agreed in mean full J within 8.0e-15 relative. The leading 32 fitted axes retained 32.97% and 12.14% of clean sparse-residual J at K97 and K239, with 76.26% and 51.33% explained variance. Under scale at K239, marginal leading-axis market retention was 13.00%, and its share conditional on the trailing block was 99.08%. The join preserves the fixed-map, score-bank and causal RMS readings. [Report](../../results/pca_night_day_20261225T025421Z_ia/INFORMATION_GEOMETRY_REPORT.md)

| F1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_information_geometry.py` | `b57ba30d08bcda7401722c27a8d15bbfce2f6fed00ad83f5550acf00bf49ef8e` |
| `tests/test_ia_day_information_geometry.py` | `001426cb44eb5a7344b1db92b93373c07ab91dc7b4b2c754470a0bb72e52c0dd` |
| `COVARIANCE.csv` | `cd17dfa7a345f7abe13cf4efc342e329e6e24c5e71d1d2217e121aa76d71b1a0` |
| `DESIGN.json` | `110b6188dc2da8c9f827827ad61f7cd03ee7b221ce81e2dfda5158e3226898b7` |
| `GEOMETRY.csv` | `2b7e706a44d3a1ddf31687a9aee3fc63eb559828f259c235fbfd5b3f87077c88` |
| `JOINED.csv` | `8aec3e08b699cb81887c3d8bc1ecfb3850a85eaedc62d0ea076855fe53208641` |

## W1 traceable evidence export

W1 and both corrections returned complete diffs under verified `claude-opus-5-6`. Two original negative-path fixtures failed during request construction. W1-R1 corrected the fixtures and updated the pandas axis argument. W1-R2 removed one inline test comment. All 19 tests passed after the final correction. The frozen manifest has 14 requests and produced 23 rows. Each of the 20 numeric values matches a unique row from one of nine hashed aggregate tables. The corrected export reproduced the original candidate byte for byte. [Report](../../results/pca_night_day_20261225T025421Z_ia/EVIDENCE_REPORT.md)

| W1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_evidence_export.py` | `879887c9817bc6e368d416f8c2ede3ce1ae29eb55ec02e58f1f01efc3b5a2c7c` |
| `tests/test_ia_day_evidence_export.py` | `a88a9bd1393a8578f14718489d6f60080623fb807afc8b57242a48700fe756ee` |
| `REQUESTS.json` | `017dddc41a477f3611e9d45f2990c4b20228c872d475073081cfc5ae138bbd3c` |
| `EVIDENCE.csv` | `3a114f77099bac24a2523790d0c07e80916e238ee50451824eb9efb95b8dd9c0` |

## I2 prior concentration and mismatch

I2 returned a complete diff under verified `claude-opus-5-6`. Eight mission tests passed within a 14-test run with the I0 prior kernel. The independent result audit reconciled 96 frozen cutoffs, 252 endpoint rows, 35 evidence rows and 209 paired contrast means. The frozen K97 CPU pilot finished at 14:28:26 UTC. After 33 observations, matched mixture KL was 3.58 nats for 64 uniform atoms, 2.52 for 256 uniform atoms and 3.59 for 256 concentrated atoms. On the held-out law, mean working gain was negative for all three banks. At nominal 5% the energy control detected 76/256 held-out paths versus 36 to 44 for the banks. The larger uniform scan reduced capped loss by 2.70 days on held-out directions, at 29 versus 24 HOLD alarms per 512. The study covers the declared finite laws and one held-out draw. [Report](../../results/pca_night_day_20261225T025421Z_ia/PRIOR_MISMATCH_REPORT.md)

| I2 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_prior_mismatch.py` | `42bb48c4fcc34bd35d871df1aeb7ceaf8052342900876ee2b8d08d547026b7d5` |
| `tests/test_ia_day_prior_mismatch.py` | `caa9f45a484bcbe3c8a794685b01bb7a19712c417293c66dd0b8c6b97c432403` |
| `CALIBRATION.csv` | `51e818e2e5a44832c806c3152188883aaca411ac20e063d72d878db7f9f52739` |
| `CONTRASTS.csv` | `edf9e8e705d40e6195e5be369d7ad4ca91a9f73e39c674a90fef48692bde5764` |
| `COST.csv` | `8bcb296708aa5e68453cc0c2b3798c61cabc66131d8a3d85a9d7a8089d138ae8` |
| `DESIGN.json` | `598814fb6197cb087848b10facb0708a9321d6c1f9bf56d11e4901085b1ca9e8` |
| `KNOWN_ONSET.csv` | `c9809d7b4155bd7a1f22a91b5747e1a01d3601cc713b9666d8d14041aad7ba2e` |
| `MATCHED_EVIDENCE.csv` | `8b69d46d04541b9b66f097dc8229e580d912de4324123e4c9231a49a5798c9cb` |
| `MISMATCHED_EVIDENCE.csv` | `befa51d27de40b206c0353c340c02b408fa65202329d638728b61b677827d7e1` |
| `ORACLES.csv` | `ce76f0607fb60419cc062cc5e49a2a3bce13d45ef8bebdd307ad458d3041f86e` |
| `PRIORS.csv` | `131f12f2976aebf6ab56087e45956edc714124ed635e173541b620a490f9d603` |
| `SCANNED.csv` | `bf16c3e54f7278a848180e4c2357df714919a6affd740ae7f8134728e1db347f` |

## B1 representation and readout factorial

B1 returned a complete diff under verified `claude-opus-5-6`. Twenty scoped tests passed, including eight B1 and twelve B0 tests. The frozen K20 worker finished at 14:38:20 UTC. The audit verified 27 cutoffs, 81 operating rows, four cohort identities, 12 analytical rows and 162 paired contrasts. At nominal 5%, changing identity from the mean to the energy readout improved covariance capped loss by 60.25 days and worsened location loss by 39.33 days. HOLD counts were 37 and 40 out of 512, respectively. Eight-axis PCA retained more covariance KL than the seeded eight-axis random map. The PCA energy arm had 3.76 days higher covariance capped loss at 14 versus 23 HOLD alarms per 512. Results are conditional on one FIT draw and one projection seed. [Report](../../results/pca_night_day_20261225T025421Z_ia/READOUT_FACTORIAL_REPORT.md)

| B1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_readout_factorial.py` | `b50c788e3860a2055a1cf132bc2af67a59564a9e4ee74d994e63d4979809af81` |
| `tests/test_ia_day_readout_factorial.py` | `f5ea5d836237a92b1eb6d26fe930653dfb717d7ad7e1c0e8522bc6a66f929b35` |
| `BASELINE.csv` | `0d04290af1ae53c96c1279e81ba66f7562db61aa3c1dbd3467840985943fb2b5` |
| `CALIBRATION.csv` | `1e6d8f2f982cb2506a9621246513d4efbc9dc6624012a311bcf429ee90ba3e7a` |
| `COST.csv` | `5e91a0b4b85a8094bc353e168f40b19e8eb416db35aaf276ce2de1817b408a35` |
| `DESIGN.json` | `76dac429bc999b1f13f6d5ce9b5fb0cdf8911cbd903593f7ba912f1d02628580` |
| `HOLD.csv` | `b74bdc7e3d4805e118a4a9ae83ae23e398b7ed19393d3862c3441117bf031b8a` |
| `LOC.csv` | `b5088d47dd6b1a697b4ea08791a1d5e115c7867f2e2034b5de098863b942dd11` |
| `PAIRED_HOLD.csv` | `2089e6ffef379ec3b0fe2ea29ccb844e825e956306e86a0060e7250076339505` |
| `PAIRED_LOC.csv` | `f1b769ac939d4d05b3ee557cff0c7d0074008424c95335a5f53e7813ddb1ebb8` |
| `PAIRED_SHAPE.csv` | `eee89e6341b9b9773668d0924330cb5b2aef497532ba1010d8c6938c07965590` |
| `SHAPE.csv` | `51035e66c905dcd39459ca8d8339cf306eaafda3fe29f784b6a98a50047590d9` |

## F2 transform order and equivariance

F2 returned a complete verified `claude-opus-5-6` diff. Eleven F2 tests passed within 32 scoped tests. The frozen K20 worker finished at 14:44:38 UTC. The audit verified eight identities, 30 cutoffs, 120 HOLD and ALT cells and 96 paired contrasts. The highest exact gap on DEV_ALT was 2.06e-13 at tolerance 1e-9. All exact complete-pipeline comparisons reproduced the measured endpoints. On the scaled stratum at nominal 5%, rotating the frozen-unit dynamic arm added 27.74 capped days [24.62, 30.86] and moved HOLD alarms from 13 to 20 per 512. The complete-pipeline change combines the new RMS basis with the fitted map. [Report](../../results/pca_night_day_20261225T025421Z_ia/EQUIVARIANCE_REPORT.md)

| F2 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_equivariance.py` | `d6d20deaa1f58b6a34ce2856bb0ce9aa6f9a7f30282e159b49a307184fcf2d0e` |
| `tests/test_ia_day_equivariance.py` | `8a3d62ded4f24bf6995a7aa7bd17e7ef4137b78204dfaa992670d94da90c7c86` |
| `CALIBRATION.csv` | `b5d16ce14148cae850871cffc3bfd7306c5cabdccacc02394b2d3e924616b2b1` |
| `COST.csv` | `1ccc39e2767923d032a01bf002245741de6aaf15878575694c3d4b00a991176b` |
| `DESIGN.json` | `f7d84f0651cdbc738be59dc8bd892d0cf572edbb96fd568852321a4b46d2901c` |
| `EMPIRICAL_GAPS.csv` | `ec600961786ab8b67b7b2b76c12a9b5631978598926521071d2ce0f2e007642e` |
| `EXACT_IDENTITIES.csv` | `e7ad0d8d41a67ae912efb5a379adf46791c07843c2d56d01e2523f811fcf3bfd` |
| `FRAMES.csv` | `f43d2f63c09e871b7c4162e0ad3357d8673bda0c51d8524677e3f9659a301f5b` |
| `HOLD.csv` | `f2be78f7de648515835bee55af57cd3112522e2a6afe088428f35614fe3d75c9` |
| `OUTCOMES.csv` | `e8dc58063ff42321bfc73431a92696304a887de5e74e1ba52db6740899de10dc` |
| `PAIRED.csv` | `109d22eaed4a8bd3b5166c62cd9e23a7047f825d1abea092968c630f0f0305dd` |

## P5 synthetic donor transport

P5 returned a complete verified `claude-opus-5-6` diff. Eleven P5 cases passed within 21 scoped tests. The frozen K20 worker finished at 14:55:32 UTC. The audit reproduced the donor and FIT byte digests, verified 12 CAL cutoffs and 48 HOLD and ALT rows, and reconciled 60 paired estimates and 24 conditional lag expectations. For latent squared returns, lag-one correlation was 0.0913 with 16-day blocks and −0.0013 with iid rows. In the scaled stratum at nominal 5%, the paired RMS capped-loss change was −7.80 days with blocks and −29.40 with iid rows. The block-minus-iid change in the RMS effect was +21.61 days [18.21, 25.00]. Static-to-dynamic HOLD counts were 17 to 9 and 24 to 19 out of 512, respectively. Inference is conditional on one donor, one FIT draw and the cutoffs. [Report](../../results/pca_night_day_20261225T025421Z_ia/DONOR_TRANSPORT_REPORT.md)

| P5 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_donor_transport.py` | `6bd71b4a8623c6e3eb5973a4c8688f1ece87e7e135c601e4c167c4146e1f2055` |
| `tests/test_ia_day_donor_transport.py` | `50f25ee98bd39fc247e5bc5e9d982aa6dc1130ec3868de372985a26ebf9c2f7f` |
| `CALIBRATION.csv` | `e038942180832c7fafa36480984fde4dfe3d90fa6fb99426eec4065a53fbcbb0` |
| `COST.csv` | `3d2cb27153f04386fce4c6c1ec76b54dbc602d9c87208e4b64919cb3cb62f7a2` |
| `CROSS_SECTION.csv` | `23e96ce3b7c1f5bd5c57fa10c9f2b63857b2d5dbfa5a4917fa861e397fd4c2f9` |
| `DESIGN.json` | `e58748ffe7ca35381f7a1f9c844a10fe008ec224963df5229df5dece7d6ccd6f` |
| `HOLD.csv` | `4bdbde340aaa4f83882ec14c43e2a57c731819f1755ec7031e7eb19f5995faed` |
| `OUTCOMES.csv` | `ca904410d545b0451bf2409850abe058ebffeeefc6ff2bef7f8eb4bc186f7885` |
| `PAIRED.csv` | `3bbb24d9741f8dd47eac54f04901b8d5eea0b58d417270ca58176effff664b29` |
| `RESAMPLING.csv` | `4b4657bf9cf69a3e532856baf61f44145592fb5eadac79cb887194333e06b5b8` |
| `SOURCES.csv` | `de3ba8e262e6dff2176b9b6bd920f64a85a6970be96eba04fb7fd9d1ef11ba51` |
| `SQUARE_DEPENDENCE.csv` | `4a3882b0dc2e15fc5d37a54527b7af8b51235854e45d80a2c3e0d8fae3668e11` |

## Z1 finite-shift angular information

Z1 and Z1-R1 returned complete verified `claude-opus-5-6` diffs. The first Z1 response explicitly superseded an incomplete block. The original implementation failed the K97, J=10000 stability case. Z1-R1 retained the test and tolerance and added one bounded refinement, which resolved the case. All 51 scoped tests passed, including 37 Z1 cases. The eight-cell diagnostic finished at 15:01:05 UTC. At raw KL 0.22314 nats, the angular ratio was 96.54% at K20 and 99.26% at K97. The local Fisher ratios were 97.53% and 99.49%. The largest reported numerical discrepancy was 5.35e-14 nats, and auditing all eight cells with a 800 × 800 rule changed the angular estimates by at most 1.24e-14 nats. The diagnostic concerns one Gaussian draw with a known fixed shift and known whitening. [Report](../../results/pca_night_day_20261225T025421Z_ia/ANGULAR_INFORMATION_REPORT.md)

| Z1 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_angular_information.py` | `469587b13ebc292bec0c3aa9ea3afb4c7881d6cef70cc6c69b162ef01db123ef` |
| `tests/test_ia_day_angular_information.py` | `5b3c993254c05318e234b2be21763bec02be1722fcca4fce93a8ba5037cad06e` |
| `ANGULAR_INFORMATION.csv` | `0e8ffdf143e49529d2de82db646c99541035ddfd74184a4729cc0788287aa5bc` |
| `DESIGN.json` | `8fa98e89f4987855fc95119a080552bc550188e6b5e4443518929aba2bbe7a7d` |

## P6 RMS mean self-attenuation

P6 returned a complete verified `claude-opus-5-6` diff. Eight P6 and 23 related tests passed. The frozen K20 worker finished at 15:07:27 UTC. The audit verified nine cutoffs, 72 HOLD and ALT rows, 288 paired means, 336 state decompositions and 26 attenuation rows. Observable and privileged variance-only RMS shared identical CAL cutoffs and HOLD first-hit counts at each alpha. At nominal 5% in the scaled stratum, observable minus privileged capped loss was +2.33 days for the persistent shift, +1.15 for 32 days and +2.60 for 64 days, with 51 HOLD alarms per 1,024 in both arms. Observable RMS still reduced the persistent loss versus static G0 by 35.91 days, with 51 versus 62 HOLD alarms. The squared-shift term remained in the rolling state immediately after episode end. [Report](../../results/pca_night_day_20261225T025421Z_ia/SELF_ATTENUATION_REPORT.md)

| P6 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_attenuation.py` | `64d9f0e34349ca6438e20289f768b8e0455dd1aaf51bd280eb841713a24db6e9` |
| `tests/test_ia_day_attenuation.py` | `44277fd87452ba2ecbda8adda85991bb16ea274c041796ed8765eb6b4858bde1` |
| `ATTENUATION.csv` | `f1b0c16ad2bc065f0052de71a44378a83721df33e548024cc87244f08c53778d` |
| `CALIBRATION.csv` | `230dc84c0c7b17274c74904aeff03ff4d21868495703ab28a745f1fe0752f588` |
| `COST.csv` | `ca15c9b9f6c02e6c1b6d50b1cf33a852dfc04928476123d12d48533b685e5d35` |
| `DESIGN.json` | `7f03438acbfaf78714220ad201140ac4d390a3ccc44b92f2b7be1caebf112e51` |
| `EPISODE_CONTRASTS.csv` | `67fb354e023763c3438c788a64fd84013614c3325f6eac653b4a9948c8ab0ad2` |
| `HOLD.csv` | `25d4422c1b09fdf871d3a9011c79fe8706539ffc67b7e28f019f2b2c8ad915e6` |
| `NORMALIZER.csv` | `94d8d6412333a4b6386168a89fab0e8d1b1bb8deee6ac33f3dae1a1a037c4206` |
| `OUTCOMES.csv` | `73ff2794641b110489b5a3810e9cd1c10d5b94ddac685fc59d60814f6b0d72dd` |
| `PAIRED.csv` | `8471a849af52b80eeae4475f3b1a65a68b07eddaf32273bb82a3f73cb15d5879` |

## W0 aggregate figures

W0 returned a complete verified `claude-opus-5-6` diff. Sixteen W0 cases passed within 19 plotting tests. The frozen render of six verified P2 and B1 aggregate inputs completed at 15:15:08 UTC. All three PNG figures were visually reviewed and all PDFs have one page. Strata, target families, arm contrasts, denominators, axes and pointwise intervals are labelled. The P2 static markers overlap exactly in CLEAN and nearly in the scaled panel. The paired panel provides the corresponding geometry contrasts. The inputs remained byte-identical after rendering. [Mapping](../../docs/MAPPING.md) [Figures](../../figures/pca_night_day_20261225T025421Z_ia/w0/)

| W0 source or output | SHA-256 |
| --- | --- |
| `experiments/ia_day_figures.py` | `5aff0a7d4b7fe356402189888a231f11bf38938280abc99396e421f40d2edab3` |
| `tests/test_ia_day_figures.py` | `27152c5e3631930befa9c690bd559373576a0f101e35f28f13af429b830028bf` |
| `b1_target_families.pdf` | `9b98d15dab795a79faff71be83fc80a49f54c87212abbb55c7f8a5d9f2a3e286` |
| `b1_target_families.png` | `cc06f14a11b3775e2a8b2b00022965ce04c276da4bad0c43dadc7b832593ae15` |
| `p2_paired_effects.pdf` | `8f291f18a1ab9fa407791a6db52431c4e86ee1aa5e2c1a451e69e21bce8230fb` |
| `p2_paired_effects.png` | `c460c0a8bdc97f52d855f1b958269612aee39c2bccd9d7bc4bdbc9f912ff528c` |
| `p2_risk_loss.pdf` | `4bc9e3038e61b2cf04d976e17e2b0855414afa2d499dd8c29bd2bc7d347dcadb` |
| `p2_risk_loss.png` | `caed246146e6ba26d7744f2a723a1869ba9a6b3e6dbf54d0e953ae000cdd243f` |

## Errors and Dead Ends

The initial design inherited a nominal grid that omitted 0.01 and lacked the independent NORM role. P0-R1 corrected both without shifting existing seed keys. P0-R2 removed three inline comments with no executable change. The provider refused P2-R1 under the five-hour quota, with reset metadata at 05:00 UTC. The verified P2 runner executed its aggregate pilot. The local first-hit checkpoint and complete transformed FIT mean vectors remain pending for later runs. D1's source hunk header undercounted one line. Git hunk recount restored its authored entry point and the subsequent test run passed. Original B0 could preserve a previous input digest after replacing values. B0-R1 corrected the identity at raw panel construction.

## Current State

P0, P1, the P2 aggregate pilot, D0, D1 at K20 and K97, P3, I0, I1, P4, the D2, C1 and C2 pilots, corrected B0, Q0, T0, F0, Q1, T1, F1, W1, I2, B1, F2, P5, Z1, P6 and W0 are complete. C0 started on separate FIT and CAL variability. P7 is ready for the next Claude slot. The timed idle callback was acknowledged at 02:59:07 UTC. Claude accepted the real D0 capacity probe after the 05:03 wake. The 07:40 checkpoint and the 07:53 wake were reconciled at 09:23:08 UTC after redelivery. The runtime is Python 3.12.9 and NumPy 2.4.4 with one BLAS thread per worker. The eight-hour and noon checkpoints fired at 10:56:15 and 12:00 UTC and were reconciled at 14:25:16 UTC. The admission cutoff is 21:40 UTC and the hard stop is 22:00 UTC on 25 December.

## Vigilance Points

Crossing the normalizer and covariance fit isolates changes in the working score. The exact conditional Gaussian population KL is invariant under the full-rank predictable maps in these arms. Working gain, target attenuation, and observed delay have separate interpretations. The early FIT replay initializes its RMS from the clean FIT panel. CAL and subsequent monitor paths use the same frozen FIT initialization with no future monitoring rows.

## Recommendations

Scope RMS transport to the tested passing worlds and retain the GARCH result. Keep the full-mixture baseline and ocd when moving to later geometry studies. The joint market/residual calibration and prior concentration or mismatch remain distinct questions. Continue to report paired endpoints at attained risks by nuisance stratum.

# Generation 2 closure (Claude Code, 25 December)

## Context
Codex (generation 1) lost the orchestration; a Claude Code `claude-sonnet-5-6` session took over as generation 2 owner and fenced the old one. All implementation code of this generation was authored by Claude Code `claude-opus-5-6` workers without write access. Synthetic data only; no native panel was read.

## Validated Results
Exploratory readings at width 20, one frame each; see the reports under `results/pca_night_day_20261225T025421Z_ia/`.
- C0: share of crossed FIT/CAL cells whose largest HOLD risk exceeds 5%: 0.16 static, 0.41 dynamic.
- P7: recentring after the causal RMS does not measurably change capped loss.
- R0: the fitted working score is not a null supermartingale.
- R1: GARCH-t7 cell only, variance-aware minus RMS anchor capped loss -13.2 [-14.9, -11.5] days at lower attained risk; Gaussian strata unmatched in risk.
- E0: with a known zero centre, the 1/alpha readings stay below 5% on HOLD; mixture minus product capped loss +1.4 [0.4, 2.5] days (CLEAN) with recall +0.022.

SHA-256 of the main tables:
- `c0_calibration_variation_k20/HOLD.csv` `8b127dc058c1fce8df59bba7cb416b5065852e8f7d1e13265b2abc446b6b2360`
- `c0_calibration_variation_k20/COMPONENTS.csv` `6504ed85351ef6355bab80ff90f687996a2d7b87e026ac795168d4281b0120b7`
- `c0_calibration_variation_k20/BETA_CONTROL.csv` `17f7f8e8a60c9b1e27f650f0679fc4d15ce7d87e1be8e4431ce40abff458bf3b`
- `p7_center_effect_k20/PAIRED.csv` `485c0db6e4dcf94021a8750a1e6946c3a4947c033a60b37cdbafa86ced3c50ff`
- `p7_center_effect_k20/HOLD.csv` `660a672837733fcc5afcad9981e59b25ae1da02d1a66f8319bedd9b0c02cc8bf`
- `p7_center_effect_k20/CALIBRATION.csv` `0cea10f57b371f17064574dad90a91ab2c019d1ea9ed0ca919723a74131c69de`
- `r0_score_risk_k20/GAUSSIAN_MOMENTS.csv` `52dd68892c27016d6a10052a6902cbf47dd03f3ca77a18a775a8526d86ac7a5a`
- `r0_score_risk_k20/IDENTITIES.csv` `333aa5ba66702abac4132a6d4a57f9792d72905aef49f16ef9bb6cfbc6db56e7`
- `r0_score_risk_k20/STUDENT_MOMENTS.csv` `557747c0ccc87f2798fe87b53baaefc7af97f133e1347b63e292c1747461dade`
- `r1_variance_score_k20/PAIRED.csv` `530066533470aa98f9e15c21041ea8c696feb13659bea57b969a20e6b322ed02`
- `r1_variance_score_k20/HOLD.csv` `4da4a39c217a95c0110f65fe396a6cf4f943a2763139a7577e50ba57f25c3411`
- `r1_variance_score_k20/CALIBRATION.csv` `37ce8409bef58cc27b2c2f87f3c9589fc0cec20bf25db1b2c2c12f006da5fe8b`
- `e0_evidence_k20/PAIRED.csv` `23072dd43ae06b5cd6e75673fe461fed4df29e014c093c3f6ff7439bff1abcab`
- `e0_evidence_k20/HOLD.csv` `430bacd53c9535824a24779d41f8e49ad4b7d7791338d76e6d0f88374421292c`
- `e0_evidence_k20/OUTCOMES.csv` `cb34e5e79ac23fb5a1c1a26829f3b16daff53c729280f29626e5d37471f29493`

## Errors and Dead Ends
- A first P7 candidate used the G1 map instead of G0; it was replaced before any run.
- The first R0 worker output held two diffs; only the replacement the worker named was applied.
- R0 innovation rows on day 142 miss zero in the primary draw; one diagnostic seed does not repeat it.
- R1 used one composite cutoff over Gaussian and GARCH strata, which leaves its Gaussian contrasts unmatched.
- The traceability rows and this summary were added at closure, not before each generation 2 commit.

## Current State
Operation CLOSED before the 21:40 UTC cutoff; science PARTIAL. The five-hour quota shared with the other campaign reached the 70% admission gate and resets after the 22:00 hard stop. Not run: E1, Z2, Z0, Z3, N0, Q2 (N1 skipped earlier). `main` was not changed.

## Vigilance Points
No native-data, ARL or covariance-drift claim follows from these items. E0 exactness needs the true centre. Intervals are pointwise and conditional on the fitted objects, with no multiplicity correction. Raw worker transcripts, receipts and first-hit arrays stay outside Git.

## Recommendations
First, R1 with cutoffs calibrated per noise family, on a new seed with a frozen reading. Then E1, and E0 with an estimated centre to measure how far the Ville bound degrades.
