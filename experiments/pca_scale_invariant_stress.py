"""IA-C5 stress of the DEV-frozen spatial arm: GARCH-t7, block bootstrap and a coordinate scale control."""
import argparse
import json
import math
import sys
from dataclasses import dataclass
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import mean_interval
from experiments.audit_shape_transport import GARCH_ALPHA, GARCH_BETA
from experiments.pca_info_direction import SCORE_START, gaussian_increments, page_path, predictable_direction
from experiments.pca_info_direction_run import (
    ALPHAS, BATCH_PATHS, DIMENSIONS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, WINDOWS, base_outcomes, cost_rows,
    path_maxima, timed)
from experiments.pca_info_direction_transfer import (
    BLOCK_DAYS, FIT_DAYS, SCALE_FACTOR, STRATA, SUPPORT, VARIANCE_FACTOR, calibrate, deliver, first_hits, fit_map,
    latent_path, make_population, make_setup, noise_paths, retained_kl, unit_targets)
from experiments.pca_info_direction_transfer import Setup as TransferSetup
from experiments.pca_scale_invariant import RMS_WINDOW, rolling_rms_rows, spatial_rows
from experiments.pca_scale_invariant_run import (
    J_GRID, KERNELS, RMS_ARM, RMS_FLOOR, SCENARIOS, SIZES, calibration_rows, fit_rows, labels, outcome_rows,
    risk_rows, rms_lr)
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import NU

SEED, NAMESPACE = 20261227, 0x5354
BACKGROUNDS = ("GARCH_T7", "BLOCK_BOOT_T7", "GAUSSIAN")
ROOTS = ("FRAME", *BACKGROUNDS)
RAW_ARM, FROZEN_ARM, PHYSICAL_ARM = "RAW_LR_JS", "SPATIAL_JS_GAUSS", "PHYSICAL_RMS_JS"
CENTER, MATCHED = "FIT_CENTER", "J_MATCHED_OTHER_RAW_SHIFT"
RENAMED = {"j": "reference_j", "center_error_j": "center_error_reference_j"}


@dataclass(frozen=True)
class Stress(TransferSetup):
    """One background, its frozen FIT normalizations and the raw coordinates hit by the scale step."""
    fit_mean_square: float
    coordinate_mean_square: np.ndarray
    physical_whitener: np.ndarray
    scaled: np.ndarray
    name = "FACTOR"
    angular = True

    @property
    def width(self):
        """Number of raw coordinates, all of them scored."""
        return len(self.scaled)

    @property
    def coordinate(self):
        """Whether the scale step hits a strict subset of the raw coordinates."""
        return not self.scaled.all()

    @property
    def arms(self):
        """Arms scored on this background, the raw reference first."""
        return (RAW_ARM, FROZEN_ARM, RMS_ARM, PHYSICAL_ARM) if self.coordinate else (RAW_ARM, FROZEN_ARM)

    @property
    def grid(self):
        """Reference J values of this background."""
        return J_GRID[1:] if self.coordinate else J_GRID


def root_seed(seed, width, stream):
    """128-bit root drawn in the reserved namespace; the keyed M2 generators take it as their seed."""
    words = np.random.SeedSequence([seed, NAMESPACE], spawn_key=(width, ROOTS.index(stream))).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def coordinate_rms_rows(residual, mean_square):
    """Centered rows (B, H, K) over per-coordinate RMS of RMS_WINDOW strictly earlier rows, FIT-padded and floored."""
    B, H, K = residual.shape
    flat = residual.transpose(0, 2, 1).reshape(B * K, H, 1)
    rows = rolling_rms_rows(flat, np.tile(mean_square, B), floor=RMS_FLOOR)[0]
    return rows.reshape(B, K, H).transpose(0, 2, 1)


def make_stress(seed, background, width):
    """Setup of one background: shared factor frame, one independent FIT and, for the bootstrap, one centered donor."""
    root = root_seed(seed, width, background)
    population = make_population(root_seed(seed, width, "FRAME"), width)
    base = make_setup(root, background, population, {}, ())
    panel = population.returns(latent_path(root, background, "FIT", 0, FIT_DAYS, width)) - base.fitted.center
    whitened, mean_square = panel @ base.fitted.whitener.T, np.mean(panel * panel, axis=0)
    scaled, physical = np.ones(width, dtype=bool), None
    if background == "GAUSSIAN":
        scaled = np.arange(width) < width // 4
        physical = fit_map(coordinate_rms_rows(panel[None], mean_square)[0]).whitener
    return Stress(**vars(base), fit_mean_square=float(np.mean(whitened * whitened)),
                  coordinate_mean_square=mean_square, physical_whitener=physical, scaled=scaled)


