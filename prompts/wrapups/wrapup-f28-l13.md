# F28-L13 lagged RMS by odd projection

## Context

The bounded W101 comparison crosses past-only physical RMS with raw and known-center odd encodings for frozen JEPA8, reconstruction8 and PCA8. It fixes CLEAN and one synchronous private-scale nuisance, one shared location episode from ticks 126 through 189, and the same diagonal Page clock. Every arm receives its own NORM and composite CAL threshold.

## Validated Results

The effective Opus 5.6 delivery has diff SHA-256 `3601af5c29d549c6f4f03fa6efc2f9828f60858a22ebbb322c1cea4d7d1605b4`. Pyflakes and all 13 focused tests passed. The standalone toy pipeline traversed FIT, CAL, HOLD and ALT, with all 12 toy arms calibrated. The test suite also exercised unavailable arms, exact causality and reflection, and paired interaction rows with four attained risks. The past-only divisor matches the pinned IA reference in its shared convention. Design file SHA-256 `2cb49664373d3578ec3f20f9a2949bbe2ef74fc506c88bc213de68c59d982c41`.

The production GPU FIT replay matched every nonprofiling seal field. It reproduced the frozen W101 states, the RMS padding digest from 4,096 FIT rows, all 12 complete NORM transforms and all 28 DEV diagnostics. FIT file SHA-256 `88d08ecfc63860ecae5bc0f08559f69137483ba9261aa71f80267d1d782765ea`.

## Errors and Dead Ends

The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

Production FIT is verified. CAL, HOLD and ALT require the approved predecessor seals.

## Vigilance Points

RMS is applied before the frozen encoder in physical units. Its gain uses the 32 earlier rows with FIT padding and a fixed relative mean-square floor. Known-center access applies to RMS and odd processing. The signal diagnostic compares each alternative to its null twin and includes the effect of the transformed history.

## Recommendations

Rebuild the CAL ranks from the sealed maxima and verify the two-pass accounting before opening HOLD.
