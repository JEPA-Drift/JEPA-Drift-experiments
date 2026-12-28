# F28-L13 lagged RMS by odd projection

## Context

The bounded W101 comparison crosses past-only physical RMS with raw and known-center odd encodings for frozen JEPA8, reconstruction8 and PCA8. It fixes CLEAN and one synchronous private-scale nuisance, one shared location episode from ticks 126 through 189, and the same diagonal Page clock. Every arm receives its own NORM and composite CAL threshold.

## Validated Results

The effective Opus 5.6 delivery has diff SHA-256 `3601af5c29d549c6f4f03fa6efc2f9828f60858a22ebbb322c1cea4d7d1605b4`. Pyflakes and all 13 focused tests passed. The standalone toy pipeline traversed FIT, CAL, HOLD and ALT, with all 12 toy arms calibrated. The test suite also exercised unavailable arms, exact causality and reflection, and paired interaction rows with four attained risks. The past-only divisor matches the pinned IA reference in its shared convention. Design file SHA-256 `2cb49664373d3578ec3f20f9a2949bbe2ef74fc506c88bc213de68c59d982c41`.

The production GPU FIT replay matched every nonprofiling seal field. It reproduced the frozen W101 states, the RMS padding digest from 4,096 FIT rows, all 12 complete NORM transforms and all 28 DEV diagnostics. FIT file SHA-256 `88d08ecfc63860ecae5bc0f08559f69137483ba9261aa71f80267d1d782765ea`.

The CAL audit regenerated both inputs, reconstructed the 24 rank-488 cuts from 512 maxima per condition and verified all 12 composite cutoffs. The scale nuisance binds every composite cutoff. Odd encoding requires two passes, with 2,048 paths per view and per pass in this comparison. The measured two-pass encoder time was 2.04 times the single-pass time for JEPA and reconstruction and 2.09 times for PCA. CAL file SHA-256 `4fa5e2cda16aae217c74c28756789760bde64733539ec0e6d31242a77a8941ee`.

The HOLD audit regenerated both 1,024-base inputs and reconstructed all 24 risks and 30 paired contrasts, retaining the four risks for each factorial comparison. No first-hit record was invalid. For JEPA8, CLEAN/scale alarm counts were 0/54 for raw without RMS, 50/53 for odd without RMS, 54/55 for raw with RMS and 46/49 for odd with RMS. HOLD record SHA-256 `783834661e05441668796b9e2721c3becf455bd679a0d91a1424a8ac623a1f55`. HOLD table SHA-256 `bc80ac58a096e789f1a2873fd5a87bbb0e347170edbc29edf0ae559aa6d9646e`.

The ALT audit regenerated both 128-base inputs, rebuilt the 24 arm outcomes and 90 paired contrasts from the first hits, and reproduced all 16 null-twin signal rows byte for byte. The X2 useful-loss interaction is +72.33 ticks for JEPA8, +55.02 for reconstruction8 and +0.59 for PCA8. The report retains the four attained risks and the near-zero PCA contrast. ALT record SHA-256 `a26f954e5640342a2906e1b31e10a18215118dfa0e3cf3088dc6e4522856f7e6`. ALT table SHA-256 `861842766544a5d5e6ca4336bb6c4e7cb3a036f4dd7fb84f275b86bf71b230ab`. ALT signal table SHA-256 `cdeeb0e0d2cd6214286025537fcac461c2e2bd3a576b598505dd7d2a320e7581`.

## Errors and Dead Ends

The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

Production FIT, CAL, HOLD and ALT are complete and verified.

## Vigilance Points

RMS is applied before the frozen encoder in physical units. Its gain uses the 32 earlier rows with FIT padding and a fixed relative mean-square floor. Known-center access applies to RMS and odd processing. The signal diagnostic compares each alternative to its null twin and includes the effect of the transformed history.

## Recommendations

Carry the bounded neural interaction, PCA control and attained risks into the manuscript. Close the reserve without expansion.
