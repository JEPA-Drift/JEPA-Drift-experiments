# P3 conditional DEV

`JEPA_COND_DEV_20261218` · `EXPLORATORY_NOT_CONFIRMATORY` · `FINAL_GO_ABSENT`

**Disposition: `BENCHMARK_UNINFORMATIVE_FOR_THIS_BUDGET`.** P1 did not clear the registered P3 gate. The P3 model, training/evaluation entry points and compute qualification are implemented. The campaign stopped at the gate before profiling or fitting the neural pair. [P1 oracle and power report](P1_POWER_ORACLES.md) · [P3 design](p3_design.json)

## QML prediction

Deterministic tests covered causal windows, a positive-definite covariance forecast, identity correction at initialization, quasi-likelihood arithmetic, and stopped-gradient even EMA targets. The planned comparison shares the causal TCN, head, mean model, standardization and data. Its 1,600 updates per arm fix step counts. A synchronized workload profile would be needed to qualify measured compute. Empirical DEV QML results are `NOT_RUN_P1_GATE`.

## Nuisance robustness

P3 volatility-only nuisance outcomes are `NOT_RUN_P1_GATE`. The non-neural P1 nuisance rows are available at the same first-hit exposure and are read separately from null risk. [P1 event and risk curves](p1_curves.csv)

## Location detection

P3 matched null-risk and paired location-detection outcomes are `NOT_RUN_P1_GATE`. This campaign yields a P1 diagnostic and a P2 mask experiment, with no neural comparison from which to attribute a JEPA increment. [P2 result](P2_MASK_REPAIR.md)
