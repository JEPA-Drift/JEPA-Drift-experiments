# PCA robust next campaign checkpoint

## Context

Resumed the existing exploration from published checkpoint `4f1834b7d94f8259d358b4d2d13cbb706d20a103`. The amended admission cutoff is 2026-12-20 11:25 UTC and hard close is 12:00 UTC. This checkpoint includes D0, D1, D2 and the independent D0 extension.

## Validated Results

Five targeted tests passed. Each source exported 756 risk and detection rows and 64 attribution rows. A separate aggregate audit checked thresholds, cohort accounting, loss bounds, key uniqueness and matched attribution. The [report](../../results/pca_robust_next_8h/REPORT.md) records the scientific results and scope.

| Output | SHA-256 |
| --- | --- |
| d0_contract.csv | `b262aca8f20ec87f768d732826e235a40ade5408e759b7096351632bff6f70ed` |
| d0_public_f1_like_garch_t.csv | `68012ed288300f0ff1a6b18d42bd2c16d76e3f5e7572e15b1fe94a144e8b133b` |
| d0_public_f2_fit_bootstrap.csv | `96ef85e9bf25032b5e70a766a97f3f702c3f2d5c6dbb8e2659d0994a42b5ea83` |
| d0_attribution_public_f1_like_garch_t.csv | `9b2a38b9edee396428033f045bd615a47caf891071bc78c79e84826f54c322f7` |
| d0_attribution_public_f2_fit_bootstrap.csv | `1a1aaa41c7cb1c9f850b38bca809c2d535c06d8ea573666f6871f648ec0a6730` |
| eegmmidb_contract.csv | `ae7a17816c0cfc96742e706ab834629c4077eaf6e50d46e1ddcd21c30507b862` |
| eegmmidb_fit.csv | `be165b642342109fe5cf90d1c724989a2493674003842e8c23a6ba676dc45e44` |
| eegmmidb_quiet_risk.csv | `1f806a975053d3d3e5cf7dee94a5c2df3c49278f53d355ae984b70dada7117e5` |
| eegmmidb_events.csv | `b765804e9b50b382352f38312b01be07b3499b0c9b6a88e37798c8fef634df6a` |
| d2_hapt_events.csv | `7debfd857e6ef91a906e3e6256388de196a62fce8b667005659bd4c19b12847d` |
| d2_hapt_quiet.csv | `1646b704245b7f86b9e2955a0b0e566c1ad80dd234e90c94c36133c50da88b25` |
| d2_hai_events.csv | `920dca22b0e551cc7ab5faa640c112611d9a3f22b81bc5e460b263bac32cad66` |
| d2_hai_quiet.csv | `407a061357e50cdc9b1bbcccac49d7b0cf37b89aa0634ead3e6e70590071caaa` |
| d0_expanded/d0_contract.csv | `3718a75b86251f5b3077508d6359f2e0ed53fe1ddcbaedcb13acc24e37fffcd2` |
| d0_expanded/d0_public_f1_like_garch_t.csv | `ee068b3fd2fce1aaad1b7b1cc2074a48347652751a1098118eceffd02b5ac509` |
| d0_expanded/d0_public_f2_fit_bootstrap.csv | `7ad989729831fe0166c2c1f8568a35f1bcf84bb364c7cc2cfb1f4bd34afed240` |
| d0_expanded/d0_attribution_public_f1_like_garch_t.csv | `263905b8c153de9cc67ad18759909840430f62d77c17f96bb5631581990320b3` |
| d0_expanded/d0_attribution_public_f2_fit_bootstrap.csv | `0a40282db949af2ed808f0644937dd735fb5c224f475ebb30d468ae36b6d4670` |
| e0_spectral/eegmmidb_compare_cal_subjects.csv | `60fc525f71b7030f259d7b578e50b2413e9ccc2dbd4569120e49ec561dcf2e99` |
| e0_spectral/eegmmidb_compare_contract.csv | `ae7a17816c0cfc96742e706ab834629c4077eaf6e50d46e1ddcd21c30507b862` |
| e0_spectral/eegmmidb_compare_events.csv | `6dde65ffc259e40b09a2f5969b3565964bdedb7ac4b7e3adf124535133be3e61` |
| e0_spectral/eegmmidb_compare_features.csv | `16173d3a31a99ace4f16f7617ec5b0b5ecfa246a1332cbc178ceacbc4ee57f63` |
| e0_spectral/eegmmidb_compare_fit.csv | `7ed8485db729f1213e1667261ad59515b8b8cc1e193190b151e6ab0dc96d9be6` |
| e0_spectral/eegmmidb_compare_quiet_risk.csv | `e6db6b67a99e3a133f30a1131c9f9822d671c2baf1d7c9d00908b518d59c7568` |
| e1_r03/eegmmidb_e1_events.csv | `1dce5c49389b118cc71f7557369f40ef6818a7473e5abab8e372042f9551f915` |
| e1_r03/eegmmidb_e1_subject_maxima.csv | `04b5d042b2da730932b3e38203ff1ac5dda530fafcf09458873ac402a6317bae` |
| f1_angular/f1_contract.csv | `0b132c3d828a75ee41fae7ec0419863412cbe2627657a6b2fe4933666eba387f` |
| f1_angular/f1_results_public_f1_like_garch_t.csv | `422796c068287964781062e1cf709c7d2f1afdd52a5435ea123d35884879d6c6` |
| f1_angular/f1_results_public_f2_fit_bootstrap.csv | `d4d00abd0a2522f4fb6ad8a664e02216a81f6097517e8e6f8a878c3722c8c016` |
| f1_angular/f1_thresholds_public_f1_like_garch_t.csv | `02d58ce40413d93bf9e17a5b3de9b044a27c213b93d8cb4ee5a09c1260a85d18` |
| f1_angular/f1_thresholds_public_f2_fit_bootstrap.csv | `7fc01c26632f1b3d9a8fbdc5a933140d4670b694e857d5c3a8063d07de9a8495` |
| f1_angular/f1_attribution_public_f1_like_garch_t.csv | `1d1601b7138f6a67f0bc0ec0306e500848e2576ada290f76cecaad7a286e9b8d` |
| f1_angular/f1_attribution_public_f2_fit_bootstrap.csv | `b36e8611fc8684276efbb253d546b82fbb0bc82e960e25cb3f8d9cd63d073478` |
| f2_location/f2_contract.csv | `ca3c9018b1f7d967930e270b9f928dd0887df927faef0dd368f84140ab8fb208` |
| f2_location/f2_location_public_f1_like_garch_t.csv | `5eaa44afdd5dfb47deddbe295b1f32a7c49ac996b03412bfe1e35af07eacfaf8` |
| f2_location/f2_location_public_f2_fit_bootstrap.csv | `fb10adf7bceb1c4ddcab734b707593429259c54154fd5f4556bbacd87106f581` |
| f2_location/f2_thresholds_public_f1_like_garch_t.csv | `b3f2f78450236b55d031b8d4a94fd8099650ca764ce647df355a02fc9bbaa6f4` |
| f2_location/f2_thresholds_public_f2_fit_bootstrap.csv | `4dc0546a646806dba74d4f5605206deeaa8eb8e591088c553684c81ac2073511` |
| e2_covariance/eegmmidb_e2_covariance.csv | `3598f8c80ebeb56478b19f4f92e26e573af26f559886fe40451136a869a9b830` |
| e2_covariance/eegmmidb_e2_design.csv | `28966805301f331aa74dbaaf055ff76d82bf886547233715d0533ae52bda4055` |
| e2_covariance/eegmmidb_e2_events.csv | `dbe57e49818a32d410a778f9a9db27e48d9035df3b6cde13f3d9f579a19ff9f9` |
| e2_covariance/eegmmidb_e2_fit.csv | `17a5fda76ac6eb31bc36557b9fadcff098a499ef03e6037fce0418e45664973b` |
| e2_covariance/eegmmidb_e2_quiet_risk.csv | `cd3fcad363944bb5a2c1422b698c43f5b3415dada22c64d6715704a1b5acbc20` |
| e2_covariance/eegmmidb_e2_support.csv | `1bc2b0a36ac14333a24199264f4d6517dfece9067ade4dadff3e9c1f208e9437` |
| e3_supervised/eegmmidb_e3_design.csv | `910b16daa94fcb556f917ab16125beee83113c2c7fa18d77cf6375bb28cdece6` |
| e3_supervised/eegmmidb_e3_events.csv | `bba19dd941e3c26b712808e62aadcaf0e5d2d791ef54a887f6f9913939af18f3` |
| e3_supervised/eegmmidb_e3_quiet_risk.csv | `f192452343dae84acda21cc560d27b196c4ea7111b8e7d33217789e64d5f1d25` |
| e3_supervised/eegmmidb_e3_support.csv | `26a22bb59953206000d2ead26e1bfe911dfb97ec027980f1984ae120ef377a50` |
| p0_contrast/eegmmidb_p0_contract.csv | `6a1b8a3f5b278bc950780c1e6d1a62a193935fdc7f6aeacc5fca25138b15cb54` |
| p0_contrast/eegmmidb_p0_events.csv | `09d04c64771494a3d4f90ca1bf51bf7620346399f9cffb11b2ca2584f43cbaf3` |
| p0_contrast/eegmmidb_p0_quiet_risk.csv | `f8b9948922284e4ba2e8654e6e7323c291b6d7a947c6ec0aed28830280b30cb3` |
| f3_dimension/f3_contract.csv | `c74882286424d1a25ce61fe0c57fddc7d9e2ba7055f590833b85be65288ebc3b` |
| f3_dimension/f3_dimension_20_f1_fgjr_t.csv | `1183c7caf05d0bddce8c2945f3dc418cc5e420bad9e94ca3b4fa7aa0312da235` |
| f3_dimension/f3_dimension_20_f2_sboot.csv | `f9ac8c375d1770ac10930d35aec374a8ab2edee6599069c4e70b7256a06f23c7` |
| f3_dimension/f3_dimension_97_f2_sboot.csv | `2ee96debd69adf567e96109f3e7f9d6d2c98e02571177557706a523b9d27b8bd` |
| f3_dimension/f3_thresholds_20_f1_fgjr_t.csv | `48445aab748ae73dd856239bdb79f3c8018c37a98143e5088bdc1a6b9620d79c` |
| f3_dimension/f3_thresholds_20_f2_sboot.csv | `d0ee422edae4100995e5347aa88769f1aafd79e04ccd7517704aef879468d4ee` |
| f3_dimension/f3_thresholds_97_f2_sboot.csv | `2c47beed5c0e87185a69627bd758ddb51cfdf2ebad3c1900f920b53efdf122db` |
| f4_student/f4_student_contract.csv | `84524a8827bda13209785c1f825d2f7dea03ee3a22030f758cf82ad9991e25d9` |
| f4_student/f4_student_location_public_f1_like_garch_t.csv | `169f9f052d492d945801a2c586600f50535f2c6af344f5318909e986bd8e1fd7` |
| f4_student/f4_student_location_public_f2_fit_bootstrap.csv | `373c9a02f939303f203791aa435d2b6771b6937089307d1441fff4d62d5be5ad` |
| f4_student/f4_student_thresholds_public_f1_like_garch_t.csv | `9d36ac5781e536593a17c21516c160248a5aa59891841ab03194aa9cb12a855d` |
| f4_student/f4_student_thresholds_public_f2_fit_bootstrap.csv | `43f95f3df563816d29f79f3efc995f9e272a9fb6aaaccffbc78ac56f986fcf8e` |
| f5_offset/f5_offset_contract.csv | `6050c2745ce59c41a9cae630b11597e10fff3cd4fb7ad0957fa6b6586e4ead64` |
| f5_offset/f5_offset_location_public_f1_like_garch_t.csv | `dc30d2d984212135b4492de216019761d1f6779b15b0b9c432034b9ea144ae6a` |
| f5_offset/f5_offset_location_public_f2_fit_bootstrap.csv | `f8325a02e0ccfb7f4e0080f3ad324d0aae472faeba10d42a1396de08061aeffb` |
| f5_offset/f5_offset_thresholds_public_f1_like_garch_t.csv | `7112bcfd7171b4835f771f4eebffa3c02c7db90651ba2b4dbc2288f6fd1867e6` |
| f5_offset/f5_offset_thresholds_public_f2_fit_bootstrap.csv | `8cdd12db7bd7c9dc952ddf994acdde375667d5a8142bb48fbf9f76ce62cb2407` |
| p1_hapt_kernel/p1_hapt_kernel_contract.csv | `865dde55736af7fccb16d0dfa34c7ffe6200aedb47bbadb7f3d47f67d6968f37` |
| p1_hapt_kernel/p1_hapt_kernel_events.csv | `68498c7b6a99f43b0777d8dc0373ab179ac407ef60fc855473c2cc871dbe143d` |
| p1_hapt_kernel/p1_hapt_kernel_quiet.csv | `159d782d037ddee41e0d96808e5217dc856e9467bbe1beff037fefeeb2a3c55c` |
| p2_hai_kernel/p2_hai_kernel_contract.csv | `8862561e5ab3578ab927a8eaa8db34013442c84f0c254f52fca6ae9de3c8663c` |
| p2_hai_kernel/p2_hai_kernel_events.csv | `a895ccefae3b057c0a93c881749d9e1788a1aed39b98f0ad3db0f440831c956d` |
| p2_hai_kernel/p2_hai_kernel_quiet.csv | `81e67177d61dd45aa3e9cbb9bb739a4768a563a658ef892e1d58b763cf2492f6` |
| f6_direction/f6_contract.csv | `3296f925af30a779ecbf483b8c20bc0b2df92fd93cd243e31945db9b4746f56d` |
| f6_direction/f6_direction_public_f1_like_garch_t.csv | `f55762ad32fd52bcb567e30ca9c8e92db935dc381cc68aa6cad4236f36f8aeb4` |
| f6_direction/f6_direction_public_f2_fit_bootstrap.csv | `98c5407c5d0f523b99f08839df8cb72187f4103120ff44f44f219921315d63a5` |
| f6_direction/f6_thresholds_public_f1_like_garch_t.csv | `45ff3a5e122fd7086a8d5debb8e3eb682edb56a426716a4e99c0d906e19899fe` |
| f6_direction/f6_thresholds_public_f2_fit_bootstrap.csv | `e2b44be54d21a4261236c17bc20675644557297bf416ec9eb8d525a8a17b522a` |

