# F28-L07 unknown conditional direction

The [design](DESIGN.json) fixes the W101 9- and 17-direction banks, matched feature widths, six signed tilts, and the Page and finite start-mixture clocks. The [FIT seal](FIT.json) records the shared probability head, its independent prechange labels and the four frozen feature bases.

The [DEV table](DEV.csv) contains 18 generator-assisted moment diagnostics and 37 score-path witnesses. An independent run reproduced all 55 rows byte for byte and verified the matched null and alternative pre-onset paths, including the X-only control. The witness thresholds were discarded. The [DEV receipt](DEV.json) preserves the independent diagnostic role keys and the FIT digest.

In the privileged span diagnostic for the 17-direction banks, JEPA captured 0.491 of the generator's local Bernoulli information in the weighted linear span, reconstruction 0.587, PCA 0.481 and the fixed RAW projection 0.387. The fitted probability produced positive null increment drift for some tilts in the JEPA and PCA banks on DEV.

## Production calibration

The [CAL seal](CAL.json) fixes 37 strict thresholds from 512 independent prechange base paths. The selected level is rank 25 of 513, using the ordered complete-path maxima. Verification checked all thresholds against the saved maxima, reproduced the CAL cohort digests and rescored the first four bases with the independent scoring path. The CAL file SHA-256 is `70ffcc5bade2cf5a56e59f213f73542a764929e7432efc53931d7bf9aceaef5a`.

## Attained HOLD risk

The [HOLD table](HOLD.csv) contains 37 arm rows and 87 paired alarm contrasts over 1,024 independent null paths. Verification reconstructed all rows from the sealed first hits and independently rescored the first four bases. In the primary fitted-probability, 17-direction Page comparison, JEPA, reconstruction, PCA and the fixed RAW projection record 74, 27, 80 and 53 alarms, respectively. All four have 1,024 valid bases. These attained risks accompany the later ALT contrasts. The [HOLD record](HOLD.json) file SHA-256 is `88341c0fe85243ccb2aea22db7c25d312c43ec09121b62eecec2b7e75b560b5d`.

## Independent ALT

The [ALT table](ALT.csv) contains 37 arms and 261 paired contrasts on 128 independent conditional alternatives. The [ALT record](ALT.json) logs the X, X-only score, pre-onset label and pre-onset score checks across the matched null and alternative paths. Verification reconstructed all 298 rows, checked the raw cohort digests and rescored the first four bases.

| Page arm | Useful hits / 128 | HOLD alarms / 1,024 | Capped loss (ticks) |
|---|---:|---:|---:|
| JEPA8, fitted probability | 4 | 74 | 123.93 |
| Reconstruction8, fitted probability | 5 | 27 | 124.08 |
| PCA8, fitted probability | 6 | 80 | 123.63 |
| RAW projection8, fitted probability | 7 | 53 | 123.77 |
| True direction, fitted probability | 59 | 61 | 105.35 |
| True direction and probability | 48 | 52 | 108.24 |

Across both detectors and both basis sizes, every unknown-direction arm records at most seven useful hits, including those given the true null probability. The true-direction arms record 48 to 59. Each primary JEPA-versus-control loss interval includes zero, and HOLD risks differ across those arms. The X-only control retains identical scores on every matched null and alternative pair. These W101 observations identify a direction-access gap at the attained operating points. They support closing this finite-bank route under the registered stop rule.
