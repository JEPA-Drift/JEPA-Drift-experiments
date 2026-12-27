# B12 temporal bridge wrap-up

## Context

B12 uses the historical Gaussian AR(1) generator and frozen W101 JEPA8, reconstruction8 and PCA8. It compares levels, fitted raw prefiltering and fitted latent postfiltering with the same diagonal LR-JS Page clock and input observations. The observed-level step and standardized innovation shift retain distinct shape and placement. A generator-side comparison matches the conditional Gaussian KL of their first 125 changed raw ticks.

## Validated Results

The effective Opus 5.6 original patch had SHA-256 `4acd294fee6efce5163606c2a595ad4abe285338db28677f0a7fdb3916893f6c`. The corrective patch SHA-256 is `d4b126d74283ff4faead346b9c102b7c33f1b98fdd21521c820321a02b2b4256`. The reviewed source reserves HEAD_TRAIN 5,730,000–5,730,031, NORM 5,740,000–5,740,015 and DIAG 5,750,000–5,750,007. Pyflakes and 110 focused tests passed, with 17 Pandas round-trip deprecation warnings. A regression test compares the actual W101 DEV range with all four C04 DIAG reservoir ranges. The CLI preserves failure rows and returns failure for unusable supplied arms.

An independent raw-whitening calculation reproduced 7.266111889669 nats for the level step, 27.892943914275 for the original innovation shift and 7.266111889669 for its matched version. The matched innovation amplitude multiplier is 0.510392006207.

The real W101 GPU trial finished in 8.68 seconds. All 36 arm/condition checks and six zero-lag identities passed. The nine monitors have eight active dimensions. Independent verification replayed all raw NORM and DEV identities, checked the frozen W101 view hashes and matched the fitted raw lag of 0.602012702388. The [45-row DEV aggregate](../../results/dec27_l4_b12/DEV.csv) has SHA-256 `cbbf22dd7669d97eb752d87e484b5acf73ddd2def1dc37ce30ff5954aad332a9`.

The effective Opus 5.6 outcome-runner patch SHA-256 is `02807dfce299a78a294d8d53b60ed03e692cd07eaab4b6432b100c35733b391b`. Both counts match the delivered 555 implementation and 429 test lines. Pyflakes and 115 focused tests passed, with 44 Pandas round-trip deprecation warnings. The outcome runner reuses the DEV fits and target lock. The fixed grid has nine CAL cutoffs, nine HOLD arms and six paired risk contrasts, and 27 ALT arms and 108 paired contrasts. Synthetic tests exercised stage order, provenance, both digest gates, strict first hits and all three alternative constructions.

The production AR CAL job completed in 19.37 seconds. A separate GPU replay regenerated the published DEV fits, both CAL raw digests and all nine cutoffs exactly from sorted complete path maxima. Each strict boundary uses rank 25 on 512 independent AR(1) paths, giving 25/513. The [CAL seal](../../results/dec27_l4_b12/SEAL.json) has content digest `6967d007c75a2b109833011189c2d7ff5980cc04dca54d3708582cf7b9b39b68` and file SHA-256 `e3eb430c7952038a9ef29a9d8a669662adf0861fe513ec30f9aefe9ee17d28f3`.

The [15 HOLD rows](../../results/dec27_l4_b12/HOLD.csv) matched independent counts, risk contrasts and 9,216 private first hits. All paths were valid. The file SHA-256 is `b286db471f6689431b64aa5786684c9d64cd94456989029f4a8b2d2441ead24a`. The [HOLD manifest](../../results/dec27_l4_b12/HOLD.json) records exact cohort digests and private/public file linkage. On 1,024 null bases, the unfiltered/raw-filtered/latent-filtered alarm counts were 48/54/46 for JEPA8, 60/64/77 for reconstruction8 and 52/38/39 for PCA8.

The [135 ALT rows](../../results/dec27_l4_b12/ALT.csv) matched independent arithmetic on all 27 arms, 108 paired contrasts, 3,456 private first hits and all HOLD risk links. A separate GPU score replay reproduced every hit and raw cohort digest. File SHA-256 `a717b72db840391f7e063ff881972f55baae0b68e3244368c640a6fa41a07834`. The historical innovation minus observed-step capped-loss difference was −65.93 to −10.12 ticks across the fixed arms. When conditional raw KL matched, the range was −0.77 to −0.01 tick. Observed-step latent-filtered JEPA changed paired loss by −9.09 ticks with 46 versus 48 HOLD alarms per 1,024. The [report](../../results/dec27_l4_b12/REPORT.md) retains the full arm table and matched contrasts.

## Errors and Dead Ends

The initial B12 DEV range reused eight C04 ALT reservoir keys in the same seed, world and DIAG role. The first 64 rows for base 4,130,000 matched exactly in a key-replay audit. The original source candidate was rejected before running the production W101 DEV fixture. C04's published artifacts remain valid.

## Current State

B12 is complete through verified paired ALT. The scientific outputs and source-linked report are present.

## Vigilance Points

Raw path KL describes a conditional generator construction for 125 changed ticks. The alternative shapes differ. The comparison supplies no encoded KL bound. Filtering preserves the first row and uses only the declared lag. Fit, normalization, calibration and evaluation require separate draws.
