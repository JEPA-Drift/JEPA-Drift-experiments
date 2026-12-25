"""IA-day P4 panel: STATIC_G0 and DYNAMIC_G0 under Gaussian, iid t7 and coordinate GARCH-t7 latent noise.

Match: worlds share the factor frame, the covariance Sigma and the nominal levels, never an exact path KL.
Latents: drawn per base first; nuisance and target are applied afterwards and never reach the volatility.
Coupling: the t7 worlds share innovations; GARCH adds volatility dynamics and also fattens the marginal tails.
J: the exact Gaussian KL in the GAUSSIAN world, a Gaussian reference that only sets the shift in the t7 worlds.
Order: the design record and then every CAL cutoff are written before any HOLD or ALT path is drawn.
Access: arms read canonical rows and the frozen FIT of their world; all generator truth stays offline.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import mean_interval
from experiments.audit_shape_transport import GARCH_ALPHA, GARCH_BETA
from experiments.ia_day_design import (
    ALT_ROLES, EQUAL_J, K97, RAW_FIXED, CanonicalFit, Observed, Source, describe, generator, make_source, read_only)
from experiments.ia_day_design import realize as realize_gaussian
from experiments.ia_day_nuisance import NORMALIZER, RETAINED, effects, joined, retained, score
from experiments.ia_day_precondition import fit_operators, target_rows
from experiments.ia_day_precondition_run import (
    DIAGNOSTIC_BASES, NULL_CELLS, SCENARIOS, TRUTH_ACCESS, calibrate, calibration_rows, declared_cells, hold_rows,
    labels, map_rows, outcome_rows, spread)
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    ANCHORS, BATCH_PATHS, LENGTH, LR_FAMILIES, WINDOWS, cost_rows, path_maxima)
from experiments.pca_info_direction_transfer import FIT_DAYS, deliver, first_hits
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR, SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import NU, Garch, gaussian_latent

SEED, DESIGN_EFFECT = 20261231, 1.0
GAUSSIAN, IID_T7, GARCH_T7 = BACKGROUNDS = ("GAUSSIAN", "IID_T7", "GARCH_T7")
DYNAMICS = MappingProxyType({GAUSSIAN: (0.0, 0.0), IID_T7: (0.0, 0.0), GARCH_T7: (GARCH_ALPHA, GARCH_BETA)})
CONVENTIONS = MappingProxyType({
    GAUSSIAN: "IID N(0, 1) PER LATENT COORDINATE",
    IID_T7: "IID T7 TIMES SQRT(5 / 7) PER LATENT COORDINATE",
    GARCH_T7: "INDEPENDENT GARCH(1,1) PER LATENT COORDINATE, IID_T7 INNOVATIONS, UNIT UNCONDITIONAL VARIANCE"})
MEANING = MappingProxyType({
    GAUSSIAN: "EXACT_GAUSSIAN_KL", IID_T7: "GAUSSIAN_REFERENCE_ONLY", GARCH_T7: "GAUSSIAN_REFERENCE_ONLY"})
COVARIANCE = MappingProxyType({RAW_FIXED: "SIGMA", EQUAL_J: "D_SIGMA_D"})
RENAMED = MappingProxyType({
    "declared_j": "reference_j", "exact_j": "reference_j_d_sigma_d",
    "generator_center_error_j": "center_error_reference_j"})
CONTRASTS = MappingProxyType({
    "TAILS": (IID_T7, GAUSSIAN), "VOLATILITY_DYNAMICS_AND_MARGINAL_TAILS": (GARCH_T7, IID_T7)})


@dataclass(frozen=True)
class World(Source):
    """Source whose latent coordinates follow one named unit-variance background."""
    background: str


def latent_rows(background, days, width, rng):
    """((days, width) unit-variance latent rows, their conditional volatilities given the past latent rows)."""
    if background == GAUSSIAN:
        return gaussian_latent(days, width, rng), np.ones((days, width))
    process = Garch(rng, width, 1, *DYNAMICS[background])
    rows, volatility = zip(*(process.draw() for _ in range(days)))
    return np.stack(rows), np.stack(volatility)


def latent_paths(world, role, bases):
    """(B, LENGTH, K) read-only latent rows keyed by seed, width, role and base; no cell, shift or scale enters."""
    key = (world.seed, world.width, role, "NOISE")
    return read_only(np.stack([
        latent_rows(world.background, LENGTH, world.width, generator(*key, base))[0] for base in bases]))


def make_worlds(seed, width):
    """{background: World} on one factor population, each with its own clean FIT, units and center."""
    population, worlds = make_source(seed, width).population, {}
    for background in BACKGROUNDS:
        latent, _ = latent_rows(background, FIT_DAYS, width, generator(seed, width, "FIT", "NOISE"))
        panel = population.returns(latent)
        center, scale = panel.mean(axis=0), panel.std(axis=0)
        fit = CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale)))
        worlds[background] = World(seed, width, population, fit, background)
    return MappingProxyType(worlds)


def realize(world, cell, role, bases, latent):
    """(Observed, Truth) of one cell on given latent rows; supports, D, shifts and J are those of the P0 design.

    The P0 call supplies the truth only; its own Gaussian rows are discarded.
    """
    _, truth = realize_gaussian(world, cell, role, bases)
    rows, signed = truth.scale * world.population.returns(latent), None
    if role in ALT_ROLES:
        rows, signed = np.concatenate([rows, rows]), np.concatenate([truth.delta, -truth.delta])
    return Observed(read_only(world.fit.canonical(deliver(rows, "CLEAN", signed))), world.fit), truth


def population_kurtosis(background):
    """Kurtosis of one latent coordinate, infinite unless the fourth-moment recursion contracts."""
    alpha, beta = DYNAMICS[background]
    innovation = 3.0 if background == GAUSSIAN else 3.0 * (NU - 2) / (NU - 4)
    gap = 1.0 - innovation * alpha ** 2 - 2.0 * alpha * beta - beta ** 2
    return innovation * (1.0 - (alpha + beta) ** 2) / gap if gap > 0.0 else math.inf


def moment_row(world):
    """Population and FIT-sample moments of the latent coordinates, and the FIT error of the common covariance."""
    key = (world.seed, world.width, "FIT", "NOISE")
    latent, volatility = latent_rows(world.background, FIT_DAYS, world.width, generator(*key))
    square = (latent - latent.mean(axis=0)) ** 2
    variance = square.mean(axis=0)
    kurtosis = np.mean(square * square, axis=0) / variance ** 2
    excess, sigma = square - variance, world.population.sigma
    lagged = np.mean(excess[1:] * excess[:-1], axis=0) / np.mean(excess * excess, axis=0)
    error = np.cov(world.fit.rows * world.fit.scale, rowvar=False) - sigma
    return dict(
        convention=CONVENTIONS[world.background], garch_alpha=DYNAMICS[world.background][0],
        garch_beta=DYNAMICS[world.background][1], population_variance=1.0,
        population_kurtosis=population_kurtosis(world.background), n_fit_days=FIT_DAYS,
        **spread("latent_variance", variance), **spread("latent_kurtosis", kurtosis),
        **spread("square_lag1_autocorrelation", lagged), **spread("conditional_volatility", volatility),
        fit_covariance_relative_error=float(np.linalg.norm(error) / np.linalg.norm(sigma)), access=TRUTH_ACCESS)


def hit_days(cuts, arm, path):
    """(alphas, paths) first strict hit days of one arm at its own cutoffs."""
    return first_hits(path, cuts[arm])


def null_cohort(world, operators, cells, role, n, reduce, ledger):
    """{(stratum, arm): reduce(arm, path), bases last}; both strata share the latent rows of every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        latent = latent_paths(world, role, bases)
        for stratum, scenario in NULL_CELLS.items():
            observed, _ = realize(world, cells[scenario], role, bases, latent)
            for arm, path in score(operators, observed, role, ledger).items():
                parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return joined(parts)


