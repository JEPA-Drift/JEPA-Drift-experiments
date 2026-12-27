"""F28-I07: the F28-I06 odd bet and Page score read about true, absent and estimated conditional centres.

Commands, in two separate invocations:
  python -m experiments.dec28_ia_f28_i07 dev --output DEV
  python -m experiments.dec28_ia_f28_i07 pilot --output PILOT --binding DEV/BINDING.json
      --binding-sha256 DIGEST --max-seconds CEILING
Processes: with e_t iid N(0, R) and a declared scale s_t, MDS rows are s_t e_t and AR rows are s_t Y_t, where
Y_t = 0.4 Y_(t-1) + sqrt(1 - 0.16) e_t and Y_0 ~ N(0, R). Each day has the law N(0, s_t R s_t) under both.
Filtration: Y_0 is drawn apart from every e_t and disclosed before day 1, then each day discloses its observed row.
Given that past, Y_t has centre 0.4 Y_(t-1); its marginal centre zero is not its conditional centre.
Valid arms: MDS about zero and AR about its true centre have residual e_t, which is symmetric given the past. Their
F28-I06 capital is a test martingale. They share e_t, so their scores agree up to roundoff and are one experiment.
Invalid arms: AR about zero, and AR about a centre fitted on one clean FIT. Given a past that puts the residual law
at c + U with U symmetric and c > 0 in both coordinates, E tanh(a' z) = E[tanh(a' z(U + c)) - tanh(a' z(U - c))] / 2
is positive, because the odd map rises in each coordinate. The factor mean is then above one for one stake sign.
Readings: capital 20 carries a 0.05 lifetime bound in the valid arms only. Strict CAL cutoffs of one 375-day epoch
are rank statements in every arm. No average run length is assessed; C18 keeps that claim for its own procedure.
Limits: one Gaussian law, one coefficient, one pulse and one FIT draw, on which the fitted arm is conditional.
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
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_ia_center as center
from experiments import dec27_ia_c07_run as c07
from experiments import dec28_ia_f28_i06 as i06
from experiments.audit_shape_runner import CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, mean_interval
from experiments.dec27_ia_c07_run import write_json
from experiments.dec27_ia_c14_calibration_scope import GateError, file_digest
from experiments.dec27_ia_c16 import peak_rss_mib
from experiments.dec28_ia_f28_i05 import base_values, file_digests, sign_groups
from experiments.ia_day_design import read_only
from experiments.pca_ia_continuous import strict_cutoff
from jepadrift.pipelines import save_fair_csv

TASK, ROOT, NAMESPACE, ALPHA, K = "F28-I07", 2026122807, 0x46323837, i06.ALPHA, i06.K
ROLES = MappingProxyType(dict(DEV_FIT=1, DEV_NULL=2, DEV_ALT=3, FIT=4, CAL=5, HOLD=6, ALT=7))
SIZES = MappingProxyType(dict(DEV_NULL=128, DEV_ALT=64, CAL=512, HOLD=1024, ALT=128))
STREAMS = MappingProxyType(dict(INITIAL=1, NOISE=2))
WORKLOADS, BATCH_PATHS, REPEATS = i06.WORKLOADS, 64, 3
RHO = 0.4
GAIN = math.sqrt(1.0 - RHO ** 2)
CORRELATION = read_only(np.array([[1.0, i06.CORRELATION], [i06.CORRELATION, 1.0]]))
PROCESSES = MDS, AR = "MARTINGALE_DIFFERENCE", "STATIONARY_AR"
ARMS = MDS_ZERO, AR_TRUE, AR_RAW, AR_FIT = (
    "MDS_ABOUT_TRUE_ZERO", "AR_ABOUT_TRUE_CENTRE", "AR_UNFILTERED_ABOUT_ZERO", "AR_ABOUT_FROZEN_FIT_CENTRE")
VALID = (MDS_ZERO, AR_TRUE)
ACCESS = MappingProxyType({
    MDS_ZERO: "TRUE CONDITIONAL CENTRE ZERO AND DECLARED SCALE",
    AR_TRUE: "TRUE CONDITIONAL CENTRE RHO TIMES THE PREVIOUS NORMALIZED ROW, WITH DECLARED SCALES",
    AR_RAW: "MARGINAL CENTRE ZERO AND MARGINAL SCALE; THE DISCLOSED PAST IS IGNORED",
    AR_FIT: "INTERCEPT AND SLOPE OF ONE CLEAN FIT, FROZEN BEFORE CAL; DECLARED SCALES"})
CENTRE_CONTRASTS = (
    ("UNFILTERED_MINUS_TRUE_CENTRE", AR_RAW, AR_TRUE), ("FROZEN_FIT_MINUS_TRUE_CENTRE", AR_FIT, AR_TRUE),
    ("TRUE_CENTRE_AR_MINUS_MDS", AR_TRUE, MDS_ZERO))
CONTRASTS = (
    *((name, (own, protocol), (other, protocol))
      for (name, own, other), protocol in product(CENTRE_CONTRASTS, i06.PROTOCOLS)),
    *(("PAGE_MINUS_CAPITAL_EPOCH", (arm, i06.PAGE_EPOCH), (arm, i06.CAPITAL_EPOCH)) for arm in ARMS))
MATCHED = "MATCHED_CONDITIONAL_INFORMATION_AT_UNMATCHED_ATTAINED_HOLD_RISK"
IDENTITY = "SAME_INNOVATIONS_AND_SCORES_UP_TO_ROUNDOFF_AN_IDENTITY_CHECK_NOT_A_REPLICATION"
NO_BASIS = "NONE: THE USED CENTRE IS NOT THE CONDITIONAL CENTRE, SO THE MEAN-ONE ARGUMENT FAILS"
COUNTERFACTUAL = "DESCRIPTIVE COUNTERFACTUAL AT CAPITAL 20; NO LIFETIME, EPOCH OR ANYTIME BOUND"
MEAN_ONE_VALID = "VALID: SYMMETRY ABOUT THE TRUE CONDITIONAL CENTRE AND PREDICTABLE STAKES"
MEAN_ONE_INVALID = "INVALID: NO CONDITIONAL MEAN-ONE FACTOR ABOUT THIS CENTRE"
MEAN_ONE_PAGE = "NOT CLAIMED: PAGE IS A WORKING SCORE"
ARL = "NOT ASSESSED IN THIS BOUNDED DESIGN; C18 CLAIMS STAY WITH THE C18 PROCEDURE"
BELOW_ONE, STRADDLES = "BELOW_ONE", "BELOW_OR_ABOVE_ONE_DEPENDING_ON_THE_PAST"
TOLERANCE = i06.UNIT_TOLERANCE
MEAN_CLAIMS = MappingProxyType({
    i06.MEAN_ONE: lambda low, high: max(abs(low - 1.0), abs(high - 1.0)) <= TOLERANCE,
    i06.ABOVE_ONE: lambda low, high: low > 1.0 + TOLERANCE,
    BELOW_ONE: lambda low, high: high < 1.0 - TOLERANCE,
    STRADDLES: lambda low, high: low < 1.0 - TOLERANCE and high > 1.0 + TOLERANCE})
WITNESS_DAYS, REFLECTED = (65, 66), (i06.COIN_POINT, tuple(-value for value in i06.COIN_POINT))
SKEWED = tuple((value, value) for value in (2.0, -1.0, -1.0))
RESPONSE_DAYS = (125, 126, 127, 130, 135, 250, 251, 252, 255, 260, 375)
DEV_COMPLETE, COMPLETE, BLOCKED = i06.DEV_COMPLETE, i06.COMPLETE, i06.BLOCKED
CODE = ("experiments/dec28_ia_f28_i07.py", "experiments/ia_day_design.py", *i06.CODE)


class Centre(NamedTuple):
    """Intercept, slope on the previous normalized row and spread that standardize the rows of one process."""
    process: str
    intercept: np.ndarray
    slope: np.ndarray
    spread: float


KNOWN = MappingProxyType({
    MDS_ZERO: Centre(MDS, read_only(np.zeros(K)), read_only(np.zeros(K)), 1.0),
    AR_TRUE: Centre(AR, read_only(np.zeros(K)), read_only(np.full(K, RHO)), GAIN),
    AR_RAW: Centre(AR, read_only(np.zeros(K)), read_only(np.zeros(K)), 1.0)})


def seed_sequence(role, base, stream):
    """SeedSequence of one role, base and stream; sign, process, arm and protocol never enter the key."""
    return np.random.SeedSequence([ROOT, NAMESPACE], spawn_key=(ROLES[role], base, STREAMS[stream]))


def generator(role, base, stream):
    """Generator of one role, base and stream."""
    return np.random.default_rng(seed_sequence(role, base, stream))


def role_keys():
    """{role: {stream: hex state words of its base 0 key}}, read without drawing from any stream."""
    return {role: {stream: seed_sequence(role, 0, stream).generate_state(4).astype("<u4").tobytes().hex()
                   for stream in STREAMS} for role in ROLES}


def draw(role, bases):
    """((B, K) initial states, (B, LENGTH, K) innovations): independent N(0, R) vectors from two separate streams."""
    raw = np.stack([np.concatenate([
        generator(role, base, stream).standard_normal((days, K))
        for stream, days in (("INITIAL", 1), ("NOISE", LENGTH))]) for base in bases])
    second = i06.CORRELATION * raw[..., 0] + math.sqrt(1.0 - i06.CORRELATION ** 2) * raw[..., 1]
    rows = np.stack([raw[..., 0], second], axis=-1)
    return rows[:, 0], rows[:, 1:]


def observe(initial, noise, sign=0.0):
    """{process: (B, LENGTH, K) rows} of shared innovations; sign * PULSE moves them on days ONSET..USEFUL_LAST."""
    moved, latent, state = noise.copy(), np.empty_like(noise), initial
    moved[:, ONSET - 1:USEFUL_LAST] += sign * np.array(i06.PULSE)
    for day in range(LENGTH):
        state = RHO * state + GAIN * moved[:, day]
        latent[:, day] = state
    return {MDS: i06.scales() * moved, AR: i06.scales() * latent}


def residual(rows, initial, centre):
    """(B, LENGTH, K) standardized residuals; day t reads rows up to t and the disclosed initial state only."""
    y = rows / i06.scales()
    previous = np.concatenate([initial[:, None], y[:, :-1]], axis=1)
    return (y - centre.intercept - centre.slope * previous) / centre.spread


def residuals(observed, initial, centres):
    """{arm: residuals} of the observed rows of each arm's own process about its own frozen centre."""
    return {arm: residual(observed[centre.process], initial, centre) for arm, centre in centres.items()}


