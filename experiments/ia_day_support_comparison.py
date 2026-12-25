"""IA-day D2: ocd and the existing banks on weak shifts that are sparse in different coordinate frames.

Worlds: IDENTITY has covariance I, so its raw coordinates are independent. FACTOR is the M2 spectrum. NEAR_DEGENERATE
keeps the FACTOR eigenvectors, first eigenvalue and residual variance, but its residual eigenvalues are almost tied.
Targets: every shift has the same full Gaussian J. PHYSICAL_SPARSE and PC_SPARSE use one sparse vector per base, read
as raw coordinates or as whitened population PC coordinates; DIFFUSE is isotropic in whitened coordinates.
Axes: the FIT whitener returns PCA axes, which are an arbitrary rotation where eigenvalues are almost tied; IDENTITY
keeps raw axes only if Ledoit-Wolf shrinkage is complete. ocd is also run on the symmetric FIT whitening of the rows.
Order: profile, NORM scales, CAL cutoffs, HOLD risk, then ALT; each table of all worlds is saved before the next role.
Access: methods read canonical rows and the frozen FIT. Supports, shifts, J and the onset are generator truth.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass, replace
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    CLEAN, K20, RAW_FIXED, WEAK_J, CanonicalFit, Cell, Observed, Source, generator, read_only, root_seed)
from experiments.ia_day_ocd import COMPONENTS
from experiments.ia_day_ocd_run import (
    BETA, OCD_BANK, SCORED_DAYS, SIZES, TIME_LIMIT, bank_path, batch_paths, batches, norm_scales, ocd_components)
from experiments.ia_day_ocd_run import score as day_score
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate, spread
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    LENGTH, LOSS_CAP, MASK_WINDOW, ONSET, REFERENCES, USEFUL_LAST, World, base_outcomes, cost_rows, day_counts,
    make_world, path_maxima, timed)
from experiments.pca_info_direction_transfer import (
    FIT_DAYS, Population, deliver, first_hits, make_population, mixture_scan, retained_kl)
from experiments.pca_info_online import online_masks
from experiments.pca_scale_invariant_stress import FROZEN_ARM, spatial_js
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE = 20261229, 0x4432
WORLDS = IDENTITY, FACTOR, NEAR_DEGENERATE = "IDENTITY", "FACTOR", "NEAR_DEGENERATE"
PHYSICAL_SPARSE, PC_SPARSE, DIFFUSE = "PHYSICAL_SPARSE", "PC_SPARSE", "DIFFUSE"
CELLS = (
    (IDENTITY, PHYSICAL_SPARSE), (IDENTITY, DIFFUSE), (FACTOR, PHYSICAL_SPARSE), (FACTOR, PC_SPARSE),
    (NEAR_DEGENERATE, PC_SPARSE), (NEAR_DEGENERATE, DIFFUSE))
TARGET_CONTRASTS = (
    (IDENTITY, PHYSICAL_SPARSE, DIFFUSE), (FACTOR, PC_SPARSE, PHYSICAL_SPARSE), (NEAR_DEGENERATE, PC_SPARSE, DIFFUSE))
J, RESIDUAL_SPREAD, SPARSE_DIVISOR = WEAK_J, 0.01, 4
RAW_JS, FULL_MIX, OCD_SYMMETRIC = "RAW_LR_JS", "FULL_MIX", "OCD_BANK_SYMMETRIC_AXES"
INVARIANT, PCA_AXES, SYMMETRIC_AXES = "ROTATION_INVARIANT", "FIT_PCA_AXES", "FIT_SYMMETRIC_AXES"
ARMS = MappingProxyType({
    RAW_JS: dict(role="BRIDGE", axes=INVARIANT),
    "PHYSICAL_RMS_LR_JS": dict(role="BRIDGE", axes="RAW_DIVISORS_THEN_INVARIANT"),
    FROZEN_ARM: dict(role="FROZEN_REFERENCE", axes=INVARIANT),
    **{arm: dict(role="MIXTURE_CONTROL", axes=PCA_AXES) for arm in REFERENCES},
    FULL_MIX: dict(role="MIXTURE_CONTROL", axes=INVARIANT),
    OCD_BANK: dict(role="COMPARATOR", axes=PCA_AXES),
    OCD_SYMMETRIC: dict(role="COMPARATOR_AXES_CONTROL", axes=SYMMETRIC_AXES)})
OCD_ARMS = (OCD_BANK, OCD_SYMMETRIC)
ARM_EDGES = (*((arm, RAW_JS) for arm in ARMS if arm != RAW_JS), (OCD_SYMMETRIC, OCD_BANK))
NULLS = MappingProxyType({"CLEAN": Cell("K20_CLEAN_NULL", K20, J, RAW_FIXED, CLEAN)})
ROLES = ("FIT", "DEV_NULL", "NORM", "CAL", "HOLD", "ALT")


@dataclass(frozen=True)
class Methods:
    """Frozen maps, mixture budget and ocd NORM scales of one world; nothing here is generator truth."""
    operators: Operators
    symmetric: Operators
    budget: World
    scales: MappingProxyType


def cohort_seed(seed):
    """128-bit seed of this comparison, which separates every D2 stream from the streams of earlier stages."""
    words = np.random.SeedSequence([seed, NAMESPACE]).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def populations(seed, width):
    """{world: Population}; the frame comes from the FRAME role and the tied spectrum from declared constants only."""
    factor = make_population(root_seed(seed, width, "FRAME", "NOISE"), width)
    tied = factor.values[1:].mean() * np.linspace(1.0 + RESIDUAL_SPREAD, 1.0 - RESIDUAL_SPREAD, width - 1)
    values, V = np.append(factor.values[0], tied), factor.vectors
    near = Population(V, values, (V * values) @ V.T)
    return dict(zip(WORLDS, (Population(np.eye(width), np.ones(width), np.eye(width)), factor, near)))


def make_source(seed, population):
    """Source of one population with a clean FIT panel; worlds share the latent FIT rows."""
    width = len(population.values)
    panel = population.returns(gaussian_latent(FIT_DAYS, width, generator(seed, width, "FIT", "NOISE")))
    center, scale = panel.mean(axis=0), panel.std(axis=0)
    return Source(seed, width, population, CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale))))


def make_sources(seed, width=K20):
    """{world: Source} of the fresh cohort that belongs to seed."""
    root = cohort_seed(seed)
    return {world: make_source(root, population) for world, population in populations(root, width).items()}


def loadings(source, target, bases):
    """(B, K) unit vectors per ALT base: isotropic for DIFFUSE, else equal magnitudes on K // 4 of the axes 2..K."""
    width, rows = source.width, []
    for base in bases:
        rng, row = generator(source.seed, width, "ALT", "TARGET", base), np.zeros(width)
        active = width // SPARSE_DIVISOR
        row[1 + rng.choice(width - 1, active, replace=False)] = rng.choice((-1.0, 1.0), active) / math.sqrt(active)
        normal = rng.standard_normal(width)
        rows.append(normal / np.linalg.norm(normal) if target == DIFFUSE else row)
    return np.stack(rows)


