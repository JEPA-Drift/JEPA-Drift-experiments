"""DEC27 IA C16: known-law Gaussian path oracle beside C04 adjacent windows on raw and fitted-residual AR(1) rows.

Source: independent stationary unit-marginal AR(1) axes at K8; one fixed axis shifts persistently from day 126.
Exact: the log likelihood keeps the stationary initial row and the known coefficient; its readings are in nats.
Windows: C04 adjacent contrasts on their C04 clock; the residual stream uses one coefficient frozen on clean FIT.
Power: first hits at CAL cutoffs beside attained HOLD risk, in tables separate from the two analytic readings.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import math
import sys
import time
from itertools import product
from pathlib import Path
from statistics import NormalDist
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import (
    CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, first_hit, mean_interval, row_maxima)
from experiments.dec27_ia_c04 import INTERVAL, K, SHIFT, SHIFT_AXIS, WINDOWS, first_valid_day, reading
from experiments.ia_day_dependence import FIT_DAYS, lag_one
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_extension_f11 import window_contrast
from experiments.pca_info_direction_run import base_outcomes, day_counts
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

try:
    import resource
except ImportError:
    resource = None

DOMAIN, ROOT = "DEC27_IA_C16", 2026122716
ROLES = MappingProxyType({"FIT": 1, "DEV": 2, "CAL": 3, "HOLD": 4, "ALT": 5})
SIZES = MappingProxyType({"DEV": 32, "CAL": 512, "HOLD": 1024, "ALT": 128})
PHI, ALPHA, BATCH_PATHS, REPEATS = 0.5, 0.05, 32, 3
SIGNS, STARTS, READ_DAYS = ("PLUS", "MINUS"), (94, 110, ONSET, 142, 158), (ONSET - 1, USEFUL_LAST, LENGTH)
RAW, RESIDUAL = ARMS = ("RAW_ADJACENT", "FITTED_RESIDUAL_ADJACENT")
TRUE_INNOVATION = "TRUE_INNOVATION_ADJACENT"
OBSERVED_SPACE, INNOVATION_SPACE = "OBSERVED_SPACE", "INNOVATION_SPACE"
CHANGED_DAYS = LENGTH - ONSET + 1
EQUAL_KL_SHIFT = SHIFT * math.sqrt((1.0 + (CHANGED_DAYS - 1) * (1.0 - PHI) ** 2) / CHANGED_DAYS)
OBSERVED, FIXED_JUMP, EQUAL_KL = "OBSERVED_STEP", "INNOVATION_STEP_FIXED_AMPLITUDE", "INNOVATION_STEP_EQUAL_PATH_KL"
TARGETS = MappingProxyType({
    OBSERVED: (OBSERVED_SPACE, SHIFT), FIXED_JUMP: (INNOVATION_SPACE, SHIFT),
    EQUAL_KL: (INNOVATION_SPACE, EQUAL_KL_SHIFT)})
COMPARISONS = MappingProxyType({"FIXED_AMPLITUDE": FIXED_JUMP, "EQUAL_PATH_KL": EQUAL_KL})
CONTRASTS = MappingProxyType({
    **{f"RESIDUAL_MINUS_RAW_AT_{target}": {(target, RESIDUAL): 1, (target, RAW): -1} for target in TARGETS},
    **{f"{name}_INNOVATION_MINUS_OBSERVED_ON_{arm}": {(target, arm): 1, (OBSERVED, arm): -1}
       for (name, target), arm in product(COMPARISONS.items(), ARMS)},
    **{f"{name}_INNOVATION_MINUS_OBSERVED_OF_RESIDUAL_MINUS_RAW": {
        (target, RESIDUAL): 1, (target, RAW): -1, (OBSERVED, RESIDUAL): -1, (OBSERVED, RAW): 1}
       for name, target in COMPARISONS.items()}})
KNOWN_ONSET, START_MIXTURE, SIGN_MIXTURE = (
    "KNOWN_ONSET_LOG_LR", "UNKNOWN_ONSET_KNOWN_SIGN_LOG_LR", "UNKNOWN_ONSET_UNKNOWN_SIGN_LOG_LR")
ACCESS = MappingProxyType({
    KNOWN_ONSET: dict(onset_access="TRUE_ONSET", sign_access="TRUE_SIGN"),
    START_MIXTURE: dict(onset_access="EQUAL_WEIGHTS_ON_FIVE_STARTS", sign_access="TRUE_SIGN"),
    SIGN_MIXTURE: dict(onset_access="EQUAL_WEIGHTS_ON_FIVE_STARTS", sign_access="EQUAL_WEIGHTS_ON_BOTH_SIGNS")})
LAW_ACCESS = MappingProxyType(dict(covariance_access="KNOWN_AR1_LAW", shift_access="KNOWN_SPACE_AXIS_AND_AMPLITUDE"))
UNMATCHED = "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"


def seed_sequence(role, base):
    """C16 SeedSequence at its role and base coordinates; no target, sign, arm or diagnostic enters the key."""
    return np.random.SeedSequence(ROOT, spawn_key=(ROLES[role], base))


def stationary_rows(normal):
    """(B, H, K) stationary unit-marginal AR(1) rows of standard normals; day 1 is its own normal, without burn-in."""
    rows = math.sqrt(1.0 - PHI * PHI) * normal
    rows[:, 0] = normal[:, 0]
    for day in range(1, rows.shape[1]):
        rows[:, day] += PHI * rows[:, day - 1]
    return rows


def draw(role, bases, days=LENGTH):
    """(B, days, K) clean AR(1) rows of independent keyed bases."""
    return stationary_rows(np.stack([
        np.random.default_rng(seed_sequence(role, base)).standard_normal((days, K)) for base in bases]))


def innovation_filter(rows, coefficient):
    """(B, H, K) unscaled initial row, then row t minus coefficient times row t - 1; no later row is read."""
    return np.concatenate([rows[:, :1], rows[:, 1:] - coefficient * rows[:, :-1]], axis=1)


def day_variances(days):
    """(days,) null variance of the initial row, then of every true innovation."""
    return np.concatenate([[1.0], np.full(days - 1, 1.0 - PHI * PHI)])


def log_likelihood_days(rows, mean):
    """(B, H) exact Gaussian log density of the stationary day-1 row, then of each day given its past."""
    variances = day_variances(rows.shape[1])
    energy = np.sum(innovation_filter(rows - mean, PHI) ** 2, axis=-1)
    return -0.5 * (energy / variances + rows.shape[2] * np.log(2.0 * math.pi * variances))


def log_lr(rows, mean):
    """(B, H) exact log likelihood ratio of a known (H, K) mean path against zero mean, through each day."""
    return np.cumsum(log_likelihood_days(rows, mean) - log_likelihood_days(rows, 0.0), axis=1)


def shift_mean(space, amplitude, start=ONSET, days=LENGTH):
    """(days, K) raw mean of a persistent step in observed or innovation space; both jump by amplitude at start."""
    elapsed = np.clip(np.arange(days) + 2 - start, 0, None)
    mean = np.zeros((days, K))
    growth = elapsed > 0 if space == OBSERVED_SPACE else (1.0 - PHI ** elapsed) / (1.0 - PHI)
    mean[:, SHIFT_AXIS] = amplitude * growth
    return mean


def information_days(mean):
    """(H,) exact path KL in nats added by each day of a known (H, K) mean path, initial row included."""
    return np.sum(innovation_filter(mean[None], PHI)[0] ** 2, axis=-1) / (2.0 * day_variances(len(mean)))


def log_mean(components):
    """Log of the equal-weight average of exponentiated (B, H) components, unopened zeros included."""
    return np.logaddexp.reduce(components, axis=0) - math.log(len(components))


def oracle_paths(aligned, target):
    """PRIVILEGED {diagnostic: (paths, H)} log LR of rows multiplied by their true sign, under the generating law."""
    means = [shift_mean(*TARGETS[target], start) for start in STARTS]
    signed, flipped = ([log_lr(aligned, sign * mean) for mean in means] for sign in (1.0, -1.0))
    return {KNOWN_ONSET: signed[STARTS.index(ONSET)], START_MIXTURE: log_mean(signed),
            SIGN_MIXTURE: log_mean(signed + flipped)}


def signed_paths(rows, target):
    """(2B, H, K) paths: all plus shifts, then the minus shifts on the same clean rows."""
    shift = shift_mean(*TARGETS[target])
    return np.concatenate([rows + shift, rows - shift])


def member_scores(stream):
    """{w: (B, H)} C04 adjacent scores (w / 2) ||contrast||^2, -inf before the C04 first valid day of the member."""
    scores = {}
    for w in WINDOWS:
        scores[w] = w / 2 * np.sum(window_contrast(stream, w) ** 2, axis=-1)
        scores[w][:, :first_valid_day(w) - 1] = -np.inf
    return scores


def arm_scores(rows, estimate):
    """{arm: (B, H)} joint window maximum of the raw rows and of the residuals at the frozen FIT coefficient."""
    streams = {RAW: rows, RESIDUAL: innovation_filter(rows, estimate)}
    return {arm: np.maximum.reduce(list(member_scores(stream).values())) for arm, stream in streams.items()}


def fit_coefficient():
    """Pooled lag-one coefficient of the single clean FIT path; no other role is read."""
    return lag_one(draw("FIT", (0,), FIT_DAYS)[0])


def impulse_rows(days):
    """(days, days, K) AR(1) responses to one unit normal per day on the shift axis; their squares sum to variances."""
    normal, day = np.zeros((days, days, K)), np.arange(days)
    normal[day, day, SHIFT_AXIS] = 1.0
    return stationary_rows(normal)


def response_table(estimate):
    """Daily mean, exact null variance and KL of every valid member contrast on the shift axis; nothing is sampled."""
    frames, impulses = [], impulse_rows(LENGTH)
    for stream, coefficient in {RAW: 0.0, RESIDUAL: estimate, TRUE_INNOVATION: PHI}.items():
        filtered = innovation_filter(impulses, coefficient)
        for w in WINDOWS:
            day = np.arange(first_valid_day(w), LENGTH + 1)
            variance = np.sum(window_contrast(filtered, w)[:, :, SHIFT_AXIS] ** 2, axis=0)[day - 1]
            for target in TARGETS:
                mean = shift_mean(*TARGETS[target])
                contrast = window_contrast(innovation_filter(mean[None], coefficient), w)[0, :, SHIFT_AXIS][day - 1]
                frames.append(pd.DataFrame(dict(
                    target=target, stream=stream, coefficient=coefficient, window=w, day=day, mean_contrast=contrast,
                    null_variance=variance, contrast_kl_nats=contrast ** 2 / (2.0 * variance),
                    path_kl_to_day_nats=np.cumsum(information_days(mean))[day - 1],
                    reading="ANALYTIC_MEMBER_CONTRAST_NOT_POWER")))
    return pd.concat(frames, ignore_index=True)


def peak_table(response):
    """Row of the largest contrast KL over days 126..250 for every target, stream and window."""
    useful = response[response["day"].between(ONSET, USEFUL_LAST)]
    return response.loc[useful.groupby(["target", "stream", "window"], sort=False)["contrast_kl_nats"].idxmax()]


def information_rows():
    """Exact path KL through three days and the fixed-day known-onset, known-sign test power at the nominal level."""
    rows, normal = [], NormalDist()
    for (target, (space, amplitude)), day in product(TARGETS.items(), (ONSET, USEFUL_LAST, LENGTH)):
        mean = shift_mean(space, amplitude)
        nats = float(information_days(mean)[:day].sum())
        rows.append(dict(
            target=target, space=space, raw_onset_jump=amplitude, day=day, raw_mean=mean[day - 1, SHIFT_AXIS],
            path_kl_nats=nats, level=ALPHA,
            fixed_day_power=normal.cdf(math.sqrt(2.0 * nats) - normal.inv_cdf(1.0 - ALPHA)),
            **ACCESS[KNOWN_ONSET], **LAW_ACCESS, reading="ANALYTIC_FIXED_DAY_CEILING_NOT_SEQUENTIAL_POWER"))
    return rows


def analytic_tables(estimate):
    """{table: rows} fixed by the design and the frozen FIT coefficient, computed before CAL."""
    response = response_table(estimate)
    fit = dict(role="FIT", n_rows=FIT_DAYS, estimate=estimate, error=estimate - PHI, error_access="GENERATOR_ONLY")
    return dict(FIT=[fit], INFORMATION=information_rows(), WINDOW_RESPONSE=response, WINDOW_PEAKS=peak_table(response))


def batches(role, size):
    """Consecutive base ranges of one role."""
    return [range(start, min(start + size, SIZES[role])) for start in range(0, SIZES[role], size)]


def maxima(arm, scores):
    """CAL reduction: path maxima over days 65..375."""
    return row_maxima(scores)


def hits_at(cutoffs):
    """HOLD and ALT reduction: first strict hit days at one frozen cutoff per arm, -1 where none occurs."""
    return lambda arm, scores: first_hit(scores, cutoffs[arm])


def null_cohort(role, estimate, reduce):
    """{arm: (n,) reduce(arm, scores)} over the clean bases of one role."""
    parts = {arm: [] for arm in ARMS}
    for bases in batches(role, BATCH_PATHS):
        for arm, scores in arm_scores(draw(role, bases), estimate).items():
            parts[arm].append(reduce(arm, scores))
    return {arm: np.concatenate(values) for arm, values in parts.items()}


def alt_cohort(role, estimate, reduce):
    """({(target, arm): days (2, n)}, {(target, diagnostic): nats (2, n, READ_DAYS)}) on clean rows shared by all."""
    days, nats, read = {}, {}, np.subtract(READ_DAYS, 1)
    for bases in batches(role, BATCH_PATHS // 2):
        rows, n = draw(role, bases), len(bases)
        for target in TARGETS:
            paths = signed_paths(rows, target)
            for arm, scores in arm_scores(paths, estimate).items():
                days.setdefault((target, arm), []).append(reduce(arm, scores).reshape(2, n))
            for name, path in oracle_paths(np.concatenate([paths[:n], -paths[n:]]), target).items():
                nats.setdefault((target, name), []).append(path[:, read].reshape(2, n, len(read)))
    return tuple({key: np.concatenate(values, axis=1) for key, values in part.items()} for part in (days, nats))


def cutoff_rows(cuts, cal):
    """Strict CAL cutoff, its rank, whether that rank is attainable, and the CAL maxima above it."""
    return [dict(arm=arm, nominal_alpha=ALPHA, n_cal=len(cal[arm]), rank_k=k, attainable=k <= len(cal[arm]),
                 cutoff=cutoff, cal_events=int((cal[arm] > cutoff).sum())) for arm, (cutoff, k) in cuts.items()]


def hold_rows(cuts, hold):
    """Attained HOLD risk over days 65..375, its Wilson interval and first-hit categories at the frozen cutoffs."""
    rows = []
    for arm, (cutoff, _) in cuts.items():
        events, n = int((hold[arm] > 0).sum()), len(hold[arm])
        lower, upper = wilson(events, n)
        rows.append(dict(arm=arm, nominal_alpha=ALPHA, cutoff=cutoff, n_hold=n, events=events, risk=events / n,
                         wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(hold[arm])[0])))
    return rows


def power_tables(cuts, hold, days):
    """Signed and pooled ALT counts, then base-averaged estimates and paired contrasts beside attained HOLD risks."""
    risk, outcomes, estimates, paired = {row["arm"]: row["risk"] for row in hold}, [], [], []
    base = {cell: base_outcomes(block) for cell, block in days.items()}
    for (target, arm), block in days.items():
        key = dict(target=target, arm=arm, nominal_alpha=ALPHA, cutoff=cuts[arm][0], hold_risk=risk[arm])
        outcomes += [dict(key, sign=sign, n_base=block.shape[1], **reading(part, None))
                     for sign, part in (*zip(SIGNS, block), ("BOTH", block))]
        estimates += [dict(key, outcome=outcome, n_base=len(values), **mean_interval(values), interval=INTERVAL)
                      for outcome, values in base[target, arm].items()]
    for (contrast, weights), outcome in product(CONTRASTS.items(), ("CAPPED_LOSS", "USEFUL_RECALL")):
        values = sum(weight * base[cell][outcome] for cell, weight in weights.items())
        paired.append(dict(
            contrast=contrast, outcome=outcome, nominal_alpha=ALPHA, n_base=len(values), **mean_interval(values),
            interval=INTERVAL, **{f"{arm.lower()}_hold_risk": risk[arm] for arm in ARMS}, comparison=UNMATCHED))
    return dict(OUTCOMES=outcomes, ESTIMATES=estimates, PAIRED=paired)


def oracle_rows(nats):
    """Log-LR readings per sign and base-averaged; both signs cancel the noise of the known-onset average exactly."""
    rows = []
    for (target, name), block in nats.items():
        expected = np.cumsum(information_days(shift_mean(*TARGETS[target])))
        for i, day in enumerate(READ_DAYS):
            groups = (*zip(SIGNS, block[:, :, i]), ("BASE_SIGNS_AVERAGED", block[:, :, i].mean(axis=0)))
            rows += [dict(
                target=target, diagnostic=name, **ACCESS[name], **LAW_ACCESS, day=day, sign=sign, n_base=len(values),
                **mean_interval(values), interval=INTERVAL,
                expected_nats=expected[day - 1] if name == KNOWN_ONSET else math.nan,
                reading="PRIVILEGED_LOG_LR_NATS_NOT_POWER") for sign, values in groups]
    return rows


def run_pilot(save):
    """FIT and analytic tables, then CAL cutoffs, HOLD risk and ALT, each saved before the next role is drawn."""
    estimate = fit_coefficient()
    for name, rows in analytic_tables(estimate).items():
        save(name, rows)
    cal = null_cohort("CAL", estimate, maxima)
    cuts = MappingProxyType({arm: strict_cutoff(values, ALPHA) for arm, values in cal.items()})
    save("CUTOFFS", cutoff_rows(cuts, cal))
    reduce = hits_at({arm: cutoff for arm, (cutoff, _) in cuts.items()})
    hold = hold_rows(cuts, null_cohort("HOLD", estimate, reduce))
    save("HOLD", hold)
    days, nats = alt_cohort("ALT", estimate, reduce)
    for name, rows in power_tables(cuts, hold, days).items():
        save(name, rows)
    save("ORACLE", oracle_rows(nats))


def peak_rss_mib():
    """Process peak resident memory in MiB where Linux getrusage reports it, else None."""
    linux = resource is not None and sys.platform.startswith("linux")
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0 if linux else None


def profile():
    """Timings and memory of the fixed, CAL, HOLD and ALT workloads on FIT and DEV; every score is discarded."""
    estimate, never, rows = fit_coefficient(), hits_at(dict.fromkeys(ARMS, math.inf)), []
    runs = dict(FIXED=lambda: analytic_tables(fit_coefficient()), CAL=lambda: null_cohort("DEV", estimate, maxima),
                HOLD=lambda: null_cohort("DEV", estimate, never), ALT=lambda: alt_cohort("DEV", estimate, never))
    for repeat, (workload, run) in product(range(REPEATS), runs.items()):
        start = time.perf_counter()
        run()
        rows.append(dict(workload=workload, repeat=repeat, n_base=1 if workload == "FIXED" else SIZES["DEV"],
                         seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib()))
    return rows


def projection(timings):
    """Projected pilot seconds of each workload at its own slowest DEV cost per base."""
    rows = []
    for workload, paths in dict(FIXED=0, CAL=1, HOLD=1, ALT=len(SIGNS) * len(TARGETS)).items():
        cost = max(row["seconds"] / row["n_base"] for row in timings if row["workload"] == workload)
        n = SIZES.get(workload, 1)
        rows.append(dict(workload=workload, n_base=n, scored_paths=paths * n, dev_seconds_per_base=cost,
                         projected_seconds=cost * n))
    return rows


def design():
    """JSON-ready design fixed before any draw: source, strengths, arms, CUT rule, diagnostics and sizes."""
    return dict(
        domain=DOMAIN, root=ROOT, roles=dict(ROLES), sizes=dict(SIZES), batch_paths=BATCH_PATHS, repeats=REPEATS,
        numpy=np.__version__, key="SEEDSEQUENCE(ROOT, SPAWN_KEY=(ROLE, BASE))",
        data=dict(source="SYNTHETIC_STATIONARY_GAUSSIAN_AR1", axes=K, coefficient=PHI, marginal_variance=1.0,
                  initial_row="STATIONARY N(0, I), NO BURN-IN", fit_rows=FIT_DAYS),
        clock=dict(length=LENGTH, score_start=SCAN_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=CAP,
                   hit="FIRST_STRICT_GT", first_valid_day={str(w): first_valid_day(w) for w in WINDOWS}),
        targets={name: dict(space=space, raw_onset_jump=amplitude, axis=SHIFT_AXIS, path_kl_nats=float(
            information_days(shift_mean(space, amplitude)).sum())) for name, (space, amplitude) in TARGETS.items()},
        comparisons={name: f"{target} MINUS {OBSERVED}" for name, target in COMPARISONS.items()},
        equal_path_kl=f"SOLVED OVER DAYS 1..{LENGTH}, INITIAL ROW INCLUDED; KL THROUGH DAY {USEFUL_LAST} MAY DIFFER",
        arms={RAW: "MAX_W (W/2) ||RECENT MEAN - PRIOR ADJACENT MEAN||^2 ON RAW ROWS",
              RESIDUAL: "THE SAME BANK ON ROW T MINUS THE FROZEN FIT COEFFICIENT TIMES ROW T-1, ROW 1 KEPT"},
        windows=WINDOWS, contrasts=list(CONTRASTS),
        calibration=dict(alpha=ALPHA, refit=False, rule="STRICT CUTOFF OF CAL MAXIMA, RANK CEIL((N + 1)(1 - ALPHA))",
                         unattainable="INFINITE CUTOFF, ALL MISS"),
        oracle=dict(diagnostics={name: dict(access) for name, access in ACCESS.items()}, **LAW_ACCESS, starts=STARTS,
                    start_weight=1.0 / len(STARTS), read_days=READ_DAYS, calibrated=False,
                    grid_note=f"DAY {ONSET} IS BOTH A CANDIDATE START AND THE TRUE ONSET"),
        order=("DESIGN", "FIT", "CAL", "HOLD", "ALT"), interval=INTERVAL)


def fingerprint():
    """SHA-256 of the current design and of this module, which a DEV profile must share with its pilot."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode() + Path(__file__).read_bytes()).hexdigest()