def fit_centre(role):
    """Frozen per-coordinate least-squares AR centre of one clean epoch; the declared scales are not estimated."""
    initial, noise = draw(role, (0,))
    y = observe(initial, noise)[AR][0] / i06.scales()
    previous = np.concatenate([initial, y[:-1]])
    level = previous.mean(axis=0)
    slope = np.sum((previous - level) * y, axis=0) / np.sum((previous - level) ** 2, axis=0)
    return Centre(AR, read_only(y.mean(axis=0) - slope * level), read_only(slope), GAIN)


def centre_maps(fitted):
    """Frozen {arm: centre}: the three known centres and the one fitted centre shared by every later role."""
    return MappingProxyType({**KNOWN, AR_FIT: fitted})


def score_paths(r):
    """{score: (B, LENGTH) path} of the unchanged F28-I06 capital and Page readouts of standardized residuals."""
    return {i06.CAPITAL: i06.complete_capital(r), i06.PAGE: i06.bilateral_page(i06.odd_features(r))}


def cohort(role, n, reads, centres, check=c07.no_check):
    """({arm: {key: (signs, n) values}}, draw SHA-256); arms, processes and both ALT signs of a base share its draw."""
    signs = tuple(i06.SIGN_VALUES.values()) if role.endswith("ALT") else (0.0,)
    parts, state = {arm: {} for arm in centres}, hashlib.sha256()
    for bases in c07.batches(n, BATCH_PATHS):
        check(role)
        initial, noise = draw(role, bases)
        state.update(np.concatenate([initial[:, None], noise], axis=1).astype("<f8").tobytes())
        signed = [residuals(observe(initial, noise, sign), initial, centres) for sign in signs]
        for arm in centres:
            values = [reads[arm](score_paths(r[arm])) for r in signed]
            for key in values[0]:
                parts[arm].setdefault(key, []).append(np.stack([value[key] for value in values]))
    return {arm: {key: np.concatenate(blocks, axis=1) for key, blocks in found.items()}
            for arm, found in parts.items()}, state.hexdigest()


