# F28-L02 — W101 input-center DEV qualification

The qualification reuses the four frozen W101 encoders and the exact published F28-L01 lock. Two distinct unreflected FIT streams supply the raw centers for panels A and B. Each panel keeps nested FIT128 and FIT1024 estimates and its own fresh NORM bases. Each symmetric sign is encoded as an actual observation and with its own reflected inputs. The skew witness uses one orientation and excludes the known-center arm.

| Qualification | Audited result |
|---|---|
| FIT domains | Both 1,024-row FIT streams and all four center digests were independently replayed. The calibration and evaluation roles remain disjoint and were closed during the DEV trial. |
| Encoder and causal inputs | The independent replay matched the frozen source, four encoder identities, actual signed-input score readings and exact score prefixes under future-row changes. |
| Access | All 136 rows passed. The 16 known-center rows are explicitly privileged. The 40 skew rows use a single orientation and no privileged center. |
| NORM cache profile | Panel A encodes 32 fresh bases at one sign, four input endpoints, 375 ticks and eight coordinates per view. The independent replay matched the raw input and prefix digests and all four code arrays byte for byte. The profiled A-NORM stage took 5.9 seconds. |

The complete trial took 27.56 seconds on the L4. The retained [cache manifest](A_NORM.json) records digest evidence for the ephemeral local arrays. These checks qualify the source and lock. Risk and power remain to be estimated on separately staged CAL, HOLD and ALT. The [prospective decision rule](DECISION.md) was published before constructing this lock.

The [lock](LOCK.json) has content SHA-256 `4999106a49882dd0e6c28e8bb1792dc86a9b3f0f0549840f589b1686ee0be116` and file SHA-256 `0aab91df2f84b0c70dd87a4e8431d5781aadaa8bab93dfead46b5ac1a82e94eb`. The [DEV table](DEV.csv) has file SHA-256 `b5122e6600737fa8b245bc42aa3a86c4456f089e77fe1048774128da13c42a14`. The A-NORM manifest has file SHA-256 `aba2badc102c96dc04ce7add41a5d85e301c36cd83d59bcd7d656422d3edd8cc`. The [source](../../experiments/dec28_l4_center_risk.py) is pinned at `606a0f7921d8b1e6d6656721d547e65dab1b769f`.

## Production calibration

The audit replayed all eight NORM/CAL cohort digests, 48 fitted transforms, 288 symmetric cutoff rows and 120 skew cutoff rows. Each condition cutoff is the 25th highest of 512 complete-horizon base maxima and uses a strict exceedance. Positive orientation contributes its own maximum. Historical base-any contributes the maximum over its two signs. The composite policy uses the larger of CLEAN and PRIVATE_SCALE_X2's condition cutoffs. The nuisance binds 93 of the 96 symmetric composite rows, and CLEAN binds the other three. This is a property of the realized CAL sample.

The skew grid compares transported CLEAN and composite thresholds with matched skew thresholds on the prespecified positive orientation. The same skew raw paths are shared by the two FIT panels. The panels retain their own centers and NORM transforms. The seal contains the exact regime and endpoint metadata for each row.

The [calibration seal](SEAL.json) has content SHA-256 `e5ebe064db6480522a943cb21542244c976e84d5c75c13f72e26280a5a93699b` and file SHA-256 `020c6d120944263e0c115327faf7039c418caff3cddab55afb8cf39650fc2a44`. The GPU cache stage completed in 305.79 seconds and the CPU seal in 78.16 seconds. HOLD and ALT remained closed through the independent cutoff replay. HOLD evaluates the frozen cutoffs after this publication.

## Production HOLD

The [HOLD table](HOLD.csv) contains 504 arm rows and 656 paired contrasts, all complete, with zero invalid bases in the arm rows. The [replay](HOLD_REPLAY.json) independently rebuilt cutoff scores and crossed the frozen thresholds by direct arithmetic. It reproduced every table row and the first-hit content digest across 136 private arrays. The [HOLD receipt](HOLD_RECEIPT.json) records the six cohort manifests and the exact CAL, lock and prospective decision digests.

These are JEPA8 positive-orientation alarms per 1,024 bases at the composite cutoff. The known-zero reflection column is a privileged synthetic reference.

| FIT panel and null | Raw | Known zero | FIT128 odd | FIT128 odd, recentered | FIT1024 odd | FIT1024 odd, recentered |
|---|---:|---:|---:|---:|---:|---:|
| A, CLEAN | 0 | 45 | 42 | 59 | 45 | 53 |
| A, PRIVATE_SCALE_X2 | 46 | 46 | 53 | 66 | 53 | 52 |
| B, CLEAN | 0 | 46 | 43 | 45 | 44 | 36 |
| B, PRIVATE_SCALE_X2 | 44 | 49 | 43 | 48 | 54 | 43 |

The raw composite cutoff is bound by X2 in both panels and yields zero observed CLEAN alarms. Known-zero odd reflection alone produces 45/1,024 and 46/1,024 CLEAN alarms in A and B. Relative to raw, these are paired increases of 4.39 [3.14, 5.65] and 4.49 [3.22, 5.76] percentage points, respectively. All estimated-center variants likewise exceed the raw CLEAN risk by more than one point.

The comparison within the odd family uses each fitted procedure's own sealed composite cutoff. The following entries are estimated-center minus known-zero odd CLEAN risk in percentage points, with pointwise paired 95% intervals. The recentered rows include an additional latent recentering step.

| Estimated-center JEPA8 variant | Panel A | Panel B |
|---|---:|---:|
| FIT128 odd | −0.29 [−1.52, 0.93] | −0.29 [−1.36, 0.77] |
| FIT128 odd, recentered | +1.37 [0.13, 2.61] | −0.10 [−0.79, 0.59] |
| FIT1024 odd | 0.00 [−1.15, 1.15] | −0.20 [−1.17, 0.78] |
| FIT1024 odd, recentered | +0.78 [−0.33, 1.90] | −0.98 [−1.91, −0.04] |

These descriptive comparisons show mixed CLEAN risk changes across panels. The estimates reflect both the center choice and each procedure's separately calibrated cutoff. The complete [HOLD table](HOLD.csv) retains the other representations, endpoints, cutoff policies and skew controls.

## Production ALT and prospective decision

The [ALT table](ALT.csv) contains 2,112 complete rows on four fresh cohorts. Each FIT panel uses the same 128 bases across its two nuisance conditions, with a predesignated positive orientation and a separate historical base-any endpoint. The [ALT replay](ALT_REPLAY.json) reproduced all outcome rows, the 192 [decision rows](ALT_DECISION.csv) and the digest of 98,304 private signed first-hit entries from the [receipt](ALT_RECEIPT.json).

On PRIVATE_SCALE_X2 at the composite cutoff, raw JEPA8 records 12/128 and 8/128 useful positive-orientation alarms in panels A and B. The known-zero odd reference gives 127/128 in both panels. Each of the four estimated-center variants reaches 127/128 in A and 126–127/128 in B. Each estimated-center variant has a positive lower endpoint for its pointwise paired useful-recall interval versus raw in both panels. Mean capped first-hit loss falls from 124.14 and 124.55 ticks to 43.06–48.45 in A and 47.49–55.35 in B.

Against the prospective raw comparator, the four estimated-center JEPA8 variants exceed the CLEAN risk allowance in both panels. Their observed increases range from 3.52 to 5.76 percentage points, with pointwise paired 95% lower endpoints ranging from 2.39 to 4.33 points. Across all four representations and four estimated-center variants, eight comparisons fail the prospective rule and eight are inconclusive. None advances. The differing attained risks limit the interpretation of the recall and loss gains.
