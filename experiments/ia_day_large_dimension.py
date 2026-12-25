"""IA-day F0: the two Q0 finalists and the raw LR-JS reference at K239 beside a fresh K97 anchor.

Spectrum: one eigenvalue rule serves both widths, so the K97 eigenvalues are the first 97 of K239. Frames, raw
coordinates and asset universes are drawn per width and are not nested.
Information: every target has the same full Gaussian J under the clean population covariance at both widths.
Order: a timed DEV_NULL batch per width, then NORM scales, CAL cutoffs, HOLD risk and ALT. A table is saved for all
widths before the next role is drawn.
Limits: sizes have fixed ceilings, the profile admits or drops the anchor, and elapsed time and peak RSS are checked
after every FIT and every batch. Batches are bounded, so an overrun ends within one of these steps.
Access: arms read canonical rows and the frozen FIT of their width; supports, shifts, scales and J stay offline.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import resource
import sys
import time
from dataclasses import dataclass, field, replace
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import K97, NORM_ROLE, STRONG_J, Source, describe, make_source, root_seed
from experiments.ia_day_joint import (
    BALANCED, DESIGNATED, JOINTS, MIN_NORM, TARGETS, alt_cohort, calibration_rows, frame_rows, hold_rows, market_delta,
    member_paths, norm_scales, null_cohort, strata_cells)
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, TRUTH_ACCESS, calibrate, spread
from experiments.pca_info_direction_run import BATCH_PATHS, base_outcomes, cost_rows, day_counts, path_maxima
from experiments.pca_info_direction_transfer import FIT_DAYS, SUPPORT, first_hits, retained_kl, unit_targets
from jepadrift.pipelines import save_fair_csv

SEED, NAMESPACE, K239 = 2026123101, 0x4630, 239
DIMENSIONS = (K97, K239)
SIZES = MappingProxyType(dict(n_norm=128, n_cal=256, n_hold=512, n_alt=128))
CEILINGS = MappingProxyType(dict(n_norm=128, n_cal=512, n_hold=1024, n_alt=256))
TIME_LIMIT, RSS_LIMIT_MB, PROBE_ROLE = 1200.0, 2048.0, "DEV_NULL"
REFERENCE, RMS_ARM, SPLIT = "FULL_RAW", "FULL_RMS", JOINTS[DESIGNATED]
ARMS = MappingProxyType({
    REFERENCE: dict(role="FROZEN_REFERENCE", q0_arm="RAW_LR_JS"),
    BALANCED: dict(role="Q0_FINALIST", q0_arm=BALANCED),
    RMS_ARM: dict(role="Q0_FINALIST", q0_arm="PHYSICAL_RMS_LR_JS")})
PAIR_KEY = ("target", "stratum", "arm", "reference", "nominal_alpha", "outcome")
DONE = ("COMPLETE", "COMPLETE_WITHOUT_ANCHOR", "PROFILE_ONLY")


class ResourceLimit(RuntimeError):
    """The run passed its time or memory limit."""


def peak_rss_mb():
    """Peak resident memory of this process in MiB, from the KiB value that Linux reports; it never decreases."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


@dataclass(frozen=True)
class Guard:
    """Time and peak RSS limits of one run, measured from construction."""
    seconds: float = TIME_LIMIT
    rss_mb: float = RSS_LIMIT_MB
    start: float = field(default_factory=time.perf_counter)

    def elapsed(self):
        """Seconds since construction."""
        return time.perf_counter() - self.start

    def check(self):
        """Raise ResourceLimit once either limit is passed."""
        seconds, rss = self.elapsed(), peak_rss_mb()
        if seconds > self.seconds or rss > self.rss_mb:
            raise ResourceLimit(f"{seconds:.0f} s of {self.seconds:g} s, {rss:.0f} MiB of {self.rss_mb:g} MiB")


@dataclass(frozen=True)
class Case:
    """One width: its source, null-stratum cells, frozen FIT maps and NORM member scales."""
    source: Source
    cells: MappingProxyType
    operators: Operators
    scales: MappingProxyType


