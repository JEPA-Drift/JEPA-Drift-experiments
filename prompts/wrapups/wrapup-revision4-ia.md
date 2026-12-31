# Revision 4 IA wrap-up

## Context

The IA campaign qualified and executed a matched-support comparison of marginal and conditional Student likelihoods at a fixed onset. It also checked the archived synthetic Student prior interaction and ran three prespecified controls. The researcher authorized a GitHub push of the aggregate findings on the IA exploration branch.

## Validated Results

- Shared scale, 4,096 changed pairs. Conditional minus marginal mean capped time was −1.730224609375 days. Its paired 95% t interval was [−1.905003646791, −1.555445571959] days. The two held-out risk checks passed.
- Independent scales after recalibration, 2,048 changed pairs. The deliberately misspecified conditional rule took 2.9072265625 days longer on average.
- Independent scales at the shared cutoffs, 16,384 null pairs. Conditional and marginal alarms were 1,805 and 732.
- Variance schedule at the shared cutoffs, 16,384 null paths. Conditional, marginal and Gaussian alarms were 770, 794 and 901.
- The historical A0 check verified 21 partitions. The ALT interaction was 5.6845 days and the HOLD interaction was 0.0027 on the probability scale.
- The consolidated CSV SHA-256 is `acd7fed1591be5583e06b4e8304c4c22a1af08c152b1ef785a5f5ec5733f510a`. The output checksums and threshold bundles are in the results directory.

## Errors and Dead Ends

The initial implementation launch stopped before the provider call because the service environment lacked Git on PATH. It was retried with the approved absolute executable. The completed evaluations used the single authenticated preproduction design and its fixed cutoffs.

## Current State

The IA queue is closed. This commit contains the aggregate tables, English supplement, synthetic seed registry, threshold bundles, implementation and focused tests. The deterministic and import-isolation suite passed 91 tests and eight subtests. The code review and independent aggregate checks covered the density ratio, strict crossing, frozen thresholds, path counts and paired intervals.

## Vigilance Points

The primary result is conditional on the fitted cutoffs in the stipulated synthetic null and one fixed support and onset. The historical paired estimates are retrospective. The three A3 evaluations are secondary and use independent cohorts.

## Recommendations

A prospective historical evaluation would require a separately defined unexamined period and a prespecified false-alarm budget.
