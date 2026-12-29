# ML04 predictor and training-budget diagnostics

One synthetic cell (world 151, training draw 0, initialization 0) used 8,192 training bases and 8,192 independent DEV bases for each diagnostic stage. Intervals are pointwise 95% paired intervals conditional on the fitted states, with design effect 1 across DEV bases. The diagnostics measure prediction MSE.

- Against the frozen 40-epoch JEPA teacher, affine head minus original head MSE was −0.0211420 [−0.0214099, −0.0208741]. Both heads used the frozen representation.
- The 40- and 120-epoch checkpoints correspond to 1,280 and 3,840 updates. The short checkpoints for JEPA and reconstruction matched the source state hashes.
- Against the common standardized raw target, 120 minus 40 epochs changed MSE by +0.0008272 [0.0001510, 0.0015035] for JEPA and +0.0005318 [0.0001154, 0.0009483] for reconstruction. The difference between these changes was +0.0002954 [−0.0004920, 0.0010828].
- Against the separate common untrained latent target, the same changes were +0.00001483 [−0.00000225, 0.00003192] for JEPA and +0.00000266 [−0.00000811, 0.00001343] for reconstruction. The raw and latent references use separate MSE scales. Each own-teacher contrast is also conditional on its target.

The paired contrasts are in `contrasts.csv`. `arms.csv` contains the target-specific arm readings, `work.csv` the fit counts and timing, and `trajectory.csv` the optimization readings. `READINGS.json` records the source revision, producer and sample counts. The interval scope is one world, draw and initialization. Calibration, holdout risk, detection and generalization across fitted states were outside this diagnostic.
