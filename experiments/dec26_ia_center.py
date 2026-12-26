"""IA-CENTER: fixed-direction centre corrections read through a two-sided mixture of complete capital paths."""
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
import scipy
from scipy.stats import norm

from experiments import dec26_ia_i09 as i09
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

SEED, NAMESPACE, N_FIT = 2026122622, 0x4943, 1024
SIZES = MappingProxyType(dict(n_dev=64, n_hold=4096, n_alt=512))
K, ALPHA, DELTA = i09.K, i09.ALPHA, i09.DELTA
LEVEL = i09.evidence_level(ALPHA, DELTA)
THRESHOLD = 1.0 / LEVEL
SOURCE_ROLES = MappingProxyType(dict(DEV_NULL="HOLD", DEV_ALT="ALT", HOLD="HOLD", ALT="ALT"))
ROLES = tuple(SOURCE_ROLES)
ARMS = KNOWN, UNCORRECTED, BALL, PROJECTED = (
    "KNOWN_CENTRE", "FIT_MEAN_UNCORRECTED", "FIT_MEAN_WHOLE_BALL", "FIT_MEAN_PROJECTED_INTERVAL")
READINGS = PLUS, MINUS, TWO_SIDED = "PLUS_CAPITAL", "MINUS_CAPITAL", "TWO_SIDED_MIXTURE"
CONTRASTS = ((PROJECTED, BALL), (PROJECTED, UNCORRECTED))
REFERENCE_MULTIPLIERS = MappingProxyType({BALL: 1.0478838, PROJECTED: 1.0201237})
ORACLE_ACCESS, FIT_ACCESS = "TRUE_CENTRE_ORACLE", "ONE_SHARED_FIT_MEAN_AND_KNOWN_COVARIANCE"
ACCESS = MappingProxyType({KNOWN: ORACLE_ACCESS, UNCORRECTED: FIT_ACCESS, BALL: FIT_ACCESS, PROJECTED: FIT_ACCESS})
GUARANTEES = MappingProxyType({
    KNOWN: ("VILLE_AT_THE_TRUE_CENTRE", LEVEL, LEVEL),
    UNCORRECTED: ("NO_THEORETICAL_GUARANTEE", None, None),
    BALL: ("VILLE_GIVEN_WHOLE_BALL_COVERAGE", LEVEL, ALPHA),
    PROJECTED: ("VILLE_GIVEN_PROJECTED_COVERAGE", LEVEL, ALPHA)})
RATE = ("events", "n", "estimate", "lower", "upper")
NO_BUDGET, WITHIN, OVER = "NO_BUDGET_GIVEN", "WITHIN_BUDGET", "OVER_BUDGET"


def projected_halfwidth(coefficient, covariance, delta, n_fit):
    """Half-width c with P(|a'(FIT mean - mu)| > c) = delta for a known covariance and an a fixed before FIT."""
    a = np.asarray(coefficient, dtype=float)
    return float(norm.ppf(1.0 - delta / 2.0) * math.sqrt(a @ covariance @ a / n_fit))


def corrections():
    """{arm: c} of the four arms; each factor is divided by 1 + c and both controls use c = 0."""
    radius = i09.confidence_radius(i09.SIGMA, DELTA, K, N_FIT)
    interval = projected_halfwidth(i09.COEFFICIENT, i09.SIGMA ** 2 * np.eye(K), DELTA, N_FIT)
    return {KNOWN: 0.0, UNCORRECTED: 0.0, BALL: radius * math.hypot(*i09.COEFFICIENT), PROJECTED: interval}


def constant_rows():
    """One row per arm with its multiplier, the quoted theory value and whether seven decimals reproduce it."""
    rows = []
    for arm, correction in corrections().items():
        quoted, multiplier = REFERENCE_MULTIPLIERS.get(arm, math.nan), 1.0 + correction
        check = "CONTROL" if arm not in REFERENCE_MULTIPLIERS else (
            "REPRODUCED" if abs(multiplier - quoted) <= 5e-8 else "MISMATCH")
        rows.append(dict(
            arm=arm, access=ACCESS[arm], guarantee=GUARANTEES[arm][0], n_fit=N_FIT, dimension=K, alpha=ALPHA,
            delta=DELTA, threshold=THRESHOLD, correction=correction, multiplier=multiplier,
            quoted_multiplier=quoted, check=check, log_penalty_per_active_day=math.log1p(correction)))
    return rows