def process_of(arm):
    """Process whose rows one arm reads."""
    return MDS if arm == MDS_ZERO else AR


def conditional_kl(process):
    """(LENGTH,) exact Gaussian KL of each raw row given the disclosed past; the same for both signs."""
    spread = {MDS: 1.0, AR: GAIN}[process] * i06.scales()
    shift = np.zeros((LENGTH, K))
    shift[ONSET - 1:USEFUL_LAST] = spread[ONSET - 1:USEFUL_LAST] * np.array(i06.PULSE)
    covariance = spread[:, :, None] * CORRELATION * spread[:, None, :]
    return 0.5 * np.sum(shift * np.linalg.solve(covariance, shift[..., None])[..., 0], axis=1)


def information(process):
    """Largest conditional daily KL and its full-path sum per sign; the common initial law adds zero."""
    daily = conditional_kl(process)
    return dict(alt_conditional_daily_kl=float(daily.max()), alt_full_path_kl=math.fsum(daily))


def information_rows():
    """One row per process with its daily KL inside and outside the pulse and its chain-rule path total."""
    rows = []
    for process in PROCESSES:
        daily = conditional_kl(process)
        pulse = daily[ONSET - 1:USEFUL_LAST]
        rows.append(dict(
            process=process, **information(process), smallest_pulse_day_kl=float(pulse.min()), pulse_days=pulse.size,
            kl_outside_the_pulse=math.fsum(daily) - math.fsum(pulse), initial_state_kl=0.0,
            past="DISCLOSED INITIAL STATE AND ALL EARLIER ROWS", per="SIGN",
            rule="CHAIN RULE: FULL-PATH KL IS THE SUM OF THE CONDITIONAL DAILY KL"))
    return rows


