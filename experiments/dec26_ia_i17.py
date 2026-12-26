"""December 26 IA I17: centred observations against fitted AR innovations under the unchanged R1 scores at K20."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import ia_day_dependence as dependence
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i01 import labels as arm_labels
from experiments.dec26_ia_i01 import score_arms
from experiments.ia_day_attenuation import UNMATCHED, interval_columns
from experiments.ia_day_dependence import (
    AR_BURN, INNOVATION, OBSERVED, TARGETS, ar_residuals, innovations, lag_one, raw_paths, reference_information)
from experiments.ia_day_design import ALPHAS, K20, STRONG_J, CanonicalFit, describe, read_only, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import DYNAMIC, fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import GAUSSIAN
from experiments.ia_day_variance_score import ANCHOR, FORMULA, GEOMETRY, MEMORY, OPERATOR, VARIANCE, outcomes
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS, day_counts, path_maxima)
from experiments.pca_info_direction_transfer import FIT_DAYS, first_hits, unit_targets
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, COEFFICIENTS = 2026122617, (0.0, 0.3)
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
ORIGIN, STRATUM = "SYNTHETIC_ONLY", "CLEAN"
CENTRED, RESIDUAL = REPRESENTATIONS = ("CENTRED_OBSERVATION", "FITTED_RESIDUAL")
CELLS = tuple(product(REPRESENTATIONS, (ANCHOR, VARIANCE)))
CONTRASTS = MappingProxyType({
    **{f"FULL_MINUS_ANCHOR_ON_{rows}": {(rows, VARIANCE): 1, (rows, ANCHOR): -1} for rows in REPRESENTATIONS},
    **{f"RESIDUAL_MINUS_OBSERVED_AT_{arm}": {(RESIDUAL, arm): 1, (CENTRED, arm): -1} for arm in (ANCHOR, VARIANCE)},
    "FULL_MINUS_ANCHOR_RESIDUAL_MINUS_OBSERVED": {
        (RESIDUAL, VARIANCE): 1, (RESIDUAL, ANCHOR): -1, (CENTRED, VARIANCE): -1, (CENTRED, ANCHOR): 1}})


@dataclass(frozen=True)
class Frozen:
    """Observed FIT, estimated coefficient and one R1 operator per representation, all fixed before monitoring."""
    fit: CanonicalFit
    estimate: float
    operators: MappingProxyType

    def rows(self, representation, raw):
        """(B, H, K) raw rows, or their unscaled residuals in observed FIT units; day t reads days up to t only."""
        return raw if representation == CENTRED else ar_residuals(self.fit.canonical(raw), self.estimate)


def make_worlds(seed):
    """{phi: World} of the two Gaussian T0 worlds; they share the population and latent FIT innovations."""
    worlds = dependence.make_worlds(seed, K20)
    return MappingProxyType({phi: worlds[GAUSSIAN, phi] for phi in COEFFICIENTS})


def freeze(fit):
    """Frozen state of one clean canonical FIT; the generating coefficient is not an argument."""
    estimate = dependence.fit_operators(fit).phi
    rows = ar_residuals(fit.rows[None], estimate)[0, 1:]
    scale = np.sqrt(np.mean(rows * rows, axis=0))
    residual = CanonicalFit(*map(read_only, (rows / scale, np.zeros(len(scale)), scale)))
    return Frozen(fit, estimate, MappingProxyType({CENTRED: fit_operators(fit), RESIDUAL: fit_operators(residual)}))


def score(frozen, raw, role):
    """{(representation, arm): (paths, LENGTH) path} of the unchanged R1 arms from raw rows and frozen FIT state."""
    return {(name, arm): path for name, operators in frozen.operators.items() for arm, path in score_arms(
        operators, frozen.rows(name, raw), None, role, [], diagonal=False, oracle=False)[0].items()}


def draws(worlds, role, n):
    """Yield (bases, innovations) in bounded batches; one draw serves every phi, target, sign and arm."""
    world, size = next(iter(worlds.values())), batch_size(role)
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        yield bases, innovations(world.seed, world.width, world.background, role, bases, LENGTH)


def signed_shifts(world, bases):
    """(2B, K) keyed raw residual shifts, plus then minus; the same for every phi and target."""
    root = root_seed(world.seed, world.width, "ALT", "TARGET")
    delta = math.sqrt(STRONG_J) * unit_targets(root, world.population, "RESIDUAL", bases)
    return np.concatenate([delta, -delta])


def null_cohort(worlds, frozen, role, n, reduce):
    """{(phi, representation, arm): reduce(key, path), bases last} of shift-free paths; no path is retained."""
    parts = {}
    for _, innovation in draws(worlds, role, n):
        for phi, world in worlds.items():
            for cell, path in score(frozen[phi], raw_paths(world.population, phi, innovation), role).items():
                parts.setdefault((phi, *cell), []).append(reduce((phi, *cell), path))
    return joined(parts)


def alt_cohort(worlds, frozen, n, cuts):
    """{(phi, target, representation, arm): first-hit days (alphas, 2 signs, n)} on shared latent bases."""
    parts = {}
    for bases, innovation in draws(worlds, "ALT", n):
        paired = np.concatenate([innovation, innovation])
        for (phi, world), target in product(worlds.items(), TARGETS):
            raw = raw_paths(world.population, phi, paired, target, signed_shifts(world, bases))
            for cell, path in score(frozen[phi], raw, "ALT").items():
                days = first_hits(path, cuts[(phi, *cell)]).reshape(-1, 2, len(bases))
                parts.setdefault((phi, target, *cell), []).append(days)
    return joined(parts)


def labels(phi, representation, arm):
    """Identity columns of one world, representation and score."""
    return dict(
        ar_coefficient=phi, representation=representation, arm=arm, background=GAUSSIAN, stratum=STRATUM, source=ORIGIN)


def fit_rows(frozen):
    """One FIT row per phi and representation: coefficient, scales, RMS initialization and G0 lag-one left."""
    rows = []
    for phi, item in frozen.items():
        for name, operators in item.operators.items():
            fit, fitted = operators.fit, operators.fitted[GEOMETRY]
            spans = dict(fit_scale=fit.scale, fit_center=fit.center, rms_initial=operators.initial[DYNAMIC])
            rows.append(dict(
                ar_coefficient=phi, representation=name, ar_estimate=item.estimate,
                coefficient_used=0.0 if name == CENTRED else item.estimate, ar_error=item.estimate - phi,
                ar_error_access=TRUTH_ACCESS, fit_units="RAW_RETURN" if name == CENTRED else "OBSERVED_FIT_SCALE",
                n_fit_rows=len(fit.rows), **{
                    f"{column}_{stat}": float(reduce(values)) for column, values in spans.items()
                    for stat, reduce in dict(min=np.min, median=np.median, max=np.max).items()},
                g0_shrinkage=float(fitted.shrinkage), fit_lag_one=lag_one(fit.rows @ fitted.whitener.T)))
    return rows


def information_rows():
    """One offline row per phi and target: exact Gaussian path KL of the same raw shift under the generating law."""
    rows = []
    for phi in COEFFICIENTS:
        information = reference_information(phi, STRONG_J)
        for target, (onset, later) in information.items():
            rows.append(dict(
                ar_coefficient=phi, target=target, zero_phi_j_of_raw_shift=STRONG_J, onset_day_path_kl=onset,
                later_day_path_kl=later, useful_window_path_kl=onset + (USEFUL_LAST - ONSET) * later,
                equal_across_targets=information[INNOVATION] == information[OBSERVED],
                use="OFFLINE_DIAGNOSTIC_ONLY", access=TRUTH_ACCESS))
    return rows


def calibration_rows(cuts, cal):
    """One CAL row per phi, representation, arm and alpha with the CAL maxima strictly above its cutoff."""
    return [dict(**labels(*key), **{name: record[name] for name in (*CUT, "n_cal", "rank_k")},
                 cal_events=quiet_risk(cal[key], record["cutoff"])[0])
            for key, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per phi, representation, arm and alpha: attained epoch risk, Wilson bounds and hit classes."""
    rows = []
    for key, records in cuts.items():
        for record, days in zip(records, hold[key]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                **labels(*key), **{name: record[name] for name in CUT}, n_hold=n, events=events, risk=events / n,
                wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def attained(risk):
    """{(phi, representation, arm, alpha): HOLD row}."""
    return {(row["ar_coefficient"], row["representation"], row["arm"], row["nominal_alpha"]): row for row in risk}


def outcome_rows(cuts, hits, risk):
    """One ALT row per phi, target, representation, arm and alpha beside its HOLD risk; signs averaged first."""
    null, rows = attained(risk), []
    for (phi, target, *cell), blocks in hits.items():
        for record, days in zip(cuts[(phi, *cell)], blocks):
            held = null[(phi, *cell, record["nominal_alpha"])]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                target=target, **labels(phi, *cell), **{name: record[name] for name in CUT}, hold_risk=held["risk"],
                hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **interval_columns({name.lower(): values for name, values in outcomes(days).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def formula(weights):
    """Signed text of one contrast."""
    return " ".join(f"{weight:+d}*{'/'.join(cell)}" for cell, weight in weights.items())


def paired_rows(cuts, hits, risk):
    """Per-base contrasts within one phi and target at a common nominal alpha, beside all four HOLD risks."""
    null, rows = attained(risk), []
    for phi, target, (m, alpha) in product(COEFFICIENTS, TARGETS, enumerate(ALPHAS)):
        base = {cell: outcomes(hits[(phi, target, *cell)][m]) for cell in CELLS}
        risks = {f"{'_'.join(cell).lower()}_hold_risk": null[(phi, *cell, alpha)]["risk"] for cell in CELLS}
        attainable = all(cuts[(phi, *cell)][m]["attainable"] for cell in CELLS)
        for (contrast, weights), outcome in product(CONTRASTS.items(), base[CELLS[0]]):
            values = sum(weight * base[cell][outcome] for cell, weight in weights.items())
            rows.append(dict(
                ar_coefficient=phi, target=target, contrast=contrast, formula=formula(weights), nominal_alpha=alpha,
                attainable=attainable, outcome=outcome, n_base=len(values), **mean_interval(values), **risks,
                comparison=UNMATCHED, status="EXPLORATORY"))
    return rows


def run_study(seed, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as tables complete: every cutoff before HOLD and every HOLD risk before ALT."""
    worlds = make_worlds(seed)
    frozen = {phi: freeze(world.fit) for phi, world in worlds.items()}
    save("FIT", fit_rows(frozen))
    save("INFORMATION", information_rows())
    cal = null_cohort(worlds, frozen, "CAL", n_cal, lambda key, path: path_maxima(path))
    cuts = MappingProxyType({key: calibrate({STRATUM: maxima}) for key, maxima in cal.items()})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = null_cohort(worlds, frozen, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits = alt_cohort(worlds, frozen, n_alt, cuts)
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    base, roles = describe(seed, ()), ("FRAME", "FIT", "CAL", "HOLD", "ALT")
    return dict(
        stage="IA_DEC26_I17_OBSERVATION_BY_FITTED_INNOVATION", status="EXPLORATORY_PILOT", seed=seed, width=K20,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__,
        hypothesis=dict(
            null="NO MEAN SHIFT IN THE SAME AR(1) SOURCE", alternative="A LASTING MEAN SHIFT FROM DAY 126",
            question="DOES A FITTED RESIDUAL CHANGE THE LOSS OF EITHER R1 SCORE, OR THE FULL-MINUS-ANCHOR EFFECT?",
            control="PHI 0: BOTH TARGETS COINCIDE AND THE TRUE RESIDUAL IS THE OBSERVATION"),
        data=dict(
            source=ORIGIN, background=GAUSSIAN, stratum=STRATUM, population=base["data"]["population"],
            ar_coefficients=COEFFICIENTS, ar_burn=AR_BURN,
            recursion="X_T = PHI X_(T-1) + SQRT(1 - PHI^2) A E_T WITH A A' = SIGMA AND E_T IID N(0, I)",
            marginal="EVERY PHI HAS THE SAME THEORETICAL MARGINAL NULL COVARIANCE SIGMA"),
        keys=dict(
            rule=base["key"], namespace=base["namespace"], codes=base["codes"],
            noise_roots={role: str(root_seed(seed, K20, role, "NOISE")) for role in roles},
            target_root=str(root_seed(seed, K20, "ALT", "TARGET")),
            pairing="PHI, TARGET, SIGN, REPRESENTATION AND ARM ARE ABSENT FROM EVERY KEY AND SHARE EACH BASE"),
        fit=dict(
            days=FIT_DAYS, draws="ONE CLEAN FIT PER PHI ON ONE SHARED INNOVATION PANEL",
            coefficient="POOLED NO-INTERCEPT LAG-ONE COEFFICIENT OF THE G0-WHITENED CANONICAL FIT, FROZEN",
            access="NO MONITOR READS THE GENERATING COEFFICIENT; FIT.CSV REPORTS THE ESTIMATION ERROR OFFLINE"),
        representations={
            CENTRED: "RAW X; M0 AND D0 ARE THE FIT MEAN AND SD",
            RESIDUAL: "V_T - PHI_HAT V_(T-1) WITH V = (X - M0) / D0; ITS OWN M0 IS 0 AND ITS D0 THE FIT RESIDUAL RMS"},
        residual=dict(
            first_day="SQRT(1 - PHI_HAT^2) V_1, EXCLUDED FROM FIT", reset="NONE", reestimation="NONE",
            scaling="THE FROZEN RESIDUAL RMS IS APPLIED ONCE, INSIDE THE R1 SCORE"),
        operator=dict(
            name=OPERATOR, geometry=GEOMETRY, rms_window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, memory=MEMORY,
            state="STRICTLY EARLIER ROWS OF THE SAME REPRESENTATION, RMS FIT-PADDED",
            source="dec26_ia_i01.score_arms WITH DIAGONAL AND ORACLE OFF AND NO LAW"),
        formula={name: rule for name, rule in FORMULA.items() if name != "oracle"},
        arms={arm: arm_labels(arm) for arm in (ANCHOR, VARIANCE)},
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        targets=dict(
            first_shift_day=ONSET, raw_shift="SQRT(J) TIMES A KEYED RESIDUAL UNIT TARGET, BOTH SIGNS", j=STRONG_J,
            OBSERVED_MEAN_SHIFT="DELTA ADDED AFTER THE RECURSION; THE OBSERVED MEAN IS A STEP",
            INNOVATION_MEAN_SHIFT="SQRT(1 - PHI^2) DELTA BEFORE THE RECURSION; THE OBSERVED MEAN RAMPS",
            information="EXACT GAUSSIAN PATH KL, OFFLINE; THE TARGETS ARE NOT EQUAL-J AT NONZERO PHI"),
        clock=dict(
            base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False,
            loss=f"DAY - {ONSET - 1} ON DAYS {ONSET}..{USEFUL_LAST}, ELSE {LOSS_CAP}"),
        calibration=dict(
            alphas=ALPHAS, rule="CUTOFF = K-TH SMALLEST CAL MAXIMUM, K = CEIL((N + 1)(1 - ALPHA)); ALARM IF ABOVE",
            scope="ONE CUTOFF PER PHI, REPRESENTATION, ARM AND ALPHA, FROZEN BEFORE HOLD AND ALT",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        contrasts={name: formula(weights) for name, weights in CONTRASTS.items()},
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE", alt="NORMAL 95 OVER BASES",
            comparison=UNMATCHED, scope="CONDITIONAL ON THE FRAME, FITS AND CUTOFFS; NO MULTIPLICITY CORRECTION"),
        not_run=("ORACLE_ARM", "VOLATILITY_NUISANCE", "KALMAN", "SECOND_GRID", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the six aggregate tables, to a new or empty directory."""
    parser = argparse.ArgumentParser(description="IA I17 observation against fitted-innovation pilot of the R1 arms.")
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes, root = {name: getattr(args, name) for name in SIZES}, args.out_root
    if args.seed < 0 or min(sizes.values()) < 2:
        parser.error("need seed >= 0 and at least two bases per role")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error("--out-root must be a new or empty directory")
    root.mkdir(parents=True, exist_ok=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (root / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), root / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
