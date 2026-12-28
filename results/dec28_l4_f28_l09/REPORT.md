# F28-L09 kernel reference on frozen views

The [design](DESIGN.json) fixes the W101 location and shared-covariance interventions, raw and known-zero odd views, and independent calibration for the historical base-any and positive-orientation endpoints. Diagonal Page and C08 receive the same mapped observations within each arm. The known-zero center is specific to the synthetic model.

The [FIT table](FIT.csv) and [receipt](FIT.json) bind 32 NORM bases and a separate 128-row kernel FIT. All six C08 states have positive variance estimates at block sizes 4, 8 and 16 on the first attempt. Each uses 48 reference rows and a 15-row warm-up. The fitted bandwidths range from 3.818 to 4.016 in the common arm-specific NORM coordinates. FIT file SHA-256 `bbd1b3f435f7dcb1e9bb78b8fa6789890e1b49c8a804d7bcf724f0ea2d6d3e73`. DEV will repeat these digests and profile the path scoring cost.
