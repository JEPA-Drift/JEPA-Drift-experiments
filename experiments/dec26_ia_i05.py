"""December 26 IA I05: the R1 penalty with and without the injected mean in its covariance state.

Score: both arms share the rows Y_t, the coefficient a_t = C_t^-1 theta_t and the linear term a_t'Y_t of full R1.
Arms: the penalty is a_t'C_t a_t / 2 with the observable C_t, or a_t'Q_t a_t / 2 with a PRIVILEGED Q_t. Q_t is the
same shrunk second moment of the same 64 earlier rows after removing the known injected shift from them.
Held: divisors, loadings, scored rows, window means and a_t come once from the observed path, shift included.
Limits: Q_t reads generator truth. It is a paired shift-removed historical state with its FIT error, not the true
conditional covariance, and no deployable method is claimed to remove the target.
Null: without a shift both states, paths and cutoffs coincide exactly; this is checked on DEV, CAL and HOLD.
Order: DEV checks and diagnostic, CAL cutoffs and HOLD risk are each written before the next role is drawn.
"""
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
from experiments.dec26_ia_i01 import PREFIX, PROBE, SCORED, STRATA, TIME_LIMIT, TOLERANCE, deliveries
from experiments.dec26_ia_i03 import IDENTITY_TOLERANCE, linear_term, make_inputs, strata_cells
from experiments.ia_day_attenuation import BY_OFFSET, MATCHED, PERSISTENT, Injected, inject, interval_columns
from experiments.ia_day_attenuation import EPISODES as DECLARED_EPISODES
from experiments.ia_day_attenuation import outcomes as episode_outcomes
from experiments.ia_day_design import ALT_ROLES, K20, ROLES, STRONG_J, Observed, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, MEANING
from experiments.ia_day_variance_score import (
    BURN, FORMULA, GEOMETRY, MEMORY, OPERATOR, direction, outcomes, past_covariance, variance_path, window_means,
    working_increments)
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START, page_path
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LR_FAMILIES, ONSET, WINDOWS, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, DEV, NO_SHIFT, SUITE = 2026122605, "DEV_ALT", "NO_SHIFT", "BOTH_ARMS"
SIZES = MappingProxyType(dict(n_dev=32, n_cal=256, n_hold=512, n_alt=128))
ROLE_SIZES = MappingProxyType({DEV: "n_dev", **SCORED})
OBSERVED, PRIVILEGED = "OBSERVED_R1", "PRIVILEGED_SHIFT_REMOVED_STATE"
ARMS = MappingProxyType({
    OBSERVED: ("SHRUNK_SECOND_MOMENT_OF_EARLIER_OBSERVED_ROWS", "OBSERVED_ROWS_AND_FIT"),
    PRIVILEGED: ("SAME_ESTIMATE_AFTER_REMOVING_THE_INJECTED_SHIFT", "READS_THE_INJECTED_SHIFT")})
EDGE = "PRIVILEGED_MINUS_OBSERVED"
EPISODES = MappingProxyType({name: DECLARED_EPISODES[name] for name in (PERSISTENT, "EPISODE_32")})
DAYS, CHECK_BATCHES = (126, 127, 134, 142, 157, 158, 166, 174, 190, 221, 222), 8


@dataclass(frozen=True)
class State:
    """R1 coefficient a_t (days, WINDOWS, K) of one path; per arm the state (days, K, K) and its image of a_t."""
    coefficient: np.ndarray
    covariance: dict
    image: dict

    def arrays(self):
        """Every array of the state; the first axis is the day from SCORE_START."""
        return [self.coefficient, *self.covariance.values(), *self.image.values()]

    def penalty(self, arm):
        """(days, WINDOWS) quadratic penalty of one arm at the common coefficient."""
        return 0.5 * np.sum(self.coefficient * self.image[arm], axis=-1)


def labels(arm):
    """Identity columns of one arm with its covariance state and information access."""
    state, access = ARMS[arm]
    return dict(arm=arm, covariance_state=state, access=access, privileged=arm == PRIVILEGED,
                deployable=arm != PRIVILEGED)


