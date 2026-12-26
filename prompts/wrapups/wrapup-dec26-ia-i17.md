# I17 centred observations and fitted AR innovations

## Context

The paired Gaussian K20 pilot uses one population and shared latent innovations at AR coefficients 0 and 0.3. Each coefficient has a separate drift-free FIT and separate thresholds for the four combinations of centred observations or fitted residuals with the unchanged R1 anchor or full covariance score. Seed 2026122617 keys independent CAL, HOLD and ALT roles with 256, 512 and 128 bases per cell. The two shift locations use one common raw shift vector and apply it before or after recursion as prespecified. Both signs share one ALT base.

## Validated Results

The fitted AR coefficients were −0.00331 and 0.29618, respectively. In the 0.3 case the fitted residual lag-one correlation in whitened FIT units was 0.00050. At 0.3 the innovation shift contributes 0.22314 nats on each post-change day. The observed step contributes 0.24521 nats at onset and 0.12015 per later day. Over days 126–250 the totals are 27.89294 and 15.14434 nats. The two targets have identical outcomes and paired rows at coefficient zero.

At 5% nominal and coefficient 0.3, the centred and residual HOLD counts were 26 and 25 per 512 for the anchor, and 33 and 28 per 512 for the full arm. Across both coefficients the range at 5% was 25 to 33 per 512. Seven of the eight point estimates exceeded 5%, and all eight pointwise Wilson intervals included 5%.

At 5% nominal and coefficient 0.3, residual-minus-centred capped loss under the full arm was −21.67 days [−24.67, −18.68] for the innovation shift and −11.71 days [−14.56, −8.87] for the observed shift. Useful recall rose 10.55 points [6.25, 14.85] and 25.78 points [19.17, 32.39], respectively. For the anchor, capped loss fell 18.39 and 10.96 days, respectively. The filtering-by-score interaction in capped loss was −3.28 days [−4.76, −1.80] for the innovation shift and −0.75 [−2.21, 0.71] for the observed shift. The full-minus-anchor intervals on the fitted residuals included zero for both shifts and endpoints. At coefficient zero the capped-loss interaction was −0.75 days [−1.34, −0.16].

| File | SHA-256 |
| --- | --- |
| `DESIGN.json` | `8ad868a1e32b27a9be15669b4774579eacdcc0bdbc0e9c29d5613afa277b5652` |
| `FIT.csv` | `07a45db2da7943f698a387f95026ce6e5f96f8336d13bbdb45219df42c834062` |
| `INFORMATION.csv` | `83563305e4868368749a96bf1a0bec384f6b2b91772fd3ab3b0d1e4c1ef78dd7` |
| `CALIBRATION.csv` | `6788dd90e05714d1dd9a16367fd2b64e383fa19a1c8697c82161d9c0d50a023f` |
| `HOLD.csv` | `ea7f28256bd67ae973ef6d96d125d9fe6defb8671fa086981dc4e10212ae0358` |
| `OUTCOMES.csv` | `718ec749b4ff787ab6a806ce3942c830140389261a573e736ba83e68c179a56b` |
| `PAIRED.csv` | `54fcfdb357f72602d9f4b29137f0bb9bbde159d2df78a30ae07b005cbc59be9b` |

## Errors and Dead Ends

The unchanged Opus patch passed 67 scoped tests across I17, T0, T1 and R1. The K20 worker completed successfully. Four FIT, four INFORMATION, 24 CAL and 24 HOLD rows were reconciled before the 48 ALT and 300 paired rows.

## Current State

Effective `claude-opus-5-6` supplied both source files in patch `e932d296fe0799cbd82ced333803539764b4ba3f0eaf3c91caf31811b5fa320d`. The K20 run used immutable source manifest `9df1ddb7360dd2713027c8cf428c691753a79323d652c465b586dcb9103a7531`. First-hit categories and all five paired endpoint means reconcile with corresponding arm summaries.

## Vigilance Points

Observed step and innovation shift have different path information at coefficient 0.3 despite the common raw amplitude. The filtering contrast includes each representation's fixed FIT scaling and separate calibration. The zero-coefficient control still uses an estimated coefficient and representation-specific thresholds. Paired intervals are conditional on this Gaussian population, FIT and CAL, and describe comparisons at common nominal levels.

## Recommendations

Keep the fitted residual and centred observation comparators on the same latent paths in any replication. Preserve separate shift locations and attained HOLD risks. Continue I18 on off-design nuisance schedules with frozen calibration.
