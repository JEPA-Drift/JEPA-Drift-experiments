"""IA-day Q1: endpoint decomposition and a transient-shift sensitivity of the frozen Q0 finalists.

Arms: the two Q0 finalists and the raw LR-JS reference on fresh FRAME, FIT, NORM, CAL, HOLD and ALT draws.
Shift: on days 126..125 + duration, paired across durations on the same latents, supports and signs. The scale
nuisance stays on after the offset, and no monitor state is reset at the onset or at the offset.
Primary: unchanged. A first hit on days 126..250 costs day - 125; an early, late or absent one costs 125.
Separate: recall, delay given a USEFUL hit, loss per hit class, detection by the offset, survival and alarm days.
Reading: the capped loss is not a Lorden delay, and the conditional delay depends on which paths are hit.
Order: NORM scales, CAL cutoffs, HOLD risk, then ALT. One cutoff per background, arm and alpha serves every duration.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import replace
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    ALPHAS, K20, K97, STRONG_J, Observed, daily_j, describe, read_only, root_seed)
from experiments.ia_day_finalists import SEED as Q0_SEED
from experiments.ia_day_finalists import (
    EVALUATION, MARKET, REFERENCE, RMS_ARM, SPARSE, UNMATCHED, batches, calibration_rows, cell_columns, epoch_maxima,
    frozen_cuts, hold_paired_rows, hold_rows, labels, make_setups, null_cohort, score, stage_seed, with_norm_scales)
from experiments.ia_day_joint import BALANCED, MIN_NORM, market_paths, strata_cells
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, spread
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, GAUSSIAN, MEANING, hit_days
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes, cost_rows, day_counts)
from jepadrift.pipelines import save_fair_csv

SEED, TIME_LIMIT = 2026123101, 1200.0
SIZES = MappingProxyType(dict(n_norm=128, n_cal=512, n_hold=1024, n_alt=256))
ARMS = (REFERENCE, BALANCED, RMS_ARM)
DURATIONS = (32, 64, 125)
CELLS = tuple((background, target, stratum) for background, target in ((GAUSSIAN, MARKET), (GARCH_T7, SPARSE))
              for stratum in NULL_CELLS)
PHASES = MappingProxyType({
    "early": (SCORE_START, ONSET - 1), "useful": (ONSET, USEFUL_LAST), "late": (USEFUL_LAST + 1, LENGTH)})
BIN_ENDS = (95, ONSET - 1, 157, 189, 220, USEFUL_LAST, 281, 312, 343, LENGTH)
BINS = tuple(zip((SCORE_START, *(end + 1 for end in BIN_ENDS[:-1])), BIN_ENDS))
BY_OFFSET, DELAY_CLASS = "DETECTED_BY_OFFSET", "USEFUL"
ARM_CONTRAST, DURATION_CONTRAST = "ARM_MINUS_REFERENCE", "DURATION_MINUS_125"
CONTRASTS = (
    *((ARM_CONTRAST, (days, arm), (days, REFERENCE)) for days, arm in product(DURATIONS, ARMS) if arm != REFERENCE),
    *((DURATION_CONTRAST, (days, arm), (DURATIONS[-1], arm)) for days, arm in product(DURATIONS[:-1], ARMS)))


def transient(observed, delta, duration):
    """Observed with the signed shifts of delta (B, K) removed after duration days; every other value is kept."""
    rows = observed.rows.copy()
    rows[:, ONSET - 1 + duration:] -= (np.concatenate([delta, -delta]) / observed.fit.scale)[:, None]
    return Observed(read_only(rows), observed.fit)


def readings(cuts, arm, path):
    """(1 + phases, alphas, paths): first strict hit days, then alarm days per phase, at the cutoffs of one arm."""
    alarms = [[(path[:, first - 1:last] > record["cutoff"]).sum(axis=1) for record in cuts[arm]]
              for first, last in PHASES.values()]
    return np.concatenate([hit_days(cuts, arm, path)[None], np.array(alarms)])


def alt_cohort(setup, n, cuts):
    """({(cell, duration, arm): readings (.., alphas, 2 signs, n)}, {cell: (n,) daily J under D Sigma D})."""
    world, cells, parts, information = setup.world, strata_cells(setup.world.width), {}, {}
    for stratum, observed, truth in batches(setup, "ALT", n):
        for cell in (cell for cell in CELLS if (cell[0], cell[2]) == (world.background, stratum)):
            shifted, delta = observed, truth.delta
            if cell[1] == MARKET:
                shifted, delta = market_paths(world, cells[stratum], observed, truth)
            information.setdefault(cell, []).append(daily_j(world.population, delta, truth.scale)[:, ONSET - 1])
            for duration in DURATIONS:
                for arm, path in score(setup, transient(shifted, delta, duration), ARMS, "ALT").items():
                    values = readings(cuts, arm, path).reshape(1 + len(PHASES), len(cuts[arm]), 2, -1)
                    parts.setdefault((cell, duration, arm), []).append(values)
    return ({key: np.concatenate(values, axis=-1) for key, values in parts.items()},
            {cell: np.concatenate(values) for cell, values in information.items()})


def no_alarm(days, day):
    """Whether the first hit of each path falls after a one-based day, an absent hit included."""
    return (days == -1) | (days > day)


def outcomes(days, duration):
    """{outcome: (n,) per-base value} of hit days (2, n): the historical loss and recall, and a hit by the offset."""
    return {**base_outcomes(days), BY_OFFSET: ((days >= ONSET) & (days < ONSET + duration)).mean(axis=0)}


def survival(days):
    """{outcome: (n,) per-base share of signs without an alarm through each bin end}; early alarms count as alarms."""
    return {f"NO_ALARM_BY_DAY_{end}": no_alarm(days, end).mean(axis=0) for end in BIN_ENDS}


def decompose(days):
    """Hit-class counts, the delay given a USEFUL hit and the loss of each class; the four losses sum to the mean."""
    category, loss = endpoint(days)
    counts, useful = day_counts(category), category == DELAY_CLASS
    return dict(
        n_paths=days.size, **counts, delay_class=DELAY_CLASS,
        mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan,
        loss_useful=float(loss[useful].sum() / days.size),
        **{f"loss_{name}": LOSS_CAP * counts[f"count_{name}"] / days.size for name in ("early", "late", "absent")})


def alarm_columns(alarms, m):
    """Mean alarm days per path in each phase at cutoff m."""
    return {f"alarm_days_{name}": float(values[m].mean()) for name, values in zip(PHASES, alarms)}


def survival_rows(days, **key):
    """One row per bin of hit days (signs, n); at_risk counts paths without an earlier alarm out of all n_paths."""
    rows = []
    for first, last in BINS:
        at_risk, left = (int(no_alarm(days, day).sum()) for day in (first - 1, last))
        interval = mean_interval(no_alarm(days, last).mean(axis=0))
        rows.append(dict(
            **key, first_day=first, last_day=last, n_base=days.shape[1], n_paths=days.size, at_risk=at_risk,
            first_hits=at_risk - left, first_hit_share=(at_risk - left) / days.size,
            hazard=(at_risk - left) / at_risk if at_risk else math.nan,
            **{f"survival_{name}": value for name, value in interval.items()}))
    return rows


def hold_tables(background, cuts, hold):
    """(HOLD rows with alarm days, HOLD_SURVIVAL rows) of one background from its HOLD readings."""
    risk = [dict(row, **alarm_columns(hold[row["stratum"], row["arm"]][1:], ALPHAS.index(row["nominal_alpha"])))
            for row in hold_rows(background, cuts, {key: values[0] for key, values in hold.items()})]
    bins = [row for (stratum, arm), values in hold.items() for record, days in zip(cuts[arm], values[0])
            for row in survival_rows(days[None], background=background, stratum=stratum, arm=arm,
                                     **{name: record[name] for name in CUT})]
    return risk, bins


def alt_tables(cuts, values, information, risk):
    """(OUTCOMES, SURVIVAL) rows of one background, beside the HOLD risk of the same arm, alpha and stratum."""
    null = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}
    table, bins = [], []
    for (cell, duration, arm), (days, *alarms) in values.items():
        for m, record in enumerate(cuts[arm]):
            held = null[arm, record["nominal_alpha"], cell[2]]
            key = dict(**cell_columns(cell), duration=duration, arm=arm, **{name: record[name] for name in CUT})
            table.append(dict(
                **key, last_shift_day=ONSET - 1 + duration, raw_fixed_j=STRONG_J,
                **spread("j_under_d_sigma_d", information[cell]), j_meaning=MEANING[cell[0]],
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"],
                hold_wilson_upper=held["wilson_upper"], max_stratum_hold_risk=held["max_stratum_risk"],
                n_base=days.shape[-1], **decompose(days[m]),
                **{f"{outcome.lower()}_{name}": value for outcome, base in outcomes(days[m], duration).items()
                   for name, value in mean_interval(base).items()},
                **alarm_columns(alarms, m)))
            bins += survival_rows(days[m], **key)
    return table, bins


def paired_rows(cuts, values, risk):
    """Per-base differences of CONTRASTS with signs averaged first; BY_OFFSET is never compared across durations."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    for cell, (kind, own, other) in product(dict.fromkeys(cell for cell, _, _ in values), CONTRASTS):
        for m, alpha in enumerate(ALPHAS):
            left, right = ({**outcomes(days, duration), **survival(days)} for days, duration in (
                (values[(cell, *key)][0][m], key[0]) for key in (own, other)))
            rows += [dict(
                **cell_columns(cell), contrast=kind, duration=own[0], arm=own[1], reference_duration=other[0],
                reference_arm=other[1], nominal_alpha=alpha,
                attainable=all(cuts[arm][m]["attainable"] for _, arm in (own, other)), outcome=outcome,
                n_base=len(left[outcome]), **mean_interval(left[outcome] - right[outcome]),
                arm_hold_risk=null[own[1], alpha, cell[2]], reference_hold_risk=null[other[1], alpha, cell[2]],
                comparison=UNMATCHED if kind == ARM_CONTRAST else "SAME_ARM_AND_CUTOFF", status="EXPLORATORY")
                for outcome in left if kind == ARM_CONTRAST or outcome != BY_OFFSET]
    return rows


