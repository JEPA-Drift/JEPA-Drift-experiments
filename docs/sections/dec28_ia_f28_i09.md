# Useful-window Gaussian information (F28-I09)

C16 matches the observed step's raw path KL through day 375. B12 matches it through day 250, the last useful detection day. Both targets start on day 126 and persist through day 375. Days 126 through 250 contain 125 changed observations. Full follow-up contains 250.

| Study | Target | KL through day 126 | KL through day 250 | KL through day 375 |
|---|---|---:|---:|---:|
| C16 | Observed step | 0.166667 | 5.333333 | 10.541667 |
| C16 | Innovation step, equal amplitude | 0.166667 | 20.833333 | 41.666667 |
| C16 | Innovation step, equal day-375 KL | 0.042167 | 5.270833 | 10.541667 |
| B12 | Observed step | 0.348662 | 7.266112 | 14.239348 |
| B12 | Historical innovation shift | 0.223144 | 27.892944 | 55.785888 |
| B12 | Innovation shift, equal day-250 KL | 0.058129 | 7.266112 | 14.532224 |

Values are cumulative raw Gaussian KL in nats. The null and alternative share the same covariance and the same law before onset. For an AR(1) mean path with displacement `m_t`, the conditional KL increment is one half the squared innovation-covariance norm of `m_t - phi * m_(t-1)`. The observed step delivers the full displacement at onset and `(1 - phi)` times that displacement on later days. The innovation step delivers a constant displacement in innovation coordinates. C16 uses `phi = 0.5` and B12 uses `phi = 0.6`. In the CSV, the C16 shift parameter is the step amplitude and the B12 parameter is a dimensionless scale on its corresponding shift.

## What the published detectors saw

| Study and detector | Useful hits, observed / original innovation / KL-matched innovation | Capped loss in days, same order | HOLD alarms |
|---|---:|---:|---:|
| C16 raw-coordinate score | 7 / 51 / 8 of 256 | 122.49 / 111.42 / 122.43 | 45 of 1,024 |
| C16 fitted-residual score | 5 / 42 / 5 of 256 | 123.04 / 113.59 / 123.04 | 42 of 1,024 |
| B12 unfiltered JEPA8 score | 24 / 126 / 28 of 128 | 118.93 / 61.63 / 118.48 | 48 of 1,024 |

C16 pools 128 independent bases and both reflected signs. Each pooled ALT cell has two prealarms. The raw and fitted-residual HOLD cohorts have four and three prealarms, respectively. Their first valid score depends on the window, with the first 16- and 32-wide scores on day 65 and the first 64-wide score on day 128. C16 also reports a known-onset, known-sign Gaussian LR and a separate fixed start-and-sign mixture. These use the generating law, axis and amplitude and are privileged diagnostics. The table uses the score arms with frozen calibration.

B12 uses 128 independent ALT paths per target and detector and 1,024 HOLD paths per detector. ALT prealarms range from zero to one across the nine fixed detector arms, with zero in the three unfiltered JEPA8 cells shown here. Each arm uses the same CAL cutoff and attained HOLD risk across targets. Across the nine arms, the paired capped-loss difference between the historical innovation target and the observed target ranges from −65.93 to −10.12 days. When the targets match through day 250, that difference ranges from −0.77 to −0.01 day, with eight pointwise intervals containing zero. For unfiltered JEPA8 the paired difference is −0.45 day, with a pointwise interval from −0.89 to −0.02. These are pilot estimates. Raw generator KL is distinct from the KL available to a fitted representation or score.

A first alarm by day 250 is measurable using the path prefix through day 250. Changing only its continuation alters terminal KL while leaving that event's law unchanged. Even when the cumulative KL matches at day 250, an onset impulse and a constant innovation increment can allocate information differently to earlier prefixes. The two published pilots cover both matching conventions and show that the large original innovation advantage largely disappears when the information budgets are aligned. The reconciliation uses the committed tables and Gaussian generators.

## Provenance

- C16 at `3487b20a80ebaf55ca942f29a6c1975d1da1f57f`. [Generator](../../experiments/dec27_ia_c16.py) [Pilot tables](../../results/dec27_ia/c16_gaussian_oracle_pilot/)
- B12 at `6866f9280289ba08ac99cc6cb862445f9871603e` on `explore/codex-return-l4-20261226T023841Z`. The inputs are `experiments/dec27_l4_b12.py`, `experiments/dec26_l4_innov.py` and `results/dec27_l4_b12/{SEAL.json,HOLD.csv,ALT.csv,REPORT.md}`. The ALT table was published at `67faadabb87d309cdfc1ad711b0354b701e8d741`.
- The [endpoint audit CSV](../../results/dec28_ia/f28_i09_useful_window/INFORMATION.csv) records the source table digests, clocks, parameters and KL through both endpoints.
