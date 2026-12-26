# IA-CENTER — fixed-direction uncertainty and two-sided evidence

## Context

The K20 experiment uses a fixed coefficient `0.25 e1`, independent Gaussian FIT of size 1,024 with known identity covariance, and a common crossing threshold of 25. Each sign retains the I09 start mixture. The primary statistic is the equal-weight mixture of the two complete sign capitals. HOLD has 4,096 independent bases, and ALT has 512 independent bases with paired positive and negative shifts of magnitude 0.5 from day 126. The useful window ends on day 250.

## Validated Results

The whole-ball and projected-interval multipliers are 1.0478838283 and 1.0201236664. Their log penalties per active day are 0.0467727289 and 0.0199238615. The covered-FIT crossing bound is 4% for the two corrected arms, and the unconditional bound is 5% after adding the 1% FIT noncoverage allowance. The known-centre control has a 4% bound. The estimated centre without correction has no theoretical bound in this comparison.

HOLD coverage was 4,043/4,096 for the whole ball and 4,056/4,096 for the projected interval. The corresponding corrected mixtures crossed on 0/4,043 and 8/4,056 covered bases. ALT coverage was 503/512 and 508/512. The 30-second gate passed with 5.915 seconds projected. Wall time was 7.30 seconds, with peak RSS 216,596 KiB.

| Two-sided arm | HOLD crossings | Plus useful hits / 512 | Minus useful hits / 512 | Mean capped loss, days | ALT prealarm paths | Delay given useful hit, days |
|---|---:|---:|---:|---:|---:|---:|
| Known centre | 100/4,096 | 508 | 507 | 62.25 | 0 | 61.69 |
| Estimated, uncorrected | 139/4,096 | 506 | 505 | 63.16 | 2 | 62.36 |
| Whole ball | 0/4,096 | 241 | 269 | 109.33 | 0 | 93.53 |
| Projected interval | 9/4,096 | 461 | 472 | 82.03 | 0 | 77.84 |

Projected minus whole ball gave +41.31 useful-recall percentage points [39.03, 43.59], −27.29 capped days [−28.47, −26.11] and +0.22 HOLD points [0.08, 0.36]. Projected minus uncorrected gave −7.62 recall points [−9.20, −6.04], +18.88 capped days [18.11, 19.64] and −3.17 HOLD points [−3.71, −2.64]. Intervals are pointwise 95%, paired by independent base and averaged over ALT signs first. The projected interval reduced the conservative penalty in this fixed-direction setting. Its risk and power trade-off is reported at the common numerical threshold.

Aggregates are in `results/dec26_ia/ia_center_final_k20/`.

| File | SHA-256 |
|---|---|
| `DESIGN.json` | `416886824055b28e246e1007ba72dc229d692a3d53263e10fad81ebd0f142064` |
| `CONSTANTS.csv` | `9271cae07d8bbc25f80075a47e4b5137bf69f0a34ddfcc022573bafa7750016c` |
| `DEV_PROFILE.csv` | `334db034bf683b02780d6598bc01e9a25b9283e85d13b7d74aae7a8da9e23c21` |
| `PROFILE.csv` | `a8a6db4580082181cfbcfa7934b90ae2c19a87ab9da31d431ecca74c425662d3` |
| `HOLD.csv` | `5dd59a005b1f5b658ea4387d443bc69048caf4684c80b241d2af10dcb07d816e` |
| `OUTCOMES.csv` | `5153036b17de7547e4b18e7839b7b773df75b795b17965c75fac8b02035c61dc` |
| `PAIRED.csv` | `046dd61ccf65b69d7543db9f91ba942339d6481e1bc56e26a7450f524d710a50` |

## Errors and Dead Ends

The first implementation call was refused with a five-hour quota limit. The post-reset Claude Code Opus 5.6 attempt delivered the implementation. A second Opus delivery handled repository compliance by removing comments and changing two test CSV readers to round-trip precision. Runner AST equality and 23 passing focused tests were verified.

## Current State

The frozen DEV and final roles completed. The historical I09 results remain a separately labeled one-sided reference.

## Vigilance Points

The projected guarantee requires a pre-fixed direction, independent Gaussian FIT with known covariance, and conditional central symmetry about the true fixed centre in monitoring. The result uses one fixed synthetic design. The empirical rates quantify finite-epoch behavior under that design. Both signs are evaluated and the uncertainty intervals are pointwise.

## Recommendations

Keep the observed null crossings and both ALT signs together when synthesizing the power recovered by the projected interval. Evaluate the reserve IID unused-reference control separately.
