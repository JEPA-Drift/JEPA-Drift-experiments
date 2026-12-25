"""IA-day R0: exact conditional moments of the LR-JS working increment under the population law, given the past.

Increment: l_t = a_t'Y_t - |a_t|^2 / 2 with Y_t = G0 ((x_t - c) / (d R_t)) and a_t from one window of the LR-JS bank.
Law: a_t and R_t read strictly earlier rows. With iid Gaussian latents Y_t is therefore Gaussian GIVEN THE PAST, with
mean mu_t = G0 ((E x_t - c) / (d R_t)), after the division, and covariance C_t = G0 Cov(x_t / (d R_t)) G0'. Its
unconditional law after RMS is not Gaussian. The past is enlarged by the true scales and shift of the base.
Gaussian cells: log E[exp(l_t) | past] = a'mu_t + a'(C_t - I)a / 2, a center term plus a covariance term; both vanish
for the known center and geometry without RMS, nuisance or shift. A working score is not an exact likelihood.
Student cell: GARCH-t7 rows have no finite exponential moment, so only the conditional mean and variance are computed,
with the privileged volatility state.
Geometries: FITTED is the frozen FIT plug-in; KNOWN is its population limit, privileged and never deployable.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import mean_interval
from experiments.ia_day_attenuation import interval_columns
from experiments.ia_day_design import ALT_ROLES, K20, CanonicalFit, describe, generator
from experiments.ia_day_nuisance import RETAINED, joined
from experiments.ia_day_precondition import DYNAMIC, Operators, fit_operators
from experiments.ia_day_precondition_run import NULL_CELLS, TRUTH_ACCESS, declared_cells
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, GAUSSIAN, latent_rows, make_worlds, realize
from experiments.pca_info_direction import SCORE_START, gaussian_increments, predictable_direction
from experiments.pca_info_direction_run import (
    ANCHORS, BATCH_PATHS, DIMENSIONS, LENGTH, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS)
from experiments.pca_info_direction_transfer import Population
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.covariance import eigh_desc

SEED, TIME_LIMIT, TOLERANCE = 2026122531, 900.0, 1e-9
SIZES = MappingProxyType(dict(n_hold=1024, n_alt=512))
FITTED, KNOWN = "FITTED_PLUG_IN", "KNOWN_GEOMETRY"
GEOMETRIES = MappingProxyType({
    FITTED: "FROZEN_FIT_CENTER_SCALE_AND_MAP", KNOWN: "PRIVILEGED_POPULATION_CENTER_SCALE_AND_MAP"})
STATIC_ARM, DYNAMIC_ARM = RETAINED
BLOCKS = MappingProxyType({
    "PRE_ONSET": (SCORE_START, ONSET - 1), "USEFUL": (ONSET, USEFUL_LAST), "LATE": (USEFUL_LAST + 1, LENGTH),
    **{f"DAY_{day}": (day, day) for day in ANCHORS}})
LAWS = MappingProxyType({
    GAUSSIAN: "GAUSSIAN_GIVEN_THE_PAST", GARCH_T7: "T7_MIXTURE_GIVEN_THE_PAST_AND_PRIVILEGED_VOLATILITY"})
TABLES = MappingProxyType({GAUSSIAN: "GAUSSIAN_MOMENTS", GARCH_T7: "STUDENT_MOMENTS"})
PAIRED_TERMS = ("conditional_mean", "conditional_variance", "null_correction")


@dataclass(frozen=True)
class Law:
    """Generator truth of raw rows x = shift + scale * (V sqrt(values) volatility e), arrays (paths, days, K).

    The innovations e have mean zero, unit variance and no correlation given the past; daily_j is (paths, days).
    """
    shift: np.ndarray
    scale: np.ndarray
    volatility: np.ndarray
    daily_j: np.ndarray
    population: Population


def declared_laws(width):
    """{(background, stratum): cell}: both Gaussian strata and the single clean GARCH-t7 cell, at strong J."""
    cells = declared_cells(width)
    strata = {stratum: cells[scenario] for stratum, scenario in NULL_CELLS.items()}
    return MappingProxyType({
        **{(GAUSSIAN, stratum): cell for stratum, cell in strata.items()}, (GARCH_T7, "CLEAN"): strata["CLEAN"]})


def known_operators(population):
    """PRIVILEGED population limit of fit_operators at G0: zero center, true raw SD, exact whitening of those units."""
    scale = np.sqrt(np.diag(population.sigma))
    values, vectors = eigh_desc(population.sigma / np.outer(scale, scale))
    fit = CanonicalFit(np.empty((0, len(scale))), np.zeros(len(scale)), scale)
    fitted = MappingProxyType({"G0": SimpleNamespace(whitener=(vectors / np.sqrt(values)).T)})
    return Operators(fit, fitted, MappingProxyType({DYNAMIC: np.ones(len(scale))}))


def make_operators(worlds):
    """{background: {geometry: Operators}}; only the FIT panel of each world is ever fitted."""
    return {name: {FITTED: fit_operators(world.fit), KNOWN: known_operators(world.population)}
            for name, world in worlds.items()}


def deliver_law(world, cell, role, bases):
    """(raw rows (paths, LENGTH, K), their Law) of one cell; ALT roles hold the plus then the minus paths."""
    key = (world.seed, world.width, role, "NOISE")
    draws = [latent_rows(world.background, LENGTH, world.width, generator(*key, base)) for base in bases]
    latent, volatility = map(np.stack, zip(*draws))
    observed, truth = realize(world, cell, role, bases, latent)
    signed, copies = truth.delta, 1
    if role in ALT_ROLES:
        signed, copies = np.concatenate([truth.delta, -truth.delta]), 2
    after = (np.arange(1, LENGTH + 1) >= ONSET)[:, None]
    law = Law(signed[:, None] * after, np.tile(truth.scale, (copies, 1, 1)), np.tile(volatility, (copies, 1, 1)),
              np.tile(truth.daily_j, (copies, 1)), world.population)
    return observed.rows * world.fit.scale + world.fit.center, law


def members(operators, raw):
    """Yield ((geometry, arm, window), rows Y, divisors, predictable directions) of every member of the LR-JS bank."""
    for geometry, item in operators.items():
        rows = item.fit.canonical(raw)
        for arm in RETAINED:
            Y, divisors = item.transform(arm, rows)
            for window in WINDOWS:
                yield (geometry, arm, window), Y, divisors, predictable_direction(Y, window, **LR_FAMILIES["LR_JS"])


def linear_moments(theta, operators, divisors, law):
    """(center part, shift part, variance) of a'Y given the past, each (paths, days), for any unit innovations."""
    load = (theta @ operators.fitted["G0"].whitener) / (divisors * operators.fit.scale)
    scores = (load * law.scale) @ law.population.vectors * np.sqrt(law.population.values) * law.volatility
    center, shift = -np.sum(load * operators.fit.center, axis=-1), np.sum(load * law.shift, axis=-1)
    return center, shift, np.sum(scores * scores, axis=-1)


