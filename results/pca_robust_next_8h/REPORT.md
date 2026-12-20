# PCA robust next — exploratory report

The new financial bank calibrates each returned component independently on a dedicated NORM role, divides by its positive 95th-percentile scale, and takes the joint maximum. The normalizer rejects nonfinite, zero, or negative scales and rejects component-name drift at scoring time. CAL/HOLD/ALT role assignment remains outside the adapter; this prevents accidental reuse of CAL for normalization.

No financial risk estimate is reported: the requested 400/1000/128 draws were not run in this bounded pass. Existing D1 windows remain descriptive and were not retuned.

The EEGMMIDB adapter predeclares S001–S024 and runs 03, 07, 11 with FIT/DEV/CAL/HOLD/EVAL subject roles. It returns paths only and reads EDF through optional isolated `mne`; no EDF was downloaded or exported. This is a scheduled-task signal source, not a clinical or spontaneous-drift benchmark.

Checks run: synthetic finite-shape normalizer smoke and import/contract checks. Full repository qualification was not run.
