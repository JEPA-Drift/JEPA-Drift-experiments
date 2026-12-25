"""IA scale-control pilot: raw LR Page arms under a paired common scale step on synthetic Gaussian paths."""
import argparse
import json
import math
import sys
from dataclasses import dataclass, replace
from functools import partial
from itertools import product
from pathlib import Path
from statistics import NormalDist
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.pca_info_direction import SCORE_START, gaussian_increments, page_path, predictable_direction
from experiments.pca_info_direction_run import (
    ALPHAS, BATCH_PATHS, DIMENSIONS, LENGTH, LOSS_CAP, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS, base_outcomes,
    cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import (
    ALIGN_DAY, ALIGN_WINDOW, FIT_DAYS, SCALE_FACTOR, STRATA, SUPPORT, VARIANCE_FACTOR, Fit, Population, alignment,
    calibrate, deliver, family_score, first_hits, fit_map, make_population, retained_kl)
from experiments.pca_info_direction_transfer import NAMESPACE as M2_NAMESPACE
from experiments.pca_scale_invariant import ARMS as SPATIAL_ARMS
from experiments.pca_scale_invariant import (
    RMS_WINDOW, bank_paths, local_information_ratio, rolling_rms_rows, spatial_bank, spatial_window)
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
MODES = ("scale-control", "angular", "angular-dev")
ANGULAR_NAMESPACE, ANGULAR_ROLES = 0x5347, (*ROLES, "DEV_NULL", "DEV_ALT")
DEV_SIZES, DEV_ALPHA = MappingProxyType(dict(n_dev_null=128, n_dev_alt=32)), 0.05
RMS_ARM, RMS_FLOOR, SPATIAL_SUITE = "RAW_RMS_JS", 1e-6, "SPATIAL_BANK"
ANCHORS, CANDIDATES = ("RAW_LR_JS", "RAW_LR_MEAN"), (RMS_ARM, *SPATIAL_ARMS)
HALF_SHIFT, IDENTITY_TOLERANCE = "CLEAN_HALF_SHIFT", 1e-9
IDENTITIES = MappingProxyType({"CLEAN_VS_SNR_FIXED": ("CLEAN", "SNR_FIXED"),
                               "HALF_SHIFT_VS_RAW_FIXED": (HALF_SHIFT, "RAW_FIXED")})
MEMBERS = (*(f"W{window}" for window in WINDOWS), "BANK")
METRICS = ("zero", "cosine", "squared_cosine", "projected_j", "squared_error", "amplitude_error", "divisor",
           "increment")


@dataclass(frozen=True)
class Setup:
    """One population and width with its frozen FIT map and the center subtracted in each center mode."""
    seed: int
    namespace: int
    name: str
    population: Population
    fitted: Fit
    centers: dict
    fit_mean_square: float
    angular: bool = False

    @property
    def width(self):
        """Number of raw coordinates, all of them scored."""
        return len(self.population.values)


def generator(seed, namespace, width, role, stream, base=0):
    """Generator of one keyed stream; population, scenario, J and sign are absent from the key and share draws."""
    key = (width, ANGULAR_ROLES.index(role) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, namespace], spawn_key=key))


def make_setup(seed, namespace, name, width, angular=False):
    """Setup of one population with a single FIT panel independent of every monitored base."""
    if name == "IDENTITY":
        population = Population(np.eye(width), np.ones(width), np.eye(width))
    else:
        frame = int(generator(seed, namespace, width, "FRAME", "NOISE").integers(2 ** 32))
        population = make_population(frame, width)
    latent = generator(seed, namespace, width, "FIT", "NOISE").standard_normal((FIT_DAYS, width))
    panel = population.returns(latent)
    fitted = fit_map(panel)
    whitened = (panel - fitted.center) @ fitted.whitener.T
    centers = dict(zip(CENTERS, (fitted.center, np.zeros(width))))
    return Setup(seed, namespace, name, population, fitted, centers, float(np.mean(whitened * whitened)), angular)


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


def signed_shift(population, loading, j, scenario):
    """(2B, K) raw post-onset shifts of one scenario, plus signs then minus signs."""
    delta = SCENARIOS[scenario][1] * math.sqrt(2.0 * j) * population.returns(loading)
    return np.concatenate([delta, -delta])


def alternative(population, noise, loading, j, scenario):
    """(2B, LENGTH, K) plus paths then minus paths of one scenario on shared noise and loadings."""
    shift = signed_shift(population, loading, j, scenario)
    return deliver(np.concatenate([noise, noise]), SCENARIOS[scenario][0], shift)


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


