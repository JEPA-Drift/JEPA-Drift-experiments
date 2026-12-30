# ML03-R raw-centered and odd geometry

This descriptive W151 pilot holds one fitted JEPA encoder, FIT1024 input center and the odd arm's coordinate scales fixed. Its primary comparison is centered raw minus odd code in PRIVATE_SCALE_X2 at the 375-tick clock. Each stratum uses 512 CAL, 1,024 HOLD and 128 ALT bases. The procedure applies the larger of the two strict rank cuts per arm.

Raw minus odd L125 was +41.625 ticks in X2, with pointwise paired 95% interval [34.484, 48.766]. L64 was +9.695 [7.460, 11.931]. The raw and odd HOLD risks were respectively 3.613% and 5.762% in X2, and 0.000% and 5.273% in CLEAN. CLEAN risks were mismatched and X2 risk equivalence was unestablished. These conditional estimates support no matched-risk ordering.

The tables retain the affine control, alternative centering, useful alarms, scores and geometric diagnostics. Held-out access uses path means in the linear CLEAN mean-target contract. Access is withheld in X2, where the finite mean response and covariance remain available. The numerical rank and participation-ratio formula are specified in `geometry.csv`. The derivative-free pilot is distinct from the original tangent contrast, which remained blocked before calibration.
