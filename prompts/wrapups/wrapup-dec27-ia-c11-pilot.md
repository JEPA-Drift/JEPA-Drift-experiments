# C11 | Reference dependence pilot

## Context

The pilot reused the exact Opus 5.6 source and sealed DEV profile published at `4c56d529766b00dad8290c12bf10023f964ec6c0`. The admitted PROFILE digest was `7f59c6748ddf9cffb118ce2047a65d2b03b37e6d0ac0c26d749868546af69002`, and the seal digest was `bfd1e9a891f74eb20227f6d76aae88d48c875faaabe78dbf0c4dac31c1533703`.

## Validated Results

The DESIGN, exact expectation and Gaussian law tables matched the DEV inputs. The gate projected 2.23 seconds. The independent record measured 3.55 seconds wall and 228,604 KiB peak RSS. The pilot has 12 CAL rows, 12 HOLD rows, 1,024 HOLD base rows, 12 ALT rows, 256 signed first-hit rows, 20 paired contrasts and 12 cost rows. All counts and paired estimates were independently reconciled against the first-hit tables.

| Published file | SHA-256 |
|---|---|
| `DESIGN.json` | `5eff483a13dc4c1dcf20afd2d9c2cd75c1706586259c54ca31397ee8c239f00a` |
| `EXACT.csv` | `e91a7a902c855d8d423b22cc211e8210a8196d3ba35b7cf8e619bfbb8ef6c619` |
| `INFORMATION.csv` | `f2aa83b2ab09c35c57f428894b857d3b3ce7f91f038f384d6534ee16718b849b` |
| `GATE.csv` | `36c045776fd1e624a6db4c31102ac04cd0a80f974d2a1431636106b12a793448` |
| `CALIBRATION.csv` | `a04346d02fd6942c60f02933f7f970c117629cf8152429adacd95220d393f880` |
| `HOLD.csv` | `b50f6b71c25cf0c8e92db56a4ef10fe9830f3258808341919a7579b5d957b852` |
| `HOLD_FIRST_HITS.csv` | `cdb56b1fd95dd15a333b47d27cc4323b4a7c557914feecfcfa1f8452cef998c5` |
| `OUTCOMES.csv` | `99fc7f4596ce92e6bf49d20f0238518cf8c642bc536fdff10e6cb8516fa42008` |
| `ALT_FIRST_HITS.csv` | `3ff5dd446ef39cd65f8a777b091de0ac5301923a24943c0d13a176f09888efbf` |
| `PAIRED.csv` | `cdc2ac58420b13b061974b24a6c412d8ded31c86961ebbc92e60979945d3f305` |
| `COST.csv` | `160e2ba288fcf4a9b78b9d5cb7c08da5db9502e6b261f79c24a54243a523f807` |

The local independent resource record has SHA-256 `3e6e2cf165b09db9fe3698bef1a6fbbff6528d3e4a04df834ed550e9b22623f0`.

## Errors and Dead Ends

The pilot completed on its first admission. Under empirical calibration the reuse arm had zero useful hits out of 256. Its distinct reference cost is one vector per base.

## Current State

The [pilot report](../../docs/sections/dec27_ia_c11_pilot.md) gives the finite-sample operating points, role and sign denominators, prespecified contrasts and reference budget.

## Vigilance Points

The analytic capital threshold is available only under fresh conditional exchangeability. The empirical controls use their own CAL cutoffs. One pair of equal observed HOLD counts does not establish equality of population risk.

## Recommendations

Carry the observed risk, the capital rule and the reference-use schedule together when quoting a pilot comparison.