The D1 scientific worker exited 0. The whole fixed EEG cache was processed. Twelve tests covered the EEG and shared continuous contracts. The aggregate audit reconciled subject and pooled counts and checked threshold invariance and exposure.

## Errors and Dead Ends

The orchestration shell logged `id: unrecognized option '--arg'` after all five D0 exports and exited 1. The source script had been updated while that shell was running. The receipt is preserved. The local worker now replaces its shell with the Python process for scientific runs.

The P0 Claude mission returned exit 1 on an Anthropic quota limit. The P0 local scorer exited 0. Its audit reconciled 270 event rows and 90 risk rows with shared coverage and strict CAL ranks. Six focused tests passed for the P0, E3 and F3 contracts.

## Current State

The TUI wake probe delivered its receipt. D0–D2, E0–E3, F1–F3 and P0 have audited findings. FIT-derived EEG parameters and cue-clock exports remain local. The F3 worker `7ea04e0f-6601-4de6-a98d-1048ed005b7d` exited 0. The audit reconciled 165 risk and detection rows, 15 threshold rows, strict CAL ranks, denominators and capped loss bounds.

The F4 worker `06d72d30-b226-4fec-a2f4-f31abd279443` exited 0. The audit verified 112 risk and detection rows, eight threshold rows and paired capped-loss differences. The F5 worker `13016eb6-cd86-4d54-bda5-c6a95f18fd84` exited 0. Its audit covered 304 risk and detection rows and 16 threshold rows, with rank and denominator checks and monotone alarm risk under the higher cutoff on identical HOLD paths.

