# L4 observed-X Bayes benchmark

## Context

L10 evaluates four predeclared shared-factor logits in the linear D0 world. It uses 16,384 DIAG draws and separates observed-X and privileged latent risks. Claude Code Opus 5.6 authored the benchmark, numerical correction and tests.

## Validated Results

All 12 aggregate rows and the deterministic input digests matched an independent audit. A solve using the observation covariance and order-96 integration reproduced all reported risks and regrets. The largest probability change from order 32 to 64 is `6.661338147750939e-16`. Thirty-two tests and the bounded smoke passed. The [report](../../results/dec26_l4_observed_bayes/REPORT.md) includes the four risk comparisons and SHA-256 digest.

## Errors and Dead Ends

The first call was refused with HTTP 429. The targeted wake admitted the same source mission after reset and received a complete Opus delivery. The subsequent numerical probe identified overflow in the regret helper at extreme finite logits. The Opus correction preserved the reduced smoke byte for byte and added a regression for the extreme case.

## Current State

The exact final source and aggregate are published on the exploratory branch. The observed conditional probability is available as a kernel for the next task.

## Vigilance Points

The observed-X reference uses known generator parameters. The privileged latent probability measures a distinct access regime. The benchmark concerns the linear Gaussian world and the specified task family.

## Recommendations

Use the observed-X risk as the reference for fixed representations in L11 and keep the latent comparator labeled separately.
