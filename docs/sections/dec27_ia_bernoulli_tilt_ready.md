# C03 | Bernoulli tilt scores for delayed labels

The Git commit containing this manifest pins the score source and its executable synthetic fixture. The module uses NumPy and the Python standard library.

| File | SHA-256 |
|---|---|
| [Score source](../../jepadrift/monitors/bernoulli_tilt.py) | `bce2489721b8d53fb77c7233b86666c35b0e1ea1894edf4fe67276b273bd264a` |
| [Fixture and tests](../../tests/test_bernoulli_tilt.py) | `a8c2945f9a8c1e3fc1f951beb0503ee46e150b91d2a7ba7c441fb861b94290ba` |

Supply binary labels, null probabilities and signed directions shaped `(paths, events)`, a predeclared eta bank, and the common one-based event and arrival ticks. The score uses each label at arrival. Fixed-start and finite start-mixture tracks average capital, including the capital of unopened starts. The Page track takes the maximum over eta and uses an external joint empirical calibration. The calendar score arrays are shaped `(paths, ticks)`.

The factor has mean one conditional on prior reveals when p0 is the true Bernoulli probability in that filtration and h is predictable there. The access fields record the caller's provenance. A FIT estimate or a probability known before intermediate reveals requires a separate validity argument. Generator-derived p0 or h is labeled oracle access.

Run `python -m pytest -q tests/test_bernoulli_tilt.py -k known_shift` for the deterministic positive control with delayed labels. The full file also tests exact null means, extreme tilts, arrival-time invariance, finite-mixture accounting and input validation.
