# I12 onset sensitivity under fixed capital

## Context

The K20 CLEAN pilot uses the known-centre E0 factor and seed 2026122612 with 1,024 HOLD bases and 256 paired ALT bases. The sole fixed start is day 65. The uniform and geometric policies use the same sixteen predetermined starts and unit capital. The geometric relative weight of successive starts is 0.85. Raw-space shifts begin on day 89 or 217 on the same base noise and target draws. Every schedule uses the analytic crossing threshold 20, and the useful window is 125 days from the actual onset.

## Validated Results

Thirty-three scoped tests passed and the worker exited 0. All 33 schedule-weight rows, three HOLD rows, six signed ALT rows and ten paired rows were checked. HOLD crossings were 39/1,024 fixed, 31/1,024 uniform and 34/1,024 geometric.

Geometric minus uniform capped loss was −5.11 days [−5.88, −4.34] at onset 89 and +1.27 days [0.40, 2.14] at onset 217. The paired change in that effect was +6.38 days [5.22, 7.53]. The useful-recall differences were +1.37 percentage points at day 89 and −1.56 at day 217, with a paired change of −2.93 points [−4.56, −1.30]. The fixed arm's capped-loss difference against uniform was −7.47 days at onset 89 and +10.04 days at onset 217. At the late onset, the fixed, uniform and geometric policies had 12, 4 and 8 prealarms out of 512 signed paths.

| Output | SHA-256 |
|---|---|
| DESIGN.json | `35a88c72866fe1a12eefac757242ced1e02a27dea4ab93c82e6940d28190ee46` |
| SCHEDULES.csv | `d774a7d093cc0462462814b4a4d08441b81c6820d2d28f623636b450f0bec45a` |
| HOLD.csv | `b1e9ecfdad47653c72eb232b183a21eb43ad76c9803681590541bd53b6554e83` |
| OUTCOMES.csv | `7eba10b5b4f111b21416950b802647df2580ee4b8308a2ed69842c953b32883a` |
| PAIRED.csv | `435301ffa69119e9c24dc17eca2387f95d691ff5adf92bcdbfae26624d6278ca` |

## Errors and Dead Ends

Front-loading capital improved the early-onset result and incurred a late-onset cost. The fixed-start arm showed a larger late-onset penalty.

## Current State

The Opus patch SHA-256 is `7c0c6663c1b75062e7b87a8dfb93cbcbf24bb77e382ecf76a498176b1bce1f34`. The output tables map to `experiments/dec26_ia_i12.py` and `results/dec26_ia/i12_onset_sensitivity_k20/`.

## Vigilance Points

This is one CLEAN world and two prospectively chosen onsets. The paired effects use common signed base draws, and the pointwise intervals are over independent bases. The theoretical bound is common, while the observed HOLD risks differ.

## Recommendations

Retain the pre-onset first hits when comparing repeated-monitoring policies.
