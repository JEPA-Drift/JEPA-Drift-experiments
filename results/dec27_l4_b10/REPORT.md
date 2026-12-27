# B10 | New-world representation-by-detector replication

The Page-by-representation interaction with PCA persisted in W111 and W112. The interaction with reconstruction varied across the two worlds. Each result uses the world-specific, independently trained and calibrated fits in the [locked design](DESIGN.md).

## Primary comparison

The contrast measures capped loss in ticks. It subtracts the JEPA-minus-comparator difference for adjacent-window MEAN_BANK from the same difference for diagonal LR-JS Page. Positive values indicate a larger relative loss for JEPA when using Page. The primary condition is PRIVATE_SCALE_X2 with composite calibration at nominal 0.05. Each interval uses 128 independent paired ALT bases, with the two signs averaged inside each base. The four attained HOLD risks are in the same arm order as the contrast.

| World | Comparator | Interaction, ticks | Pointwise 95% interval | Page JEPA | Page comparator | MEAN_BANK JEPA | MEAN_BANK comparator |
|---|---|---:|---:|---:|---:|---:|---:|
| W111 | Reconstruction | +1.05 | [−3.12, +5.21] | 45/1,024 | 59/1,024 | 39/1,024 | 34/1,024 |
| W111 | PCA | +59.90 | [+53.68, +66.11] | 45/1,024 | 58/1,024 | 39/1,024 | 46/1,024 |
| W112 | Reconstruction | −18.04 | [−22.69, −13.39] | 53/1,024 | 42/1,024 | 46/1,024 | 71/1,024 |
| W112 | PCA | +63.89 | [+56.58, +71.19] | 53/1,024 | 56/1,024 | 46/1,024 | 41/1,024 |

Under Page, JEPA had zero useful signed-path hits out of 256 in both worlds and a capped loss of 125 ticks. PCA had 240 and 224 useful hits out of 256 and losses of 69.20 and 73.83 ticks, respectively. In W112, the negative reconstruction interaction accompanies a rise in capped loss for both representations under Page. Reconstruction rose from 91.77 to 124.34 ticks and JEPA rose from 110.46 to 125 ticks. The interaction measures relative changes at the attained operating points. Population risk equivalence and inference across worlds remain unestablished.

CLEAN and known-regime diagnostics and the shuffled-label comparisons remain in the full tables. Known-regime calibration uses the declared regime as privileged input. Pretraining and DEV used the same fixed budget in both worlds. NORM, CAL, HOLD and ALT used distinct roles. Each world has one fitted initialization.

| World | Calibration | Attained risks | ALT arms and paired contrasts |
|---|---|---|---|
| W111 | [24 cutoffs](W111/cal-seal.json) | [32 HOLD rows](W111/hold.csv) | [68 ALT rows](W111/alt.csv) |
| W112 | [24 cutoffs](W112/cal-seal.json) | [32 HOLD rows](W112/hold.csv) | [68 ALT rows](W112/alt.csv) |
