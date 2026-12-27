"""December 27 IA-C11: fresh, reused and correlated Gaussian references under one PAIR score and shared rows."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import math
import platform
import sys
import time
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import scipy
from scipy.linalg import block_diag

from experiments import dec26_ia_center as center
from experiments import dec26_ia_i09 as i09
from experiments import dec26_ia_pair as pair
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import mean_interval
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes, path_maxima)
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

SEED, NAMESPACE = 2026122711, 0x433131
SIZES = MappingProxyType(dict(n_dev=64, n_cal=512, n_hold=1024, n_alt=128))
ROLES = ("DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT")
WORKLOADS = MappingProxyType(dict(CAL="DEV_NULL", HOLD="DEV_NULL", ALT="DEV_ALT"))
SHIFTS = MappingProxyType({role: pair.SHIFTS["ALT" if role.endswith("ALT") else "HOLD"] for role in ROLES})
K, FIRST_DAY, SCORE_DAYS = pair.K, pair.FIRST_DAY, pair.SCORE_DAYS
ALPHA, MIN_CAL, RHO = center.ALPHA, 19, 0.5
ARMS = FRESH, REUSED, CORRELATED = "FRESH_REFERENCE", "REUSED_REFERENCE", "CORRELATED_REFERENCE"
OBSERVATION = "OBSERVATION"
STREAMS = (OBSERVATION, *ARMS)
VECTORS = MappingProxyType({FRESH: SCORE_DAYS, REUSED: 1, CORRELATED: SCORE_DAYS})
RETENTION = MappingProxyType({FRESH: 0.5, REUSED: 1.0, CORRELATED: 0.75})
READINGS = PLUS, MINUS, TWO_SIDED = center.READINGS
EMPIRICAL, ANALYTIC = "EMPIRICAL_CAL_STRICT", "FRESH_ANALYTIC_VILLE"
READOUTS = (*product(ARMS, READINGS, (EMPIRICAL,)), *product((FRESH,), READINGS, (ANALYTIC,)))
SCHEME, RULE = "REFERENCE_SCHEME", "DECISION_RULE_WITHIN_FRESH"
CONTRASTS = (
    (SCHEME, (REUSED, EMPIRICAL), (FRESH, EMPIRICAL)), (SCHEME, (CORRELATED, EMPIRICAL), (FRESH, EMPIRICAL)),
    (SCHEME, (REUSED, EMPIRICAL), (CORRELATED, EMPIRICAL)), (RULE, (FRESH, ANALYTIC), (FRESH, EMPIRICAL)))
ACCESS = MappingProxyType({
    FRESH: pair.ACCESS[pair.PAIR], REUSED: "ONE_NULL_REFERENCE_PER_BASE_READ_ON_EVERY_SCORED_DAY",
    CORRELATED: "ONE_NEW_REFERENCE_PER_SCORED_DAY_FROM_A_STATIONARY_AR1_PATH"})
CLAIMS = MappingProxyType({
    FRESH: ("TEST_MARTINGALE_GIVEN_CONDITIONAL_EXCHANGEABILITY", "NONE"),
    REUSED: ("REUSE_CONTROL_NO_MARTINGALE_CLAIM", "REFERENCE_UNSEEN_BEFORE_ITS_USE"),
    CORRELATED: ("CORRELATION_CONTROL_NO_MARTINGALE_CLAIM", "REFERENCE_INDEPENDENT_OF_EARLIER_REFERENCES")})
OBSERVED, PAIRED_PATH, DIFFERENCE = "OBSERVATION_PATH", "OBSERVATION_REFERENCE_PAIR_PATH", "DIFFERENCE_PATH"
TWO_DAYS, USEFUL_PATH, FULL_PATH = "INTAKE_TWO_UNIT_SHIFTS", "SCORED_THROUGH_USEFUL_WINDOW", "SCORED_THROUGH_EPOCH"
INTAKE_KL = MappingProxyType({FRESH: 1.0 / 2.0, REUSED: 1.0 / 3.0, CORRELATED: 2.0 / 5.0})
INTAKE_CAPITAL = MappingProxyType({
    FRESH: (1.0, 1.0), REUSED: (1.053388066758518, 1.003336754172407),
    CORRELATED: (1.026694033379259, 1.001668377086204)})
REPRODUCED, MISMATCH, NO_CLOSED_FORM = "REPRODUCED", "MISMATCH", "NO_CLOSED_FORM"
DEV_COMPLETE, WITHIN, OVER = "DEV_COMPLETE", center.WITHIN, center.OVER


def generator(seed, role, stream, base):
    """Generator of one role, stream and base in the C11 key domain; no two of these keys share a draw."""
    key = (ROLES.index(role) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def draw_rows(seed, role, bases):
    """(shifts, B, LENGTH, K) Gaussian rows; both signs share the noise and move coordinate one from ONSET."""
    noise = np.stack([pair.innovations(generator(seed, role, OBSERVATION, base), pair.GAUSSIAN, LENGTH)
                      for base in bases])
    rows = np.stack([noise] * len(SHIFTS[role]))
    rows[:, :, ONSET - 1:, 0] += np.array(SHIFTS[role])[:, None, None]
    return rows


def schedule(arm):
    """(SCORE_DAYS,) index of the distinct vector read on each scored day; index j is first read on day 65 + j."""
    return np.zeros(SCORE_DAYS, dtype=int) if arm == REUSED else np.arange(SCORE_DAYS)


def draw_vectors(seed, role, arm, bases, reservoir=None):
    """(B, n, K) distinct unit-variance references in order of revelation; a smaller reservoir is a prefix."""
    n = VECTORS[arm] if reservoir is None else reservoir
    vectors = np.stack([pair.innovations(generator(seed, role, arm, base), pair.GAUSSIAN, n) for base in bases])
    if arm == CORRELATED:
        for j in range(1, n):
            vectors[:, j] = RHO * vectors[:, j - 1] + math.sqrt(1.0 - RHO ** 2) * vectors[:, j]
    return vectors


def capitals(rows, references):
    """{reading: (B, H) log capital} of the unchanged PAIR factors and complete signed start mixtures."""
    return center.capital_paths(pair.pair_log_factors(rows, references))


def cohort(seed, role, n, read, ledger):
    """{key: (shifts, n) values of read(arm, capitals)}; the three arms and both ALT signs share each base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases, begun = range(start, min(start + BATCH_PATHS, n)), time.perf_counter()
        shifted = draw_rows(seed, role, bases)
        size = dict(n_base=len(bases), n_paths=len(shifted) * len(bases))
        ledger.append(dict(component=OBSERVATION, **size, vectors_drawn=len(bases) * LENGTH,
                           path_reads=size["n_paths"] * LENGTH, seconds=time.perf_counter() - begun))
        for arm in ARMS:
            begun = time.perf_counter()
            vectors = draw_vectors(seed, role, arm, bases)
            references = vectors[:, schedule(arm)]
            values = [read(arm, capitals(rows, references)) for rows in shifted]
            for key in values[0]:
                parts.setdefault(key, []).append(np.stack([value[key] for value in values]))
            ledger.append(dict(component=arm, **size, vectors_drawn=vectors.shape[0] * vectors.shape[1],
                               path_reads=size["n_paths"] * references.shape[1],
                               seconds=time.perf_counter() - begun))
    return {key: np.concatenate(values, axis=1) for key, values in parts.items()}


