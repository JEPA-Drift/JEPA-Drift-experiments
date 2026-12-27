# F28-I09 wrapup

## Context

Reconcile the raw Gaussian information budgets in the published C16 and B12 pilots on their actual detection clocks.

## Validated Results

C16 matches 10.541667 nats at day 375 and retains 5.333333 versus 5.270833 nats by day 250. B12 matches 7.266112 nats at day 250 and accumulates 14.239348 versus 14.532224 nats through day 375. The six-row endpoint CSV has SHA-256 `80d3c44f82ed65af6a6dc256aed8d4cda2b1035a1773aad8c5d3cd2128d78f43`. Source pins, attained risk, denominators, prealarms and capped losses are in the report.

## Errors and Dead Ends

The published information scopes use different endpoints. Both clocks are now recorded explicitly.

## Current State

The analysis reuses the C16 generator and audited B12 tables. It adds a report and a round-trip checked summary CSV.

## Vigilance Points

The raw KL budget describes the generating process. The C16 Gaussian likelihood diagnostic uses privileged inputs. B12 estimates use independent paths, while C16 pairs reflected paths within each base.

## Recommendations

Identify the endpoint and information time profile in any manuscript comparison of these pilots.
