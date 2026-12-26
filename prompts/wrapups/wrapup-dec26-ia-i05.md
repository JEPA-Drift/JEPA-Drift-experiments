# IA I05 covariance exposure to the injected mean

## Context

The focused K20 GARCH-t7 pilot uses seed `2026122605`, CAL256, HOLD512 and ALT128 paired bases in CLEAN and QUARTER_X2. Both arms score the same transformed rows with the same predictable R1 coefficient. The privileged comparator subtracts the known injected shift from the historical rows used to estimate the covariance penalty. It retains the observed path's normalizer, predictable mean and frozen geometry. The strong RAW_FIXED shift is persistent or ends after day 157 in EPISODE_32.

## Validated Results

The two arms shared the exact CAL maxima, cutoffs and HOLD hit days. Observed HOLD false alarms per 512 bases were 3 and 2 at nominal 1%, 9 and 8 at 2.5%, and 22 and 25 at 5%, in CLEAN and QUARTER_X2 respectively. All 24 diagnostic identities passed, including zero past-only and common-null gaps. All 24 ALT cells retain 256 signed first-hit classifications, with 128 bases per paired contrast.

At nominal 5% for persistent shifts, privileged minus observed capped loss was −4.01 days in CLEAN (pointwise 95% interval [−4.98, −3.04]) and −4.08 days in QUARTER_X2 ([−5.20, −2.95]). Useful recall increased by 4.30 points in CLEAN and 5.47 points in QUARTER_X2. Each comparison uses identical null paths, cutoffs and observed HOLD risk.

For EPISODE_32, before-offset recall increased by 0.78 points in each stratum, with a pointwise interval [−0.30, 1.86] points. The capped loss intervals also span zero. The first hit remains the original endpoint, with before-offset recall reported separately. At day 157 and window 64, the observed-minus-privileged DEV penalty difference averaged 0.00261 on CLEAN and 0.00222 on QUARTER_X2. The table retains both positive and negative differences.

## Errors and Dead Ends

The initial test incorrectly required nonzero covariance gaps on every day exposed to the shift. Both moment estimates can equal identity when their shrinkage intensities reach one. Opus corrected the assertion only. The runner, formula, seed and thresholds stayed fixed. All 30 scoped tests passed before compute, which completed with exit 0.

## Current State

The aggregate data are under `results/dec26_ia/i05_covariance_exposure_k20/`. The source and test are `experiments/dec26_ia_i05.py` and `tests/test_dec26_ia_i05.py`. Both deliveries were effective `claude-opus-5-6`. The unmodified source/test diff SHA-256 is `24dd7d95fe4dc7726cd94f5bf51147f18bc798a3a1e6b1d6192a4d3e09c2a4d9`. The unmodified test correction SHA-256 is `cfb3af2db91fb7d8ce4058a6fa745f07bfd2513a12389c50709f3a9cb675a686`.

| Artifact | SHA-256 |
| --- | --- |
| DESIGN.json | `f3e3d8fea51f741e4641ffdd6ddbad4d94dd417e5982c75a5e8c272cb2bd56e5` |
| PROFILE.csv | `b7de6ed49fa4a81540be291fc50b490e3032ec2ab656a70192cb51b56286e137` |
| CHECKS.csv | `3ce09c5a7cbe42e203bb2d56a100ff6f1c0105153d67694e0399f6e66e02a8f0` |
| PENALTY.csv | `2d5af37b01ee321375dfcab33969f5f4c2b153347db02be4aedb25a67d4e9ba8` |
| CALIBRATION.csv | `b0a10de0ae42bbabef5a90b0856e5415a3a7fcd19e8d4e90ba0c3bc2d99da56b` |
| HOLD.csv | `aa98e34ed10c3c8b0019b083f099458cf75eb92f88f47d8fd18bf7c1fbe9b539` |
| OUTCOMES.csv | `049671f41c7b7b75f782a3a55850c38507cf73350fbc78a25b7eddd61797be6f` |
| PAIRED.csv | `019d66b6c00e267b10e820f7ab7268ad74c934edcd876a6b8439c57e6fd0539c` |
| COST.csv | `91cd00f563ec15b319abccb1a882264258759f960788fd6c75382d845454ad0a` |

## Vigilance Points

The privileged state requires the known injected shift. The result isolates its effect on the quadratic penalty at the observable coefficient and transform, conditional on one synthetic world and one calibration. The intervals are pointwise over paired bases.

## Recommendations

Carry the matched-null covariance result into the mechanism discussion. Proceed to the fitted-centre stress of bounded factors and keep the short-episode non-gain visible.
