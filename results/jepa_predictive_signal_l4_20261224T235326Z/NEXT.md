# Decisions and mission status

| Mission | Status | Reading | Follow-through |
| --- | --- | --- | --- |
| N1, 8,192 TRAIN | Complete | READOUT_LIMITED and OPTIMIZATION_SENSITIVE | Retain predictor latent ridge and matched nonlinear-probe controls. Keep the historical encoder ridge as comparator. |
| N1, 32,768 TRAIN | Complete | READOUT_LIMITED and OPTIMIZATION_SENSITIVE | The readout recovery persists at the larger TRAIN prefix. Both direct and matched references retain lower mean loss. |
| N2 | Complete | PREDICTIVE_OBJECTIVE_LIMITED | Close the single-task search. Direct MSE and QML lead the tested neural objectives. Turning off context regularization substantially improves the fixed product forecaster. |
| N3 | Complete | STRUCTURED_BASELINE_CLOSES_GAP | The full-context four-factor product approaches the oracle at 32,768 pairs. At 8,192 pairs the full-context result varies by world and the tensor-plane error is material. |
| T1 analytical | Complete, two fresh worlds | TRANSFER_GAIN_ONLY | The pooled plane with a quadratic target probe improves QML and monitoring at 512 and 2,048 pairs. |
| T1 neural | Complete, two fresh worlds | NO_GAIN_OBSERVED | The frozen neural arms stay near the target baseline with both probe classes. Keep the gain attributed to the pooled structural comparator. |
| G3 | Complete | RMS-before improvement in one factor world | RMS before projection has lower observed nuisance risk and lower diffuse loss than RMS after projection at both tested onsets. |