def require_information(rows):
    """Stop before any draw unless both processes carry the same conditional daily and full-path KL."""
    for name in ("alt_conditional_daily_kl", "alt_full_path_kl"):
        if not math.isclose(rows[0][name], rows[1][name], rel_tol=1e-12):
            raise RuntimeError(f"the processes differ in {name}")


def scope(arm, protocol):
    """Claims of one arm and protocol; capital 20 keeps its lifetime bound at a true conditional centre only."""
    declared, lifetime = i06.PROTOCOLS[protocol], protocol == i06.LIFETIME
    claim = dict(basis=declared["basis"], risk_scope=declared["risk_scope"], nominal_alpha=ALPHA,
                 lifetime_bound=ALPHA if lifetime else math.nan)
    if lifetime and arm not in VALID:
        claim = dict(basis=NO_BASIS, risk_scope=COUNTERFACTUAL, nominal_alpha=math.nan, lifetime_bound=math.nan)
    mean_one = MEAN_ONE_VALID if arm in VALID else MEAN_ONE_INVALID
    return dict(
        claim, scope_family="LIFETIME" if lifetime else "ONE_EPOCH_DAYS_1_TO_375",
        mean_one=mean_one if declared["score"] == i06.CAPITAL else MEAN_ONE_PAGE, arl=ARL)


def labels(arm):
    """Identity, process, centre access and matched pulse information of one arm."""
    return dict(arm=arm, process=process_of(arm), centre_access=ACCESS[arm], **information(process_of(arm)))


