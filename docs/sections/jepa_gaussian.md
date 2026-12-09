# Gaussian ID4 JEPA technical qualification

Base `754a14c37831f7ef380fe45fd7506236e5fb60ab`. J02 is scoped to Gaussian synthetic inputs. Pilot decision `PROPOSED_NOT_GRANTED`. The primary comparison is `JEPA_ODD8_FULL` versus `PCA_COMMON8_FULL` at equal dimension. INFO/FULL contrasts cover JEPA, common PCA and historical PCA. The remaining FULL cell uses a fixed random residual projection. All seven cells share each observation path and use independently calibrated cell thresholds on the common CAL cohort.

The backbone uses the four indexed identity features and the same visible-only factor on context and EMA target. RMS and loading use REP_TRAIN. Validation pretext loss alone selects the checkpoint. READOUT_FIT alone fixes the per-coordinate readout center and scale. The detector sees frozen day-level scores and the INFO mask uses the strict past of up to 128 days. The Gaussian score is a working score for learned latents. Calibration is empirical, with GE at the next representable float above the rank statistic. A hit at day 250 is observed and contributes 250 to RMST. A censored observation also contributes 250, with censoring recorded separately.

The readout gate requires finite columns, sample SD above `1e-8`, SD relative to the largest column of at least `1e-4`, and full rank at the singular-value cutoff `1e-6 * sigma_max`. Odd-head RankMe below `4` is descriptive. Parity tolerance is `1e-6` absolute. Batch invariance uses `atol=1e-6`, `rtol=1e-5`. Constant, ID4-only, observation ridge and independent-residual controls are calculated before detection. The control arm uses its own weights and seed keys. Gaussian observation shifts carry 0.25 nat per observation in the population geometry.

## Measured CPU profile

Detached profile `qualification.93Vq6tCH` exited 0 with 49 passing profile and budget tests, canonical FD9 and recorded drainage. Its receipt SHA-256 is `857e6adb8b9b676557cc1cadd5885d81e137347aee2b69fba6bb794ad550b004`. The canonical report is `logs/jepa_gaussian/resource_profile.json`, SHA-256 `0c9340d692223dafbb09d86ac87885278d4527975bf6022771a78ee53f6efaae`. It binds 46 local source and dependency files. Environment is Python 3.12.9, NumPy 2.4.4, SciPy 1.17.1 and conda-forge Torch 2.14.1 CPU. The systemd unit used one logical CPU via scheduler affinity and a memory cgroup. The profile namespace is independent of every pilot role.

| Observed synthetic workload | CPU seconds | Wall seconds |
|---|---:|---:|
| One N239 epoch of 16 steps plus validation and controls | 44.463977 | 44.653641 |
| Validation component, 500 days | 6.218985 | 6.245321 |
| Two views at batch 64, 1,000 readout days | 14.066190 | 14.124416 |
| Two views at batch 64, three N239 paths of 250 days | 10.742647 | 10.788680 |
| Two views at batch 64, one independent N239 path of 250 days | 3.577287 | 3.592930 |
| One independent path including generation, both views, readouts and seven scans | 3.631095 | 3.647248 |

The production-sized batch fixture counted 64 context calls over 2,000 days, or 4,000 day-views. Microbenchmarks on 1,000 days counted 2,000 calls at batch 1 and eight at batch 256. Maximum absolute differences against batch 64 were 0 and `3.5762786865234375e-7`. Observed process RSS and cgroup peaks were 1,882,570,752 and 1,716,785,152 bytes. The serialized temporary checkpoint occupied 1,299,241 bytes. The scratch directory reached 2,674,688 bytes before deletion.

## Proposed pilot envelope

1,078 trajectories × 250 days = 269,500 path-days. READOUT_FIT adds 1,000 days for 270,500 encoded days, 541,000 day-views and 8,656 context calls at batch 64. DEV_NULL/DEV_ALT/CAL/HOLD_NULL/ALT contribute 200/80/199/399/200 trajectories respectively. The envelope projects at most 200 epochs on each of the primary and control fit, one fit ID and one seed per arm. The control cost is projected from the measured equal architecture and workload. The RSS projection adds four times the projected phase JSON bytes to the largest measured memory peak. Every resource cap is the ceiling of 1.5 times its projection.

| Resource | Projection | Proposed cap |
|---|---:|---:|
| CPU seconds | 17,470.268515 | 26,206 |
| Wall seconds | 17,544.755743 | 26,318 |
| RAM bytes | 1,886,323,936 | 2,829,485,904 |
| Disk bytes | 8,705,079.168 | 13,057,619 |

| Binding | SHA-256 |
|---|---|
| Design ID | `9638ae41181533d9232788a3e6239096b1a42ca8ab98c6ea97a8e3ab7254b8ba` |
| Plan | `61b34d9c44fd28e3a5928b2458689ef4b3b19c6fca3702b37a8726bc4e3bc9d2` |
| Specification | `74fe8adceca6574b599297fc1f65e0fee544f3a84644b091317f6e1b4517ee78` |
| Configuration | `98eb4d8e15a043187a0fcaa6ae6ecc599524349f7f31f2b9419d1836b6ba452a` |
| Code and imports | `ce17a8adad411cb67d0be4529be88cdd72bcf9baf7487fa31a32c6caa29434fb` |
| Environment | `8264c9ee760430070ac6885b64ad92d4b85d3c0afe51837cdd29e373427cb3d1` |

The final independent review and consolidated synthetic check determine the technical receipt. Full historical `make check`, real panels, D4 and unavailable legacy T7 inputs fall outside this qualification.
