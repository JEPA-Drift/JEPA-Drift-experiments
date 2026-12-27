"""DEC27 IA C07 runner: eight-arm finite-prior pilot on one synthetic K20 N(0, I) world at a common raw daily J."""
import argparse
import json
import math
import sys
import time
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec27_ia_c07 as kernel
from experiments.audit_shape_runner import (
    CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, first_hit, mean_interval, row_maxima,
)
from experiments.ia_day_design import K20, read_only
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction_run import base_outcomes, day_counts
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.covariance import eigh_desc, ledoit_wolf
from jepadrift.stats.intervals import wilson

DOMAIN, ROOT, J, ALPHAS = "DEC27_IA_C07", 2026122707, 0.2231435513142, (0.05, 0.025)
ROLES = MappingProxyType({"FIT": 1, "DEV_NULL": 2, "DEV_ALT": 3, "CAL": 4, "HOLD": 5, "ALT": 6})
SIZES = MappingProxyType({"DEV_NULL": 32, "DEV_ALT": 16, "CAL": 512, "HOLD": 1024, "ALT": 128})
IN_16, HELD_OUT = CASES = ("IN_16", "HELD_OUT_65_256")
STREAMS = MappingProxyType({"SIMULATION": 1, IN_16: 2, HELD_OUT: 3})
FIT_ROWS, BATCH_PATHS, SIGNS = 512, 32, ("PLUS", "MINUS")
PATHS_PER_BASE = MappingProxyType({"DEV_NULL": 1, "DEV_ALT": len(SIGNS) * len(CASES)})
TIMED_ON = MappingProxyType({"CAL": "DEV_NULL", "HOLD": "DEV_NULL", "ALT": "DEV_ALT"})
START_TICKS = (65, 95, 126, 158, 190, 222, 254, 286, 318, 350)
ONSET_ACCESS = MappingProxyType({
    kernel.FIXED_START: "TRUE_ONSET_PRIVILEGED", kernel.START_MIXTURE: "ONLINE_NO_ONSET_ACCESS"})
GEOMETRY = MappingProxyType({
    kernel.KNOWN_NULL: "MATCHED: TRUE NULL CENTRE AND COVARIANCE",
    kernel.FIT_WHITENED: "MISMATCHED: ROWS IN ESTIMATED COORDINATES, DICTIONARY LEFT IN TRUE-NULL UNITS"})
CONTRASTS = MappingProxyType({
    "DICTIONARY_SIZE": ("size", *kernel.NESTED_SIZES),
    "ONSET_ACCESS": ("start_rule", kernel.FIXED_START, kernel.START_MIXTURE),
    "COVARIANCE": ("input_tag", kernel.KNOWN_NULL, kernel.FIT_WHITENED)})
INTERVAL = "POINTWISE_NORMAL_95_OVER_BASES_SIGNS_AVERAGED_FIRST"
USE = "EMPIRICAL_CAL_CUTOFF_ALL_ARMS_NO_VILLE_CLAIM"
COMPARISON = "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"


class WallCeilingError(RuntimeError):
    """The declared wall ceiling was reached before the next batch."""


@dataclass(frozen=True)
class WallClock:
    """Start reading of time.perf_counter and the declared ceiling in seconds."""
    start: float
    limit: float

    def elapsed(self):
        """Seconds since the start."""
        return time.perf_counter() - self.start

    def gate(self, projected):
        """Elapsed-plus-projected decision against the ceiling, taken before FIT and CAL."""
        elapsed = self.elapsed()
        return dict(elapsed_seconds=elapsed, projected_seconds=projected, limit_seconds=self.limit,
                    passed=elapsed + projected <= self.limit)

    def check(self, role):
        """Raise WallCeilingError when the ceiling has passed before a batch of one role."""
        if self.elapsed() > self.limit:
            raise WallCeilingError(role)


class Arm(NamedTuple):
    """One of the eight arms: dictionary size, declared input tag and start rule."""
    size: int
    input_tag: str
    start_rule: str

    @property
    def name(self):
        """Short arm name."""
        return f"D{self.size}_{self.input_tag}_{self.start_rule}"


ARMS = tuple(Arm(*key) for key in product(
    kernel.NESTED_SIZES, (kernel.KNOWN_NULL, kernel.FIT_WHITENED), (kernel.FIXED_START, kernel.START_MIXTURE)))


