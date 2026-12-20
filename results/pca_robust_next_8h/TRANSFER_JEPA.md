# Transfer contract

Import `JointNormalizer`, `financial_joint_normalizer`, `eegmmidb_paths`, and `read_edf` from `experiments.pca_ia_robust_next` at commit `beac51922d7d1fd5aa4572646e6ef07edb8a1dd5` plus this branch commit.

Financial input: `(base, time, channels)` finite FIT-centred paths; `norm_paths` is a distinct predeclared NORM role. `JointNormalizer.score(scorer, paths)` returns `JOINT` and component scores. No private data or checkpoints are part of the transfer.

EEG paths: subjects S001–S024, runs R03/R07/R11, roles FIT 001–008, DEV 009–012, CAL 013–016, HOLD 017–020, EVAL 021–024. EDF annotations remain evaluation-only. `read_edf` returns `(sfreq, channel_names, channels_by_samples)` and requires isolated `mne`.