def cohort_seed(seed):
    """128-bit seed of this extension, apart from the streams of every earlier stage."""
    words = np.random.SeedSequence([seed, NAMESPACE]).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def width_cells(width):
    """{null stratum: raw-fixed cell} of any width; only the width and the name of the K97 cells change."""
    return MappingProxyType({stratum: replace(cell, width=width, name=cell.name.replace("K97", f"K{width}", 1))
                             for stratum, cell in strata_cells(K97).items()})


def make_case(seed, width):
    """Case of one width with unit member scales, to be replaced by its NORM scales."""
    source = make_source(cohort_seed(seed), width)
    return Case(source, width_cells(width), fit_operators(source.fit), MappingProxyType(dict.fromkeys(SPLIT, 1.0)))


def score(case, role, ledger, observed):
    """{arm: (paths, LENGTH) path} of the three arms on the same rows and FIT."""
    members = member_paths(case.operators, observed, role, ledger, (REFERENCE, RMS_ARM, *SPLIT))
    balanced = np.maximum.reduce([members[name] / scale for name, scale in case.scales.items()])
    return {REFERENCE: members[REFERENCE], BALANCED: balanced, RMS_ARM: members[RMS_ARM]}


def epoch_maxima(paths):
    """{(name,): (paths,) epoch maxima} over the scored days."""
    return {(name,): path_maxima(path) for name, path in paths.items()}


def hit_days(cuts, paths):
    """{(arm, DAY): (alphas, paths) first strict hit days} at frozen cutoffs."""
    return {(arm, "DAY"): first_hits(path, cuts[arm]) for arm, path in paths.items()}


def guarded(guard, scorer, reduce):
    """Batch reducer reduce(scorer(observed)) that checks the resource limits after every batch."""
    def batch(observed):
        values = reduce(scorer(observed))
        guard.check()
        return values
    return batch


def planned_paths(sizes):
    """Scored paths of one width, with NORM counted as if every arm were scored on it."""
    nulls = sizes["n_norm"] + sizes["n_cal"] + sizes["n_hold"]
    return len(NULL_CELLS) * (nulls + 2 * len(TARGETS) * sizes["n_alt"])


def profile_row(case, sizes, guard):
    """Wall time per path, source included, and peak RSS of one DEV_NULL batch per stratum at one width."""
    before, start = peak_rss_mb(), time.perf_counter()
    reducer = guarded(guard, partial(score, case, PROBE_ROLE, []), epoch_maxima)
    null_cohort(case.source, case.cells, PROBE_ROLE, BATCH_PATHS, reducer)
    probed, planned = len(case.cells) * BATCH_PATHS, planned_paths(sizes)
    rate = (time.perf_counter() - start) / probed
    return dict(
        K=case.source.width, role=PROBE_ROLE, probe_paths=probed, seconds_per_path=rate, planned_paths=planned,
        projected_seconds=planned * rate, rss_before_probe_mb=before, peak_rss_mb=peak_rss_mb(),
        seconds_limit=guard.seconds, rss_limit_mb=guard.rss_mb)


def admit(profile, remaining):
    """Widths that fit in the remaining seconds: all of them, else the last one without its anchor, else none."""
    if sum(row["projected_seconds"] for row in profile) <= remaining:
        return tuple(row["K"] for row in profile)
    return (profile[-1]["K"],) if profile[-1]["projected_seconds"] <= remaining else ()


def labels(width, arm):
    """Identity columns of one arm at one width."""
    return dict(K=width, arm=arm, **ARMS[arm])


def tagged(width, rows):
    """Rows of a C1 table with the width and the F0 role of their arm."""
    return [dict(dict(K=width, **row), **ARMS[row["arm"]]) for row in rows]


def dimension_rows(cases):
    """One offline row per width: the nested spectrum and every population, support and FIT quantity that changes."""
    widest, rows = cases[max(cases)].source.population.values, []
    for width, case in cases.items():
        values, residual = case.source.population.values, width - 1
        rows.append(dict(
            K=width, market_eigenvalue=float(values[0]), residual_eigenvalue_max=float(values[1]),
            residual_eigenvalue_min=float(values[-1]), spectrum_prefix_gap=float(np.abs(values - widest[:width]).max()),
            total_variance=float(values.sum()), mean_coordinate_variance=float(values.mean()),
            market_variance_per_coordinate=float(values[0] / width),
            market_share_of_variance=float(values[0] / values.sum()), target_axes=SUPPORT, residual_axes=residual,
            target_axis_fraction=SUPPORT / residual, nuisance_coordinates=width // 4,
            nuisance_coordinate_fraction=width // 4 / width, fit_days=FIT_DAYS, fit_days_per_axis=FIT_DAYS / width,
            lw_shrinkage=float(case.operators.fitted["G0"].shrinkage), access=TRUTH_ACCESS))
    return rows