The P1 HAPT worker `b1e3aa56-0201-4950-bcc3-fe11292caea2` exited 0. The audit reconciled 378 event rows and 441 quiet rows, common support and 106 CAL blocks with rank 102. The P2 HAI worker `85ebf543-1338-467a-99ba-7fefaa950801` exited 0. Its audit reconciled 90 event rows, 30 quiet rows and common support with 719 CAL blocks and rank 684. Eleven focused score and continuous-policy tests passed after generalizing the kernel option.

The F6 financial transfer is pinned to L4 `558bee7fa8a6ee61821f3dde7bee56481740e912`. Four focused tests passed and the three implemented bank scores matched L4 bitwise on the deterministic probe. The local worker `75976176-1097-4401-b88b-2c30e01e6e18` exited 0. Its audit reconciled 36 risk and detection rows, six threshold rows and paired capped-loss differences. A separate F7 brief specifies a fixed-prefix remedy for the F5 centering diagnostic.

The quota wake was received at 09:20:30 UTC. Claude Code Opus 5.5 mission `fb71e632-5207-45cf-b5fb-1c1e89ccd946` returned a two-file diff with exit 0. Both applied files match that diff byte for byte. Eight focused tests passed and pyflakes returned no findings. The F7 scorer `1c67cdcf-0692-4d34-8888-cf203b93f474` is admitted on the two public sources.