def scope_rows():
    """One row per arm and protocol with its separate lifetime, epoch and run-length scope."""
    return [dict(
        labels(arm), protocol=protocol, score=declared["score"], operator=declared["operator"], **scope(arm, protocol))
        for arm, (protocol, declared) in product(ARMS, i06.PROTOCOLS.items())]


def arm_rows(tables):
    """Rows of one unchanged F28-I06 table per arm, with every claim replaced by the scope of that arm."""
    return [{**labels(arm), **row, **(scope(arm, row["protocol"]) if "protocol" in row else {})}
            for arm, rows in tables.items() for row in rows]


def finite_paths(outcomes, days):
    """(m ** d, LENGTH, K) equally likely innovation paths: one listed outcome per named day, zero elsewhere."""
    picks = np.array(list(product(outcomes, repeat=len(days))))
    paths = np.zeros((len(picks), LENGTH, K))
    paths[:, np.array(days) - 1] = picks
    return paths


def witness_rows():
    """Exact means: the F28-I06 witness, an AR given and averaged over its past, and a skewed mean-zero innovation."""
    rows = [dict(case="F28_I06_REFLECTION", conditioning="AS IN F28-I06", **row) for row in i06.witness_rows()]

    def add(case, conditioning, quantity, component, day, means, claim, law):
        rows.append(dict(
            case=case, conditioning=conditioning, quantity=quantity, component=component, day=day, n_pasts=means.size,
            smallest_mean=float(means.min()), largest_mean=float(means.max()), claim=claim, law=law))

    noise, (first, day) = finite_paths(REFLECTED, WITNESS_DAYS), WITNESS_DAYS
    initial, fair = np.zeros((len(noise), K)), "AR, FAIR TWO-POINT INNOVATIONS, DISCLOSED INITIAL STATE ZERO"
    observed = observe(initial, noise)[AR]
    for arm, given, mixed in ((AR_TRUE, i06.MEAN_ONE, i06.MEAN_ONE), (AR_RAW, STRADDLES, i06.ABOVE_ONE)):
        r = residual(observed, initial, KNOWN[arm])
        for sign, values in i06.log_factors(r).items():
            means = np.exp(values[:, day - 1]).reshape(len(REFLECTED), -1).mean(axis=1)
            add(arm, "GIVEN THE DISCLOSED PAST", "CONDITIONAL_FACTOR", sign, day, means, given, fair)
            add(arm, "PAST AVERAGED OUT", "FACTOR", sign, day, means.mean(keepdims=True), i06.MEAN_ONE, fair)
        capital = np.exp(i06.complete_capital(r)[:, day - 1]).mean(keepdims=True)
        add(arm, "PAST AVERAGED OUT", "COMPLETE_CAPITAL", center.TWO_SIDED, day, capital, mixed, fair)
    skewed = i06.log_factors(finite_paths(SKEWED, (first,)))
    for sign, claim in ((center.PLUS, BELOW_ONE), (center.MINUS, i06.ABOVE_ONE)):
        mean = np.exp(skewed[sign][:, first - 1]).mean(keepdims=True)
        add("MEAN_ZERO_WITHOUT_REFLECTION", "GIVEN THE PAST", "CONDITIONAL_FACTOR", sign, first, mean, claim,
            "BOTH COORDINATES 2 OR -1 WITH PROBABILITIES 1/3 AND 2/3")
    return rows


def require_witness(rows):
    """Stop before any draw unless every exact mean satisfies its own claim."""
    for row in rows:
        if not MEAN_CLAIMS[row["claim"]](row["smallest_mean"], row["largest_mean"]):
            raise RuntimeError(f"witness failed: {row['case']} {row['quantity']} on day {row['day']}")


def responses(centres):
    """{arm: (LENGTH, K)} exact move of each residual under the plus pulse for any draw; minus gives its negative."""
    initial, still = np.zeros((1, K)), np.zeros((1, LENGTH, K))
    moved, null = (residuals(observe(initial, still, sign), initial, centres) for sign in (1.0, 0.0))
    return {arm: (moved[arm] - null[arm])[0] for arm in centres}


