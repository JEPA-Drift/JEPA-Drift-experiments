"""F28-I06: a bounded variable-stake bet on an odd feature of innovations about the true conditional centre.

Commands, in two separate invocations:
  python -m experiments.dec28_ia_f28_i06 dev --output DEV
  python -m experiments.dec28_ia_f28_i06 pilot --output PILOT --binding DEV/BINDING.json
      --binding-sha256 DIGEST --max-seconds CEILING
Null: X_t = c_t + s_t e_t with c_t = m + 0.4 X_(t-1), a declared scale s_t > 0 and bivariate Gaussian e_t.
Input: r_t = (X_t - c_t) / s_t uses the TRUE c_t, and z_t = (r_t0, tanh(r_t1)) is odd in r_t.
One step: given the past, r_t and -r_t have the same law, while the direction a and stake_t are fixed. Hence
E[tanh(a' z_t) | past] = 0 and F_t = 1 +/- stake_t tanh(a' z_t) has conditional mean one. WITNESS.csv enumerates this.
Complete capital: the accepted 16 starts and two signs own fixed shares of one unit. An unopened start keeps its share
at one, and nothing is reinvested or reset. The mixture is a test martingale from capital one, so Ville's inequality
gives P(capital ever >= 1 / alpha) <= alpha.
Separate readings: the same capital and a bilateral Page path also get strict CAL cutoffs for one 375-day epoch. Those
two are rank statements over exchangeable epochs. Page sums working increments and is not an e-process.
Limits: one synthetic law with a known centre and scale. Estimated centres and raw AR rows about zero are F28-I07.
"""
import os

for _var, _value in dict(
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_CBWR="COMPATIBLE").items():
    os.environ[_var] = _value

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

from experiments import dec26_ia_center as center
from experiments import dec27_ia_c07_run as c07
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import (
    CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, first_hit, mean_interval)
from experiments.dec26_ia_i09 import rate
from experiments.dec27_ia_c07_run import write_json
from experiments.dec27_ia_c14_calibration_scope import GateError, file_digest
from experiments.dec27_ia_c16 import peak_rss_mib
from experiments.dec28_ia_f28_i05 import base_values, file_digests, sign_groups
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import gaussian_increments, page_path
from experiments.pca_info_direction_run import day_counts
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.monitors.odd_feature_bet import CONTRACT, log_odd_bet_factors
from jepadrift.pipelines import save_fair_csv

TASK, ROOT, NAMESPACE, ALPHA = "F28-I06", 2026122806, 0x46323836, 0.05
ROLES = MappingProxyType(dict(DEV_NULL=1, DEV_ALT=2, CAL=3, HOLD=4, ALT=5))
SIZES = MappingProxyType(dict(DEV_NULL=128, DEV_ALT=64, CAL=512, HOLD=1024, ALT=128))
WORKLOADS = MappingProxyType(dict(CAL="DEV_NULL", HOLD="DEV_NULL", ALT="DEV_ALT"))
SIGN_VALUES, NO_PULSE = MappingProxyType(dict(zip(c07.SIGNS, (1.0, -1.0)))), "NO_PULSE"
K, BATCH_PATHS, REPEATS, UNIT_TOLERANCE = 2, 64, 3, 1e-12
AR, INTERCEPT, CORRELATION = 0.4, (0.5, -0.25), 0.5
SCALE_BASE, SCALE_SWING, SCALE_PERIOD = (1.0, 2.0), 0.5, 25
DIRECTION, STAKE_FLOOR, STAKE_SPAN = (0.6, 0.8), 0.4, 0.4
WORKING_SHIFT, PULSE = (0.24, 0.32), (0.4, 0.4)
COIN_DAYS, COIN_POINT = (65, 66, 67, 81), (0.8, 0.5)
SCORES = CAPITAL, PAGE = "COMPLETE_START_SIGN_LOG_CAPITAL", "BILATERAL_PAGE_WORKING_SCORE"
PEAK, FINAL = "EPOCH_MAXIMUM", "FINAL_VALUE"
LIFETIME, CAPITAL_EPOCH, PAGE_EPOCH = "CAPITAL_LIFETIME_20", "CAPITAL_EPOCH_CAL", "PAGE_EPOCH_CAL"
THEOREM = "TEST MARTINGALE FROM CAPITAL ONE: ODD FEATURE, SYMMETRY ABOUT THE TRUE CONDITIONAL CENTRE, PREDICTABLE BET"
RANK = "EXCHANGEABLE CAL AND NEW EPOCHS; NO MEAN-ONE OR ANYTIME CLAIM IS USED"
EPOCH_SCOPE = "P(EPOCH MAXIMUM > CUTOFF) <= 0.05 MARGINALLY OVER CAL, DAYS 1..375 ONLY"
PROTOCOLS = MappingProxyType({
    LIFETIME: dict(score=CAPITAL, operator=">=", basis=THEOREM, risk_scope="P(EVER CAPITAL >= 20) <= 0.05"),
    CAPITAL_EPOCH: dict(score=CAPITAL, operator=">", basis=RANK, risk_scope=EPOCH_SCOPE),
    PAGE_EPOCH: dict(score=PAGE, operator=">", basis=RANK, risk_scope=EPOCH_SCOPE)})
