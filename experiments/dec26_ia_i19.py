"""December 26 IA I19: detection before a mean-shift episode ends, for the deployable I02 arms on K20 GARCH-t7."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import sys
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i01 import (
    DIAGONAL, DIAGONAL_RULE, STRATA, calibration_rows, deliveries, frozen_cuts, hold_rows, labels, make_inputs,
    risk_table, score_arms)
from experiments.dec26_ia_i01 import SELECTED_ARMS as ARMS
from experiments.ia_day_attenuation import BY_OFFSET, UNMATCHED, declared_strata, interval_columns, outcomes
from experiments.ia_day_design import ALPHAS, K20, STRONG_J, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition_run import CUT
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, MEANING
from experiments.ia_day_variance_score import FORMULA, VARIANCE
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, ONSET, USEFUL_LAST, day_counts, path_maxima
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, SOURCE, SAME_CUTOFF = 2026122619, "SYNTHETIC_ONLY", "SAME_ARM_AND_CUTOFF"
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
LAST_SHIFT_DAY = MappingProxyType({duration: ONSET - 1 + duration for duration in (32, 64, 125)})
DURATIONS = tuple(LAST_SHIFT_DAY)
CONTRASTS = (
    *(("FULL_MINUS_DIAGONAL", (VARIANCE, days), (DIAGONAL, days)) for days in DURATIONS),
    *(("DURATION_MINUS_125", (arm, days), (arm, DURATIONS[-1])) for arm, days in product(ARMS, DURATIONS[:-1])))


def episode(raw, shift, duration):
    """Copy of persistent raw paths without their signed raw shift from day ONSET + duration onward."""
    rows, end = raw.copy(), LAST_SHIFT_DAY[duration]
    rows[:, end:] -= shift[:, end:]
    return rows


def score(operators, raw, role):
    """{arm: (paths, LENGTH) path} of the unchanged I02 arms from raw rows and frozen FIT operators only."""
    return score_arms(operators, raw, None, role, [], diagonal=True, oracle=False)[0]


def null_cohort(inputs, role, n, reduce):
    """{(background, stratum, arm): reduce((background, arm), path), bases last} of one shift-free role."""
    parts = {}
    for (background, stratum), operators, raw, _ in deliveries(inputs, role, n):
        for arm, path in score(operators, raw, role).items():
            parts.setdefault((background, stratum, arm), []).append(reduce((background, arm), path))
    return joined(parts)


def alt_cohort(inputs, n, cuts):
    """{(background, stratum, arm, duration): hit days (alphas, 2 signs, n)}; durations share one persistent draw."""
    parts = {}
    for (background, stratum), operators, raw, law in deliveries(inputs, "ALT", n):
        for duration in DURATIONS:
            for arm, path in score(operators, episode(raw, law.shift, duration), "ALT").items():
                days = first_hits(path, cuts[background, arm]).reshape(len(ALPHAS), 2, -1)
                parts.setdefault((background, stratum, arm, duration), []).append(days)
    return joined(parts)


def within_episode(days, duration):
    """Whether each first hit falls on day ONSET through the last shifted day."""
    return (days >= ONSET) & (days <= LAST_SHIFT_DAY[duration])


def window_columns(days):
    """Shift-free first-hit count, rate and Wilson bounds of HOLD days (n,) in each episode-length window."""
    columns = {}
    for duration in DURATIONS:
        events, n = int(within_episode(days, duration).sum()), len(days)
        lower, upper = wilson(events, n)
        values = dict(events=events, rate=events / n, wilson_lower=lower, wilson_upper=upper)
        columns.update({f"window_{duration}_{name}": value for name, value in values.items()})
    return columns


def risk_rows(cuts, hold):
    """The I01 HOLD rows of attained epoch risk with the episode-length windows of the same first hits."""
    return [dict(row, **window_columns(
        hold[row["background"], row["stratum"], row["arm"]][ALPHAS.index(row["nominal_alpha"])]))
        for row in hold_rows(cuts, hold)]


def outcome_rows(cuts, hits, risk):
    """One ALT row per stratum, arm, duration and alpha beside its HOLD risk; signs are averaged before intervals."""
    null, rows = risk_table(risk), []
    for (background, stratum, arm, duration), blocks in hits.items():
        last = LAST_SHIFT_DAY[duration]
        for record, days in zip(cuts[background, arm], blocks):
            held = null[background, stratum, arm, record["nominal_alpha"]]
            rows.append(dict(
                background=background, stratum=stratum, duration=duration, last_shift_day=last, **labels(arm),
                declared_j=STRONG_J, j_meaning=MEANING[background], **{name: record[name] for name in CUT},
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                max_stratum_hold_risk=held["max_stratum_risk"], hold_window_rate=held[f"window_{duration}_rate"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(endpoint(days)[0]),
                count_useful_by_offset=int(within_episode(days, duration).sum()),
                count_useful_after_offset=int(((days > last) & (days <= USEFUL_LAST)).sum()),
                **interval_columns({name.lower(): values for name, values in outcomes(days, duration).items()})))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base arm and duration differences; by-offset recall is compared only between arms at one deadline."""
    null, rows = risk_table(risk), []
    for stratum, (contrast, *cells), (m, alpha) in product(STRATA, CONTRASTS, enumerate(ALPHAS)):
        (arm, duration), (reference, other) = cells
        own, base = (outcomes(hits[(GARCH_T7, stratum, *cell)][m], cell[1]) for cell in cells)
        records = [cuts[GARCH_T7, name][m] for name, _ in cells]
        risks = [null[GARCH_T7, stratum, name, alpha]["risk"] for name, _ in cells]
        for outcome, values in own.items():
            if outcome == BY_OFFSET and duration != other:
                continue
            rows.append(dict(
                background=GARCH_T7, stratum=stratum, contrast=contrast, arm=arm, duration=duration,
                reference_arm=reference, reference_duration=other, nominal_alpha=alpha,
                attainable=all(record["attainable"] for record in records), cutoff=records[0]["cutoff"],
                reference_cutoff=records[1]["cutoff"], outcome=outcome, first_day=ONSET,
                last_day=LAST_SHIFT_DAY[duration] if outcome == BY_OFFSET else USEFUL_LAST, n_base=len(values),
                **mean_interval(values - base[outcome]), arm_hold_risk=risks[0], reference_hold_risk=risks[1],
                comparison=SAME_CUTOFF if arm == reference else UNMATCHED, status="EXPLORATORY"))
    return rows