def shifts(source, target, bases):
    """(B, K) raw shifts of full Gaussian J; sparse targets share their loadings and differ by the frame read."""
    loading, population = loadings(source, target, bases), source.population
    direction = loading if target == PHYSICAL_SPARSE else population.returns(loading)
    attained = retained_kl(np.eye(source.width), population.sigma, direction.T)
    return np.sqrt(J / attained)[:, None] * direction


def alternative(source, shift, bases):
    """Observed plus paths then minus paths on the ALT noise, which every target and world shares per base."""
    key = source.seed, source.width, "ALT", "NOISE"
    latent = np.stack([gaussian_latent(LENGTH, source.width, generator(*key, base)) for base in bases])
    noise = source.population.returns(latent)
    rows = deliver(np.concatenate([noise, noise]), "CLEAN", np.concatenate([shift, -shift]))
    return Observed(read_only(source.fit.canonical(rows)), source.fit)


def symmetric_axes(operators):
    """Operators whose G0 whitener is rotated from PCA axes to the symmetric inverse root; it reads FIT only."""
    fitted = operators.fitted["G0"]
    rotated = replace(fitted, whitener=read_only(fitted.vectors @ fitted.whitener))
    return replace(operators, fitted=MappingProxyType({**operators.fitted, "G0": rotated}))


