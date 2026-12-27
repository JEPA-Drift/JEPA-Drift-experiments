# C07 finite-prior direction bank pilot

The K20 Gaussian pilot uses 128 independent ALT bases per direction case, each with a paired positive and negative injection. The 16- and 64-entry banks share their first 16 directions. Held-out directions use entries 65–256 and lie outside the 64-entry bank. Every injection has the same exact raw daily information, 0.22314 nats, and begins on day 126. The fixed-start arm receives that day. The online mixture begins one component at each of ten prespecified ticks and retains unit capital for each unopened component. Known-null whitening uses the generating centre and covariance. FIT whitening estimates both on 512 independent clean rows using Ledoit–Wolf shrinkage.

The DEV gate separately projected CAL, HOLD and ALT from DEV roles. Each of the 16 arm-by-level thresholds was calibrated on 512 independent null paths and evaluated on 1,024 HOLD paths with a strict crossing rule. The empirical CAL cutoffs give common nominal levels. The comparisons below retain the observed HOLD risks and carry no population risk-matching or anytime-valid guarantee.

| Held-out case, nominal 5% | First arm useful | Reference useful | Change in useful recall, percentage points (95% interval) | Change in capped loss, days | HOLD crossings, first vs reference |
|---|---:|---:|---:|---:|---:|
| D64 vs D16, online, known-null whitening | 164/256 | 101/256 | +24.61 [17.73, 31.48] | −12.05 | 52/1,024 vs 77/1,024 |
| Online vs fixed start, D64, known-null whitening | 164/256 | 186/256 | −8.59 [−14.15, −3.04] | +21.91 | 52/1,024 vs 61/1,024 |
| FIT vs known-null whitening, D64, fixed start | 161/256 | 186/256 | −9.77 [−14.87, −4.66] | +10.49 | 49/1,024 vs 61/1,024 |

The online rows have 2/256 ALT prealarms per arm in this comparison. The fixed-start rows have 0/256 by construction. The corresponding HOLD prealarm counts are 6, 12, 0 and 0 for D64 online, D16 online, D64 fixed with known whitening and D64 fixed with FIT whitening. In the D64 online whitening contrast, useful recall changed by −4.69 points with interval [−9.84, 0.46] and HOLD crossings of 49 versus 52. The intervals are pointwise over independent bases after averaging their two signs. Each signed outcome keeps its own denominator of 128 and each pooled outcome keeps 256. The in-16 positive direction is in both banks. Its negative antipode need not be, so pooled recall alone does not characterize coverage.

The result is scoped to the K20 geometry, this signal strength and the realized CAL panel. The K97 kernel was tested separately. The pilot recipe and each table column are traceable through the [runner](../../experiments/dec27_ia_c07_run.py) and the [aggregates](../../results/dec27_ia/c07_finite_prior_pilot/).