def run_study(seed, save, n_cal, n_hold, n_alt):
    """Call save(name, role, rows) as tables complete: cutoffs before any HOLD draw and HOLD before any ALT draw."""
    inputs = make_inputs(seed, K20, (GARCH_T7,))
    cal = null_cohort(inputs, "CAL", n_cal, lambda key, path: path_maxima(path))
    cuts = frozen_cuts(cal)
    save("CALIBRATION", "CAL", calibration_rows(cuts, cal))
    hold = null_cohort(inputs, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]))
    risk = risk_rows(cuts, hold)
    save("HOLD", "HOLD", risk)
    hits = alt_cohort(inputs, n_alt, cuts)
    save("OUTCOMES", "ALT", outcome_rows(cuts, hits, risk))
    save("PAIRED", "ALT", paired_rows(cuts, hits, risk))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells = declared_strata()
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DEC26_I19_DETECTION_BEFORE_OFFSET", status="EXPLORATORY", width=K20, sizes=dict(sizes),
        initial=cells["QUARTER_X2"].name, size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM",
        batch_paths=BATCH_PATHS, numpy=np.__version__,
        generator=dict(
            source=SOURCE, background=GARCH_T7, noise=CONVENTIONS[GARCH_T7], target="RAW_FIXED", declared_j=STRONG_J,
            j_meaning=MEANING[GARCH_T7], inputs="dec26_ia_i01.make_inputs AND deliveries, GARCH_T7 ONLY",
            path="ONE PERSISTENT RAW DELIVERY PER ROLE, STRATUM AND BASE BATCH"),
        data=dict(base["data"], noise={GARCH_T7: CONVENTIONS[GARCH_T7]}),
        formula=dict({name: rule for name, rule in FORMULA.items() if name != "oracle"}, diagonal=DIAGONAL_RULE),
        arms={arm: labels(arm) for arm in ARMS},
        access="THE SCORER READS RAW ROWS AND FROZEN FIT OPERATORS; THE SHIFT IS USED ONLY TO END AN EPISODE",
        durations=dict(
            days=DURATIONS, last_shift_day=dict(LAST_SHIFT_DAY),
            offset="RAW SIGNED SHIFT REMOVED FROM DAY 126 + DURATION ON; NOISE, SCALE NUISANCE AND PREFIX KEPT"),
        clock=dict(
            base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False, offset_reset=False,
            early_stopping=False),
        risk_windows=dict(
            epoch=(SCORE_START, LENGTH), historical_useful=(ONSET, USEFUL_LAST),
            episode={duration: (ONSET, last) for duration, last in LAST_SHIFT_DAY.items()},
            reading="FIRST HITS OF THE ONE SHIFT-FREE HOLD COHORT; NO EXTRA DRAW PER DURATION"),
        endpoints=dict(
            capped_loss="DAY - 125 ON DAYS 126..250, ELSE 125; THE SAME FOR EVERY DURATION",
            by_offset=f"{BY_OFFSET}: FIRST HIT ON DAYS 126..125 + DURATION; A PREALARM IS A MISS",
            after_offset="FIRST HIT FROM DAY 126 + DURATION THROUGH DAY 250; EMPTY FOR DURATION 125"),
        calibration=dict(
            base["calibration"], strata=STRATA,
            scope="ONE CUTOFF PER ARM AND ALPHA: THE LARGER OF ITS CLEAN AND QUARTER_X2 CAL CUTOFFS, ANY DURATION",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        role_roots={role: str(root_seed(seed, K20, role, "NOISE")) for role in ("FRAME", "FIT", "CAL", "HOLD", "ALT")},
        contrasts=[dict(contrast=name, cell=own, reference=other) for name, own, other in CONTRASTS],
        pairing=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS; ARMS, STRATA AND DURATIONS SHARE BASES WITHIN A ROLE",
            duration="32 AND 64 VERSUS 125 ON THE COMMON DAYS 126..250; BY-OFFSET RECALL IS NEVER COMPARED",
            arm="COMMON NOMINAL ALPHA BESIDE BOTH ATTAINED HOLD RISKS, NOT MATCHED RISK"),
        uncertainty=dict(
            hold="WILSON 95, POINTWISE", alt="NORMAL 95 OVER BASES", paired="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading="A WORKING SCORE WITH EMPIRICAL CUTOFFS; J IS A GAUSSIAN REFERENCE UNDER GARCH-T7")


def main(argv=None):
    """Command-line entry point: write the plan, then the four aggregate tables, to a new or empty directory."""
    parser = argparse.ArgumentParser(description="IA I19 detection before the end of a mean-shift episode.")
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes, root = {name: getattr(args, name) for name in SIZES}, args.out_root
    if args.seed < 0 or min(sizes.values()) < 2:
        parser.error("need seed >= 0 and at least two bases per role")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error("--out-root must be a new or empty directory")
    root.mkdir(parents=True, exist_ok=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (root / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, role, rows):
        save_fair_csv(pd.DataFrame([dict(source=SOURCE, role=role, **row) for row in rows]), root / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
