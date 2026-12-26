"""December 26 IA-SCHUR: fixed and rolling covariance conditioning of the market score around scale steps at K20."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i15 import SEED as I15_SEED
from experiments.dec26_ia_i15 import (
    PREFIX_DAYS, RESIDUAL, deployed_information, fit_prefix, gaussian_information, market_coordinates, schur,
    schur_row)
from experiments.ia_day_design import CLEAN as UNSCALED
from experiments.ia_day_design import SEED as P0_SEED
from experiments.ia_day_design import (
    ALT_ROLES, K20, RAW_FIXED, STREAMS, STRONG_J, Cell, Nuisance, Observed, describe, make_source, read_only, realize,
    root_seed)
from experiments.ia_day_joint import INPUTS, market_delta, member_paths, null_cohort
from experiments.ia_day_joint import SEED as C1_SEED
from experiments.ia_day_joint import TARGETS as I15_TARGETS
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import FIT_DAYS, SUPPORT, first_hits, unit_targets
from experiments.pca_joint_channel_run import PC1_AMPLITUDE, pc1_pair
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, PROBE, PROBE_BATCHES, PAIR_TOLERANCE = 2026122621, "DEV_NULL", 4, 1e-9
SIZES = MappingProxyType(dict(n_cal=2048, n_hold=4096, n_alt=256))
COHORTS = MappingProxyType({
    "CAL": ("CAL_NULL", "n_cal"), "HOLD": ("HOLD_FINAL", "n_hold"), "ALT": ("ALT_FINAL", "n_alt")})
KEY_ROLES, SOURCE = ("FRAME", "FIT", PROBE, *COHORTS), "SYNTHETIC_GAUSSIAN"
LEVELS = MappingProxyType({0.05: "PRIMARY", 0.025: "SECONDARY"})
CLEAN, START, BEFORE, AFTER = "CLEAN", "START", "BEFORE", "AFTER"
SCHEDULES = MappingProxyType({
    CLEAN: UNSCALED, START: Nuisance("QUARTER", 2.0, 1), BEFORE: Nuisance("QUARTER", 2.0, 96),
    AFTER: Nuisance("QUARTER", 2.0, 158)})
STRATA, NO_SHIFT, TARGETS = tuple(SCHEDULES), "NO_SHIFT", (*I15_TARGETS, "MIXED")
MARGINAL, FIXED, ROLLING = "MARGINAL", "CONDITIONAL_FIXED", "CONDITIONAL_ROLLING"
ARMS = MappingProxyType({
    "MARKET_MARGINAL": (MARGINAL,), "MARKET_CONDITIONAL_FIXED": (FIXED,), "MARKET_CONDITIONAL_ROLLING": (ROLLING,),
    "BANK_MARGINAL": (MARGINAL, RESIDUAL), "BANK_JOINT_FIXED": (MARGINAL, FIXED, RESIDUAL),
    "BANK_JOINT_ROLLING": (MARGINAL, ROLLING, RESIDUAL)})
CONTRASTS = MappingProxyType({
    "PRICE_OF_FIXED_CONDITIONAL": ("BANK_JOINT_FIXED", "BANK_MARGINAL"),
    "PRICE_OF_ROLLING_CONDITIONAL": ("BANK_JOINT_ROLLING", "BANK_MARGINAL"),
    "BANK_ROLLING_MINUS_FIXED": ("BANK_JOINT_ROLLING", "BANK_JOINT_FIXED"),
    "MARKET_ROLLING_MINUS_FIXED": ("MARKET_CONDITIONAL_ROLLING", "MARKET_CONDITIONAL_FIXED")})
HISTORY, INFORMATION = "ALT_UNSHIFTED_ROLLING", "ALT_INFORMATION"
SUITES = (ROLLING, RESIDUAL, HISTORY, INFORMATION)
CHAIN = ("j_full", "j_residual", "j_market_marginal", "j_market_given_residual")
TRUTH_VIEW = ("TRUE_CHAIN_RULE", "NO_HISTORY")
FIXED_VIEW = ("DEPLOYED_FIXED_DIRECTION", "DAYS_1_TO_64")
SHIFTED_VIEW = ("DEPLOYED_ROLLING_DIRECTION", "OBSERVED_SHIFTED_ROWS")
UNSHIFTED_VIEW = ("DEPLOYED_ROLLING_DIRECTION", "SAME_ROWS_WITHOUT_THE_SHIFT")
CHANGE_VIEW = ("ROLLING_SELF_ATTENUATION", "SHIFTED_MINUS_UNSHIFTED")
OFFLINE_USE = "GENERATOR_SIDE_DIAGNOSTIC_NOT_DETECTOR_POWER"
EPOCH_ALARM, PREALARM, UNMATCHED = "EPOCH_ALARM", "PREALARM", "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"
NO_CEILING, WITHIN, OVER = "NO_CEILING", "WITHIN_CEILING", "OVER_CEILING"


@dataclass(frozen=True)
class RollingFit:
    """Regressions of days 65..H on their own 64 earlier rows: beta (B, H - 64, K - 1), conditional (B, H - 64)."""
    beta: np.ndarray
    conditional: np.ndarray


def strata_cells():
    """{schedule: raw-fixed K20 cell} at one clean-covariance J; no schedule enters the noise or support keys."""
    return MappingProxyType({
        name: Cell(f"K{K20}_STRONG_{name}_RAW", K20, STRONG_J, RAW_FIXED, nuisance)
        for name, nuisance in SCHEDULES.items()})


def window_covariances(rows):
    """(H - 64, K, K) ledoit_wolf covariances of days t - 64..t - 1 of one (H, K) path, for each day t = 65..H."""
    windows = np.lib.stride_tricks.sliding_window_view(rows, PREFIX_DAYS, axis=0)[:-1]
    centered, width = windows - windows.mean(axis=2, keepdims=True), rows.shape[1]
    sample = centered @ centered.transpose(0, 2, 1) / PREFIX_DAYS
    target = (np.trace(sample, axis1=1, axis2=2) / width)[:, None, None] * np.eye(width)
    distance = np.sum((sample - target) ** 2, axis=(1, 2))
    fourth = np.sum(np.sum(centered ** 2, axis=1) ** 2, axis=1) / PREFIX_DAYS
    noise = (fourth - np.sum(sample ** 2, axis=(1, 2))) / PREFIX_DAYS
    shrinkage = np.zeros(len(sample))
    np.divide(np.minimum(noise, distance), distance, out=shrinkage, where=distance > 0.0)
    weight = shrinkage[:, None, None]
    return (1.0 - weight) * sample + weight * target


def fit_rolling(centered):
    """RollingFit of (B, H, K) rows about their frozen prefix mean; day t never reads itself or a later row."""
    if centered.shape[1] <= PREFIX_DAYS or not np.isfinite(centered).all():
        raise ValueError(f"need more than {PREFIX_DAYS} finite rows per path")
    beta, _, conditional = map(np.stack, zip(*(schur(window_covariances(rows)) for rows in centered)))
    return RollingFit(beta, conditional)


def rolling_market(centered, rolling):
    """(B, H, 1) innovations over their rolling Schur SD about the frozen prefix mean; days 1..64 are zero."""
    scored, values = centered[:, PREFIX_DAYS:], np.zeros((*centered.shape[:2], 1))
    innovation = scored[..., 0] - np.sum(scored[..., 1:] * rolling.beta, axis=-1)
    values[:, PREFIX_DAYS:, 0] = innovation / np.sqrt(rolling.conditional)
    return values


def arm_paths(operators, observed, role, ledger):
    """({arm: (paths, LENGTH) path}, PrefixFit, RollingFit) from observed rows and the frozen FIT alone."""
    rows = INPUTS["RAW"](operators, observed.rows)
    fixed = fit_prefix(rows)
    components = dict(zip((MARGINAL, FIXED), map(pc1_pair, market_coordinates(rows, fixed).values())))
    with timed(ledger, rows.shape[2], role, ROLLING, len(rows)):
        centered = rows - fixed.mean[:, None]
        rolling = fit_rolling(centered)
        components[ROLLING] = pc1_pair(rolling_market(centered, rolling))
    components[RESIDUAL] = member_paths(operators, observed, role, ledger, members=(RESIDUAL,))[RESIDUAL]
    paths = {arm: np.maximum.reduce([components[name] for name in names]) for arm, names in ARMS.items()}
    return paths, fixed, rolling


def maxima(arm, path):
    """(paths,) maxima over the scored days of one arm."""
    return path_maxima(path)


def null_readings(source, operators, cells, role, n, read, ledger):
    """{(schedule, arm): read(arm, path), bases last} of one null role; every schedule shares every base."""
    def reduce(observed):
        return {(arm,): read(arm, path) for arm, path in arm_paths(operators, observed, role, ledger)[0].items()}

    return null_cohort(source, cells, role, n, reduce)


def check_pair(sigma, market, residual, j):
    """Raise unless both raw shifts (B, K) have J equal to j and are orthogonal under the population precision."""
    pair = np.stack([market, residual])
    solved = np.linalg.solve(sigma, pair.transpose(0, 2, 1))
    gram = 0.5 * np.einsum("sbk,tkb->bst", pair, solved)
    gap = np.abs(gram - j * np.eye(2)).max() / j
    if not gap <= PAIR_TOLERANCE:
        raise ValueError(f"market and residual shifts miss equal orthogonal J by a relative {gap:.3g}")


def target_shifts(source, cell, role, bases):
    """{target: (B, K) raw shift}: the I15 market and residual pair of each base and its equal-J mixture."""
    key = root_seed(source.seed, source.width, role, "TARGET")
    market = market_delta(source, cell, bases)
    residual = math.sqrt(cell.j) * unit_targets(key, source.population, "RESIDUAL", bases)
    check_pair(source.population.sigma, market, residual, cell.j)
    return dict(zip(TARGETS, (market, residual, (market + residual) / math.sqrt(2.0))))


def unshifted_rows(source, cell, role, bases):
    """((B, LENGTH, K) canonical rows before any shift, Truth) of keyed bases in an ALT or null role."""
    observed, truth = realize(source, cell, role, bases)
    rows = observed.rows[:len(bases)].copy()
    rows[:, ONSET - 1:] -= (truth.delta / source.fit.scale)[:, None]
    return rows, truth


def signed_paths(source, rows, delta):
    """Observed plus then minus paths: one raw shift (B, K) added from day 126 after the nuisance scale."""
    change, both = delta / source.fit.scale, np.concatenate([rows, rows])
    both[:, ONSET - 1:] += np.concatenate([change, -change])[:, None]
    return Observed(read_only(both), source.fit)


def true_pieces(A, sigma, scale):
    """[(slice of days 126..250, true (B, K, K) covariance of A x)] wherever the scales (B, LENGTH, K) are constant."""
    window, pieces = scale[:, ONSET - 1:USEFUL_LAST], []
    changes = np.flatnonzero((window[:, 1:] != window[:, :-1]).any(axis=(0, 2))) + 1
    edges = [0, *changes.tolist(), window.shape[1]]
    for first, stop in zip(edges[:-1], edges[1:]):
        scaled = A * window[:, first, None]
        pieces.append((slice(first, stop), scaled @ sigma @ scaled.transpose(0, 2, 1)))
    return pieces


def chain_rule(shift, pieces):
    """{quantity: (B,)} exact J sums over days 126..250 of projected shifts (B, K), and the largest daily split gap."""
    daily = [(days.stop - days.start, gaussian_information(covariance, shift)) for days, covariance in pieces]
    terms = {f"path_{name}": sum(count * item[name] for count, item in daily) for name in CHAIN}
    terms["schur_relative_gap"] = np.max([item["schur_relative_gap"] for _, item in daily], axis=0)
    return terms


def direction_terms(shift, beta, conditional, pieces):
    """{quantity: (P,)} of M - R' beta_t over days 126..250 for shifts (P, K) and daily beta (P, days, K - 1)."""
    carried = np.einsum("pk,pdk->pd", shift[:, 1:], beta)
    size, gross = np.abs(shift[:, :1] - carried), np.abs(shift[:, :1]) + np.abs(carried)
    information = np.empty_like(size)
    for days, covariance in pieces:
        count = days.stop - days.start
        information[:, days] = deployed_information(
            np.repeat(covariance, count, axis=0), np.repeat(shift, count, axis=0),
            beta[:, days].reshape(-1, beta.shape[2])).reshape(-1, count)
    return dict(
        path_j=information.sum(axis=1), mean_abs_projected_shift=size.mean(axis=1),
        mean_abs_standardized_shift=(size / np.sqrt(conditional)).mean(axis=1),
        uncancelled_share=size.sum(axis=1) / gross.sum(axis=1))