def maxima(arm, paths):
    """{(arm, reading): (B,) maximum log capital over days 65..375}."""
    return {(arm, reading): path_maxima(path) for reading, path in paths.items()}


def cut_records(values):
    """{readout: cut record} in log capital: a strict CAL rank cutoff per arm and reading, and the fresh 1 / level."""
    cuts = {}
    for arm, reading, rule in READOUTS:
        peaks = values[arm, reading][0]
        if rule == EMPIRICAL:
            cutoff, rank = strict_cutoff(peaks, ALPHA)
            alpha, events = ALPHA, peaks > cutoff
        else:
            cutoff, rank = math.log(center.THRESHOLD), 0
            alpha, events = center.LEVEL, peaks >= cutoff
        cuts[arm, reading, rule] = dict(
            nominal_alpha=alpha, cutoff=float(cutoff), capital_cutoff=math.exp(cutoff), n_cal=len(peaks),
            rank_k=int(rank), cutoff_uses_cal=rule == EMPIRICAL, attainable=bool(rank <= len(peaks)),
            cal_events=int(events.sum()))
    return cuts


def reader(cuts):
    """read(arm, paths): strict first hits above the CAL cutoffs, and fresh first hits at or above 1 / level."""
    def read(arm, paths):
        days = {}
        for key in READOUTS:
            if key[0] == arm and key[2] == EMPIRICAL:
                days[key] = first_hits(paths[key[1]], (cuts[key],))[0]
            elif key[0] == arm:
                index = first_alarm(paths[key[1]], center.THRESHOLD)
                days[key] = np.where(index < 0, -1, index + 1)
        return days

    return read


