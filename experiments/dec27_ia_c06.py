"""December 27 IA-C06: trailing-64 Schur conditioning with and without a 16-day lag around mean shifts at K20."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
import time
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i15 import SEED as I15_SEED
from experiments.dec26_ia_schur import ARMS as SCHUR_ARMS
from experiments.dec26_ia_schur import CONTRASTS as SCHUR_CONTRASTS
from experiments.dec26_ia_schur import SEED as SCHUR_SEED
from experiments.dec26_ia_schur import TARGETS as SCHUR_TARGETS
from experiments.dec26_ia_schur import arm_paths as schur_paths
from experiments.dec26_ia_schur import design_record as schur_design
from experiments.dec26_ia_schur import information_rows as schur_information
from experiments.dec26_ia_schur import (
    CHANGE_VIEW, CLEAN, EPOCH_ALARM, LEVELS, MARGINAL, NO_CEILING, NO_SHIFT, OVER, PREFIX_DAYS, RESIDUAL, ROLLING,
    SHIFTED_VIEW, START, TRUTH_VIEW, UNMATCHED, UNSHIFTED_VIEW, WITHIN, RollingFit, alt_values, by_cell, chain_rule,
    cohort_columns, cut_columns, direction_terms, fit_prefix, fit_rolling, maxima, rolling_market, schur, signed_paths,
    target_shifts, true_pieces, unshifted_rows)
from experiments.dec27_ia_c05 import BANKS as HISTORICAL_BANKS
from experiments.dec27_ia_c05 import SEED as C05_SEED
from experiments.dec27_ia_c05 import study_cells as c05_cells
from experiments.dec27_ia_c05 import (
    DECISION, KEY_ROLES, LEVEL_ORDER, PROBE_ALT, PROBE_NULL, SYNCHRONOUS, side_columns, signed_columns)
from experiments.ia_day_design import K20, STREAMS, STRONG_J, make_source, root_seed
from experiments.ia_day_design import SEED as P0_SEED
from experiments.ia_day_joint import INPUTS, null_cohort
from experiments.ia_day_joint import SEED as C1_SEED
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import calibrate
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, ONSET, USEFUL_LAST, day_counts
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_joint_channel_run import pc1_pair
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, PROBE_BATCHES, LAG = 2026122706, 2, 16
SIZES = MappingProxyType(dict(n_cal=512, n_hold=1024, n_alt=128))
STRATA, TARGETS = (CLEAN, START, SYNCHRONOUS), (SCHUR_TARGETS[0], SCHUR_TARGETS[2])
LAGGED, BANK_LAGGED = "CONDITIONAL_LAG16", "BANK_JOINT_LAG16"
FIRST_OWN_DAY = MappingProxyType({ROLLING: SCORE_START, LAGGED: SCORE_START + LAG})
ARMS = MappingProxyType({
    **{bank: SCHUR_ARMS[bank] for bank in HISTORICAL_BANKS}, BANK_LAGGED: (MARGINAL, LAGGED, RESIDUAL)})
BANKS, SCOPE = tuple(ARMS), "+".join(STRATA)
CONTRASTS = MappingProxyType({
    "BANK_LAG16_MINUS_ROLLING": (BANK_LAGGED, "BANK_JOINT_ROLLING"),
    "BANK_LAG16_MINUS_FIXED": (BANK_LAGGED, "BANK_JOINT_FIXED"),
    "PRICE_OF_LAG16_CONDITIONAL": (BANK_LAGGED, "BANK_MARGINAL"),
    **{name: pair for name, pair in SCHUR_CONTRASTS.items() if set(pair) <= set(HISTORICAL_BANKS)}})
VIEWS = MappingProxyType({
    ROLLING: (SHIFTED_VIEW, UNSHIFTED_VIEW, CHANGE_VIEW),
    LAGGED: (("DEPLOYED_LAG16_DIRECTION", SHIFTED_VIEW[1]), ("DEPLOYED_LAG16_DIRECTION", UNSHIFTED_VIEW[1]),
             ("LAG16_SELF_ATTENUATION", CHANGE_VIEW[1]))})
TRUE_POLICY, ERROR_NORM = "TRUE_REGRESSION", "L2 NORM OF BETA_T - TRUE BETA_T IN STATIC_G0 RESIDUAL COORDINATES"
BETA_ERROR, TRUE_NORM = "mean_beta_error_l2", "mean_true_beta_l2"
TIME_RULE = MappingProxyType(dict(
    path="SUM_OVER_DAYS", mean="MEAN_OVER_DAYS", uncancelled="RATIO_OF_SUMS_OVER_DAYS", schur="MAX_OVER_DAYS"))


def study_cells():
    """{schedule: cell} of CLEAN, START and SYNCHRONOUS126, each cell exactly as C05 declares it."""
    cells = c05_cells()
    return MappingProxyType({name: cells[name] for name in STRATA})


def lag_fit(fixed, rolling):
    """RollingFit of the lag-16 policy: the fixed state on days 65..80, then the rolling state of day t - 16."""
    def delay(initial, states):
        held = np.repeat(initial[:, None], LAG, axis=1)
        return np.concatenate([held, states], axis=1)[:, :states.shape[1]]

    return RollingFit(delay(fixed.beta, rolling.beta), delay(fixed.conditional, rolling.conditional))


def bank_paths(operators, observed, role):
    """({bank: (paths, LENGTH) path}, PrefixFit, {policy: RollingFit}) from observed rows and the frozen FIT alone."""
    historical, fixed, rolling = schur_paths(operators, observed, role, [])
    centered = INPUTS["RAW"](operators, observed.rows) - fixed.mean[:, None]
    lagged = lag_fit(fixed, rolling)
    paths = {bank: historical[bank] for bank in HISTORICAL_BANKS}
    paths[BANK_LAGGED] = np.maximum(paths["BANK_MARGINAL"], pc1_pair(rolling_market(centered, lagged)))
    return paths, fixed, {ROLLING: rolling, LAGGED: lagged}


def null_readings(source, operators, cells, role, n, read):
    """{(schedule, bank): read(bank, path), bases last} of one null role; every schedule shares every base."""
    def reduce(observed):
        return {(bank,): read(bank, path) for bank, path in bank_paths(operators, observed, role)[0].items()}

    return null_cohort(source, cells, role, n, reduce)


def alt_batches(source, cells, role, n):
    """Yield (schedule, unshifted canonical rows, Truth, {target: raw shift}) of each keyed batch in one ALT role."""
    for start, (stratum, cell) in product(range(0, n, BATCH_PATHS // 2), cells.items()):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        rows, truth = unshifted_rows(source, cell, role, bases)
        shifts = target_shifts(source, cell, role, bases)
        yield stratum, rows, truth, {target: shifts[target] for target in TARGETS}


def alt_hits(source, operators, cells, role, n, read):
    """{(target, schedule, bank): read values (rows, 2 signs, n)} of the shifted paths; generator truth is discarded."""
    hits = {}
    for stratum, rows, _, shifts in alt_batches(source, cells, role, n):
        for target, delta in shifts.items():
            for bank, path in bank_paths(operators, signed_paths(source, rows, delta), role)[0].items():
                hits.setdefault((target, stratum, bank), []).append(read(bank, path).reshape(-1, 2, len(rows)))
    return joined(hits)


def conditional_fits(operators, rows):
    """{policy: RollingFit} of canonical rows (B, LENGTH, K) for the diagnostic; nothing is scored."""
    projected = INPUTS["RAW"](operators, rows)
    fixed = fit_prefix(projected)
    rolling = fit_rolling(projected - fixed.mean[:, None])
    return {ROLLING: rolling, LAGGED: lag_fit(fixed, rolling)}


def coefficient_error(beta, pieces):
    """(P,) daily Euclidean norms of beta (P, days, K - 1) minus the true regression of that day, averaged over days."""
    error = np.empty(beta.shape[:2])
    for days, covariance in pieces:
        error[:, days] = np.linalg.norm(beta[:, days] - schur(covariance)[0][:, None], axis=2)
    return error.mean(axis=1)


def information_terms(delta, A, pieces, deployed, quiet):
    """{view: {quantity: (B,)}} of one raw shift (B, K) on days 126..250, signs averaged; reads generator truth."""
    shift, span = delta @ A.T, slice(ONSET - SCORE_START, USEFUL_LAST + 1 - SCORE_START)
    signed = np.concatenate([shift, -shift])
    doubled = [(days, np.tile(covariance, (2, 1, 1))) for days, covariance in pieces]
    zero = np.zeros((len(shift), USEFUL_LAST + 1 - ONSET, shift.shape[1] - 1))
    terms = {TRUTH_VIEW: {**chain_rule(shift, pieces), TRUE_NORM: coefficient_error(zero, pieces)}}
    for policy, (shifted, unshifted, change) in VIEWS.items():
        for view, fit, copies in ((shifted, deployed[policy], 1), (unshifted, quiet[policy], 2)):
            beta = np.tile(fit.beta[:, span], (copies, 1, 1))
            conditional = np.tile(fit.conditional[:, span], (copies, 1))
            values = direction_terms(signed, beta, conditional, doubled)
            values[BETA_ERROR] = coefficient_error(beta, doubled)
            terms[view] = {name: value.reshape(2, -1).mean(axis=0) for name, value in values.items()}
        terms[change] = {name: value - terms[unshifted][name] for name, value in terms[shifted].items()}
    return terms


def alt_information(source, operators, cells, role, n):
    """{(target, schedule, view): {quantity: (n,)}} from the same keyed ALT rows; no bank, cutoff or alarm is formed."""
    terms, A = {}, operators.fitted["G0"].whitener / source.fit.scale
    for stratum, rows, truth, shifts in alt_batches(source, cells, role, n):
        pieces, quiet = true_pieces(A, source.population.sigma, truth.scale), conditional_fits(operators, rows)
        for target, delta in shifts.items():
            deployed = conditional_fits(operators, signed_paths(source, rows, delta).rows)
            for view, group in information_terms(delta, A, pieces, deployed, quiet).items():
                for name, values in group.items():
                    terms.setdefault((target, stratum, view), {}).setdefault(name, []).append(values)
    return {key: joined(group) for key, group in terms.items()}


def bank_cuts(cal):
    """{bank: cut records at 2.5% and 5%}: the largest strict cutoff of the complete bank over the three schedules."""
    return MappingProxyType({
        bank: tuple(record for record in calibrate({stratum: cal[stratum, bank] for stratum in STRATA})
                    if record["nominal_alpha"] in LEVELS) for bank in BANKS})


def reader(cuts):
    """read(bank, path): (alphas, paths) first strict hit days of one bank under its own cutoffs."""
    def read(bank, path):
        return first_hits(path, cuts[bank])

    return read


def labels(bank):
    """Identity columns of one bank with the components under its single maximum."""
    return dict(arm=bank, channel="BANK", components="+".join(ARMS[bank]))


def cal_rows(cuts, cal, sizes):
    """One CAL row per bank and alpha: schedule cutoffs, every binding schedule and the CAL events of each schedule."""
    rows = []
    for bank, record in ((bank, record) for bank, records in cuts.items() for record in records):
        binding = [name for name in STRATA if record[f"cutoff_{name.lower()}"] == record["cutoff"]]
        rows.append(dict(
            **cohort_columns("CAL", record["n_cal"], sizes), **labels(bank), calibration_scope=SCOPE,
            binding_schedules="+".join(binding), binding_tie=len(binding) > 1, decision=DECISION,
            alpha_role=LEVELS[record["nominal_alpha"]], **record,
            **{f"cal_events_{name.lower()}": quiet_risk(cal[name, bank], record["cutoff"])[0] for name in STRATA}))
    return rows


def hold_rows(cuts, hold, sizes):
    """One HOLD row per bank, alpha and schedule: attained epoch risk, Wilson bounds and first-hit classes."""
    rows = []
    for bank, m in product(BANKS, range(len(LEVEL_ORDER))):
        record, group = cuts[bank][m], []
        for stratum in STRATA:
            days = hold[stratum, bank][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **cohort_columns("HOLD", n, sizes), target=NO_SHIFT, stratum=stratum, **labels(bank),
                **cut_columns(record), events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                risk_minus_nominal=events / n - record["nominal_alpha"], **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcome_rows(cuts, hits, risk, sizes):
    """One ALT row per target, schedule, bank and alpha beside its HOLD risk; intervals are over independent bases."""
    held, rows = by_cell(risk), []
    for target, stratum, bank, m in product(TARGETS, STRATA, BANKS, range(len(LEVEL_ORDER))):
        record, days = cuts[bank][m], hits[target, stratum, bank][m]
        null = held[NO_SHIFT, stratum, bank, record["nominal_alpha"]]
        category, loss = endpoint(days)
        useful = category == "USEFUL"
        rows.append(dict(
            **cohort_columns("ALT", days.shape[1], sizes), target=target, stratum=stratum, **labels(bank),
            **cut_columns(record), clean_daily_j=STRONG_J, hold_risk=null["risk"],
            hold_wilson_lower=null["wilson_lower"], hold_wilson_upper=null["wilson_upper"],
            max_stratum_hold_risk=null["max_stratum_risk"], n_paths=days.size, **day_counts(category),
            **{f"{outcome.lower()}_{stat}": value for outcome, values in alt_values(days).items()
               for stat, value in mean_interval(values).items()},
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan,
            **signed_columns(days)))
    return rows


def paired_rows(hold, hits, risk, power, sizes):
    """Per-base bank differences on common paths, signs averaged first, each beside the paired HOLD risk difference."""
    table, rows = by_cell([*risk, *power]), []
    for (contrast, pair), stratum, (m, alpha) in product(CONTRASTS.items(), STRATA, enumerate(LEVEL_ORDER)):
        alarms = [(hold[stratum, bank][m] > 0).astype(float) for bank in pair]
        gap = alarms[0] - alarms[1]
        bounds = mean_interval(gap)
        observed = dict(
            hold_risk_difference=bounds["estimate"], hold_risk_difference_lower=bounds["lower"],
            hold_risk_difference_upper=bounds["upper"], hold_alarms_arm_only=int((gap > 0).sum()),
            hold_alarms_reference_only=int((gap < 0).sum()))
        for target in (NO_SHIFT, *TARGETS):
            if target == NO_SHIFT:
                role, unit, sides = "HOLD", "KEYED_BASE", [{EPOCH_ALARM: values} for values in alarms]
            else:
                role, unit = "ALT", "KEYED_BASE_AFTER_SIGN_AVERAGE"
                sides = [alt_values(hits[target, stratum, bank][m]) for bank in pair]
            beside = {}
            for side, bank in zip(("arm", "reference"), pair):
                cell, null = (table[name, stratum, bank, alpha] for name in (target, NO_SHIFT))
                beside.update(side_columns(side, SCOPE, cell, null))
            for outcome, values in sides[0].items():
                change = values - sides[1][outcome]
                rows.append(dict(
                    **cohort_columns(role, len(change), sizes), contrast=contrast, arm=pair[0],
                    reference_arm=pair[1], target=target, stratum=stratum, alpha_role=LEVELS[alpha],
                    nominal_alpha=alpha, outcome=outcome, paired_unit=unit, n_nonzero=int(np.count_nonzero(change)),
                    **mean_interval(change), **observed, **beside, comparison=UNMATCHED, status="EXPLORATORY"))
    return rows


def information_rows(terms):
    """The SCHUR offline rows with the policy, the time rule of each quantity and its fallback days in the window."""
    policies, rows = {view: policy for policy, views in VIEWS.items() for view in views}, []
    for row in schur_information(terms):
        policy = policies.get((row["reading"], row["history"]), TRUE_POLICY)
        first = FIRST_OWN_DAY.get(policy)
        fallback = math.nan if first is None else max(0, min(first, USEFUL_LAST + 1) - ONSET)
        rows.append(dict(
            row, conditional_policy=policy, time_rule=TIME_RULE[row["quantity"].split("_")[0]],
            first_own_window_day=first, fallback_days_in_window=fallback,
            coefficient_norm=ERROR_NORM if row["quantity"] == BETA_ERROR else "NOT_APPLICABLE"))
    return rows


def profile_rows(source, operators, cells, sizes, begun, ceiling):
    """One row per CAL, HOLD, ALT and INFORMATION workload timed on DEV roles alone, with the gate on each row."""
    study, rows = (source, operators, cells), []

    def probe(group, name, planned, paths, cohort, role, bases, *read):
        start = time.perf_counter()
        readings = cohort(*study, role, PROBE_BATCHES * bases, *read)
        per_batch, count = (time.perf_counter() - start) / PROBE_BATCHES, -(-sizes[planned] // bases)
        rows.append(dict(
            workload=f"{name}_BATCH", group=group, probe_role=role, probe_batches=PROBE_BATCHES,
            probe_bases=PROBE_BATCHES * bases, bases_per_batch=bases, fitted_paths_per_base=paths,
            seconds_per_batch=per_batch, planned_bases=sizes[planned], planned_batches=count,
            planned_fitted_paths=sizes[planned] * paths, workload_projected_seconds=per_batch * count))
        return readings

    null_readings(*study, PROBE_NULL, BATCH_PATHS, maxima)
    schedules, signed = len(cells), 2 * len(TARGETS)
    cal = probe("NULL_ROLE", "CAL", "n_cal", schedules, null_readings, PROBE_NULL, BATCH_PATHS, maxima)
    read = reader(bank_cuts(cal))
    probe("NULL_ROLE", "HOLD", "n_hold", schedules, null_readings, PROBE_NULL, BATCH_PATHS, read)
    probe("ALT_ROLE", "ALT", "n_alt", signed * schedules, alt_hits, PROBE_ALT, BATCH_PATHS // 2, read)
    probe("ALT_ROLE", "INFORMATION", "n_alt", (signed + 1) * schedules, alt_information, PROBE_ALT, BATCH_PATHS // 2)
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
    """Call save(name, rows) as tables complete: DEV gate, CAL, HOLD, ALT outcomes, then the truth diagnostic."""
    if ceiling is None and not profile_only:
        raise ValueError("a full pilot needs an explicit ceiling in seconds")
    source = make_source(seed, K20)
    study = source, fit_operators(source.fit), study_cells()
    profile = profile_rows(*study, sizes, begun, ceiling)
    save("PROFILE", profile)
    if profile_only:
        return "PROFILE_ONLY"
    if profile[0]["gate"] == OVER:
        return OVER
    cal = null_readings(*study, "CAL", sizes["n_cal"], maxima)
    cuts = bank_cuts(cal)
    save("CAL", cal_rows(cuts, cal, sizes))
    read = reader(cuts)
    hold = null_readings(*study, "HOLD", sizes["n_hold"], read)
    risk = hold_rows(cuts, hold, sizes)
    save("HOLD", risk)
    hits = alt_hits(*study, "ALT", sizes["n_alt"], read)
    power = outcome_rows(cuts, hits, risk, sizes)
    save("OUTCOMES", power)
    save("PAIRED", paired_rows(hold, hits, risk, power, sizes))
    save("INFORMATION", information_rows(alt_information(*study, "ALT", sizes["n_alt"])))
    return "COMPLETE"


def design_record(seed, cells, sizes, ceiling, profile_only):
    """JSON-ready plan of one run, written before any path is drawn."""
    base = schur_design(seed, cells, sizes, ceiling, profile_only)
    inherited = (
        "width", "sizes", "batch_paths", "numpy", "invocation", "data", "cohorts", "fit", "schedules", "clock", "loss")
    roots = {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS} for role in KEY_ROLES}
    distinct = {text for group in roots.values() for text in group.values()}
    definitions = {target: base["targets"]["definitions"][target] for target in TARGETS}
    default = seed == SEED and dict(sizes) == dict(SIZES)
    newest, oldest = LAG + 1, LAG + PREFIX_DAYS
    return dict(
        {name: base[name] for name in inherited}, stage="IA_DEC27_C06_LAGGED_SCHUR", seed=seed,
        design_profile="PRESPECIFIED" if default else "CUSTOM",
        keys=dict(base["keys"], roots=roots, all_roots_distinct=len(distinct) == len(KEY_ROLES) * len(STREAMS)),
        targets=dict(base["targets"], definitions=definitions),
        score=dict(
            base["score"], lagged=f"LEDOIT_WOLF REGRESSION OF DAYS t - {oldest}..t - {newest}, SCORED ON ROW t",
            lagged_bank="THE ROLLING BANK WITH ONLY ITS CONDITIONAL MEMBER REPLACED"),
        lag=dict(
            days=LAG, selection="PREDECLARED; NO OTHER LAG IS RUN", first_own_window_day=dict(FIRST_OWN_DAY),
            fallback=f"DAYS {SCORE_START}..{SCORE_START + LAG - 1} USE THE FIXED DAYS 1..{PREFIX_DAYS} STATE",
            first_fit_with_a_shifted_row={ROLLING: ONSET + 1, LAGGED: ONSET + newest},
            first_fit_with_only_shifted_rows={ROLLING: ONSET + PREFIX_DAYS, LAGGED: ONSET + oldest}),
        arms={bank: labels(bank) for bank in BANKS}, contrasts={name: list(pair) for name, pair in CONTRASTS.items()},
        calibration=dict(
            levels={str(alpha): name for alpha, name in LEVELS.items()}, scope=STRATA, decision=DECISION,
            rule="PER COMPLETE BANK AND ALPHA, THE LARGEST SCHEDULE CUTOFF; K = CEIL((N + 1)(1 - ALPHA))",
            ties="EQUALITY IS NO ALARM; EVERY SCHEDULE WHOSE CUTOFF EQUALS THE COMPOSITE IS NAMED"),
        profile=dict(
            roles=(PROBE_NULL, PROBE_ALT), probe_batches=PROBE_BATCHES, warmup="ONE DEV_NULL BATCH",
            cutoffs="DEV_NULL CUTOFFS ONLY EXERCISE THE HIT READER AND ARE DISCARDED",
            gate="A FULL RUN STOPS BEFORE CAL IF ELAPSED PLUS ALL PROJECTED WORKLOADS EXCEED MAX_SECONDS",
            omitted="TABLE WRITING IS NOT PROJECTED"),
        information=dict(
            base["information"], coefficient_error=ERROR_NORM,
            time=f"DAILY NORMS AVERAGED OVER DAYS {ONSET}..{USEFUL_LAST}, THEN OVER BOTH SIGNS OF A BASE",
            fallback="FALLBACK DAYS INSIDE THE WINDOW ARE COUNTED IN EACH ROW",
            isolation="A SEPARATE PASS REDRAWS THE KEYED ALT ROWS AFTER OUTCOMES ARE SAVED AND FORMS NO BANK OR ALARM"),
        uncertainty=base["uncertainty"],
        reading="COMMON NOMINAL ALPHA IS NOT MATCHED RISK; EVERY CONTRAST CARRIES ITS OBSERVED HOLD RISK DIFFERENCE",
        order="DESIGN, PROFILE, CAL, HOLD, OUTCOMES, PAIRED, INFORMATION")


def main(argv=None):
    """Command-line entry point: write the plan and the DEV profile, then the five pilot tables if the gate passes."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="IA-C06 lagged Schur adaptation at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--profile-only", action="store_true", help="time the DEV roles and stop before CAL")
    parser.add_argument("--max-seconds", type=float, help="ceiling on elapsed plus projected; required by a full run")
    args = parser.parse_args(argv)
    sizes, ceiling = {name: getattr(args, name) for name in SIZES}, args.max_seconds
    used = (P0_SEED, C1_SEED, I15_SEED, SCHUR_SEED, C05_SEED)
    if args.output.exists():
        parser.error("--output must be a new directory")
    if args.seed < 0 or args.seed in used or min(sizes.values()) < 2:
        parser.error("need a seed >= 0 unused by P0, C1, I15, SCHUR and C05, and at least two bases per cohort")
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
