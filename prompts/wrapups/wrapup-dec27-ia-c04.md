# C04 | Adjacent and independent-reference window response

## Context

C04 measures the deterministic mean response and compares three complete causal monitoring banks in one Gaussian pilot. The two-file source and tests were delivered by effective Claude Code `claude-opus-5-6` at requested high effort with read-only tools and allowed subscription quota. The source patch SHA-256 is `42c60b3bd34bd7a28e7156ad5226386b444204578ce15fe105c19656cec8acfb`.

## Validated Results

C04 and the C02 regression suite passed 97 tests. The standalone profile used DEV only. The pilot reprofiled a 9.213-second workload under its 120-second compute gate and completed in 12.91 seconds with peak RSS 269,352 KiB. Independent checks evaluated all 5,220 response rows against the mean and trace equations, confirmed the six strict CAL and HOLD readings, and checked 54 outcome, 48 estimate and 48 paired rows, including signed denominator sums and the inclusive episode offsets. The [scientific report](../../docs/sections/dec27_ia_c04.md) gives the primary counts.

| Aggregate | SHA-256 |
|---|---|
| DESIGN | `ca53e3783f563126454c6aea268002062001adf47fbf7ae44298514af6fcbe3a` |
| HOLD | `f3763c7149207ea433ba35ead52127d22692800b7c06f0c0ea03b58b61dd0034` |
| OUTCOMES | `6a7b02c609bcd982269eafa569d38a655a932c7aebdaeeb92ba2698e45ddac72` |
| PAIRED | `cd5bd8c9ea56e65d524a0b64554405512b809ef1397a48cd65ca8e4fbb97d346` |
| RESPONSE | `f2eaa5c255d064cbae401b849cd06e610f8074ee4a0f318f71e26949ea274afc` |

## Errors and Dead Ends

The 32-day before-offset recall contrast between the adjacent and independent-reference arms was exactly zero at nominal 5%, with a paired pointwise 95% interval spanning zero.

## Current State

The completed [pilot aggregates](../../results/dec27_ia/c04_window_pilot/) retain the original independent role sizes, reference budgets and endpoint categories.

## Vigilance Points

Analytical member expectations describe the mean response and covariance trace. Empirical risk and power refer to the calibrated maximum over a complete bank. The reference comparator consumes extra null observations and the w64 contrast member enters after onset.

## Recommendations

Use the retained counts through the offset for episodic comparisons and quote empirical HOLD risk with the paired contrasts.
