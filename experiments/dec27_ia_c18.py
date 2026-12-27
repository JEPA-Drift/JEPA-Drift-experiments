"""DEC27 IA C18: lifetime, epoch and run-length readings of one conditional Bernoulli factor stream.

Null: the declared clock p0_t (0.35, then 0.65, in 25-day blocks) is the true label law given all prior reveals.
Scores: the C03 product from day 1, the complete C03 mixture of 12 starts, and the I11 recurrence averaged over signs.
Mixture: each (start, sign) pair owns 1/24 of one unit; an unopened start holds its share at one until its start day.
SR: each sign opens one unit every day and the two capitals are averaged, so one unit opens per day and R_t - t is a
martingale. Hence P(T <= 375) <= 375 / gamma, and E[T] >= gamma when the procedure continues without a cap.
Readings: analytic thresholds use >=; CAL cutoffs use > and hold for one exchangeable 375-day epoch only.
Order: DESIGN, CAL, HOLD, LONG_HOLD, then ALT. No score reads or resets at the onset. No table estimates an ARL.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import inspect
import json
import math
import platform
import sys
import time
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, mean_interval
from experiments.dec26_ia_i11 import log_shiryaev_roberts
from experiments.dec26_ia_i13 import first_days
from experiments.dec27_ia_c16 import peak_rss_mib, write_json
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction_run import base_outcomes, day_counts
from jepadrift.monitors.bernoulli_tilt import PREDICTABLE, log_bernoulli_factors, score_bernoulli_tilt
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

DOMAIN, ROOT = "DEC27_IA_C18", 2026122718
C03_SHA256 = "bce2489721b8d53fb77c7233b86666c35b0e1ea1894edf4fe67276b273bd264a"
ROLES = MappingProxyType({"DEV": 1, "CAL": 2, "HOLD": 3, "LONG_HOLD": 4, "ALT": 5})
SIZES = MappingProxyType({"DEV": 128, "CAL": 512, "HOLD": 1024, "LONG_HOLD": 256, "ALT": 128})
LONG_DAYS, BLOCK_DAYS, LEVELS = 1500, 25, (0.35, 0.65)
WORKLOADS = MappingProxyType({"CAL": LENGTH, "HOLD": LENGTH, "LONG_HOLD": LONG_DAYS, "ALT": LENGTH})
ALPHA, ETA, BATCH_PATHS, REPEATS = 0.05, 0.7, 128, 3
ETAS, STARTS = (-ETA, ETA), tuple(range(1, 354, 32))
TILTS = MappingProxyType({"PLUS": ETA, "MINUS": -ETA})
SIGN_GROUPS = MappingProxyType({"PLUS": slice(0, 1), "MINUS": slice(1, 2), "BOTH": slice(0, 2)})
SCORES = FIXED, MIXTURE, SR = "FIXED_PRODUCT_FROM_DAY_1", "START_MIXTURE_12", "SHIRYAEV_ROBERTS_SIGN_AVERAGE"
LIFETIME, EPOCH, RUN_LENGTH, EMPIRICAL = "LIFETIME_VILLE", "EPOCH_SR", "RUN_LENGTH_SR", "EMPIRICAL_CAL"
KNOWN_LAW = "DECLARED CLOCK IS THE TRUE CONDITIONAL LABEL LAW, SUSTAINED OVER THE CROSSING HORIZON; ETA AND H FIXED"
READINGS = MappingProxyType({
    LIFETIME: dict(
        operator=">=", premise=KNOWN_LAW, crossing_horizon="LIFETIME",
        guarantee="P(EVER M >= 20) <= 0.05 FOR THIS TEST MARTINGALE ALONE, NOT JOINTLY WITH THE OTHER ONE"),
    EPOCH: dict(
        operator=">=", premise=KNOWN_LAW, crossing_horizon="DAYS_1_TO_375_AND_UNCAPPED_RUN_LENGTH",
        guarantee="P(T <= 375) <= 375 / 7500 = 0.05; SEPARATELY E[T] >= 7500 DAYS IF NEVER CAPPED"),
    RUN_LENGTH: dict(
        operator=">=", premise=KNOWN_LAW, crossing_horizon="UNCAPPED_RUN_LENGTH",
        guarantee="E[T] >= 252 DAYS IF NEVER CAPPED; 375 / 252 > 1 GIVES NO NONTRIVIAL 375-DAY RISK BOUND"),
    EMPIRICAL: dict(
        operator=">", premise="NEW EPOCH EXCHANGEABLE WITH THE CAL EPOCHS", crossing_horizon="DAYS_1_TO_375",
        guarantee="P(EPOCH MAXIMUM > CUTOFF) <= 0.05 MARGINALLY OVER CAL; NOTHING BEYOND DAY 375")})
BOUNDS = ("lifetime_risk_bound", "epoch_risk_bound", "arl_lower_bound_days")
PROTOCOLS = MappingProxyType({
    "FIXED_LIFETIME_20": (FIXED, LIFETIME, 20.0), "MIXTURE_LIFETIME_20": (MIXTURE, LIFETIME, 20.0),
    "SR_EPOCH_7500": (SR, EPOCH, 7500.0), "SR_RUN_LENGTH_252": (SR, RUN_LENGTH, 252.0),
    "FIXED_CAL_5PCT": (FIXED, EMPIRICAL, None), "MIXTURE_CAL_5PCT": (MIXTURE, EMPIRICAL, None),
    "SR_CAL_5PCT": (SR, EMPIRICAL, None)})
ANALYTIC = MappingProxyType({
    name: math.log(threshold) for name, (_, _, threshold) in PROTOCOLS.items() if threshold is not None})
LONG_PROTOCOLS = ("MIXTURE_LIFETIME_20", "SR_RUN_LENGTH_252")
CONTRASTS = (
    ("MIXTURE_LIFETIME_20", "FIXED_LIFETIME_20"), ("SR_EPOCH_7500", "MIXTURE_LIFETIME_20"),
    ("SR_RUN_LENGTH_252", "SR_EPOCH_7500"), ("MIXTURE_CAL_5PCT", "FIXED_CAL_5PCT"),
    ("SR_CAL_5PCT", "MIXTURE_CAL_5PCT"), ("FIXED_CAL_5PCT", "FIXED_LIFETIME_20"),
    ("MIXTURE_CAL_5PCT", "MIXTURE_LIFETIME_20"), ("SR_CAL_5PCT", "SR_EPOCH_7500"))
UNMATCHED = "ATTAINED_RISKS_AND_GUARANTEES_DIFFER_NOT_A_MATCHED_RISK_COMPARISON"
REUSED = (score_bernoulli_tilt, log_shiryaev_roberts, first_days, strict_cutoff, endpoint, base_outcomes, wilson,
          save_fair_csv, peak_rss_mib)


def seed_sequence(role, base):
    """C18 SeedSequence at its role and base coordinates; no score, sign, protocol or horizon enters the key."""
    return np.random.SeedSequence(ROOT, spawn_key=(ROLES[role], base))


def uniforms(role, bases, days):
    """(B, days) keyed uniforms; a shorter horizon reads a prefix of the same base stream."""
    return np.stack([np.random.default_rng(seed_sequence(role, base)).random(days) for base in bases])


def declared_p0(days):
    """(days,) declared null probabilities in consecutive 25-day blocks, 0.35 first."""
    return np.where(np.arange(days) // BLOCK_DAYS % 2 == 0, *LEVELS)


def alternative_p(eta, days=LENGTH):
    """(days,) label probabilities whose true logit moves by eta from ONSET; earlier days keep the declared values."""
    p0 = declared_p0(days)
    odds = p0 / (1.0 - p0) * math.exp(eta)
    return np.where(np.arange(1, days + 1) < ONSET, p0, odds / (1.0 + odds))


def signed_labels(noise):
    """(2B, days) labels, all plus tilts and then all minus tilts, thresholding the same uniforms."""
    return np.concatenate([noise < alternative_p(eta, noise.shape[1]) for eta in TILTS.values()])


def average_shiryaev_roberts(log_f):
    """(paths, days) log of the equal-weight average over signs of the I11 recurrence run from day 1 on each sign."""
    signs = np.stack([log_shiryaev_roberts(log_f[..., sign], start=1) for sign in range(log_f.shape[2])])
    return np.logaddexp.reduce(signs, axis=0) - math.log(len(signs))


def score_paths(labels):
    """{score: (paths, days) natural-log capital} of labels revealed on their own day under the declared clock."""
    days = np.arange(1, labels.shape[1] + 1)
    inputs = dict(p0=np.broadcast_to(declared_p0(days.size), labels.shape), h=np.ones(labels.shape), eta=ETAS)
    tilt = score_bernoulli_tilt(
        labels, **inputs, event_days=days, arrival_days=days, horizon=days.size, p0_access=PREDICTABLE,
        h_access=PREDICTABLE, mixture_starts=STARTS, start=1)
    return {FIXED: tilt.log_fixed_start, MIXTURE: tilt.log_start_mixture,
            SR: average_shiryaev_roberts(log_bernoulli_factors(labels, **inputs))}


def maxima(paths):
    """CAL reduction: {score: (paths,) maximum log capital over days 1..375}."""
    return {score: path.max(axis=1) for score, path in paths.items()}


def hit_days(paths, cutoffs):
    """{protocol: (paths,) first days or -1}; log capital >= an analytic threshold, strictly > a CAL cutoff."""
    days = {}
    for name, cutoff in cutoffs.items():
        score, reading, _ = PROTOCOLS[name]
        days[name] = first_days(paths[score] > cutoff if reading == EMPIRICAL else paths[score] >= cutoff)
    return days


def cohort(role, workload, n, read):
    """{key: values over n keyed bases} of read(score_paths); ALT values are (2 signs, n) and share their uniforms."""
    parts, signed = {}, workload == "ALT"
    size = BATCH_PATHS // 2 if signed else BATCH_PATHS
    for start in range(0, n, size):
        noise = uniforms(role, range(start, min(start + size, n)), WORKLOADS[workload])
        labels = signed_labels(noise) if signed else noise < declared_p0(noise.shape[1])
        for key, values in read(score_paths(labels)).items():
            parts.setdefault(key, []).append(values.reshape(2, -1) if signed else values)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def claims(name):
    """Identity, premise, crossing horizon and analytic bounds of one protocol; a CAL reading has no analytic bound."""
    score, reading, threshold = PROTOCOLS[name]
    bounds = dict.fromkeys(BOUNDS, math.nan)
    if reading == LIFETIME:
        bounds.update(lifetime_risk_bound=1.0 / threshold, epoch_risk_bound=1.0 / threshold)
    elif threshold is not None:
        bounds["arl_lower_bound_days"] = threshold
        if reading == EPOCH:
            bounds["epoch_risk_bound"] = LENGTH / threshold
    return dict(protocol=name, score=score, reading=reading, **READINGS[reading], **bounds)


def capital_rows():
    """Capital accounting at each start day, day 375 and day 1500: the mixture always totals one initial unit."""
    rows, pairs = [], len(STARTS) * len(ETAS)
    for day in (*STARTS, LENGTH, LONG_DAYS):
        opened = sum(start <= day for start in STARTS)
        rows.append(dict(
            day=day, mixture_starts_opened=opened, mixture_initial_capital_opened=opened / len(STARTS),
            mixture_capital_unopened=1.0 - opened / len(STARTS), mixture_weight_per_start_and_sign=1.0 / pairs,
            sr_units_opened_total=day, sr_weight_per_sign=1.0 / len(ETAS)))
    return rows


def cutoff_rows(fitted, peaks):
    """Every protocol with its log cutoff; CAL rows add the strict rank, its attained level and the CAL exceedances."""
    rows = []
    for name, (score, _, threshold) in PROTOCOLS.items():
        row = dict(claims(name), log_cutoff=ANALYTIC.get(name), capital_cutoff=threshold)
        if name in fitted:
            (cutoff, rank), values = fitted[name], peaks[score]
            n = len(values)
            row.update(
                log_cutoff=cutoff, capital_cutoff=math.exp(cutoff), nominal_alpha=ALPHA, n_cal=n, rank_k=rank,
                attainable=rank <= n, rank_level=1.0 - rank / (n + 1), cal_events=int((values > cutoff).sum()),
                cal_at_cutoff=int((values == cutoff).sum()))
        rows.append(row)
    return rows


def shared_clock(days):
    """First days for the shared endpoint, which starts on day 65: hits on days 1..64 move there and stay prealarms."""
    return np.where((days > 0) & (days < SCAN_START), SCAN_START, days)


def hit_counts(days):
    """First-hit partition: prealarm 1..125, useful 126..250, late 251..375 and no hit."""
    counts = day_counts(endpoint(shared_clock(days))[0])
    return dict(prealarms=counts["count_early"], useful_hits=counts["count_useful"], late_hits=counts["count_late"],
                no_hits=counts["count_absent"])


def outcomes(days):
    """{outcome: (n,) per-base values} of hit days (signs, n), averaged over the signs given."""
    early = (days > 0) & (days < ONSET)
    return dict(base_outcomes(shared_clock(days)), PREALARM=early.mean(axis=0))


def rate(prefix, events, n):
    """Observed share of independent paths with its pointwise Wilson 95 interval."""
    lower, upper = wilson(events, n)
    return {f"{prefix}_{name}": value for name, value in dict(estimate=events / n, lower=lower, upper=upper).items()}


def hold_rows(cutoffs, hold):
    """One null row per protocol: attained risk over days 1..375 with its calendar partition, beside its own claim."""
    rows = []
    for name, days in hold.items():
        events, n = int((days > 0).sum()), len(days)
        rows.append(dict(claims(name), log_cutoff=cutoffs[name], n_hold=n, hold_events=events,
                         **rate("hold_risk", events, n), **hit_counts(days)))
    return rows


def run_length_rows(long_hold, limit=LONG_DAYS):
    """One row per long protocol: first events, censoring at the limit, path-day exposure and mean of min(T, limit)."""
    rows = []
    for name, days in long_hold.items():
        observed, events, n = np.where(days > 0, days, limit), int((days > 0).sum()), len(days)
        rows.append(dict(
            claims(name), observation_limit_day=limit, n_paths=n, events=events,
            events_through_day_375=int(((days > 0) & (days <= LENGTH)).sum()), censored=n - events,
            exposure_path_days=int(observed.sum()), **rate("event_share", events, n),
            **{f"restricted_mean_{key}": value for key, value in mean_interval(observed).items()},
            description="FIRST EVENTS RIGHT-CENSORED AT THE LIMIT; NOT AN ESTIMATE OF THE UNCAPPED ARL"))
    return rows


def risk_columns(hold):
    """{protocol: its own HOLD events, denominator, risk and interval}; nothing is pooled across protocols."""
    names = ("n_hold", "hold_events", "hold_risk_estimate", "hold_risk_lower", "hold_risk_upper")
    return {row["protocol"]: {name: row[name] for name in names} for row in hold}


def outcome_rows(alt, risk):
    """ALT rows per protocol for each sign and both; pooled intervals average the two signs within each base first."""
    rows = []
    for (name, days), (sign, part) in product(alt.items(), SIGN_GROUPS.items()):
        block = days[part]
        category, loss = endpoint(shared_clock(block))
        useful = category == "USEFUL"
        rows.append(dict(
            claims(name), **risk[name], sign=sign, n_base=block.shape[1], n_paths=block.size, **hit_counts(block),
            **{f"{outcome.lower()}_{key}": value for outcome, values in outcomes(block).items()
               for key, value in mean_interval(values).items()},
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(alt, risk):
    """Base-level ALT differences: protocol pairs on each sign and both, then plus minus minus within a protocol."""
    pairs = [("PROTOCOL", sign, own, other, alt[own][part], alt[other][part])
             for (own, other), (sign, part) in product(CONTRASTS, SIGN_GROUPS.items())]
    pairs += [("SIGN", "PLUS_MINUS_MINUS", name, name, days[:1], days[1:]) for name, days in alt.items()]
    rows = []
    for contrast, sign, own, other, left, right in pairs:
        values, reference = outcomes(left), outcomes(right)
        for outcome in values:
            difference = values[outcome] - reference[outcome]
            rows.append(dict(
                contrast=contrast, sign=sign, protocol=own, reference_protocol=other, outcome=outcome,
                n_base=len(difference), n_nonzero=int(np.count_nonzero(difference)), **mean_interval(difference),
                **risk[own], **{f"reference_{key}": value for key, value in risk[other].items()},
                comparison=UNMATCHED if contrast == "PROTOCOL" else "SAME_PROTOCOL_MATCHED_SIGNS"))
    return rows


def run_pilot(save):
    """Save CAL cutoffs, then both HOLD cohorts, and only then draw the paired ALT bases."""
    save("CAPITAL", capital_rows())
    peaks = cohort("CAL", "CAL", SIZES["CAL"], maxima)
    fitted = {name: strict_cutoff(peaks[score], ALPHA)
              for name, (score, reading, _) in PROTOCOLS.items() if reading == EMPIRICAL}
    save("CUTOFFS", cutoff_rows(fitted, peaks))
    cutoffs = MappingProxyType({**ANALYTIC, **{name: cutoff for name, (cutoff, _) in fitted.items()}})
    hold = hold_rows(cutoffs, cohort("HOLD", "HOLD", SIZES["HOLD"], partial(hit_days, cutoffs=cutoffs)))
    save("HOLD", hold)
    lasting = {name: cutoffs[name] for name in LONG_PROTOCOLS}
    save("LONG_HOLD", run_length_rows(
        cohort("LONG_HOLD", "LONG_HOLD", SIZES["LONG_HOLD"], partial(hit_days, cutoffs=lasting))))
    alt, risk = cohort("ALT", "ALT", SIZES["ALT"], partial(hit_days, cutoffs=cutoffs)), risk_columns(hold)
    save("OUTCOMES", outcome_rows(alt, risk))
    save("PAIRED", paired_rows(alt, risk))


def profile():
    """Timings and memory of the four workloads on DEV bases only, at placeholder CAL cutoffs; scores are discarded."""
    never = {name: ANALYTIC.get(name, math.inf) for name in PROTOCOLS}
    lasting, rows = {name: never[name] for name in LONG_PROTOCOLS}, []
    readers = {"CAL": maxima, "LONG_HOLD": partial(hit_days, cutoffs=lasting)}
    for repeat, (workload, days) in product(range(REPEATS), WORKLOADS.items()):
        read = readers.get(workload, partial(hit_days, cutoffs=never))
        start = time.perf_counter()
        cohort("DEV", workload, SIZES["DEV"], read)
        rows.append(dict(
            role="DEV", workload=workload, repeat=repeat, days=days, n_base=SIZES["DEV"],
            seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib()))
    return rows


def projection(timings):
    """Separate projected seconds of CAL, HOLD, LONG_HOLD and ALT at their own slowest DEV cost per base."""
    rows = []
    for workload, days in WORKLOADS.items():
        own = [row for row in timings if row["workload"] == workload]
        cost, n = max(row["seconds"] / row["n_base"] for row in own), SIZES[workload]
        signs = len(TILTS) if workload == "ALT" else 1
        rows.append(dict(
            workload=workload, days=days, n_base=n, scored_paths=signs * n, scored_path_days=signs * n * days,
            dev_seconds_per_base=cost, projected_seconds=cost * n))
    return rows


def digest(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def source_digests():
    """{file: SHA-256} of this module and the reused helpers; a C03 scorer that differs from its manifest is refused."""
    paths = {Path(__file__), *(Path(inspect.getsourcefile(helper)) for helper in REUSED)}
    found = {path.name: digest(path.read_bytes()) for path in sorted(paths)}
    if found["bernoulli_tilt.py"] != C03_SHA256:
        raise RuntimeError("bernoulli_tilt.py does not match the SHA-256 of the C03 manifest")
    return found


def design():
    """JSON-ready plan fixed before any draw; its digest, sources included, must match between DEV and the pilot."""
    return dict(
        domain=DOMAIN, root=ROOT, roles=dict(ROLES), sizes=dict(SIZES), days=dict(WORKLOADS), batch_paths=BATCH_PATHS,
        repeats=REPEATS, key="SEEDSEQUENCE(ROOT, SPAWN_KEY=(ROLE, BASE)); ALL SCORES AND SIGNS SHARE ITS UNIFORMS",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        source_sha256=source_digests(),
        null=dict(block_days=BLOCK_DAYS, levels=LEVELS, first_day=1, arrival="SAME DAY", state="NONE",
                  access="DECLARED PUBLIC CLOCK, EQUAL TO THE NULL GENERATOR LAW; NO ESTIMATED CENTRE"),
        alternative=dict(tilts=dict(TILTS), first_day=ONSET, scale="TRUE LOGIT", pairing="SAME UNIFORMS PER BASE",
                         prealarms="BOTH SIGNS SHARE DAYS 1..125, SO THEIR PREALARMS COINCIDE"),
        scores=dict(names=SCORES, etas=ETAS, eta_weight=0.5, h=1, starts=STARTS, onset_access="NONE",
                    mixture="EACH START AND SIGN OWNS 1 / 24; UNOPENED STARTS HOLD ONE; NO START AFTER DAY 353",
                    shiryaev_roberts="R = (1 + R) F PER SIGN FROM DAY 1, THEN THE EQUAL-WEIGHT AVERAGE"),
        protocols={name: {key: value for key, value in claims(name).items() if value == value} for name in PROTOCOLS},
        calibration=dict(alpha=ALPHA, rule="STRICT CUTOFF AT RANK CEIL((N + 1)(1 - ALPHA)) OF CAL EPOCH MAXIMA"),
        endpoint=dict(epoch=(1, LENGTH), useful=(ONSET, USEFUL_LAST), loss="DAY - 125 IF USEFUL, ELSE CAP", cap=CAP),
        long_hold=dict(protocols=LONG_PROTOCOLS, limit=LONG_DAYS, reading="CENSORED DESCRIPTION; NO ARL ESTIMATE"),
        contrasts=CONTRASTS, intervals="POINTWISE 95: WILSON FOR NULL SHARES, NORMAL OVER BASES FOR MEANS",
        order=("DESIGN", "CAL", "HOLD", "LONG_HOLD", "ALT"))


def fingerprint():
    """SHA-256 of the canonical design, which already holds the digests of its sources."""
    return digest(json.dumps(design(), sort_keys=True).encode())


def profile_refusal(data, reviewed_sha256, elapsed, ceiling):
    """Reason to refuse the pilot before any draw, or None for the reviewed, matching DEV profile within the ceiling."""
    if data is None or digest(data) != reviewed_sha256:
        return "NOT_THE_REVIEWED_DEV_PROFILE"
    record = json.loads(data)
    if record.get("status") != "PROFILE_COMPLETE":
        return "NO_COMPLETE_DEV_PROFILE"
    if record["fingerprint"] != fingerprint():
        return "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE"
    return None if elapsed + record["projected_seconds"] <= ceiling else "PROJECTION_ABOVE_CEILING"


def main(argv=None):
    """Command-line entry point: 0 on a completed stage, 3 when a pilot is refused before any draw."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="C18 lifetime, epoch and run-length readings of Bernoulli tilts.")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True,
                        help="profile: DEV timings only; pilot: gate, then CAL, HOLD, LONG_HOLD and ALT")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--profile", type=Path, help="pilot only: RUN.json of the reviewed DEV profile")
    parser.add_argument("--profile-sha256", help="pilot only: digest of the RUN.json that was reviewed")
    parser.add_argument("--ceiling-seconds", type=float, help="pilot only: largest elapsed plus projected seconds")
    args = parser.parse_args(argv)
    pilot, gate = args.stage == "pilot", (args.profile, args.profile_sha256, args.ceiling_seconds)
    if args.output.exists():
        parser.error(f"{args.output} exists; choose a new output")
    if any((value is not None) != pilot for value in gate):
        parser.error("a pilot needs --profile, --profile-sha256 and --ceiling-seconds; a profile takes none of them")
    if pilot and not 0.0 < args.ceiling_seconds < math.inf:
        parser.error("--ceiling-seconds must be finite and positive")
    record = dict(stage=args.stage, fingerprint=fingerprint())
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", design())

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    if pilot:
        data = args.profile.read_bytes() if args.profile.is_file() else None
        elapsed = time.perf_counter() - start
        refusal = profile_refusal(data, args.profile_sha256, elapsed, args.ceiling_seconds)
        record.update(profile_sha256=args.profile_sha256, ceiling_seconds=args.ceiling_seconds, refusal=refusal)
        if refusal is None:
            run_pilot(save)
        status = "PILOT_COMPLETE" if refusal is None else "PILOT_REFUSED"
    else:
        timings = profile()
        projected = projection(timings)
        save("PROFILE", timings)
        save("PROJECTION", projected)
        record.update(projected_seconds_by_workload={row["workload"]: row["projected_seconds"] for row in projected},
                      projected_seconds=sum(row["projected_seconds"] for row in projected))
        status = "PROFILE_COMPLETE"
    record.update(status=status, elapsed_seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib())
    write_json(args.output / "RUN.json", record)
    print(f"{status}: {args.output / 'RUN.json'} sha256 {digest((args.output / 'RUN.json').read_bytes())}")
    return 3 if status == "PILOT_REFUSED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
