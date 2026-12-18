2026-12-18T23:20:12Z

# JEPA-Cond L4 wrap-up

## 1. Context

This publication covers the JEPA-Cond development campaign and FAST V2 on `explore/jepa-cond-20261218-l4`, based on `09bbcfb0ad24bb2c8adb54767673c3206d63d1da`. The two campaigns use synthetic data. The separate FAST V2 authorization opened exploratory P3 training on fresh cohorts without the original P1 gate. The scientific labels remain `EXPLORATORY_NOT_CONFIRMATORY` and `FINAL_GO_ABSENT`.

## 2. Validated results

The original campaign completed P0, found no cell admissible under P1, and closed P2 with `NO_GLOBAL_REPAIR`. Its P3 was implemented and left untrained under that design. FAST V2 evaluated F2 and F1 on two fresh panels each, with seeds 101 and 102. On F2 TAIL at J = 0.125, three of four time-matched JEPA-minus-TEMP capped-loss intervals fell below zero. The point differences ranged from −1.29 to +0.09 days. STATIC had lower HOLD QML than either temporal arm. The published FAST V2 tables contain 290 metric rows and 836 paired contrasts, all with comparable DEV risk.

The 34 JEPA-Cond tests and targeted static lint passed before staging. FAST V2 used 0.603 L4-hours and 0.608 CPU core-hours. The FAST V2 artifact digests are recorded below.

| File | SHA-256 |
| --- | --- |
| `REPORT.md` | `b773ca9e4cc9ffdfc6bfbb572091c91dcd20badf9f51ba07c64f4ec515669efb` |
| `METRICS.csv` | `11bb2928fa98a18d6bcf7d511f010c68f879f32dc728050dfb8f6b9f23e89032` |
| `PAIRED.csv` | `c3c27d200cd7262cfcabb0e35304e1334bd4f6881d20b6a66ccfd0474d81ad56` |
| `COURVES.png` | `b6c7757ad736e0491e718ea49194c50a6bbf0f7bec7eaf4db7b33720c56cc65e` |

## 3. Errors and dead ends

The original handover records the development replay and contractor failures. In FAST V2, the report implementation launcher rejected the first Claude Code response format. The follow-up completed and its report code was integrated.

## 4. Current state

The fitted schedules, baselines, diagnostics, and report generator are in `experiments/jepa_cond/`. The retained results are in the [original handover](../../docs/audits/jepa_cond/DEVELOPMENT_HANDOVER.md) and the [FAST V2 report](../../results/jepa_cond/JEPA_COND_FAST_V2/REPORT.md). The runtime used Python 3.12.9, PyTorch 2.6.0+cu124, NumPy 2.4.4 and pandas 3.1.2. The 24 FAST V2 checkpoints, first-hit arrays from the original campaign and task logs stay local. The publication scope is the exploratory branch.

## 5. Vigilance points

The paired intervals are conditional on fitted objects, calibration and the donor bank. The seeds share evaluation paths within a panel. Time-matching leaves the arms with different numbers of QML updates. The F2 oracle uses privileged bootstrap state. The bottom-eight basis is a TAIL-informed diagnostic fitted on TRAIN.

## 6. Recommendations

Keep STATIC as the common covariance reference. Treat the observed F2 contrasts as exploratory comparisons of the fitted schedules.
