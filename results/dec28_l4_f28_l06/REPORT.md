# F28-L06 hybrid detector attribution

The W101 aggregate replay reproduced 304 rows from the sealed F28-L05 CAL, HOLD and ALT records at `b49fb255d4d88e7c9178ed92ab6bf961b61725d9`. The [attribution table](ATTRIBUTION.csv) retains all 300 complete rows and four unavailable readings, with the original attained risks, cutoffs and paired intervals. The [receipt](ATTRIBUTION.json) binds the source digests and [contract](CONTRACT.json).

Under PRIVATE_SCALE_X2, the higher joint cutoff alone lowered shared-target useful recall by 21.88 percentage points for JEPA and 17.19 for reconstruction. Adding the sketch at that same cutoff recovered 0.78 and 1.56 points, respectively, for net decreases of 21.09 and 15.62 points. On the private target, the net gains were 23.44 points for JEPA (paired 95% interval 16.07 to 30.80) and 11.72 for reconstruction (4.31 to 19.13). Hybrid and code-only HOLD alarm counts were 40 and 49 out of 1,024 for JEPA, and 38 and 37 for reconstruction. The decomposition concerns the locked W101 comparisons at their attained risks. It uses no new detector paths or recalibration.

## Independent diagnostic fit

The [FIT seal](FIT.json) records 4,096 independent W101 rows with paired CLEAN and X2 condition views. It binds 16 finite probes to their private coefficient arrays and the frozen F28-L05 representation and normalization digests. TEST was closed when this seal was written. FIT file SHA-256 `933da963fa6584c8bd3acb6dadc2660485ce0298c8c707b4170d7086bb854da2`.

## Held-out score recovery

The independent TEST used 4,096 fresh W101 rows, paired across CLEAN and X2. The [table](RECOVERY.csv) and [receipt](RECOVERY.json) retain 414 probe, family and contrast rows. The audit reconstructed their estimates and intervals from the sealed predictions. Under X2 the mean recovery over the 16 private directions was 0.044 for JEPA8, 0.214 for reconstruction8 and 0.342 for the sketch alone. The corresponding hybrids recovered 0.379 and 0.534. PCA16 recovered 0.744 and random16 recovered 0.600 at the same width. Shared-score recovery changed by less than 0.001 for either hybrid. The sketch alone had a negative shared-score estimate of −0.006, which the table retains.

These are generator-supervised linear readout diagnostics conditional on W101, the frozen representations and fitted probes. The private-direction mean averages recovery over the 16 registered directions. Finite-sample estimates can be negative or exceed one. Generator labels are confined to the diagnostic.
