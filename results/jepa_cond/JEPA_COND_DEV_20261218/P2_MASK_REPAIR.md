# P2 mask repair

`JEPA_COND_DEV_20261218` · `EXPLORATORY_NOT_CONFIRMATORY` · `FINAL_GO_ABSENT`

The bounded grid reports 48 fits, including 48 complete fits.
The common eight-dimensional target and all readouts were fit on TRAIN. The shared held-out masks and DEV trajectories were identical within each generator and panel.
Global DEV disposition is `NO_GLOBAL_REPAIR`. The table keeps seed 102 as a separate replication.

The audit matched all 48 generator/panel/model/seed/recipe identities, each with 800 updates, 40 held-out masks and eight gradient logs. It matched 48 local checkpoints. The fit task used 101.37 CPU seconds over 101.51 elapsed seconds.

| Recipe | Seed | Strata passing the full gate | Best relative common-target MSE gain | Largest relative sensitivity loss |
| --- | ---: | ---: | ---: | ---: |
| MASK10 | 101 | 0 / 4 | 1.018% | 77.937% |
| MASK10 | 102 | 0 / 4 | 1.304% | 87.359% |
| MASK10_FULLREG | 101 | 0 / 4 | 0.668% | 77.011% |
| MASK10_FULLREG | 102 | 0 / 4 | 0.398% | 84.609% |

Each stratum paired the two outer panels within one generator and architecture. The best common-target error gain across the complete grid was 1.304%, below the registered 2% requirement. Relative sensitivity loss uses the frozen deployed-latent covariance metric and the registered DIFFUSE and TAIL directions.

[Complete fit grid](p2_fits.csv) · [Held-out mask diagnostics](p2_masks.csv) · [Gradient and cardinality logs](p2_updates.json) · [DEV gate per stratum](p2_gate.csv)

## Output hashes

- `p2_fits.csv` `08ede8426354560ee24814d356be654a2bde49167323343e20445755f16280d7`
- `p2_masks.csv` `176d45129dd30cd6b72f87924cdeec7a4a6023677705e81f91812e0921c36a9b`
- `p2_updates.json` `3332a5f22e9220273375f0415ff9c76d38ed88eb4c75d90c9b8ce138ecd4e660`
- `p2_gate.csv` `2d7b952aafdf97d0bb7c94a112b34136c6f43e1b4edac20a18436a055981ce4b`
