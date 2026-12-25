"""IA-day T0 panel: LR-JS on canonical rows against frozen-FIT AR(1) residuals, for a data-drift mean target at K20.

Source: x_t = phi x_{t-1} + sqrt(1 - phi^2) A e_t with A A' = Sigma, so every phi keeps the marginal covariance Sigma.
Order: volatility makes e_t, then the INNOVATION shift, then the AR recursion, then the OBSERVED shift.
Volatility never reads a shift or the AR state. Rows before day 1 are burned in and never shown to a method.
Residuals: v_t - phi_hat v_{t-1} with phi_hat and both whiteners frozen on clean FIT; no onset enters and none resets.
Null: each (noise, phi, arm) has its own CAL cutoff from shift-free paths of the same source; HOLD and ALT reuse it.
J: exact Gaussian path KL per day under Gaussian innovations, a Gaussian reference under GARCH-t7.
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

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    K20, STRONG_J, CanonicalFit, Observed, apply_method, describe, generator, make_source, read_only, root_seed)
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate
from experiments.ia_day_tail_transport import CONVENTIONS, DYNAMICS, GARCH_T7, GAUSSIAN, MEANING, hit_days, latent_rows
from experiments.ia_day_tail_transport import World as LatentWorld
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LR_FAMILIES, ONSET, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import FIT_DAYS, fit_map, unit_targets
from experiments.pca_scale_invariant_run import KERNELS, SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, AR_BURN, STRATUM = 2026122521, 64, "CLEAN"
NOISES, COEFFICIENTS = (GAUSSIAN, GARCH_T7), (0.0, 0.1, 0.3)
RAW, RESIDUAL = ARMS = ("UNRESIDUALIZED", "AR_RESIDUALIZED")
INNOVATION, OBSERVED = TARGETS = ("INNOVATION_MEAN_SHIFT", "OBSERVED_MEAN_SHIFT")
CONTRAST = "AR_RESIDUALIZED_MINUS_UNRESIDUALIZED"


@dataclass(frozen=True)
class World(LatentWorld):
    """Factor source whose latent coordinates share one AR(1) coefficient over one named innovation process."""
    phi: float


def innovations(seed, width, background, role, bases, days):
    """(B, AR_BURN + days, K) read-only unit-variance innovations; phi, target and sign are absent from the key."""
    return read_only(np.stack([
        latent_rows(background, AR_BURN + days, width, generator(seed, width, role, "NOISE", base))[0]
        for base in bases]))


def raw_paths(population, phi, innovation, target=None, delta=None):
    """(B, days, K) raw rows after AR_BURN; delta (B, K) enters from ONSET inside or after the AR recursion."""
    if not abs(phi) < 1.0 or target not in (None, *TARGETS):
        raise ValueError(f"need |phi| < 1 and a declared target, got {phi}, {target}")
    gain = math.sqrt(1.0 - phi * phi)
    rows = gain * population.returns(innovation)
    if target == INNOVATION:
        rows[:, AR_BURN + ONSET - 1:] += gain * delta[:, None]
    for day in range(1, rows.shape[1]):
        rows[:, day] += phi * rows[:, day - 1]
    rows = rows[:, AR_BURN:]
    if target == OBSERVED:
        rows[:, ONSET - 1:] += delta[:, None]
    return rows


def reference_information(phi, j):
    """{target: (onset day, each later day)} Gaussian path KL per day of a shift declared at J = j."""
    return {INNOVATION: (j, j), OBSERVED: (j / (1.0 - phi * phi), j * (1.0 - phi) / (1.0 + phi))}


def make_worlds(seed, width):
    """{(background, phi): World} on one population; each has its own clean FIT and phi shares the innovations."""
    population, worlds = make_source(seed, width).population, {}
    for background in NOISES:
        innovation = innovations(seed, width, background, "FIT", (0,), FIT_DAYS)
        for phi in COEFFICIENTS:
            panel = raw_paths(population, phi, innovation)[0]
            center, scale = panel.mean(axis=0), panel.std(axis=0)
            fit = CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale)))
            worlds[background, phi] = World(seed, width, population, fit, background, phi)
    return MappingProxyType(worlds)


def lag_one(rows):
    """Pooled no-intercept lag-one coefficient of (days, K) rows."""
    return float(np.sum(rows[1:] * rows[:-1]) / np.sum(rows[:-1] ** 2))


def ar_residuals(rows, phi):
    """(B, H, K) rows_t - phi rows_{t-1}; day 1 has no earlier row and is rows_1 scaled by sqrt(1 - phi^2)."""
    return np.concatenate([math.sqrt(1.0 - phi * phi) * rows[:, :1], rows[:, 1:] - phi * rows[:, :-1]], axis=1)


@dataclass(frozen=True)
class Operators:
    """Coefficient and one whitener per arm, all frozen on one canonical FIT."""
    fit: CanonicalFit
    phi: float
    whiteners: MappingProxyType

    def transform(self, arm, rows):
        """(B, H, K) whitened rows or whitened residuals of canonical rows; row t reads days up to t only."""
        return (ar_residuals(rows, self.phi) if arm == RESIDUAL else rows) @ self.whiteners[arm].T

    def path(self, arm, rows, fit):
        """(B, H) LR-JS path of one arm; partial(path, arm) is a design method of (rows, fit)."""
        if fit is not self.fit:
            raise ValueError("operators were fitted on another FIT")
        return KERNELS["RAW_LR_JS"](self.transform(arm, rows))


def fit_operators(fit):
    """Operators of one FIT: pooled coefficient in whitened units, then the whitener of the FIT residuals."""
    static = fit_map(fit.rows).whitener
    phi = lag_one(fit.rows @ static.T)
    residual = fit_map(ar_residuals(fit.rows[None], phi)[0, 1:]).whitener
    return Operators(fit, phi, MappingProxyType({RAW: read_only(static), RESIDUAL: read_only(residual)}))


def score(operators, observed, role, ledger):
    """{arm: (paths, LENGTH) path} of both arms on the same observed rows."""
    paths = {}
    for arm in ARMS:
        with timed(ledger, observed.rows.shape[2], role, arm, len(observed.rows)):
            paths[arm] = apply_method(partial(operators.path, arm), observed)
    return paths


def observe(world, innovation, target=None, delta=None):
    """Observed canonical rows of one world; no target gives its null."""
    rows = world.fit.canonical(raw_paths(world.population, world.phi, innovation, target, delta))
    return Observed(read_only(rows), world.fit)


def null_cohort(world, operators, role, n, reduce, ledger):
    """{arm: reduce(arm, path), bases last} on shift-free paths that keep the AR and volatility of the world."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        innovation = innovations(world.seed, world.width, world.background, role, bases, LENGTH)
        for arm, path in score(operators, observe(world, innovation), role, ledger).items():
            parts.setdefault(arm, []).append(reduce(arm, path))
    return joined(parts)


