# Isolated R environment

The local executable is R 4.5.3. mamba 2.5.0 installed it in the new run prefix via conda-forge, with a run-local cache. Both target packages were installed from their pinned CRAN source archives in the run's R library. The conda-forge binary metadata lookups returned curl status 22, so the CRAN route was used. The C++ dependencies and compiler came from conda-forge. No changes were made to the project venv or the prior campaigns.

| Component | Version |
|---|---|
| hdbinseg | 1.0.3 |
| L2hdchange | 1.0 |
| Rcpp | 1.1.2 |
| RcppArmadillo | 15.6.2.1 |
| foreach | 1.5.2 |
| iterators | 1.0.14 |
| doParallel | 1.0.17 |

Commands and package routes: `N/RUN_INSTALL_R.sh`. Observed outcomes: `N/outputs/env/STATUS.tsv` and `ACTIONS.tsv`. The installation worker exited 0 in 32 seconds. On a six-series, 180-observation example with a break between R positions 90 and 91, hdbinseg returned 90 and L2hdchange returned 90, 31 and 121. These are installation checks. The full-geometry check measures the known change and the dependent null separately.
