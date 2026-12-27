"""DEC27 IA C04: adjacent versus independent-reference window response on paired synthetic K8 Gaussian rows."""
import argparse
import json
import math
import time
from itertools import combinations, product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import (
    CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, first_hit, mean_interval, row_maxima,
)
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_extension_f11 import window_contrast
from experiments.pca_info_direction_run import base_outcomes, day_counts
from jepadrift.monitors.bridge_scores import WINDOWS as LR_WINDOWS, lr_js_scores
from jepadrift.pipelines import save_fair_csv

DOMAIN, ROOT, REFERENCE_KEY = "DEC27_IA_C04", 2026122704, 1
ROLES = MappingProxyType({"DEV": 1, "CAL": 2, "HOLD": 3, "ALT": 4})
SIZES = MappingProxyType({"DEV": 16, "CAL": 512, "HOLD": 1024, "ALT": 128})
K, WINDOWS, RESERVOIR, BATCH_PATHS = 8, (16, 32, 64), 64, 32
CENTRE, SCALE = np.zeros(K), np.ones(K)
ALPHAS, SHIFT, SHIFT_AXIS, NEAR_OFFSET_DAYS = (0.05, 0.025), 0.5, 0, 8
DURATIONS = MappingProxyType({"PERSISTENT": None, "SHIFTED_32": 32, "SHIFTED_64": 64})
SIGNS, INTERVAL = ("PLUS", "MINUS"), "POINTWISE_NORMAL_95_OVER_BASES"
ADJACENT, INDEPENDENT, LR_JS = ARMS = ("ADJACENT", "INDEPENDENT_REFERENCE", "LR_JS_IDENTITY")
EXTRA_REFERENCE_ROWS = MappingProxyType({ADJACENT: 0, INDEPENDENT: RESERVOIR, LR_JS: 0})
STEP_VARIANCES = (4.0, 2.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0)


def seed_sequence(role, base, *extra):
    """C04 SeedSequence at its role and base coordinates; reference draws append one extra key coordinate."""
    return np.random.SeedSequence(ROOT, spawn_key=(ROLES[role], base, *extra))


def _normal(rows, *key):
    return np.random.default_rng(seed_sequence(*key)).standard_normal((rows, K))


def draw(role, bases):
    """Null rows (B, H, K) and separately keyed premonitor reservoirs (B, 64, K) of independent bases."""
    return (np.stack([_normal(LENGTH, role, base) for base in bases]),
            np.stack([_normal(RESERVOIR, role, base, REFERENCE_KEY) for base in bases]))


def shifted_days(duration):
    """Number of shifted days; a persistent episode extends through the horizon."""
    return LENGTH - ONSET + 1 if duration is None else duration


def last_shifted_day(duration):
    """Last shifted one-based day, inclusive."""
    return ONSET - 1 + shifted_days(duration)


def changed_count(day, duration):
    """u(t): changed observations by one-based day t, clipped to the declared episode duration."""
    return np.clip(np.asarray(day) - (ONSET - 1), 0, shifted_days(duration))


def episode(duration):
    """(H,) indicator of the shifted days."""
    day = np.arange(1, LENGTH + 1)
    return ((day >= ONSET) & (day <= last_shifted_day(duration))).astype(float)


def signed_paths(rows, duration):
    """(2B, H, K) paths: all plus shifts, then the minus shifts on the same background rows."""
    shift = np.zeros((LENGTH, K))
    shift[:, SHIFT_AXIS] = SHIFT * episode(duration)
    return np.concatenate([rows + shift, rows - shift])


def first_valid_day(w):
    """First scored day max(65, 2w) of one window member in both contrast arms."""
    return max(SCAN_START, 2 * w)


def contrasts(rows, reference, w):
    """Recent w-row mean minus the prior adjacent mean and minus the first w reservoir rows, zero before day 2w."""
    z, pool = (rows - CENTRE) / SCALE, (reference - CENTRE) / SCALE
    recent = np.lib.stride_tricks.sliding_window_view(z, w, axis=1).mean(axis=-1)
    independent = np.zeros_like(z)
    independent[:, 2 * w - 1:] = recent[:, w:] - pool[:, :w].mean(axis=1, keepdims=True)
    return {ADJACENT: window_contrast(z, w), INDEPENDENT: independent}


