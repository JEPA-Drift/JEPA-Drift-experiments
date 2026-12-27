# BRIDGE_V1 C02 READY

The Git commit containing this manifest pins the score source and its executable synthetic fixture. The source is self-contained with one NumPy import. Stage the two files below at the same commit, preserving their paths.

| File | SHA-256 |
|---|---|
| [Score source](../../jepadrift/monitors/bridge_scores.py) | `7d475e2c2cb98171ff97802d94ba1afb29e6bd14180ed9a5ad8879599f1224f1` |
| [Fixture and tests](../../tests/test_bridge_scores.py) | `e45b4110d14ae7b67791f5db4f7fe3080debd16025afd9cb34504717cebaad97` |

Call `lr_js_scores(codes, centre=centre, scale=scale, metric=metric)` on float64 codes shaped `(paths, ticks, dim)`. Supply explicit frozen coordinate vectors from independent DETECTOR_FIT and NORM and a metric of `identity`, `diagonal` or `full`. The two arrays returned are the float64 bank maximum and its Boolean validity mask, both `(paths, ticks)`. Day 65 is the first valid day. Each direction and covariance uses exclusively prior rows. The caller retains ordered base and sign IDs, keeps the L24 view identity in the cohort manifest, and calibrates each complete bank on independent CAL. The outputs are working scores under the encoded law.

Run `python -m pytest -q tests/test_bridge_scores.py` with NumPy and pytest installed. The fixture uses synthetic periodic sign rows and constant rows, with no producer assets. It checks the closed-form day-65 scores at d4 and d8, equality under identity covariance and the distinct metric readings under nonidentity covariance. The test file also covers direct reference parity on correlated rows, future-prefix invariance, paths in isolation and input validation.
