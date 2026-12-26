# IA I04 selected GARCH-t7 extension at K97

## Context

The selected extension uses seed `2026122604`, GARCH-t7 CLEAN and QUARTER_X2, the strong RAW_FIXED shift, and identity, diagonal-of-shrunk-R1 and full R1 on common paths. Selection followed the K20 I01 and I02 results and preceded the K97 CAL512, HOLD1024 and ALT256 paired draws. The original dense solves and the strict within-family composite are retained. The selected DEV workload projected 679.73 seconds under a 1,500-second gate. The earlier unrestricted DEV-only projection was 2,870.79 seconds.

## Validated Results

HOLD false alarms at nominal 5%, out of 1,024 bases per cell.

| Stratum | Identity | Diagonal | Shrunk full |
| --- | ---: | ---: | ---: |
| CLEAN | 45 | 48 | 36 |
| QUARTER_X2 | 58 | 64 | 55 |

Across all 18 HOLD cells, 11 attained risks exceeded nominal. All nine CAL cutoffs used the declared order-statistic ranks and within-family maxima. The six future-perturbation checks reported zero prefix differences. The 18 ALT cells each retained all 512 signed first-hit classifications, with 256 bases per paired contrast.

At nominal 5%, full R1 improved useful recall relative to diagonal by 9.96 percentage points in CLEAN (pointwise 95% interval [6.07, 13.85]) and 5.47 points in QUARTER_X2 ([1.58, 9.36]). It had fewer observed HOLD false alarms in both strata. The corresponding capped-loss differences were −0.84 days in CLEAN ([−2.49, 0.82]) and 0.48 days in QUARTER_X2 ([−2.17, 3.12]). Relative to identity, full R1 reduced capped loss by 3.95 days in CLEAN ([2.24, 5.66] reduction) and 3.61 days in QUARTER_X2 ([1.35, 5.87] reduction). At nominal 5% the full arm itself reached 5.37% on QUARTER_X2.

These are paired comparisons at common nominal levels on a selected, fresh synthetic world. Pointwise ALT intervals condition on the FIT and CAL draws. Observed HOLD risk differences describe these particular draws, and the score is working evidence under t7 innovations.

## Errors and Dead Ends

The unrestricted profile deliberately stopped after DEV. The narrowed run passed the selected profile gate and exited 0. Its source came from effective `claude-opus-5-6`, and all 44 scoped tests passed, including compatibility of the earlier modes and K97 path equivalence.

## Current State

The aggregate files are under `results/dec26_ia/i04_selected_garch_k97/`. The source and test are `experiments/dec26_ia_i01.py` and `tests/test_dec26_ia_i01.py`. The unmodified Opus diff SHA-256 is `4c4021c375e3044d88f1ff0d9f7c88aead4467a1897713ff2a0b3e25b638e107`. The historical R1 implementation remains unchanged.

| Artifact | SHA-256 |
| --- | --- |
| DESIGN.json | `ee8279237aa4fcaa415e249ca6ac6f7b719489e755b8bcec08c06af7745b4adf` |
| PROFILE.csv | `581fd68201c2af9d4633814465fefa78901a352edacf82b546695e36a07e9b40` |
| CAUSALITY.csv | `2a861b69fb1889cf8608ad5bbe6215810de284d4547e49d2aa7808e3e6dadaf3` |
| CALIBRATION.csv | `a32269c8413f311bba0cfa19415482ed47b940abd2f6c8487a5c50b16b3ae37b` |
| HOLD.csv | `ddcec668bfbcc31698c6377b719c078eb7c8eff12ae6b1fcd868dcf1469f7458` |
| METRIC.csv | `35a1e960f2872f6f1a409ff49df9c64b73e13599f0e43ae8cb074a74981d541d` |
| OUTCOMES.csv | `a00dc50598b8df680749d144a0501bbe0c6e4166bb0ac9b602204469a9e9ff8b` |
| PAIRED.csv | `0936a8841bd435c03d9d4ed3336619256f60318c231540147a2b026a3bee761d` |
| COST.csv | `17d218e1768381476204e890ffb3f92904fc5aff81fa477e0b5b794116d70343` |
| unrestricted_dev_profile/DESIGN.json | `26305645d6b803d02a4fb6f287c89fb61aa8a39b17af1498ac71b1b65320bd69` |
| unrestricted_dev_profile/PROFILE.csv | `c1f4789c70d723e14e10ffce591690c97deb5392fd53ecc9080e725f2ce49740` |

## Vigilance Points

The data support a useful-recall contrast for the selected GARCH-t7 conditions at this width. Comparative capped loss versus diagonal remains unresolved. Coverage over calibration realizations and transfer to other backgrounds or widths remain separate questions.

## Recommendations

Reconcile the paired covariance-history diagnostic I05, then proceed to fitted-centre stress and calibration-conditional risk. Keep any further width extension conditional on useful first-hit contrasts.
