# F28-I05 | Finite prior and estimated geometry pilot

## Context

Effective Claude Code `claude-opus-5-6` authored the two-file runner and tests. The strictly integrated patch SHA-256 is `d16893798797a2fba7876d0b87e6a0c97a05b7243647e5dd169544dfcc432a9a`. The C07 score kernel and runner references matched commit `69b7e9f7e174a20a016511a0eff5cc75cb8cea1c` byte for byte. The F28-I05 and C07 targeted suite passed 96 tests and pyflakes passed.

## Validated Results

The independent DEV projection was 15.255 seconds. The pilot ran for 16.34 seconds with peak RSS of 223,776 KiB. Independent checks reproduced the FIT fingerprints and verified per-base target KL and support, exact CAL ranks and scope metadata, 14 HOLD rows, 42 signed and pooled ALT rows, 36 paired main rows and 90 paired access rows. Pooled Ledoit–Wolf D64 minus D16 recall increased by 41/256 on sparse targets and 51/256 on diffuse targets.

| Evidence | SHA-256 |
|---|---|
| `CAL_RULES.json` | `1c86670792969fd597d61af5c2f5d5cbf0bfd627c87db35058fa3d9e6abe9aab` |
| `HOLD.csv` | `11a2b1b5ec500fed7743e406db4b2d2db905a784094484b8542f4f442fb79519` |
| `OUTCOMES.csv` | `c5a22be86b1adc8a00952319f7b27f71da23790707e2d7b35f786dd21331d838` |
| `PAIRED_MAIN.csv` | `16f4d90bcff2acc05f64d432d0fdf34c1457aa3cc5297de499959f7095043044` |
| `PAIRED_ACCESS.csv` | `62b431f2a2d843415e6cd213f8982423bd8db3814ddd35beff796630f71f823b` |

## Errors and Dead Ends

The diagonal map left substantial residual covariance and very low useful recall. A wider bank gave no useful recall gain on sparse targets under diagonal FIT. The two target panels use independently realized cutoffs, so the observed risk for each panel and arm is preserved.

## Current State

The source-pinned DEV binding and verified pilot aggregates are ready for manuscript use. The privileged sign-blind true-direction arm is reported separately. [Scientific report](../../docs/sections/dec28_ia_f28_i05.md)

## Vigilance Points

The onset is on the frozen grid. The signed paths occur in pairs, and the pointwise confidence intervals are conditional on one covariance frame, FIT and calibration. The working scores under estimated whitening carry only empirical CAL readings.

## Recommendations

Use the fitted-geometry dependence and the separate geometry-access reference in the manuscript. No larger pilot is selected.