def alt_cohort(world, operators, cells, n, cuts, ledger):
    """{(target rule, arm): hit days (alphas, 2 signs, n)}; both rules and signs share latent rows and supports."""
    hits = {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        latent = latent_paths(world, "ALT", bases)
        for scenario in COVARIANCE:
            observed, _ = realize(world, cells[scenario], "ALT", bases, latent)
            for arm, path in score(operators, observed, "ALT", ledger).items():
                hits.setdefault((scenario, arm), []).append(hit_days(cuts, arm, path).reshape(-1, 2, len(bases)))
    return joined(hits)


def paired_rows(cuts, hits, risk):
    """Per-base dynamic-minus-static differences in one world, signs averaged first, beside both HOLD risks."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    for scenario, (m, record) in product(COVARIANCE, enumerate(cuts[RETAINED[0]])):
        alpha, stratum = record["nominal_alpha"], SCENARIOS[scenario]
        risks = {f"{arm.lower()}_hold_risk": null[arm, alpha, stratum] for arm in RETAINED}
        rows += [dict(
            scenario=scenario, null_stratum=stratum, contrast=NORMALIZER, nominal_alpha=alpha,
            attainable=record["attainable"], outcome=outcome, n_base=len(values), **mean_interval(values), **risks,
            comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY")
            for outcome, values in effects(hits, scenario, m)[NORMALIZER].items()]
    return rows


def transport_rows(cuts, hits):
    """Per-base world-minus-world differences of each arm and of the normalizer effect at a common nominal alpha."""
    rows = []
    for (contrast, pair), scenario in product(CONTRASTS.items(), COVARIANCE):
        for m, record in enumerate(cuts[pair[0]][RETAINED[0]]):
            own, other = (effects(hits[name], scenario, m) for name in pair)
            rows += [dict(
                contrast=contrast, background=pair[0], reference_background=pair[1], scenario=scenario, effect=effect,
                nominal_alpha=record["nominal_alpha"], attainable=record["attainable"], outcome=outcome,
                n_base=len(values), design_effect=DESIGN_EFFECT, **mean_interval(values - other[effect][outcome]),
                comparison="SAME_RAW_SHIFT_AND_NOMINAL_ALPHA_CUTOFF_FIT_AND_RISK_DIFFER", status="EXPLORATORY")
                for effect, group in own.items() for outcome, values in group.items()]
    return rows


def attenuation_rows(world, operators, cells, n):
    """Offline attenuation and J under D Sigma D per target rule, arm and anchor day on the first n ALT bases."""
    rows, bases = [], range(n)
    latent = latent_paths(world, "ALT", bases)
    for scenario in COVARIANCE:
        observed, truth = realize(world, cells[scenario], "ALT", bases, latent)
        for arm, day in product(RETAINED, ANCHORS):
            table = pd.DataFrame(target_rows(operators, arm, observed, truth, world.population.sigma, day))
            table = table.drop(columns=["arm", "day"]).rename(columns=dict(RENAMED))
            rows.append(dict(
                **labels(arm), scenario=scenario, day=day, n_base=n, n_paths=2 * n, access=TRUTH_ACCESS,
                **{column: value for name, values in table.items() for column, value in spread(name, values).items()}))
    return rows


def tagged(world, rows, **columns):
    """Rows of one world with its label; Gaussian KL columns are named references and carry their reading."""
    table = []
    for source in rows:
        row = {RENAMED.get(name, name): value for name, value in source.items()}
        if any("reference_j" in name for name in row):
            row["j_meaning"] = MEANING[world.background]
        table.append(dict(background=world.background, **row, **columns))
    return table


def run_panel(worlds, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per aggregate table; CALIBRATION covers every world before any HOLD or ALT draw."""
    operators = {name: fit_operators(world.fit) for name, world in worlds.items()}
    ledgers = {name: [] for name in worlds}

    def export(table, rows_of, **columns):
        save(table, [row for name, world in worlds.items() for row in tagged(world, rows_of(name), **columns)])

    export("SOURCES", lambda name: [moment_row(worlds[name])])
    export("MAPS", lambda name: retained(map_rows(worlds[name], operators[name])))
    cal = {name: null_cohort(world, operators[name], cells, "CAL", n_cal, lambda arm, path: path_maxima(path),
                             ledgers[name]) for name, world in worlds.items()}
    cuts = MappingProxyType({name: MappingProxyType({
        arm: calibrate({stratum: maxima[stratum, arm] for stratum in NULL_CELLS}) for arm in RETAINED})
        for name, maxima in cal.items()})
    export("CALIBRATION", lambda name: calibration_rows(cuts[name], cal[name]))
    hold = {name: null_cohort(world, operators[name], cells, "HOLD", n_hold, partial(hit_days, cuts[name]),
                              ledgers[name]) for name, world in worlds.items()}
    risk = {name: hold_rows(cuts[name], hold[name]) for name in worlds}
    export("HOLD", lambda name: risk[name], design_effect=DESIGN_EFFECT)
    hits = {name: alt_cohort(world, operators[name], cells, n_alt, cuts[name], ledgers[name])
            for name, world in worlds.items()}
    export("OUTCOMES", lambda name: [
        dict(row, j_covariance=COVARIANCE[row["scenario"]])
        for row in outcome_rows(cells, cuts[name], hits[name], risk[name])], design_effect=DESIGN_EFFECT)
    export("PAIRED", lambda name: paired_rows(cuts[name], hits[name], risk[name]), design_effect=DESIGN_EFFECT)
    save("TRANSPORT", transport_rows(cuts, hits))
    export("ATTENUATION", lambda name: attenuation_rows(
        worlds[name], operators[name], cells, min(n_alt, DIAGNOSTIC_BASES)))
    export("COST", lambda name: cost_rows(ledgers[name]))


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before CAL: the P0 record plus worlds, couplings, J readings and limits."""
    base = describe(seed, tuple(cells[scenario] for scenario in COVARIANCE))
    return dict(
        base, stage="IA_DAY_P4_TAIL_TRANSPORT", status="EXPLORATORY_PILOT", sizes=dict(sizes),
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        arms={arm: labels(arm) for arm in RETAINED},
        data=dict(
            base["data"], noise=dict(CONVENTIONS), nu=NU, garch_alpha=GARCH_ALPHA, garch_beta=GARCH_BETA,
            covariance="ONE SIGMA FOR ALL WORLDS; UNCONDITIONAL UNDER GARCH",
            tails="SET ON LATENT COORDINATES; RAW COORDINATES ARE THEIR LINEAR MIXTURES",
            order="LATENT PATHS FIRST, THEN D, THEN THE SHIFT; NEITHER ENTERS THE VOLATILITY RECURSION",
            coupling="WORLDS SHARE SUPPORTS AND TARGETS; THE T7 WORLDS ALSO SHARE INNOVATIONS, FIT INCLUDED"),
        fit=dict(base["fit"], draws="ONE CLEAN FIT PER WORLD, INDEPENDENT OF EVERY MONITORED BASE"),
        j=dict(
            meaning=dict(MEANING), covariance=dict(COVARIANCE),
            RAW_FIXED="SHIFT SET TO J UNDER SIGMA; ITS J UNDER D SIGMA D IS IN ATTENUATION",
            GAUSSIAN_EQUAL_J="A DIFFERENT SHIFT, RESCALED PER BASE TO J UNDER THE TRUE D SIGMA D",
            student="NO STUDENT OR GARCH PATH KL IS COMPUTED"),
        contrasts=dict(
            within_world=NORMALIZER, between_worlds={name: " MINUS ".join(pair) for name, pair in CONTRASTS.items()},
            reading="GARCH CHANGES SERIAL DEPENDENCE AND MARGINAL TAILS TOGETHER; NOT A PURE DEPENDENCE EFFECT"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        normalizer=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), scope="ONE COMPOSITE CUTOFF PER WORLD AND ARM",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            design_effect=DESIGN_EFFECT, unit="INDEPENDENT KEYED BASE AFTER AVERAGING BOTH SIGNS",
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FIT PER WORLD AND THE CUTOFFS"),
        diagnostics=dict(
            bases=min(sizes["n_alt"], DIAGNOSTIC_BASES), days=ANCHORS, subset="FIRST ALT BASES, BOTH SIGNS",
            access=TRUTH_ACCESS),
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("K20", "WEAK_J", "CLEAN_TARGET", "OTHER_NUISANCES", "G1_ARMS", "BOOTSTRAP", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day tail and volatility transport panel at K97.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = declared_cells()
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_panel(make_worlds(args.seed, K97), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