def planned_paths(background, sizes):
    """Scored paths of one arm in one background, timing probe excluded."""
    cells = sum(cell[0] == background for cell in CELLS)
    return (len(NULL_CELLS) * (sizes["n_norm"] + sizes["n_cal"] + sizes["n_hold"])
            + 2 * len(DURATIONS) * cells * sizes["n_alt"])


def profile_rows(setups, sizes, limit):
    """One row per background and suite from one timed DEV_NULL batch, with the projected seconds of the plan."""
    rows = []
    for background, setup in setups.items():
        probe, planned = replace(setup, ledger=[]), planned_paths(background, sizes)
        null_cohort(probe, "DEV_NULL", BATCH_PATHS, ARMS, epoch_maxima)
        rows += [dict(background=background, **row, planned_paths=planned,
                      projected_seconds=planned * row["seconds_per_path"]) for row in cost_rows(probe.ledger)]
    total = sum(row["projected_seconds"] for row in rows)
    return [dict(row, projected_total_seconds=total, limit_seconds=limit, within_limit=total <= limit) for row in rows]


def run_study(seed, width, save, sizes, limit=TIME_LIMIT, profile_only=False):
    """Save each table as it completes; cutoffs are fixed before HOLD and HOLD risk before ALT. Return the status."""
    setups = make_setups(seed, EVALUATION, width)
    profile = profile_rows(setups, sizes, limit)
    save("PROFILE", profile)
    if profile_only or not profile[0]["within_limit"]:
        return "PROFILE_ONLY" if profile_only else "OVER_TIME_LIMIT"
    setups, norm = with_norm_scales(setups, EVALUATION, sizes["n_norm"])
    save("NORM", norm)
    cal = {name: null_cohort(setup, "CAL", sizes["n_cal"], ARMS, epoch_maxima) for name, setup in setups.items()}
    cuts = MappingProxyType({name: frozen_cuts(maxima, ARMS) for name, maxima in cal.items()})
    save("CALIBRATION", [row for name in cal for row in calibration_rows(name, cuts[name], cal[name])])
    hold = {name: null_cohort(setup, "HOLD", sizes["n_hold"], ARMS, partial(readings, cuts[name]))
            for name, setup in setups.items()}
    held = {name: hold_tables(name, cuts[name], values) for name, values in hold.items()}
    save("HOLD", [row for risk, _ in held.values() for row in risk])
    save("HOLD_SURVIVAL", [row for _, bins in held.values() for row in bins])
    save("HOLD_PAIRED", [row for name, values in hold.items() for row in hold_paired_rows(
        name, cuts[name], {key: value[0] for key, value in values.items()})])
    tables = dict(OUTCOMES=[], SURVIVAL=[], PAIRED=[])
    for name, setup in setups.items():
        values, information = alt_cohort(setup, sizes["n_alt"], cuts[name])
        rows, bins = alt_tables(cuts[name], values, information, held[name][0])
        for table, part in zip(tables.values(), (rows, bins, paired_rows(cuts[name], values, held[name][0]))):
            table += part
    for name, rows in tables.items():
        save(name, rows)
    save("COST", [dict(background=name, **row) for name, setup in setups.items() for row in cost_rows(setup.ledger)])
    return "COMPLETE"


