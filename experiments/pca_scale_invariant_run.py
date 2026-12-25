"""IA scale-control pilot: raw LR Page arms under a paired common scale step on synthetic Gaussian paths."""
import argparse
import json
import math
import sys
from dataclasses import dataclass
from functools import partial
from itertools import product
from pathlib import Path
from statistics import NormalDist
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.pca_info_direction import SCORE_START, gaussian_increments, page_path
from experiments.pca_info_direction_run import (
    ALPHAS, BATCH_PATHS, DIMENSIONS, LENGTH, LOSS_CAP, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS, base_outcomes,
    cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import (
    FIT_DAYS, SCALE_FACTOR, STRATA, SUPPORT, VARIANCE_FACTOR, Fit, Population, calibrate, deliver, family_score,
    first_hits, fit_map, make_population, retained_kl)
from experiments.pca_info_direction_transfer import NAMESPACE as M2_NAMESPACE
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE, J_GRID = 20261226, 0x5343, (0.05, 0.2231435513142)
SIZES = MappingProxyType(dict(n_cal=128, n_hold=256, n_alt=64))
POPULATIONS, CENTERS = ("IDENTITY", "FACTOR"), ("FIT_CENTER", "EXACT_CENTER")
ROLES, STREAMS = ("FRAME", "FIT", "CAL", "HOLD", "ALT"), ("NOISE", "DIRECTION")
SCENARIOS = MappingProxyType({"CLEAN": ("CLEAN", 1.0), "RAW_FIXED": ("SCALE_X2", 1.0),
                              "SNR_FIXED": ("SCALE_X2", SCALE_FACTOR)})
HORIZONS = MappingProxyType({"epoch": LENGTH, "by_day250": USEFUL_LAST, "pre_onset": ONSET - 1})
CUT = ("calibration", "nominal_alpha", "cutoff", "attainable")
ORACLE, NP_DAYS = "ORACLE_LR_BANK_SIGNMAX", USEFUL_LAST - ONSET + 1
AMPLITUDES = tuple(math.sqrt(2.0 * j) / divisor for j, divisor in product(J_GRID, (1.0, SCALE_FACTOR)))


@dataclass(frozen=True)
class Setup:
    """One population and width with its frozen FIT map and the center subtracted in each center mode."""
    seed: int
    namespace: int
    name: str
    population: Population
    fitted: Fit
    centers: dict

    @property
    def width(self):
        """Number of raw coordinates, all of them scored."""
        return len(self.population.values)


def generator(seed, namespace, width, role, stream, base=0):
    """Generator of one keyed stream; population, scenario, J and sign are absent from the key and share draws."""
    key = (width, ROLES.index(role) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, namespace], spawn_key=key))


def make_setup(seed, namespace, name, width):
    """Setup of one population with a single FIT panel independent of every monitored base."""
    if name == "IDENTITY":
        population = Population(np.eye(width), np.ones(width), np.eye(width))
    else:
        frame = int(generator(seed, namespace, width, "FRAME", "NOISE").integers(2 ** 32))
        population = make_population(frame, width)
    latent = generator(seed, namespace, width, "FIT", "NOISE").standard_normal((FIT_DAYS, width))
    fitted = fit_map(population.returns(latent))
    centers = dict(zip(CENTERS, (fitted.center, np.zeros(width))))
    return Setup(seed, namespace, name, population, fitted, centers)


def draws(setup, role, bases):
    """(raw zero-mean noise (B, LENGTH, K), unit residual loadings (B, K)) from separate streams per base."""
    key, latent = (setup.seed, setup.namespace, setup.width, role), []
    loading = np.zeros((len(bases), setup.width))
    for row, base in zip(loading, bases):
        latent.append(generator(*key, "NOISE", base).standard_normal((LENGTH, setup.width)))
        rng = generator(*key, "DIRECTION", base)
        support = 1 + rng.choice(setup.width - 1, SUPPORT, replace=False)
        row[support] = rng.choice((-1.0, 1.0), SUPPORT) / math.sqrt(SUPPORT)
    return setup.population.returns(np.stack(latent)), loading


def alternative(population, noise, loading, j, scenario):
    """(2B, LENGTH, K) plus paths then minus paths of one scenario on shared noise and loadings."""
    stratum, gain = SCENARIOS[scenario]
    delta = gain * math.sqrt(2.0 * j) * population.returns(loading)
    return deliver(np.concatenate([noise, noise]), stratum, np.concatenate([delta, -delta]))


def exact_j(j, scenario):
    """Exact Gaussian KL per day of a scenario given its post-onset population covariance."""
    stratum, gain = SCENARIOS[scenario]
    return j * gain ** 2 / VARIANCE_FACTOR[stratum]


