# Transfer contract

Import `JointNormalizer` and `financial_joint_normalizer` from `experiments.pca_ia_robust_next`. The initial checkpoint `4f1834b7d94f8259d358b4d2d13cbb706d20a103` contains the superseded financial contract.

Financial input is finite FIT-centred `(base, time, channels)` paths. Call `financial_joint_normalizer(basis, variance, draw, n_norm)` with a `draw(role, n)` supporting independent NORM. `JointNormalizer.score(scorer, paths)` returns unchanged reference scores and `JOINT`, the maximum of the two scaled trajectories. Calibrate `JOINT` using separate CAL path maxima with strict exceedance. Reproduce the public pilot with `python -m experiments.pca_ia_robust_financial OUT`.

EEG adapter: import `read_manifest`, `load_run`, `log_energy` and `score_run` from `experiments.pca_ia_eegmmidb`. Run `python -m experiments.pca_ia_eegmmidb CACHE OUT` in the scientific environment using the locally converted cache. The scorer consumes NPZ signal arrays and FIT frames. Separate annotations carry exact seconds for offline T0 rest exposure and T1/T2 cue matching. Subjects are S001–S024, runs R03/R07/R11, with FIT 001–008, DEV 009–012, CAL 013–016, HOLD 017–020 and EVAL 021–024. The four CAL groups limit the quiet-risk interpretation to descriptive comparisons. Transfer artifacts contain code and aggregate CSVs only.
