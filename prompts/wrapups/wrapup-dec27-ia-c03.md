# C03 | Bernoulli tilt likelihood and delayed labels

## Context

C03 exposes causal accumulation of an explicit Bernoulli tilt and reports source access. Claude Code recorded effective `claude-opus-5-6` at requested high effort, with only Read, Grep and Glob and subscription quota allowed without overage. Original diff SHA-256 is `fc05bd4fb6b33ef6aeb9dc3f298ddf1db0f1c0bc92ef25bc374f1afbf67d1979`.

## Validated Results

C03 and the C02 regression suite passed 115 tests. The C03 tests compare exact Bernoulli null expectations and finite start mixtures with direct enumeration, verify causal label availability, and check Page behavior after negative evidence. The deterministic positive control passed in 0.27 seconds including pytest startup, with peak RSS 44,968 KiB.

## Errors and Dead Ends

The provider diff declared 133 and 185 lines for the two additions. The patch body contains 132 and 178 lines. Git applied the original artifact with `--recount`. Reverse applicability verified the body without source edits.

## Current State

The [source and fixture manifest](../../docs/sections/dec27_ia_bernoulli_tilt_ready.md) is available for peer reuse. Verification used synthetic fixtures only.

## Vigilance Points

The exact conditional mean uses the null probability at reveal time and predictable tilt. Learned probabilities require a separate argument or empirical CAL. The Page maximum requires joint CAL on the deployed stream.

## Recommendations

For peer comparisons retain event tick, label arrival tick, estimator access and the empirical calibration role in the result manifest.