CONTRASTS = (
    ("BOUNDARY_ON_ONE_CAPITAL", CAPITAL_EPOCH, LIFETIME), ("SCORE_UNDER_ONE_EPOCH_RULE", PAGE_EPOCH, CAPITAL_EPOCH),
    ("DIFFERENT_SCORE_AND_GUARANTEE", PAGE_EPOCH, LIFETIME))
UNMATCHED = "ATTAINED_RISKS_AND_GUARANTEES_DIFFER_NOT_A_MATCHED_RISK_COMPARISON"
INTERVAL = "NORMAL_95_OVER_BASES_SIGNS_AVERAGED_FIRST_GIVEN_THE_CUTOFFS"
MEAN_ONE, ABOVE_ONE = "EQUALS_ONE", "EXCEEDS_ONE"
DEV_COMPLETE, COMPLETE = "DEV_PROFILE_COMPLETE", "PILOT_COMPLETE"
BLOCKED = "BLOCKED_BY_THE_RUNTIME_GATE_BEFORE_ANY_FINAL_DRAW"
REPO = Path(__file__).resolve().parents[1]
CODE = (
    "experiments/dec28_ia_f28_i06.py", "jepadrift/monitors/odd_feature_bet.py", "jepadrift/monitors/eprocess.py",
    "experiments/dec26_ia_center.py", "experiments/dec26_ia_i09.py", "experiments/ia_day_evidence.py",
    "experiments/dec27_ia_c07_run.py", "experiments/dec28_ia_f28_i05.py", "experiments/pca_info_direction.py",
    "experiments/pca_info_direction_run.py", "experiments/pca_ia_continuous.py", "experiments/audit_shape_runner.py",
    "jepadrift/pipelines.py", "jepadrift/stats/intervals.py", "experiments/dec27_ia_c14_calibration_scope.py")


def seed_sequence(role, base):
    """SeedSequence of one role and base; no sign, score, protocol or batch enters the key."""
    return np.random.SeedSequence([ROOT, NAMESPACE], spawn_key=(ROLES[role], base))


def generator(role, base):
    """Generator of the innovations of one role and base."""
    return np.random.default_rng(seed_sequence(role, base))


def role_keys():
    """{role: hex state words of its base 0 key}, which identify the role streams without drawing from them."""
    return {role: seed_sequence(role, 0).generate_state(4).astype("<u4").tobytes().hex() for role in ROLES}