def gaussian_terms(theta, Y, operators, divisors, law):
    """{term: (paths, days)} when Y_t is Gaussian given the past; the two innovation terms only check the moments.

    log_mgf follows the law in force on the day, shift included; null_correction drops the shift of that day only.
    """
    center, shift, variance = linear_moments(theta, operators, divisors, law)
    half_norm = 0.5 * np.sum(theta * theta, axis=-1)
    target = (law.shift / (divisors * operators.fit.scale)) @ operators.fitted["G0"].whitener.T
    mean, covariance = center + shift - half_norm, 0.5 * variance - half_norm
    correction = center + covariance
    innovation = gaussian_increments(Y, theta) - mean
    return dict(
        conditional_mean=mean, conditional_variance=variance, half_norm=half_norm, center_term=center,
        covariance_term=covariance, null_correction=correction, shift_term=shift, log_mgf=correction + shift,
        share_log_mgf_positive=(correction + shift > TOLERANCE).astype(float),
        working_j=0.5 * np.sum(target * target, axis=-1),
        direction_error=0.5 * np.sum((theta - target) ** 2, axis=-1), exact_j=law.daily_j,
        innovation=innovation, innovation_square_gap=innovation ** 2 - variance)


def student_terms(theta, Y, operators, divisors, law):
    """{term: (paths, days)}: the conditional mean and variance, the only terms defined for t7 innovations here."""
    center, shift, variance = linear_moments(theta, operators, divisors, law)
    return dict(
        conditional_mean=center + shift - 0.5 * np.sum(theta * theta, axis=-1), conditional_variance=variance)


TERMS = MappingProxyType({GAUSSIAN: gaussian_terms, GARCH_T7: student_terms})


def identity_gaps(terms, role):
    """{identity: largest absolute gap} for the known center and geometry, static arm and clean Gaussian rows."""
    if role in ALT_ROLES:
        gaps, first = dict(
            E1_INCREMENT_IS_J_MINUS_HALF_SQUARED_ERROR=(
                terms["conditional_mean"] - terms["exact_j"] + terms["direction_error"]),
            HALF_SQUARED_TARGET_IS_J=terms["working_j"] - terms["exact_j"]), ONSET
    else:
        gaps, first = dict(
            E0_LOG_MGF_IS_ZERO=terms["log_mgf"],
            E0_INCREMENT_IS_MINUS_HALF_NORM=terms["conditional_mean"] + terms["half_norm"],
            VARIANCE_IS_SQUARED_NORM=terms["conditional_variance"] - 2.0 * terms["half_norm"]), SCORE_START
    return {name: float(np.abs(values[:, first - 1:]).max()) for name, values in gaps.items()}


