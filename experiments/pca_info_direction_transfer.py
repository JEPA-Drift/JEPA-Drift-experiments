"""IA-M2 location transfer on a synthetic factor spectrum: whitened full PCA against residual PCA without PC1.

Reading limits:
- Data are synthetic. BLOCK_BOOT_T7 resamples one centred synthetic donor: bases are independent conditional on that
  donor and replicate no native series.
- J is an exact Gaussian KL per day on GAUSSIAN only, given Sigma when CLEAN and given 4 Sigma after the scale step;
  elsewhere it is a Gaussian reference that sets the raw shift.
- Fitted scores feed a working LR; sums of squared fitted coordinates are never reported as a population KL.
- One FIT draw per background is shared by every arm: cutoffs, risks and intervals are conditional on that FIT.
"""
import argparse
import json
import math
import sys
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import binding_stratum, endpoint, mean_interval
from experiments.audit_shape_transport import GARCH_ALPHA, GARCH_BETA
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import SCORE_START, gaussian_increments, page_path, predictable_direction
from experiments.pca_info_direction_run import (
    ALPHAS, BATCH_PATHS, DIMENSIONS, GAMMA, J_GRID, LENGTH, LOSS_CAP, LR_CONTROL, LR_FAMILIES, MASK_WINDOW, ONSET,
    REFERENCES, USEFUL_LAST, WINDOWS, base_outcomes, cost_rows, day_counts, make_world, path_maxima, strict_first_hit,
    timed)
from experiments.pca_info_online import masked_scan, online_masks
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import NU, Garch, garch_panel, gaussian_latent
from jepadrift.stats.covariance import eigh_desc, ledoit_wolf
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE = 20261225, 0x4D32
BACKGROUNDS = ("GAUSSIAN", "GARCH_T7", "BLOCK_BOOT_T7")
ROLES = ("FRAME", "TARGET", "FIT", "DONOR", "CAL", "HOLD", "ALT")
STRATA, SCALE_FACTOR = ("CLEAN", "SCALE_X2"), 2.0
VARIANCE_FACTOR = {"CLEAN": 1.0, "SCALE_X2": SCALE_FACTOR ** 2}
TARGETS, SUPPORT = ("MARKET", "RESIDUAL"), 8
TARGET_J = {"GAUSSIAN": J_GRID, "GARCH_T7": J_GRID[:1], "BLOCK_BOOT_T7": J_GRID[:1]}
GEOMETRIES = {"FULL_PCA": slice(None), "RESIDUAL_PCA": slice(1, None)}
MARKET_EIGENVALUE, FLOOR, AMPLITUDE, DECAY = 30.0, 0.3, 3.0, 10.0
FIT_DAYS, BLOCK_DAYS, HUBER_C = 4096, 16, 1.345
PREFIXES, ALIGN_WINDOW, ALIGN_DAY = (1, 2, 4, 8, 16, 32, 64), 64, 190
FAMILIES = tuple(arm for arm in LR_FAMILIES if arm != LR_CONTROL)
HUBER = "HUBER_FULL_MIX"
MIXTURES = (*REFERENCES, "FULL_MIX", HUBER)
ALIGNMENT = ("fitted_score_squared_error", "projected_shift_squared_norm", "cosine_fitted_scores",
             "direction_kl_fraction")


@dataclass(frozen=True)
class Population:
    """Orthonormal eigenvectors (columns), decreasing eigenvalues and covariance of the zero-mean raw returns."""
    vectors: np.ndarray
    values: np.ndarray
    sigma: np.ndarray

    def returns(self, latent):
        """Raw returns of unit-variance uncorrelated latent rows (..., N)."""
        return (latent * np.sqrt(self.values)) @ self.vectors.T


@dataclass(frozen=True)
class Fit:
    """Frozen FIT centre, Ledoit-Wolf eigenvectors and whitening map (K, N), and moments of the clipped FIT scores."""
    center: np.ndarray
    vectors: np.ndarray
    whitener: np.ndarray
    shrinkage: float
    huber_mean: np.ndarray
    huber_sd: np.ndarray


@dataclass(frozen=True)
class Setup:
    """One background: fixed population and FIT, M1 cost worlds per geometry, donor (None unless bootstrapped), arms."""
    seed: int
    background: str
    population: Population
    fitted: Fit
    worlds: dict
    donor: np.ndarray
    families: tuple