def information_terms(delta, A, pieces, fixed, rolling, history):
    """{view: {quantity: (B,)}} of one raw shift (B, K), signs averaged; reads generator truth and feeds no score."""
    shift, count = delta @ A.T, USEFUL_LAST - ONSET + 1
    signed, days = np.concatenate([shift, -shift]), slice(ONSET - SCORE_START, USEFUL_LAST + 1 - SCORE_START)
    doubled = [(piece, np.tile(covariance, (2, 1, 1))) for piece, covariance in pieces]
    views = {
        FIXED_VIEW: [np.repeat(values[:, None], count, axis=1) for values in (fixed.beta, fixed.conditional)],
        SHIFTED_VIEW: [values[:, days] for values in (rolling.beta, rolling.conditional)],
        UNSHIFTED_VIEW: [
            np.concatenate([values, values])[:, days] for values in (history.beta, history.conditional)]}
    terms = {view: {name: values.reshape(2, -1).mean(axis=0)
                    for name, values in direction_terms(signed, *fit, doubled).items()}
             for view, fit in views.items()}
    terms[CHANGE_VIEW] = {
        name: values - terms[UNSHIFTED_VIEW][name] for name, values in terms[SHIFTED_VIEW].items()}
    return {TRUTH_VIEW: chain_rule(shift, pieces), **terms}