def exact_rows():
    """Exact two-day expected capital over 16 Rademacher atoms per reference scheme, beside the intake values."""
    atoms = np.array(list(product((-1.0, 1.0), repeat=4)))
    rows, references = np.zeros((len(atoms), LENGTH, K)), np.zeros((len(atoms), 2, K))
    rows[:, FIRST_DAY - 1:FIRST_DAY + 1, 0], references[..., 0] = atoms[:, :2], atoms[:, 2:]
    factors, same = pair.pair_log_factors(rows, references), atoms[:, 2] == atoms[:, 3]
    paths = {(e0.FIXED, sign): i09.evidence_paths(factors[sign])[e0.FIXED] for sign in (PLUS, MINUS)}
    paths.update({(e0.MIXTURE, reading): path for reading, path in center.capital_paths(factors).items()})
    table = []
    for arm, ((statistic, reading), path) in product(ARMS, paths.items()):
        weights = 0.125 * np.where(same, RETENTION[arm], 1.0 - RETENTION[arm])
        first, second = (float(weights @ np.exp(path[:, day - 1])) for day in (FIRST_DAY, FIRST_DAY + 1))
        quoted = INTAKE_CAPITAL[arm][statistic == e0.MIXTURE]
        table.append(dict(
            arm=arm, statistic=statistic, reading=reading, reference_sign_retention=RETENTION[arm],
            expected_capital_day_65=first, expected_capital_day_66=second, quoted_capital_day_66=quoted,
            excess_over_one=second - 1.0, check=REPRODUCED if abs(second - quoted) <= 1e-12 else MISMATCH,
            scope="EXACT FINITE-SUPPORT EXPECTATION; NOT A CROSSING RISK"))
    return table


def horizon_means():
    """{horizon: (T,) coordinate-one mean}: two unit shifts, then scored days 65..250 and 65..375 with onset 126."""
    days = np.arange(FIRST_DAY, LENGTH + 1)
    path = SHIFTS["ALT"][0] * (days >= ONSET)
    return {TWO_DAYS: np.ones(2), USEFUL_PATH: path[days <= USEFUL_LAST], FULL_PATH: path}


def reference_law(arm, days):
    """(S, V): day-by-vector reading matrix and time covariance of the distinct references behind the first days."""
    used = schedule(arm)[:days]
    order = np.arange(used.max() + 1)
    lag = np.abs(np.subtract.outer(order, order))
    return np.eye(len(order))[used], np.where(lag == 0, 1.0, RHO ** lag if arm == CORRELATED else 0.0)


def path_kl(mean, covariance):
    """Gaussian path KL in nats of a mean shift at a common time covariance."""
    return 0.5 * float(mean @ np.linalg.solve(covariance, mean))


