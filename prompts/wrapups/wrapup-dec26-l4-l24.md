# L24 frozen synthetic view interface

## Context

L24 reuses the L12 verification of the frozen L13 states and fixed PRETRAIN readouts. It exposes the four L4-RISK views as local current-row callables and exports public synthetic metadata.

## Validated Results

All 73 focused tests passed. The CUDA export checked four views and yielded SHA-256 `cf6c024e8af737d5be5cb52c32af877b12f04e0729a7938753bb448931559da6`. Both same-size causality probes returned zero change for every view. The largest scaled single-row comparison difference was 6.19 × 10⁻⁸. All four current-row positive controls responded. See the [report](../../results/dec26_l4_l24/REPORT.md).

## Errors and Dead Ends

Round-trip Pandas reads issued 51 deprecation warnings during the focused run. No view failed its production probes.

## Current State

The four callable exports and their metadata retain the verified PRETRAIN lineage, source identity and feature dimensions. The local interface accepts the verified original CSV and an authorized checkpoint directory.

## Vigilance Points

The current-row checks use bounded synthetic fixtures. A consumer must qualify its score and calibration against its own null and data availability.

## Recommendations

Use the metadata as the synthetic interface contract for the IA consumer.
