# ML05 matched AE and VAE in synthetic W153

One W153 fit compares width-eight AE and VAE codes on shared training rows, initial encoder, matching update budget and decoder family. The VAE exports its posterior mean. The 180-tick clock scores from tick 65, with the episode spanning ticks 81–144. Calibration uses 2,048 bases per stratum, HOLD uses 4,096 and ALT uses 256. The primary contrast is odd VAE minus odd AE under positive PRIVATE_SCALE_X2.

The paired L64 difference was +4.684 ticks, with pointwise 95% interval [2.943, 6.425]. HOLD risk was 2.539% for odd VAE and 4.761% for odd AE in CLEAN, and 5.542% versus 4.785% in X2. CLEAN risks were mismatched and X2 risk equivalence was unestablished. The loss is conditional on the fitted states and realized cuts. The comparison gives no matched-risk ordering.

The VAE recorded four active units under the declared variance threshold, numerical rank eight and participation-ratio effective rank 3.994. The zero-KL stochastic control did not meet its inclusion rule, so the contrast concerns the full training recipe. The released tables contain per-coordinate training diagnostics, matched losses, unchanged-twin outcomes and observed risks. The JEPA reference uses a pooled readout and a different masked training objective. The results describe one synthetic world, draw and initialization.