def require_constants(rows):
    """Stop before any draw unless both quoted multipliers are reproduced."""
    failed = [row["arm"] for row in rows if row["check"] not in ("CONTROL", "REPRODUCED")]
    if failed:
        raise RuntimeError(f"quoted multipliers not reproduced: {', '.join(failed)}")


def capital_paths(log_factors):
    """{reading: (B, H) log capital}: the complete start mixture of each sign and their half-half mixture."""
    plus, minus = (i09.evidence_paths(log_factors[sign])[e0.MIXTURE] for sign in (PLUS, MINUS))
    return {PLUS: plus, MINUS: minus, TWO_SIDED: np.logaddexp(plus, minus) - math.log(2.0)}


def arm_paths(rows, fit_means):
    """{(arm, reading): (B, H) log capital} of the same raw rows (B, H, K) and FIT means (B, K) in every arm."""
    a, out = np.array(i09.COEFFICIENT), {}
    raw = {access: {PLUS: i09.log_factor(rows, centre, a, 0.0), MINUS: i09.log_factor(rows, centre, -a, 0.0)}
           for access, centre in ((ORACLE_ACCESS, i09.MU), (FIT_ACCESS, fit_means))}
    for arm, correction in corrections().items():
        factors = {sign: values - math.log1p(correction) for sign, values in raw[ACCESS[arm]].items()}
        out.update({(arm, reading): path for reading, path in capital_paths(factors).items()})
    return out


def first_days(rows, fit_means):
    """{(arm, reading): (B,) first one-based day at or above the common threshold, or -1}."""
    hits = {key: first_alarm(path, THRESHOLD) for key, path in arm_paths(rows, fit_means).items()}
    return {key: np.where(index < 0, -1, index + 1) for key, index in hits.items()}


def fit_coverage(fit_means):
    """{event: (B,) flags} of the whole-ball and projected coverage events of independent FIT means."""
    error = fit_means - np.array(i09.MU)
    return dict(
        ball=np.linalg.norm(error, axis=1) <= i09.confidence_radius(i09.SIGMA, DELTA, K, N_FIT),
        projection=np.abs(error @ np.array(i09.COEFFICIENT)) <= corrections()[PROJECTED])