def np_power(j, alpha):
    """Theoretical power of the one-sided NP test on NP_DAYS rows with known signed direction and onset."""
    normal = NormalDist()
    return normal.cdf(math.sqrt(2.0 * j * NP_DAYS) - normal.inv_cdf(1.0 - alpha))


def scale_path(stratum):
    """(LENGTH,) true noise scale of a stratum, read by the oracle only."""
    return np.where(np.arange(LENGTH) < ONSET - 1, 1.0, math.sqrt(VARIANCE_FACTOR[stratum]))


def raw_lr(family, Y):
    """(B, LENGTH) joint Page maximum over WINDOWS of one historical direction family on FIT-whitened rows."""
    return family_score(None, Y, family)[0]


KERNELS = MappingProxyType({"RAW_LR_JS": partial(raw_lr, "LR_JS"), "RAW_LR_MEAN": partial(raw_lr, "LR_MEAN")})


def oracle_path(setup, X, scale, loading):
    """(B, LENGTH) joint Page maximum over both signs and AMPLITUDES of the true standardized projection."""
    population = setup.population
    weights = (loading / np.sqrt(population.values)) @ population.vectors.T
    signal = np.einsum("bhn,bn->bh", X - setup.centers["EXACT_CENTER"], weights) / scale
    bank = [gaussian_increments(signal[..., None], np.array([sign * a])) for sign, a in product((1, -1), AMPLITUDES)]
    return page_path(np.concatenate(bank)).reshape(len(bank), *signal.shape).max(axis=0)


def score(setup, X, stratum, loading, cohort, ledger):
    """{(center mode, arm): path}; kernels read FIT-whitened rows, only the oracle reads stratum and loading."""
    paths = {}
    for center, origin in setup.centers.items():
        Y = (X - origin) @ setup.fitted.whitener.T
        for arm, kernel in KERNELS.items():
            with timed(ledger, setup.width, cohort, arm, len(X)):
                paths[center, arm] = kernel(Y)
    with timed(ledger, setup.width, cohort, ORACLE, len(X)):
        paths["EXACT_CENTER", ORACLE] = oracle_path(setup, X, scale_path(stratum), loading)
    return paths


