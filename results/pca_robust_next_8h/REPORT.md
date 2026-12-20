# PCA robust next — exploratory report

At the initial checkpoint `4f1834b7d94f8259d358b4d2d13cbb706d20a103`, D0 and D1 were incomplete. The reported normalizer smoke check did not distinguish a flattened quantile from a quantile of path maxima, and the original scorer omitted the moment component. The checkpoint produced no financial risk estimates or EEG scores.

The D0 pilot scales `HUBER_FULL` and `STATIC_TAIL_MOMENTS` with the 95th percentiles of per-path maxima from 256 independent NORM bases per source. Strict thresholds use 400 CAL bases. Evaluation uses 1,000 HOLD bases and 128 ALT bases per source. Arms use the same paths within each source. The paired loss SEM uses the sign-averaged per-base losses, with design effect 1 across independent bases.

At nominal 5% location calibration, the post-onset recall at J=0.05, averaged equally across HEAD, TAIL and DIFFUSE, was 0.7% (F1-like) and 30.9% (F2-style) for `JOINT` versus 42.8% and 62.9% for `HUBER_FULL`. Capped mean loss was 124.9 and 116.5 days versus 110.6 and 98.8 days. HOLD nuisance alarm risk for `JOINT` was 5.3% and 4.9%, compared with 4.3% and 5.3% for `HUBER_FULL`. On the CAL-only grid at nominal 10% in F1-like, nuisance risk was similar (9.1% versus 8.9%) and the recall gap persisted (7.4% versus 58.6%).

For any-change with clean CAL at 5%, measured clean HOLD risk for `JOINT` was 5.0% and 5.9%. Tail-scale recall was 15.6% and 11.7% for `JOINT` versus 1.6% and 3.9% for `HUBER_FULL`. The joint bank's diffuse-volatility alarm rates were 22.3% and 21.9% in this reading. Diffuse volatility belongs to the location nuisance stratum, which uses the stricter composite threshold. On clean HOLD, the Huber arm supplied 852 of 1,000 and 781 of 1,000 joint path maxima, respectively.

These are exploratory public F1-like GARCH-t and F2-style FIT-bootstrap results conditional on one ETF-4 FIT geometry. Native and private-panel risk were outside this pilot. Both sets of aggregates and the cohort contract were written before the orchestration shell failed. The worker's exit 1 is retained in the local receipt. The published files were checked for cohort counts, thresholds, key uniqueness, risk and loss bounds, and agreement between attribution counts and recall. [F1-like](d0_public_f1_like_garch_t.csv) · [F2-style](d0_public_f2_fit_bootstrap.csv) · [Contract](d0_contract.csv).

EEGMMIDB cache verification found all 72 predeclared runs with matching publisher EDF SHA-256, 64 ordered channels at 160 Hz, finite NPZ samples and separate annotations. Scientific scoring is pending. The target is a scheduled movement cue. Raw and converted recordings remain local.

Checks on resumption covered the per-path quantile with burn, distinct deterministic roles, scorer shapes and causality, and the published cache manifest. Five targeted financial tests passed.
