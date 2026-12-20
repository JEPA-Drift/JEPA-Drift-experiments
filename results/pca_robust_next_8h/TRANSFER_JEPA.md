# Transfer contract

Import `JointNormalizer` and `financial_joint_normalizer` from `experiments.pca_ia_robust_next`. The initial checkpoint `4f1834b7d94f8259d358b4d2d13cbb706d20a103` contains the superseded financial contract.

Financial input is finite FIT-centred `(base, time, channels)` paths. Call `financial_joint_normalizer(basis, variance, draw, n_norm)` with a `draw(role, n)` supporting independent NORM. `JointNormalizer.score(scorer, paths)` returns unchanged reference scores and `JOINT`, the maximum of the two scaled trajectories. Calibrate `JOINT` using separate CAL path maxima with strict exceedance. Reproduce the public pilot with `python -m experiments.pca_ia_robust_financial OUT`.

EEG paths: subjects S001–S024, runs R03/R07/R11, roles FIT 001–008, DEV 009–012, CAL 013–016, HOLD 017–020, EVAL 021–024. EDF annotations remain evaluation-only. `read_edf` returns `(sfreq, channel_names, channels_by_samples)` and requires isolated `mne`.