@dataclass(frozen=True, eq=False)
class Whitening:
    """Frozen centre (K,) and symmetric matrix (K, K) of one input branch, with its FIT row count and shrinkage."""
    centre: np.ndarray
    matrix: np.ndarray
    fit_rows: int
    shrinkage: float

    def apply(self, raw):
        """Raw rows (..., K) in the scored coordinates of this branch."""
        return (raw - self.centre) @ self.matrix.T


@dataclass(frozen=True, eq=False)
class Scorer:
    """Working inputs fixed before CAL: {tag: Whitening}, {size: FinitePrior} and the online StartPrior."""
    whitenings: MappingProxyType
    priors: MappingProxyType
    starts: kernel.StartPrior


def generator(role, base, stream):
    """Generator of one (role, base, stream) coordinate under the C07 root."""
    return np.random.default_rng(np.random.SeedSequence(ROOT, spawn_key=(ROLES[role], base, STREAMS[stream])))


def noise(role, bases, count=LENGTH):
    """(B, count, K) clean N(0, I) rows of independent bases."""
    return np.stack([generator(role, base, "SIMULATION").standard_normal((count, K20)) for base in bases])


@lru_cache(maxsize=None)
def target_sources():
    """{case: (first one-based entry, (M, K) shifts)} of the generator, all at raw daily J."""
    return MappingProxyType({
        IN_16: (1, kernel.nested_prior(K20, J, kernel.NESTED_SIZES[0]).shifts),
        HELD_OUT: (kernel.SOURCE_SIZE + 1, kernel.held_out_shifts(K20, J))})


def draw_targets(role, case, bases):
    """((B,) one-based source entries, (B, K) raw shifts), uniform per base on the target key of one case."""
    first, shifts = target_sources()[case]
    picks = np.array([generator(role, base, case).integers(len(shifts)) for base in bases])
    return first + picks, shifts[picks]


def signed_paths(background, shifts):
    """(2B, H, K) raw paths from ONSET on: all plus shifts, then the minus shifts on the same backgrounds."""
    paths = np.concatenate([background, background])
    paths[:, ONSET - 1:] += np.concatenate([shifts, -shifts])[:, None]
    return paths


def fit_whitening(rows):
    """Whitening from the mean and Ledoit-Wolf covariance of clean rows (n, K), by the symmetric inverse root."""
    covariance, shrinkage = ledoit_wolf(rows)
    values, vectors = eigh_desc(covariance)
    matrix = (vectors / np.sqrt(values)) @ vectors.T
    return Whitening(read_only(rows.mean(axis=0)), read_only(matrix), len(rows), shrinkage)


def make_scorer(fitted):
    """Scorer of the known null and one fitted whitening with both nested priors and the equal-weight start grid."""
    known = Whitening(read_only(np.zeros(K20)), read_only(np.eye(K20)), 0, math.nan)
    return Scorer(
        MappingProxyType({kernel.KNOWN_NULL: known, kernel.FIT_WHITENED: fitted}),
        MappingProxyType({size: kernel.nested_prior(K20, J, size) for size in kernel.NESTED_SIZES}),
        kernel.StartPrior(START_TICKS, np.full(len(START_TICKS), 1.0 / len(START_TICKS)), LENGTH))


def arm_scores(raw, scorer):
    """{arm: OnsetScores} read from raw rows (B, H, K) and the frozen working inputs, never from a label or target."""
    rows, scores = {tag: whitening.apply(raw) for tag, whitening in scorer.whitenings.items()}, {}
    for arm in ARMS:
        inputs = (rows[arm.input_tag], scorer.priors[arm.size])
        if arm.start_rule == kernel.FIXED_START:
            scores[arm] = kernel.fixed_start_score(*inputs, ONSET, LENGTH, input_tag=arm.input_tag)
        else:
            scores[arm] = kernel.start_mixture_score(*inputs, scorer.starts, input_tag=arm.input_tag)
    return scores


def batches(count, size):
    """Consecutive base ranges of at most size bases."""
    return [range(start, min(start + size, count)) for start in range(0, count, size)]


def no_check(role):
    """Ceiling check of the bounded DEV profile, which never stops."""


def null_cohort(role, scorer, reduce, check=no_check):
    """{arm: reduce(arm, log capital), bases last} over the clean bases of one null role."""
    parts = {arm: [] for arm in ARMS}
    for bases in batches(SIZES[role], BATCH_PATHS):
        check(role)
        for arm, scores in arm_scores(noise(role, bases), scorer).items():
            parts[arm].append(reduce(arm, scores.log_capital))
    return {arm: np.concatenate(values, axis=-1) for arm, values in parts.items()}


