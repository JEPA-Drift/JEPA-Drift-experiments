# Transfer to a future JEPA comparison

## Input and annotations

Use one ordered `X[T,p]` per trial, recording or simulated path, with a stable unit ID, sample interval or observation index, and feature metadata. Store annotations separately as ordered point or interval references with provenance, eligibility, and convention. Labels and future boundaries never enter the representation or monitor. Preserve missing-channel and full-horizon flags as shared evaluation eligibility. Retain the condition and partition keys for simulated training or evaluation. No financial observations or per-trial sensor outputs are part of the transfer.

| Source | Input and split | Reference and eligible unit | Calibration implication |
|---|---|---|---|
| HAS | Three acceleration channels, causal 10-sample bins, 5 s FIT prefix; six CAL, three HOLD, six EVAL group-subject keys | Isolated first annotated activity transition with 10 s of support; subject is the independent unit | Annotation-stable prefix proxy. Keep HOLD subjects separate and increase the number of subjects before relying on its false-alarm estimates. |
| INSECTS | 33 observed features in the published abrupt-balanced order, early FIT and chronological CAL/HOLD; fixed 250-observation epochs | Five programmed temperature transitions in one reordered stream; class IDs are separate | Early within-stream proxy has poor transport. Preserve the stream identity and avoid reporting five independent repeats. |
| SKAB | Eight channels and a fixed 240-observation trial FIT prefix; disjoint chronological CAL/HOLD normal blocks | First fault annotation; common complete H120/H250 support and separate truncated cohort | The sole normal recording shifts between CAL and HOLD. A test of equal-risk gains needs compatible independent normal recordings. |
| UCI Office Occupancy | Four environmental channels, distinct recorded periods; no occupancy label in inputs | Photo-labelled entry, eligible only when subsequent observation and occupied status cover the horizon | Unoccupied blocks are a proxy. Distinguish their risk from alarm activity during mixed occupancy. |
| Finance simulations | Local pre-2020 FIT, historical VAL after embargo; simulated CAL/HOLD/ALT, common base index and paired signs | Known injected onset and support; count independent bases for errors, keep sign pairs together | Measure risk on HOLD for each representation and monitor. J is a Gaussian proxy in FIT coordinates. |
| Native finance | Parent-only candidate catalogues and historical policies | Retrospective candidate dates with admission and matching capacity | No FPR or performance claim against real change truth. Preserve native provenance. |

## Evaluation contract

Train or fit PCA and JEPA on FIT alone and choose any representation settings in DEV. Freeze the causal windows and monitor family before CAL. Calibrate each representation and policy to a common first-alarm risk for a fixed exposure; on HOLD report the measured risk and paired differences, clustered on subjects or independent simulation bases where applicable. A common nominal threshold does not establish common attained risk. Include the output dimension, selected axes, runtime and memory.

On EVAL, report shared eligible counts, pre-onset alarms, recall, conditional delay and horizon-capped loss with early alarms penalized. List truncated support and effective censoring separately. For offline dating, report any-date risk under the null, bijective localization at both tolerances, precision and unmatched dates. Compare on the same input paths and fixed eligibility. Keep offline date estimates distinct from causal alarms.

The informative entry point is a small causal PCA/JEPA comparison on generated paths with independent HOLD, a weak-effect control, a strong-effect control and volatility-only nuisance. A real labelled extension is most useful where independent normal trials exist. None of the observed proxy results by itself supports an equal-risk advantage. The native financial catalogue and the current SKAB risk split are unsuitable as the sole qualification gates.