def innovations(role, bases):
    """(B, LENGTH, K) unit-variance Gaussian innovations with one fixed correlation, independent over days."""
    raw = np.stack([generator(role, base).standard_normal((LENGTH, K)) for base in bases])
    second = CORRELATION * raw[..., 0] + math.sqrt(1.0 - CORRELATION ** 2) * raw[..., 1]
    return np.stack([raw[..., 0], second], axis=-1)


def scales():
    """(LENGTH, K) declared positive scales, a function of the calendar day only."""
    wave = 1.0 + SCALE_SWING * np.sin(2.0 * np.pi * np.arange(1, LENGTH + 1) / SCALE_PERIOD)
    return wave[:, None] * np.array(SCALE_BASE)


def conditional_centre(previous):
    """True null conditional centre of a row given the previous observed row; day 1 follows a zero row."""
    return np.array(INTERCEPT) + AR * previous


def observe(noise, sign=0.0):
    """(B, LENGTH, K) observed rows; sign * PULSE moves the scaled innovation mean on days ONSET..USEFUL_LAST only."""
    moved, spread, rows = noise.copy(), scales(), np.empty_like(noise)
    moved[:, ONSET - 1:USEFUL_LAST] += sign * np.array(PULSE)
    previous = np.zeros((len(noise), K))
    for day in range(LENGTH):
        previous = conditional_centre(previous) + spread[day] * moved[:, day]
        rows[:, day] = previous
    return rows


def centred_innovations(rows):
    """(B, LENGTH, K) rows about their true conditional centre over the declared scale; day t reads rows up to t."""
    previous = np.zeros_like(rows)
    previous[:, 1:] = rows[:, :-1]
    return (rows - conditional_centre(previous)) / scales()


def odd_features(r):
    """(B, LENGTH, K) fixed odd feature (r0, tanh(r1))."""
    return np.stack([r[..., 0], np.tanh(r[..., 1])], axis=-1)


def stakes(r):
    """(B, LENGTH) stakes in [0.4, 0.8], an even function of the previous innovation only; day 1 reads a zero one."""
    energy = np.zeros(r.shape[:2])
    energy[:, 1:] = np.sum(r[:, :-1] ** 2, axis=-1)
    return STAKE_FLOOR + STAKE_SPAN * np.exp(-0.5 * energy)


def log_factors(r):
    """{sign component: (B, LENGTH) log factor}; the minus component takes the opposite stake on the same feature."""
    z, stake = odd_features(r), stakes(r)
    return {center.PLUS: log_odd_bet_factors(z, DIRECTION, stake),
            center.MINUS: log_odd_bet_factors(z, DIRECTION, -stake)}


def complete_capital(r):
    """(B, LENGTH) accepted log capital of all starts and both signs, unopened starts included at one."""
    return center.capital_paths(log_factors(r))[center.TWO_SIDED]


def bilateral_page(z):
    """(B, LENGTH) larger Page path of the fixed Gaussian working increments at +/- WORKING_SHIFT, from day 65."""
    shift = np.array(WORKING_SHIFT)
    return np.maximum(*(page_path(gaussian_increments(z, sign * shift)) for sign in (1.0, -1.0)))


def score_paths(rows):
    """{score: (B, LENGTH) path} of observed rows and the public null law; no pulse, sign, onset or offset enters."""
    r = centred_innovations(rows)
    return {CAPITAL: complete_capital(r), PAGE: bilateral_page(odd_features(r))}


def summaries(paths):
    """{(score, reading): (B,)} maximum over the complete epoch, days 1..375, and value on the last day."""
    return {(score, name): values for score, path in paths.items()
            for name, values in ((PEAK, path.max(axis=1)), (FINAL, path[:, -1]))}


