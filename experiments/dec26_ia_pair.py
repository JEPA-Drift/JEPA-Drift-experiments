"""IA-PAIR: one unused IID null reference per scored day beside two centre-based factors, in two separate IID laws."""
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
from scipy.special import log_ndtr

from experiments import dec26_ia_center as center
from experiments import dec26_ia_i09 as i09
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import mean_interval
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

SEED, NAMESPACE = 2026122623, 0x4950
SIZES = MappingProxyType(dict(n_dev=64, n_hold=2048, n_alt=256))
ROLE_SIZES = MappingProxyType(dict(DEV_NULL="n_dev", DEV_ALT="n_dev", HOLD="n_hold", ALT="n_alt"))
ROLES, DEV_ROLES = tuple(ROLE_SIZES), ("DEV_NULL", "DEV_ALT")
SHIFTS = MappingProxyType({role: i09.SHIFTS[center.SOURCE_ROLES[role]] for role in ROLES})
STREAMS = ("FIT", "OBSERVATION", "REFERENCE")
POPULATIONS = GAUSSIAN, ASYMMETRIC = "GAUSSIAN", "CENTRED_EXPONENTIAL_E1"
K, N_FIT, THRESHOLD = i09.K, center.N_FIT, center.THRESHOLD
FIRST_DAY = e0.START_DAYS[0]
SCORE_DAYS = LENGTH - FIRST_DAY + 1
REFERENCE_SHIFT = -0.5
ARMS = KNOWN, PROJECTED, PAIR = center.KNOWN, center.PROJECTED, "UNUSED_REFERENCE_PAIR"
SHIFTED = "SHIFTED_REFERENCE_PAIR"
READINGS = PLUS, MINUS, TWO_SIDED = center.READINGS
CONTRASTS = ((PAIR, KNOWN), (PAIR, PROJECTED))
ACCESS = MappingProxyType({
    KNOWN: center.ORACLE_ACCESS, PROJECTED: center.FIT_ACCESS,
    PAIR: "ONE_UNUSED_NULL_REFERENCE_PER_SCORED_DAY", SHIFTED: "ONE_SHIFTED_REFERENCE_PER_SCORED_DAY"})
FIT_VECTORS = MappingProxyType({KNOWN: 0, PROJECTED: N_FIT, PAIR: 0, SHIFTED: 0})
REFERENCE_VECTORS = MappingProxyType({KNOWN: 0, PROJECTED: 0, PAIR: SCORE_DAYS, SHIFTED: SCORE_DAYS})
VALID, DESCRIPTIVE, FAILURE = "VALID_UNDER_STATED_NULL", "DESCRIPTIVE_NO_VALIDITY_CLAIM", "FAILURE_CONTROL"
SYMMETRY, FIT_LAW = "CENTRAL_SYMMETRY_ABOUT_THE_MEAN", "GAUSSIAN_FIT_MEAN"
EXCHANGEABLE = "VILLE_GIVEN_FRESH_EXCHANGEABLE_PAIRS"
CLAIMS = MappingProxyType({
    (GAUSSIAN, KNOWN): (VALID, center.GUARANTEES[KNOWN][0], "NONE", center.LEVEL),
    (GAUSSIAN, PROJECTED): (VALID, center.GUARANTEES[PROJECTED][0], "NONE", center.ALPHA),
    (GAUSSIAN, PAIR): (VALID, EXCHANGEABLE, "NONE", center.LEVEL),
    (ASYMMETRIC, KNOWN): (DESCRIPTIVE, "NO_THEORETICAL_GUARANTEE", SYMMETRY, None),
    (ASYMMETRIC, PROJECTED): (DESCRIPTIVE, "NO_THEORETICAL_GUARANTEE", f"{SYMMETRY} AND {FIT_LAW}", None),
    (ASYMMETRIC, PAIR): (VALID, EXCHANGEABLE, "NONE", center.LEVEL),
    (ASYMMETRIC, SHIFTED): (FAILURE, "NO_THEORETICAL_GUARANTEE", "OBSERVATION_REFERENCE_EXCHANGEABILITY", None)})


