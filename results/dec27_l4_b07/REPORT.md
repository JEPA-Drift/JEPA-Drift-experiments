# B07 | Representation by detector interaction

The contrast is (JEPA Page minus reference Page) minus (JEPA adjacent minus reference adjacent). It uses the two signs averaged within each of 128 independent bases. Both Page variants, both strata and nominal 2.5% and 5% are retained for reconstruction8, shuffled-label JEPA8 and PCA8. The 72 rows report paired changes in capped loss, useful first-hit rate and prealarm rate.

Under PRIVATE_SCALE_X2 at nominal 5%, diagonal Page gives a JEPA–PCA capped-loss interaction of +83.277 ticks, pointwise 95% interval [74.498, 92.057]. The four HOLD base-any counts are 37, 41, 44 and 54 of 1,024 for JEPA Page, PCA Page, JEPA adjacent and PCA adjacent. The paired useful-rate interaction is −1.301 on the difference-of-differences scale. The prealarm interaction is zero and degenerate.

The contrast describes complete pipelines at their attained operating points. Intervals condition on this world, frozen encoders, CAL and pipeline. The four attained HOLD risks do not establish population-risk equality. All contrast directions and both base-any and sign-mean risk readings are retained in [INTERACTION.csv](INTERACTION.csv).

Aggregate SHA-256 `8df75cf1431deb2a460d79b68bad6181db925bcac02f37e8aeb4e46caaf58765`. Source in `experiments/dec27_l4_b07.py`. Base first hits remain in the campaign's local aggregate directory.