def observed(setup, noise, stratum, delta=None):
    """Raw paths with the scale step on the scaled coordinates only, then the unscaled shift delta (B, K) added."""
    rows = np.where(setup.scaled, deliver(noise, stratum), noise)
    return deliver(rows, "CLEAN", delta)


def full_j(setup, delta, stratum):
    """(B,) J of raw shifts (B, K) under the full covariance D Sigma D, exact for Gaussian noise; D = I when CLEAN."""
    scale = np.where(setup.scaled, math.sqrt(VARIANCE_FACTOR[stratum]), 1.0)
    return retained_kl(np.eye(setup.width), scale[:, None] * setup.population.sigma * scale, delta.T)


def signed_shifts(setup, bases, j, scenario):
    """(2B, K) raw shifts, plus then minus; the coordinate SNR_FIXED slot rescales each base to full J = j."""
    delta = math.sqrt(j) * unit_targets(setup.seed, setup.population, "RESIDUAL", bases)
    if scenario == "SNR_FIXED":
        matched = np.sqrt(j / full_j(setup, delta, "SCALE_X2"))[:, None] if setup.coordinate else SCALE_FACTOR
        delta = matched * delta
    return np.concatenate([delta, -delta])


def spatial_js(Y):
    """(B, LENGTH) joint Page maximum over WINDOWS of the frozen arm alone on FIT-whitened rows."""
    Z = spatial_rows(Y)
    return np.maximum.reduce([
        page_path(gaussian_increments(Z, predictable_direction(Z, window, "JS"))) for window in WINDOWS])


def score(setup, X, cohort, ledger):
    """{(center, arm): (B, LENGTH) path} from raw rows and frozen FIT quantities only."""
    residual, paths = X - setup.fitted.center, {}
    kernels = {RAW_ARM: KERNELS[RAW_ARM], FROZEN_ARM: spatial_js, RMS_ARM: partial(rms_lr, setup.fit_mean_square),
               PHYSICAL_ARM: KERNELS[RAW_ARM]}
    for arm in setup.arms:
        with timed(ledger, setup.width, cohort, arm, len(X)):
            if arm == PHYSICAL_ARM:
                Y = coordinate_rms_rows(residual, setup.coordinate_mean_square) @ setup.physical_whitener.T
            else:
                Y = residual @ setup.fitted.whitener.T
            paths[CENTER, arm] = kernels[arm](Y)
    return paths