def expected_kl(horizon, arm, reading, mean):
    """Independent closed form of one path KL; NaN for the correlated difference beyond the two-day intake value."""
    energy = float(mean @ mean)
    if reading != DIFFERENCE:
        return 0.5 * energy
    if horizon == TWO_DAYS:
        return INTAKE_KL[arm]
    if arm == FRESH:
        return 0.25 * energy
    return 0.5 * (energy - float(mean.sum()) ** 2 / (len(mean) + 1)) if arm == REUSED else math.nan


def information_rows():
    """Path KL in nats of X, of (X, distinct R) and of X - R per horizon, from explicit means and time covariances."""
    table = []
    for horizon, mean in horizon_means().items():
        days = len(mean)
        laws = [("ALL_ARMS", OBSERVED, mean, np.eye(days))]
        for arm in ARMS:
            reads, covariance = reference_law(arm, days)
            joint = np.concatenate([mean, np.zeros(len(covariance))])
            laws += [(arm, PAIRED_PATH, joint, block_diag(np.eye(days), covariance)),
                     (arm, DIFFERENCE, mean, np.eye(days) + reads @ covariance @ reads.T)]
        for arm, reading, shift, covariance in laws:
            value, expected = path_kl(shift, covariance), expected_kl(horizon, arm, reading, mean)
            check = NO_CLOSED_FORM if math.isnan(expected) else (
                REPRODUCED if math.isclose(value, expected, rel_tol=1e-10) else MISMATCH)
            table.append(dict(
                horizon=horizon, arm=arm, path=reading, path_days=days, shifted_days=int(np.count_nonzero(mean)),
                absolute_shift=float(mean.max()), covariance_dimension=len(covariance),
                one_day_variance=float(covariance[0, 0]), adjacent_day_covariance=float(covariance[0, 1]),
                kl_nats=value, closed_form_nats=expected, share_of_observation=value / path_kl(mean, np.eye(days)),
                check=check, scope="GENERATOR-SIDE GAUSSIAN PATH KL; NO SCORE READS IT; NOT A DETECTION OUTCOME"))
    return table


def require_checks(rows):
    """Stop before any draw if an exact expectation or a closed-form KL is not reproduced."""
    failed = [row["arm"] for row in rows if row["check"] == MISMATCH]
    if failed:
        raise RuntimeError(f"analytic checks not reproduced: {', '.join(failed)}")


def cost_rows(workload, role, ledger):
    """Distinct vectors drawn, path reads and seconds of one workload, for the observations and each arm."""
    rows = []
    for row in pd.DataFrame(ledger).groupby("component", sort=False, as_index=False).sum().to_dict("records"):
        drawn, reads = row["vectors_drawn"] / row["n_base"], row["path_reads"] / row["n_paths"]
        rows.append(dict(
            workload=workload, role=role, **row, normal_scalars_drawn=row["vectors_drawn"] * K,
            vectors_per_base=drawn, reads_per_path=reads, reads_per_vector_per_path=reads / drawn,
            seconds_per_base=row["seconds"] / row["n_base"]))
    return rows


def profile_tables(seed, sizes):
    """(PROFILE, DEV_COST) rows: CAL, HOLD and ALT work timed on DEV roles alone; every DEV reading is discarded."""
    profile, cost = [], []

    def probe(workload, read):
        role, n_dev, planned = WORKLOADS[workload], sizes["n_dev"], sizes[f"n_{workload.lower()}"]
        ledger, begun = [], time.perf_counter()
        values = cohort(seed, role, n_dev, read, ledger)
        seconds = time.perf_counter() - begun
        profile.append(dict(
            workload=workload, probe_role=role, n_dev=n_dev, batch_paths=BATCH_PATHS,
            paths_per_base=len(SHIFTS[role]), seconds=seconds, seconds_per_base=seconds / n_dev,
            planned_bases=planned, planned_paths=planned * len(SHIFTS[role]),
            projected_seconds=seconds / n_dev * planned))
        cost.extend(cost_rows(f"{workload}_PROBE", role, ledger))
        return values

    cohort(seed, WORKLOADS["CAL"], min(sizes["n_dev"], BATCH_PATHS), maxima, [])
    read = reader(cut_records(probe("CAL", maxima)))
    probe("HOLD", read)
    probe("ALT", read)
    total = math.fsum(row["projected_seconds"] for row in profile)
    return [dict(row, total_projected_seconds=total) for row in profile], cost


