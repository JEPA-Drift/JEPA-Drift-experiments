# C15 | RMS and fixed Schur pilot

## Context

The pilot used the reviewed DEV PROFILE SHA-256 `3e33ee7ca73a0ee7e7c5377f8066c8482bfb86bab3d7e04d02501db40edbef0c` from commit `93bcf9482f25a784313d50092033399944ccb866`. The two Opus 5.6 deliveries and all 47 targeted tests are recorded in the DEV wrapup. The pilot used the same immutable score tree and design.

## Validated Results

Four CAL rows and 12 HOLD rows were reconciled before the 24 signed and pooled ALT rows. All 15 HOLD contrasts and 60 ALT contrasts preserve the four source arm totals. Each HOLD cell preserves 1,024 bases. Each ALT cell preserves 128 bases and 256 signed paths. The verified process completed in 16.92 seconds with peak RSS of 219,884 KiB. The pilot remained below the 90-second program ceiling.

| Published file | SHA-256 |
|---|---|
| `DESIGN.json` | `337a3ad6c692401d0f078e53265bc816eafaa834b9bb6b574b774405b31d81aa` |
| `CALIBRATION.csv` | `63664477780b35921f33453ebc4489e21e9109b447cc755c4d129b16d84ebbbb` |
| `HOLD.csv` | `d7b25ad7dc6f035202fe8bc5473eb0a6af141a57c9c9db6c13614ed54dac6f4b` |
| `HOLD_CONTRASTS.csv` | `b8c82bf01b1f8dbba78e2a7348de5b6ae0eeadeec73fe96a8c609a7ff0588365` |
| `OUTCOMES.csv` | `2b0321fcc2abb87dab8d880c717bdf4658acc3875e1d60f15aa30be241082682` |
| `ALT_CONTRASTS.csv` | `62e6217915df8673d1631b61417c75616b741e4a1c135d4aa06631aca8bb5867` |
| `STATUS.json` | `0301636b4e204f38c70ca0a9546a44aeb86d9f42658caa1c6ef3fb0c10c4f98b` |

Independent resource evidence SHA-256 is `a8667311b06cdb76be683e017b623fd1b1f3168a84b580fc35f3da1e41159d7b`. RSS in the experiment status is an earlier in-process reading. The report uses the independently measured process peak.

## Errors and Dead Ends

The pilot completed on its first admission. All six Schur-by-RMS useful-recall intervals include zero. The day-158 MIXED capped-loss interaction is −0.098 days with pointwise interval [−0.185, −0.011].

## Current State

The [pilot report](../../docs/sections/dec27_ia_c15_pilot.md) gives all attained risks and useful first-hit counts. It records the earlier-step prealarms and the change in attained risk when the nuisance starts later.

## Vigilance Points

The fixed Schur channel fits clean days 1–64. Both physical RMS and its cutoff affect the power comparison. Each contrast retains common nominal calibration and the arm-specific observed risk.

## Recommendations

Carry the signed denominators and prealarms into any subsequent cross-study comparison. Use the complete risk and loss rows to describe this one Gaussian design.
