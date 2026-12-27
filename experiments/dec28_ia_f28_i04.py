"""F28-I04: two dependent channels calibrated together in empirical null-tail units, beside two fixed controls.

Channels: bilateral Page on x0 (location) and on x1^2 - 1 (shape), both from day 65 on the same correlated rows.
TAIL_JOINT: SCORE_FIT survival units, their maximum over channels, then one strict CAL cutoff at alpha.
NAIVE_SCALE_1_4_DECLARED_UNIT_MISMATCH: raw scores times (1, 4), their maximum, then one strict CAL cutoff.
MEMBER_UNION: one strict raw CAL cutoff per channel at alpha / 2; an alarm in any channel counts.
Reading: every arm is a pair of raw cutoffs, so RAW_CUTOFFS.csv shows all that separates the arms.
Order: DESIGN, SCORE_FIT, CAL, SEAL, HOLD, then ALT. No score reads a target, sign, onset or offset.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import inspect
import json
import math
import platform
import sys
import time
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec27_ia_c17 as c17
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i09 import rate
from experiments.dec27_ia_c11 import digest
from experiments.dec27_ia_c16 import peak_rss_mib, write_json
from experiments.pca_info_direction import SCORE_START, page_path
from experiments.pca_info_direction_run import LENGTH, ONSET, day_counts
from jepadrift.monitors import epoch_tail_bank as tail_bank
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

DOMAIN, ENTROPY = "F28_I04", (2026122804, 0x463238493034)
ROLES = MappingProxyType({"DEV": 1, "SCORE_FIT": 2, "CAL": 3, "HOLD": 4, "ALT": 5})
SIZES = MappingProxyType({"DEV": 128, "SCORE_FIT": 1024, "CAL": 512, "HOLD": 1024, "ALT": 128})
ALPHA, REPEATS, K, RHO = 0.05, 3, 2, 0.5
LAST_SHIFT_DAY, CAP = c17.LAST_STEP_DAY, c17.EPISODE_DAYS
CLOCK = tail_bank.ScoringClock(first=SCORE_START, last=LENGTH)
CHANNELS = ("LOCATION_PAGE_X0", "SHAPE_PAGE_X1_SQUARED_MINUS_1")
ALLOWANCES, MULTIPLIERS = (0.125, 0.25), (1.0, 4.0)
LOCATION, SHAPE, NO_SHIFT, SIGNS = "LOCATION", "SHAPE", c17.NO_STEP, ("PLUS", "MINUS")
TARGETS = MappingProxyType({LOCATION: (0.5, -0.5), SHAPE: (2.0, 0.5)})
ARMS = TAIL, SCALED, MEMBERS = "TAIL_JOINT", "NAIVE_SCALE_1_4_DECLARED_UNIT_MISMATCH", "MEMBER_UNION"
MEMBER_STATISTICS = tuple(f"{MEMBERS}__{channel}" for channel in CHANNELS)
RULES = MappingProxyType({
    TAIL: "MAX OF SCORE_FIT TAIL UNITS > ONE CAL CUTOFF AT ALPHA",
    SCALED: "MAX OF 1 * LOCATION AND 4 * SHAPE > ONE CAL CUTOFF AT ALPHA",
    MEMBERS: "ANY RAW CHANNEL > ITS OWN CAL CUTOFF AT ALPHA / 2"})
GUARANTEES = MappingProxyType({
    TAIL: "EPOCH RISK <= ALPHA, MARGINAL OVER EXCHANGEABLE CAL AND NEW EPOCHS GIVEN SCORE_FIT",
    SCALED: "EPOCH RISK <= ALPHA, MARGINAL OVER EXCHANGEABLE CAL AND NEW EPOCHS",
    MEMBERS: "EPOCH RISK <= ALPHA BY A UNION BOUND OVER MEMBERS, EACH WITH EXCHANGEABLE CAL AND NEW EPOCHS"})
CONTRASTS = ((TAIL, SCALED), (TAIL, MEMBERS))
UNMATCHED = "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"
INTERVAL = "NORMAL_95_OVER_BASES_GIVEN_THE_FROZEN_MAP_AND_CUTOFFS"
CROSSABLE, SATURATED = "CUTOFF_BELOW_SATURATION", "NO_PATH_CAN_CROSS"
REUSED = (tail_bank.fit_tail_map, c17.episode_endpoint, endpoint, mean_interval, rate, digest, peak_rss_mib, page_path,
          day_counts, save_fair_csv, wilson)


@dataclass(frozen=True, eq=False)
class FrozenBank:
    """The fitted map and every CAL cutoff, complete before HOLD is drawn."""
    tail_map: tail_bank.EpochTailMap
    joint: tail_bank.StrictThreshold
    scaled: tail_bank.StrictThreshold
    members: tuple[tail_bank.StrictThreshold, ...]

    def thresholds(self):
        """{calibrated statistic: threshold} of both joint arms and of each member."""
        return {TAIL: self.joint, SCALED: self.scaled, **dict(zip(MEMBER_STATISTICS, self.members))}

    def raw_cutoffs(self):
        """{arm: (channels,) raw cutoffs} whose any-channel strict crossing gives the same alarms as the arm."""
        return {TAIL: self.tail_map.raw_cutoffs(self.joint.cutoff), SCALED: self.scaled.cutoff / np.array(MULTIPLIERS),
                MEMBERS: np.array([member.cutoff for member in self.members])}


@dataclass(frozen=True)
class ReadyRecord:
    """Typed hand-off of the kernel to another host: names, clock, operators and digests, never a path."""
    schema: str
    status: str
    kernel: str
    kernel_sha256: str
    axes: tuple[str, ...]
    channels: tuple[str, ...]
    first_scored_tick: int
    last_scored_tick: int
    tick_base: int
    warm_up: str
    fit_seal_sequence: tuple[str, ...]
    crossing_operators: dict[str, str]
    scope: str
    lineage: dict[str, str]


def seed_sequence(role, base):
    """SeedSequence of one role and base; no channel, arm, target or sign enters the key."""
    return np.random.SeedSequence(list(ENTROPY), spawn_key=(ROLES[role], base))


def innovations(role, n):
    """(n, LENGTH, K) independent standard normals of the first n bases of one role."""
    return np.stack([
        np.random.default_rng(seed_sequence(role, base)).standard_normal((LENGTH, K)) for base in range(n)])


def observe(noise):
    """(n, LENGTH, K) null rows: unit variances, correlation RHO between coordinates, independent days."""
    return np.stack([noise[..., 0], RHO * noise[..., 0] + math.sqrt(1.0 - RHO ** 2) * noise[..., 1]], axis=-1)


def inject(rows, target, change):
    """Copy of the rows with x0 shifted by change, or the variance of x1 multiplied by it, on days 126..189 only."""
    shifted = rows.copy()
    episode = shifted[:, ONSET - 1:LAST_SHIFT_DAY]
    if target == LOCATION:
        episode[..., 0] += change
    else:
        episode[..., 1] *= math.sqrt(change)
    return shifted


def bilateral_page(stream, allowance):
    """(n, LENGTH) larger of the two Page paths of +/- stream minus the allowance, started on day 65."""
    return np.maximum(*(page_path(sign * stream - allowance, SCORE_START) for sign in (1.0, -1.0)))


def channel_scores(rows):
    """(paths, ticks, channels) location and shape scores; both use the known null mean 0 and variance 1."""
    streams = rows[..., 0], rows[..., 1] ** 2 - 1.0
    return np.stack([bilateral_page(stream, allowance) for stream, allowance in zip(streams, ALLOWANCES)], axis=-1)


def null_scores(role, n):
    """(n, LENGTH, channels) scores of the first n null bases of one role."""
    return channel_scores(observe(innovations(role, n)))


def calibrate(tail_map, scores):
    """All CAL cutoffs of the three arms from the same complete null paths and an already fitted map."""
    return FrozenBank(
        tail_map=tail_map,
        joint=tail_bank.fit_joint_threshold(tail_bank.joint_path(scores, tail_map), CLOCK, ALPHA),
        scaled=tail_bank.fit_joint_threshold(tail_bank.scaled_path(scores, MULTIPLIERS, CLOCK), CLOCK, ALPHA),
        members=tail_bank.fit_member_thresholds(scores, CLOCK, ALPHA))


def epoch_statistics(scores, tail_map):
    """{calibrated statistic: (paths,) complete-path maximum over days 65..375}."""
    return {TAIL: tail_bank.joint_path(scores, tail_map)[:, -1],
            SCALED: tail_bank.scaled_path(scores, MULTIPLIERS, CLOCK)[:, -1],
            **dict(zip(MEMBER_STATISTICS, tail_bank.epoch_maxima(scores, CLOCK).T))}


def first_days(scores, frozen):
    """{arm: (paths,) first strict crossing day in 65..375, else -1}."""
    return {
        TAIL: tail_bank.first_crossings(tail_bank.joint_path(scores, frozen.tail_map), frozen.joint, CLOCK),
        SCALED: tail_bank.first_crossings(tail_bank.scaled_path(scores, MULTIPLIERS, CLOCK), frozen.scaled, CLOCK),
        MEMBERS: tail_bank.first_member_crossings(scores, frozen.members, CLOCK)}


def fit_stage(role, n):
    """Tail map of n null bases of one role."""
    return tail_bank.fit_tail_map(null_scores(role, n), CLOCK, CHANNELS)


def cal_stage(role, n, tail_map):
    """(FrozenBank, epoch statistics) of n null bases of one role."""
    scores = null_scores(role, n)
    return calibrate(tail_map, scores), epoch_statistics(scores, tail_map)


def hold_stage(role, n, frozen):
    """({arm: first days}, epoch statistics) of n null bases of one role at frozen cutoffs."""
    scores = null_scores(role, n)
    return first_days(scores, frozen), epoch_statistics(scores, frozen.tail_map)


def alt_stage(role, n, frozen):
    """{arm: {target: (signs, n) first days}}; all four cells transform the same null rows of each base."""
    rows, hits = observe(innovations(role, n)), {arm: {} for arm in ARMS}
    for target, changes in TARGETS.items():
        cells = [first_days(channel_scores(inject(rows, target, change)), frozen) for change in changes]
        for arm in ARMS:
            hits[arm][target] = np.stack([cell[arm] for cell in cells])
    return hits


def labels(arm):
    """Rule, claim and nominal level of one arm."""
    return dict(arm=arm, rule=RULES[arm], guarantee=GUARANTEES[arm], nominal_alpha=ALPHA)


def resolution_rows(tail_map):
    """One row per channel: SCORE_FIT size, finest survival, saturation and exact ties among the fitted maxima."""
    m, levels, rows = tail_map.fit_epochs, tail_map.levels, []
    for channel, fitted in zip(CHANNELS, tail_map.sorted_maxima.T):
        distinct = np.unique(fitted).size
        rows.append(dict(
            channel=channel, n_fit=m, smallest_survival=1.0 / (m + 1), saturation_unit=float(levels[0]),
            top_unit_step=float(levels[0] - levels[1]), fit_epochs_beyond_member_level=m * ALPHA / len(CHANNELS),
            distinct_maxima=distinct, tied_maxima=m - distinct, smallest_maximum=float(fitted[0]),
            largest_maximum=float(fitted[-1]), extrapolation="NONE", map_sha256=tail_map.sha256()))
    return rows


def unit_ceiling(frozen, statistic):
    """Saturation of the tail statistic; raw statistics have none."""
    return float(frozen.tail_map.levels[0]) if statistic == TAIL else math.inf


def calibration_rows(frozen, cal):
    """Every strict CAL cutoff with its rank, CAL crossings and whether any path can still exceed it."""
    rows = []
    for statistic, threshold in frozen.thresholds().items():
        ceiling, cutoff = unit_ceiling(frozen, statistic), threshold.cutoff
        rows.append(dict(
            statistic=statistic, level=float(threshold.level), n_cal=threshold.n_cal, rank_k=threshold.rank,
            attainable=threshold.attainable, cutoff=cutoff, cal_events=int((cal[statistic] > cutoff).sum()),
            saturation_unit=ceiling, resolution=CROSSABLE if cutoff < ceiling else SATURATED))
    return rows


def raw_cutoff_rows(frozen, cal):
    """Equivalent raw cutoff of each channel under each arm, with CAL crossings by channel and by any channel."""
    maxima, rows = np.stack([cal[name] for name in MEMBER_STATISTICS], axis=1), []
    for arm, cutoffs in frozen.raw_cutoffs().items():
        crossed = maxima > cutoffs
        rows += [dict(
            labels(arm), channel=channel, raw_cutoff=float(cutoffs[j]), n_cal=len(maxima),
            cal_channel_events=int(crossed[:, j].sum()), cal_any_channel_events=int(crossed.any(axis=1).sum()))
            for j, channel in enumerate(CHANNELS)]
    return rows


def tie_rows(frozen, cal, hold):
    """Exact CAL and HOLD ties of each calibrated statistic: at the cutoff, across roles and at saturation."""
    rows = []
    for statistic, threshold in frozen.thresholds().items():
        fitted, fresh, cutoff = cal[statistic], hold[statistic], threshold.cutoff
        ceiling = unit_ceiling(frozen, statistic)
        rows.append(dict(
            statistic=statistic, cutoff=cutoff, n_cal=fitted.size, n_hold=fresh.size,
            cal_at_cutoff=int((fitted == cutoff).sum()), hold_at_cutoff=int((fresh == cutoff).sum()),
            cal_distinct=np.unique(fitted).size, hold_distinct=np.unique(fresh).size,
            hold_equal_to_a_cal_value=int(np.isin(fresh, fitted).sum()),
            cal_saturated=int((fitted == ceiling).sum()), hold_saturated=int((fresh == ceiling).sum())))
    return rows


def hold_rows(hold):
    """Attained null risk of each arm over days 65..375, with null prealarms and first-hit classes."""
    rows = []
    for arm, days in hold.items():
        category, _ = c17.episode_endpoint(days)
        rows.append(dict(
            labels(arm), n_base=days.size, **rate("hold_risk", (days > 0).sum(), days.size),
            **rate("hold_prealarm", (category == "PRE_ONSET").sum(), days.size), **day_counts(category)))
    return rows


def risk_columns(table):
    """{arm: its own HOLD events, denominator, estimate and Wilson limits}."""
    return {row["arm"]: {name: value for name, value in row.items() if name.startswith("hold_risk_")} for row in table}


def sign_groups(days):
    """[(sign, (signs, n) first days)]: each sign and then both, or the single null row."""
    return [(NO_SHIFT, days)] if len(days) == 1 else [*zip(SIGNS, (days[:1], days[1:])), (c17.BOTH, days)]


def outcome_rows(alt, risk):
    """One ALT row per arm, target family and sign group with its own path and base denominators."""
    rows = []
    for arm, target in product(ARMS, TARGETS):
        for sign, days in sign_groups(alt[arm][target]):
            category, loss = c17.episode_endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                labels(arm), target=target, sign=sign, n_base=days.shape[1], n_paths=days.size, **risk[arm],
                **day_counts(category), prealarm_bases=int((category == "PRE_ONSET").any(axis=0).sum()),
                **{f"{outcome.lower()}_{name}": value for outcome, values in c17.base_values(target, days).items()
                   for name, value in mean_interval(values).items()}, interval=INTERVAL,
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(role, hits, risk):
    """Per-base left-minus-right differences of every contrast, by target family and sign group."""
    rows = []
    for (left, right), target in product(CONTRASTS, hits[TAIL]):
        for (sign, own), (_, other) in zip(sign_groups(hits[left][target]), sign_groups(hits[right][target])):
            values, reference = c17.base_values(target, own), c17.base_values(target, other)
            for outcome in values:
                difference = values[outcome] - reference[outcome]
                rows.append(dict(
                    role=role, target=target, sign=sign, arm=left, reference_arm=right, outcome=outcome,
                    n_base=difference.size, n_arm_larger=int((difference > 0).sum()),
                    n_reference_larger=int((difference < 0).sum()), **mean_interval(difference), interval=INTERVAL,
                    **risk[left], **{f"reference_{name}": value for name, value in risk[right].items()},
                    comparison=UNMATCHED))
    return rows


def first_hit_rows(role, hits):
    """One row per target, sign and base with the first hit day, or -1, of every arm."""
    return [dict(role=role, target=target, sign=sign, base=base,
                 **{arm.lower(): int(hits[arm][target][s, base]) for arm in ARMS})
            for target, days in hits[TAIL].items()
            for s, sign in enumerate(SIGNS if len(days) > 1 else (NO_SHIFT,)) for base in range(days.shape[1])]


def seal_record(frozen):
    """Map digest and every cutoff, written before the first HOLD draw."""
    return dict(
        status="SEALED_BEFORE_HOLD", design_sha256=fingerprint(), map_sha256=frozen.tail_map.sha256(),
        thresholds={statistic: dict(cutoff=threshold.cutoff, rank=threshold.rank, n_cal=threshold.n_cal,
                                    level=str(threshold.level))
                    for statistic, threshold in frozen.thresholds().items()})


def ready_record(frozen):
    """READY hand-off of the kernel, tied by digests to the sealed synthetic run that exercised it."""
    return ReadyRecord(
        schema="epoch_tail_bank_ready_v1", status="READY", kernel=tail_bank.__name__,
        kernel_sha256=digest(Path(tail_bank.__file__).read_bytes()), axes=tail_bank.AXES, channels=CHANNELS,
        first_scored_tick=CLOCK.first, last_scored_tick=CLOCK.last, tick_base=1, warm_up=tail_bank.WARM_UP,
        fit_seal_sequence=tail_bank.SEQUENCE, crossing_operators=dict(tail_bank.OPERATORS),
        scope="one exchangeable null epoch on the stated clock; no channel independence, e-value or anytime claim",
        lineage=dict(brief="F28-I04", follows="C17", runner="experiments.dec28_ia_f28_i04",
                     design_sha256=fingerprint(), map_sha256=frozen.tail_map.sha256(),
                     evidence="one synthetic Gaussian K2 pilot"))


def run_pilot(save, record):
    """Freeze the map and all CAL cutoffs, save every HOLD table, and only then draw the paired ALT bases."""
    costs = []

    def staged(workload, stage, *inputs):
        start = time.perf_counter()
        result = stage(workload, SIZES[workload], *inputs)
        costs.append(dict(workload=workload, n_base=SIZES[workload], seconds=time.perf_counter() - start,
                          process_peak_rss_mib=peak_rss_mib()))
        return result

    tail_map = staged("SCORE_FIT", fit_stage)
    save("SCORE_FIT", resolution_rows(tail_map))
    frozen, cal = staged("CAL", cal_stage, tail_map)
    save("CALIBRATION", calibration_rows(frozen, cal))
    save("RAW_CUTOFFS", raw_cutoff_rows(frozen, cal))
    record("SEAL", seal_record(frozen))
    hold, maxima = staged("HOLD", hold_stage, frozen)
    table = hold_rows(hold)
    risk, null_hits = risk_columns(table), {arm: {NO_SHIFT: days[None]} for arm, days in hold.items()}
    save("HOLD", table)
    save("HOLD_TIES", tie_rows(frozen, cal, maxima))
    save("HOLD_PAIRED", paired_rows("HOLD", null_hits, risk))
    save("HOLD_FIRST_HITS", first_hit_rows("HOLD", null_hits))
    alt = staged("ALT", alt_stage, frozen)
    save("OUTCOMES", outcome_rows(alt, risk))
    save("PAIRED", paired_rows("ALT", alt, risk))
    save("ALT_FIRST_HITS", first_hit_rows("ALT", alt))
    save("COST", costs)
    record("READY", asdict(ready_record(frozen)))


def profile():
    """Timings and memory of the four workloads on DEV bases only; every DEV map, cutoff and score is discarded."""
    n, rows = SIZES["DEV"], []
    tail_map = fit_stage("DEV", n)
    frozen, _ = cal_stage("DEV", n, tail_map)
    runs = dict(SCORE_FIT=(fit_stage,), CAL=(cal_stage, tail_map), HOLD=(hold_stage, frozen), ALT=(alt_stage, frozen))
    for repeat, (workload, (stage, *inputs)) in product(range(REPEATS), runs.items()):
        start = time.perf_counter()
        stage("DEV", n, *inputs)
        rows.append(dict(role="DEV", workload=workload, repeat=repeat, n_base=n, seconds=time.perf_counter() - start,
                         process_peak_rss_mib=peak_rss_mib()))
    return rows


def projection(timings):
    """Projected seconds of each final role at its own slowest DEV cost per base; tables are not projected."""
    rows = []
    for workload in ("SCORE_FIT", "CAL", "HOLD", "ALT"):
        cost = max(row["seconds"] / row["n_base"] for row in timings if row["workload"] == workload)
        rows.append(dict(workload=workload, n_base=SIZES[workload], dev_seconds_per_base=cost,
                         projected_seconds=cost * SIZES[workload]))
    return rows


def source_digests():
    """{file name: SHA-256} of this module, the kernel and the files of the reused helpers."""
    paths = {Path(__file__), *(Path(inspect.getsourcefile(helper)) for helper in REUSED)}
    return {path.name: digest(path.read_bytes()) for path in sorted(paths)}


def design():
    """JSON-ready plan fixed before any draw; its digest, sources included, ties a DEV profile to its pilot."""
    return dict(
        domain=DOMAIN, entropy=ENTROPY, roles=dict(ROLES), sizes=dict(SIZES), repeats=REPEATS,
        key="SEEDSEQUENCE(ENTROPY, SPAWN_KEY=(ROLE, BASE)); ARMS, TARGETS AND SIGNS SHARE THE DRAW OF A BASE",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        source_sha256=source_digests(),
        null=dict(law="GAUSSIAN K2, INDEPENDENT DAYS", correlation=RHO, mean=0.0, variance=1.0),
        scores=dict(axes=tail_bank.AXES, channels=CHANNELS, allowances=ALLOWANCES, start_day=SCORE_START,
                    access="KNOWN NULL MEAN AND VARIANCE; NO TARGET, SIGN, ONSET OR OFFSET"),
        targets={target: dict(zip(SIGNS, changes)) for target, changes in TARGETS.items()},
        target_units={LOCATION: "SHIFT OF THE X0 MEAN", SHAPE: "MULTIPLIER OF THE X1 VARIANCE; CORRELATION KEPT"},
        families="NEVER POOLED; PREALARMS COINCIDE ACROSS TARGETS AND SIGNS BECAUSE DAYS 1..125 ARE SHARED",
        arms={arm: labels(arm) for arm in ARMS}, multipliers=MULTIPLIERS, contrasts=CONTRASTS,
        scale_note="ONE DECLARED MISMATCH, NOT A TUNED OR NATURAL SCALE; NO WEIGHT GRID",
        calibration=dict(alpha=ALPHA, member_level=ALPHA / len(CHANNELS), rank="CEIL((N + 1)(1 - LEVEL)), STRICT >",
                         saturation="UNITS STOP AT LOG(SCORE_FIT + 1); A CUTOFF THERE CANNOT BE CROSSED"),
        clock=dict(length=LENGTH, first_scored=SCORE_START, onset=ONSET, useful_last=LAST_SHIFT_DAY, cap=CAP,
                   classes="PREALARM 65..125, USEFUL 126..189, LATE 190..375, ABSENT", onset_reset=False),
        intervals=dict(rates="WILSON 95 OVER BASES", means=INTERVAL, multiplicity="NONE"),
        order=("DESIGN", "SCORE_FIT", "CAL", "SEAL", "HOLD", "ALT", "READY"))


def fingerprint():
    """SHA-256 of the canonical design, which already holds the digests of its sources."""
    return digest(json.dumps(design(), sort_keys=True).encode())


def profile_refusal(data, reviewed_sha256, elapsed, ceiling):
    """Reason to refuse the pilot before any draw, or None for the reviewed, matching DEV profile within the ceiling."""
    if data is None or digest(data) != reviewed_sha256:
        return "NOT_THE_REVIEWED_DEV_PROFILE"
    profiled = json.loads(data)
    if profiled.get("status") != "PROFILE_COMPLETE":
        return "NO_COMPLETE_DEV_PROFILE"
    if profiled["fingerprint"] != fingerprint():
        return "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE"
    return None if elapsed + profiled["projected_seconds"] <= ceiling else "PROJECTION_ABOVE_CEILING"


def main(argv=None):
    """Command-line entry point: 0 on a completed stage, 3 when a pilot is refused before any draw."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I04 joint calibration in empirical null-tail units.")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True,
                        help="profile: DEV timings only; pilot: gate, then SCORE_FIT, CAL, HOLD and ALT")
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
    args.output.mkdir(parents=True)
    run = dict(stage=args.stage, fingerprint=fingerprint())

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    def record(name, values):
        write_json(args.output / f"{name}.json", values)

    record("DESIGN", design())
    if pilot:
        data = args.profile.read_bytes() if args.profile.is_file() else None
        elapsed = time.perf_counter() - start
        refusal = profile_refusal(data, args.profile_sha256, elapsed, args.ceiling_seconds)
        run.update(profile_sha256=args.profile_sha256, ceiling_seconds=args.ceiling_seconds, refusal=refusal)
        if refusal is None:
            run_pilot(save, record)
        status = "PILOT_COMPLETE" if refusal is None else "PILOT_REFUSED"
    else:
        timings = profile()
        projected = projection(timings)
        save("PROFILE", timings)
        save("PROJECTION", projected)
        run["projected_seconds"] = math.fsum(row["projected_seconds"] for row in projected)
        status = "PROFILE_COMPLETE"
    run.update(status=status, elapsed_seconds=time.perf_counter() - start, process_peak_rss_mib=peak_rss_mib())
    record("RUN", run)
    print(f"{status}: RUN.json sha256 {digest((args.output / 'RUN.json').read_bytes())}")
    return 3 if status == "PILOT_REFUSED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