def digest(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def admitted_profile(directory, design_sha256):
    """PROFILE rows of a completed DEV run of this exact design; ValueError if missing, stale or altered."""
    seal_path, table_path = directory / "SEAL.json", directory / "PROFILE.csv"
    if not (seal_path.is_file() and table_path.is_file()):
        raise ValueError("--dev-profile holds no completed DEV run")
    seal = json.loads(seal_path.read_text())
    expected = dict(status=DEV_COMPLETE, design_sha256=design_sha256, profile_sha256=digest(table_path.read_bytes()))
    if seal != expected:
        raise ValueError("--dev-profile does not match this design, its source files or its own PROFILE.csv")
    return pd.read_csv(table_path, float_precision="round_trip").to_dict("records")


def gate_rows(profile, ceiling):
    """One row per projected workload with their total against the explicit ceiling in seconds."""
    total = math.fsum(row["projected_seconds"] for row in profile)
    gate = WITHIN if total <= ceiling else OVER
    return [dict(workload=row["workload"], planned_bases=row["planned_bases"],
                 projected_seconds=row["projected_seconds"], total_projected_seconds=total, max_seconds=ceiling,
                 gate=gate) for row in profile]


def claims(key):
    """Identity, access and claim of one readout; only the fresh analytic reading carries a Ville bound."""
    arm, reading, rule = key
    analytic, (capital, failed) = rule == ANALYTIC, CLAIMS[arm]
    return dict(
        arm=arm, reading=reading, reading_role="PRIMARY" if reading == TWO_SIDED else "DIAGNOSTIC",
        decision_rule=rule, decision="CAPITAL_GE_INVERSE_LEVEL" if analytic else "LOG_CAPITAL_GT_CAL_CUTOFF",
        capital_property=capital, failed_assumption=failed, access=ACCESS[arm],
        guarantee=pair.EXCHANGEABLE if analytic else e0.GUARANTEES[e0.EMPIRICAL],
        ville_bound=center.LEVEL if analytic else None, reference_vectors_per_base=VECTORS[arm],
        reference_uses_per_path=SCORE_DAYS)


def identity(key, cuts):
    """Claim columns of one readout beside its frozen cutoff."""
    return dict(claims(key), **{name: cuts[key][name] for name in ("nominal_alpha", "cutoff", "attainable")})


def prealarms(days):
    """(n,) flags of a first hit before ONSET for hit days (n,)."""
    return (days > 0) & (days < ONSET)


def hold_rows(cuts, hold):
    """One HOLD row per readout: attained risk, prealarms and first-hit classes over independent bases."""
    rows = []
    for key in READOUTS:
        days = hold[key][0]
        rows.append(dict(
            **identity(key, cuts), n_base=days.size, n_paths=days.size,
            **i09.rate("observed_risk", (days > 0).sum(), days.size),
            **i09.rate("prealarm", prealarms(days).sum(), days.size), **e0.class_counts(days)))
    return rows


def attained_risk(table):
    """{readout: observed HOLD events, denominator, estimate and Wilson limits}."""
    return {(row["arm"], row["reading"], row["decision_rule"]): {
        name: row[f"observed_risk_{name}"] for name in center.RATE} for row in table}


def outcome_rows(cuts, alt, risk):
    """One ALT row per readout: base and path counts, both signs apart, and intervals over sign-averaged bases."""
    rows = []
    for key in READOUTS:
        days = alt[key]
        early = prealarms(days[0])
        rows.append(dict(
            **identity(key, cuts), **{f"hold_risk_{name}": value for name, value in risk[key].items()},
            n_base=days.shape[1], n_paths=days.size, **e0.class_counts(days),
            **i09.rate("prealarm", early.sum(), early.size),
            **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
               for name, value in mean_interval(values).items()},
            mean_delay_given_useful=center.useful_delay(days),
            mean_delay_given_useful_plus=center.useful_delay(days[0]),
            mean_delay_given_useful_minus=center.useful_delay(days[1]), **i09.sign_columns(days)))
    return rows