def reader(cuts):
    """read(paths): {protocol: (B,) first day or -1}; capital >= 20 for the lifetime rule, score > cutoff for CAL."""
    def read(paths):
        index = first_alarm(paths[CAPITAL], 1.0 / ALPHA)
        return {LIFETIME: np.where(index < 0, -1, index + 1),
                CAPITAL_EPOCH: first_hit(paths[CAPITAL], cuts[CAPITAL]),
                PAGE_EPOCH: first_hit(paths[PAGE], cuts[PAGE])}

    return read


def hold_reader(cuts):
    """HOLD reading: the first days of every protocol beside the epoch summaries of the same paths."""
    read = reader(cuts)
    return lambda paths: {**read(paths), **summaries(paths)}


def cohort(role, n, read, check=c07.no_check):
    """({key: (signs, n) values of read(paths)}, innovation SHA-256); both ALT signs of a base share its draw."""
    signs = tuple(SIGN_VALUES.values()) if role.endswith("ALT") else (0.0,)
    parts, state = {}, hashlib.sha256()
    for bases in c07.batches(n, BATCH_PATHS):
        check(role)
        noise = innovations(role, bases)
        state.update(noise.astype("<f8").tobytes())
        values = [read(score_paths(observe(noise, sign))) for sign in signs]
        for key in values[0]:
            parts.setdefault(key, []).append(np.stack([value[key] for value in values]))
    return {key: np.concatenate(blocks, axis=1) for key, blocks in parts.items()}, state.hexdigest()


def witness_innovations():
    """(16, LENGTH, K) equally likely paths: on COIN_DAYS a fair sign reflects a point whose size the past fixes."""
    coins = np.array(list(product((1.0, -1.0), repeat=len(COIN_DAYS))))
    paths, size = np.zeros((len(coins), LENGTH, K)), np.ones(len(coins))
    for coin, day in zip(coins.T, COIN_DAYS):
        paths[:, day - 1] = (coin * size)[:, None] * np.array(COIN_POINT)
        size = np.where(coin > 0.0, 1.5, 0.75)
    return paths


def witness_rows():
    """Exact two-point means: each factor given every past, the complete capital, and a same-day stake that fails."""
    r, rows = witness_innovations(), []
    factors, capital, z = log_factors(r), complete_capital(r), odd_features(r)

    def add(quantity, component, day, means, claim):
        rows.append(dict(
            quantity=quantity, component=component, day=day, n_pasts=means.size, smallest_mean=float(means.min()),
            largest_mean=float(means.max()), claim=claim, law="FAIR TWO-POINT REFLECTION GIVEN THE PAST; NO DRAW"))

    for (j, day), (sign, values) in product(enumerate(COIN_DAYS), factors.items()):
        means = np.exp(values[:, day - 1]).reshape(2 ** j, 2, -1).mean(axis=(1, 2))
        add("CONDITIONAL_FACTOR", sign, day, means, MEAN_ONE)
    for day in (1, *COIN_DAYS, LENGTH):
        means = np.exp(capital[:, day - 1]).mean(keepdims=True)
        add("COMPLETE_CAPITAL", center.TWO_SIDED, day, means, MEAN_ONE)
    peeking = np.exp(log_odd_bet_factors(z, DIRECTION, np.sign(z @ np.array(DIRECTION))))
    control = peeking[:, COIN_DAYS[0] - 1].mean(keepdims=True)
    add("SAME_DAY_STAKE_CONTROL", center.PLUS, COIN_DAYS[0], control, ABOVE_ONE)
    return rows


def require_witness(rows):
    """Stop before any draw unless every exact mean is one and the same-day control is not."""
    for row in rows:
        error = max(abs(row["smallest_mean"] - 1.0), abs(row["largest_mean"] - 1.0))
        if (error <= UNIT_TOLERANCE) != (row["claim"] == MEAN_ONE):
            raise RuntimeError(f"witness failed: {row['quantity']} on day {row['day']}")