def generator(seed, background, role, base=0):
    """Generator of one keyed stream; the second entropy word separates every M2 stream from the M1 streams."""
    key = (0 if background is None else BACKGROUNDS.index(background) + 1, ROLES.index(role) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def make_population(seed, width):
    """Spectrum 30, then 0.3 + 3 exp(-k / 10); the market eigenvector is 1 / sqrt(N) and the frame is shared."""
    values = np.append(MARKET_EIGENVALUE, FLOOR + AMPLITUDE * np.exp(-np.arange(width - 1) / DECAY))
    normal = generator(seed, None, "FRAME").standard_normal((width, width - 1))
    Q, R = np.linalg.qr(np.column_stack([np.full(width, 1.0 / math.sqrt(width)), normal]))
    vectors = Q * np.sign(np.diag(R))
    return Population(vectors, values, (vectors * values) @ vectors.T)


def fit_map(rows):
    """Fit of one FIT panel: column means, Ledoit-Wolf whitening by decreasing eigenvalue, clipped-score moments."""
    center, (sigma, shrinkage) = rows.mean(axis=0), ledoit_wolf(rows)
    values, vectors = eigh_desc(sigma)
    whitener = (vectors / np.sqrt(values)).T
    clipped = np.clip((rows - center) @ whitener.T, -HUBER_C, HUBER_C)
    return Fit(center, vectors, whitener, shrinkage, clipped.mean(axis=0), clipped.std(axis=0))


def block_resample(donor, days, rng):
    """Whole-vector circular block bootstrap (days, N) of the donor rows with fixed BLOCK_DAYS blocks."""
    starts = rng.integers(len(donor), size=-(-days // BLOCK_DAYS))
    return donor[(starts[:, None] + np.arange(BLOCK_DAYS)).ravel()[:days] % len(donor)]


def latent_path(seed, background, role, base, days, width, donor=None):
    """(days, width) unit-variance uncorrelated latent rows, or a resample of the donor when one is given."""
    rng = generator(seed, background, role, base)
    if donor is not None:
        return block_resample(donor, days, rng)
    if background == "GAUSSIAN":
        return gaussian_latent(days, width, rng)
    if background == "GARCH_T7":
        process = Garch(rng, width, 1, GARCH_ALPHA, GARCH_BETA)
        return np.stack([process.draw()[0] for _ in range(days)])
    return garch_panel(days, width, GARCH_ALPHA, GARCH_BETA, NU, rng)


def make_setup(seed, background, population, worlds, families):
    """Setup of one background; the bootstrap donor is independent of FIT and centred by its own column means."""
    width, donor = len(population.values), None
    fitted = fit_map(population.returns(latent_path(seed, background, "FIT", 0, FIT_DAYS, width)))
    if background == "BLOCK_BOOT_T7":
        panel = latent_path(seed, background, "DONOR", 0, FIT_DAYS, width)
        donor = panel - panel.mean(axis=0)
    return Setup(seed, background, population, fitted, worlds, donor, families)


def noise_paths(setup, role, bases):
    """(B, LENGTH, N) raw null returns of independent keyed bases."""
    width = len(setup.population.values)
    return setup.population.returns(np.stack([
        latent_path(setup.seed, setup.background, role, base, LENGTH, width, setup.donor) for base in bases]))


def unit_targets(seed, population, target, bases):
    """(B, N) raw shifts with 0.5 d' Sigma^-1 d = 1; RESIDUAL loads SUPPORT random residual eigenvectors per base."""
    loading = np.zeros((len(bases), len(population.values)))
    if target == "MARKET":
        loading[:, 0] = 1.0
    else:
        for row, base in zip(loading, bases):
            rng = generator(seed, None, "TARGET", base)
            support = 1 + rng.choice(len(row) - 1, SUPPORT, replace=False)
            row[support] = rng.choice((-1.0, 1.0), SUPPORT) / math.sqrt(SUPPORT)
    return math.sqrt(2.0) * population.returns(loading)


def deliver(noise, stratum, delta=None):
    """Raw paths, scaled about their zero mean from ONSET under SCALE_X2, then shifted by the unscaled delta (B, N)."""
    rows = noise.copy()
    if stratum == "SCALE_X2":
        rows[:, ONSET - 1:] *= SCALE_FACTOR
    if delta is not None:
        rows[:, ONSET - 1:] += delta[:, None]
    return rows


def retained_kl(A, sigma, delta):
    """(m,) exact Gaussian KL 0.5 (A d)' (A Sigma A')^-1 (A d) of raw shifts delta (N, m), diagonal or not."""
    shift = A @ delta
    return 0.5 * np.sum(shift * np.linalg.solve(A @ sigma @ A.T, shift), axis=0)


def mixture_scan(world, Y, mask=None):
    """(B, LENGTH) M1 mixture path with candidate starts from SCORE_START, zero before; no mask keeps every axis."""
    burn = SCORE_START - 1
    active = np.ones(Y.shape, dtype=bool) if mask is None else mask
    return np.pad(masked_scan(Y[:, burn:], active[:, burn:], world.s2)[0], ((0, 0), (burn, 0)))


def family_score(world, Y, family):
    """(joint Page maximum over WINDOWS, ALIGN_WINDOW direction at ALIGN_DAY) of one M1 direction family."""
    spec, paths = LR_FAMILIES[family], []
    options = dict(spec, cost=world.cost) if spec["estimator"] == "INFO" else spec
    for window in WINDOWS:
        theta = predictable_direction(Y, window, **options)
        paths.append(page_path(gaussian_increments(Y, theta)))
        if window == ALIGN_WINDOW:
            anchor = theta[:, ALIGN_DAY - 1].copy()
    return np.maximum.reduce(paths), anchor


def score(setup, X, cohort, ledger):
    """({(geometry, arm): path}, {(geometry, family): direction}) from raw paths and frozen FIT quantities only."""
    fitted, paths, anchors = setup.fitted, {}, {}
    z = (X - fitted.center) @ fitted.whitener.T
    robust = (np.clip(z, -HUBER_C, HUBER_C) - fitted.huber_mean) / fitted.huber_sd
    for geometry, axes in GEOMETRIES.items():
        world, Y = setup.worlds[geometry], np.ascontiguousarray(z[..., axes])
        for arm, order in zip(REFERENCES, ("INFO", "PREFIX")):
            with timed(ledger, world.K, cohort, arm, len(X)):
                paths[geometry, arm] = mixture_scan(world, Y, online_masks(Y, MASK_WINDOW, world.cost, order))
        with timed(ledger, world.K, cohort, "FULL_MIX", len(X)):
            paths[geometry, "FULL_MIX"] = mixture_scan(world, Y)
        with timed(ledger, world.K, cohort, HUBER, len(X)):
            paths[geometry, HUBER] = mixture_scan(world, robust[..., axes])
        for family in setup.families:
            with timed(ledger, world.K, cohort, family, len(X)):
                paths[geometry, family], anchors[geometry, family] = family_score(world, Y, family)
    return paths, anchors


def null_cohort(setup, role, n, reduce, ledger):
    """{(stratum, geometry, arm): reduce(key, path), bases last}; both strata share every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        noise = noise_paths(setup, role, range(start, min(start + BATCH_PATHS, n)))
        for stratum in STRATA:
            for key, path in score(setup, deliver(noise, stratum), role, ledger)[0].items():
                parts.setdefault((stratum, *key), []).append(reduce(key, path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def calibrate(maxima):
    """Cut records of one arm from {stratum: CAL maxima}: the CLEAN cutoff and the maximum of the stratum cutoffs."""
    records = []
    for alpha in ALPHAS:
        fitted = {stratum: strict_cutoff(maxima[stratum], alpha) for stratum in STRATA}
        per, rank, n = {s: cutoff for s, (cutoff, _) in fitted.items()}, fitted["CLEAN"][1], len(maxima["CLEAN"])
        for calibration, binding in (("CLEAN", "CLEAN"), ("COMPOSITE", binding_stratum(per)[0])):
            records.append(dict(calibration=calibration, nominal_alpha=alpha, cutoff=per[binding],
                                binding_stratum=binding, n_cal=n, rank_k=rank, attainable=rank <= n,
                                **{f"cutoff_{s.lower()}": cutoff for s, cutoff in per.items()}))
    return records


def first_hits(path, records):
    """(cut records, B) first strict hit days of one arm."""
    return np.stack([strict_first_hit(path, record["cutoff"]) for record in records])


def alignment(theta, shift, sigma):
    """(B, ALIGNMENT) errors of directions theta against projected shifts (B, K), sigma = A Sigma A'.

    The first three are Euclidean in fitted scores; the last is the share of the retained Gaussian KL kept by the
    one-dimensional statistic theta'y, which is scale free in sigma. A zero theta has no cosine and share 0.
    """
    energy, norm, dot = (np.sum(a * b, axis=1) for a, b in ((theta, theta), (shift, shift), (theta, shift)))
    used = energy > 0.0
    cosine, share = np.full(len(theta), np.nan), np.zeros(len(theta))
    np.divide(dot, np.sqrt(energy * norm), out=cosine, where=used)
    full = np.sum(shift * np.linalg.solve(sigma, shift.T).T, axis=1)
    np.divide(dot ** 2, np.sum((theta @ sigma) * theta, axis=1) * full, out=share, where=used)
    return np.stack([np.sum((theta - shift) ** 2, axis=1), norm, cosine, share], axis=1)


def cells(background):
    """(target, J) cells of one background; stresses keep the weak J only."""
    return tuple(product(TARGETS, TARGET_J[background]))


def alt_cohort(setup, n, cuts, ledger):
    """({(target, j, stratum, geometry, arm): hit days (cuts, 2 signs, n)}, {(..., family): alignment (2n, 4)}).

    One noise base serves both signs and every target, J, stratum and geometry, so cells are dependent on each other.
    """
    hits, aligned = {}, {}
    whitener, sigma = setup.fitted.whitener, setup.population.sigma
    projected = {geometry: whitener[axes] @ sigma @ whitener[axes].T for geometry, axes in GEOMETRIES.items()}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        noise = np.concatenate([noise_paths(setup, "ALT", bases)] * 2)
        for (target, j), stratum in product(cells(setup.background), STRATA):
            delta = math.sqrt(j) * unit_targets(setup.seed, setup.population, target, bases)
            signed = np.concatenate([delta, -delta])
            paths, anchors = score(setup, deliver(noise, stratum, signed), "ALT", ledger)
            for key, path in paths.items():
                days = first_hits(path, cuts[key]).reshape(-1, 2, len(bases))
                hits.setdefault((target, j, stratum, *key), []).append(days)
            for (geometry, family), theta in anchors.items():
                values = alignment(theta, signed @ whitener[GEOMETRIES[geometry]].T, projected[geometry])
                aligned.setdefault((target, j, stratum, geometry, family), []).append(values)
    return ({key: np.concatenate(values, axis=-1) for key, values in hits.items()},
            {key: np.concatenate(values) for key, values in aligned.items()})


def kl_meaning(background, stratum):
    """How to read a Gaussian KL column; SCALE_X2 conditions on the known post-scale covariance 4 Sigma."""
    covariance = "SIGMA" if stratum == "CLEAN" else "4_SIGMA"
    return f"{'EXACT_GAUSSIAN_KL' if background == 'GAUSSIAN' else 'GAUSSIAN_REFERENCE_ONLY'}_GIVEN_{covariance}"


def covariance_rows(setup):
    """One row per geometry: population covariance of the fitted scores, FIT centre error and market capture."""
    rows, sigma, market = [], setup.population.sigma, setup.population.vectors[:, 0]
    for geometry, axes in GEOMETRIES.items():
        A, capture = setup.fitted.whitener[axes], (market @ setup.fitted.vectors[:, axes]) ** 2
        projected = A @ sigma @ A.T
        spread, variance = np.linalg.eigvalsh(projected), np.diag(projected)
        rows.append(dict(
            background=setup.background, geometry=geometry, K=len(A), kl_meaning=kl_meaning(setup.background, "CLEAN"),
            lw_shrinkage=setup.fitted.shrinkage, covariance_eigenvalue_min=float(spread[0]),
            covariance_eigenvalue_max=float(spread[-1]), axis_variance_min=float(variance.min()),
            axis_variance_max=float(variance.max()),
            max_abs_offdiagonal=float(np.abs(projected - np.diag(variance)).max()),
            first_axis_market_overlap=float(capture[0]), market_overlap=float(capture.sum()),
            center_error_kl=float(retained_kl(A, sigma, setup.fitted.center[:, None])[0])))
    return rows


def geometry_rows(setup, n):
    """Exact retained KL of fitted prefixes over the n ALT targets, with I / M(d, GAMMA) at the M1 evidence budget."""
    rows, population, fitted = [], setup.population, setup.fitted
    variance = np.sum((population.sigma @ fitted.vectors) * fitted.vectors, axis=0)
    for (geometry, axes), (target, j), stratum in product(GEOMETRIES.items(), cells(setup.background), STRATA):
        A, cost = fitted.whitener[axes], setup.worlds[geometry].cost
        delta = math.sqrt(j) * unit_targets(setup.seed, population, target, range(n)).T
        sigma, panel_kl = VARIANCE_FACTOR[stratum] * population.sigma, j / VARIANCE_FACTOR[stratum]
        for d in (*(d for d in PREFIXES if d < len(A)), len(A)):
            kl = retained_kl(A[:d], sigma, delta)
            rows.append(dict(
                background=setup.background, geometry=geometry, K=len(A), target=target, j=j, stratum=stratum,
                kl_meaning=kl_meaning(setup.background, stratum), d=d,
                variance_share=float(variance[axes][:d].sum() / variance.sum()), panel_kl=panel_kl,
                retained_kl_mean=float(kl.mean()), retained_kl_min=float(kl.min()), retained_kl_max=float(kl.max()),
                retained_fraction=float(kl.mean() / panel_kl), mixture_cost=float(cost[d - 1]),
                information_over_cost=float(kl.mean() / cost[d - 1]), n_targets=n))
    return rows


def labels(setup, key):
    """Identity columns of one (geometry, arm)."""
    geometry, arm = key
    return dict(background=setup.background, geometry=geometry, K=setup.worlds[geometry].K, arm=arm,
                role="DIRECTION_FAMILY" if arm in setup.families else "MIXTURE_CONTROL")


def risk_rows(setup, cuts, hold):
    """HOLD rows per arm, cut record and stratum with Wilson intervals; max_stratum_risk repeats the larger risk."""
    rows = []
    for key in cuts:
        for m, record in enumerate(cuts[key]):
            group = []
            for stratum in STRATA:
                days = hold[(stratum, *key)][m]
                events, n = int((days > 0).sum()), len(days)
                lower, upper = wilson(events, n)
                group.append(dict(**labels(setup, key), **record, stratum=stratum, n_hold=n, events=events,
                                  risk=events / n, wilson_lower=lower, wilson_upper=upper,
                                  **day_counts(endpoint(days)[0])))
            worst = max(row["risk"] for row in group)
            rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def contrasts(families):
    """Paired (arm, reference) keys: each family minus each mixture, and RESIDUAL_PCA minus FULL_PCA per arm."""
    within = [((g, family), (g, arm)) for g, family, arm in product(GEOMETRIES, families, MIXTURES)]
    return within + [(("RESIDUAL_PCA", arm), ("FULL_PCA", arm)) for arm in (*MIXTURES, *families)]


def power_rows(setup, cuts, hits, risk, geometry):
    """(POWER, PAIRED) rows with full-extent I, attained HOLD risk and capped loss apart; signs averaged per base."""
    attained = {(r["geometry"], r["arm"], r["calibration"], r["nominal_alpha"], r["stratum"]): r for r in risk}
    information = {(r["geometry"], r["target"], r["j"], r["stratum"]): r for r in geometry if r["d"] == r["K"]}
    power, paired = [], []
    for (target, j), stratum in product(cells(setup.background), STRATA):
        cell, base = dict(target=target, j=j, stratum=stratum), {}
        for key in cuts:
            full = information[(key[0], target, j, stratum)]
            for m, record in enumerate(cuts[key]):
                cut = {name: record[name] for name in ("calibration", "nominal_alpha", "cutoff")}
                null = attained[(*key, record["calibration"], record["nominal_alpha"], stratum)]
                days = hits[(target, j, stratum, *key)][m]
                category, loss = endpoint(days)
                useful, base[key, m] = category == "USEFUL", base_outcomes(days)
                power.append(dict(
                    **labels(setup, key), **cell, **cut, kl_meaning=full["kl_meaning"],
                    retained_kl=full["retained_kl_mean"], retained_fraction=full["retained_fraction"],
                    information_over_cost=full["information_over_cost"], hold_risk=null["risk"],
                    max_stratum_hold_risk=null["max_stratum_risk"], n_base=days.shape[1],
                    **{f"{outcome.lower()}_{name}": value for outcome, values in base[key, m].items()
                       for name, value in mean_interval(values).items()},
                    recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()), **day_counts(category),
                    mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
        for (key, other), (m, record) in product(contrasts(setup.families), enumerate(cuts["FULL_PCA", HUBER])):
            paired += [dict(background=setup.background, **cell, calibration=record["calibration"],
                            nominal_alpha=record["nominal_alpha"], geometry=key[0], arm=key[1],
                            reference_geometry=other[0], reference_arm=other[1], outcome=outcome, n_base=len(values),
                            **mean_interval(values - base[other, m][outcome]), status="EXPLORATORY")
                       for outcome, values in base[key, m].items()]
    return power, paired


def alignment_rows(setup, aligned):
    """Mean ALT direction diagnostics at ALIGN_DAY over both signs; cosine averages nonzero directions only."""
    rows = []
    for (target, j, stratum, *key), values in aligned.items():
        means = dict(zip(ALIGNMENT, values.mean(axis=0).tolist()))
        cosine = values[:, ALIGNMENT.index("cosine_fitted_scores")]
        defined = cosine[~np.isnan(cosine)]
        means["cosine_fitted_scores"] = float(defined.mean()) if defined.size else math.nan
        rows.append(dict(**labels(setup, key), target=target, j=j, stratum=stratum, window=ALIGN_WINDOW, day=ALIGN_DAY,
                         kl_meaning=kl_meaning(setup.background, stratum), n_paths=len(values), **means,
                         cosine_paths=defined.size))
    return rows


def run_background(setup, n_cal, n_hold, n_alt):
    """{table: rows} of one background: CAL cutoffs, then HOLD risk and ALT outcomes on disjoint streams."""
    ledger = []
    cal = null_cohort(setup, "CAL", n_cal, lambda key, path: path_maxima(path), ledger)
    cuts = {key: calibrate({stratum: cal[(stratum, *key)] for stratum in STRATA})
            for key in product(GEOMETRIES, (*MIXTURES, *setup.families))}
    hold = null_cohort(setup, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]), ledger)
    print(f"{setup.background}: CAL and HOLD done", file=sys.stderr, flush=True)
    hits, aligned = alt_cohort(setup, n_alt, cuts, ledger)
    print(f"{setup.background}: ALT done", file=sys.stderr, flush=True)
    risk, geometry = risk_rows(setup, cuts, hold), geometry_rows(setup, n_alt)
    power, paired = power_rows(setup, cuts, hits, risk, geometry)
    names = {world.K: name for name, world in setup.worlds.items()}
    cost = [dict(background=setup.background, geometry=names[row["K"]], **row) for row in cost_rows(ledger)]
    return dict(RISK=risk, POWER=power, PAIRED=paired, GEOMETRY=geometry, COVARIANCE=covariance_rows(setup),
                ALIGNMENT=alignment_rows(setup, aligned), COST=cost)


def design(seed, width, backgrounds, families, sizes):
    """Deterministic design metadata of one run; wall times stay in COST.csv."""
    return dict(
        stage="IA_M2_FACTOR_TRANSFER", seed=seed, dimension=width, backgrounds=backgrounds, sizes=sizes,
        numpy=np.__version__,
        families={family: dict(LR_FAMILIES[family]) for family in families},
        selection="FAMILY SUPPLIED BY THE CALLER FROM M1 DEV; NOT CHECKED HERE",
        key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(BACKGROUND, ROLE, BASE)), CODES FROM 1, 0 FOR SHARED STREAMS",
        codes=dict(namespace=NAMESPACE, background=BACKGROUNDS, role=ROLES, shared=("FRAME", "TARGET")),
        population=dict(source="SYNTHETIC_ONLY", mean=0.0, market_eigenvalue=MARKET_EIGENVALUE,
                        residual_eigenvalues="FLOOR + AMPLITUDE * EXP(-k / DECAY), k = 0..N-2", floor=FLOOR,
                        amplitude=AMPLITUDE, decay=DECAY, market_eigenvector="1 / SQRT(N)"),
        native=dict(status="NOT_RUN", D2="LOADER MATERIALIZES A THROUGH-2025 PANEL",
                    D3="AUTHENTICATED /vi2-fixture READ-ONLY MOUNT ABSENT"),
        background=dict(
            GAUSSIAN="IID", GARCH_T7="INDEPENDENT GARCH(1,1)-T7 PER LATENT COORDINATE",
            BLOCK_BOOT_T7="WHOLE-VECTOR CIRCULAR BLOCKS OF ONE CENTRED COMMON-VOLATILITY GARCH-T7 DONOR, INDEPENDENT "
                          "OF FIT; BASES INDEPENDENT CONDITIONAL ON THE DONOR; NO NATIVE REPLICATION",
            garch_alpha=GARCH_ALPHA, garch_beta=GARCH_BETA, nu=NU, block_days=BLOCK_DAYS, donor_days=FIT_DAYS),
        fit=dict(days=FIT_DAYS, draws=1, covariance="LEDOIT_WOLF", updates=False,
                 intervals="CONDITIONAL ON THE SINGLE FIT DRAW OF EACH BACKGROUND"),
        geometries=dict(FULL_PCA="ALL FITTED AXES", RESIDUAL_PCA="ALL FITTED AXES EXCEPT PC1"),
        targets=dict(j=TARGET_J, regimes=TARGETS, residual_support=SUPPORT, kind="LOCATION_ONLY",
                     signs="PLUS AND MINUS SHARE THE BASE", pairing="BASES SHARED ACROSS TARGETS, J AND STRATA"),
        strata=dict(names=STRATA, scale_factor=SCALE_FACTOR, start=ONSET, shift="ADDED AFTER SCALING"),
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP),
        scores=dict(mixtures=MIXTURES, mask_window=MASK_WINDOW, windows=WINDOWS, huber_c=HUBER_C,
                    huber="CLIPPED FITTED SCORES, FIXED FIT MEAN AND SD, FULL MIXTURE SCAN"),
        evidence=dict(gamma=GAMMA, role="FIXED_EVIDENCE_BUDGET_NOT_ATTAINED_RISK"),
        calibration=dict(alphas=ALPHAS, CLEAN="CLEAN CAL CUTOFF", COMPOSITE="MAXIMUM OF PER-STRATUM CAL CUTOFFS",
                         rule="STRICT_CUTOFF_OF_CAL_PATH_MAXIMA", unattainable="INFINITE_ALL_MISS"),
        alignment=dict(window=ALIGN_WINDOW, day=ALIGN_DAY, use="OFFLINE_ONLY"),
        not_run=("PRIOR_ONLY_EWMA_SCALE", "TWO_SIGN_ORACLE", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: run the requested backgrounds and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="IA-M2 location transfer on a synthetic factor spectrum.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--direction-family", nargs="+", choices=FAMILIES, required=True,
                        help="family or families selected on M1 DEV only")
    parser.add_argument("--background", nargs="+", choices=BACKGROUNDS, default=list(BACKGROUNDS),
                        help="subset of worlds; separate processes give the rows of one joint run, COST aside")
    parser.add_argument("--dimension", type=int, choices=DIMENSIONS, default=DIMENSIONS[-1])
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in (("--n-cal", 128), ("--n-hold", 256), ("--n-alt", 64)):
        parser.add_argument(name, type=int, default=default)
    args = parser.parse_args(argv)
    sizes = dict(n_cal=args.n_cal, n_hold=args.n_hold, n_alt=args.n_alt)
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1:
        parser.error("need a new output directory, a non-negative seed and positive counts")
    families, backgrounds = tuple(dict.fromkeys(args.direction_family)), tuple(dict.fromkeys(args.background))
    args.output.mkdir(parents=True)
    population = make_population(args.seed, args.dimension)
    worlds = {name: make_world(args.seed, len(range(args.dimension)[axes])) for name, axes in GEOMETRIES.items()}
    runs = [run_background(make_setup(args.seed, background, population, worlds, families), **sizes)
            for background in backgrounds]
    for name in runs[0]:
        save_fair_csv(pd.DataFrame([row for run in runs for row in run[name]]), args.output / f"{name}.csv")
    metadata = json.dumps(design(args.seed, args.dimension, backgrounds, families, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
