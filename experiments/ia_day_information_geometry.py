"""IA-day F1: exact Gaussian KL kept by fixed linear maps of the F0 cases, with explained variance and M(d, gamma).

Information: 0.5 (A d)' (A C A')^-1 (A d) with the full projected covariance, C = D Sigma D of each ALT base.
Maps: FITTED is the frozen G0 whitener and POPULATION_CANONICAL the population whitener, both in FIT-canonical units.
Variance: shares of the clean population covariance in FIT-canonical units, the same denominator for every row.
Blocks: marginal shares of dependent blocks overlap and do not add up; a marginal share and the conditional share of
the complementary block do.
Proxy: M(d, gamma) is the historical matched-prior mixture multiplier at an evidence threshold, not a delay.
Outcomes: F0 aggregates are joined on K, target and stratum for description only; no monitored path is drawn or scored.
Access: every geometry quantity reads generator truth offline and enters no score, cutoff or selection.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import math
import sys
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.ia_day_design import STRONG_J, generator, nuisance_scale, root_seed
from experiments.ia_day_factor_rank import frames
from experiments.ia_day_joint import BALANCED, TARGETS, market_delta
from experiments.ia_day_large_dimension import (
    ARMS, CEILINGS, DIMENSIONS, REFERENCE, RMS_ARM, SEED, SIZES, cohort_seed, make_case)
from experiments.ia_day_precondition_run import NULL_CELLS, TRUTH_ACCESS, spread
from experiments.pca_info_direction_run import GAMMA, ONSET
from experiments.pca_info_direction_transfer import retained_kl, unit_targets
from jepadrift.floors import mixture_multiplier
from jepadrift.pipelines import save_fair_csv

FITTED = "FITTED"
MAPS, SPLITS, KEY = (FITTED, "POPULATION_CANONICAL"), (1, 8, 32), ("K", "target", "stratum")
VARIANCE = "CLEAN_POPULATION_COVARIANCE_IN_FIT_CANONICAL_UNITS"
READING = "DESCRIPTIVE_NO_DELAY_ATTRIBUTED_TO_FIXED_MAP_J_OR_M"
J_TOLERANCE = 1e-8
STATISTICS = MappingProxyType({
    REFERENCE: ("LR_JS_PAGE_MAXIMUM_ON_ALL_FITTED_AXES", "READS_THE_FIXED_FITTED_MAP"),
    BALANCED: ("MAXIMUM_OF_NORM_SCALED_FIRST_AXIS_AND_REMAINING_AXES", "SCORE_BANK_ON_TWO_FITTED_BLOCKS"),
    RMS_ARM: ("LR_JS_PAGE_MAXIMUM_AFTER_CAUSAL_COORDINATE_RMS", "CAUSAL_DIVISORS_NOT_A_FIXED_MAP")})
OUTCOME_COLUMNS = (
    *KEY, "arm", "role", "nominal_alpha", "n_base", "n_paths", "j_under_d_sigma_d_mean", "hold_risk",
    "hold_wilson_lower", "hold_wilson_upper", "count_early", "count_useful", "count_late", "count_absent",
    *(f"{outcome}_{name}" for outcome, name in product(
        ("capped_loss", "useful_recall"), ("estimate", "lower", "upper"))))


def blocks(width):
    """{block: (slice of map axes, complementary block)}: all axes, then both sides of every split below width."""
    parts = {"FULL": (slice(None), None)}
    for d in (d for d in SPLITS if d < width):
        leading, trailing = f"LEADING_{d}", f"TRAILING_AFTER_{d}"
        parts.update({leading: (slice(0, d), trailing), trailing: (slice(d, None), leading)})
    return parts


def fixed_maps(case):
    """{map: (K, K) map of raw rows}; each is an orthonormal basis of canonical rows up to one scale per axis."""
    maps = frames(case.source, case.operators)
    return {name: maps[name] for name in MAPS}


def alt_shifts(case, n):
    """(targets, n, K) raw plus shifts of the F0 ALT bases, equal in both strata; minus shifts have the same KL."""
    source, cell = case.source, case.cells["CLEAN"]
    key = root_seed(source.seed, source.width, "ALT", "TARGET")
    residual = math.sqrt(cell.j) * unit_targets(key, source.population, "RESIDUAL", range(n))
    return np.stack([market_delta(source, cell, range(n)), residual])


def alt_scales(case, stratum, n):
    """(n, K) diagonals of D on the target days of the F0 ALT bases; both strata hold D constant from the onset."""
    source = case.source
    order = np.stack([generator(source.seed, source.width, "ALT", "NUISANCE_SUPPORT", base).permutation(source.width)
                      for base in range(n)])
    return nuisance_scale(case.cells[stratum].nuisance, order, None)[0][:, ONSET - 1]


def axis_variance(A, source):
    """(K,) shares of the VARIANCE covariance along the orthonormal canonical axes of a map; they add up to one."""
    unit, axes = source.fit.scale, A * source.fit.scale
    axes = axes / np.linalg.norm(axes, axis=1, keepdims=True)
    canonical = source.population.sigma / np.outer(unit, unit)
    return np.sum((axes @ canonical) * axes, axis=1) / np.trace(canonical)


def stratum_kl(maps, sigma, scales, shifts):
    """(full, {(map, block): kept}): exact Gaussian KL (targets, bases) of shifts under D Sigma D of each base."""
    parts = blocks(len(sigma))
    full, kept = np.empty(shifts.shape[:2]), {key: np.empty(shifts.shape[:2]) for key in product(maps, parts)}
    for base, scale in enumerate(scales):
        covariance, delta = scale[:, None] * sigma * scale, shifts[:, base].T
        full[:, base] = retained_kl(np.eye(len(sigma)), covariance, delta)
        for (name, block), values in kept.items():
            values[:, base] = retained_kl(maps[name][parts[block][0]], covariance, delta)
    return full, kept


def geometry_rows(case, n):
    """One offline row per stratum, map, block and target; spreads are over the n ALT bases."""
    source, parts, rows = case.source, blocks(case.source.width), []
    maps, shifts = fixed_maps(case), alt_shifts(case, n)
    variance = {name: axis_variance(A, source) for name, A in maps.items()}
    for stratum in case.cells:
        full, kept = stratum_kl(maps, source.population.sigma, alt_scales(case, stratum, n), shifts)
        for ((name, block), values), (t, target) in product(kept.items(), enumerate(TARGETS)):
            axes, complement = parts[block]
            other = 0.0 if complement is None else kept[name, complement][t]
            share = variance[name][axes]
            multiplier = mixture_multiplier(len(share), GAMMA)
            rows.append(dict(
                K=source.width, target=target, stratum=stratum, map=name, block=block, complement=complement or "NONE",
                d=len(share), n_base=n, explained_variance=float(share.sum()), variance_denominator=VARIANCE,
                **spread("full_j", full[t]), **spread("retained_j", values[t]),
                **spread("retention", values[t] / full[t]), **spread("conditional_share", 1.0 - other / full[t]),
                gamma=GAMMA, dimension_multiplier=multiplier,
                retained_j_over_multiplier=float(values[t].mean() / multiplier),
                reading="MARGINAL_RETENTION_NOT_ADDITIVE", access=TRUTH_ACCESS))
    return rows


def covariance_rows(case, n):
    """One target-free offline row per stratum and map: spectrum and dependence of A D Sigma D A' over ALT bases."""
    rows, width = [], case.source.width
    for stratum, (name, A) in product(case.cells, fixed_maps(case).items()):
        scaled = A * alt_scales(case, stratum, n)[:, None]
        projected = scaled @ case.source.population.sigma @ scaled.transpose(0, 2, 1)
        spectrum = np.linalg.eigvalsh(projected)
        rows.append(dict(
            K=width, stratum=stratum, map=name, n_base=n, **spread("eigenvalue_min", spectrum[:, 0]),
            **spread("eigenvalue_max", spectrum[:, -1]),
            **spread("max_abs_offdiagonal", np.abs(projected * (1.0 - np.eye(width))).max(axis=(1, 2))),
            access=TRUTH_ACCESS))
    return rows