def capital_rows():
    """Initial capital by day: opened and unopened shares of the accepted start grid always total one unit."""
    rows = []
    for day in (1, *e0.START_DAYS, LENGTH):
        opened = math.fsum(w for start, w in zip(e0.START_DAYS, e0.START_WEIGHTS) if start <= day)
        unopened = math.fsum(w for start, w in zip(e0.START_DAYS, e0.START_WEIGHTS) if start > day)
        rows.append(dict(
            day=day, starts_opened=sum(start <= day for start in e0.START_DAYS), initial_capital_opened=opened,
            initial_capital_unopened=unopened, initial_capital_total=opened + unopened, weight_per_sign=0.5))
    return rows


def claims(name, cuts):
    """Score, operator, basis, risk scope and cutoff of one protocol; only the lifetime rule has an analytic bound."""
    protocol, lifetime = PROTOCOLS[name], name == LIFETIME
    return dict(
        protocol=name, **protocol, nominal_alpha=ALPHA, lifetime_bound=ALPHA if lifetime else math.nan,
        cutoff=math.log(1.0 / ALPHA) if lifetime else cuts[protocol["score"]])


def calibration_rows(fitted, cal):
    """One row per protocol: strict CAL rank and cutoff, or the fixed lifetime threshold, with its CAL crossings."""
    cuts, rows = {score: cutoff for score, (cutoff, _) in fitted.items()}, []
    for name, protocol in PROTOCOLS.items():
        row, peaks = claims(name, cuts), cal[protocol["score"], PEAK][0]
        lifetime, cutoff = name == LIFETIME, row["cutoff"]
        rank = None if lifetime else fitted[protocol["score"]][1]
        crossed = peaks >= cutoff if lifetime else peaks > cutoff
        rows.append(dict(
            row, uses_cal=not lifetime, n_cal=peaks.size, rank_k=rank, attainable=lifetime or rank <= peaks.size,
            cal_events=int(crossed.sum()), cal_at_cutoff=int((peaks == cutoff).sum())))
    return rows


def maxima_rows(role, values):
    """One row per score: atom of the epoch maximum at its initial value, exact ties and final values of null paths."""
    rows = []
    for score in SCORES:
        peaks, final = values[score, PEAK][0], values[score, FINAL][0]
        rows.append(dict(
            role=role, score=score, n_base=peaks.size,
            **rate("max_atom", (np.abs(peaks) <= UNIT_TOLERANCE).sum(), peaks.size),
            atom="EPOCH MAXIMUM AT THE INITIAL SCORE ZERO, WITHIN 1E-12",
            largest_exact_tie=int(np.unique(peaks, return_counts=True)[1].max()),
            median_epoch_maximum=float(np.median(peaks)), largest_epoch_maximum=float(peaks.max()),
            median_final_value=float(np.median(final)),
            mean_final_capital=float(np.exp(final).mean()) if score == CAPITAL else math.nan))
    return rows


def hold_rows(cuts, hold):
    """Attained null risk, null prealarms and first-hit classes of every protocol beside its own claim."""
    rows = []
    for name in PROTOCOLS:
        days = hold[name][0]
        category, _ = endpoint(days)
        rows.append(dict(
            claims(name, cuts), **rate("hold_risk", (days > 0).sum(), days.size),
            **rate("hold_prealarm", (category == "PRE_ONSET").sum(), days.size), **day_counts(category)))
    return rows


def risk_columns(table):
    """{protocol: its own HOLD events, denominators, estimates and Wilson limits}."""
    return {row["protocol"]: {name: value for name, value in row.items() if name.startswith("hold_")}
            for row in table}


def outcome_rows(cuts, alt, risk):
    """Signed and pooled ALT first-hit classes, capped loss and delay given a useful hit, beside the HOLD risk."""
    rows = []
    for name in PROTOCOLS:
        for sign, days in sign_groups(alt[name]):
            rows.append(dict(
                claims(name, cuts), sign=sign, n_base=days.shape[1], **c07.reading(days), **risk[name],
                **{f"{outcome.lower()}_{stat}": value for outcome, values in base_values(days).items()
                   for stat, value in mean_interval(values).items()}, interval=INTERVAL))
    return rows