def alt_cohort(role, scorer, reduce, check=no_check):
    """({(case, arm): reduced values (m, 2 signs, bases)}, generator-side selections) on shared backgrounds."""
    parts, selections = {}, []
    for bases in batches(SIZES[role], BATCH_PATHS // 2):
        check(role)
        background = noise(role, bases)
        for case in CASES:
            entries, shifts = draw_targets(role, case, bases)
            selections += selection_rows(case, bases, entries, shifts, scorer)
            for arm, scores in arm_scores(signed_paths(background, shifts), scorer).items():
                values = np.reshape(reduce(arm, scores.log_capital), (-1, len(SIGNS), len(bases)))
                parts.setdefault((case, arm), []).append(values)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}, selections


def selection_rows(case, bases, entries, shifts, scorer):
    """Generator-side row per base and sign: entry, support, raw J, dictionary cosines and fitted-branch image."""
    matrix, rows = scorer.whitenings[kernel.FIT_WHITENED].matrix, []
    for sign, signed in zip(SIGNS, (shifts, -shifts)):
        for base, entry, shift in zip(bases, entries, signed):
            image = matrix @ shift
            rows.append(dict(
                case=case, base=base, sign=sign, entry=int(entry), access="GENERATOR_ONLY",
                support=";".join(str(axis) for axis in np.flatnonzero(shift)), support_size=np.count_nonzero(shift),
                raw_j=0.5 * float(shift @ shift),
                **{f"max_cosine_d{size}": float((prior.shifts @ shift).max() / (2.0 * J))
                   for size, prior in scorer.priors.items()},
                fit_image_j=0.5 * float(image @ image),
                fit_image_cosine=float(image @ shift / math.sqrt(2.0 * J * (image @ image)))))
    return rows


def labels(arm):
    """Identity, onset access, geometry and empirical-use columns of one arm."""
    return dict(arm=arm.name, dictionary_size=arm.size, input_tag=arm.input_tag, start_rule=arm.start_rule,
                onset_access=ONSET_ACCESS[arm.start_rule], geometry=GEOMETRY[arm.input_tag], use=USE)


def geometry_rows(scorer):
    """Mean norm and covariance error of truly N(0, I) null rows in the scored coordinates of each branch."""
    return [dict(input_tag=tag, geometry=GEOMETRY[tag], reading=kernel.INPUT_READING[tag], fit_rows=item.fit_rows,
                 shrinkage=item.shrinkage, scored_null_mean_norm=float(np.linalg.norm(item.matrix @ item.centre)),
                 scored_null_covariance_error=float(np.linalg.norm(item.matrix @ item.matrix.T - np.eye(K20))),
                 access="OFFLINE_DIAGNOSTIC_ONLY") for tag, item in scorer.whitenings.items()]


def cutoff_rows(cuts, cal):
    """Strict CAL rank and log-capital cutoff per arm and nominal alpha, with the in-sample CAL events."""
    rows = []
    for arm, alpha in product(ARMS, ALPHAS):
        cutoff, rank = cuts[arm][alpha]
        events, count = quiet_risk(cal[arm], cutoff)
        rows.append(dict(**labels(arm), nominal_alpha=alpha, n_cal=count, rank_k=rank, attainable=rank <= count,
                         cutoff=cutoff, cal_events=events))
    return rows