def check_outcomes(table, widths, n):
    """OUTCOME_COLUMNS of an F0 OUTCOMES table holding every cell, arm and alpha once for each width it reports."""
    missing = [name for name in OUTCOME_COLUMNS if name not in table]
    if missing:
        raise ValueError(f"OUTCOMES lacks the columns {missing}")
    present, alphas = [width for width in widths if width in set(table["K"])], set(table["nominal_alpha"])
    expected = set(product(present, TARGETS, NULL_CELLS, ARMS, alphas))
    keys = list(table[[*KEY, "arm", "nominal_alpha"]].itertuples(index=False, name=None))
    if not keys or len(keys) != len(expected) or set(keys) != expected:
        raise ValueError(f"OUTCOMES needs one row per target, stratum, arm and alpha at widths among {widths}")
    if (table["n_base"] != n).any():
        raise ValueError(f"OUTCOMES was not run on {n} ALT bases")
    return table[list(OUTCOME_COLUMNS)]


def joined_rows(outcomes, geometry):
    """Checked F0 outcomes with the fitted-map geometry of their K, target and stratum; a full J mismatch raises."""
    table, key = pd.DataFrame(geometry), list(KEY)
    fitted = table[table["map"] == FITTED]
    full = fitted[fitted["block"] == "FULL"].set_index(key)
    wide = fitted.pivot(index=key, columns="block", values="retention_mean")
    wide.columns = [f"fitted_retention_{block.lower()}" for block in wide.columns]
    wide = wide.assign(geometry_full_j=full["full_j_mean"], full_dimension_multiplier=full["dimension_multiplier"])
    joined = outcomes.merge(wide.reset_index(), on=key, how="left", validate="many_to_one")
    gap = (joined["j_under_d_sigma_d_mean"] / joined["geometry_full_j"] - 1.0).abs()
    if not (gap <= J_TOLERANCE).all():
        raise ValueError("full J differs from the F0 run: the seed or the ALT bases are not the same")
    return joined.assign(
        statistic=[STATISTICS[arm][0] for arm in joined["arm"]],
        map_relation=[STATISTICS[arm][1] for arm in joined["arm"]],
        arm_access="CANONICAL_ROWS_AND_FROZEN_FIT", geometry_access=TRUTH_ACCESS, reading=READING)