def role_seed(seed, role):
    """128-bit root of one role; the I09 generator adds its stream and base key below this root."""
    words = np.random.SeedSequence([seed, NAMESPACE], spawn_key=(ROLES.index(role) + 1,)).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def cohort(seed, role, n):
    """({(arm, reading): (shifts, n) first days}, {event: (n,) FIT coverage}) over bounded batches of bases."""
    root, source, days, covered = role_seed(seed, role), SOURCE_ROLES[role], {}, {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        means = i09.draw_fit_means(root, source, bases, N_FIT)
        for event, inside in fit_coverage(means).items():
            covered.setdefault(event, []).append(inside)
        shifted = [first_days(rows, means) for rows in i09.draw_rows(root, source, bases)]
        for key in shifted[0]:
            days.setdefault(key, []).append(np.stack([values[key] for values in shifted]))
    return ({key: np.concatenate(values, axis=1) for key, values in days.items()},
            {event: np.concatenate(values) for event, values in covered.items()})


def profile_rows(seed, sizes, max_seconds):
    """Time both workloads on DEV keys, discard their readings and compare the projected cost with the budget."""
    rows = []
    for role, size in (("DEV_NULL", "n_hold"), ("DEV_ALT", "n_alt")):
        start = time.perf_counter()
        days, _ = cohort(seed, role, sizes["n_dev"])
        seconds = time.perf_counter() - start
        rows.append(dict(
            role=role, projected_role=SOURCE_ROLES[role], n_dev=sizes["n_dev"], batch_paths=BATCH_PATHS,
            paths_per_base=len(days[PROJECTED, TWO_SIDED]), seconds=seconds, seconds_per_base=seconds / sizes["n_dev"],
            planned_bases=sizes[size], projected_seconds=seconds / sizes["n_dev"] * sizes[size]))
    total = math.fsum(row["projected_seconds"] for row in rows)
    budget = math.nan if max_seconds is None else max_seconds
    gate = NO_BUDGET if max_seconds is None else WITHIN if total <= budget else OVER
    return [dict(row, total_projected_seconds=total, max_seconds=budget, gate=gate) for row in rows]


def labels(arm, reading):
    """Identity of one reading; the bounds are theory for the null and are absent for the uncorrected centre."""
    guarantee, given_covered, unconditional = GUARANTEES[arm]
    correction = corrections()[arm]
    return dict(
        arm=arm, reading=reading, reading_role="PRIMARY" if reading == TWO_SIDED else "DIAGNOSTIC",
        access=ACCESS[arm], correction=correction, multiplier=1.0 + correction, threshold=THRESHOLD,
        guarantee=guarantee, bound_given_covered_fit=given_covered, bound_unconditional=unconditional)


def coverage_columns(covered):
    """Unconditional rate of each FIT coverage event over every base of one role."""
    return {name: value for event, inside in covered.items()
            for name, value in i09.rate(f"{event}_coverage", inside.sum(), inside.size).items()}


def hold_rows(hold, covered):
    """One null row per reading: observed risk over all bases and over covered FITs, beside the theory bounds."""
    rows = []
    for (arm, reading), days in hold.items():
        crossed, conditional = days > 0, {}
        for event, inside in covered.items():
            conditional.update(i09.rate(f"observed_risk_given_{event}_covered", crossed[inside].sum(), inside.sum()))
        rows.append(dict(
            **labels(arm, reading), **i09.rate("observed_risk", crossed.sum(), days.size), **conditional,
            **coverage_columns(covered), **i09.rate("prealarm", (crossed & (days < ONSET)).sum(), days.size),
            **e0.class_counts(days)))
    return rows


def attained_risk(table):
    """{(arm, reading): observed HOLD risk count, denominator, estimate and Wilson limits}."""
    return {(row["arm"], row["reading"]): {name: row[f"observed_risk_{name}"] for name in RATE} for row in table}


def useful_delay(days):
    """Mean delay over useful hits only; undefined without one."""
    category, loss = endpoint(days)
    useful = category == "USEFUL"
    return float(loss[useful].mean()) if useful.any() else math.nan


def covered_outcomes(base, covered):
    """Sign-averaged ALT outcomes over the bases of each coverage event; undefined when no FIT is covered."""
    out = {}
    for event, inside in covered.items():
        out[f"{event}_covered_n_base"] = int(inside.sum())
        for outcome, values in base.items():
            interval = (mean_interval(values[inside]) if inside.any()
                        else dict.fromkeys(("estimate", "lower", "upper"), math.nan))
            out.update({f"{outcome.lower()}_given_{event}_covered_{name}": value for name, value in interval.items()})
    return out


def outcome_rows(alt, covered, risk):
    """One ALT row per reading: raw counts, sign columns and intervals over bases after averaging both signs."""
    rows = []
    for (arm, reading), days in alt.items():
        base, early = base_outcomes(days), (days[0] > 0) & (days[0] < ONSET)
        rows.append(dict(
            **labels(arm, reading), **{f"hold_risk_{name}": value for name, value in risk[arm, reading].items()},
            n_base=days.shape[1], n_paths=days.size, **e0.class_counts(days),
            **i09.rate("prealarm", early.sum(), early.size),
            **{f"{outcome.lower()}_{name}": value for outcome, values in base.items()
               for name, value in mean_interval(values).items()},
            mean_delay_given_useful=useful_delay(days), mean_delay_given_useful_plus=useful_delay(days[0]),
            mean_delay_given_useful_minus=useful_delay(days[1]), **i09.sign_columns(days),
            **coverage_columns(covered), **covered_outcomes(base, covered)))
    return rows


def paired_rows(hold, alt, risk):
    """Prespecified primary contrasts per base: HOLD crossings, then ALT outcomes averaged over both signs."""
    rows = []
    for (role, values, outcomes), (arm, reference) in product(
            (("HOLD", hold, e0.crossings), ("ALT", alt, base_outcomes)), CONTRASTS):
        left, right = (outcomes(values[name, TWO_SIDED]) for name in (arm, reference))
        for outcome in left:
            difference = left[outcome] - right[outcome]
            rows.append(dict(
                role=role, arm=arm, reference_arm=reference, reading=TWO_SIDED, outcome=outcome,
                n_base=difference.size, n_nonzero=int(np.count_nonzero(difference)), **mean_interval(difference),
                **{f"{side}_hold_risk_{name}": value for side, key in (("arm", arm), ("reference", reference))
                   for name, value in risk[key, TWO_SIDED].items()},
                arm_guarantee=GUARANTEES[arm][0], reference_guarantee=GUARANTEES[reference][0],
                equivalent_access=ACCESS[arm] == ACCESS[reference],
                comparison="COMMON_THRESHOLD_NOT_MATCHED_RISK", status="PRESPECIFIED"))
    return rows


def run_final_roles(seed, save, sizes):
    """Save HOLD before any ALT base is drawn, then the ALT outcomes and the paired contrasts."""
    values, covered = cohort(seed, "HOLD", sizes["n_hold"])
    hold = {key: days[0] for key, days in values.items()}
    table = hold_rows(hold, covered)
    save("HOLD", table)
    risk = attained_risk(table)
    alt, covered = cohort(seed, "ALT", sizes["n_alt"])
    save("OUTCOMES", outcome_rows(alt, covered, risk))
    save("PAIRED", paired_rows(hold, alt, risk))


def historical_record():
    """I09 one-sided counts copied from its wrap-up, with their own thresholds and sizes; nothing is rerun."""
    fixed, mixture = e0.E_PROCESSES
    return dict(
        status="HISTORICAL OBSERVATIONS; NOT RERUN, NOT POOLED AND NOT CONTRASTED WITH THE NEW ARMS",
        source="experiments/dec26_ia_i09.py", record="prompts/wrapups/wrapup-dec26-ia-i09.md", seed=i09.SEED,
        sizes=dict(i09.SIZES), coefficient="ONE-SIDED +A ONLY",
        thresholds={arm: 1.0 / level for arm, (_, level) in i09.arm_settings(i09.SIZES["n_fit"]).items()},
        hold_crossings={i09.TRUE: {fixed: 44, mixture: 35}, i09.RAW: {fixed: 48, mixture: 41},
                        i09.CORRECTED: {fixed: 0, mixture: 0}},
        useful_plus={i09.RAW: {fixed: 488, mixture: 510}, i09.CORRECTED: {fixed: 136, mixture: 319}},
        useful_minus={i09.RAW: {fixed: 0, mixture: 0}, i09.CORRECTED: {fixed: 0, mixture: 0}},
        interpretation="NO USEFUL HIT ON THE MINUS SHIFT REFLECTS THE ONE-SIDED +A COEFFICIENT; "
                       "IT IS NOT A GENERAL ROBUSTNESS LIMIT")


def design_record(seed, sizes, max_seconds, profile_only):
    """JSON-ready plan, written before any draw: scope, capitals, roles, gate, bounds and the I09 history."""
    return dict(
        stage="IA_CENTER_FIXED_DIRECTION", status="ONE NARROW SYNTHETIC K20 EXPERIMENT", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, scipy=scipy.__version__,
        constants=dict(dimension=K, sigma=i09.SIGMA, n_fit=N_FIT, coefficient=i09.COEFFICIENT, alpha=ALPHA,
                       delta=DELTA, level=LEVEL, threshold=THRESHOLD, corrections=corrections()),
        scope=dict(
            fit="INDEPENDENT GAUSSIAN ROWS, KNOWN COVARIANCE I20; EXACT MEAN LAW OF N_FIT DRAWS, ONE PER BASE",
            monitoring="GIVEN THE PAST AND FIT, EACH ROW IS CENTRALLY SYMMETRIC ABOUT ONE FIXED CENTRE",
            coefficients="+A AND -A ARE FIXED BEFORE FIT; A DIRECTION CHOSEN FROM THIS FIT IS NOT COVERED",
            excluded="ESTIMATED COVARIANCE, HEAVY-TAILED FIT, GENERAL GARCH, ASYMMETRIC NULLS, DIRECTION BANKS"),
        capitals=dict(
            factor="(1 + TANH(+/-A'(X - CENTRE))) / (1 + CORRECTION)", start_days=e0.START_DAYS,
            start_weights=e0.START_WEIGHTS, unstarted="A START NOT YET REACHED STAYS AT VALUE 1",
            two_sided="0.5 * PLUS_CAPITAL + 0.5 * MINUS_CAPITAL OVER COMPLETE PATHS, IN CAPITAL SPACE",
            not_used="PER-DAY MEANS OF OPPOSITE FACTORS, SIGN SWITCHES, REFITTED WEIGHTS OR CUTOFFS"),
        readings=[labels(arm, reading) for arm, reading in product(ARMS, READINGS)],
        primary=dict(reading=TWO_SIDED, contrasts=[f"{arm} MINUS {reference}" for arm, reference in CONTRASTS]),
        bounds=dict(
            corrected="P(CROSS | COVERED FIT) <= ALPHA - DELTA; P(CROSS) <= ALPHA OVER FIT AND EPOCH",
            known_centre="P(CROSS) <= ALPHA - DELTA; ORACLE CENTRE", uncorrected="NONE",
            observed="OBSERVED RISKS ARE FINITE-SAMPLE ALARM RATES; THEY NEITHER PROVE NOR REPLACE A BOUND"),
        access="EVERY FIT-MEAN ARM READS THE SAME FIT MEAN, KNOWN COVARIANCE AND ROWS; ONLY KNOWN_CENTRE READS MU",
        streams=dict(
            roles=ROLES, namespace=NAMESPACE,
            key="ROLE ROOT = SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE CODE,)); CODES FROM 1",
            base="I09 GENERATOR UNDER THE ROLE ROOT, WITH SEPARATE FIT AND NOISE STREAMS PER BASE",
            pairing="ARMS, READINGS AND BOTH INJECTED SIGNS OF A BASE SHARE ITS FIT MEAN AND NOISE"),
        clock=dict(length=LENGTH, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP, shifts=i09.SHIFTS["ALT"],
                   prealarm="FIRST HIT BEFORE ONSET, SHARED BY BOTH SIGNS", useful_loss="DAY - 125"),
        gate=dict(
            profile="DEV_NULL AND DEV_ALT REPEAT THE HOLD AND ALT WORK ON THEIR OWN KEYS; READINGS ARE DISCARDED",
            rule="FINAL ROLES START ONLY IF THE PROJECTED HOLD PLUS ALT SECONDS ARE WITHIN MAX_SECONDS",
            excluded="TABLES, EXPORT AND THE PROFILE ITSELF", max_seconds=max_seconds, profile_only=profile_only),
        uncertainty=dict(
            rates="WILSON 95, POINTWISE, OVER INDEPENDENT BASES; UNDEFINED ON AN EMPTY DENOMINATOR",
            paired="NORMAL 95 OVER BASES, ALT SIGNS AVERAGED FIRST; ZERO WIDTH WHEN NO BASE DIFFERS"),
        historical_i09=historical_record())


def main(argv=None):
    """Write DESIGN, CONSTANTS and the DEV PROFILE, then the final roles only inside an explicit time budget."""
    parser = argparse.ArgumentParser(description="IA-CENTER fixed-direction centre correction, two-sided evidence.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--profile-only", action="store_true", help="stop after DESIGN, CONSTANTS and PROFILE")
    parser.add_argument("--max-seconds", type=float, help="budget for HOLD plus ALT; required to run them")
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or sizes["n_dev"] < 1 or min(sizes["n_hold"], sizes["n_alt"]) < 2:
        parser.error("need a new output directory, seed >= 0, a DEV base and at least two HOLD and ALT bases")
    if args.max_seconds is None and not args.profile_only:
        parser.error("give --max-seconds to run the final roles, or --profile-only")
    if args.max_seconds is not None and not 0.0 < args.max_seconds < math.inf:
        parser.error("--max-seconds must be positive and finite")
    args.output.mkdir(parents=True)
    plan = design_record(args.seed, sizes, args.max_seconds, args.profile_only)
    (args.output / "DESIGN.json").write_text(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    constants = constant_rows()
    save("CONSTANTS", constants)
    require_constants(constants)
    profile = profile_rows(args.seed, sizes, args.max_seconds)
    save("PROFILE", profile)
    if args.profile_only:
        return 0
    if profile[0]["gate"] != WITHIN:
        print(f"gate refused: {profile[0]['total_projected_seconds']:.1f} s projected", file=sys.stderr, flush=True)
        return 1
    run_final_roles(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
