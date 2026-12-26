# L4-ACCESS

## Context

The reserved conditional test decomposes the L06 residual comparison into a shared fitted observed-X probability, the true null probability, and a privileged scalar local score. It uses the same fixed label direction in one frozen world and a separate offline probe diagnostic.

## Validated Results

All 45 focused tests passed. The smoke and production each emitted 37 complete rows. The production digest is `60abb500abc2c77b538a4bf5b37a96b074d2a32093eab8dfb435662b7cdf1988`. The audit verified five cutoffs, the exact twin gate, head label use, 16 paired contrasts and separate offline roles. See the [report](../../results/dec26_l4_access/REPORT.md).

## Errors and Dead Ends

No production path failed. Fitted and true-probability residuals were both close to the loss cap, including on RAW64. The matched-clock scalar score also had few useful first hits.

## Current State

True minus fitted paired loss is +0.559 ticks for JEPA8 and −0.215 for RAW64. Both intervals include zero. The offline linear proxies remain distinct from the outcomes of a sequential score.

## Vigilance Points

All results condition on world 101, initialization 0, the L06 conditional change and realized CAL. Privileged true probability and direction are separate from fitted or deployable access.

## Recommendations

Retain this diagnostic as a bounded non-gain. Use the existing L06 likelihood comparator as a positive diagnostic for the predeclared label-availability stress.