def response_rows(centres):
    """Residual move of every arm around onset and offset beside the conditional KL of the same day."""
    rows = []
    for arm, move in responses(centres).items():
        daily = conditional_kl(process_of(arm))
        for day in RESPONSE_DAYS:
            phase = "BEFORE_ONSET" if day < ONSET else "PULSE" if day <= USEFUL_LAST else "AFTER_OFFSET"
            rows.append(dict(
                labels(arm), day=day, phase=phase, sign="PLUS", conditional_kl_of_the_day=float(daily[day - 1]),
                **{f"residual_move_{i}": float(value) for i, value in enumerate(move[day - 1])},
                unit="STANDARDIZED RESIDUAL; THE MINUS SIGN GIVES THE NEGATIVE MOVE"))
    return rows


def fit_rows(centre):
    """Fitted and true intercept and slope per coordinate with the stationary error of the centre in residual units."""
    return [dict(
        coordinate=i, fit_pairs=LENGTH, intercept=float(a), slope=float(b), true_intercept=0.0, true_slope=RHO,
        rms_centre_error=math.sqrt(a ** 2 + (b - RHO) ** 2) / GAIN, residual_spread=centre.spread,
        use="FROZEN BEFORE CAL AND SHARED BY CAL, HOLD AND ALT; TRUTH IS AN OFFLINE DIAGNOSTIC")
        for i, (a, b) in enumerate(zip(centre.intercept, centre.slope))]


def calibrate(cal):
    """{arm: {score: (strict cutoff, rank)}} of each arm's own CAL epoch maxima."""
    return {arm: {score: strict_cutoff(values[score, i06.PEAK][0], ALPHA) for score in i06.SCORES}
            for arm, values in cal.items()}


def cutoffs(fitted):
    """Read-only {arm: {score: cutoff}} of the calibrated pairs."""
    return MappingProxyType({
        arm: MappingProxyType({score: cutoff for score, (cutoff, _) in found.items()}) for arm, found in fitted.items()})


def both_useful(days, reference):
    """Count of paths with a useful hit in both readings and their mean delay change; it conditions on both hits."""
    (own, loss), (other, baseline) = endpoint(days), endpoint(reference)
    shared = (own == "USEFUL") & (other == "USEFUL")
    change = float((loss - baseline)[shared].mean()) if shared.any() else math.nan
    return dict(n_both_useful=int(shared.sum()), delay_change_both_useful=change)


def paired_rows(role, hits, risk):
    """Per-base own-minus-reference differences with the pulse KL, attained HOLD risk and scope of both sides."""
    null, rows = role == "HOLD", []
    groups, outcomes = ((lambda days: [(i06.NO_PULSE, days)], i06.base_crossings) if null
                        else (sign_groups, base_values))
    for contrast, (own, protocol), (other, reference_protocol) in CONTRASTS:
        pairs = zip(groups(hits[own][protocol]), groups(hits[other][reference_protocol]))
        sides = (("own", own, protocol), ("reference", other, reference_protocol))
        context = {f"{side}_{name}": value for side, arm, rule in sides for name, value in dict(
            arm=arm, protocol=rule, **information(process_of(arm)), **risk[arm][rule],
            risk_scope=scope(arm, rule)["risk_scope"]).items()}
        comparison = IDENTITY if (own, other) == (AR_TRUE, MDS_ZERO) else MATCHED
        for (sign, days), (_, reference) in pairs:
            left, right = outcomes(days), outcomes(reference)
            for outcome in left:
                change = left[outcome] - right[outcome]
                rows.append(dict(
                    role=role, contrast=contrast, sign=sign, outcome=outcome, n_base=change.size,
                    n_own_larger=int((change > 0).sum()), n_reference_larger=int((change < 0).sum()),
                    **mean_interval(change), **({} if null else both_useful(days, reference)), **context,
                    interval=i06.INTERVAL, comparison=comparison))
    return rows