def alt_cohort(world, operators, n, cuts, ledger):
    """{(target, arm): hit days (alphas, 2 signs, n)}; both targets and signs share innovations and directions."""
    hits, root = {}, root_seed(world.seed, world.width, "ALT", "TARGET")
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        innovation = innovations(world.seed, world.width, world.background, "ALT", bases, LENGTH)
        delta = math.sqrt(STRONG_J) * unit_targets(root, world.population, "RESIDUAL", bases)
        paired, signed = np.concatenate([innovation, innovation]), np.concatenate([delta, -delta])
        for target in TARGETS:
            for arm, path in score(operators, observe(world, paired, target, signed), "ALT", ledger).items():
                hits.setdefault((target, arm), []).append(hit_days(cuts, arm, path).reshape(-1, 2, len(bases)))
    return joined(hits)


def fit_row(world, operators):
    """FIT diagnostics of one world: coefficient error and in-sample lag-one dependence left in each arm."""
    left = {f"{arm.lower()}_fit_lag_one": lag_one(operators.transform(arm, world.fit.rows[None])[0]) for arm in ARMS}
    return dict(innovation=CONVENTIONS[world.background], ar_estimate=operators.phi,
                ar_error=operators.phi - world.phi, **left, n_fit_days=FIT_DAYS, access=TRUTH_ACCESS)


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha with the CAL exceedances of its own cutoff."""
    return [dict(arm=arm, **record, cal_events=quiet_risk(cal[arm], record["cutoff"])[0])
            for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per arm and alpha: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for arm, records in cuts.items():
        for record, days in zip(records, hold[arm]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                arm=arm, **{name: record[name] for name in CUT}, n_hold=n, events=events, risk=events / n,
                wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def outcome_rows(world, cuts, hits, risk):
    """One ALT row per target, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"]): row["risk"] for row in risk}, []
    information = reference_information(world.phi, STRONG_J)
    for (target, arm), blocks in hits.items():
        for record, days in zip(cuts[arm], blocks):
            category, loss = endpoint(days)
            useful, (onset_j, later_j) = category == "USEFUL", information[target]
            rows.append(dict(
                target=target, arm=arm, **{name: record[name] for name in CUT}, declared_j=STRONG_J,
                path_j_onset_day=onset_j, path_j_later_day=later_j, j_meaning=MEANING[world.background],
                hold_risk=null[arm, record["nominal_alpha"]], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def effects(hits, target, m):
    """{arm or CONTRAST: {outcome: (n,) values}} at one alpha, signs averaged before any difference."""
    raw, residual = (base_outcomes(hits[target, arm][m]) for arm in ARMS)
    return {RAW: raw, RESIDUAL: residual, CONTRAST: {name: residual[name] - raw[name] for name in raw}}


def paired_rows(cuts, hits, risk):
    """Per-base residualized-minus-unresidualized differences within one world, beside both HOLD risks."""
    null = {(row["arm"], row["nominal_alpha"]): row["risk"] for row in risk}
    return [dict(
        target=target, contrast=CONTRAST, nominal_alpha=record["nominal_alpha"], attainable=record["attainable"],
        outcome=outcome, n_base=len(values), **mean_interval(values),
        **{f"{arm.lower()}_hold_risk": null[arm, record["nominal_alpha"]] for arm in ARMS},
        comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY")
        for target, (m, record) in product(TARGETS, enumerate(cuts[RAW]))
        for outcome, values in effects(hits, target, m)[CONTRAST].items()]


def dependence_rows(cuts, hits):
    """Per-base phi-minus-zero-AR differences at one innovation process, for each arm and for CONTRAST."""
    rows = []
    for (background, phi), target in product(hits, TARGETS):
        if phi == 0.0:
            continue
        for m, record in enumerate(cuts[background, phi][RAW]):
            own, control = (effects(hits[background, value], target, m) for value in (phi, 0.0))
            rows += [dict(
                **tag((background, phi)), reference_ar_coefficient=0.0, target=target, effect=effect,
                nominal_alpha=record["nominal_alpha"], attainable=record["attainable"], outcome=outcome,
                n_base=len(values), **mean_interval(values - control[effect][outcome]),
                comparison="SAME_INNOVATIONS_AND_DECLARED_J_CUTOFF_FIT_RISK_AND_PATH_J_MAY_DIFFER",
                status="EXPLORATORY")
                for effect, group in own.items() for outcome, values in group.items()]
    return rows


def tag(key):
    """Identity columns of one world."""
    return dict(background=key[0], ar_coefficient=key[1])


def run_panel(worlds, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per aggregate table; CALIBRATION covers every world before any HOLD or ALT draw."""
    operators = {key: fit_operators(world.fit) for key, world in worlds.items()}
    ledgers = {key: [] for key in worlds}

    def export(table, rows_of):
        save(table, [dict(**tag(key), **row) for key in worlds for row in rows_of(key)])

    export("FITS", lambda key: [fit_row(worlds[key], operators[key])])
    cal = {key: null_cohort(world, operators[key], "CAL", n_cal, lambda arm, path: path_maxima(path), ledgers[key])
           for key, world in worlds.items()}
    cuts = {key: MappingProxyType({arm: calibrate({STRATUM: cal[key][arm]}) for arm in ARMS}) for key in worlds}
    export("CALIBRATION", lambda key: calibration_rows(cuts[key], cal[key]))
    hold = {key: null_cohort(world, operators[key], "HOLD", n_hold, partial(hit_days, cuts[key]), ledgers[key])
            for key, world in worlds.items()}
    risk = {key: hold_rows(cuts[key], hold[key]) for key in worlds}
    export("HOLD", lambda key: risk[key])
    hits = {key: alt_cohort(world, operators[key], n_alt, cuts[key], ledgers[key]) for key, world in worlds.items()}
    export("OUTCOMES", lambda key: outcome_rows(worlds[key], cuts[key], hits[key], risk[key]))
    export("PAIRED", lambda key: paired_rows(cuts[key], hits[key], risk[key]))
    save("DEPENDENCE", dependence_rows(cuts, hits))
    export("COST", lambda key: cost_rows(ledgers[key]))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before CAL."""
    base = describe(seed, ())
    return dict(
        stage="IA_DAY_T0_AR_DEPENDENCE", status="EXPLORATORY_PILOT", seed=seed, namespace=base["namespace"],
        key=base["key"], codes=base["codes"], width=K20, sizes=dict(sizes), batch_paths=BATCH_PATHS,
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", numpy=np.__version__,
        data=dict(
            source="SYNTHETIC_ONLY", dataset=None, population=base["data"]["population"],
            ar_coefficients=COEFFICIENTS, ar_burn=AR_BURN, stationary="UNIT LATENT VARIANCE FOR EVERY COEFFICIENT",
            innovations={name: CONVENTIONS[name] for name in NOISES},
            garch={name: DYNAMICS[name] for name in NOISES},
            coupling="COEFFICIENTS SHARE INNOVATIONS AND DIRECTIONS WITHIN A BACKGROUND, FIT INCLUDED"),
        targets=dict(
            base["target"], kind="DATA_DRIFT_MEAN", declared_j=STRONG_J,
            INNOVATION_MEAN_SHIFT="SQRT(1 - PHI^2) DELTA AFTER VOLATILITY, BEFORE THE RECURSION; THE MEAN RAMPS UP",
            OBSERVED_MEAN_SHIFT="DELTA AFTER THE RECURSION; RESIDUAL MEAN DELTA AT ONSET, THEN (1 - PHI) DELTA",
            path_j={name: {str(phi): reference_information(phi, STRONG_J)[name] for phi in COEFFICIENTS}
                    for name in TARGETS},
            j_meaning={name: MEANING[name] for name in NOISES}),
        fit=dict(base["fit"], coefficient="ONE POOLED LAG-ONE COEFFICIENT IN FIT-WHITENED UNITS, FROZEN"),
        arms=dict(
            UNRESIDUALIZED="FIT-WHITENED CANONICAL ROWS",
            AR_RESIDUALIZED="ROW MINUS COEFFICIENT TIMES THE PREVIOUS ROW, WHITENED ON FIT RESIDUALS",
            first_residual="DAY 1 SCALED BY SQRT(1 - PHI_HAT^2); NO EARLIER ROW IS USED AND NO ONSET RESETS IT"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            alphas=base["calibration"]["alphas"], rule="STRICT CUTOFF OF CAL EPOCH MAXIMA",
            scope="ONE CUTOFF PER BACKGROUND, COEFFICIENT AND ARM FROM SHIFT-FREE PATHS OF THAT SAME SOURCE",
            validity="EMPIRICAL; NO ROW SYMMETRY OR CONDITIONAL GAUSSIAN VALIDITY IS ASSUMED",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            unit="INDEPENDENT KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95", alt="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FIT PER WORLD AND THE CUTOFFS"),
        not_run=("K97", "WEAK_J", "SCALE_NUISANCE", "RMS_NORMALIZER", "PER_COORDINATE_AR", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day AR(1) dependence panel at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_panel(make_worlds(args.seed, K20), save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