def base_crossings(days):
    """{outcome: (n,)} null crossings of the whole epoch and before ONSET, per base."""
    return dict(CROSSING=(days > 0).mean(axis=0), PREALARM=((days > 0) & (days < ONSET)).mean(axis=0))


def paired_rows(role, hits, risk):
    """Per-base own-minus-reference differences of every contrast, with both attained HOLD risks and risk scopes."""
    null, rows = role == "HOLD", []
    groups, outcomes = (lambda days: [(NO_PULSE, days)], base_crossings) if null else (sign_groups, base_values)
    for contrast, own, other in CONTRASTS:
        for (sign, days), (_, reference) in zip(groups(hits[own]), groups(hits[other])):
            left, right = outcomes(days), outcomes(reference)
            for outcome in left:
                change = left[outcome] - right[outcome]
                rows.append(dict(
                    role=role, contrast=contrast, protocol=own, reference_protocol=other, sign=sign, outcome=outcome,
                    n_base=change.size, n_own_larger=int((change > 0).sum()),
                    n_reference_larger=int((change < 0).sum()), **mean_interval(change), **risk[own],
                    **{f"reference_{key}": value for key, value in risk[other].items()}, interval=INTERVAL,
                    own_scope=PROTOCOLS[own]["risk_scope"], reference_scope=PROTOCOLS[other]["risk_scope"], comparison=UNMATCHED))
    return rows


def profile_rows(begun):
    """Separate CAL, HOLD and ALT projections from the slowest repeat on DEV keys; DEV readings are discarded."""
    peaks, _ = cohort("DEV_NULL", SIZES["DEV_NULL"], summaries)
    cuts = {score: strict_cutoff(peaks[score, PEAK][0], ALPHA)[0] for score in SCORES}
    readers = dict(CAL=summaries, HOLD=hold_reader(cuts), ALT=reader(cuts))
    setup, rows = time.perf_counter() - begun, []
    for workload, role in WORKLOADS.items():
        seconds = []
        for _ in range(REPEATS):
            start = time.perf_counter()
            cohort(role, SIZES[role], readers[workload])
            seconds.append(time.perf_counter() - start)
        rows.append(dict(
            workload=workload, probe_role=role, probe_bases=SIZES[role], repeats=REPEATS, slowest_seconds=max(seconds),
            planned_bases=SIZES[workload], projected_seconds=max(seconds) / SIZES[role] * SIZES[workload]))
    total = setup + math.fsum(row["projected_seconds"] for row in rows)
    return [dict(row, setup_seconds=setup, pilot_projected_seconds=total, process_peak_rss_mib=peak_rss_mib())
            for row in rows]