def make_methods(source):
    """Methods of one world with unit ocd scales, to be replaced by its NORM scales."""
    operators, unit = fit_operators(source.fit), read_only(np.ones(len(COMPONENTS)))
    return Methods(operators, symmetric_axes(operators), make_world(source.seed, source.width),
                   MappingProxyType(dict.fromkeys(OCD_ARMS, unit)))


def with_norm_scales(source, methods, n, ledger):
    """Methods with the D1 NORM rule applied to each ocd arm on the same NORM bases."""
    maps = dict(zip(OCD_ARMS, (methods.operators, methods.symmetric)))
    scales = {arm: norm_scales(source, operators, NULLS, n, ledger)[0] for arm, operators in maps.items()}
    return replace(methods, scales=MappingProxyType(scales))


def score(methods, observed, role, ledger):
    """{arm: (paths, LENGTH) path} of every arm in ARMS on the same observed rows and FIT."""
    paths = day_score(methods.operators, methods.scales[OCD_BANK], observed, role, ledger)
    whitened = methods.operators.transform("STATIC_G0", observed.rows)[0]
    clock, budget = partial(timed, ledger, observed.rows.shape[2], role, n_paths=len(whitened)), methods.budget
    with clock(FROZEN_ARM):
        paths[FROZEN_ARM] = spatial_js(whitened)
    for arm, order in zip(REFERENCES, ("INFO", "PREFIX")):
        with clock(arm):
            mask = online_masks(whitened, MASK_WINDOW, budget.cost, order)
            paths[arm] = mixture_scan(budget, whitened, mask)
    with clock(FULL_MIX):
        paths[FULL_MIX] = mixture_scan(budget, whitened)
    with clock(OCD_SYMMETRIC):
        paths[OCD_SYMMETRIC] = bank_path(ocd_components(methods.symmetric, observed), methods.scales[OCD_SYMMETRIC])
    return {arm: paths[arm] for arm in ARMS}


