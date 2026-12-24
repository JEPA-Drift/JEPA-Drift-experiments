# Predictable adaptive direction campaign wrapup

## Context

Exploratory location-drift campaign rooted at `3a568cef014506f3442946332246044df16fa27e` on `explore/pca-info-direction-20261224T212253Z-ia`. Claude Code 2.1.358 declared effective model `claude-opus-5-6` on all four source missions. The exposed tools were Read, Grep and Glob in read-only code snapshots. Claude authored the four patches and their tests. Codex integrated and ran them with the shared pinned Python 3.12.9 environment, single-threaded BLAS and bounded parallel CPU services.

## Validated Results

The M1A and M1B suites passed 63 tests covering same-day exclusion, clock and state continuity, signed pairing, isolated cohorts, exact drift energy and the aggregate export. Pyflakes and Git whitespace checks passed. The integrated patch SHA-256s are `c0ef0dd5fdd8c4cf6b66044d66493693d4df670b79fce3410ca8b1b9c5e36279` for M1A and `1027ce9203abc73e4db8ede243291b185e5ecd658fef6a4d71e6fab75da2505e` for M1B.

The K=20 job exited 0 after 130.31 wall seconds. At the stronger unknown sparse shift and nominal 0.05 the LR-JS bank gave 121/128 useful hits and 68.83 days capped loss, compared with INFO's 119/128 and 91.72 days. The respective CLEAN risks were 15/256 and 16/256. K=20 `HOLD.csv` SHA-256 is `e61908a6b850e670404272891dc5347249eeb42979084e23358aa05ff5316194`, `OUTCOMES.csv` is `b41a1fe181d6d709407a5e27517bc6ea6f40995ca1d796da8022fc20e2815e94`, and `DIAGNOSTICS.csv` is `3d90f7af9477fad8d8b55f019f5515557df04a8caa4df76e0ac62c53e1232962`. [Campaign report](../../results/pca_info_direction_20261224T212253Z_ia/REPORT.md).

The K=97 job exited 0 after 431.60 wall seconds. At the stronger unknown sparse shift and nominal 0.05, LR-JS yielded 102.63 days of capped loss and 12/256 CLEAN alarms, versus 117.86 days and 11/256 for FULL. At J=0.05 it recorded three useful hits on 128 signed paths, versus 96 for the privileged oracle. K=97 `HOLD.csv` SHA-256 is `f82313f55a9ccff6ddea5cc6569db8b06477411d7cc1161f83e14b69d2118117`, `OUTCOMES.csv` is `52417864d0fe327330fd8dd3b1ca0aca76d1f4b315e478a8677ddd435f1df550`, and `DIAGNOSTICS.csv` is `678a2b959697ce4a7fa74fef71aa9325b81bd5588656987fcad4a2144b9a66e3`. The fixed DEV criterion selected LR-JS at 108.873 days over 16 equally weighted cells. [Selection receipt](../../results/pca_info_direction_20261224T212253Z_ia/M2_SELECTION.json).

The factor transfer stress jobs exited 0 after 705.55 wall seconds for GARCH-t7 and 700.19 for block bootstrap. CLEAN-only LR-JS scale-step risk went from 244/256 to 11/256 under composite calibration in GARCH-t7 and from 185/256 to 9/256 in the bootstrap. The weak residual scale-cell recall under the composite cutoff was 4/128 and 0/128. GARCH `RISK.csv` and `POWER.csv` SHA-256s are `34ddcbbae160537aef6f8c20849d40e4c695c14d3aeafdac500b7ea53d764928` and `2b4783e521eaad839ae6b37b54babe562127ccafca515f3d4cac07bc1d3f5aab`. Bootstrap hashes for those files are `ef7836900685f969f649819c2aca2204990cc7f6b859ecc220f403aa66430842` and `e2d11a839790458b88901bb31a883b2a3ef0703b2b909a3dab59f3694fcfa8f6`. [Stress results](../../results/pca_info_direction_20261224T212253Z_ia/REPORT.md#m2-scale-stress-on-the-fitted-factor-spectrum).

The Gaussian factor job exited 0 after 963.08 wall seconds. Removing fitted PC1 retained 99.97% of residual-shift KL and 2.58% of market-shift KL. In the stronger residual cell with CLEAN calibration at nominal 0.05, full-frame LR-JS had 62/128 useful hits and 107.28 days of capped loss, versus 20/128 and 122.72 for FULL-MIX. Each had 10/256 CLEAN HOLD alarms. `RISK.csv` SHA-256 is `2d75e81a775980e4499a3f111559ec6653b7df8897775d881ae51d0f0c9e7a0b`, `POWER.csv` is `c843978078423a5d327fc4e6ddf161a25b24cc1dd77be0591032fa52e439f909`, and `GEOMETRY.csv` is `ecb001697559cb5f5566c1036a270b267a502eed8802fb517102a37b375e7e51`. [Gaussian transfer](../../results/pca_info_direction_20261224T212253Z_ia/REPORT.md#m2-factor-geometry-and-clean-transfer).

## Errors and Dead Ends

D2 and standard D3 loaders materialize the full panel, and the authenticated D3 read-only fixture mount was absent. The transfer design uses the synthetic factor-spectrum fallback. The access check used source and mount metadata.

The figure diff declared 268 lines for a 274-line source hunk. The first application truncated the hunk and raised an indentation error at test collection. The complete Claude-authored patch was reapplied with `git apply --recount`. The four focused suites then passed 75 tests, Pyflakes and the whitespace check. Five figures rendered to PNG and PDF and were inspected visually. The Gaussian transfer power table records the clean composite cells at the 125-day cap. The operational state records zero mission timeouts and zero rate-limit responses.

## Current State

Both exact Gaussian widths, all three synthetic transfer backgrounds, the decision table and the figures are complete. Codex froze the transfer family from DEV tables before reviewing the second width's HOLD and ALT. The native queue probe started a fresh owner turn and received a durable ACK. The independent hard stop and the cutoff were configured for 2026-12-25 05:14 and 04:59 UTC. The owner closes early after confirming the final remote HEAD and issuing the terminal ACK and STOP receipts in the local campaign state.

## Vigilance Points

The Gaussian conditional likelihood identity assumes known geometry and iid observations. Fitted geometry and stress use working increments and empirical finite-epoch calibration. Equal nominal alpha can yield materially different attained risks. Trials pair signs within base. Direction diagnostics remain offline.

## Recommendations

Monitor PC1 separately when market location matters. Report risk under the intended variance regime before interpreting first-hit gain. Preserve the observed limits for weak shifts and native exposure in any article comparison.
