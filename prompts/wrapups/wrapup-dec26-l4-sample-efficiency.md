# L4 fixed-representation sample efficiency

## Context

L11 compares fixed L03 representations on two seeded shared-factor tasks and two seeded observed-private tasks with nested label budgets. Claude Code Opus 5.6 authored the runner, focused tests and scientific correction.

## Validated Results

All 211 aggregate rows are complete. An independent audit matched the five L03 fit identities and L04 normalizer hashes, regenerated the role and label digests, reproduced the observed-X and privileged expected risks, and checked all 108 paired contrasts against the head summaries. Eighteen focused tests and the bounded CPU smoke passed. The [report](../../results/dec26_l4_sample_efficiency/REPORT.md) includes all family learning curves and the output digest.

## Errors and Dead Ends

The Opus correction made the Design Effect explicit in paired uncertainty and required a linear world for the observed-X posterior. A non-unit fixture verified the interval scaling. The independent audit matched normalizer hashes through L04 because the L03 aggregate predates that column.

## Current State

The aggregate, report and exact final source are published on the exploratory branch.

## Vigilance Points

Private-task excess loss remains high for all compressed arms. The negative matched JEPA comparisons are conditional on this world and these tasks, label prefixes and heads. RAW uses 65 coefficients and is a wider diagnostic.

## Recommendations

Use the fixed supervised projection control to examine whether label-directed compression improves the task fit. The compression frontier requires a retained verified frozen state.