def profile_rows(begun):
    """Separate CAL, HOLD and ALT projections from the slowest repeat on DEV keys; DEV readings are discarded."""
    centres, maxima = centre_maps(fit_centre("DEV_FIT")), dict.fromkeys(ARMS, i06.summaries)
    cuts = cutoffs(calibrate(cohort("DEV_NULL", SIZES["DEV_NULL"], maxima, centres)[0]))
    readers = dict(
        CAL=maxima, HOLD={arm: i06.hold_reader(cuts[arm]) for arm in ARMS},
        ALT={arm: i06.reader(cuts[arm]) for arm in ARMS})
    setup, rows = time.perf_counter() - begun, []
    for workload, role in WORKLOADS.items():
        seconds = []
        for _ in range(REPEATS):
            start = time.perf_counter()
            cohort(role, SIZES[role], readers[workload], centres)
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
        role_keys=role_keys(), streams=dict(STREAMS), sizes=dict(SIZES), batch_paths=BATCH_PATHS, repeats=REPEATS,
        key="SEEDSEQUENCE([ROOT, NAMESPACE], SPAWN_KEY=(ROLE, BASE, STREAM)); PROCESSES, ARMS AND SIGNS SHARE A DRAW",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(i06.REPO / name) for name in CODE},
        processes=dict(
            innovation="IID N(0, R), UNIT VARIANCES", correlation=i06.CORRELATION, ar=RHO, ar_gain=GAIN,
            rows={MDS: "SCALE * E(T)", AR: "SCALE * Y(T), Y(T) = AR * Y(T - 1) + AR_GAIN * E(T)"},
            marginal="N(0, SCALE R SCALE) ON EVERY DAY UNDER BOTH NULLS; THE JOINT LAWS DIFFER",
            initial="Y(0) ~ N(0, R) FROM ITS OWN STREAM, DISCLOSED BEFORE DAY 1, SAME LAW UNDER NULL AND PULSE",
            scale="BASE * (1 + SWING * SIN(2 PI DAY / PERIOD))", scale_base=i06.SCALE_BASE,
            scale_swing=i06.SCALE_SWING, scale_period=i06.SCALE_PERIOD),
        arms=dict(ACCESS), valid_mean_one_arms=VALID,
        fit=dict(
            rows="ONE CLEAN AR EPOCH OF ITS OWN ROLE", pairs=LENGTH, estimator="LEAST SQUARES PER COORDINATE",
            fixed="SCALES AND AR_GAIN", frozen="BEFORE CAL; EVERY FITTED-ARM RESULT IS CONDITIONAL ON THIS DRAW"),
        readouts=dict(
            source="EXPERIMENTS.DEC28_IA_F28_I06, UNCHANGED", bet=dict(i06.CONTRACT), direction=i06.DIRECTION,
            stake_floor=i06.STAKE_FLOOR, stake_span=i06.STAKE_SPAN, start_days=i06.e0.START_DAYS,
            start_weights=i06.e0.START_WEIGHTS, working_shift=i06.WORKING_SHIFT),
        scopes={arm: {name: scope(arm, name)["risk_scope"] for name in i06.PROTOCOLS} for arm in ARMS}, arl=ARL,
        calibration="EACH ARM AND SCORE: K = CEIL((N + 1)(1 - ALPHA)) OF ITS OWN CAL MAXIMA, STRICT >", alpha=ALPHA,
        alternative=dict(
            pulse=i06.PULSE, unit="SHIFT OF THE STANDARDIZED INNOVATION MEAN IN BOTH PROCESSES", first_day=ONSET,
            last_day=USEFUL_LAST, signs=dict(i06.SIGN_VALUES), information={name: information(name) for name in PROCESSES},
            access="GENERATOR ONLY"),
        endpoint=dict(length=LENGTH, score_start=SCAN_START, useful=(ONSET, USEFUL_LAST), cap=CAP),
        contrasts=CONTRASTS, comparisons=dict(default=MATCHED, true_centre_ar_minus_mds=IDENTITY),
        intervals=dict(rates="WILSON_95", means=i06.INTERVAL, multiplicity="NONE"),
        order=("DESIGN", "WITNESS", "INFORMATION", "SCOPES", "FIT", "CAL", "SEAL", "HOLD", "ALT"))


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