def null_cohort(setup, role, n, reduce, ledger):
    """{(stratum, center mode, arm): reduce(key, path), bases last}; both strata share every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        noise, loading = draws(setup, role, range(start, min(start + BATCH_PATHS, n)))
        for stratum in STRATA:
            for key, path in score(setup, deliver(noise, stratum), stratum, loading, role, ledger).items():
                parts.setdefault((stratum, *key), []).append(reduce(key, path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def alt_cohort(setup, n, cuts, ledger):
    """{(j, scenario, center mode, arm): hit days (cuts, 2 signs, n)}; every cell shares the same bases."""
    hits = {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        noise, loading = draws(setup, "ALT", bases)
        unsigned = np.concatenate([loading, loading])
        for j, scenario in product(J_GRID, SCENARIOS):
            X = alternative(setup.population, noise, loading, j, scenario)
            for key, path in score(setup, X, SCENARIOS[scenario][0], unsigned, "ALT", ledger).items():
                days = first_hits(path, cuts[key]).reshape(-1, 2, len(bases))
                hits.setdefault((j, scenario, *key), []).append(days)
    return {key: np.concatenate(values, axis=-1) for key, values in hits.items()}


def labels(setup, key):
    """Identity columns of one (center mode, arm); only FIT_CENTER kernels are deployable."""
    center, arm = key
    role = ("PRIVILEGED_ORACLE" if arm == ORACLE else "WORKING" if center == "FIT_CENTER"
            else "EXACT_CENTER_DIAGNOSTIC")
    return dict(population=setup.name, K=setup.width, center=center, arm=arm, role=role, deployable=role == "WORKING",
                whitening="POPULATION" if arm == ORACLE else "FIT_LEDOIT_WOLF")


def calibration_rows(setup, cuts):
    """One CAL row per arm and cut record: stratum cutoffs, binding stratum and inflation over the CLEAN cutoff."""
    rows = []
    for key, record in ((key, record) for key, records in cuts.items() for record in records):
        clean = record["cutoff_clean"]
        inflation = record["cutoff"] / clean if 0.0 < clean < math.inf else math.nan
        rows.append(dict(**labels(setup, key), **record, threshold_inflation=inflation))
    return rows


def risk_rows(setup, cuts, hold):
    """One HOLD row per arm, cut record and stratum: risk by horizon with Wilson bounds and the worst stratum."""
    rows = []
    for key, (m, record) in ((key, item) for key, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in STRATA:
            days = hold[(stratum, *key)][m]
            row = dict(**labels(setup, key), **{name: record[name] for name in CUT}, stratum=stratum, n_hold=len(days))
            for horizon, last in HORIZONS.items():
                events = int(((days > 0) & (days <= last)).sum())
                lower, upper = wilson(events, len(days))
                row.update({f"{horizon}_events": events, f"{horizon}_risk": events / len(days),
                            f"{horizon}_lower": lower, f"{horizon}_upper": upper})
            group.append(row)
        worst = {f"worst_stratum_{name}_risk": max(row[f"{name}_risk"] for row in group) for name in HORIZONS}
        rows += [dict(row, **worst) for row in group]
    return rows


def outcome_rows(setup, cuts, hits, risk):
    """One ALT row per arm, cut record, J and scenario; intervals are over bases after averaging both signs."""
    null = {(row["center"], row["arm"], row["calibration"], row["nominal_alpha"], row["stratum"]): row for row in risk}
    rows = []
    for (j, scenario, *key), cell in hits.items():
        stratum = SCENARIOS[scenario][0]
        for record, days in zip(cuts[tuple(key)], cell):
            matched = null[(*key, record["calibration"], record["nominal_alpha"], stratum)]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(setup, key), **{name: record[name] for name in CUT}, j=j, scenario=scenario,
                exact_j=exact_j(j, scenario), null_stratum=stratum, hold_epoch_risk=matched["epoch_risk"],
                worst_stratum_hold_epoch_risk=matched["worst_stratum_epoch_risk"], n_base=days.shape[1],
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()), **day_counts(category),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def fit_rows(setup):
    """One row on the frozen FIT: shrinkage and the daily KL that its center error leaves in clean null rows."""
    error = retained_kl(setup.fitted.whitener, setup.population.sigma, setup.fitted.center[:, None])[0]
    return [dict(population=setup.name, K=setup.width, fit_days=FIT_DAYS, lw_shrinkage=setup.fitted.shrinkage,
                 center_error_j=float(error))]


def np_rows():
    """Theoretical reference rows, kept apart from every realized arm and identical for all widths and populations."""
    return [dict(reference="KNOWN_SIGNED_DIRECTION_KNOWN_ONSET_NP", kind="THEORETICAL_POWER_NOT_A_PAGE_ARM", j=j,
                 scenario=scenario, exact_j=exact_j(j, scenario), test_level=alpha, n_observations=NP_DAYS,
                 theoretical_power=np_power(exact_j(j, scenario), alpha))
            for j, scenario, alpha in product(J_GRID, SCENARIOS, ALPHAS)]


def run_setup(setup, n_cal, n_hold, n_alt):
    """{table: rows} of one setup: CAL cutoffs frozen first, then HOLD risk and ALT outcomes on disjoint bases."""
    ledger = []
    cal = null_cohort(setup, "CAL", n_cal, lambda key, path: path_maxima(path), ledger)
    cuts = {key: calibrate({stratum: cal[(stratum, *key)] for stratum in STRATA})
            for key in dict.fromkeys(name[1:] for name in cal)}
    hold = null_cohort(setup, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]), ledger)
    risk = risk_rows(setup, cuts, hold)
    outcomes = outcome_rows(setup, cuts, alt_cohort(setup, n_alt, cuts, ledger), risk)
    print(f"{setup.name} K={setup.width}: done", file=sys.stderr, flush=True)
    return dict(CALIBRATION=calibration_rows(setup, cuts), HOLD=risk, OUTCOMES=outcomes, FIT=fit_rows(setup),
                COST=[dict(population=setup.name, **row) for row in cost_rows(ledger)])


def design(seed, namespace, populations, dimensions, sizes):
    """Deterministic design metadata of one run; wall times stay in COST.csv."""
    return dict(
        stage="IA_C1_GAUSSIAN_SCALE_CONTROL", seed=seed, namespace=namespace, populations=populations,
        dimensions=dimensions, sizes=sizes, batch_paths=BATCH_PATHS, numpy=np.__version__,
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM",
        key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(K, ROLE, STREAM, BASE)), ROLE AND STREAM CODES FROM 1",
        codes=dict(role=ROLES, stream=STREAMS),
        data=dict(source="SYNTHETIC_ONLY", dataset=None, noise="IID_GAUSSIAN", mean=0.0,
                  IDENTITY="COVARIANCE I", FACTOR="M2 FACTOR SPECTRUM, FRAME SEED DRAWN IN THIS NAMESPACE",
                  pairing="POPULATIONS SHARE LATENT DRAWS, SO THEY ARE NOT INDEPENDENT REPLICATES"),
        fit=dict(days=FIT_DAYS, draws=1, updates=False, covariance="LEDOIT_WOLF",
                 intervals="CONDITIONAL ON THE SINGLE FIT DRAW"),
        coordinates=dict(
            whitening="SAME FIT LEDOIT-WOLF MAP IN BOTH CENTER MODES, ALL K AXES, SO THEY DIFFER BY THE CENTER ONLY",
            FIT_CENTER="FIT COLUMN MEANS, WORKING MODE", EXACT_CENTER="TRUE ZERO MEAN, DIAGNOSTIC ONLY"),
        shift=dict(j=J_GRID, support=SUPPORT, target="RANDOM RESIDUAL EIGENVECTORS, NEVER THE FIRST, EQUAL LOADINGS, "
                   "RANDOM SIGNS", definition="0.5 d' SIGMA^-1 d WITH THE POPULATION COVARIANCE",
                   signs="PLUS AND MINUS SHARE THE BASE AND ARE AVERAGED BEFORE INTERVALS"),
        scale=dict(factor=SCALE_FACTOR, start=ONSET, strata=STRATA),
        scenarios={name: dict(null_stratum=stratum, shift_gain=gain, exact_j=[exact_j(j, name) for j in J_GRID])
                   for name, (stratum, gain) in SCENARIOS.items()},
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   useful_loss="DAY - 125", hit="FIRST_STRICT_GT", onset_reset=False),
        arms=dict({arm: dict(LR_FAMILIES[kernel.args[0]]) for arm, kernel in KERNELS.items()}, windows=WINDOWS,
                  score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        oracle=dict(
            arm=ORACLE, amplitudes=AMPLITUDES, score="MAX_OVER_SIGNS_AND_AMPLITUDES_CALIBRATED_JOINTLY",
            access="TRUE CENTER, COVARIANCE, SCALE PATH AND DIRECTION UP TO SIGN; NO ONSET RESET",
            bank="ONE FIXED BANK FOR EVERY J AND SCENARIO: SQRT(2 J) AND SQRT(2 J) / SCALE FACTOR",
            null="INDEPENDENT RANDOM DIRECTION PER NULL BASE; STRATA COINCIDE ONCE THE KNOWN SCALE IS DIVIDED OUT"),
        calibration=dict(alphas=ALPHAS, CLEAN="CLEAN CAL CUTOFF", COMPOSITE="MAXIMUM OF PER-STRATUM CAL CUTOFFS",
                         rule="STRICT_CUTOFF_OF_CAL_EPOCH_MAXIMA", unattainable="INFINITE_ALL_MISS",
                         sharing="ONE CUTOFF PER ARM, CENTER MODE, K AND POPULATION FOR EVERY J AND SCENARIO"),
        uncertainty=dict(hold="WILSON 95", alt="NORMAL 95 OVER BASES, ZERO WIDTH WHEN ALL BASES AGREE",
                         worst_stratum="PLUG-IN MAXIMUM OF THE TWO STRATUM RISKS"),
        np_reference="THEORETICAL POWER ON 125 POST-ONSET ROWS; NOT A PAGE ARM AND NOT A MEASURED RISK",
        timing="KERNELS ONLY, BOTH CENTER MODES POOLED; SIMULATION AND WHITENING EXCLUDED",
        not_run=("ANGULAR_KERNELS", "HEAVY_TAIL_STRESS", "COVARIANCE_DIRECTION", "ACTUAL_INCREMENT_DIAGNOSTICS"))


def main(argv=None):
    """Command-line entry point: run the requested cells and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="Gaussian scale-control pilot.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimension", type=int, nargs="+", choices=DIMENSIONS, default=list(DIMENSIONS))
    parser.add_argument("--population", nargs="+", choices=POPULATIONS, default=list(POPULATIONS))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--namespace", type=int, default=NAMESPACE)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if (args.output.exists() or args.seed < 0 or args.namespace < 1 or args.namespace == M2_NAMESPACE
            or min(sizes.values()) < 1):
        parser.error("need a new output directory, seed >= 0, a positive non-M2 namespace and positive counts")
    dimensions, populations = tuple(dict.fromkeys(args.dimension)), tuple(dict.fromkeys(args.population))
    args.output.mkdir(parents=True)
    runs = [run_setup(make_setup(args.seed, args.namespace, name, width), **sizes)
            for width, name in product(dimensions, populations)]
    tables = {table: [row for run in runs for row in run[table]] for table in runs[0]}
    for table, rows in {**tables, "NP_REFERENCE": np_rows()}.items():
        save_fair_csv(pd.DataFrame(rows), args.output / f"{table}.csv")
    metadata = json.dumps(design(args.seed, args.namespace, populations, dimensions, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
