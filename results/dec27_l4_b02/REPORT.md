# B02 fixed NORM geometry

The four B01 views retain all eight active dimensions with the historical diagonal reference and the full reference. Both operators use only the 32 independent NORM bases, their two signs and 375 ticks per path. The full ablation uses the inverse symmetric square root of the standardized correlation shrunk 5% toward identity, with eigenvalue floor 1e-8. All floors were inactive.

| Frozen view | NORM correlation condition | Shrunk correlation condition |
|---|---:|---:|
| JEPA | 1.128426 | 1.121570 |
| Reconstruction | 1.121991 | 1.115604 |
| Shuffled JEPA | 1.153333 | 1.145043 |
| PCA8 | 1.158880 | 1.150322 |

All eight transforms remained finite. The largest full-operator identity residual was 2.78 × 10⁻¹⁵. Changing the DEV suffix or scoring only its prefix yielded exactly the same transformed prefix for all transforms. The independent audit matched the per-view array hashes and independently computed the correlation and shrunk spectra. The source remains the verified L24 linear world 101/init 0. This experiment qualifies geometry and lineage. Detection under the two operators requires separate score calibration and held-out comparisons.

The [aggregate](W101_GEOMETRY.csv) has eight complete rows and SHA-256 `ff66a3b837e987fb69ab2cfce878aef213a9df04d5a85e24d1bb7ae92090dec0`. The [producer](../../experiments/dec27_l4_b02.py) and [tests](../../tests/test_dec27_l4_b02.py) were delivered by verified Opus 5.6. The 66 focused B01 and B02 tests passed. The actual-cache verification took 2.63 seconds.