def block_means(values, role):
    """(BLOCKS, bases) means over the days of each block, both signs of a base averaged first."""
    means = np.stack([values[:, first - 1:last].mean(axis=1) for first, last in BLOCKS.values()])
    return means.reshape(len(BLOCKS), 2 if role in ALT_ROLES else 1, -1).mean(axis=1)


def batch_size(role):
    """Bases per batch; both signs of an ALT base count as paths."""
    return BATCH_PATHS // 2 if role in ALT_ROLES else BATCH_PATHS


def cohort(worlds, operators, cells, role, n):
    """({(background, stratum, role, geometry, arm, window): {term: (BLOCKS, n)}}, {(role, window, identity): gap}).

    Every geometry, arm and window reads the same rows, and both Gaussian strata share noise and shifts.
    """
    parts, gaps, size = {}, {}, batch_size(role)
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for (background, stratum), cell in cells.items():
            raw, law = deliver_law(worlds[background], cell, role, bases)
            for key, Y, divisors, theta in members(operators[background], raw):
                terms = TERMS[background](theta, Y, operators[background][key[0]], divisors, law)
                group = parts.setdefault((background, stratum, role, *key), {})
                for name, values in terms.items():
                    group.setdefault(name, []).append(block_means(values, role))
                if (background, stratum, *key[:2]) == (GAUSSIAN, "CLEAN", KNOWN, STATIC_ARM):
                    for name, gap in identity_gaps(terms, role).items():
                        gaps[role, key[2], name] = max(gap, gaps.get((role, key[2], name), 0.0))
    return {key: joined(group) for key, group in parts.items()}, gaps


def labels(key):
    """Identity columns of one cohort key with the law and the information access of its geometry."""
    background, stratum, role, geometry, arm, window = key
    return dict(
        background=background, conditional_law=LAWS[background], stratum=stratum, role=role, geometry=geometry,
        geometry_access=GEOMETRIES[geometry], privileged_geometry=geometry == KNOWN, arm=arm, window=window)


def moment_rows(table, background):
    """One row per member and day block of one background; intervals are over bases."""
    return [dict(
        **labels(key), block=block, first_day=first, last_day=last, n_base=terms["conditional_mean"].shape[1],
        moment_access=TRUTH_ACCESS, **interval_columns({name: values[i] for name, values in terms.items()}))
        for key, terms in table.items() if key[0] == background
        for i, (block, (first, last)) in enumerate(BLOCKS.items())]


def paired_rows(table):
    """Per-base differences on the same rows: fitted minus known geometry, and dynamic minus static arm."""
    rows = []
    for key, terms in table.items():
        *cell, geometry, arm, window = key
        references = {}
        if geometry == FITTED:
            references["FITTED_MINUS_KNOWN"] = (KNOWN, arm)
        if arm == DYNAMIC_ARM:
            references["DYNAMIC_MINUS_STATIC"] = (geometry, STATIC_ARM)
        for edge, other in references.items():
            reference = table[(*cell, *other, window)]
            rows += [dict(
                **labels(key), edge=edge, reference_geometry=other[0], reference_arm=other[1], block=block,
                quantity=name, n_base=terms[name].shape[1], **mean_interval(terms[name][i] - reference[name][i]),
                status="EXPLORATORY")
                for i, block in enumerate(BLOCKS) for name in PAIRED_TERMS if name in terms]
    return rows


def identity_rows(gaps):
    """One row per exact identity of the known static clean Gaussian case: largest gap over bases and days."""
    return [dict(
        background=GAUSSIAN, stratum="CLEAN", role=role, geometry=KNOWN, arm=STATIC_ARM, window=window, identity=name,
        max_abs_gap=gap, tolerance=TOLERANCE, holds=gap <= TOLERANCE) for (role, window, name), gap in gaps.items()]


