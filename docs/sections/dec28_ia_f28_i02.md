# F28-I02 | Equal-moment sensitivity and IID cutoff transport

The published F28-I01 IID cutoffs produced 1,024 C08 alarms and 306 Page alarms on 1,024 Gaussian AR(1) null paths. Matched AR calibration lowered these to 30 and 51. The primary equal-moment alternative gave two C08 useful detections and zero Page detections out of 256 signed paths. At the attained operating points, the paired pointwise interval includes zero.

## Frozen design

The runner reuses the C08 port and notice at `c4917839d50863d80a2a514235211bbc5f2095e4` and both F28-I01 scores at `65ef1e8daee819a2f7f8ee72fb5ba50f89abe2c4`. Replaying the accepted FIT key reproduced the stored inputs bit for bit, including 48 reference rows, 15 warm-up rows and the fixed block sizes 4, 8 and 16. The same scores receive unit-marginal Gaussian AR(1) data with coefficient 0.4. The location and variance controls use the F28-I01 coordinate-zero pulses on this background. [Design](../../results/dec28_ia/f28_i02_c08_ar_pilot/DESIGN.json) [FIT](../../results/dec28_ia/f28_i02_c08_ar_pilot/FIT.csv)

The equal-moment alternative multiplies one innovation variance by 0.25 or 1.75 with equal probability on days 126–189. Independent regimes average to the null innovation variance. The whole path retains mean zero and covariance \(0.4^{|s-t|} I_8\). The standardized innovation excess kurtosis is 1.6875 inside the pulse. The AR state carries the fourth-moment perturbation past the offset. The two orientations have one law and share the regime draws and pre-onset path. Scoring starts on day 65 and continues through day 375 with no onset reset. [Analytic moments](../../results/dec28_ia/f28_i02_c08_ar_pilot/MOMENTS.csv)

## Attained null risk

| HOLD reading | C08 cutoff | Page cutoff | C08 alarms / 1,024 | Page alarms / 1,024 | C08 / Page prealarms |
|---|---:|---:|---:|---:|---:|
| Fresh IID sanity panel, historical cutoffs | 3.52650 | 61.73367 | 64 | 39 | 23 / 0 |
| AR, matched CAL | 7.68216 | 82.65989 | 30 | 51 | 4 / 0 |
| AR, descriptive IID cutoff transport | 3.52650 | 61.73367 | 1,024 | 306 | 830 / 1 |

Both matched cutoffs use strict crossings at rank 488 of 512 complete-path CAL maxima. Each has 24 strict CAL crossings and one tie. The two AR rows use the same HOLD paths and score values. Transport changes only the threshold. Fresh IID HOLD uses a separate draw and retains its own null reading. The AR transport row has no nominal level. [Calibration](../../results/dec28_ia/f28_i02_c08_ar_pilot/CALIBRATION.csv) [HOLD](../../results/dec28_ia/f28_i02_c08_ar_pilot/HOLD.csv) [Paired HOLD](../../results/dec28_ia/f28_i02_c08_ar_pilot/HOLD_PAIRED.csv)

## Paired alternatives

| Cutoff reading | Target | C08 / Page useful hits, each out of 256 | C08 / Page prealarms | C08 / Page mean capped days |
|---|---|---:|---:|---:|
| AR matched | Location | 8 / 0 | 2 / 0 | 63.21 / 64.00 |
| AR matched | Shape | 4 / 21 | 2 / 0 | 63.94 / 62.96 |
| AR matched | Equal-moment mixture | 2 / 0 | 2 / 0 | 63.97 / 64.00 |
| Descriptive IID transport | Location | 50 / 9 | 198 / 0 | 55.80 / 63.42 |
| Descriptive IID transport | Shape | 43 / 58 | 198 / 0 | 57.31 / 60.10 |
| Descriptive IID transport | Equal-moment mixture | 38 / 4 | 198 / 0 | 58.61 / 63.49 |

Each orientation has 128 paths, paired within the same 128 bases. Under matched AR calibration, C08 location hits split 1/7, variance increase/decrease hits 3/1, and mixture orientations 1/1. Page has 21 variance-increase hits and zero on the other orientations. The 64-day cap applies to prealarms, late hits and misses. For the mixture, C08 minus Page is +0.78 percentage points of useful recall with pointwise 95% interval [−0.75, +2.31], and −0.031 days capped loss [−0.092, +0.030]. The contrasts condition on the realized FIT and cutoffs and compare distinct attained risks. This experiment supplies a negative sensitivity result for the specified mixture at the matched AR operating points. The descriptive transport result documents loss of null control under the wrong calibration law. [Signed and pooled outcomes](../../results/dec28_ia/f28_i02_c08_ar_pilot/OUTCOMES.csv) [Paired contrasts](../../results/dec28_ia/f28_i02_c08_ar_pilot/PAIRED.csv)

The verified DEV profile projected 53.973 seconds across separate CAL, IID HOLD, AR HOLD and ALT workloads. The pilot ran for 55.64 seconds independently measured, with peak RSS of 217,796 KiB and no invalid paths. The review matched all 36 ALT and 108 paired ALT aggregates to the sign denominators, losses and corresponding HOLD readings. The result remains scoped to one FIT, dependence coefficient, mixture and pulse. [DEV seal](../../results/dec28_ia/f28_i02_c08_ar_profile/SEAL.json) [Run](../../results/dec28_ia/f28_i02_c08_ar_pilot/RUN.json) [Typed READY](../../results/dec28_ia/f28_i02_c08_ar_pilot/READY.json)