def design_record(seed, width, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells, root = strata_cells(width), stage_seed(seed, EVALUATION)
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_Q1_ENDPOINTS", status="EXPLORATORY", initial=cells["QUARTER_X2"].name, dimension=width,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", seconds_limit=limit,
        batch_paths=BATCH_PATHS, numpy=np.__version__,
        role_roots={role: str(root_seed(root, width, role, "NOISE"))
                    for role in ("FIT", "NORM", "DEV_NULL", "CAL", "HOLD", "ALT")},
        key="Q0 EVALUATION STAGE SEED OF THIS SEED REPLACES SEED IN THE P0 KEY; THE Q0 SEED ITSELF IS REFUSED",
        data=dict(base["data"], noise={name: CONVENTIONS[name] for name in (GAUSSIAN, GARCH_T7)}),
        matrix=[cell_columns(cell) for cell in CELLS], arms={arm: labels(arm) for arm in ARMS},
        selection="NONE; ARMS WERE FROZEN BY Q0, AND DEV_NULL ONLY TIMES ONE BATCH",
        transient=dict(
            durations=DURATIONS, last_shift_days=[ONSET - 1 + duration for duration in DURATIONS],
            pairing="DURATIONS, SIGNS, ARMS AND STRATA SHARE LATENT ROWS, SUPPORTS AND SHIFTS",
            after_offset="SHIFT REMOVED, NUISANCE SCALE KEPT, MONITOR STATE CARRIED TO DAY 375",
            duration_125="SAME LOSS AND RECALL AS THE PERSISTENT SHIFT, WHICH DIFFERS ONLY AFTER DAY 250"),
        endpoints=dict(
            primary="HISTORICAL CAPPED LOSS: DAY - 125 ON DAYS 126..250, ELSE 125; THE SAME FOR EVERY DURATION",
            identity="CAPPED LOSS = LOSS_USEFUL + LOSS_EARLY + LOSS_LATE + LOSS_ABSENT",
            not_lorden="THE CAPPED LOSS IS NOT A LORDEN DELAY OR A CENSORED MEAN; NO SUPREMUM OVER PASTS IS TAKEN",
            delay="MEAN OVER USEFUL FIRST HITS ONLY; SELECTION-DEPENDENT AND NEVER RANKED WITHOUT RECALL",
            by_offset="FIRST HIT ON DAYS 126..125 + DURATION; AN EARLIER FIRST ALARM COUNTS AS NOT DETECTED",
            survival="AT RISK = NO ALARM SINCE DAY 65; SURVIVAL IS OVER ALL PATHS; EVERY PATH RUNS TO DAY 375",
            alarm_days="DAYS ABOVE THE CUTOFF PER PHASE WITHOUT A RESET AFTER AN ALARM", bins=BINS),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS),
            scope="ONE CUTOFF PER BACKGROUND, ARM AND ALPHA, SHARED BY EVERY DURATION"),
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM, POINTWISE", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            paired="SHARED BASES AT A COMMON NOMINAL ALPHA; NO RISK MATCHING AND NO MULTIPLICITY CORRECTION",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT PER BACKGROUND, THE NORM SCALES AND THE CUTOFFS"),
        not_run=("OTHER_DURATIONS", "WEAK_J", "MARKET_UNDER_GARCH", "SPARSE_UNDER_GAUSSIAN", "K239", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day endpoint decomposition and transient sensitivity.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimension", type=int, choices=(K20, K97), default=K97)
    parser.add_argument("--profile-only", action="store_true", help="time one DEV_NULL batch per background and stop")
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or args.seed == Q0_SEED or not args.max_seconds > 0.0:
        parser.error("need a new output directory, a non-negative seed other than the Q0 seed and a positive limit")
    if sizes["n_norm"] < MIN_NORM or sizes["n_alt"] < 2 or min(sizes.values()) < 1:
        parser.error(f"need at least {MIN_NORM} NORM bases, two ALT bases and positive counts")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, args.dimension, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, args.dimension, save, sizes, args.max_seconds, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())
