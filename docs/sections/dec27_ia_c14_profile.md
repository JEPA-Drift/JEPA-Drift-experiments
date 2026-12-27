# C14 calibration-scope workload profile

The K20 profile uses fresh Gaussian and GARCH-t7 cohorts with CLEAN and QUARTER_X2 strata and the three frozen C02 LR-JS scores. A single independent clean Gaussian FIT supplies the centre and scale to both families. The comparison uses the same score paths under a known-family cutoff and a broad composite cutoff. The level grid is 1%, 2.5% and 5%. In the final design, each CAL cell contributes its strict cutoff and all tied binding cells are recorded.

The DEV process took 21.86 seconds and peaked at 221,280 KiB. It drew only DEV_NULL and DEV_ALT. The accepted source, locked design and all 12 role-by-family-by-stratum projections were verified.

| Projected role | Bases per family and stratum | Paths per cell | Seconds over four cells |
|---|---:|---:|---:|
| CAL | 512 | 512 | 45.49 |
| HOLD | 1,024 | 1,024 | 90.98 |
| ALT | 128 | 256 | 19.89 |

The total estimate is 156.57 seconds including setup. The pilot has an independent 300-second limit and binds the reviewed profile SHA-256, the same size plan and the same score source. The profile measures workload on DEV. [Driver](../../experiments/dec27_ia_c14_calibration_scope.py) [DEV design and projections](../../results/dec27_ia/c14_calibration_scope_profile/)