def design_record(seed, n, outcomes):
    """JSON-ready plan, written before any table; outcomes is the F0 table path or None."""
    digest = None if outcomes is None else hashlib.sha256(outcomes.read_bytes()).hexdigest()
    return dict(
        stage="IA_DAY_F1_INFORMATION_GEOMETRY", status="OFFLINE_DESCRIPTIVE", seed=seed,
        cohort_seed=str(cohort_seed(seed)), dimensions=DIMENSIONS, n_base=n, numpy=np.__version__,
        cases="F0 POPULATIONS, FITS, TARGETS AND SCALE STRATA REBUILT FROM THE F0 SEED; NO MONITORED PATH IS DRAWN",
        maps=MAPS, splits=SPLITS, clean_full_j=STRONG_J,
        kl="0.5 (A d)' (A D SIGMA D A')^-1 (A d) WITH THE FULL PROJECTED COVARIANCE, GIVEN THE TRUE D SIGMA D",
        retention="RETAINED KL OVER FULL KL OF THE SAME BASE AND STRATUM",
        conditional_share="ONE MINUS THE RETENTION OF THE COMPLEMENT; TWO MARGINAL RETENTIONS ARE NEVER ADDED",
        explained_variance=VARIANCE,
        multiplier=dict(
            rule="M(d, GAMMA) OF THE ISOTROPIC MATCHED-PRIOR GAUSSIAN MIXTURE", gamma=GAMMA,
            gamma_reading="EVIDENCE THRESHOLD ON THE E-VALUE SCALE; NOT AN ATTAINED RISK OR A RUN LENGTH",
            use="HISTORICAL DIMENSION PROXY; NO DELAY THEOREM FOR COVARIANCE CHANGES OR CAUSAL MAPS"),
        join=dict(
            key=KEY, check="FULL J OF EVERY CELL AGAINST THE F0 TABLE", sha256=digest, reading=READING,
            statistics={arm: dict(statistic=name, map_relation=relation)
                        for arm, (name, relation) in STATISTICS.items()}))


def main(argv=None):
    """Command-line entry point: write the plan, the geometry and, with --outcomes, the join to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day retained information and dimension proxy of the F0 cases.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--outcomes", type=Path, help="OUTCOMES.csv of the F0 run with the same seed and ALT count")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--n-alt", type=int, default=SIZES["n_alt"])
    args = parser.parse_args(argv)
    if args.output.exists() or args.seed < 0 or not 1 <= args.n_alt <= CEILINGS["n_alt"]:
        parser.error(f"need a new output directory, seed >= 0 and 1 to {CEILINGS['n_alt']} ALT bases")
    outcomes = None
    if args.outcomes is not None:
        table = pd.read_csv(args.outcomes, float_precision="round_trip")
        outcomes = check_outcomes(table, DIMENSIONS, args.n_alt)
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, args.n_alt, args.outcomes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    geometry, covariance = [], []
    for width in DIMENSIONS:
        case = make_case(args.seed, width)
        geometry += geometry_rows(case, args.n_alt)
        covariance += covariance_rows(case, args.n_alt)
    save("GEOMETRY", geometry)
    save("COVARIANCE", covariance)
    if outcomes is not None:
        save("JOINED", joined_rows(outcomes, geometry))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