def first_hit_rows(role, hits):
    """One row per injected shift and base with the one-based first hit, or -1, of every readout."""
    columns = {"__".join(key).lower(): days for key, days in hits.items()}
    return [dict(role=role, base=base, shift=shift, **{name: int(days[s, base]) for name, days in columns.items()})
            for s, shift in enumerate(SHIFTS[role]) for base in range(next(iter(hits.values())).shape[1])]


def paired_rows(hold, alt, risk):
    """Two-sided per-base differences at the realized cutoffs: HOLD crossings, then sign-averaged ALT outcomes."""
    rows = []
    for (role, hits), (group, *sides) in product((("HOLD", hold), ("ALT", alt)), CONTRASTS):
        keys = [(arm, TWO_SIDED, rule) for arm, rule in sides]
        values = [dict(e0.crossings(hits[key][0]) if role == "HOLD" else base_outcomes(hits[key]),
                       PREALARM=prealarms(hits[key][0]).astype(float)) for key in keys]
        for outcome in values[0]:
            difference = values[0][outcome] - values[1][outcome]
            rows.append(dict(
                role=role, contrast_group=group, arm=keys[0][0], decision_rule=keys[0][2], reference_arm=keys[1][0],
                reference_decision_rule=keys[1][2], reading=TWO_SIDED, outcome=outcome, n_base=difference.size,
                n_nonzero=int(np.count_nonzero(difference)), **mean_interval(difference),
                **{f"{side}_hold_risk_{name}": value for side, key in zip(("arm", "reference"), keys)
                   for name, value in risk[key].items()},
                comparison="NOT_MATCHED_RISK", scope="CONDITIONAL_ON_THE_REALIZED_CUTOFFS", status="PRESPECIFIED"))
    return rows


def run_pilot(seed, save, sizes):
    """Save the CAL cutoffs, then all HOLD readings, and only then draw the paired ALT bases."""
    cost = []

    def draw(role, read):
        ledger = []
        values = cohort(seed, role, sizes[f"n_{role.lower()}"], read, ledger)
        cost.extend(cost_rows(role, role, ledger))
        return values

    cuts = cut_records(draw("CAL", maxima))
    save("CALIBRATION", [dict(claims(key), **record) for key, record in cuts.items()])
    hold = draw("HOLD", reader(cuts))
    table = hold_rows(cuts, hold)
    save("HOLD", table)
    save("HOLD_FIRST_HITS", first_hit_rows("HOLD", hold))
    risk = attained_risk(table)
    alt = draw("ALT", reader(cuts))
    save("OUTCOMES", outcome_rows(cuts, alt, risk))
    save("ALT_FIRST_HITS", first_hit_rows("ALT", alt))
    save("PAIRED", paired_rows(hold, alt, risk))
    save("COST", cost)