def injected_paths(inputs, role, n):
    """Yield ((stratum, episode), operators, Injected); both episodes of an ALT role come from one raw path."""
    for (_, stratum), operators, raw, law in deliveries(inputs, role, n):
        shifted, observed = role in ALT_ROLES, Observed(operators.fit.canonical(raw), operators.fit)
        delta = law.shift[:len(raw) // 2 if shifted else len(raw), ONSET - 1]
        for episode, duration in (EPISODES if shifted else {NO_SHIFT: EPISODES[PERSISTENT]}).items():
            yield (stratum, episode), operators, inject(observed, delta, duration)


def mapped_shift(operators, item, divisors):
    """PRIVILEGED (paths, LENGTH, K) injected shift in units of Y: the divisors and map of the observed path."""
    return (item.shift / divisors) @ operators.fitted[GEOMETRY].whitener.T


def path_state(rows, means, mapped):
    """State of one path (LENGTH, K); a_t never reads the mapped shift and day t reads strictly earlier rows only."""
    observed, removed = (past_covariance(history)[0] for history in (rows, rows - mapped))
    theta, coefficient = direction(means, observed)
    image = {OBSERVED: theta, PRIVILEGED: theta + coefficient @ (removed - observed)}
    return State(coefficient, {OBSERVED: observed, PRIVILEGED: removed}, image)


def bank_path(scores):
    """(paths, LENGTH) joint Page maximum over WINDOWS of increments (paths, days, WINDOWS) from SCORE_START on."""
    members = np.pad(scores.transpose(0, 2, 1), ((0, 0), (0, 0), (BURN, 0)))
    path = page_path(members.reshape(-1, LENGTH)).reshape(members.shape).max(axis=1)
    if not (np.isfinite(scores).all() and np.isfinite(path).all()):
        raise ValueError("non-finite increments or scores")
    return path


def score_arms(operators, item, role, ledger):
    """({arm: (paths, LENGTH) path}, one State per path); the observed rows are normalized and mapped once."""
    Y, divisors = operators.transform(OPERATOR, item.observed.rows)
    with timed(ledger, Y.shape[2], role, SUITE, len(Y)):
        mapped = mapped_shift(operators, item, divisors)
        states = [path_state(*path) for path in zip(Y, window_means(Y), mapped)]
        paths = {arm: bank_path(np.stack([
            working_increments(rows[BURN:], state.image[arm], state.coefficient) for rows, state in zip(Y, states)]))
            for arm in ARMS}
    return paths, states


def cohort(inputs, role, n, reduce, ledger):
    """{(stratum, episode, arm): reduce(arm, path), bases last}; arms, episodes and strata share every base."""
    parts = {}
    for key, operators, item in injected_paths(inputs, role, n):
        for arm, path in score_arms(operators, item, role, ledger)[0].items():
            parts.setdefault((*key, arm), []).append(reduce(arm, path))
    return joined(parts)


def largest(one, two):
    """Largest absolute difference of two arrays."""
    return float(np.abs(np.subtract(one, two)).max())


def state_gap(before, after, days):
    """Largest change of any state array over the first scored days of paired paths."""
    return max(largest(old[:days], new[:days]) for one, two in zip(before, after)
               for old, new in zip(one.arrays(), two.arrays()))


def check_rows(inputs):
    """One row per check, stratum and episode: exact null equality, R1 identities and past-only states."""
    gaps, after = {}, (np.arange(LENGTH) >= PREFIX)[:, None]
    for key, operators, item in injected_paths(inputs, PROBE, BATCH_PATHS):
        paths, states = score_arms(operators, item, PROBE, [])
        gaps[("NULL_PATHS_COINCIDE", *key)] = largest(paths[OBSERVED], paths[PRIVILEGED]), 0.0
        gaps[("NULL_STATES_COINCIDE", *key)] = max(
            largest(group[OBSERVED], group[PRIVILEGED])
            for state in states for group in (state.covariance, state.image)), 0.0
    for key, operators, item in injected_paths(inputs, DEV, batch_size(DEV)):
        rows = item.observed.rows
        moved = Injected(Observed(rows + 4.0 * after, operators.fit), item.shift * (1.0 - 2.0 * after))
        (paths, states), (other, changed) = (score_arms(operators, path, DEV, []) for path in (item, moved))
        Y, _ = operators.transform(OPERATOR, rows)
        gaps[("OBSERVED_ARM_IS_R1", *key)] = largest(paths[OBSERVED], variance_path(Y)[0]), IDENTITY_TOLERANCE
        gaps[("ONE_LINEAR_TERM", *key)] = max(
            largest(linear_term(y, state.coefficient, state.image[arm]),
                    np.sum(state.coefficient * y[BURN:, None], axis=-1))
            for y, state in zip(Y, states) for arm in ARMS), IDENTITY_TOLERANCE
        gaps[("PAST_ONLY_PATHS", *key)] = max(
            largest(paths[arm][:, :PREFIX], other[arm][:, :PREFIX]) for arm in ARMS), TOLERANCE
        gaps[("PAST_ONLY_STATES", *key)] = state_gap(states, changed, PREFIX - BURN + 1), TOLERANCE
        if key[1] == PERSISTENT:
            reference = paths, states
            continue
        offset = ONSET - 1 + EPISODES[key[1]]
        gaps[("EPISODES_SHARE_PATHS_TO_OFFSET", *key)] = max(
            largest(paths[arm][:, :offset], reference[0][arm][:, :offset]) for arm in ARMS), TOLERANCE
        gaps[("EPISODES_SHARE_STATES_TO_OFFSET", *key)] = state_gap(reference[1], states, offset - BURN + 1), TOLERANCE
    return [dict(
        role=PROBE if episode == NO_SHIFT else DEV, background=GARCH_T7, stratum=stratum, episode=episode, check=check,
        max_abs_gap=gap, tolerance=tolerance, holds=gap <= tolerance)
        for (check, stratum, episode), (gap, tolerance) in gaps.items()]


def penalty_cohort(inputs, n, ledger):
    """{(stratum, episode, arm): (2 signs, DAYS, WINDOWS, n) penalties at the common coefficient} on DEV bases."""
    parts, index = {}, np.subtract(DAYS, SCORE_START)
    for key, operators, item in injected_paths(inputs, DEV, n):
        _, states = score_arms(operators, item, DEV, ledger)
        for arm in ARMS:
            values = np.stack([state.penalty(arm)[index] for state in states], axis=-1)
            signed = np.moveaxis(values.reshape(len(DAYS), len(WINDOWS), 2, -1), 2, 0)
            parts.setdefault((*key, arm), []).append(signed)
    return joined(parts)


def penalty_rows(table):
    """Offline DEV rows of the signed penalty difference; its positive and negative parts are never merged."""
    rows = []
    for stratum, episode in product(STRATA, EPISODES):
        observed, removed = (table[stratum, episode, arm] for arm in (OBSERVED, PRIVILEGED))
        for (i, day), (w, window) in product(enumerate(DAYS), enumerate(WINDOWS)):
            gap = observed[:, i, w] - removed[:, i, w]
            rows.append(dict(
                role=DEV, background=GARCH_T7, stratum=stratum, episode=episode, day=day, window=window,
                n_base=gap.shape[1], sign="OBSERVED_MINUS_PRIVILEGED", access=TRUTH_ACCESS,
                share_positive=float((gap > 0.0).mean()), share_negative=float((gap < 0.0).mean()),
                **interval_columns(dict(
                    observed_penalty=observed[:, i, w].mean(axis=0), privileged_penalty=removed[:, i, w].mean(axis=0),
                    difference=gap.mean(axis=0), plus_shift_difference=gap[0], minus_shift_difference=gap[1],
                    positive_part=np.maximum(gap, 0.0).mean(axis=0), negative_part=np.minimum(gap, 0.0).mean(axis=0)))))
    return rows


def common_null(table):
    """Whether both arms have exactly the same null values, CAL maxima or HOLD hit days, in every stratum."""
    return all(np.array_equal(table[name, NO_SHIFT, OBSERVED], table[name, NO_SHIFT, PRIVILEGED]) for name in STRATA)


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha: both stratum cutoffs, their maximum and its CAL exceedances."""
    return [dict(background=GARCH_T7, **labels(arm), **record, **{
        f"cal_events_{name.lower()}": quiet_risk(cal[name, NO_SHIFT, arm], record["cutoff"])[0] for name in STRATA})
        for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per arm, alpha and stratum: attained epoch risk, pointwise Wilson bounds and hit classes."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in STRATA:
            days = hold[stratum, NO_SHIFT, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                background=GARCH_T7, stratum=stratum, **labels(arm), **{name: record[name] for name in CUT},
                n_hold=n, events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def risk_table(risk):
    """{(stratum, arm, alpha): HOLD row}."""
    return {(row["stratum"], row["arm"], row["nominal_alpha"]): row for row in risk}


def base_values(days, episode):
    """{outcome: (n,) per-base value} of first-hit days (2, n), signs averaged; recall by the offset if transient."""
    return {**episode_outcomes(days, EPISODES[episode]), **outcomes(days)}


def outcome_rows(cuts, hits, risk):
    """One ALT row per stratum, episode, arm and alpha beside its HOLD risk; intervals are over bases."""
    null, rows = risk_table(risk), []
    for (stratum, episode, arm), blocks in hits.items():
        offset = ONSET + EPISODES[episode]
        for record, days in zip(cuts[arm], blocks):
            held = null[stratum, arm, record["nominal_alpha"]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                background=GARCH_T7, stratum=stratum, episode=episode, last_shift_day=offset - 1, **labels(arm),
                declared_j=STRONG_J, j_meaning=MEANING[GARCH_T7], **{name: record[name] for name in CUT},
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                max_stratum_hold_risk=held["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category), count_useful_after_offset=int((useful & (days >= offset)).sum()),
                **interval_columns({name.lower(): values for name, values in base_values(days, episode).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base privileged-minus-observed differences at the common cutoffs, both signs averaged first."""
    null, rows = risk_table(risk), []
    for stratum, episode, (m, record) in product(STRATA, EPISODES, enumerate(cuts[OBSERVED])):
        alpha = record["nominal_alpha"]
        own, reference = (base_values(hits[stratum, episode, arm][m], episode) for arm in (PRIVILEGED, OBSERVED))
        for outcome, values in own.items():
            gap = values - reference[outcome]
            rows.append(dict(
                background=GARCH_T7, stratum=stratum, episode=episode, nominal_alpha=alpha, attainable=record["attainable"],
                edge=EDGE, arm=PRIVILEGED, reference_arm=OBSERVED, privileged=True, outcome=outcome, n_base=len(gap),
                **mean_interval(gap), bases_negative=int((gap < 0.0).sum()), bases_zero=int((gap == 0.0).sum()),
                bases_positive=int((gap > 0.0).sum()), arm_hold_risk=null[stratum, PRIVILEGED, alpha]["risk"],
                reference_hold_risk=null[stratum, OBSERVED, alpha]["risk"], comparison=MATCHED, status="EXPLORATORY"))
    return rows


def profile_row(inputs, sizes, limit, setup):
    """Projected seconds of the whole plan from one DEV_NULL batch of both strata plus the elapsed setup."""
    start = time.perf_counter()
    cohort(inputs, PROBE, BATCH_PATHS, lambda arm, path: path_maxima(path), [])
    seconds = time.perf_counter() - start
    planned = sum(-(-sizes[size] // batch_size(role)) * (len(EPISODES) if role in ALT_ROLES else 1)
                  for role, size in ROLE_SIZES.items())
    projected = setup + seconds * (planned + CHECK_BATCHES)
    return dict(
        probe_role=PROBE, probe_bases=BATCH_PATHS, setup_seconds=setup, probe_seconds=seconds, planned_batches=planned,
        check_batches=CHECK_BATCHES, projected_seconds=projected, limit_seconds=limit, within_limit=projected <= limit)


def run_study(seed, save, sizes, limit=TIME_LIMIT):
    """Call save(name, rows) as tables complete; return COMPLETE, OVER_TIME_LIMIT or the violated check."""
    start, ledger = time.perf_counter(), []
    inputs = make_inputs(seed)
    profile = profile_row(inputs, sizes, limit, time.perf_counter() - start)
    save("PROFILE", [profile])
    if not profile["within_limit"]:
        return "OVER_TIME_LIMIT"
    checks = check_rows(inputs)
    save("CHECKS", checks)
    if not all(row["holds"] for row in checks):
        return "CHECK_VIOLATION"
    save("PENALTY", penalty_rows(penalty_cohort(inputs, sizes["n_dev"], ledger)))
    cal = cohort(inputs, "CAL", sizes["n_cal"], lambda arm, path: path_maxima(path), ledger)
    cuts = MappingProxyType({
        arm: calibrate({name: cal[name, NO_SHIFT, arm] for name in STRATA}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    if not common_null(cal):
        return "COMMON_NULL_VIOLATION"
    hold = cohort(inputs, "HOLD", sizes["n_hold"], lambda arm, path: first_hits(path, cuts[arm]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    if not common_null(hold):
        return "COMMON_NULL_VIOLATION"
    hits = cohort(inputs, "ALT", sizes["n_alt"],
                  lambda arm, path: first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1), ledger)
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))
    save("COST", cost_rows(ledger))
    return "COMPLETE"


def design_record(seed, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells = strata_cells()
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DEC26_I05_COVARIANCE_STATE_EXPOSURE", status="EXPLORATORY", width=K20, sizes=dict(sizes),
        initial=cells["QUARTER_X2"].name, seconds_limit=limit, batch_paths=BATCH_PATHS, numpy=np.__version__,
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM",
        formula=dict(
            r1=dict(FORMULA), source="experiments/ia_day_variance_score.py, IMPORTED UNCHANGED",
            observed="L(T, W) = A_T' Y_T - A_T' C_T A_T / 2, THE FULL R1 INCREMENT",
            privileged="L(T, W) = A_T' Y_T - A_T' Q_T A_T / 2 WITH THE SAME A_T AND Y_T",
            q="Q_T = THE S_T, H_T AND C_T FORMULAS ON Y_S - G0 (DELTA_S / (D0 R_S)), S = T - 64 .. T - 1",
            fixed="R_S, G0, Y_T, M_T, THETA_T AND A_T COME FROM THE OBSERVED PATH, SHIFT INCLUDED"),
        arms={arm: labels(arm) for arm in ARMS}, edges={EDGE: f"{PRIVILEGED} MINUS {OBSERVED}"},
        strata={stratum: cell.name for stratum, cell in cells.items()},
        data=dict(base["data"], noise={GARCH_T7: CONVENTIONS[GARCH_T7]}, j_meaning=MEANING[GARCH_T7]),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, memory=MEMORY, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        episodes=dict(
            durations=dict(EPISODES), transient="SAME RAW PATH MINUS ITS INJECTED SHIFT FROM DAY 126 + DURATION",
            after_offset="NUISANCE SCALE KEPT; RMS, MEAN, COVARIANCE AND PAGE STATES CARRIED TO DAY 375"),
        endpoints=dict(
            first_hit="ONE FIRST STRICT HIT PER PATH FROM DAY 65; A PREALARM STAYS A PREALARM",
            capped_loss="DAY - 125 ON DAYS 126..250, ELSE 125, FOR BOTH DURATIONS",
            by_offset=f"{BY_OFFSET}: THAT FIRST HIT ON DAYS 126..157; EPISODE_32 ONLY"),
        clock=dict(
            base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False, offset_reset=False),
        calibration=dict(
            base["calibration"], strata=STRATA,
            scope="THE LARGER OF THE CLEAN AND QUARTER_X2 CAL CUTOFFS AT EACH ALPHA, EQUAL IN BOTH ARMS",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        checks=dict(
            roles=(PROBE, DEV), null_tolerance=0.0, past_tolerance=TOLERANCE, identity_tolerance=IDENTITY_TOLERANCE,
            rule="ANY FAILED CHECK STOPS THE RUN BEFORE CAL; UNEQUAL NULL ARMS STOP IT AFTER CAL OR HOLD"),
        diagnostic=dict(
            role=DEV, days=DAYS, difference="A_T' C_T A_T / 2 - A_T' Q_T A_T / 2, SIGNED, PER WINDOW",
            use="DESCRIPTIVE; NOTHING IS TUNED ON IT"),
        role_roots={role: str(root_seed(seed, K20, role, "NOISE")) for role in ROLES},
        roles=dict(
            probe=PROBE, diagnostic=DEV, calibration="CAL", null="HOLD", alternative="ALT", undrawn=("NORM",),
            choices="NONE; NOTHING IS SELECTED ON HOLD OR ALT, AND ONLY CAL SETS CUTOFFS"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS; ARMS, EPISODES AND STRATA SHARE BASES",
            hold="WILSON 95, POINTWISE", alt="NORMAL 95 OVER BASES", paired="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading=dict(
            score="A WORKING SCORE WITH EMPIRICAL CUTOFFS: NO LIKELIHOOD, E-PROCESS OR ARL STATEMENT",
            privileged="A GENERATOR-ONLY SHIFT-REMOVED HISTORICAL STATE, NOT THE TRUE CONDITIONAL COVARIANCE",
            retained="FIT ESTIMATION ERROR, SHIFTED DIVISORS AND THE OBSERVED PREDICTABLE MEAN REMAIN IN BOTH ARMS",
            deployment="NO DEPLOYABLE METHOD IS CLAIMED TO REMOVE THE TARGET"),
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("OTHER_BACKGROUNDS", "OTHER_AMPLITUDES", "OTHER_DURATIONS", "K97", "NATIVE_DATA", "FIGURES"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA I05 R1 penalty with and without the injected mean.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    valid_limit = 0.0 < args.max_seconds <= TIME_LIMIT
    if args.output.exists() or args.seed < 0 or not valid_limit or min(sizes.values()) < 2:
        parser.error(f"need a new output directory, seed >= 0, a limit in (0, {TIME_LIMIT}] and two bases per role")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, save, sizes, args.max_seconds)
    print(status, file=sys.stderr, flush=True)
    return int(status != "COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
