# F28-L07 unknown conditional direction

The [design](DESIGN.json) fixes the W101 9- and 17-direction banks, matched feature widths, six signed tilts, and the Page and finite start-mixture clocks. The [FIT seal](FIT.json) records the shared probability head, its independent prechange labels and the four frozen feature bases.

The [DEV table](DEV.csv) contains 18 generator-assisted moment diagnostics and 37 score-path witnesses. An independent run reproduced all 55 rows byte for byte and verified the matched null and alternative pre-onset paths, including the X-only control. The witness thresholds were discarded. The [DEV receipt](DEV.json) preserves the independent diagnostic role keys and the FIT digest.

In the privileged span diagnostic for the 17-direction banks, JEPA captured 0.491 of the generator's local Bernoulli information in the weighted linear span, reconstruction 0.587, PCA 0.481 and the fixed RAW projection 0.387. The fitted probability produced positive null increment drift for some tilts in the JEPA and PCA banks on DEV. Production CAL, HOLD and ALT are pending.