def generator(seed, role, population, stream, base):
    """Generator of one role, population, stream and base; no two of these keys share a draw."""
    key = (ROLES.index(role) + 1, POPULATIONS.index(population) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def innovations(rng, population, n):
    """(n, K) IID centred unit-variance rows; the asymmetric law maps coordinate one to a standard exponential - 1."""
    rows = rng.standard_normal((n, K))
    if population == ASYMMETRIC:
        rows[:, 0] = -log_ndtr(-rows[:, 0]) - 1.0
    return rows


def draw_fit_means(seed, role, population, bases):
    """(B, K) exact draws of the mean of N_FIT null rows; its exponential coordinate is Gamma(N_FIT) / N_FIT - 1."""
    means = []
    for base in bases:
        rng = generator(seed, role, population, "FIT", base)
        mean = rng.standard_normal(K) / math.sqrt(N_FIT)
        if population == ASYMMETRIC:
            mean[0] = rng.standard_gamma(N_FIT) / N_FIT - 1.0
        means.append(mean)
    return np.stack(means)


def draw_rows(seed, role, population, bases):
    """(shifts, B, LENGTH, K) monitored rows; shifts share the noise of a base and move coordinate one from ONSET."""
    noise = np.stack([innovations(generator(seed, role, population, "OBSERVATION", base), population, LENGTH)
                      for base in bases])
    rows = np.stack([noise] * len(SHIFTS[role]))
    rows[:, :, ONSET - 1:, 0] += np.array(SHIFTS[role])[:, None, None]
    return rows


def draw_references(seed, role, population, bases, reservoir=SCORE_DAYS):
    """(B, reservoir, K) null references in use order; a smaller reservoir is a prefix, for the freeze test only."""
    return np.stack([innovations(generator(seed, role, population, "REFERENCE", base), population, reservoir)
                     for base in bases])


def centre_log_factors(rows, centre, correction):
    """{sign: (B, H) log factor} of 1 + tanh(+/-a'(row - centre)), divided by 1 + correction."""
    a, penalty = np.array(i09.COEFFICIENT), math.log1p(correction)
    return {sign: i09.log_factor(rows, centre, side * a, 0.0) - penalty
            for sign, side in ((PLUS, 1.0), (MINUS, -1.0))}


def pair_log_factors(rows, references):
    """{sign: (B, H) log factor}: day 65 + j reads reference j for both signs; a day without a reference adds 0."""
    reservoir, first = references.shape[1], FIRST_DAY - 1
    if references.shape != (len(rows), reservoir, K) or not 1 <= reservoir <= SCORE_DAYS:
        raise ValueError(f"need references (B, n, K) with 1 <= n <= {SCORE_DAYS}")
    scored = rows[:, first:first + reservoir] - references
    padding = ((0, 0), (first, rows.shape[1] - first - reservoir))
    return {sign: np.pad(values, padding) for sign, values in centre_log_factors(scored, np.zeros(K), 0.0).items()}


def arm_paths(rows, fit_means, references, control=False):
    """{(arm, reading): (B, H) log capital} of the same rows in every arm; control adds the shifted references."""
    factors = {KNOWN: centre_log_factors(rows, i09.MU, 0.0),
               PROJECTED: centre_log_factors(rows, fit_means, center.corrections()[PROJECTED]),
               PAIR: pair_log_factors(rows, references)}
    if control:
        shift = np.zeros(K)
        shift[0] = REFERENCE_SHIFT
        factors[SHIFTED] = pair_log_factors(rows, references + shift)
    return {(arm, reading): path for arm, values in factors.items()
            for reading, path in center.capital_paths(values).items()}


def first_days(rows, fit_means, references, control=False):
    """{(arm, reading): (B,) first one-based day at or above the common threshold, or -1}."""
    hits = {key: first_alarm(path, THRESHOLD)
            for key, path in arm_paths(rows, fit_means, references, control).items()}
    return {key: np.where(index < 0, -1, index + 1) for key, index in hits.items()}


def cohort(seed, role, population, n):
    """{(arm, reading): (shifts, n) first days}; both ALT signs of a base share its FIT mean, noise and references."""
    control, days = population == ASYMMETRIC and SHIFTS[role] == (0.0,), {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        means = draw_fit_means(seed, role, population, bases)
        references = draw_references(seed, role, population, bases)
        shifted = [first_days(rows, means, references, control) for rows in draw_rows(seed, role, population, bases)]
        for key in shifted[0]:
            days.setdefault(key, []).append(np.stack([values[key] for values in shifted]))
    return {key: np.concatenate(values, axis=1) for key, values in days.items()}


def law_rows():
    """Two Gaussian rows: covariance and known-direction KL of the current row alone and of the paired difference."""
    sigma, shift = i09.SIGMA ** 2 * np.eye(K), np.zeros(K)
    shift[0], days, rows = SHIFTS["ALT"][0], USEFUL_LAST - ONSET + 1, []
    for reading, weights in (("CURRENT_OBSERVATION", (1.0,)), ("OBSERVATION_MINUS_REFERENCE", (1.0, -1.0))):
        multiple = math.fsum(weight * weight for weight in weights)
        daily = 0.5 * float(shift @ np.linalg.solve(multiple * sigma, shift))
        rows.append(dict(
            population=GAUSSIAN, reading=reading, covariance=f"{multiple:g} SIGMA", covariance_multiple=multiple,
            coordinate_one_variance=multiple * sigma[0, 0], absolute_shift=shift[0], daily_kl_nats=daily,
            useful_days=days, useful_window_kl_nats=days * daily,
            scope="ANALYTIC; KNOWN DIRECTION, UNIT VARIANCE; NOT DETECTOR PERFORMANCE, NOT THE EXPONENTIAL LAW"))
    return rows


def profile_rows(seed, sizes, max_seconds):
    """Time the DEV workloads, discard their readings and compare the projected HOLD plus ALT cost with the budget."""
    rows, n_dev = [], sizes["n_dev"]
    for role, population in product(DEV_ROLES, POPULATIONS):
        start = time.perf_counter()
        days = cohort(seed, role, population, n_dev)
        seconds, planned = time.perf_counter() - start, center.SOURCE_ROLES[role]
        bases = sizes[ROLE_SIZES[planned]]
        rows.append(dict(
            role=role, population=population, projected_role=planned, n_dev=n_dev, batch_paths=BATCH_PATHS,
            paths_per_base=len(days[PAIR, TWO_SIDED]), seconds=seconds, seconds_per_base=seconds / n_dev,
            planned_bases=bases, projected_seconds=seconds / n_dev * bases))
    total = math.fsum(row["projected_seconds"] for row in rows)
    budget = math.nan if max_seconds is None else max_seconds
    gate = center.NO_BUDGET if max_seconds is None else center.WITHIN if total <= budget else center.OVER
    return [dict(row, total_projected_seconds=total, max_seconds=budget, gate=gate) for row in rows]


def labels(population, arm, reading):
    """Identity, claim and sample access of one reading; a bound concerns the stated null only."""
    evidence, guarantee, failed, bound = CLAIMS[population, arm]
    correction = center.corrections()[PROJECTED] if arm == PROJECTED else 0.0
    return dict(
        population=population, arm=arm, reading=reading,
        reading_role="PRIMARY" if reading == TWO_SIDED else "DIAGNOSTIC", evidence_class=evidence,
        access=ACCESS[arm], correction=correction, multiplier=1.0 + correction, threshold=THRESHOLD,
        guarantee=guarantee, failed_assumptions=failed, bound_unconditional=bound,
        fit_vectors_per_base=FIT_VECTORS[arm], reference_vectors_per_path=REFERENCE_VECTORS[arm])


def reference_counts(arm, days):
    """Distinct references and path reads behind first days (n,) or (2, n); paired signs share their vectors."""
    per_path = REFERENCE_VECTORS[arm]
    return dict(n_base=days.shape[-1], n_paths=days.size, reference_vectors_distinct=per_path * days.shape[-1],
                reference_vector_path_reads=per_path * days.size)


def hold_rows(hold):
    """One null row per population and reading: observed risk, first-hit classes, claim and reference cost."""
    rows = []
    for population, readings in hold.items():
        for (arm, reading), days in readings.items():
            crossed = days > 0
            rows.append(dict(
                **labels(population, arm, reading), **reference_counts(arm, days),
                **i09.rate("observed_risk", crossed.sum(), days.size),
                **i09.rate("prealarm", (crossed & (days < ONSET)).sum(), days.size), **e0.class_counts(days)))
    return rows


def attained_risk(table):
    """{(population, arm, reading): observed HOLD count, denominator, estimate and Wilson limits}."""
    return {(row["population"], row["arm"], row["reading"]): {
        name: row[f"observed_risk_{name}"] for name in center.RATE} for row in table}


def outcome_rows(alt, risk):
    """One ALT row per population and reading: raw counts, sign columns and intervals over sign-averaged bases."""
    rows = []
    for population, readings in alt.items():
        for (arm, reading), days in readings.items():
            early = (days[0] > 0) & (days[0] < ONSET)
            rows.append(dict(
                **labels(population, arm, reading), **reference_counts(arm, days),
                **{f"hold_risk_{name}": value for name, value in risk[population, arm, reading].items()},
                **e0.class_counts(days), **i09.rate("prealarm", early.sum(), early.size),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                mean_delay_given_useful=center.useful_delay(days),
                mean_delay_given_useful_plus=center.useful_delay(days[0]),
                mean_delay_given_useful_minus=center.useful_delay(days[1]), **i09.sign_columns(days)))
    return rows


def paired_rows(hold, alt, risk):
    """Prespecified two-sided contrasts per base, then shifted minus matched references on asymmetric HOLD."""
    null, shifted = ("HOLD", hold, e0.crossings), ("ALT", alt, base_outcomes)
    plan = [(*source, population, *pair)
            for population, source, pair in product(POPULATIONS, (null, shifted), CONTRASTS)]
    rows = []
    for role, cohorts, outcomes, population, arm, reference in (*plan, (*null, ASYMMETRIC, SHIFTED, PAIR)):
        left, right = (outcomes(cohorts[population][name, TWO_SIDED]) for name in (arm, reference))
        for outcome in left:
            difference = left[outcome] - right[outcome]
            rows.append(dict(
                role=role, population=population, arm=arm, reference_arm=reference, reading=TWO_SIDED,
                outcome=outcome, n_base=difference.size, n_nonzero=int(np.count_nonzero(difference)),
                **mean_interval(difference),
                **{f"{side}_hold_risk_{name}": value for side, key in (("arm", arm), ("reference", reference))
                   for name, value in risk[population, key, TWO_SIDED].items()},
                contrast_class=CLAIMS[population, SHIFTED if arm == SHIFTED else reference][0],
                arm_access=ACCESS[arm], reference_access=ACCESS[reference], threshold=THRESHOLD,
                comparison="COMMON_THRESHOLD_NOT_MATCHED_RISK", status="PRESPECIFIED"))
    return rows


def run_final_roles(seed, save, sizes):
    """Save HOLD for both populations before any ALT base is drawn, then the outcomes and paired contrasts."""
    hold = {population: {key: days[0] for key, days in cohort(seed, "HOLD", population, sizes["n_hold"]).items()}
            for population in POPULATIONS}
    table = hold_rows(hold)
    save("HOLD", table)
    risk = attained_risk(table)
    alt = {population: cohort(seed, "ALT", population, sizes["n_alt"]) for population in POPULATIONS}
    save("OUTCOMES", outcome_rows(alt, risk))
    save("PAIRED", paired_rows(hold, alt, risk))


def reference_plan(sizes):
    """Planned reference vectors per role for the matched arm, with the total over both populations."""
    roles = {}
    for role, size in ROLE_SIZES.items():
        vectors = sizes[size] * SCORE_DAYS
        roles[role] = dict(
            bases_per_population=sizes[size], distinct_vectors_per_population=vectors,
            path_reads_per_population=vectors * len(SHIFTS[role]))
    total = len(POPULATIONS) * sum(row["distinct_vectors_per_population"] for row in roles.values())
    return dict(
        vectors_per_monitored_path=SCORE_DAYS, roles=roles, distinct_vectors_all_roles_and_populations=total,
        order="SCORED DAY 65 + J READS VECTOR J ONCE; EVERY SCHEDULED DAY IS SPENT, ALSO AFTER AN ALARM",
        depletion="THE COMPLETE CAPITAL FREEZES AT ITS LAST VALUE; LATER STARTS STAY AT 1",
        sharing="BOTH ALT SIGNS OF A BASE READ THE SAME VECTORS; NO VECTOR SERVES TWO DAYS OR TWO BASES",
        excluded="NO FIT, NORMALIZATION, SELECTION, ADVANCE SCAN OR RECYCLING; THE DIRECTION IS FIXED IN CODE")


def design_record(seed, sizes, max_seconds, profile_only):
    """JSON-ready plan, written before any draw: laws, claims, reference budget, control, roles and gate."""
    return dict(
        stage="IA_PAIR_UNUSED_REFERENCE", status="ONE BOUNDED SYNTHETIC K20 EXPERIMENT IN TWO IID LAWS", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, scipy=scipy.__version__,
        constants=dict(dimension=K, n_fit=N_FIT, coefficient=i09.COEFFICIENT, alpha=center.ALPHA, delta=center.DELTA,
                       level=center.LEVEL, threshold=THRESHOLD, projected_correction=center.corrections()[PROJECTED]),
        populations={
            GAUSSIAN: "K20 INDEPENDENT STANDARD GAUSSIAN COORDINATES, IID OVER DAYS",
            ASYMMETRIC: "AS GAUSSIAN, BUT COORDINATE ONE IS A STANDARD EXPONENTIAL MINUS ONE: MEAN 0, VARIANCE 1"},
        separation="THE TWO POPULATIONS HAVE THEIR OWN STREAMS AND ROWS; THEY ARE NEVER POOLED OR CONTRASTED",
        factor=dict(
            pair="1 + TANH(+/-A'(X_T - R_T)); NO FITTED CENTRE OR COVARIANCE",
            baselines="IA-CENTER RULES: KNOWN CENTRE, AND FIT MEAN DIVIDED BY 1 + PROJECTED HALF-WIDTH",
            start_days=e0.START_DAYS, start_weights=e0.START_WEIGHTS,
            two_sided="0.5 * PLUS_CAPITAL + 0.5 * MINUS_CAPITAL OVER COMPLETE PATHS, IN CAPITAL SPACE"),
        readings=[labels(population, arm, reading) for (population, arm), reading in product(CLAIMS, READINGS)],
        validity=dict(
            pair="GIVEN THE PAST, (X_T, R_T) IS EXCHANGEABLE UNDER EITHER IID NULL, SO EACH FACTOR HAS MEAN 1",
            asymmetric_baselines="DESCRIPTIVE CONTROLS; THEIR FAILED ASSUMPTIONS ARE LISTED IN READINGS",
            observed="OBSERVED RISKS ARE FINITE-SAMPLE ALARM RATES; THEY NEITHER PROVE NOR REPLACE A BOUND",
            excluded="GARCH, A CHANGING OR STALE REFERENCE LAW, LEARNED DIRECTIONS AND REFERENCE-FREE CLAIMS"),
        references=reference_plan(sizes),
        failure_control=dict(
            arm=SHIFTED, population=ASYMMETRIC, role="HOLD", reference_shift_e1=REFERENCE_SHIFT,
            broken="EXCHANGEABILITY OF OBSERVATION AND REFERENCE; ROWS, SCORE AND THRESHOLD ARE UNCHANGED",
            pairing="SAME ROWS AND REFERENCE INNOVATIONS AS THE MATCHED ARM; NO ADDITIONAL VECTORS ARE DRAWN",
            profile="DEV_NULL REPEATS ITS WORK FOR TIMING ONLY"),
        law="LAW.CSV IS ANALYTIC AND GAUSSIAN, SEPARATE FROM DETECTOR PERFORMANCE AND THE EXPONENTIAL LAW",
        contrasts=[f"{arm} MINUS {reference}" for arm, reference in (*CONTRASTS, (SHIFTED, PAIR))],
        streams=dict(
            namespace=NAMESPACE, roles=ROLES, populations=POPULATIONS, streams=STREAMS,
            key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE, POPULATION, STREAM, BASE)); CODES FROM 1",
            fit="ONE EXACT DRAW OF THE MEAN OF N_FIT INDEPENDENT NULL ROWS PER BASE",
            pairing="ALL ARMS AND BOTH ALT SIGNS OF A BASE SHARE ITS ROW NOISE, FIT MEAN AND REFERENCES"),
        clock=dict(length=LENGTH, first_scored=FIRST_DAY, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   shifts=SHIFTS["ALT"], prealarm="FIRST HIT BEFORE ONSET, SHARED BY BOTH SIGNS"),
        gate=dict(
            rule="FINAL ROLES START ONLY IF THE PROJECTED HOLD PLUS ALT SECONDS ARE WITHIN MAX_SECONDS",
            excluded="TABLES, EXPORT AND THE PROFILE ITSELF", max_seconds=max_seconds, profile_only=profile_only),
        uncertainty=dict(
            rates="WILSON 95, POINTWISE, OVER INDEPENDENT BASES",
            paired="NORMAL 95 OVER BASES, ALT SIGNS AVERAGED FIRST; ZERO WIDTH WHEN NO BASE DIFFERS"))


def main(argv=None):
    """Write DESIGN, LAW and the DEV PROFILE, then the final roles only inside an explicit finite time budget."""
    parser = argparse.ArgumentParser(description="IA-PAIR unused-reference control in two IID laws.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--profile-only", action="store_true", help="stop after DESIGN, LAW and PROFILE")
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

    save("LAW", law_rows())
    profile = profile_rows(args.seed, sizes, args.max_seconds)
    save("PROFILE", profile)
    if args.profile_only:
        return 0
    if profile[0]["gate"] != center.WITHIN:
        print(f"gate refused: {profile[0]['total_projected_seconds']:.1f} s projected", file=sys.stderr, flush=True)
        return 1
    run_final_roles(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