def null_cohort(setup, role, n, reduce, ledger):
    """{(stratum, center, arm): reduce(key, path), bases last}; both strata share every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        noise = noise_paths(setup, role, range(start, min(start + BATCH_PATHS, n)))
        for stratum in STRATA:
            for key, path in score(setup, observed(setup, noise, stratum), role, ledger).items():
                parts.setdefault((stratum, *key), []).append(reduce(key, path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def alt_cohort(setup, n, cuts, ledger):
    """{(j, scenario, center, arm): hit days (cuts, 2 signs, n)}; every cell shares noise, supports and cutoffs."""
    hits = {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        noise = np.concatenate([noise_paths(setup, "ALT", bases)] * 2)
        for j, scenario in product(setup.grid, SCENARIOS):
            X = observed(setup, noise, SCENARIOS[scenario][0], signed_shifts(setup, bases, j, scenario))
            for key, path in score(setup, X, "ALT", ledger).items():
                days = first_hits(path, cuts[key]).reshape(-1, 2, len(bases))
                hits.setdefault((j, scenario, *key), []).append(days)
    return {key: np.concatenate(values, axis=-1) for key, values in hits.items()}


def paired_rows(setup, cuts, hits):
    """Per-base differences from the raw arm on shared bases, signs averaged first, at a common nominal alpha."""
    rows = []
    for (j, scenario, *key), cell in hits.items():
        if key[1] == RAW_ARM:
            continue
        for record, days, raw in zip(cuts[tuple(key)], cell, hits[j, scenario, CENTER, RAW_ARM]):
            reference = base_outcomes(raw)
            rows += [dict(**labels(setup, key), calibration=record["calibration"],
                          nominal_alpha=record["nominal_alpha"], j=j, scenario=scenario, minus=RAW_ARM,
                          outcome=outcome, n_base=len(values), **mean_interval(values - reference[outcome]),
                          status="DESCRIPTIVE_NO_SELECTION")
                     for outcome, values in base_outcomes(days).items()]
    return rows


def population_j_rows(setup, n):
    """One row per J and scenario: range over the n ALT supports of the full J, apart from every detector outcome."""
    rows = []
    for j, scenario in product(setup.grid, SCENARIOS):
        clean, delta = (signed_shifts(setup, range(n), j, name)[:n] for name in ("CLEAN", scenario))
        full = full_j(setup, delta, SCENARIOS[scenario][0])
        gain = np.linalg.norm(delta, axis=1) / np.linalg.norm(clean, axis=1)
        rows.append(dict(
            population=setup.name, K=setup.width, j=j, scenario=scenario, n_supports=n,
            meaning="EXACT_GAUSSIAN_KL" if setup.background == "GAUSSIAN" else "GAUSSIAN_REFERENCE_ONLY",
            covariance="SIGMA" if scenario == "CLEAN" else "D_SIGMA_D",
            **{f"{name}_{stat}": float(getattr(values, stat)()) for name, values in (("full_j", full), ("gain", gain))
               for stat in ("mean", "min", "max")}))
    return rows


def tagged(setup, rows):
    """Reporting rows with background, scale rule and reference-J names; the common-scale exact_j column is dropped."""
    rule, out = "FIRST_QUARTER_COORDINATES_X2" if setup.coordinate else "ALL_COORDINATES_X2", []
    for source in rows:
        row = {RENAMED.get(name, name): value for name, value in source.items() if name != "exact_j"}
        if setup.coordinate and row.get("scenario") == "SNR_FIXED":
            row["scenario"] = MATCHED
        if row.get("arm") == PHYSICAL_ARM:
            row["whitening"] = "FIT_LEDOIT_WOLF_ON_RMS_NORMALIZED_ROWS"
        out.append(dict(background=setup.background, scale_rule=rule, **row))
    return out


def run_stress(setup, n_cal, n_hold, n_alt):
    """{table: rows} of one background: CAL cutoffs frozen first, then HOLD risk and ALT outcomes on new bases."""
    ledger = []
    cal = null_cohort(setup, "CAL", n_cal, lambda key, path: path_maxima(path), ledger)
    cuts = {(CENTER, arm): calibrate({stratum: cal[stratum, CENTER, arm] for stratum in STRATA}) for arm in setup.arms}
    hold = null_cohort(setup, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]), ledger)
    risk, hits = risk_rows(setup, cuts, hold), alt_cohort(setup, n_alt, cuts, ledger)
    tables = dict(CALIBRATION=calibration_rows(setup, cuts), HOLD=risk, OUTCOMES=outcome_rows(setup, cuts, hits, risk),
                  PAIRED=paired_rows(setup, cuts, hits), POPULATION_J=population_j_rows(setup, n_alt),
                  FIT=fit_rows(setup), COST=cost_rows(ledger))
    print(f"{setup.background} K={setup.width}: done", file=sys.stderr, flush=True)
    return {table: tagged(setup, rows) for table, rows in tables.items()}


def design(seed, width, backgrounds, sizes):
    """Deterministic design metadata of one run; wall times stay in COST.csv."""
    return dict(
        stage="IA_C5_STRESS_TRANSFER", seed=seed, namespace=NAMESPACE, dimension=width, backgrounds=backgrounds,
        sizes=sizes, size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__,
        selection="SPATIAL_JS_GAUSS FROZEN BY C3 DEV; NOTHING IS SELECTED FROM THIS HOLD OR ALT",
        key="ROOT = SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(K, STREAM)), 4 UINT32 WORDS; M2 KEYS UNDER EACH ROOT",
        codes=dict(stream=ROOTS),
        data=dict(source="SYNTHETIC_ONLY", dataset=None, population="M2 FACTOR SPECTRUM, ONE SHARED FRAME",
                  GARCH_T7="INDEPENDENT GARCH(1,1)-T7 PER LATENT COORDINATE",
                  BLOCK_BOOT_T7="WHOLE-VECTOR CIRCULAR BLOCKS OF ONE CENTERED COMMON-VOLATILITY GARCH-T7 DONOR",
                  GAUSSIAN="IID, COORDINATE SCALE CONTROL ONLY", garch_alpha=GARCH_ALPHA, garch_beta=GARCH_BETA, nu=NU,
                  block_days=BLOCK_DAYS, donor_days=FIT_DAYS),
        fit=dict(days=FIT_DAYS, draws=1, updates=False, center="FIT COLUMN MEANS", covariance="LEDOIT_WOLF",
                 intervals="CONDITIONAL ON THE SINGLE FIT AND, FOR THE BOOTSTRAP, ON THE SINGLE DONOR"),
        shift=dict(j=J_GRID, coordinate_j=J_GRID[1:], support=SUPPORT, target="RANDOM RESIDUAL EIGENVECTORS",
                   reference="J IS SET UNDER THE CLEAN GAUSSIAN COVARIANCE; A REFERENCE ONLY UNDER BOTH STRESSES"),
        scale=dict(factor=SCALE_FACTOR, start=ONSET, strata=STRATA, common="ALL RAW COORDINATES",
                   coordinate=f"FIRST {width // 4} RAW COORDINATES AFTER MIXING, SHIFT ADDED UNSCALED"),
        scenarios=dict(CLEAN="NO SCALE", RAW_FIXED="SCALED NOISE, UNCHANGED RAW SHIFT", SNR_FIXED="NOISE AND SHIFT X2",
                       **{MATCHED: "COORDINATE CONTROL ONLY: A DIFFERENT RAW SHIFT, RESCALED PER BASE TO FULL J = j "
                                   "WITH THE TRUE D SIGMA D; SIMULATION ONLY"}),
        population_j="FULL J UNDER D SIGMA D IN POPULATION_J ONLY; IT MAY EXCEED j AND IS NOT A DETECTOR OUTCOME",
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   useful_loss="DAY - 125", hit="FIRST_STRICT_GT", onset_reset=False),
        arms=dict(windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY", reference=RAW_ARM, frozen=FROZEN_ARM,
                  coordinate_only=dict(
                      RAW_RMS_JS="RAW KERNEL ON WHITENED ROWS OVER THEIR LAGGED GLOBAL RMS",
                      PHYSICAL_RMS_JS="RAW KERNEL AFTER LAGGED PER-COORDINATE RMS, WHITENER REFIT ON FIT ROWS "
                                      "NORMALIZED ALIKE ABOUT THE SAME FIT CENTER"),
                  rms=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, initial="FIT MEAN SQUARE")),
        calibration=dict(alphas=ALPHAS, CLEAN="CLEAN CAL CUTOFF", COMPOSITE="MAXIMUM OF PER-STRATUM CAL CUTOFFS",
                         rule="STRICT_CUTOFF_OF_CAL_EPOCH_MAXIMA", unattainable="INFINITE_ALL_MISS"),
        uncertainty=dict(hold="WILSON 95", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
                         paired="ARM MINUS RAW_LR_JS PER BASE AT A COMMON NOMINAL ALPHA, NOT AT MATCHED RISK"),
        guarantee="NONE: NO SYMMETRY OR EVIDENCE CLAIM AT THE FITTED CENTER OR UNDER THE BOOTSTRAP",
        timing="PROJECTION, NORMALIZATION AND KERNEL PER ARM; SIMULATION EXCLUDED")


def main(argv=None):
    """Command-line entry point: run the requested backgrounds and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="IA-C5 stress transfer of the DEV-frozen spatial arm.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--background", nargs="+", choices=BACKGROUNDS, default=list(BACKGROUNDS),
                        help="GAUSSIAN is the coordinate-scale control")
    parser.add_argument("--dimension", type=int, choices=DIMENSIONS, default=DIMENSIONS[-1])
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1:
        parser.error("need a new output directory, a non-negative seed and positive counts")
    backgrounds = tuple(dict.fromkeys(args.background))
    args.output.mkdir(parents=True)
    runs = [run_stress(make_stress(args.seed, name, args.dimension), **sizes) for name in backgrounds]
    for table in runs[0]:
        save_fair_csv(pd.DataFrame([row for run in runs for row in run[table]]), args.output / f"{table}.csv")
    metadata = json.dumps(design(args.seed, args.dimension, backgrounds, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