def prepare(save):
    """Save the exact witnesses, the matched information and the declared scopes before any draw."""
    for name, rows, require in (("WITNESS", witness_rows(), require_witness),
                                ("INFORMATION", information_rows(), require_information)):
        save(name, rows)
        require(rows)
    save("SCOPES", scope_rows())


def run_dev(output, save, begun):
    """Draw DEV roles only, then write BINDING.json, whose presence marks a completed profile."""
    rows = profile_rows(begun)
    save("PROFILE", rows)
    write_json(output / "BINDING.json", dict(
        status=DEV_COMPLETE, task=TASK, design_hash=design_hash(), role_keys=role_keys(),
        projected_seconds_by_workload={row["workload"]: row["projected_seconds"] for row in rows},
        projected_seconds=rows[0]["pilot_projected_seconds"], files=file_digests(output)))


def run_pilot(output, save, check):
    """Freeze FIT before CAL, seal CAL before HOLD and save every HOLD table before ALT is drawn."""
    start, costs = time.perf_counter(), []
    check("FIT")
    estimate = fit_centre("FIT")
    centres = centre_maps(estimate)
    save("FIT", fit_rows(estimate))
    save("RESPONSE", response_rows(centres))
    costs.append(dict(role="FIT", n_base=1, seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib()))

    def staged(role, reads):
        begun = time.perf_counter()
        values, digest = cohort(role, SIZES[role], reads, centres, check)
        costs.append(dict(
            role=role, n_base=SIZES[role], seconds=time.perf_counter() - begun, draws_sha256=digest,
            process_peak_rss_mib=peak_rss_mib()))
        return values

    cal = staged("CAL", dict.fromkeys(ARMS, i06.summaries))
    fitted = calibrate(cal)
    cuts = cutoffs(fitted)
    save("CALIBRATION", arm_rows({arm: i06.calibration_rows(fitted[arm], cal[arm]) for arm in ARMS}))
    save("CAL_MAXIMA", arm_rows({arm: i06.maxima_rows("CAL", cal[arm]) for arm in ARMS}))
    write_json(output / "SEAL.json", dict(
        status="FIT_AND_CAL_SEALED_BEFORE_HOLD", design_hash=design_hash(), role_keys=role_keys(),
        fit=dict(intercept=estimate.intercept.tolist(), slope=estimate.slope.tolist()),
        cal_draws_sha256=costs[-1]["draws_sha256"], cutoffs={arm: dict(found) for arm, found in cuts.items()},
        ranks={arm: {score: rank for score, (_, rank) in found.items()} for arm, found in fitted.items()},
        files=file_digests(output)))
    hold = staged("HOLD", {arm: i06.hold_reader(cuts[arm]) for arm in ARMS})
    tables = {arm: i06.hold_rows(cuts[arm], hold[arm]) for arm in ARMS}
    risk = {arm: i06.risk_columns(table) for arm, table in tables.items()}
    save("HOLD", arm_rows(tables))
    save("HOLD_MAXIMA", arm_rows({arm: i06.maxima_rows("HOLD", hold[arm]) for arm in ARMS}))
    save("HOLD_PAIRED", paired_rows("HOLD", hold, risk))
    alt = staged("ALT", {arm: i06.reader(cuts[arm]) for arm in ARMS})
    save("OUTCOMES", arm_rows({arm: i06.outcome_rows(cuts[arm], alt[arm], risk[arm]) for arm in ARMS}))
    save("PAIRED", paired_rows("ALT", alt, risk))
    save("COST", costs)


def main(argv=None):
    """Command-line entry point: 0 completed, 3 blocked before any final draw, 4 stopped at the ceiling."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I07 conditional symmetry boundary and odd Page response.")
    modes = parser.add_subparsers(dest="mode", required=True)
    dev = modes.add_parser("dev", help="time every workload on DEV roles and write the binding")
    pilot = modes.add_parser("pilot", help="draw FIT, CAL, HOLD and ALT behind a reviewed binding")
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
        prepare(save)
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
