# R29-L01 frozen tangent qualification

All 15 view-by-center controls qualified on synthetic W101, initialization I0. Each Jacobian has numerical rank 8. Effective rank varies across views. The frozen map includes input normalization, encoder, and token readout. The tangent uses the Jacobian of the frozen map at the corresponding input center. The true-center rows are privileged.

| View, operational FIT1024 | Jacobian effective rank | Relative RMS odd–tangent gap | Cosine of the responses to the DEV target shift |
|---|---:|---:|---:|
| JEPA8 | 3.557 | 1.1792 | 0.6787 |
| Reconstruction8 | 4.914 | 0.4231 | 0.9152 |
| Shuffled-target JEPA8 | 2.085 | 0.3443 | 0.9894 |
| PCA8 | 8.000 | 2.80e-16 | 1.0000 |
| Frozen-random8 | 7.833 | 0.1914 | 1.0000 |

The relative gap is the RMS difference divided by the RMS odd code, both in the odd arm's NORM units. The response compares mean code changes after a generator-specified shift of the same four DEV bases. CENTER_FIT reuses the frozen historical fit. The 32 fresh NORM bases and four fresh DEV bases have separate generator coordinates. CAL, HOLD and ALT remained closed. R29-L02 addresses detection at measured operating points.

The largest relative deployed primal gap was `8.292e-5`. The largest deployed finite-difference gap was `3.695e-4`. The largest PCA affine gap was `5.685e-16`. The audit verified the source and artifact hashes, role and access fields, per-cell numerical checks and the CSV/JSON cell identities. It also checked the rank and a fixed perturbation of the stored PCA FIT1024 tangent.

The GPU job finished in 30.34 seconds, with 1,121,792 KiB peak process RSS and 186,770,432 bytes peak allocated CUDA memory. For one 1,024-row JEPA8 batch, five repetitions gave median times of 25.03 ms for GPU odd inference including transfer and 0.169 ms for the CPU tangent. Odd inference made two frozen-view passes. The tangent used 512 multiply-adds per row after the Jacobian was fitted. The timings apply to these devices and this batch size.

Source commit `adb07660bdc5f86ec22000d0479dcded6d20983b`. The [lock](LOCK.json) has content SHA-256 `a111b193af21ac01fd2cc878348b5e8e61aa7f383e88eb461786a99ca3a4c04d` and file SHA-256 `5cb76f0cadf6580f1a142a56d790b0fd03084871bb17642e4932a2b67d40843a`. The [qualification manifest](TANGENT_READY.json) has SHA-256 `57e31929251dd4888aab3f188e0239e63e3cc8238ad73edcf9d7ecaeca420574`. The [diagnostic table](TANGENT_DIAGNOSTICS.csv) has SHA-256 `f169bb73d639190ce5330bb14ca61a8c498adf1f80038f5d77ee12469493859b`. The private tangent arrays are identified by their digest in the qualification manifest.
