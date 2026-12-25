# Decisions and mission status

| Mission | Status | Reading | Follow-through |
| --- | --- | --- | --- |
| N1, 8,192 TRAIN | Complete | READOUT_LIMITED and OPTIMIZATION_SENSITIVE | Retain predictor latent ridge and matched nonlinear-probe controls. Keep the historical encoder ridge as comparator. |
| N1, 32,768 TRAIN | Complete | READOUT_LIMITED and OPTIMIZATION_SENSITIVE | The readout recovery persists at the larger TRAIN prefix. Both direct and matched references retain lower mean loss. |
| N2 | Complete | PREDICTIVE_OBJECTIVE_LIMITED | Close the single-task search. Direct MSE and QML lead the tested neural objectives. Turning off context regularization substantially improves the fixed product forecaster. |
| N3 | Complete | STRUCTURED_BASELINE_CLOSES_GAP | The full-context four-factor product approaches the oracle at 32,768 pairs. At 8,192 pairs the full-context result varies by world and the tensor-plane error is material. |
| T1 | Analytical lot implementing | Unresolved | Separate shared pretraining gains from gains specific to JEPA with equally informed analytical and direct controls. |
| G3 | Optional | Unresolved | Admit only after the priority missions and within their available compute budget. |