def design():
    """JSON-ready plan fixed before any draw, sources and role keys included; its digest ties DEV to the pilot."""
    return dict(
        task=TASK, status="ONE_BOUNDED_SYNTHETIC_PILOT", root=ROOT, namespace=NAMESPACE, roles=dict(ROLES),
        role_keys=role_keys(), sizes=dict(SIZES), batch_paths=BATCH_PATHS, repeats=REPEATS,
        key="SEEDSEQUENCE([ROOT, NAMESPACE], SPAWN_KEY=(ROLE, BASE)); SIGNS, SCORES AND PROTOCOLS SHARE ITS DRAW",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(REPO / name) for name in CODE},
        null=dict(
            centre="TRUE CONDITIONAL CENTRE INTERCEPT + AR * PREVIOUS OBSERVED ROW, AFTER A ZERO ROW", ar=AR,
            intercept=INTERCEPT, innovation_correlation=CORRELATION, scale_base=SCALE_BASE,
            scale="BASE * (1 + SWING * SIN(2 PI DAY / PERIOD))", scale_swing=SCALE_SWING, scale_period=SCALE_PERIOD),
        bet=dict(
            contract=dict(CONTRACT), feature="(R0, TANH(R1))", direction=DIRECTION,
            stake="FLOOR + SPAN * EXP(-|R(T - 1)|^2 / 2)", stake_floor=STAKE_FLOOR, stake_span=STAKE_SPAN),
        proof=dict(
            one_step="R AND -R SHARE ONE LAW GIVEN THE PAST, SO THE ODD BOUNDED TERM HAS MEAN ZERO AND F MEAN ONE",
            mixture="FIXED SHARES OF ONE UNIT KEEP MEAN ONE; VILLE BOUNDS THE LIFETIME CROSSING",
            witness="WITNESS.CSV: EXACT TWO-POINT MEANS FOR EVERY PAST, AND A SAME-DAY STAKE THAT BREAKS THEM"),
        capital=dict(
            source="DEC26_IA_CENTER.CAPITAL_PATHS", start_days=e0.START_DAYS, start_weights=e0.START_WEIGHTS,
            sign_weight=0.5, unopened="HELD AT ONE", reinvestment="NONE", onset_reset=False),
        page=dict(
            increment="THETA' (Z - THETA / 2)", working_shift=WORKING_SHIFT, start_day=SCAN_START,
            reading="WORKING SCORE; NOT AN E-PROCESS"),
        protocols={name: dict(protocol) for name, protocol in PROTOCOLS.items()},
        calibration=dict(alpha=ALPHA, rule="K = CEIL((N + 1)(1 - ALPHA)) OF DAY 1..375 MAXIMA, STRICT >"),
        alternative=dict(
            pulse=PULSE, unit="SHIFT OF THE SCALED INNOVATION MEAN", first_day=ONSET, last_day=USEFUL_LAST,
            signs=dict(SIGN_VALUES), access="GENERATOR ONLY; THE CONDITIONAL CENTRE FOLLOWS THE OBSERVED ROWS"),
        endpoint=dict(length=LENGTH, useful=(ONSET, USEFUL_LAST), loss="DAY - 125 IF USEFUL, ELSE CAP", cap=CAP),
        contrasts=CONTRASTS, intervals=dict(rates="WILSON_95", means=INTERVAL, multiplicity="NONE"),
        excluded="ESTIMATED CENTRE, RAW AR ABOUT ZERO; RESERVED FOR F28-I07",
        order=("DESIGN", "WITNESS", "CAL", "SEAL", "HOLD", "ALT"))


def design_hash():
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode()).hexdigest()


