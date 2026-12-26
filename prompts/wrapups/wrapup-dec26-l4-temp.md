# L4-TEMP

## Context

L4-TEMP uses frozen world-101 views and the exact L18 IID, stationary AR and causal VOL backgrounds. It compares old threshold transport, source-known matched path calibration with two NORM choices and a fixed source-blind composite.

## Validated Results

All 50 focused tests passed. The bounded CUDA smoke qualified all 243 rows. Production took 350.8 seconds and its 243-row FAIR table has SHA-256 `7013542603943621bedb0e60ed55fc498c601c22881ea5ecac36f79f43500bee`. The table passed the provenance, cohort, rank, first-hit, risk, KL and paired interval audit. The [report](../../results/dec26_l4_temp/REPORT.md) records all rule and source outcomes.

## Errors and Dead Ends

No production path was invalid. The focused run reported 28 Pandas round-trip reader deprecation warnings. The source-blind composite yielded sparse useful detections on the fixed shift.

## Current State

Under stationary AR, historical NORM plus matched path CAL reduced JEPA HOLD risk from 4,089/4,096 to 249/4,096 and its ALT prealarms from 190 to 2. Useful first hits fell from 65 to 40 and capped loss rose from 98.418 to 117.656 ticks. Matched path CAL controls most of the historical size inflation. All source-specific outcomes remain in the table.

## Vigilance Points

Matched AR risk is conditional on the frozen representations and realized CAL. Finite path information for the fixed raw step differs across IID and AR. Source-known calibration and the source-blind composite answer different deployment questions.

## Recommendations

Run the bounded L4-INNOV Gaussian AR diagnosis with separate filter FIT and monitor NORM/CAL. Retain the unfiltered and coefficient-oracle references.