def rms_lr(fit_mean_square, Y):
    """(B, LENGTH) RAW_LR_JS kernel on rows divided by their predictable RMS, initialized by FIT only."""
    return raw_lr("LR_JS", rolling_rms_rows(Y, fit_mean_square, floor=RMS_FLOOR)[0])


def spatial_members(Y):
    """{arm: (windows + 1, B, LENGTH)} Page paths of every spatial window, then their joint maximum."""
    paths = bank_paths(spatial_bank(Y, WINDOWS))
    return {arm: np.concatenate([path, path.max(axis=0, keepdims=True)]) for arm, path in paths.items()}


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
        if setup.angular:
            with timed(ledger, setup.width, cohort, RMS_ARM, len(X)):
                paths[center, RMS_ARM] = rms_lr(setup.fit_mean_square, Y)
            with timed(ledger, setup.width, cohort, SPATIAL_SUITE, len(X)):
                paths.update({(center, arm): path[-1] for arm, path in spatial_members(Y).items()})
    if "EXACT_CENTER" in setup.centers:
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


def alt_cohort(setup, n, cuts, ledger, role="ALT"):
    """{(j, scenario, center mode, arm): hit days (cuts, 2 signs, n)}; every cell shares the same bases."""
    hits = {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        noise, loading = draws(setup, role, bases)
        unsigned = np.concatenate([loading, loading])
        for j, scenario in product(J_GRID, SCENARIOS):
            X = alternative(setup.population, noise, loading, j, scenario)
            for key, path in score(setup, X, SCENARIOS[scenario][0], unsigned, role, ledger).items():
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
    extra = dict(fit_mean_square=setup.fit_mean_square) if setup.angular else {}
    return [dict(population=setup.name, K=setup.width, fit_days=FIT_DAYS, lw_shrinkage=setup.fitted.shrinkage,
                 center_error_j=float(error), **extra)]


def np_rows():
    """Theoretical reference rows, kept apart from every realized arm and identical for all widths and populations."""
    return [dict(reference="KNOWN_SIGNED_DIRECTION_KNOWN_ONSET_NP", kind="THEORETICAL_POWER_NOT_A_PAGE_ARM", j=j,
                 scenario=scenario, exact_j=exact_j(j, scenario), test_level=alpha, n_observations=NP_DAYS,
                 theoretical_power=np_power(exact_j(j, scenario), alpha))
            for j, scenario, alpha in product(J_GRID, SCENARIOS, ALPHAS)]


def window_members(setup, Y):
    """{arm: (directions (B, LENGTH, K), row divisors (B, LENGTH), increments (B, LENGTH))} at ALIGN_WINDOW."""
    rows, scale = rolling_rms_rows(Y, setup.fit_mean_square, floor=RMS_FLOOR)
    members, unit = {}, np.ones_like(scale)
    for arm, family, values, divisor in (("RAW_LR_JS", "LR_JS", Y, unit), ("RAW_LR_MEAN", "LR_MEAN", Y, unit),
                                         (RMS_ARM, "LR_JS", rows, scale)):
        theta = predictable_direction(values, ALIGN_WINDOW, **LR_FAMILIES[family])
        members[arm] = theta, divisor, gaussian_increments(values, theta)
    directions, increments = spatial_window(Y, ALIGN_WINDOW)
    radius = np.sqrt(np.mean(Y * Y, axis=-1))
    for arm in SPATIAL_ARMS:
        members[arm] = directions["MEAN" if arm == "SPATIAL_MEAN_GAUSS" else "JS"], radius, increments[arm]
    return members


def member_metrics(setup, member, delta, stratum):
    """(METRICS, paths) offline diagnostics of one member against the delivered raw shifts delta (paths, K)."""
    A, sigma = setup.fitted.whitener, VARIANCE_FACTOR[stratum] * setup.population.sigma
    directions, divisor, increments = member
    theta, shift = directions[:, ALIGN_DAY - 1], delta @ A.T
    error, norm, cosine, share = alignment(theta, shift, A @ sigma @ A.T).T
    zero = np.isnan(cosine)
    return np.stack([
        zero, cosine, np.where(zero, 0.0, cosine ** 2), share * retained_kl(A, sigma, delta.T), error,
        np.linalg.norm(theta, axis=1) / np.sqrt(norm) - 1.0, divisor[:, ALIGN_DAY - 1],
        increments[:, ALIGN_DAY - 1:].mean(axis=1)])


def diagnostic_cohort(setup, n):
    """({ALT cell: (METRICS, 2 signs, n)}, {identity cell: (batches, MEMBERS) largest path gaps}) on the ALT draws."""
    metrics, gaps = {}, {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        noise, loading = draws(setup, "ALT", bases)
        for j, (center, origin) in product(J_GRID, setup.centers.items()):
            X = {name: alternative(setup.population, noise, loading, j, name) for name in SCENARIOS}
            X[HALF_SHIFT] = alternative(setup.population, noise, loading, j / SCALE_FACTOR ** 2, "CLEAN")
            Y = {name: (rows - origin) @ setup.fitted.whitener.T for name, rows in X.items()}
            paths = {name: spatial_members(rows) for name, rows in Y.items()}
            for (identity, (left, right)), arm in product(IDENTITIES.items(), SPATIAL_ARMS):
                gap = np.abs(paths[left][arm] - paths[right][arm]).max(axis=(1, 2))
                gaps.setdefault((j, identity, center, arm), []).append(gap)
            for scenario in SCENARIOS:
                delta = signed_shift(setup.population, loading, j, scenario)
                for arm, member in window_members(setup, Y[scenario]).items():
                    values = member_metrics(setup, member, delta, SCENARIOS[scenario][0]).reshape(-1, 2, len(bases))
                    metrics.setdefault((j, scenario, center, arm), []).append(values)
    return {key: np.concatenate(values, axis=-1) for key, values in metrics.items()}, gaps


def diagnostic_rows(setup, metrics):
    """One offline row per ALT cell at ALIGN_WINDOW; amplitude errors are filled for the raw anchors only."""
    rows = []
    for (j, scenario, *key), values in metrics.items():
        cell, raw = dict(zip(METRICS, values)), key[1] in ANCHORS
        means = {name: float(value.mean()) for name, value in cell.items()}
        defined = cell["cosine"][cell["zero"] == 0.0]
        rows.append(dict(
            **labels(setup, key), j=j, scenario=scenario, exact_j=exact_j(j, scenario), window=ALIGN_WINDOW,
            day=ALIGN_DAY, n_base=values.shape[2], zero_fraction=means["zero"], cosine_paths=defined.size,
            cosine_nonzero=float(defined.mean()) if defined.size else math.nan,
            squared_cosine=means["squared_cosine"], projected_j=means["projected_j"],
            amplitude_target="RAW_FITTED_SHIFT" if raw else "NOT_INTERPRETABLE",
            amplitude_relative_error=means["amplitude_error"] if raw else math.nan,
            fitted_score_squared_error=means["squared_error"] if raw else math.nan, mean_row_divisor=means["divisor"],
            **{f"mean_increment_{name}": value
               for name, value in mean_interval(cell["increment"].mean(axis=0)).items()}))
    return rows


def identity_rows(setup, gaps):
    """One row per path identity and spatial member; an estimated center is expected to break both identities."""
    return [dict(**labels(setup, key), j=j, identity=identity, member=member, max_abs_gap=float(gap),
                 tolerance=IDENTITY_TOLERANCE, holds=bool(gap <= IDENTITY_TOLERANCE),
                 expected_to_hold=key[0] == "EXACT_CENTER")
            for (j, identity, *key), values in gaps.items() for member, gap in zip(MEMBERS, np.max(values, axis=0))]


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
    tables = dict(CALIBRATION=calibration_rows(setup, cuts), HOLD=risk, OUTCOMES=outcomes, FIT=fit_rows(setup),
                  COST=[dict(population=setup.name, **row) for row in cost_rows(ledger)])
    if setup.angular:
        metrics, gaps = diagnostic_cohort(setup, n_alt)
        tables.update(DIAGNOSTICS=diagnostic_rows(setup, metrics), CENTER_IDENTITIES=identity_rows(setup, gaps))
    return tables


def dev_rows(setup, cuts, hits):
    """One auditable row per DEV cell and working arm: its frozen composite cutoff and base-averaged capped loss."""
    rows = []
    for (j, scenario, *key), (days,) in hits.items():
        (record,), loss = cuts[tuple(key)], base_outcomes(days)["CAPPED_LOSS"]
        rows.append(dict(
            population=setup.name, K=setup.width, center=key[0], arm=key[1],
            dev_role="CANDIDATE" if key[1] in CANDIDATES else "ANCHOR", j=j, scenario=scenario,
            exact_j=exact_j(j, scenario),
            **{"n_dev_null" if name == "n_cal" else name: value for name, value in record.items()}, n_base=len(loss),
            **{f"capped_loss_{name}": value for name, value in mean_interval(loss).items()},
            **day_counts(endpoint(days)[0])))
    return rows


def rank_shortlist(rows):
    """DEV ranking of CANDIDATES by equal-cell mean capped loss; ties keep declared order, anchors are unranked."""
    cells = {}
    for row in rows:
        cells.setdefault(row["arm"], []).append(row)
    score = {arm: float(np.mean([row["capped_loss_estimate"] for row in group])) for arm, group in cells.items()}
    order, widths = sorted(CANDIDATES, key=score.get), sorted({row["K"] for row in rows})
    return [dict(scope="_".join(f"K{width}" for width in widths), scope_complete=widths == sorted(DIMENSIONS), arm=arm,
                 dev_role=group[0]["dev_role"], n_cells=len(group), mean_capped_loss=score[arm],
                 minus_raw_lr_js=score[arm] - score["RAW_LR_JS"],
                 rank=order.index(arm) + 1 if arm in order else math.nan,
                 tied=arm in order and sum(score[other] == score[arm] for other in order) > 1,
                 cutoffs_attainable=all(row["attainable"] for row in group), status="DEV_ONLY")
            for arm, group in cells.items()]


def run_dev(setup, n_dev_null, n_dev_alt):
    """{table: rows} of one setup from DEV cohorts in the working center mode only, without any oracle."""
    setup, ledger, cuts = replace(setup, centers={"FIT_CENTER": setup.centers["FIT_CENTER"]}), [], {}
    maxima = null_cohort(setup, "DEV_NULL", n_dev_null, lambda key, path: path_maxima(path), ledger)
    for key in dict.fromkeys(name[1:] for name in maxima):
        records = calibrate({stratum: maxima[(stratum, *key)] for stratum in STRATA})
        cuts[key] = [record for record in records
                     if (record["calibration"], record["nominal_alpha"]) == ("COMPOSITE", DEV_ALPHA)]
    hits = alt_cohort(setup, n_dev_alt, cuts, ledger, "DEV_ALT")
    print(f"{setup.name} K={setup.width}: DEV done", file=sys.stderr, flush=True)
    return dict(DEV=dev_rows(setup, cuts, hits), FIT=fit_rows(setup),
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


def angular_design(mode, seed, namespace, populations, dimensions, sizes):
    """Design metadata of one angular-mode run: the C1 entries plus normalization, diagnostics and the DEV contract."""
    meta, dev = design(seed, namespace, populations, dimensions, sizes), mode == MODES[2]
    meta.update(
        stage="IA_C3_ANGULAR_DEV" if dev else "IA_C3_GAUSSIAN_ANGULAR", mode=mode,
        size_profile="PILOT" if sizes == dict(DEV_SIZES if dev else SIZES) else "CUSTOM",
        codes=dict(role=ANGULAR_ROLES, stream=STREAMS), centers_scored=CENTERS[:1] if dev else CENTERS,
        arms=dict(meta["arms"], RAW_RMS_JS="RAW_LR_JS KERNEL ON ROWS DIVIDED BY THEIR PREDICTABLE RMS",
                  spatial=SPATIAL_ARMS, spatial_direction="EARLIER SPATIAL ROWS ONLY, NO RADIAL CAP"),
        normalization=dict(
            rms=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED",
                     initial="FIT MEAN OF ||Y||^2 / K ABOUT THE FIT CENTER, THE SAME IN BOTH CENTER MODES"),
            spatial="SQRT(K) Y / ||Y||, WITH ZERO ROWS KEPT AT ZERO",
            access="NO TRUTH, CHANGE CLOCK OR CURRENT RADIUS IN ANY PREDICTOR"),
        local_information=dict(
            ratio={str(K): local_information_ratio(K) for K in dimensions},
            meaning="LOCAL SPATIAL-TO-RAW FISHER RATIO FOR N(DELTA, I) ROWS ABOUT THE POPULATION CENTER; NEITHER A "
                    "FITTED-FRAME KL NOR A DETECTION OUTCOME"),
        selection=dict(
            mode=MODES[2], run_here=dev, cohorts=ANGULAR_ROLES[-2:], candidates=CANDIDATES, anchors=ANCHORS,
            alpha=DEV_ALPHA, cutoff="MAXIMUM OF PER-STRATUM DEV_NULL CUTOFFS", center=CENTERS[0],
            score="EQUAL-CELL MEAN OF PER-BASE CAPPED LOSS OVER K, J AND SCENARIO", ties="DECLARED CANDIDATE ORDER",
            fit="SAME FROZEN FIT MAP AS AN ANGULAR RUN WITH THIS SEED AND NAMESPACE",
            role="RANKS ARMS FOR A LATER STRESS STAGE ONLY; FINAL CUTOFFS COME FROM CAL AND RISKS FROM HOLD"),
        timing="PER KERNEL, POOLED OVER SCORED CENTER MODES, WITH ONE SPATIAL_BANK SUITE FOR THE FOUR SPATIAL ARMS; "
               "SIMULATION, WHITENING AND OFFLINE DIAGNOSTICS EXCLUDED",
        not_run=("HEAVY_TAIL_STRESS", "COORDINATE_SCALE", "CHANNEL_BANK", "COVARIANCE_DIRECTION"))
    if dev:
        return {name: value for name, value in meta.items()
                if name not in ("calibration", "oracle", "uncertainty", "np_reference")}
    return dict(meta, diagnostics=dict(
        window=ALIGN_WINDOW, day=ALIGN_DAY, cohort="ALT DRAWS, OFFLINE ONLY",
        projected_j="0.5 (T' A D)^2 / (T' A S A' T) FOR THE DIRECTION T, FIT MAP A, DELIVERED SHIFT D AND POST-ONSET "
                    "COVARIANCE S; ZERO IF T = 0 AND BLIND TO ITS SIGN; FOR NORMALIZED ARMS IT RATES THE DIRECTION, "
                    "NOT THE ACCUMULATED STATISTIC",
        cosine="EUCLIDEAN IN FITTED COORDINATES OVER NONZERO DIRECTIONS; SQUARED COSINE COUNTS ZERO DIRECTIONS AS 0",
        amplitude="RAW_LR ARMS ONLY, AGAINST THE DELIVERED SHIFT IN FITTED COORDINATES, CENTER ERROR NOT REMOVED",
        mean_increment=f"SAMPLE MEAN OVER DAYS {ALIGN_DAY}..{LENGTH}, NOT A GAUSSIAN GAIN; INTERVAL OVER BASES",
        mean_row_divisor="AT THE ANCHOR DAY: 1 FOR RAW_LR, ROLLING RMS FOR RAW_RMS_JS, ||Y|| / SQRT(K) FOR SPATIAL",
        identities=dict(IDENTITIES), identity_tolerance=IDENTITY_TOLERANCE, identity_members=MEMBERS,
        identity_scope="EXPECTED AT THE EXACT CENTER ONLY; THE FIT CENTER ROWS RECORD THE FAILURE"))


def main(argv=None):
    """Command-line entry point: run the requested cells and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="Gaussian scale-control pilot.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=MODES, default=MODES[0],
                        help="angular adds normalized arms and offline diagnostics; angular-dev runs DEV cohorts only")
    parser.add_argument("--dimension", type=int, nargs="+", choices=DIMENSIONS, default=list(DIMENSIONS))
    parser.add_argument("--population", nargs="+", choices=POPULATIONS, help="default both; angular-dev is FACTOR only")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--namespace", type=int, help="default is distinct for the angular modes")
    for name in (*SIZES, *DEV_SIZES):
        parser.add_argument(f"--{name.replace('_', '-')}", type=int)
    args = parser.parse_args(argv)
    control, dev = args.mode == MODES[0], args.mode == MODES[2]
    profile = DEV_SIZES if dev else SIZES
    given = {name: getattr(args, name) for name in (*SIZES, *DEV_SIZES) if getattr(args, name) is not None}
    sizes = {name: given.get(name, default) for name, default in profile.items()}
    namespace = (NAMESPACE if control else ANGULAR_NAMESPACE) if args.namespace is None else args.namespace
    dimensions = tuple(dict.fromkeys(args.dimension))
    populations = tuple(dict.fromkeys(args.population or (("FACTOR",) if dev else POPULATIONS)))
    if (args.output.exists() or args.seed < 0 or namespace < 1 or namespace == M2_NAMESPACE
            or min(sizes.values()) < 1):
        parser.error("need a new output directory, seed >= 0, a positive non-M2 namespace and positive counts")
    if not given.keys() <= profile.keys() or (dev and populations != ("FACTOR",)):
        parser.error("size flags must belong to the mode, and angular-dev takes the FACTOR population only")
    args.output.mkdir(parents=True)
    setups = (make_setup(args.seed, namespace, name, width, not control)
              for width, name in product(dimensions, populations))
    runs = [(run_dev if dev else run_setup)(setup, **sizes) for setup in setups]
    tables = {table: [row for run in runs for row in run[table]] for table in runs[0]}
    extra = {"SHORTLIST": rank_shortlist(tables["DEV"])} if dev else {"NP_REFERENCE": np_rows()}
    for table, rows in {**tables, **extra}.items():
        save_fair_csv(pd.DataFrame(rows), args.output / f"{table}.csv")
    describe = design if control else partial(angular_design, args.mode)
    metadata = json.dumps(describe(args.seed, namespace, populations, dimensions, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