def reviewed_binding(path, digest):
    """The reviewed BINDING.json of an intact DEV profile of this exact plan; GateError on anything else."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("the binding is missing or is not the reviewed file")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("status") != DEV_COMPLETE or record.get("design_hash") != design_hash():
        raise GateError("the binding has another design, code, environment or size plan")
    found = file_digests(path.parent)
    if any(found.get(name) != value for name, value in record["files"].items()):
        raise GateError("a DEV file changed after the binding was written")
    return record


def run_dev(output, save, begun):
    """Draw DEV roles only, then write BINDING.json, whose presence marks a completed profile."""
    rows = profile_rows(begun)
    save("PROFILE", rows)
    write_json(output / "BINDING.json", dict(
        status=DEV_COMPLETE, task=TASK, design_hash=design_hash(), role_keys=role_keys(),
        projected_seconds_by_workload={row["workload"]: row["projected_seconds"] for row in rows},
        projected_seconds=rows[0]["pilot_projected_seconds"], files=file_digests(output)))


def run_pilot(output, save, check):
    """Seal every CAL cutoff before HOLD is drawn and save every HOLD table before ALT is drawn."""
    costs = []

    def staged(role, read):
        start = time.perf_counter()
        values, fingerprint = cohort(role, SIZES[role], read, check)
        costs.append(dict(
            role=role, n_base=SIZES[role], role_key=role_keys()[role], innovations_sha256=fingerprint,
            seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib()))
        return values

    save("CAPITAL", capital_rows())
    cal = staged("CAL", summaries)
    fitted = {score: strict_cutoff(cal[score, PEAK][0], ALPHA) for score in SCORES}
    cuts = MappingProxyType({score: cutoff for score, (cutoff, _) in fitted.items()})
    save("CALIBRATION", calibration_rows(fitted, cal))
    save("CAL_MAXIMA", maxima_rows("CAL", cal))
    write_json(output / "SEAL.json", dict(
        status="CAL_SEALED_BEFORE_HOLD", design_hash=design_hash(), role_keys=role_keys(),
        innovations_sha256=costs[0]["innovations_sha256"], cutoffs=dict(cuts),
        ranks={score: rank for score, (_, rank) in fitted.items()}, files=file_digests(output)))
    hold = staged("HOLD", hold_reader(cuts))
    table = hold_rows(cuts, hold)
    risk = risk_columns(table)
    save("HOLD", table)
    save("HOLD_MAXIMA", maxima_rows("HOLD", hold))
    save("HOLD_PAIRED", paired_rows("HOLD", hold, risk))
    alt = staged("ALT", reader(cuts))
    save("OUTCOMES", outcome_rows(cuts, alt, risk))
    save("PAIRED", paired_rows("ALT", alt, risk))
    save("COST", costs)


def main(argv=None):
    """Command-line entry point: 0 completed, 3 blocked before any final draw, 4 stopped at the ceiling."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I06 bounded odd-feature bet under the true conditional centre.")
    modes = parser.add_subparsers(dest="mode", required=True)
    dev = modes.add_parser("dev", help="time every workload on DEV roles and write the binding")
    pilot = modes.add_parser("pilot", help="draw CAL, HOLD and ALT behind a reviewed binding")
    for command in (dev, pilot):
        command.add_argument("--output", type=Path, required=True, help="new output directory")
    pilot.add_argument("--binding", type=Path, required=True, help="BINDING.json of the reviewed DEV profile")
    pilot.add_argument("--binding-sha256", required=True, help="digest of the binding that was reviewed")
    pilot.add_argument("--max-seconds", type=float, required=True, help="ceiling on elapsed plus projected seconds")
    args = parser.parse_args(argv)
    final, gate, invocation = args.mode == "pilot", None, dict(mode=args.mode)
    if args.output.exists():
        parser.error("need a new output directory")
    if final:
        if not (math.isfinite(args.max_seconds) and args.max_seconds > 0.0):
            parser.error("--max-seconds must be finite and positive")
        try:
            binding = reviewed_binding(args.binding, args.binding_sha256)
        except GateError as error:
            parser.error(str(error))
        clock = c07.WallClock(begun, args.max_seconds)
        gate = clock.gate(binding["projected_seconds"])
        invocation.update(binding_sha256=args.binding_sha256, max_seconds=args.max_seconds)
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", dict(design(), design_hash=design_hash(), invocation=invocation))

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status, code = COMPLETE if final else DEV_COMPLETE, 0
    if final and not gate["passed"]:
        status, code = BLOCKED, 3
    else:
        witness = witness_rows()
        save("WITNESS", witness)
        require_witness(witness)
        try:
            if final:
                run_pilot(args.output, save, clock.check)
            else:
                run_dev(args.output, save, begun)
        except c07.WallCeilingError as stop:
            status, code = f"STOPPED_AT_THE_CEILING_BEFORE_A_{stop}_BATCH", 4
    write_json(args.output / "STATUS.json", dict(
        status=status, gate=gate, elapsed_seconds=time.perf_counter() - begun, files=file_digests(args.output)))
    if code == 0 and not final:
        print(f"BINDING sha256 {file_digest(args.output / 'BINDING.json')}", file=sys.stderr, flush=True)
    print(status, file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