def alt_cohort(source, operators, cells, role, n, read, ledger):
    """({(target, schedule, arm): read values (rows, 2 signs, n)}, {(target, schedule, view): {quantity: (n,)}})."""
    hits, terms, A = {}, {}, operators.fitted["G0"].whitener / source.fit.scale
    for start, (stratum, cell) in product(range(0, n, BATCH_PATHS // 2), cells.items()):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        quiet, truth = unshifted_rows(source, cell, role, bases)
        with timed(ledger, source.width, role, HISTORY, len(bases)):
            rows = INPUTS["RAW"](operators, quiet)
            history = fit_rolling(rows - fit_prefix(rows).mean[:, None])
        pieces = true_pieces(A, source.population.sigma, truth.scale)
        for target, delta in target_shifts(source, cell, role, bases).items():
            injected = delta if role in ALT_ROLES else np.zeros_like(delta)
            paths, fixed, rolling = arm_paths(operators, signed_paths(source, quiet, injected), role, ledger)
            for arm, path in paths.items():
                values = read(arm, path).reshape(-1, 2, len(bases))
                hits.setdefault((target, stratum, arm), []).append(values)
            with timed(ledger, source.width, role, INFORMATION, len(bases)):
                views = information_terms(delta, A, pieces, fixed, rolling, history)
            for view, group in views.items():
                for name, values in group.items():
                    terms.setdefault((target, stratum, view), {}).setdefault(name, []).append(values)
    return joined(hits), {key: joined(group) for key, group in terms.items()}


def study_cuts(cal):
    """{arm: cut records at 2.5% and 5%}: the largest strict cutoff over the four schedules; the 1% record is dropped."""
    cuts = {arm: calibrate({stratum: cal[stratum, arm] for stratum in STRATA}) for arm in ARMS}
    return MappingProxyType({
        arm: tuple(record for record in records if record["nominal_alpha"] in LEVELS)
        for arm, records in cuts.items()})


def labels(arm):
    """Identity columns of one arm with the components under its single maximum."""
    return dict(arm=arm, channel=arm.split("_")[0], components="+".join(ARMS[arm]))


def cohort_columns(role, actual, sizes):
    """Source, cohort name and planned beside actual base counts of one row."""
    name, size = COHORTS[role]
    return dict(source=SOURCE, cohort=name, planned_bases=sizes[size], actual_bases=actual)


def cut_columns(record):
    """Level, cutoff and attainability columns of one cut record."""
    return dict(alpha_role=LEVELS[record["nominal_alpha"]], **{name: record[name] for name in CUT})


def by_cell(rows):
    """{(target, schedule, arm, alpha): row} of HOLD or ALT rows."""
    return {(row["target"], row["stratum"], row["arm"], row["nominal_alpha"]): row for row in rows}


def calibration_rows(cuts, cal, sizes):
    """One CAL row per arm and alpha: the composite cutoff, all four schedule cutoffs and the CAL maxima above it."""
    return [dict(
        **cohort_columns("CAL", record["n_cal"], sizes), **labels(arm), alpha_role=LEVELS[record["nominal_alpha"]],
        **record, **{f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0]
                     for stratum in STRATA}) for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold, sizes):
    """One HOLD row per arm, alpha and schedule: attained epoch risk, Wilson bounds and first-hit classes."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in STRATA:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **cohort_columns("HOLD", n, sizes), target=NO_SHIFT, stratum=stratum, **labels(arm),
                **cut_columns(record), events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                risk_minus_nominal=events / n - record["nominal_alpha"], **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def alt_values(days):
    """{outcome: (n,)} of ALT hit days (2, n), signs averaged first; PREALARM is a first hit on days 65..125."""
    return {**base_outcomes(days), PREALARM: (endpoint(days)[0] == "PRE_ONSET").mean(axis=0)}


def outcome_rows(cuts, hits, risk, sizes):
    """One ALT row per target, schedule, arm and alpha beside its HOLD risk; intervals are over independent bases."""
    held, rows = by_cell(risk), []
    for (target, stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[arm], blocks):
            null = held[NO_SHIFT, stratum, arm, record["nominal_alpha"]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **cohort_columns("ALT", days.shape[1], sizes), target=target, stratum=stratum, **labels(arm),
                **cut_columns(record), clean_daily_j=STRONG_J, hold_risk=null["risk"],
                hold_wilson_lower=null["wilson_lower"], hold_wilson_upper=null["wilson_upper"],
                max_stratum_hold_risk=null["max_stratum_risk"],
                hold_useful_window_share=null["count_useful"] / null["actual_bases"], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{stat}": value for outcome, values in alt_values(days).items()
                   for stat, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hold, hits, risk, power, sizes):
    """Per-base arm-minus-reference HOLD alarm and ALT outcome differences at one nominal alpha, signs averaged."""
    table, rows = by_cell([*risk, *power]), []
    levels = [record["nominal_alpha"] for record in cuts["BANK_MARGINAL"]]
    for (contrast, pair), target, stratum, (m, alpha) in product(
            CONTRASTS.items(), (NO_SHIFT, *TARGETS), STRATA, enumerate(levels)):
        if target == NO_SHIFT:
            role, sides = "HOLD", [{EPOCH_ALARM: (hold[stratum, arm][m] > 0).astype(float)} for arm in pair]
        else:
            role, sides = "ALT", [alt_values(hits[target, stratum, arm][m]) for arm in pair]
        beside = {}
        for side, arm in zip(("arm", "reference"), pair):
            null, cell = (table[name, stratum, arm, alpha] for name in (NO_SHIFT, target))
            beside.update({
                f"{side}_cutoff": cell["cutoff"], f"{side}_attainable": cell["attainable"],
                f"{side}_hold_risk": null["risk"], f"{side}_count_early": cell["count_early"],
                f"{side}_mean_delay_given_useful": cell.get("mean_delay_given_useful", math.nan)})
        for outcome, values in sides[0].items():
            change = values - sides[1][outcome]
            rows.append(dict(
                **cohort_columns(role, len(change), sizes), contrast=contrast, arm=pair[0], reference_arm=pair[1],
                target=target, stratum=stratum, alpha_role=LEVELS[alpha], nominal_alpha=alpha, outcome=outcome,
                n_nonzero=int(np.count_nonzero(change)), **mean_interval(change), **beside, comparison=UNMATCHED,
                status="EXPLORATORY"))
    return rows


def information_rows(terms):
    """One offline row per target, schedule, view and quantity with its mean, range and 95% bounds over bases."""
    rows = []
    for (target, stratum, (reading, history)), group in terms.items():
        for name, values in group.items():
            bounds = mean_interval(values)
            rows.append(dict(
                source=SOURCE, **schur_row(reading, TRUTH_ACCESS, COHORTS["ALT"][0], target, stratum, name, values),
                value_lower=bounds["lower"], value_upper=bounds["upper"], history=history, first_day=ONSET,
                last_day=USEFUL_LAST, use=OFFLINE_USE))
    return rows


def profile_rows(source, operators, cells, sizes, begun, ceiling):
    """One row per workload: DEV_NULL seconds per batch with its parts, and the projected seconds of the plan."""
    workloads = {
        "NULL_ROLE_BATCH": (null_readings, BATCH_PATHS, 1, ("n_cal", "n_hold")),
        "ALT_ROLE_BATCH": (alt_cohort, BATCH_PATHS // 2, 2 * len(TARGETS), ("n_alt",))}
    rows = []
    for name, (cohort, bases, copies, planned) in workloads.items():
        marks = [time.perf_counter()]
        for batches in (1, PROBE_BATCHES):
            ledger = []
            cohort(source, operators, cells, PROBE, batches * bases, maxima, ledger)
            marks.append(time.perf_counter())
        per_batch, count = (marks[2] - marks[1]) / PROBE_BATCHES, sum(-(-sizes[size] // bases) for size in planned)
        parts = {suite: sum(item["seconds"] for item in ledger if item["suite"] == suite) for suite in SUITES}
        rows.append(dict(
            workload=name, probe_role=PROBE, probe_batches=PROBE_BATCHES, bases_per_batch=bases,
            scored_paths_per_batch=bases * copies * len(STRATA), warmup_seconds=marks[1] - marks[0],
            probe_seconds=marks[2] - marks[1], seconds_per_batch=per_batch,
            **{f"{suite.lower()}_seconds_per_batch": seconds / PROBE_BATCHES for suite, seconds in parts.items()},
            planned_batches=count, planned_scored_paths=sum(sizes[size] for size in planned) * copies * len(STRATA),
            workload_projected_seconds=per_batch * count))
    elapsed = time.perf_counter() - begun
    projected = elapsed + sum(row["workload_projected_seconds"] for row in rows)
    gate = NO_CEILING if ceiling is None else WITHIN if projected <= ceiling else OVER
    common = dict(elapsed_seconds=elapsed, projected_seconds=projected, max_seconds=ceiling, gate=gate)
    return [dict(row, **common) for row in rows]


def run_study(seed, save, sizes, ceiling=None, profile_only=False):
    """Call save(name, rows) as tables complete: gate, cutoffs, HOLD risk, then ALT; return the final status."""
    if ceiling is None and not profile_only:
        raise ValueError("a full study needs an explicit ceiling in seconds")
    begun = time.perf_counter()
    source, cells = make_source(seed, K20), strata_cells()
    operators = fit_operators(source.fit)
    profile = profile_rows(source, operators, cells, sizes, begun, ceiling)
    save("PROFILE", profile)
    if profile[0]["gate"] == OVER:
        return OVER
    if profile_only:
        return "PROFILE_ONLY"
    study = source, operators, cells
    cal = null_readings(*study, "CAL", sizes["n_cal"], maxima, [])
    cuts = study_cuts(cal)
    save("CALIBRATION", calibration_rows(cuts, cal, sizes))

    def read(arm, path):
        return first_hits(path, cuts[arm])

    hold = null_readings(*study, "HOLD", sizes["n_hold"], read, [])
    risk = hold_rows(cuts, hold, sizes)
    save("HOLD", risk)
    hits, terms = alt_cohort(*study, "ALT", sizes["n_alt"], read, [])
    power = outcome_rows(cuts, hits, risk, sizes)
    save("INFORMATION", information_rows(terms))
    save("OUTCOMES", power)
    save("PAIRED", paired_rows(cuts, hold, hits, risk, power, sizes))
    return "COMPLETE"


def design_record(seed, cells, sizes, ceiling, profile_only):
    """JSON-ready plan of one run, written before any path is drawn."""
    base, (market, residual, mixed) = describe(seed, tuple(cells.values())), TARGETS
    roots = {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS} for role in KEY_ROLES}
    distinct = {text for group in roots.values() for text in group.values()}
    default = seed == SEED and dict(sizes) == dict(SIZES)
    return dict(
        stage="IA_DEC26_SCHUR_COVARIANCE_PREFIX_BOUNDARY", seed=seed, width=K20, sizes=dict(sizes),
        design_profile="PRESPECIFIED" if default else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        invocation=dict(mode="PROFILE_ONLY" if profile_only else "FULL", max_seconds=ceiling), data=base["data"],
        cohorts={name: dict(key_role=role, planned_bases=sizes[size], scope="PER SCHEDULE ON COMMON BASES")
                 for role, (name, size) in COHORTS.items()},
        keys=dict(
            roots=roots, all_roots_distinct=len(distinct) == len(KEY_ROLES) * len(STREAMS), rule=base["key"],
            namespace=base["namespace"], codes=base["codes"],
            pairing="ARM, SCHEDULE, TARGET AND SIGN ARE ABSENT FROM EVERY KEY; BOTH ALT SIGNS ARE ONE BASE"),
        fit=dict(days=FIT_DAYS, draws="ONE CLEAN PRE-MONITOR FIT, INDEPENDENT OF EVERY BASE AND NEVER UPDATED"),
        schedules=dict(
            cells=dict(zip(cells, base["cells"])), access="NEVER GIVEN TO AN ARM",
            step=f"RAW SD TIMES 2 FROM THE START DAY THROUGH DAY {LENGTH} ON ONE KEYED QUARTER OF COORDINATES"),
        targets=dict(
            first_shift_day=ONSET, clean_daily_j=STRONG_J, order="ADDED AFTER THE NUISANCE SCALE, NEVER RESCALED",
            definitions={
                market: "FIRST POPULATION EIGENVECTOR", residual: f"{SUPPORT} KEYED RESIDUAL EIGENVECTORS PER BASE",
                mixed: f"({market} + {residual}) / SQRT(2), THE SAME BASE"},
            check=f"EQUAL J AND ZERO PRECISION INNER PRODUCT WITHIN A RELATIVE {PAIR_TOLERANCE:g}, ELSE RAISE"),
        score=dict(
            access="CANONICAL RAW ROWS AND THE FROZEN FIT; NO SCHEDULE, SCALE, ONSET, TARGET OR TRUE COVARIANCE",
            center="STATIC_G0 COLUMN MEANS OF DAYS 1..64 IN EVERY MARKET SCORE, NEVER UPDATED",
            fixed="I15 LEDOIT_WOLF REGRESSION OF DAYS 1..64",
            rolling=f"LEDOIT_WOLF REGRESSION OF THE {PREFIX_DAYS} ROWS BEFORE EACH DAY; SAME ESTIMATE AT DAY 65",
            market=f"TWO-SIGN PAGE PAIR AT FIXED AMPLITUDE {PC1_AMPLITUDE:.6f}",
            residual="I15 LR_JS PATH ON THE OTHER AXES, COMPUTED ONCE AND SHARED BY EVERY BANK",
            bank="MAXIMUM OF THE COMPONENT PATHS", invalid="RAISE ON NON-FINITE ROWS OR NONPOSITIVE SCHUR VARIANCE"),
        arms={arm: labels(arm) for arm in ARMS},
        contrasts={name: " MINUS ".join(pair) for name, pair in CONTRASTS.items()},
        clock=dict(base["clock"], hit="FIRST_STRICT_GT", onset_reset=False),
        loss=f"DAY - {ONSET - 1} ON DAYS {ONSET}..{USEFUL_LAST}, ELSE {LOSS_CAP}",
        calibration=dict(
            levels={str(alpha): name for alpha, name in LEVELS.items()}, cohort="CAL_NULL", n_cal=sizes["n_cal"],
            rule="K = CEIL((N + 1)(1 - ALPHA)), K-TH SMALLEST MAXIMUM OF DAYS 65..375, ALARM IF SCORE > CUTOFF",
            scope="PER ARM AND ALPHA, THE LARGEST OF THE FOUR SCHEDULE CUTOFFS; ONE CUTOFF AFTER EACH BANK MAXIMUM",
            omitted="THE 1% RECORD OF THE SHARED HELPER IS DROPPED BEFORE HOLD",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        profile=dict(
            role=PROBE, probe_batches=PROBE_BATCHES, warmup_batches=1, parts=SUITES,
            rehearsal="THE ALT CODE RUNS ON UNSHIFTED DEV_NULL ROWS WITH DEV_NULL TARGET KEYS; SCORES ARE DISCARDED",
            gate="A FULL RUN STOPS BEFORE CAL IF ELAPSED PLUS PLANNED SECONDS EXCEED MAX_SECONDS"),
        information=dict(
            access=TRUTH_ACCESS, first_day=ONSET, last_day=USEFUL_LAST, use=OFFLINE_USE,
            chain_rule="J_FULL = J_R + J_M_GIVEN_R PER DAY UNDER THE TRUE D_T SIGMA D_T, SUMMED OVER DAYS",
            direction="J OF M - R' BETA_T UNDER THE TRUE COVARIANCE OF DAY T; NOT J_M_GIVEN_R",
            unshifted="ROLLING BETA OF THE SAME ALT ROWS WITHOUT THE SHIFT; NEVER RETURNED TO A SCORE",
            uncancelled_share="SUM |D_M - BETA_T' D_R| / SUM (|D_M| + |BETA_T' D_R|); ONE MEANS NO CANCELLATION"),
        order="DESIGN, PROFILE, CAL_NULL, CALIBRATION, HOLD_FINAL, HOLD, ALT_FINAL, INFORMATION, OUTCOMES, PAIRED",
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE",
            paired="NORMAL 95 OVER BASES, POINTWISE",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading="EQUAL ALPHA IS NOT EQUAL ATTAINED RISK, AND SIMILAR HOLD COUNTS DO NOT SHOW RISK EQUIVALENCE",
        not_run=("ORACLE_ARM", "PER_COMPONENT_CUTOFFS", "K97", "OTHER_TARGETS", "OTHER_START_DAYS"))


def main(argv=None):
    """Command-line entry point: write the plan and the profile, then the five study tables if the gate passes."""
    parser = argparse.ArgumentParser(description="IA-SCHUR market conditioning around covariance steps at K20.")
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--profile-only", action="store_true", help="time DEV_NULL and stop before CAL_NULL")
    parser.add_argument("--max-seconds", type=float, help="ceiling of the projection; required by a full run")
    args = parser.parse_args(argv)
    sizes, root, ceiling = {name: getattr(args, name) for name in SIZES}, args.out_root, args.max_seconds
    if args.seed < 0 or args.seed in (P0_SEED, C1_SEED, I15_SEED) or min(sizes.values()) < 2:
        parser.error("need a seed >= 0 unused by P0, C1 and I15, and at least two bases per cohort")
    if ceiling is None and not args.profile_only:
        parser.error("a full run needs an explicit --max-seconds")
    if ceiling is not None and not (math.isfinite(ceiling) and ceiling > 0.0):
        parser.error("--max-seconds must be finite and positive")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error("--out-root must be a new or empty directory")
    root.mkdir(parents=True, exist_ok=True)
    record = design_record(args.seed, strata_cells(), sizes, ceiling, args.profile_only)
    (root / "DESIGN.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), root / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, save, sizes, ceiling, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == OVER)


if __name__ == "__main__":
    raise SystemExit(main())