def member_scores(rows, reference):
    """{(arm, w): (B, H) scores (w / 2) ||contrast||^2}, -inf before the first valid day of the member."""
    scores = {}
    for w in WINDOWS:
        for arm, contrast in contrasts(rows, reference, w).items():
            score = w / 2 * np.sum(contrast ** 2, axis=-1)
            score[:, :first_valid_day(w) - 1] = -np.inf
            scores[arm, w] = score
    return scores


def arm_scores(rows, reference):
    """{arm: (B, H) joint maximum over its windows}; only the independent-reference arm reads the reservoir."""
    members = member_scores(rows, reference)
    scores = {arm: np.maximum.reduce([members[arm, w] for w in WINDOWS]) for arm in (ADJACENT, INDEPENDENT)}
    page, valid = lr_js_scores(rows, centre=CENTRE, scale=SCALE, metric="identity")
    return {**scores, LR_JS: np.where(valid, page, -np.inf)}


def mean_response(arm, day, w, duration):
    """Analytic mean contrast per unit shift on one-based days, before any validity mask."""
    now, lag, far = (changed_count(np.asarray(day) - shift, duration) for shift in (0, w, 2 * w))
    return (now - 2 * lag + far) / w if arm == ADJACENT else (now - lag) / w


def trace_term(arm, day, w, duration, variances=(1.0,) * K):
    """(w / 2) tr Cov(contrast) for independent rows whose axis variances hold during the episode, else identity."""
    span = 2 * w if arm == ADJACENT else w
    overlap = changed_count(day, duration) - changed_count(np.asarray(day) - span, duration)
    return K + (sum(variances) - K) * overlap / (2 * w)


def mean_fixture(w, duration):
    """{arm: (H,) contrast} of a noiseless unit-shift episode and zero reservoir through the scoring helpers."""
    rows = np.zeros((1, LENGTH, K))
    rows[0, :, SHIFT_AXIS] = episode(duration)
    response = contrasts(rows, np.zeros((1, RESERVOIR, K)), w)
    return {arm: contrast[0, :, SHIFT_AXIS] for arm, contrast in response.items()}


def trace_fixture(w, duration, variances):
    """{arm: (H,) trace term} summed over deterministic row and reservoir impulses through the scoring helpers."""
    rows, reference = (np.zeros((LENGTH + RESERVOIR, n, K)) for n in (LENGTH, RESERVOIR))
    day, pool = np.arange(LENGTH), np.arange(RESERVOIR)
    rows[day, day] = np.sqrt(1.0 + episode(duration)[:, None] * (np.asarray(variances) - 1.0))
    reference[LENGTH + pool, pool] = 1.0
    return {arm: w / 2 * np.sum(c ** 2, axis=(0, 2)) for arm, c in contrasts(rows, reference, w).items()}


def landmarks(arm, w, duration):
    """First peak, clearing while shifted, opposite-sign peak and final clearing days of one mean contrast."""
    before, last, reach = ONSET - 1, last_shifted_day(duration), min(w, shifted_days(duration))
    adjacent, finite, nan = arm == ADJACENT, duration is not None, math.nan
    settled = before + 2 * w if adjacent else nan
    return dict(peak_day=before + reach, peak_contrast=reach / w,
                cleared_while_shifted_day=settled if 2 * w <= shifted_days(duration) else nan,
                last_shifted_day=last if finite else nan,
                opposite_peak_day=last + w if adjacent and finite else nan,
                fully_cleared_day=last + (2 * w if adjacent else w) if finite else settled)


def labels(arm):
    """Arm name with its extra observed reference rows per path."""
    return dict(arm=arm, extra_reference_rows=EXTRA_REFERENCE_ROWS[arm])


def clock_rows():
    """First valid day of every bank member; window 64 first scores on day 128, after the onset on day 126."""
    members = [(arm, w, first_valid_day(w)) for arm, w in product((ADJACENT, INDEPENDENT), WINDOWS)]
    members += [(LR_JS, w, SCAN_START) for w in LR_WINDOWS]
    return [dict(**labels(arm), window=w, first_valid_day=day, valid_at_onset=day <= ONSET,
                 changed_rows_at_first_valid_day=int(changed_count(day, None))) for arm, w, day in members]