def null_cohort(sources, methods, role, n, reduce, ledger):
    """{(world, arm): reduce((world, arm), path), bases last} over bounded batches of clean null bases."""
    parts = {}
    for world, source in sources.items():
        for _, observed in batches(source, NULLS, role, n, ledger):
            for arm, path in score(methods[world], observed, role, ledger).items():
                parts.setdefault((world, arm), []).append(reduce((world, arm), path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def alt_cohort(sources, methods, cuts, n, ledger):
    """{(world, target, arm): hit days (alphas, 2 signs, n)} of CELLS at the cutoffs of their own world."""
    hits = {}
    for world, target in CELLS:
        source = sources[world]
        size = batch_paths(source.width) // 2
        for start in range(0, n, size):
            bases = range(start, min(start + size, n))
            observed = alternative(source, shifts(source, target, bases), bases)
            for arm, path in score(methods[world], observed, "ALT", ledger).items():
                days = first_hits(path, cuts[world, arm]).reshape(-1, 2, len(bases))
                hits.setdefault((world, target, arm), []).append(days)
    return {key: np.concatenate(values, axis=-1) for key, values in hits.items()}


def concentration(rows):
    """{measure: (B,) values} of the squared-entry shares of nonzero rows (B, K); equal shares on d axes give d."""
    share = rows * rows / np.sum(rows * rows, axis=1, keepdims=True)
    ranked = np.cumsum(-np.sort(-share, axis=1), axis=1)
    entropy = -np.sum(share * np.log(np.where(share > 0.0, share, 1.0)), axis=1)
    return dict(
        effective_support=1.0 / np.sum(share * share, axis=1), entropy_support=np.exp(entropy),
        axes_for_90_percent=1 + np.sum(ranked < 0.9, axis=1), largest_share=ranked[:, 0],
        top_quarter_share=ranked[:, rows.shape[1] // SPARSE_DIVISOR - 1], first_axis_share=share[:, 0])


def frame_maps(source, methods):
    """{frame: (K, K) map of raw shifts}; the two FIT frames are the coordinates read by the scored arms."""
    population, unit = source.population, source.fit.scale
    return dict(
        RAW=np.eye(source.width), POPULATION_PC=(population.vectors / np.sqrt(population.values)).T,
        **{axes: operators.fitted["G0"].whitener / unit
           for axes, operators in ((PCA_AXES, methods.operators), (SYMMETRIC_AXES, methods.symmetric))})


def world_rows(sources, methods):
    """One offline row per world: its spectrum, FIT errors and how far FIT axes spread single population PCs 2..K."""
    rows = []
    for world, source in sources.items():
        population, fitted = source.population, methods[world].operators.fitted["G0"]
        mixing = frame_maps(source, methods[world])[PCA_AXES] @ (population.vectors * np.sqrt(population.values))
        spreads, residual = concentration(mixing.T), population.values[1:]
        error = retained_kl(np.eye(source.width), population.sigma, source.fit.center[:, None])[0]
        rows.append(dict(
            world=world, K=source.width, first_eigenvalue=float(population.values[0]),
            residual_eigenvalue_max=float(residual.max()), residual_eigenvalue_min=float(residual.min()),
            lw_shrinkage=float(fitted.shrinkage), score_covariance_condition=float(np.linalg.cond(mixing) ** 2),
            center_error_j=float(error), pc1_share_on_first_fit_axis=float(spreads["first_axis_share"][0]),
            **spread("fit_axes_per_residual_pc", spreads["effective_support"][1:]), access=TRUTH_ACCESS))
    return rows


def support_rows(sources, methods, n):
    """One offline row per cell and frame: exact J and concentration of the n ALT shifts, equal for both signs."""
    rows = []
    for world, target in CELLS:
        source = sources[world]
        delta = shifts(source, target, range(n))
        for frame, A in frame_maps(source, methods[world]).items():
            shift = delta @ A.T
            rows.append(dict(
                world=world, target=target, frame=frame, K=source.width, n_base=n, access=TRUTH_ACCESS,
                share_of="SQUARED_RAW_SHIFT" if frame == "RAW" else "SQUARED_WHITENED_SHIFT",
                **spread("exact_j", retained_kl(A, source.population.sigma, delta.T)),
                **spread("shift_norm", np.linalg.norm(shift, axis=1)),
                **{name: value for measure, values in concentration(shift).items()
                   for name, value in spread(measure, values).items()}))
    return rows


def labels(world, arm):
    """Identity columns of one arm in one world."""
    return dict(world=world, arm=arm, **ARMS[arm])


def norm_rows(methods, n):
    """One row per world, ocd arm and component with its frozen scale."""
    return [dict(**labels(world, arm), component=component, scale=float(value), n_norm=n, scored_days=SCORED_DAYS,
                 rule="MEDIAN_OF_CLEAN_NORM_EPOCH_MAXIMA")
            for world, item in methods.items() for arm, scales in item.scales.items()
            for component, value in zip(COMPONENTS, scales)]


def calibration_rows(cuts, cal):
    """One CAL row per world, arm and alpha with its strict cutoff and CAL exceedances."""
    return [dict(**labels(*key), **record, scored_days=SCORED_DAYS,
                 cal_events=quiet_risk(cal[key], record["cutoff"])[0])
            for key, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per world, arm and alpha: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for key, records in cuts.items():
        for record, days in zip(records, hold[key]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                **labels(*key), **{name: record[name] for name in CUT}, n_hold=n, scored_days=SCORED_DAYS,
                events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
    return rows


def outcome_rows(cuts, hits, risk):
    """One ALT row per cell, arm and alpha; intervals are over bases after averaging both signs."""
    rows = []
    for (world, target, arm), cell in hits.items():
        for record, days in zip(cuts[world, arm], cell):
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(world, arm), target=target, full_j=J, **{name: record[name] for name in CUT},
                hold_risk=risk[world, arm, record["nominal_alpha"]], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def contrasts():
    """(kind, key, reference key) of every paired difference; each pair shares its world, noise and signs."""
    arms = [("ARM_AT_FIXED_TARGET", (*cell, arm), (*cell, other)) for cell, (arm, other) in product(CELLS, ARM_EDGES)]
    return arms + [("TARGET_AT_FIXED_ARM", (world, target, arm), (world, other, arm))
                   for (world, target, other), arm in product(TARGET_CONTRASTS, ARMS)]


def paired_rows(cuts, hits, risk):
    """Per-base paired differences at a common nominal alpha, signs averaged first."""
    rows = []
    for kind, key, other in contrasts():
        (world, target, arm), (_, reference_target, reference_arm) = key, other
        for m, record in enumerate(cuts[world, arm]):
            alpha = record["nominal_alpha"]
            values, reference = (base_outcomes(hits[name][m]) for name in (key, other))
            rows += [dict(
                contrast=kind, world=world, target=target, arm=arm, reference_target=reference_target,
                reference_arm=reference_arm, nominal_alpha=alpha, attainable=record["attainable"], outcome=outcome,
                n_base=len(values[outcome]), **mean_interval(values[outcome] - reference[outcome]),
                arm_hold_risk=risk[world, arm, alpha], reference_hold_risk=risk[world, reference_arm, alpha],
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY") for outcome in values]
    return rows


def profile_rows(source, methods, sizes, limit):
    """One DEV_NULL row per suite from one full batch, with the projected seconds of the whole plan."""
    ledger, n = [], batch_paths(source.width)
    for _, observed in batches(source, NULLS, "DEV_NULL", n, ledger):
        score(methods, observed, "DEV_NULL", ledger)
    nulls = sizes["n_norm"] + sizes["n_cal"] + sizes["n_hold"]
    rows, planned = cost_rows(ledger), len(WORLDS) * nulls + 2 * len(CELLS) * sizes["n_alt"]
    projected = planned * sum(row["seconds_per_path"] for row in rows)
    return [dict(row, batch_paths=n, planned_paths=planned, projected_total_seconds=projected, limit_seconds=limit,
                 within_limit=projected <= limit) for row in rows]


def run_comparison(sources, save, sizes, limit=TIME_LIMIT, profile_only=False):
    """Save each table as it completes and return the status; a projection over the limit stops before NORM."""
    methods, ledger = {world: make_methods(source) for world, source in sources.items()}, []
    profile = profile_rows(sources[FACTOR], methods[FACTOR], sizes, limit)
    save("PROFILE", profile)
    if profile_only or not profile[0]["within_limit"]:
        return "PROFILE_ONLY" if profile_only else "OVER_TIME_LIMIT"
    save("WORLDS", world_rows(sources, methods))
    methods = {world: with_norm_scales(source, methods[world], sizes["n_norm"], ledger)
               for world, source in sources.items()}
    save("NORM", norm_rows(methods, sizes["n_norm"]))
    cal = null_cohort(sources, methods, "CAL", sizes["n_cal"], lambda key, path: path_maxima(path), ledger)
    cuts = MappingProxyType({key: calibrate({"CLEAN": maxima}) for key, maxima in cal.items()})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = null_cohort(sources, methods, "HOLD", sizes["n_hold"],
                       lambda key, path: first_hits(path, cuts[key]), ledger)
    held = hold_rows(cuts, hold)
    save("HOLD", held)
    save("SUPPORT", support_rows(sources, methods, sizes["n_alt"]))
    risk = {(row["world"], row["arm"], row["nominal_alpha"]): row["risk"] for row in held}
    hits = alt_cohort(sources, methods, cuts, sizes["n_alt"], ledger)
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))
    save("COST", cost_rows(ledger))
    return "COMPLETE"


def design_record(seed, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    root = cohort_seed(seed)
    return dict(
        stage="IA_DAY_D2_SUPPORT_GEOMETRY", status="EXPLORATORY_PILOT", seed=seed, namespace=NAMESPACE, dimension=K20,
        sizes=dict(sizes), size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", numpy=np.__version__,
        seconds_limit=limit, cells=CELLS, arms={arm: dict(spec) for arm, spec in ARMS.items()},
        role_roots={role: str(root_seed(root, K20, role, "NOISE")) for role in ROLES},
        data=dict(source="SYNTHETIC_ONLY", dataset=None, noise="IID_GAUSSIAN", null="CLEAN ONLY, NO SCALE STRATUM"),
        worlds=dict(
            IDENTITY="COVARIANCE I, SO RAW COORDINATES ARE INDEPENDENT; FIT PCA AXES MAY ROTATE THEM, SEE WORLDS",
            FACTOR="M2 SPECTRUM: 30, THEN 0.3 + 3 EXP(-K / 10)",
            NEAR_DEGENERATE="FACTOR EIGENVECTORS AND PC1; RESIDUAL VALUES LINEAR WITHIN 1 +/- SPREAD OF THEIR MEAN",
            residual_spread=RESIDUAL_SPREAD, frame="ONE FRAME-ROLE DRAW, SHARED BY FACTOR AND NEAR_DEGENERATE",
            pairing="WORLDS SHARE LATENT DRAWS, SO THEY ARE NOT INDEPENDENT REPLICATES"),
        targets=dict(
            full_j=J, rule="EACH RAW SHIFT IS RESCALED TO 0.5 D' SIGMA^-1 D = J WITH THE POPULATION SIGMA",
            active=K20 // SPARSE_DIVISOR, axes="FROM 2..K IN BOTH SPARSE FRAMES, EQUAL MAGNITUDES, RANDOM SIGNS",
            PHYSICAL_SPARSE="THE VECTOR IS READ IN RAW COORDINATES",
            PC_SPARSE="THE SAME VECTOR IS READ IN WHITENED RAW-POPULATION PC COORDINATES",
            DIFFUSE="ISOTROPIC IN WHITENED COORDINATES, PC1 INCLUDED"),
        interventions=dict(
            sparsity_frame="FACTOR: PC_SPARSE MINUS PHYSICAL_SPARSE; POPULATION AND NOISE ARE UNCHANGED",
            spectrum="FACTOR AGAINST NEAR_DEGENERATE: THE EIGENVECTORS AND LOADINGS ARE UNCHANGED",
            analysis_rotation="OCD ON SYMMETRIC MINUS PCA AXES: THE DATA ARE UNCHANGED"),
        ocd=dict(
            components=COMPONENTS, beta=BETA, scales="D1 NORM RULE PER WORLD AND AXES, FROZEN BEFORE CAL",
            beta_rule="D1 FAMILY BOUND SQRT(2 J) AT THE SMALLEST GRID J, FIXED BEFORE ALT",
            beta_caveat="EVERY CELL HAS THAT J, SO THE BOUND EQUALS THE TRUE WHITENED NORM, WHICH MAY FAVOR OCD"),
        access=dict(
            methods="CANONICAL ROWS AND THE FROZEN CLEAN FIT, THE SAME FOR EVERY ARM; OCD ALSO GETS THE FAMILY BOUND",
            prefix="DAYS 1..64 FEED JS DIRECTIONS, RMS DIVISORS AND MASKS; FULL_MIX AND OCD DO NOT READ THEM",
            offline="WORLDS AND SUPPORT TABLES READ GENERATOR TRUTH AND ENTER NO SCORE OR CUTOFF"),
        clock=dict(
            length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
            scored_days=SCORED_DAYS, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration="STRICT CUTOFF OF CLEAN CAL EPOCH MAXIMA PER WORLD AND ARM; UNATTAINABLE RANKS NEVER ALARM",
        uncertainty=dict(
            hold="WILSON 95", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT PER WORLD, THE NORM SCALES AND THE CUTOFFS"),
        timing="THE NORM OCD_BANK SUITE POOLS BOTH OCD AXES; ALT SIMULATION IS NOT TIMED",
        not_run=("K97", "STRONG_J", "SCALE_NUISANCE", "GARCH", "OTHER_CELLS", "SEVERAL_FITS"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day weak-support geometry comparison at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile-only", action="store_true", help="time one DEV_NULL batch and stop")
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if (args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 1
            or sizes["n_alt"] < 2):
        parser.error("need a new output directory, seed >= 0, a positive limit, positive counts and two ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_comparison(make_sources(args.seed), save, sizes, args.max_seconds, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())