def design_record(seed, sizes):
    """JSON-ready plan of one design, hashed to match a DEV profile with its pilot."""
    sources = (__file__, *(module.__file__ for module in (pair, center, i09, e0)))
    return dict(
        stage="IA_DEC27_C11_REFERENCE_BUDGET", status="ONE BOUNDED SYNTHETIC GAUSSIAN K20 EXPERIMENT", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                         machine=platform.machine()),
        source_sha256={Path(name).name: digest(Path(name).read_bytes()) for name in sources},
        source=dict(
            observations="K20 INDEPENDENT STANDARD GAUSSIAN COORDINATES, IID OVER 375 DAYS, SHARED BY ALL ARMS",
            shifts=SHIFTS["ALT"], coordinate=1, persistence="FROM DAY 126 TO DAY 375",
            pairing="BOTH ALT SIGNS OF A BASE SHARE ITS OBSERVATION NOISE AND THE REFERENCES OF EACH ARM"),
        score=dict(
            factor="1 + TANH(+/-A'(X_T - R_T)), UNCHANGED FROM IA-PAIR", coefficient=i09.COEFFICIENT,
            start_days=e0.START_DAYS, start_weights=e0.START_WEIGHTS,
            two_sided="0.5 * PLUS_CAPITAL + 0.5 * MINUS_CAPITAL OVER COMPLETE PATHS"),
        references=dict(
            schemes={
                FRESH: "311 INDEPENDENT N(0, I20) VECTORS PER BASE, EACH READ ON ONE DAY",
                REUSED: "ONE N(0, I20) VECTOR PER BASE, READ ON ALL 311 SCORED DAYS",
                CORRELATED: "311 VECTORS OF A STATIONARY GAUSSIAN AR(1) PATH, EACH READ ON ONE DAY"},
            ar1_coefficient=RHO, one_day_covariance="I20 IN EVERY ARM",
            vectors_per_base=dict(VECTORS), uses_per_path=SCORE_DAYS, access=dict(ACCESS),
            revelation="VECTOR J ENTERS THE SCORE ON DAY 65 + J; THE REUSED VECTOR IS REVEALED ON DAY 65",
            depletion="EVERY SCHEDULED READ IS COUNTED, ALSO AFTER AN ALARM",
            excluded="NO FIT, NORMALIZATION, SELECTION OR ADVANCE SCAN READS A REFERENCE"),
        validity=dict(
            fresh="GIVEN THE PAST, (X_T, R_T) IS EXCHANGEABLE UNDER THE IID NULL AND R_T IS UNSEEN BEFORE DAY T",
            controls="THE OTHER ARMS BREAK THAT CONDITION AND CARRY NO MARTINGALE OR VILLE CLAIM",
            empirical="CAL CUTOFFS ARE MARGINAL OVER EXCHANGEABLE CAL AND HOLD EPOCHS OF THE SAME ARM",
            observed="OBSERVED RISKS ARE FINITE-SAMPLE ALARM RATES AND PROVE NO BOUND"),
        readouts=[claims(key) for key in READOUTS],
        contrasts=[dict(group=group, arm=arm, reference=reference) for group, arm, reference in CONTRASTS],
        calibration=dict(
            alpha=ALPHA, rule="STRICT RANK CUTOFF OF THE DAY 65..375 MAXIMUM, SEPARATE FOR EACH ARM AND READING",
            rank="K = CEIL((N + 1)(1 - ALPHA))", cutoff_unit="NATURAL LOG OF CAPITAL",
            analytic=dict(arm=FRESH, level=center.LEVEL, threshold=center.THRESHOLD, uses_cal=False)),
        information=dict(
            unit="NATS", paths=(OBSERVED, PAIRED_PATH, DIFFERENCE), horizons=(TWO_DAYS, USEFUL_PATH, FULL_PATH),
            mean="COORDINATE ONE; 0 ON DAYS 65..125 AND THE SHIFT FROM DAY 126; THE OTHER 19 COORDINATES ADD 0",
            covariance="I FOR X, V FOR THE DISTINCT REFERENCES AND I + S V S' FOR X - S R",
            use="GENERATOR-SIDE DIAGNOSTIC; IT FEEDS NO SCORE AND IS NOT POWER"),
        streams=dict(
            namespace=NAMESPACE, roles=ROLES, streams=STREAMS,
            key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE, STREAM, BASE)); CODES FROM 1"),
        clock=dict(length=LENGTH, first_scored=FIRST_DAY, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   loss="DAY - 125 FOR A USEFUL FIRST HIT, 125 OTHERWISE", onset_reset=False),
        gate=dict(
            first_run="DEV ONLY; A SEAL BINDS PROFILE.CSV TO THIS DESIGN AND ITS SOURCE FILES",
            pilot="NEEDS THAT SEAL AND A CEILING ON PROJECTED CAL + HOLD + ALT SECONDS",
            probes=dict(WORKLOADS), repeated="CAL AND HOLD PROBES REGENERATE THE SAME DEV_NULL BASES",
            excluded="TABLES, EXPORT AND ANALYTIC CHECKS ARE NOT PROJECTED"),
        order="DESIGN, EXACT, INFORMATION, GATE, CAL, CALIBRATION, HOLD, THEN ALT",
        uncertainty=dict(
            rates="WILSON 95, POINTWISE, OVER INDEPENDENT BASES",
            paired="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS; ZERO WIDTH WHEN NO BASE DIFFERS",
            scope="CONDITIONAL ON THE REALIZED CAL CUTOFFS; NO MULTIPLICITY CORRECTION"))