def hold_rows(cuts, hold):
    """Untouched HOLD events, denominator, risk and Wilson interval per arm and alpha at the frozen cutoffs."""
    rows = []
    for arm, (i, alpha) in product(ARMS, enumerate(ALPHAS)):
        days = hold[arm][i]
        events, count = int((days > 0).sum()), len(days)
        lower, upper = wilson(events, count)
        rows.append(dict(**labels(arm), nominal_alpha=alpha, cutoff=cuts[arm][alpha][0], n_hold=count, events=events,
                         risk=events / count, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def reading(days):
    """First-hit counts, prealarm rate, useful recall, capped loss and delay given a useful hit."""
    category, loss = endpoint(days)
    useful = category == "USEFUL"
    return dict(n_paths=days.size, **day_counts(category), prealarm_rate=float((category == "PRE_ONSET").mean()),
                useful_recall=float(useful.mean()), capped_loss=float(loss.mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan)


def contrast_pairs():
    """(contrast, arm, reference arm) for dictionary size, onset access and covariance, other factors held fixed."""
    return [(name, arm._replace(**{field: value}), arm) for name, (field, reference, value) in CONTRASTS.items()
            for arm in ARMS if getattr(arm, field) == reference]


def alt_tables(cuts, alt, hold):
    """Signed and pooled ALT readings, base-level estimates and limited paired contrasts beside each HOLD risk."""
    risk = {(row["arm"], row["nominal_alpha"]): row["risk"] for row in hold}
    outcomes, estimates, paired = [], [], []
    for case, (i, alpha) in product(CASES, enumerate(ALPHAS)):
        key = dict(case=case, nominal_alpha=alpha)
        base = {arm: base_outcomes(alt[case, arm][i]) for arm in ARMS}
        for arm in ARMS:
            days = alt[case, arm][i]
            common = dict(key, **labels(arm), cutoff=cuts[arm][alpha][0], hold_risk=risk[arm.name, alpha],
                          n_base=days.shape[-1])
            outcomes += [dict(common, sign=sign, **reading(part))
                         for sign, part in (*zip(SIGNS, days), ("BOTH", days))]
            estimates += [dict(common, outcome=outcome, **mean_interval(values), interval=INTERVAL)
                          for outcome, values in base[arm].items()]
        paired += [dict(key, contrast=name, arm=arm.name, reference=other.name, outcome=outcome, n_base=len(values),
                        **mean_interval(values - base[other][outcome]), interval=INTERVAL,
                        arm_hold_risk=risk[arm.name, alpha], reference_hold_risk=risk[other.name, alpha],
                        comparison=COMPARISON, use=USE)
                   for name, arm, other in contrast_pairs() for outcome, values in base[arm].items()]
    return dict(OUTCOMES=outcomes, ESTIMATES=estimates, PAIRED=paired)


def maxima(arm, path):
    """Path maxima over the scored days, the same for every arm."""
    return row_maxima(path)


def run_pilot(save, check):
    """FIT, CAL cutoffs, HOLD risk and ALT outcomes in this order, each saved before the next role is drawn."""
    scorer = make_scorer(fit_whitening(noise("FIT", (0,), FIT_ROWS)[0]))
    save("GEOMETRY", geometry_rows(scorer))
    cal = null_cohort("CAL", scorer, maxima, check)
    cuts = {arm: {alpha: strict_cutoff(cal[arm], alpha) for alpha in ALPHAS} for arm in ARMS}
    save("CUTOFFS", cutoff_rows(cuts, cal))

    def hits(arm, path):
        return np.stack([first_hit(path, cutoff) for cutoff, _ in cuts[arm].values()])

    hold = hold_rows(cuts, null_cohort("HOLD", scorer, hits, check))
    save("HOLD", hold)
    alt, selections = alt_cohort("ALT", scorer, hits, check)
    save("SELECTIONS", selections)
    for name, rows in alt_tables(cuts, alt, hold).items():
        save(name, rows)


def profile():
    """Measured seconds of the DEV null and ALT workloads; the stand-in DEV fit and every score are discarded."""
    scorer = make_scorer(fit_whitening(noise("DEV_NULL", range(SIZES["DEV_NULL"])).reshape(-1, K20)[:FIT_ROWS]))
    rows = []
    for role, cohort in (("DEV_NULL", null_cohort), ("DEV_ALT", alt_cohort)):
        start = time.perf_counter()
        cohort(role, scorer, maxima)
        rows.append(workload_row("MEASURED", role, role, time.perf_counter() - start))
    return rows


def workload_row(kind, role, timed_on, seconds):
    """One measured or projected workload with its bases, scored paths and arms."""
    return dict(kind=kind, role=role, timed_on=timed_on, n_base=SIZES[role],
                scored_paths=SIZES[role] * PATHS_PER_BASE[timed_on], arms=len(ARMS), seconds=seconds)


def projection(timings):
    """Projected CAL, HOLD and ALT seconds at the measured DEV seconds per base of the matching workload."""
    rate = {row["role"]: row["seconds"] / row["n_base"] for row in timings}
    return [workload_row("PROJECTED", role, timed_on, rate[timed_on] * SIZES[role])
            for role, timed_on in TIMED_ON.items()]


def design():
    """JSON-ready fixed design of the pilot."""
    return dict(
        domain=DOMAIN, status="EXPLORATORY_SYNTHETIC_PILOT", root=ROOT, roles=dict(ROLES), streams=dict(STREAMS),
        sizes=dict(SIZES), fit_rows=FIT_ROWS, batch_paths=BATCH_PATHS, numpy=np.__version__,
        key="SEEDSEQUENCE(ROOT, SPAWN_KEY=(ROLE, BASE, STREAM)); SIMULATION AND EACH TARGET CASE HAVE OWN STREAMS",
        data=dict(source="SYNTHETIC_IID_GAUSSIAN", width=K20, null_centre="ZERO", null_covariance="IDENTITY",
                  raw_daily_j=J, shifted_days=(ONSET, LENGTH)),
        clock=dict(length=LENGTH, score_start=SCAN_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=CAP,
                   hit="FIRST_STRICT_GT", count_early=f"PREALARMS ON DAYS {SCAN_START}..{ONSET - 1}"),
        arms=[dict(labels(arm), access=kernel.ARM_ACCESS[arm.start_rule]) for arm in ARMS],
        online=dict(ticks=START_TICKS, weights="EQUAL", unstarted_capital=kernel.CONTRACT["weights"],
                    grid_note=f"TICK {ONSET} IS ALSO THE TRUE ONSET, WHICH FAVOURS THIS GRID OVER AN OFF-GRID ONSET"),
        fit=dict(estimator="MEAN AND LEDOIT-WOLF COVARIANCE", root="SYMMETRIC INVERSE ROOT, NO PCA ROTATION",
                 scope="ONE FIT DRAW; CAL, HOLD AND ALT ARE CONDITIONAL ON IT", geometry=dict(GEOMETRY),
                 profile="TIMING USES A DISCARDED STAND-IN FIT ON DEV_NULL ROWS, NEVER THE FIT ROLE"),
        alternative=dict(
            cases={IN_16: "ENTRIES 1..16, ONE DRAW PER BASE SHARED BY BOTH PRIORS", HELD_OUT: "ENTRIES 65..256"},
            signs="BOTH SIGNS SHARE BACKGROUND AND ENTRY; MINUS IS THE ANTIPODE AND NEED NOT BE A DICTIONARY ENTRY",
            membership="MAX_COSINE_D16 AND MAX_COSINE_D64 IN SELECTIONS; ONE MEANS A MEMBER; SUPPORT AXES FROM ZERO",
            pairing="BOTH CASES AND ALL ARMS SHARE THE BACKGROUND OF EACH BASE, SO CASES ARE DEPENDENT"),
        calibration=dict(alphas=ALPHAS, rule="STRICT RANK CUTOFF OF CAL PATH MAXIMA", refit=False, use=USE),
        contrasts=dict(pairs=[(name, arm.name, other.name) for name, arm, other in contrast_pairs()],
                       comparison=COMPARISON, interval=INTERVAL),
        excluded=dict(historical_max=kernel.CONTRACT["historical_max"], k97="NOT RUN", tuning="NONE ON OUTCOMES"))


def write_json(path, record):
    """Write one JSON record with sorted keys."""
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


def main(argv=None):
    """Command-line entry point: 0 completed, 3 refused by the gate before FIT and CAL, 4 stopped at the ceiling."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="C07 K20 finite-prior synthetic pilot.")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True,
                        help="profile: DEV timings and projection only; pilot: gate, then FIT, CAL, HOLD and ALT")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--wall-ceiling-seconds", type=float, required=True,
                        help="largest allowed elapsed plus projected seconds, also checked before every batch")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f"{args.output} exists; choose a new output")
    if not (math.isfinite(args.wall_ceiling_seconds) and args.wall_ceiling_seconds > 0):
        parser.error("--wall-ceiling-seconds must be finite and positive")
    args.output.mkdir(parents=True)
    clock = WallClock(start, args.wall_ceiling_seconds)

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    write_json(args.output / "DESIGN.json", dict(design(), stage=args.stage, wall_ceiling_seconds=clock.limit))
    timings = profile()
    projected = projection(timings)
    save("PROFILE", timings + projected)
    gate = clock.gate(sum(row["seconds"] for row in projected))
    save("GATE", [gate])
    status, code = "PROFILE_COMPLETE", 0
    if args.stage == "pilot" and not gate["passed"]:
        status, code = "PILOT_REFUSED_BY_WALL_CEILING", 3
    elif args.stage == "pilot":
        try:
            run_pilot(save, clock.check)
            status, code = "PILOT_COMPLETE", 0
        except WallCeilingError as stop:
            status, code = f"PILOT_STOPPED_BY_WALL_CEILING_BEFORE_A_{stop}_BATCH", 4
    write_json(args.output / "STATUS.json", dict(status=status, gate=gate, seconds=clock.elapsed()))
    print(f"{status}: {args.output}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