The F7 scorer `1c67cdcf-0692-4d34-8888-cf203b93f474` exited 0 at 09:29:59 UTC and its five aggregate tables were audited. Fixed and frozen 32-session prefix centering were compared on 256 CAL, 512 HOLD and 64 sign-paired ALT bases per public source. Prefix centering removed both 0.12 last-axis offsets by construction and raised the strict composite cutoff 2.4 to 4.0 times. Bootstrap clean weak TAIL recall fell from 36/128 to 13/128 for Huber, worst HOLD rose from 16/512 to 25/512, and capped loss at the offsets rose by 4.83 to 10.88 days. Disposition HOLD.

Claude Code mission `bf5d057e-6ef3-4bcd-8f40-91757976bf39` returned a two-file diff at exit 0 and both applied files match it; thirteen focused tests and pyflakes passed, committed as `93ee964`. The F8 scorer `a4518f1d-ab0c-4f87-a3aa-675fcd3f798b` exited 0 in 152 s. The declared weight `288/913` kept the strict cutoff within 0.91 to 1.05 times fixed against 2.8 to 3.5 for the full prefix, lifted clean weak TAIL recall in all four score and source cells (45/128 against 31/128 worst case) and left the offset cells mixed, with worst HOLD 35/512 against 32/512 and pooled 62/2560 against 45/2560. No arm selected. F9 was blocked: the pinned L4 covariance bank is absent from every local checkout, recorded as `C-pca-ia-f9-blocked`.

Ownership moved from the quota-blocked Codex thread `01a29178-aa0b-7340-b0ba-d574cc8671e1` to Vibe session `d68e5f2f-abea-2dec-047b-c6ddcf4211a8`. The delivery endpoint is a campaign-local tmux bridge on pane `%7`; `campaign.sh` and every terminal receipt are unmodified. Recorded in `state/VIBE-OWNER.json`.

A table audit checked the published F8 files: 256 CAL, 512 HOLD and 128 sign-paired ALT paths in every stratum, six threshold rows per source, each threshold equal to its stratum maximum, and exact offset invariance of the PREFIX arm. The audit passed. F10 was deferred rather than admitted: the requested common first scored day at 65 would decouple the Huber scale-initialization support that the F8 contract declares, so the contrast would change two factors at once. The remaining limitation is declared in code: F8 exports one cohort per source and no intervals, and the sign-paired structure rules out a naive binomial interval over 128 paths.

## Vigilance Points

The pilot uses public simulated or FIT-resampled paths. Nuisance-calibrated location and clean-calibrated any-change endpoints have different risk interpretations. Preserve subject and run grouping for EEG.

## Recommendations

Use the clipped location arm as the reference for further location comparisons. Carry the independent NORM and CAL roles into any transfer.
