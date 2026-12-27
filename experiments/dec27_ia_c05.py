"""December 27 IA-C05: covariance and mean steps on the same day 126 under two calibration scopes at K20."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
import time
from dataclasses import replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i15 import SEED as I15_SEED
from experiments.dec26_ia_schur import CONTRASTS as SCHUR_CONTRASTS
from experiments.dec26_ia_schur import SEED as SCHUR_SEED
from experiments.dec26_ia_schur import STRATA as LEGACY_STRATA
from experiments.dec26_ia_schur import design_record as schur_design
from experiments.dec26_ia_schur import outcome_rows as schur_outcomes
from experiments.dec26_ia_schur import (
    COHORTS, EPOCH_ALARM, LEVELS, NO_CEILING, NO_SHIFT, OVER, START, SUITES, TARGETS, UNMATCHED, WITHIN, alt_cohort,
    alt_values, by_cell, cohort_columns, cut_columns, information_rows, labels, maxima, null_readings, strata_cells)
from experiments.ia_day_design import ALPHAS, K20, STREAMS, Nuisance, make_source, root_seed
from experiments.ia_day_design import SEED as P0_SEED
from experiments.ia_day_joint import SEED as C1_SEED
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import calibrate
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction_run import BATCH_PATHS, ONSET, day_counts
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, PROBE_BATCHES = 2026122705, 2
SIZES = MappingProxyType(dict(n_cal=512, n_hold=1024, n_alt=128))
PROBE_NULL, PROBE_ALT = "DEV_NULL", "DEV_ALT"
KEY_ROLES = ("FRAME", "FIT", PROBE_NULL, PROBE_ALT, *COHORTS)
SYNCHRONOUS = "SYNCHRONOUS126"
STRATA = (*LEGACY_STRATA, SYNCHRONOUS)
LEGACY, EXTENDED = "LEGACY4", "WITH_SYNCHRONOUS126"
POLICIES = MappingProxyType({LEGACY: LEGACY_STRATA, EXTENDED: STRATA})
BANKS = ("BANK_MARGINAL", "BANK_JOINT_FIXED", "BANK_JOINT_ROLLING")
LEVEL_ORDER = tuple(alpha for alpha in ALPHAS if alpha in LEVELS)
DECISION = "ALARM_IF_SCORE_GT_CUTOFF"
BANK_GROUP, POLICY_GROUP = "BANK_WITHIN_POLICY", "POLICY_WITHIN_BANK"
CONTRASTS = (
    *((BANK_GROUP, name, (policy, pair[0]), (policy, pair[1]))
      for policy, (name, pair) in product(POLICIES, SCHUR_CONTRASTS.items()) if set(pair) <= set(BANKS)),
    *((POLICY_GROUP, "PRICE_OF_SYNCHRONOUS_SCOPE", (EXTENDED, bank), (LEGACY, bank)) for bank in BANKS))


def study_cells():
    """{schedule: cell}: the four legacy cells unchanged, then the quarter step on the day of the mean shift."""
    legacy = strata_cells()
    name = legacy[START].name.replace(START, SYNCHRONOUS)
    step = Nuisance("QUARTER", 2.0, ONSET)
    return MappingProxyType({**legacy, SYNCHRONOUS: replace(legacy[START], name=name, nuisance=step)})


def policy_cuts(cal):
    """{policy: {bank: cut records at 2.5% and 5%}}: the largest strict cutoff over the schedules in each scope."""
    return MappingProxyType({
        policy: {bank: tuple(record for record in calibrate({stratum: cal[stratum, bank] for stratum in scope})
                             if record["nominal_alpha"] in LEVELS) for bank in BANKS}
        for policy, scope in POLICIES.items()})


def policy_columns(policy, record):
    """Policy, scope, decision rule and every schedule whose own cutoff equals the composite cutoff."""
    binding = [name for name in POLICIES[policy] if record[f"cutoff_{name.lower()}"] == record["cutoff"]]
    return dict(
        policy=policy, calibration_scope="+".join(POLICIES[policy]), binding_schedules="+".join(binding),
        binding_tie=len(binding) > 1, decision=DECISION)


def reader(cuts):
    """read(arm, path): (policies x alphas, paths) first strict hits of a bank, and no row for a market-only arm."""
    def read(arm, path):
        if arm not in BANKS:
            return np.empty((0, len(path)), dtype=int)
        return np.concatenate([first_hits(path, cuts[policy][arm]) for policy in POLICIES])

    return read


def by_policy(readings):
    """{policy: {key: (alphas, ...) hit days}} of the three banks from the stacked output of one reader."""
    return {
        policy: {key: np.split(values, len(POLICIES))[index] for key, values in readings.items() if key[-1] in BANKS}
        for index, policy in enumerate(POLICIES)}


def calibration_rows(cuts, cal, sizes):
    """One CAL row per policy, bank and alpha: scope cutoffs, binding schedules and CAL events on all five schedules."""
    return [dict(
        **cohort_columns("CAL", record["n_cal"], sizes), **labels(bank), **policy_columns(policy, record),
        alpha_role=LEVELS[record["nominal_alpha"]], **record,
        **{f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, bank], record["cutoff"])[0] for stratum in STRATA})
            for policy, banks in cuts.items() for bank, records in banks.items() for record in records]


def hold_rows(cuts, hold, sizes):
    """One HOLD row per policy, bank, alpha and schedule: events, attained risk, Wilson bounds and first-hit classes."""
    rows = []
    for policy, bank, m in product(POLICIES, BANKS, range(len(LEVEL_ORDER))):
        record, group = cuts[policy][bank][m], []
        for stratum in STRATA:
            days = hold[policy][stratum, bank][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **cohort_columns("HOLD", n, sizes), target=NO_SHIFT, stratum=stratum, **labels(bank),
                **policy_columns(policy, record), in_calibration_scope=stratum in POLICIES[policy],
                **cut_columns(record), events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                risk_minus_nominal=events / n - record["nominal_alpha"], **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def signed_columns(days):
    """First-hit classes, mean capped loss and mean delay given a useful hit of each sign of hit days (2, n)."""
    columns, (category, loss) = {}, endpoint(days)
    for sign, kinds, losses in zip(("plus", "minus"), category, loss):
        useful = kinds == "USEFUL"
        columns.update({f"{sign}_{name}": count for name, count in day_counts(kinds).items()})
        columns[f"{sign}_mean_capped_loss"] = float(losses.mean())
        columns[f"{sign}_mean_delay_given_useful"] = float(losses[useful].mean()) if useful.any() else math.nan
    return columns


def outcome_rows(cuts, hits, risk, sizes):
    """The SCHUR ALT rows of each policy beside the HOLD risk of that policy, with both signs also kept apart."""
    rows = []
    for policy in POLICIES:
        held = [row for row in risk if row["policy"] == policy]
        for row in schur_outcomes(cuts[policy], hits[policy], held, sizes):
            bank, m = row["arm"], LEVEL_ORDER.index(row["nominal_alpha"])
            days = hits[policy][row["target"], row["stratum"], bank][m]
            rows.append(dict(row, **policy_columns(policy, cuts[policy][bank][m]), **signed_columns(days)))
    return rows


def side_columns(side, policy, cell, null):
    """Cutoff, attained HOLD risk, prealarms and conditional delay of one side of a contrast."""
    values = dict(
        policy=policy, cutoff=cell["cutoff"], attainable=cell["attainable"], hold_events=null["events"],
        hold_bases=null["actual_bases"], hold_risk=null["risk"], hold_wilson_lower=null["wilson_lower"],
        hold_wilson_upper=null["wilson_upper"], count_early=cell["count_early"],
        prealarm_share=cell["count_early"] / cell.get("n_paths", cell["actual_bases"]),
        mean_delay_given_useful=cell.get("mean_delay_given_useful", math.nan))
    return {f"{side}_{name}": value for name, value in values.items()}


def paired_rows(hold, hits, risk, power, sizes):
    """Per-base differences between banks in one policy or policies in one bank, signs averaged before contrasts."""
    table = {policy: by_cell([row for row in (*risk, *power) if row["policy"] == policy]) for policy in POLICIES}
    rows = []
    for (group, contrast, *pair), target, stratum, (m, alpha) in product(
            CONTRASTS, (NO_SHIFT, *TARGETS), STRATA, enumerate(LEVEL_ORDER)):
        role, unit = ("HOLD", "KEYED_BASE") if target == NO_SHIFT else ("ALT", "KEYED_BASE_AFTER_SIGN_AVERAGE")
        sides, beside = [], {}
        for side, (policy, bank) in zip(("arm", "reference"), pair):
            if target == NO_SHIFT:
                sides.append({EPOCH_ALARM: (hold[policy][stratum, bank][m] > 0).astype(float)})
            else:
                sides.append(alt_values(hits[policy][target, stratum, bank][m]))
            cell, null = table[policy][target, stratum, bank, alpha], table[policy][NO_SHIFT, stratum, bank, alpha]
            beside.update(side_columns(side, policy, cell, null))
        for outcome, values in sides[0].items():
            change = values - sides[1][outcome]
            rows.append(dict(
                **cohort_columns(role, len(change), sizes), contrast_group=group, contrast=contrast, arm=pair[0][1],
                reference_arm=pair[1][1], target=target, stratum=stratum, alpha_role=LEVELS[alpha],
                nominal_alpha=alpha, outcome=outcome, paired_unit=unit, n_nonzero=int(np.count_nonzero(change)),
                **mean_interval(change), **beside, comparison=UNMATCHED, status="EXPLORATORY"))
    return rows


def profile_rows(source, operators, cells, sizes, begun, ceiling):
    """One row per CAL, HOLD and ALT workload timed on DEV roles alone, with null and ALT projections kept apart."""
    study, rows = (source, operators, cells), []

    def probe(group, name, cohort, role, bases, copies, read):
        ledger, start = [], time.perf_counter()
        readings = cohort(*study, role, PROBE_BATCHES * bases, read, ledger)
        per_batch = (time.perf_counter() - start) / PROBE_BATCHES
        planned = sizes[COHORTS[name][1]]
        count, scored = -(-planned // bases), copies * len(cells)
        parts = {suite: sum(item["seconds"] for item in ledger if item["suite"] == suite) for suite in SUITES}
        rows.append(dict(
            workload=f"{name}_BATCH", group=group, probe_role=role, probe_batches=PROBE_BATCHES,
            probe_bases=PROBE_BATCHES * bases, bases_per_batch=bases, scored_paths_per_batch=bases * scored,
            seconds_per_batch=per_batch,
            **{f"{suite.lower()}_seconds_per_batch": value / PROBE_BATCHES for suite, value in parts.items()},
            planned_bases=planned, planned_batches=count, planned_scored_paths=planned * scored,
            workload_projected_seconds=per_batch * count))
        return readings

    null_readings(*study, PROBE_NULL, BATCH_PATHS, maxima, [])
    read = reader(policy_cuts(probe("NULL_ROLE", "CAL", null_readings, PROBE_NULL, BATCH_PATHS, 1, maxima)))
    probe("NULL_ROLE", "HOLD", null_readings, PROBE_NULL, BATCH_PATHS, 1, read)
    probe("ALT_ROLE", "ALT", alt_cohort, PROBE_ALT, BATCH_PATHS // 2, 2 * len(TARGETS), read)
    null, alt = (sum(row["workload_projected_seconds"] for row in rows if row["group"] == group)
                 for group in ("NULL_ROLE", "ALT_ROLE"))
    elapsed = time.perf_counter() - begun
    projected = elapsed + null + alt
    gate = NO_CEILING if ceiling is None else WITHIN if projected <= ceiling else OVER
    common = dict(
        null_projected_seconds=null, alt_projected_seconds=alt, elapsed_seconds=elapsed, projected_seconds=projected,
        max_seconds=ceiling, gate=gate)
    return [dict(row, **common) for row in rows]


def run_study(seed, save, sizes, begun, ceiling=None, profile_only=False):
    """Call save(name, rows) as tables complete: DEV profile and gate, cutoffs, HOLD risk, then ALT; return the status."""
    if ceiling is None and not profile_only:
        raise ValueError("a full pilot needs an explicit ceiling in seconds")
    source, cells = make_source(seed, K20), study_cells()
    study = source, fit_operators(source.fit), cells
    profile = profile_rows(*study, sizes, begun, ceiling)
    save("PROFILE", profile)
    if profile_only:
        return "PROFILE_ONLY"
    if profile[0]["gate"] == OVER:
        return OVER
    cal = null_readings(*study, "CAL", sizes["n_cal"], maxima, [])
    cuts = policy_cuts(cal)
    save("CALIBRATION", calibration_rows(cuts, cal, sizes))
    read = reader(cuts)
    hold = by_policy(null_readings(*study, "HOLD", sizes["n_hold"], read, []))
    risk = hold_rows(cuts, hold, sizes)
    save("HOLD", risk)
    hits, terms = alt_cohort(*study, "ALT", sizes["n_alt"], read, [])
    hits = by_policy(hits)
    power = outcome_rows(cuts, hits, risk, sizes)
    save("INFORMATION", information_rows(terms))
    save("OUTCOMES", power)
    save("PAIRED", paired_rows(hold, hits, risk, power, sizes))
    return "COMPLETE"


def design_record(seed, cells, sizes, ceiling, profile_only):
    """JSON-ready plan of one run, written before any path is drawn."""
    base = schur_design(seed, cells, sizes, ceiling, profile_only)
    inherited = (
        "width", "sizes", "batch_paths", "numpy", "invocation", "data", "cohorts", "fit", "schedules", "targets",
        "score", "clock", "loss", "information")
    roots = {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS} for role in KEY_ROLES}
    distinct = {text for group in roots.values() for text in group.values()}
    default = seed == SEED and dict(sizes) == dict(SIZES)
    return dict(
        {name: base[name] for name in inherited}, stage="IA_DEC27_C05_SYNCHRONOUS_STEP", seed=seed,
        design_profile="PRESPECIFIED" if default else "CUSTOM",
        keys=dict(base["keys"], roots=roots, all_roots_distinct=len(distinct) == len(KEY_ROLES) * len(STREAMS)),
        synchronous=dict(
            schedule=SYNCHRONOUS, first_scaled_day=ONSET, first_shifted_day=ONSET,
            order="ROW 126 IS SCALED FIRST, THEN THE RAW SHIFT IS ADDED",
            rolling="THE DAY-126 FIT READS DAYS 62..125; ROW 126 FIRST ENTERS THE DAY-127 FIT"),
        arms={bank: labels(bank) for bank in BANKS},
        components="MARKET-ONLY PATHS ARE BANK COMPONENTS; THEY GET NO CUTOFF, RISK OR OUTCOME ROW",
        contrasts=[dict(group=group, name=name, arm=arm, reference=reference)
                   for group, name, arm, reference in CONTRASTS],
        calibration=dict(
            levels={str(alpha): name for alpha, name in LEVELS.items()}, policies=dict(POLICIES), decision=DECISION,
            rule="PER BANK, ALPHA AND POLICY, THE LARGEST SCHEDULE CUTOFF IN SCOPE; K = CEIL((N + 1)(1 - ALPHA))",
            ties="EVERY SCHEDULE WHOSE CUTOFF EQUALS THE COMPOSITE IS NAMED; ALL ARE NAMED IF IT IS INFINITE",
            use="BOTH POLICIES READ THE SAME HOLD AND ALT PATHS ON ALL FIVE SCHEDULES"),
        profile=dict(
            roles=(PROBE_NULL, PROBE_ALT), probe_batches=PROBE_BATCHES, warmup="ONE DEV_NULL BATCH", parts=SUITES,
            cutoffs="DEV_NULL CUTOFFS ONLY EXERCISE THE HIT READER AND ARE DISCARDED",
            gate="A FULL RUN STOPS BEFORE CAL IF ELAPSED PLUS NULL AND ALT PROJECTIONS EXCEED MAX_SECONDS",
            omitted="TABLE WRITING IS NOT PROJECTED"),
        meaning=dict(
            evidence="BANK SCORES ARE WORKING-MODEL EVIDENCE FROM OBSERVED ROWS",
            information="PATH J IS GENERATOR-SIDE GAUSSIAN KL; IT FEEDS NO SCORE AND IS NOT DETECTOR POWER"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE",
            paired="NORMAL 95 OVER BASES, POINTWISE",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading="COMMON NOMINAL ALPHA IS NOT MATCHED RISK; COMPARISONS WITH HISTORICAL PRICES ARE DESCRIPTIVE",
        order="DESIGN, PROFILE, CAL, CALIBRATION, HOLD, ALT, INFORMATION, OUTCOMES, PAIRED")


def main(argv=None):
    """Command-line entry point: write the plan and the DEV profile, then the five pilot tables if the gate passes."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="IA-C05 synchronous covariance and mean step at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--profile-only", action="store_true", help="time the DEV roles and stop before CAL")
    parser.add_argument("--max-seconds", type=float, help="ceiling on elapsed plus projected; required by a full run")
    args = parser.parse_args(argv)
    sizes, ceiling = {name: getattr(args, name) for name in SIZES}, args.max_seconds
    if args.output.exists():
        parser.error("--output must be a new directory")
    if args.seed < 0 or args.seed in (P0_SEED, C1_SEED, I15_SEED, SCHUR_SEED) or min(sizes.values()) < 2:
        parser.error("need a seed >= 0 unused by P0, C1, I15 and SCHUR, and at least two bases per cohort")
    if ceiling is None and not args.profile_only:
        parser.error("a full pilot needs an explicit --max-seconds")
    if ceiling is not None and not (math.isfinite(ceiling) and ceiling > 0.0):
        parser.error("--max-seconds must be finite and positive")
    args.output.mkdir(parents=True)
    record = design_record(args.seed, study_cells(), sizes, ceiling, args.profile_only)
    (args.output / "DESIGN.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, save, sizes, begun, ceiling, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == OVER)


if __name__ == "__main__":
    raise SystemExit(main())