def profile_row(worlds, operators, cells, sizes, limit, setup):
    """Projected seconds of the whole plan from one DEV_NULL batch of every cell plus the elapsed setup."""
    start = time.perf_counter()
    cohort(worlds, operators, cells, "DEV_NULL", BATCH_PATHS)
    seconds = time.perf_counter() - start
    planned = sum(-(-sizes[name] // batch_size(role)) for name, role in (("n_hold", "HOLD"), ("n_alt", "ALT")))
    projected = setup + seconds * planned
    return dict(probe_bases=BATCH_PATHS, setup_seconds=setup, probe_seconds=seconds, planned_batches=planned,
                projected_seconds=projected, limit_seconds=limit, within_limit=projected <= limit)


def run_study(seed, width, save, sizes, limit=TIME_LIMIT):
    """Call save(name, rows) per aggregate table after the time gate; return the status of the run."""
    start, cells = time.perf_counter(), declared_laws(width)
    worlds = {name: world for name, world in make_worlds(seed, width).items() if name in LAWS}
    operators = make_operators(worlds)
    profile = profile_row(worlds, operators, cells, sizes, limit, time.perf_counter() - start)
    save("PROFILE", [profile])
    if not profile["within_limit"]:
        return "OVER_TIME_LIMIT"
    table, gaps = {}, {}
    for role, name in (("HOLD", "n_hold"), ("ALT", "n_alt")):
        moments, found = cohort(worlds, operators, cells, role, sizes[name])
        table.update(moments)
        gaps.update(found)
    save("IDENTITIES", identity_rows(gaps))
    for background, name in TABLES.items():
        save(name, moment_rows(table, background))
    save("PAIRED", paired_rows(table))
    return "COMPLETE"


def design_record(seed, width, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells = declared_laws(width)
    base = describe(seed, tuple(dict.fromkeys(cells.values())))
    return dict(
        base, stage="IA_DAY_R0_CONDITIONAL_SCORE_MOMENTS", status="EXPLORATORY", width=width, sizes=dict(sizes),
        initial=cells[GAUSSIAN, "QUARTER_X2"].name, seconds_limit=limit, batch_paths=BATCH_PATHS,
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", numpy=np.__version__,
        laws=[dict(background=name, stratum=stratum, cell=cell.name, conditional_law=LAWS[name])
              for (name, stratum), cell in cells.items()],
        data=dict(base["data"], noise={name: CONVENTIONS[name] for name in LAWS}),
        fit=dict(base["fit"], draws="ONE CLEAN FIT PER BACKGROUND, INDEPENDENT OF EVERY MONITORED BASE"),
        geometries=dict(GEOMETRIES), arms=RETAINED,
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, reading="ONE DIRECTION PER WINDOW, NEVER THE BANK MAXIMUM"),
        normalizer=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED"),
        increment=dict(
            score="A'Y - |A|^2 / 2, A WORKING SCORE AND NOT AN EXACT LIKELIHOOD",
            past="STRICTLY EARLIER ROWS PLUS THE TRUE SCALES AND SHIFT OF THE BASE; VOLATILITY STATE UNDER GARCH",
            gaussian="Y IS N(MU_T, C_T) GIVEN THE PAST; ITS UNCONDITIONAL LAW AFTER RMS IS NOT GAUSSIAN",
            mean="MU_T IS THE MAPPED MEAN AFTER DIVISION BY THE PAST DIVISORS R_T, NOT THE RAW MEAN",
            log_mgf="A'MU_T + A'(C_T - I)A / 2 = CENTER TERM + COVARIANCE TERM + SHIFT TERM; GAUSSIAN CELLS ONLY",
            null_correction="CENTER TERM + COVARIANCE TERM; ON ALT DAYS THE PAST STILL CONTAINS THE SHIFT",
            identity="KNOWN STATIC CLEAN GAUSSIAN CASE: E1 = J - |A - THETA|^2 / 2 WITH |THETA|^2 = 2 J",
            working_j="HALF THE SQUARED MAPPED SHIFT; EQUAL TO EXACT_J ONLY IF C_T = I",
            student="CONDITIONAL MEAN AND VARIANCE ONLY; NO FINITE EXPONENTIAL MOMENT"),
        clock=dict(base["clock"], blocks=dict(BLOCKS), onset_reset=False),
        calibration="NONE; NO CUTOFF, CHOICE OR FIT USES HOLD OR ALT",
        roles=dict(
            probe="DEV_NULL", null="HOLD", alternative="ALT", pairing="GEOMETRIES, ARMS AND WINDOWS SHARE BASES"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING DAYS OF A BLOCK AND BOTH SIGNS", interval="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME AND ONE FIT PER BACKGROUND; NO MULTIPLICITY CORRECTION",
            log_mgf="A MEAN OF CONDITIONAL LOG MGFS, NOT THE LOG MGF OF A SUMMED OR MAXIMIZED SCORE"),
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("CALIBRATION", "DETECTION", "WEAK_J", "EQUAL_J", "G1_ARMS", "OTHER_NUISANCES", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day conditional moments of the LR-JS working increment.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, choices=DIMENSIONS, default=K20)
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 2:
        parser.error("need a new output directory, seed >= 0, a positive limit and at least two bases per role")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, args.width, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, args.width, save, sizes, args.max_seconds)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())