def main(argv=None):
    """Run DEV only by default; run the pilot only behind a matching DEV seal and an explicit ceiling."""
    parser = argparse.ArgumentParser(description="IA-C11 fresh, reused and correlated Gaussian references.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--dev-profile", type=Path, help="completed DEV output of this design; starts the pilot")
    parser.add_argument("--max-seconds", type=float, help="ceiling on the projected CAL, HOLD and ALT seconds")
    args = parser.parse_args(argv)
    sizes, ceiling = {name: getattr(args, name) for name in SIZES}, args.max_seconds
    if (args.output.exists() or args.seed < 0 or sizes["n_dev"] < 1 or sizes["n_cal"] < MIN_CAL
            or min(sizes["n_hold"], sizes["n_alt"]) < 2):
        parser.error(f"need a new output, seed >= 0, a DEV base, {MIN_CAL} CAL bases and two HOLD and ALT bases")
    if (args.dev_profile is None) != (ceiling is None):
        parser.error("the pilot needs both --dev-profile and --max-seconds; the DEV run takes neither")
    if ceiling is not None and not 0.0 < ceiling < math.inf:
        parser.error("--max-seconds must be positive and finite")
    plan = design_record(args.seed, sizes)
    design_sha256, admitted = digest(json.dumps(plan, sort_keys=True, allow_nan=False).encode()), None
    if args.dev_profile is not None:
        try:
            admitted = admitted_profile(args.dev_profile, design_sha256)
        except ValueError as error:
            parser.error(str(error))
    args.output.mkdir(parents=True)
    record = dict(plan, design_sha256=design_sha256, mode="DEV_ONLY" if admitted is None else "PILOT",
                  max_seconds=ceiling)
    (args.output / "DESIGN.json").write_text(json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    for name, rows in (("EXACT", exact_rows()), ("INFORMATION", information_rows())):
        save(name, rows)
        require_checks(rows)
    if admitted is None:
        profile, cost = profile_tables(args.seed, sizes)
        save("PROFILE", profile)
        save("DEV_COST", cost)
        seal = dict(status=DEV_COMPLETE, design_sha256=design_sha256,
                    profile_sha256=digest((args.output / "PROFILE.csv").read_bytes()))
        (args.output / "SEAL.json").write_text(json.dumps(seal, indent=2, sort_keys=True) + "\n")
        return 0
    gate = gate_rows(admitted, ceiling)
    save("GATE", gate)
    if gate[0]["gate"] != WITHIN:
        print(f"gate refused: {gate[0]['total_projected_seconds']:.1f} s projected", file=sys.stderr, flush=True)
        return 1
    run_pilot(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