def landmark_rows():
    """Closed-form mean-contrast landmarks of every duration, window and contrast arm."""
    return [dict(duration=name, **labels(arm), window=w, first_valid_day=first_valid_day(w),
                 **landmarks(arm, w, duration))
            for (name, duration), w, arm in product(DURATIONS.items(), WINDOWS, (ADJACENT, INDEPENDENT))]


def response_table():
    """Daily member expected score split into squared-mean and trace terms; analytic, not realized risk."""
    frames = []
    for (name, duration), w in product(DURATIONS.items(), WINDOWS):
        day = np.arange(first_valid_day(w), LENGTH + 1)
        mean_path, step_path = mean_fixture(w, duration), trace_fixture(w, duration, STEP_VARIANCES)
        for arm in (ADJACENT, INDEPENDENT):
            contrast, trace = mean_response(arm, day, w, duration), trace_term(arm, day, w, duration)
            squared = w / 2 * (SHIFT * contrast) ** 2
            frames.append(pd.DataFrame(dict(
                duration=name, **labels(arm), window=w, day=day, changed_rows=changed_count(day, duration),
                contrast_per_unit_shift=contrast, trajectory_contrast=mean_path[arm][day - 1],
                squared_mean_term=squared, identity_trace_term=trace, identity_expected_score=squared + trace,
                identity_score_sd=np.sqrt(2 * K + 4 * squared),
                step_trace_term=trace_term(arm, day, w, duration, STEP_VARIANCES),
                step_trajectory_trace_term=step_path[arm][day - 1], status="ANALYTIC_NOT_REALIZED_RISK")))
    return pd.concat(frames, ignore_index=True)


def batches(role, size):
    """Consecutive base ranges of one role."""
    return [range(start, min(start + size, SIZES[role])) for start in range(0, SIZES[role], size)]


def null_cohort(role, reduce):
    """{arm: reduce(arm, scores)} over the unshifted bases of one null role."""
    parts = {arm: [] for arm in ARMS}
    for bases in batches(role, BATCH_PATHS):
        for arm, scores in arm_scores(*draw(role, bases)).items():
            parts[arm].append(reduce(arm, scores))
    return {arm: np.concatenate(values, axis=-1) for arm, values in parts.items()}


