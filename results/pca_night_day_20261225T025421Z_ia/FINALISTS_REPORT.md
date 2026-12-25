# Q0 K97 fresh operating matrix

The DEV screen advanced the NORM-balanced raw joint bank and fixed-G0 physical RMS. The full mixture stayed out of evaluation after a +0.13-day mean DEV loss difference in its claimed Gaussian residual cells. On the fresh K97 cohort at nominal 5%, the balanced bank detected all 512 market paths in each Gaussian stratum. RMS recovered GARCH-t7 residual detections with more HOLD false alarms.

## Frozen selection and fresh evaluation

The candidates were screened at nominal 5% on their two declared cells. A negative mean candidate-minus-reference difference in capped loss and attainable thresholds were required. The DEV differences were −76.88 days for the balanced joint on Gaussian market and −3.53 days for RMS on GARCH-t7 residual. The selection was written before evaluation FIT, NORM, CAL, HOLD and ALT. Evaluation used new role keys, a new frame and separate clean FIT per background. The retained arms and raw LR-JS reference ran on all six nominated target and stratum cells.

Evaluation used 128 NORM and 512 CAL bases per applicable background and stratum, 1,024 HOLD bases per stratum and 256 sign-paired ALT bases, giving 512 paths per target cell. Each original CAL operating point at nominal 1%, 2.5% and 5% used one strict epoch threshold per background and arm, covering both null strata. The shift had raw-fixed Gaussian J = 0.22314. Under QUARTER_X2 the realized Gaussian J was 0.9423 for market and 0.1884 for sparse residual. The GARCH-t7 J column is a Gaussian covariance reference.

## Nominal 5% points on the fresh evaluation

All arrows run from raw LR-JS to the finalist. Positive loss means a worse result. The loss is capped at 125 days.

| Candidate and claimed target | Null stratum | HOLD alarms /1024 | Useful alerts /512 | Paired capped loss change, days [95% interval] |
| --- | --- | --- | --- | --- |
| Balanced joint, Gaussian market | CLEAN | 0 → 5 | 0 → 512 | −72.87 [−73.50, −72.23] |
| Balanced joint, Gaussian market | QUARTER_X2 | 61 → 63 | 18 → 512 | −71.65 [−73.02, −70.28] |
| Physical RMS, GARCH-t7 sparse residual | CLEAN | 1 → 41 | 0 → 69 | −5.20 [−6.89, −3.50] |
| Physical RMS, GARCH-t7 sparse residual | QUARTER_X2 | 30 → 51 | 11 → 63 | −5.48 [−7.58, −3.38] |

At nominal 1%, the balanced joint had 510 and 509 useful market alerts in CLEAN and QUARTER_X2 with 0 and 16 HOLD alarms. Raw LR-JS had 0 and 3 useful alerts with 0 and 13 HOLD alarms respectively. At the same nominal level, RMS increased GARCH-t7 residual useful alerts from 0 to 14 in each stratum. HOLD counts rose from 0 to 13 in CLEAN and from 7 to 15 under QUARTER_X2. The 2.5% points and all unclaimed cells are preserved in the bundle.

On Gaussian sparse residual at nominal 5%, the balanced joint had 0/512 and 11/512 useful alerts in CLEAN and QUARTER_X2 against 0/512 and 14/512 for raw LR-JS. RMS had 176/512 and 150/512 in those cells, with 28/1,024 and 55/1,024 HOLD alarms. This is an unclaimed cross-target result. The market comparison in Q0 uses full raw LR-JS as the reference. C1 and C2 also compared against an unweighted joint bank.

The pointwise ALT intervals use independent bases as the unit, with signs averaged within each base and design effect one at the base level. All estimates condition on one evaluation frame and FIT per background. The comparisons use common nominal levels and retain the actual risk in each stratum. At nominal 5% both Gaussian market arms exceeded 5% HOLD risk under QUARTER_X2, at 61/1,024 for the reference and 63/1,024 for the balanced bank. The Q0 full-mixture screen applies to its K97 strong-J nomination. The original D2 K20 weak-J result remains a separate experiment.

[Runner](../../experiments/ia_day_finalists.py) [Design](q0_finalists_k97/DESIGN.json) [DEV](q0_finalists_k97/DEV.csv) [Selection](q0_finalists_k97/SELECTION.csv) [Calibration](q0_finalists_k97/CALIBRATION.csv) [HOLD](q0_finalists_k97/HOLD.csv) [Paired HOLD](q0_finalists_k97/HOLD_PAIRED.csv) [ALT](q0_finalists_k97/OUTCOMES.csv) [Paired ALT](q0_finalists_k97/PAIRED.csv)
