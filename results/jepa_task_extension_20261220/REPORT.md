# REPORT — JEPA task extension, campaign 20261220

Exploratory only. Contrasts are descriptive; no equivalence of risk, ARL or anytime-validity is claimed,
and no KL gain is asserted, which the data-processing inequality forbids.

## What this campaign established

1. **Support blindness is real and quantified.** With the historical C8 bank at width 20 (9 of 171
   residual pairs, 5.26 % coverage), a sparse break on a covered pair is detected at 0.612 while the same
   break on an uncovered pair is detected at 0.034, at the null level of 0.031. The all-pairs bank
   removes the dependence (0.245 covered, 0.190 uncovered). C8 therefore supports a statement about its
   own support, never about unknown correlations.
2. **Diffuse breaks need the quadratic channel and equal-information framing.** At width 20 the L2
   channel reaches 1.000 on a dense break that spreads rho .3 over every pair, but only 0.115 when the
   same Gaussian information as one sparse pair is spread over 171 pairs (`rho_k` = 0.0515). The first
   number is not comparable to a single sparse pair at rho .3; the second is, and it is far harder.
3. **Robust scatter preconditioning buys nothing here.** Radially winsorised second moments land within
   0.04 of the classical estimate in every cell, at identical cost (10.55 against 11.04 ms per
   trajectory). The angular estimate halves diffuse recall (0.245 against 0.542) and matches the
   classical one only on a direction-dominated break, because it discards magnitude.
4. **The published C9 contrast measured two objectives.** Scored under one common LOCATION statistic and
   one common calibration rule, the fixed raw bank matches the half-dense arm exactly (0.578 against
   0.578 at alpha .05) and the standalone adaptive direction is the worst of five (0.448). The
   44.8 %-against-2.1 % headline compared a LOCATION arm with an ANY_CHANGE control whose composite
   cutoff sits at 17.33 in log scale.

## Corrections applied to the prior reading

| claim | published | measured | source |
| --- | --- | --- | --- |
| C7 calibration size | 512/512/192, namespace 530, 343 days | confirmed | `c0_prior_audit_c7.csv` |
| C8 calibration size | 400/600/128, 24 pairs | confirmed | `c0_prior_audit_c8.csv` |
| C7 direction cost | 0.848 / 6.595 / 11.231 / 80.025 ms per path | confirmed | `c0_prior_audit_c7.csv` |
| C9 endpoints | LOCATION `TRANSFER_FULL_SHRINKAGE` vs ANY_CHANGE `FLAT_Q95_JOINT_ORIGINAL` | confirmed, but incomparable | `c12_prior_location.csv` |
| dense break comparability | dense recall 1.000 | 0.115 at equal information | `c10c_*_w20.csv` |

## Method notes that bind future reading

- Composite calibration is only as sharp as the CAL sample: 256 paths give a 2.8 % rank granularity and
  the observed HOLD risk reached 7.4–8.2 % against a nominal 5 %.
- Every pilot keeps its own result directory, its own namespace (540, 610, 6150, 6201) and its own
  declared mixing; seeds go through `SeedSequence` only.
- Timing is reported per trajectory and in total, never per day.

## Stopped or deferred

- The C11 line stopped on its own criterion: no gain, so no p97 transfer and no mean-robustification
  mission.
- C13 is deferred: no qualified torch environment exists on this host and nothing was installed into the
  shared venv.
- Nothing from this campaign touches `main`; publication is the exploratory branch only.
