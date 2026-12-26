# I08 fitted-centre stress

## Context

The K20 Gaussian pilot uses seed 2026122608 with 256 CAL, 512 HOLD and 128 paired ALT bases per stratum. All centre arms share the same rows, frozen FIT scale and whitening map. Centre choices are the true zero, the independent FIT mean and that mean plus 0.5 FIT SD in coordinate one. The unit of inference for injected shifts is the independent base with its two signs. The fixed product and weighted-start mixture have their analytic label only at known zero. Page uses independent empirical CAL. Empirical thresholds are fitted per centre and statistic using the more conservative of the two null strata.

## Validated Results

Fifteen scoped tests passed and the bounded worker exited 0. All 90 HOLD, 90 ALT and 270 paired rows were checked. At nominal 5%, the known-centre product crossed on 21/512 CLEAN and 26/512 QUARTER_X2 under the analytic threshold. The estimated-centre product crossed on 26/512 and 30/512 at the same numeric threshold. The biased-centre product crossed on 512/512 in each stratum (each Wilson interval 99.26% to 100%). The corresponding biased mixtures crossed on 512/512 and 509/512. The FIT centre had a frozen first-coordinate error of −0.0102 FIT SD.

After empirical calibration at nominal 5%, the biased product had 27/512 HOLD crossings on CLEAN and 0/512 on QUARTER_X2. Useful recall was 3/256 and 0/256, versus 236/256 and 118/256 at known zero. The paired capped-loss increases were 53.83 days [50.51, 57.14] and 21.91 days [17.86, 25.95]. Empirically calibrated mixtures had similarly low recall after the imposed bias.

| Output | SHA-256 |
|---|---|
| DESIGN.json | `44035adadbf48999c663b0edf4e10bae91de036e4ab2c2d38a26405e3b0665e9` |
| CENTRES.csv | `58877bc9952fcbd6d45647d0e9cf8dbbc63c8db10555f22a0562a9afbf556734` |
| CALIBRATION.csv | `4e300d9442e2dbf2067407d6c57384b5cb36b7583b961eab03bb9c3d74d72955` |
| HOLD.csv | `6ec42fd0b2bac6e8850fdcc028dd5076c300b8ce49240cf1eb3c40ff4c085f61` |
| OUTCOMES.csv | `56389b740827ccb2df80a7f1001a09d29b25822b3170a9f4d590239d6ce9a43d` |
| PAIRED.csv | `ff0c065f82fcbe80b0d8b01f4193e0457f980d9fc4e5fc90760c6b7f9aacb918` |
| COST.csv | `0198ff10cb96edf84188099ccd62b6468f0b1ef70b15579901a956c011e16926` |

## Errors and Dead Ends

The deliberately biased arm lost useful recall after empirical calibration. Its observed 0/512 HOLD count on QUARTER_X2 has a nonzero Wilson upper endpoint of 0.74%.

## Current State

The accepted Opus 5.6 diff has SHA-256 `289add5e3fc378e846ccbe837e22ebc6f6544d5fe30bb996f745c22ba8106996`. The output tables map to `experiments/dec26_ia_i08.py` and the selected synthetic design in `results/dec26_ia/i08_fitted_centre_k20/`.

## Vigilance Points

The study is conditional on one FIT realization and its CAL cutoffs. The signed, paired intervals are pointwise. Comparisons are at common nominal levels and attained HOLD risks differ. The biased arm is an imposed stress.

## Recommendations

Evaluate the conservative raw-tanh centre correction under its explicit independent Gaussian FIT confidence model. Preserve the two separate claims about conditional crossing on the coverage event and unconditional risk over FIT.
