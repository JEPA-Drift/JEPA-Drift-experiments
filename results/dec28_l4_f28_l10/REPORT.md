# F28-L10 calibration in channel tail units

The [design](DESIGN.json) fixes the historical B11 scales, the empirical epoch-tail transform and the member-wise union calibration. The raw and known-zero odd comparisons share the same covariance channel within each frozen view. The center is privileged for the odd arm.

The [FIT table](FIT.csv) and [receipt](FIT.json) bind 12 scale rows and 12 channel-map rows. SCORE_FIT used 1,024 independent bases, alternating 512 CLEAN and 512 X2. The map uses the maximum over both signs in each base. Verification reconstructed all four map digests from their private arrays and checked the pinned B11 scale lineage. Historical mean scaling and the tail map retain their distinct fitting budgets. FIT file SHA-256 `7325abd9370d99a9964f4495bc8898a32b0fa90aaef4a0b4c08047db664b501f`.