def alt_cohort(reduce):
    """{(duration, arm): hit days (alphas, 2 signs, bases)} on backgrounds shared by arms, signs and durations."""
    parts = {}
    for bases in batches("ALT", BATCH_PATHS // 2):
        rows, reference = draw("ALT", bases)
        pair = np.concatenate([reference, reference])
        for name, duration in DURATIONS.items():
            for arm, scores in arm_scores(signed_paths(rows, duration), pair).items():
                days = reduce(arm, scores).reshape(len(ALPHAS), len(SIGNS), len(bases))
                parts.setdefault((name, arm), []).append(days)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def before_offset(days, duration):
    """First hits from the onset through the last shifted day, inclusive."""
    return (days >= ONSET) & (days <= last_shifted_day(duration))


def _mean(values):
    return float(values.mean()) if values.size else math.nan


def reading(days, duration):
    """Category counts, recall, capped days and useful delay, plus before-offset and near-offset counts if finite."""
    category, loss = endpoint(days)
    useful = category == "USEFUL"
    row = dict(n_paths=days.size, **day_counts(category), recall=float(useful.mean()),
               capped_days=float(loss.mean()), mean_useful_delay=_mean(loss[useful]))
    if duration is None:
        return row
    last, before = last_shifted_day(duration), before_offset(days, duration)
    return dict(row, last_shifted_day=last, count_before_offset=int(before.sum()),
                mean_before_offset_delay=_mean(loss[before]),
                count_near_offset_shifted=int((before & (days > last - NEAR_OFFSET_DAYS)).sum()),
                count_near_offset_after=int(((days > last) & (days <= last + NEAR_OFFSET_DAYS)).sum()))


def base_values(days, duration):
    """{outcome: per-base value} after averaging both signs; before-offset recall only for finite episodes."""
    values = base_outcomes(days)
    if duration is not None:
        values["BEFORE_OFFSET_RECALL"] = before_offset(days, duration).mean(axis=0)
    return values


def cutoff_rows(cuts):
    """Strict CAL cutoff and order-statistic rank per arm and nominal alpha."""
    return [dict(**labels(arm), nominal_alpha=alpha, n_cal=SIZES["CAL"], rank_k=k, cutoff=cutoff)
            for arm in ARMS for alpha, (cutoff, k) in cuts[arm].items()]


def hold_rows(cuts, hold):
    """HOLD events, denominators and first-hit categories per arm and nominal alpha at the frozen CAL cutoffs."""
    rows = []
    for arm, (i, alpha) in product(ARMS, enumerate(ALPHAS)):
        days = hold[arm][i]
        events, n = int((days > 0).sum()), len(days)
        rows.append(dict(**labels(arm), nominal_alpha=alpha, cutoff=cuts[arm][alpha][0], events=events, n_hold=n,
                         risk=events / n, **day_counts(endpoint(days)[0])))
    return rows


def alt_tables(cuts, alt):
    """Signed and pooled ALT counts, base-averaged estimates and paired arm contrasts with pointwise intervals."""
    outcomes, estimates, paired = [], [], []
    for (name, duration), (i, alpha) in product(DURATIONS.items(), enumerate(ALPHAS)):
        key = dict(duration=name, nominal_alpha=alpha)
        base = {arm: base_values(alt[name, arm][i], duration) for arm in ARMS}
        for arm in ARMS:
            days = alt[name, arm][i]
            outcomes += [dict(key, **labels(arm), cutoff=cuts[arm][alpha][0], sign=sign, **reading(part, duration))
                         for sign, part in (*zip(SIGNS, days), ("BOTH", days))]
            estimates += [dict(key, **labels(arm), outcome=outcome, n_base=len(values), **mean_interval(values),
                               interval=INTERVAL) for outcome, values in base[arm].items()]
        paired += [dict(key, arm=arm, minus=other, outcome=outcome, n_base=len(values),
                        **mean_interval(values - base[other][outcome]), interval=INTERVAL)
                   for arm, other in combinations(ARMS, 2) for outcome, values in base[arm].items()]
    return dict(OUTCOMES=outcomes, ESTIMATES=estimates, PAIRED=paired)


def run_pilot():
    """{table: rows}: independent CAL cutoffs, then HOLD risk and ALT outcomes with no refit or selection."""
    cal = null_cohort("CAL", lambda arm, scores: row_maxima(scores))
    cuts = {arm: {alpha: strict_cutoff(cal[arm], alpha) for alpha in ALPHAS} for arm in ARMS}

    def hits(arm, scores):
        return np.stack([first_hit(scores, cutoff) for cutoff, _ in cuts[arm].values()])

    hold = null_cohort("HOLD", hits)
    return dict(CLOCK=clock_rows(), LANDMARKS=landmark_rows(), RESPONSE=response_table(), CUTOFFS=cutoff_rows(cuts),
                HOLD=hold_rows(cuts, hold), **alt_tables(cuts, alt_cohort(hits)))


def profile():
    """Draw and score timings of four paired workloads on DEV bases only; no score or hit day is kept."""
    rows = []
    for workload in ("NULL", *DURATIONS):
        start = time.perf_counter()
        null, reference = draw("DEV", range(SIZES["DEV"]))
        drawn = time.perf_counter()
        paths = np.concatenate([null, null]) if workload == "NULL" else signed_paths(null, DURATIONS[workload])
        for scores in arm_scores(paths, np.concatenate([reference, reference])).values():
            row_maxima(scores)
        rows.append(dict(role="DEV", workload=workload, n_base=len(null), scored_paths=len(paths),
                         draw_seconds=drawn - start, score_seconds=time.perf_counter() - drawn))
    return rows


def projection(timings):
    """Projected CAL, HOLD and ALT seconds at the slowest DEV draw cost per base and score cost per path."""
    per_base = max(row["draw_seconds"] / row["n_base"] for row in timings)
    per_path = max(row["score_seconds"] / row["scored_paths"] for row in timings)
    paths = dict(CAL=SIZES["CAL"], HOLD=SIZES["HOLD"], ALT=SIZES["ALT"] * len(SIGNS) * len(DURATIONS))
    return [dict(role=role, n_base=SIZES[role], scored_paths=n,
                 projected_seconds=per_base * SIZES[role] + per_path * n) for role, n in paths.items()]


def runtime_gate(elapsed, projected, limit):
    """Elapsed-plus-projected decision against the declared budget, taken before any CAL draw."""
    return dict(elapsed_seconds=elapsed, projected_seconds=projected, limit_seconds=limit,
                passed=elapsed + projected <= limit)


def design():
    """Fixed C04 design metadata."""
    return dict(
        domain=DOMAIN, root=ROOT, roles=dict(ROLES), sizes=dict(SIZES), batch_paths=BATCH_PATHS, numpy=np.__version__,
        key="SEEDSEQUENCE(ROOT, SPAWN_KEY=(ROLE, BASE)); REFERENCE DRAWS APPEND KEY COORDINATE 1",
        data=dict(source="SYNTHETIC_IID_N(0,I)", axes=K, centre=CENTRE.tolist(), scale=SCALE.tolist()),
        clock=dict(length=LENGTH, score_start=SCAN_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=CAP,
                   hit="FIRST_STRICT_GT", first_valid_day={str(w): first_valid_day(w) for w in WINDOWS},
                   window_64="FIRST VALID ON DAY 128, TWO DAYS AFTER THE ONSET"),
        arms={ADJACENT: "MAX_W (W/2) ||RECENT MEAN - PRIOR ADJACENT MEAN||^2",
              INDEPENDENT: "MAX_W (W/2) ||RECENT MEAN - MEAN OF FIRST W RESERVOIR ROWS||^2",
              LR_JS: "C02 IDENTITY LR-JS PAGE MAXIMUM ON ITS FIXED HISTORICAL BANK, VALID FROM DAY 65"},
        lr_windows=LR_WINDOWS, windows=WINDOWS,
        extra_reference=dict(rows_per_path=dict(EXTRA_REFERENCE_ROWS), reservoir_rows=RESERVOIR, nested=True,
                             note="EXTRA INDEPENDENT NULL INFORMATION GIVEN TO ONE ARM ONLY; NEVER SHIFTED"),
        alternative=dict(magnitude=SHIFT, axis=SHIFT_AXIS, access="GENERATOR_ONLY", durations=dict(DURATIONS),
                         near_offset_days=NEAR_OFFSET_DAYS),
        response=dict(scope="MEMBER_LEVEL_EXPECTATION_NOT_JOINT_MAXIMUM_NOT_RISK", step_variances=STEP_VARIANCES,
                      step_use="ILLUSTRATIVE_ONLY_NOT_SIMULATED_IN_ALT"),
        calibration=dict(alphas=ALPHAS, rule="STRICT_CUTOFF_OF_INDEPENDENT_CAL_PATH_MAXIMA", refit=False),
        intervals=INTERVAL)


def main(argv=None):
    """Command-line entry point: 0 on a completed stage, 3 when the runtime gate refuses a pilot before CAL."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="C04 adjacent and independent-reference window response.")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True,
                        help="profile: DEV timings and projections only; pilot: gate, then CAL, HOLD and ALT")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--runtime-gate-seconds", type=float, required=True,
                        help="largest allowed elapsed plus projected seconds before CAL")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f"{args.output} exists; choose a new output")
    if not (math.isfinite(args.runtime_gate_seconds) and args.runtime_gate_seconds > 0):
        parser.error("--runtime-gate-seconds must be finite and positive")
    args.output.mkdir(parents=True)
    timings = profile()
    projected = projection(timings)
    gate = runtime_gate(time.perf_counter() - start, sum(row["projected_seconds"] for row in projected),
                        args.runtime_gate_seconds)
    tables, status = dict(PROFILE=timings, PROJECTION=projected), "PROFILE_COMPLETE"
    if args.stage == "pilot":
        status = "PILOT_COMPLETE" if gate["passed"] else "PILOT_REFUSED_BY_RUNTIME_GATE"
        if gate["passed"]:
            tables.update(run_pilot())
    for name, rows in tables.items():
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
    metadata = dict(design(), stage=args.stage, status=status, gate=gate, seconds=time.perf_counter() - start)
    (args.output / "DESIGN.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    print(f"{status}: {args.output}")
    return 3 if status == "PILOT_REFUSED_BY_RUNTIME_GATE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