def profile_refusal(record, elapsed, ceiling):
    """Reason to refuse a pilot before any draw, or None for a matching DEV profile within the ceiling."""
    if record.get("status") != "PROFILE_COMPLETE":
        return "NO_COMPLETE_DEV_PROFILE"
    if record["fingerprint"] != fingerprint():
        return "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE"
    return None if elapsed + record["projected_seconds"] <= ceiling else "PROJECTION_ABOVE_CEILING"


def write_json(path, record):
    """Write one sorted JSON record."""
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


def main(argv=None):
    """Command-line entry point: 0 on a completed stage, 3 when a pilot is refused before any draw."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="C16 Gaussian path oracle and C04 windows under AR(1).")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True,
                        help="profile: FIT and DEV timings only; pilot: gate, then FIT, CAL, HOLD and ALT")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--profile", type=Path, help="pilot only: output directory of the matching DEV profile")
    parser.add_argument("--ceiling-seconds", type=float, help="pilot only: largest elapsed plus projected seconds")
    args = parser.parse_args(argv)
    pilot = args.stage == "pilot"
    if args.output.exists():
        parser.error(f"{args.output} exists; choose a new output")
    if pilot != (args.profile is not None) or pilot != (args.ceiling_seconds is not None):
        parser.error("a pilot needs --profile and --ceiling-seconds; a profile takes neither")
    if pilot and not (math.isfinite(args.ceiling_seconds) and args.ceiling_seconds > 0):
        parser.error("--ceiling-seconds must be finite and positive")
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", design())
    record = dict(stage=args.stage, fingerprint=fingerprint())

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    if pilot:
        source = args.profile / "RUN.json"
        matched = json.loads(source.read_text()) if source.is_file() else {}
        elapsed = time.perf_counter() - start
        refusal = profile_refusal(matched, elapsed, args.ceiling_seconds)
        record.update(gate_elapsed_seconds=elapsed, projected_seconds=matched.get("projected_seconds"),
                      ceiling_seconds=args.ceiling_seconds, refusal=refusal)
        if refusal is None:
            run_pilot(save)
        status = "PILOT_COMPLETE" if refusal is None else "PILOT_REFUSED"
    else:
        timings = profile()
        projected = projection(timings)
        save("PROFILE", timings)
        save("PROJECTION", projected)
        record["projected_seconds"] = sum(row["projected_seconds"] for row in projected)
        status = "PROFILE_COMPLETE"
    record.update(status=status, elapsed_seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib())
    write_json(args.output / "RUN.json", record)
    print(f"{status}: {args.output}")
    return 3 if status == "PILOT_REFUSED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