def target_rows(case, n):
    """One offline row per target: clean full J and raw size of the n ALT shifts, which are equal for both signs."""
    source, cell, rows = case.source, case.cells["CLEAN"], []
    key = root_seed(source.seed, source.width, "ALT", "TARGET")
    residual = math.sqrt(cell.j) * unit_targets(key, source.population, "RESIDUAL", range(n))
    for target, delta in zip(TARGETS, (market_delta(source, cell, range(n)), residual)):
        norm = np.linalg.norm(delta, axis=1)
        rows.append(dict(
            K=source.width, target=target, declared_j=cell.j, n_base=n,
            **spread("clean_full_j", retained_kl(np.eye(source.width), source.population.sigma, delta.T)),
            **spread("raw_shift_norm", norm), **spread("raw_shift_rms", norm / math.sqrt(source.width)),
            **spread("mean_loaded_eigenvalue", norm ** 2 / (2.0 * cell.j)), access=TRUTH_ACCESS))
    return rows


def outcome_rows(width, cuts, hits, information, risk):
    """One row per target, stratum, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (target, stratum), arm in product(information, ARMS):
        for record, days in zip(cuts[arm], hits[target, stratum, arm, "DAY"]):
            held, (category, loss) = null[arm, record["nominal_alpha"], stratum], endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(width, arm), target=target, stratum=stratum, **{name: record[name] for name in CUT},
                clean_full_j=STRONG_J, **spread("j_under_d_sigma_d", information[target, stratum]),
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                max_stratum_hold_risk=held["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(width, cuts, hits, information, risk):
    """Per-base finalist-minus-reference differences at a common nominal alpha, signs averaged first."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    for (target, stratum), arm in product(information, (arm for arm in ARMS if arm != REFERENCE)):
        for m, record in enumerate(cuts[arm]):
            alpha = record["nominal_alpha"]
            values, reference = (base_outcomes(hits[target, stratum, name, "DAY"][m]) for name in (arm, REFERENCE))
            rows += [dict(
                K=width, target=target, stratum=stratum, arm=arm, reference=REFERENCE, nominal_alpha=alpha,
                attainable=record["attainable"], outcome=outcome, n_base=len(values[outcome]),
                **mean_interval(values[outcome] - reference[outcome]), arm_hold_risk=null[arm, alpha, stratum],
                reference_hold_risk=null[REFERENCE, alpha, stratum],
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY") for outcome in values]
    return rows


def contrast_rows(paired, anchor, wide):
    """Change of each finalist-minus-reference gain from anchor to wide; the two cohorts are independent."""
    gains = {(row["K"], *(row[name] for name in PAIR_KEY)): row for row in paired}
    rows = []
    for (width, *key), row in gains.items():
        if width != wide:
            continue
        other = gains[(anchor, *key)]
        change = row["estimate"] - other["estimate"]
        half = math.hypot(row["upper"] - row["estimate"], other["upper"] - other["estimate"])
        rows.append(dict(
            zip(PAIR_KEY, key), K=wide, anchor_K=anchor, attainable=row["attainable"] and other["attainable"],
            estimate=change, lower=change - half, upper=change + half,
            interval="INDEPENDENT_COHORTS_GIVEN_ONE_FRAME_AND_FIT_PER_K", status="EXPLORATORY"))
    return rows


def evaluate(cases, save, sizes, guard):
    """Save each table once it is complete for every width; scales, cutoffs and risks are never shared by widths."""
    ledger, scaled, norm = [], {}, []
    for width, case in cases.items():
        scorer = partial(member_paths, case.operators, role=NORM_ROLE, ledger=ledger, members=SPLIT)
        reducer = guarded(guard, scorer, epoch_maxima)
        scales, rows = norm_scales(null_cohort(case.source, case.cells, NORM_ROLE, sizes["n_norm"], reducer))
        scaled[width] = replace(case, scales=scales)
        norm += [dict(K=width, **row) for row in rows]
    save("NORM", norm)
    cuts, calibration = {}, []
    for width, case in scaled.items():
        reducer = guarded(guard, partial(score, case, "CAL", ledger), epoch_maxima)
        cal = null_cohort(case.source, case.cells, "CAL", sizes["n_cal"], reducer)
        cuts[width] = MappingProxyType({
            arm: calibrate({stratum: cal[stratum, arm] for stratum in NULL_CELLS}) for arm in ARMS})
        calibration += tagged(width, calibration_rows(cuts[width], cal))
    save("CALIBRATION", calibration)
    risk = {}
    for width, case in scaled.items():
        reducer = guarded(guard, partial(score, case, "HOLD", ledger), partial(hit_days, cuts[width]))
        hold = null_cohort(case.source, case.cells, "HOLD", sizes["n_hold"], reducer)
        risk[width] = tagged(width, hold_rows(cuts[width], hold))
    save("HOLD", [row for rows in risk.values() for row in rows])
    outcomes, paired = [], []
    for width, case in scaled.items():
        reducer = guarded(guard, partial(score, case, "ALT", ledger), partial(hit_days, cuts[width]))
        hits, information = alt_cohort(case.source, case.cells, sizes["n_alt"], reducer)
        outcomes += outcome_rows(width, cuts[width], hits, information, risk[width])
        paired += paired_rows(width, cuts[width], hits, information, risk[width])
    save("OUTCOMES", outcomes)
    save("PAIRED", paired)
    if len(scaled) > 1:
        save("DIMENSION_CONTRAST", contrast_rows(paired, *scaled))
    save("TARGETS", [row for case in scaled.values() for row in target_rows(case, sizes["n_alt"])])
    save("FRAME", [dict(K=width, **row) for width, case in scaled.items()
                   for row in frame_rows(case.source, case.operators, case.cells["CLEAN"], sizes["n_alt"])])
    usage = dict(run_seconds=guard.elapsed(), run_peak_rss_mb=peak_rss_mb())
    save("COST", [dict(row, **usage) for row in cost_rows(ledger)])


def run_extension(seed, dimensions, save, sizes, guard, profile_only=False):
    """Profile every width, evaluate the admitted ones and return the status; the last width is the extension."""
    try:
        cases, profile = {}, []
        for width in dimensions:
            cases[width] = make_case(seed, width)
            guard.check()
            profile.append(profile_row(cases[width], sizes, guard))
        admitted = admit(profile, guard.seconds - guard.elapsed())
        save("PROFILE", [dict(row, admitted=row["K"] in admitted) for row in profile])
        save("DIMENSIONS", dimension_rows(cases))
        if profile_only or not admitted:
            return "PROFILE_ONLY" if profile_only else "OVER_TIME_LIMIT"
        evaluate({width: cases[width] for width in admitted}, save, sizes, guard)
    except ResourceLimit as stop:
        save("STOP", [dict(reason=str(stop), seconds=guard.elapsed(), peak_rss_mb=peak_rss_mb())])
        return "STOPPED_AT_RESOURCE_LIMIT"
    return "COMPLETE" if len(admitted) == len(dimensions) else "COMPLETE_WITHOUT_ANCHOR"


def design_record(seed, dimensions, sizes, guard):
    """JSON-ready plan of one run, written before any path is drawn."""
    root, cells = cohort_seed(seed), [cell for width in dimensions for cell in width_cells(width).values()]
    base = describe(seed, cells)
    return dict(
        base, stage="IA_DAY_F0_K239_EXTENSION", status="EXPLORATORY", initial=cells[-1].name, dimensions=dimensions,
        cohort_namespace=NAMESPACE, sizes=dict(sizes), size_ceilings=dict(CEILINGS), batch_paths=BATCH_PATHS,
        numpy=np.__version__,
        key="COHORT SEED = SEEDSEQUENCE([SEED, COHORT_NAMESPACE]); IT REPLACES SEED IN THE P0 KEY, WHICH HOLDS K",
        role_roots={f"K{width}": {role: str(root_seed(root, width, role, "NOISE"))
                                  for role in ("FIT", PROBE_ROLE, NORM_ROLE, "CAL", "HOLD", "ALT")}
                    for width in dimensions},
        limits=dict(
            seconds=guard.seconds, peak_rss_mb=guard.rss_mb, check="AFTER EACH FIT AND EACH SCORED BATCH",
            admission="PROJECTED SECONDS FROM ONE DEV_NULL BATCH PER STRATUM; THE ANCHOR IS DROPPED FIRST"),
        matrix=dict(background="GAUSSIAN", targets=TARGETS, strata=tuple(NULL_CELLS)),
        arms={arm: dict(spec) for arm, spec in ARMS.items()},
        selection="NONE HERE; THE ARMS WERE FROZEN BY THE Q0 SELECTION AT K97",
        information=dict(
            clean_full_j=STRONG_J, rule="0.5 D' SIGMA^-1 D = J FOR EVERY TARGET, BASE AND K UNDER THE CLEAN SIGMA",
            quarter_x2="THE RAW SHIFT IS UNCHANGED; ITS J UNDER D SIGMA D IS REPORTED AND NOT HELD EQUAL"),
        dimension=dict(
            nested="EIGENVALUES ONLY: ONE RULE, SO THE SPECTRUM OF THE SMALLER K IS A PREFIX OF THE LARGER ONE",
            not_nested="EIGENVECTORS, RAW COORDINATES, ASSET UNIVERSE, FIT PANEL, BASES AND TARGET AXES",
            factor="MARKET EIGENVALUE FIXED AT EVERY K, SO ITS VARIANCE PER COORDINATE FALLS AS 1 / K",
            added_axes="THE EXTRA RESIDUAL EIGENVALUES LIE NEAR THE FLOOR, SO MEAN COORDINATE VARIANCE FALLS",
            sparse_support=f"{SUPPORT} RANDOM POPULATION RESIDUAL EIGENVECTORS AT EVERY K, NOT RAW COORDINATES; "
                           "THE COUNT IS FIXED AND THE FRACTION OF AXES FALLS",
            nuisance="K // 4 RANDOM RAW COORDINATES SCALED BY 2; THE COUNT GROWS AND THE FRACTION IS NEARLY FIXED",
            fit=f"{FIT_DAYS} DAYS AT EVERY K, SO FIT DAYS PER AXIS FALL",
            interpolation="NONE; EACH K IS SIMULATED AND NO VALUE BETWEEN OR BEYOND THEM IS INFERRED",
            reading="K CHANGES ALL OF THESE TOGETHER, SO A CONTRAST ACROSS K HAS NO SINGLE CAUSE"),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), scope="ONE CUTOFF PER K, ARM AND ALPHA OVER BOTH STRATA",
            scales="JOINT MEMBER SCALES FROM THE INDEPENDENT NORM ROLE OF THE SAME K"),
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM", paired="NORMAL 95 OVER BASES SHARED BY THE ARMS, BOTH SIGNS AVERAGED FIRST",
            across_k="INDEPENDENT COHORTS; VARIANCES ADD", scope="GIVEN ONE FRAME, FIT, SCALES AND CUTOFFS PER K"),
        not_run=("WEAK_J", "GARCH", "OTHER_NUISANCES", "OTHER_DIMENSIONS", "SEVERAL_FITS", "NATIVE_COVARIANCE"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day K239 extension of the Q0 finalists with a K97 anchor.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile-only", action="store_true", help="profile one DEV_NULL batch per stratum and stop")
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--max-rss-mb", type=float, default=RSS_LIMIT_MB)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not (args.max_seconds > 0.0 and args.max_rss_mb > 0.0):
        parser.error("need a new output directory, seed >= 0 and positive limits")
    if any(not 1 <= sizes[name] <= ceiling for name, ceiling in CEILINGS.items()):
        parser.error(f"every count must lie between 1 and its ceiling in {dict(CEILINGS)}")
    if sizes["n_norm"] < MIN_NORM or sizes["n_alt"] < 2:
        parser.error(f"need at least {MIN_NORM} NORM bases and two ALT bases")
    args.output.mkdir(parents=True)
    guard = Guard(args.max_seconds, args.max_rss_mb)
    metadata = json.dumps(design_record(args.seed, DIMENSIONS, sizes, guard), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_extension(args.seed, DIMENSIONS, save, sizes, guard, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status not in DONE)


if __name__ == "__main__":
    raise SystemExit(main())
