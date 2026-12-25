"""IA-day T1 panel: observed, FIT-residual and oracle-innovation rows, each with coordinate RMS off and on, at K20.

Order: volatility, AR recursion of the noise, physical scale D on that noise, then the mean, residuals, RMS, score.
Mean: the INNOVATION shift run through the same AR recursion; D never multiplies it, so D alone is a null.
Rows: v_t - phi v_{t-1} with phi = 0 (observed), phi_hat (FIT) or the generator phi (oracle); no onset resets it.
RMS: strictly earlier rows of the same kind, started at their drift-free FIT mean square; one whitener for off and on.
Oracle: reads the generator AR coefficient and no other truth; offline, and absent from every working contrast.
Null: CLEAN and QUARTER_X2 paths are read at their own CAL cutoff; HOLD also reads QUARTER_X2 at the CLEAN cutoff.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import ia_day_dependence as dependence
from experiments import ia_day_precondition as precondition
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_dependence import (
    AR_BURN, INNOVATION, NOISES, ar_residuals, innovations, lag_one, raw_paths, tag)
from experiments.ia_day_design import (
    INITIAL, K20, STRONG_J, CanonicalFit, Observed, apply_method, daily_j, describe, generator, nuisance_scale,
    read_only, root_seed)
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition_run import CUT, calibrate
from experiments.ia_day_tail_transport import CONVENTIONS, DYNAMICS, MEANING
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LR_FAMILIES, ONSET, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import FIT_DAYS, first_hits, unit_targets
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR, SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, COEFFICIENTS = 2026122522, (0.0, 0.3)
CLEAN, SCALE = STRATA = ("CLEAN", "QUARTER_X2")
READINGS = ((CLEAN, CLEAN), (SCALE, CLEAN), (SCALE, SCALE))
OBSERVED, FITTED, ORACLE = ROWS = ("OBSERVED", "FITTED_RESIDUAL", "ORACLE_INNOVATION")
NORMALIZERS = MappingProxyType({"STATIC": "STATIC_G0", "RMS": "DYNAMIC_G0"})
ARMS = MappingProxyType({f"{rows}_{name}": (rows, name) for rows, name in product(ROWS, NORMALIZERS)})
ACCESS = MappingProxyType({
    OBSERVED: "CANONICAL_ROWS_AND_FROZEN_FIT", FITTED: "CANONICAL_ROWS_AND_FROZEN_FIT",
    ORACLE: "OFFLINE_GENERATOR_AR_COEFFICIENT_PLUS_CANONICAL_ROWS_AND_FROZEN_FIT"})
WORKING_CONTRASTS = MappingProxyType({
    **{f"RMS_ON_{rows}": {f"{rows}_RMS": 1, f"{rows}_STATIC": -1} for rows in (OBSERVED, FITTED)},
    **{f"RESIDUALIZATION_AT_{name}": {f"{FITTED}_{name}": 1, f"{OBSERVED}_{name}": -1} for name in NORMALIZERS},
    "RMS_BY_RESIDUALIZATION": {
        f"{FITTED}_RMS": 1, f"{FITTED}_STATIC": -1, f"{OBSERVED}_RMS": -1, f"{OBSERVED}_STATIC": 1}})
ORACLE_CONTRASTS = MappingProxyType({
    **{f"COEFFICIENT_ESTIMATION_AT_{name}": {f"{FITTED}_{name}": 1, f"{ORACLE}_{name}": -1} for name in NORMALIZERS},
    **{f"IGNORED_AR_AT_{name}": {f"{OBSERVED}_{name}": 1, f"{ORACLE}_{name}": -1} for name in NORMALIZERS},
    f"RMS_ON_{ORACLE}": {f"{ORACLE}_RMS": 1, f"{ORACLE}_STATIC": -1}})


@dataclass(frozen=True)
class Operators:
    """One coefficient and one RMS x whitening kernel per kind of rows, all frozen on one drift-free FIT."""
    fit: CanonicalFit
    coefficients: MappingProxyType
    kernels: MappingProxyType

    def standardized(self, kind, rows):
        """(B, H, K) rows of one kind in units of their own FIT root mean square; row t reads days t - 1 and t."""
        return self.kernels[kind].fit.canonical(ar_residuals(rows, self.coefficients[kind]))

    def transform(self, arm, rows):
        """(whitened arm rows (B, H, K), divisors); RMS off and on share the standardized rows and the whitener."""
        kind, normalizer = ARMS[arm]
        return self.kernels[kind].transform(NORMALIZERS[normalizer], self.standardized(kind, rows))

    def path(self, arm, rows, fit):
        """(B, H) LR-JS path of one arm; partial(path, arm) is a design method of (rows, fit)."""
        if fit is not self.fit:
            raise ValueError("operators were fitted on another FIT")
        kind, normalizer = ARMS[arm]
        kernel = self.kernels[kind]
        return kernel.path(NORMALIZERS[normalizer], self.standardized(kind, rows), kernel.fit)


def fit_operators(world):
    """Operators of one world; only the ORACLE entry reads world.phi, and day 1 has no residual to fit on."""
    coefficients = {OBSERVED: 0.0, FITTED: dependence.fit_operators(world.fit).phi, ORACLE: world.phi}
    kernels = {}
    for kind, phi in coefficients.items():
        rows = ar_residuals(world.fit.rows[None], phi)[0, 1:]
        scale = np.sqrt(np.mean(rows * rows, axis=0))
        fit = CanonicalFit(*map(read_only, (rows / scale, np.zeros(world.width), scale)))
        kernels[kind] = precondition.fit_operators(fit)
    return Operators(world.fit, MappingProxyType(coefficients), MappingProxyType(kernels))


def make_worlds(seed, width):
    """{(background, phi): World} of T0 for the zero-AR control and the one dependent coefficient."""
    worlds = dependence.make_worlds(seed, width)
    return MappingProxyType({key: worlds[key] for key in product(NOISES, COEFFICIENTS)})


def null_rows(world, role, bases):
    """({stratum: mean-free raw rows (B, LENGTH, K)}, {stratum: true D}); D multiplies rows the AR already made."""
    key = (world.seed, world.width)
    noise = raw_paths(world.population, world.phi, innovations(*key, world.background, role, bases, LENGTH))
    order = np.stack([generator(*key, role, "NUISANCE_SUPPORT", base).permutation(world.width) for base in bases])
    scales = {CLEAN: np.ones_like(noise), SCALE: nuisance_scale(INITIAL.nuisance, order, None)[0]}
    return {stratum: scale * noise for stratum, scale in scales.items()}, scales


def targets(world, role, bases):
    """(delta (B, K), raw mean rows (B, LENGTH, K)) of the INNOVATION shift alone, zero before ONSET."""
    root = root_seed(world.seed, world.width, role, "TARGET")
    delta = math.sqrt(STRONG_J) * unit_targets(root, world.population, "RESIDUAL", bases)
    silent = np.zeros((len(bases), AR_BURN + LENGTH, world.width))
    return delta, raw_paths(world.population, world.phi, silent, INNOVATION, delta)


def signed(rows, mean):
    """(2B, LENGTH, K) plus paths, then minus paths, on the same mean-free rows."""
    return np.concatenate([rows + mean, rows - mean])


def score(world, operators, raw, role, ledger):
    """{arm: (paths, LENGTH) path} of all arms on the same raw rows in canonical FIT units."""
    observed, paths = Observed(read_only(world.fit.canonical(raw)), world.fit), {}
    for arm in ARMS:
        with timed(ledger, world.width, role, arm, len(raw)):
            paths[arm] = apply_method(partial(operators.path, arm), observed)
    return paths


def null_scores(world, operators, role, n, ledger):
    """Yield (stratum, arm, path) over bounded batches; both strata share every base."""
    for start in range(0, n, BATCH_PATHS):
        rows, _ = null_rows(world, role, range(start, min(start + BATCH_PATHS, n)))
        for stratum, raw in rows.items():
            for arm, path in score(world, operators, raw, role, ledger).items():
                yield stratum, arm, path


def cal_cohort(world, operators, n, ledger):
    """{(stratum, arm): (n,) CAL path maxima}."""
    parts = {}
    for stratum, arm, path in null_scores(world, operators, "CAL", n, ledger):
        parts.setdefault((stratum, arm), []).append(path_maxima(path))
    return joined(parts)


def hold_cohort(world, operators, n, cuts, ledger):
    """{(stratum, calibration, arm): (alphas, n) HOLD hit days} over READINGS."""
    parts = {}
    for stratum, arm, path in null_scores(world, operators, "HOLD", n, ledger):
        for calibration in (cal for name, cal in READINGS if name == stratum):
            parts.setdefault((stratum, calibration, arm), []).append(first_hits(path, cuts[calibration, arm]))
    return joined(parts)


def alt_cohort(world, operators, n, cuts, ledger):
    """({(stratum, arm): hit days (alphas, 2 signs, n)}, {stratum: (n,) daily Gaussian J under the true D})."""
    hits, information = {}, {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        (rows, scales), (delta, mean) = null_rows(world, "ALT", bases), targets(world, "ALT", bases)
        for stratum, raw in rows.items():
            j = daily_j(world.population, delta, scales[stratum])[:, ONSET - 1]
            information.setdefault(stratum, []).append(j)
            for arm, path in score(world, operators, signed(raw, mean), "ALT", ledger).items():
                days = first_hits(path, cuts[stratum, arm]).reshape(-1, 2, len(bases))
                hits.setdefault((stratum, arm), []).append(days)
    return joined(hits), joined(information)


def labels(arm):
    """Identity and access columns of one arm."""
    kind, normalizer = ARMS[arm]
    role = "ORACLE_OFFLINE_DIAGNOSTIC" if kind == ORACLE else "WORKING"
    return dict(arm=arm, rows=kind, normalizer=normalizer, role=role, access=ACCESS[kind])


def fit_rows(world, operators):
    """In-sample FIT diagnostics per arm: level and square dependence left, and the output mean square."""
    table = []
    for arm, (kind, _) in ARMS.items():
        output = operators.transform(arm, world.fit.rows[None])[0][0]
        square = output * output
        table.append(dict(
            **labels(arm), innovation=CONVENTIONS[world.background], coefficient_used=operators.coefficients[kind],
            fit_lag_one=lag_one(output), fit_square_lag_one=lag_one(square - square.mean(axis=0)),
            fit_mean_square=float(square.mean()), n_fit_days=FIT_DAYS))
    return table


def calibration_rows(cuts, cal):
    """One CAL row per stratum, arm and alpha with the CAL exceedances of its own cutoff."""
    return [dict(calibration=stratum, **labels(arm), **{name: record[name] for name in (*CUT, "n_cal", "rank_k")},
                 cal_events=quiet_risk(cal[stratum, arm], record["cutoff"])[0])
            for (stratum, arm), records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per reading, arm and alpha: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for (stratum, calibration, arm), blocks in hold.items():
        for record, days in zip(cuts[calibration, arm], blocks):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                stratum=stratum, calibration=calibration, matched=stratum == calibration, **labels(arm),
                **{name: record[name] for name in CUT}, n_hold=n, events=events, risk=events / n, wilson_lower=lower,
                wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def matched_risk(risk):
    """{(stratum, arm, alpha): HOLD risk at the cutoff of the same stratum}."""
    return {(row["stratum"], row["arm"], row["nominal_alpha"]): row["risk"] for row in risk if row["matched"]}


def outcome_rows(world, cuts, hits, information, risk):
    """One ALT row per stratum, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = matched_risk(risk), []
    for (stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[stratum, arm], blocks):
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                stratum=stratum, calibration=stratum, **labels(arm), **{name: record[name] for name in CUT},
                declared_j=STRONG_J, mean_j_under_true_scale=float(information[stratum].mean()),
                j_meaning=MEANING[world.background], hold_risk=null[stratum, arm, record["nominal_alpha"]],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def contrast_rows(contrasts, cuts, hits, risk):
    """Per-base weighted arm differences within one world and stratum, beside the matched HOLD risk of each arm."""
    arms = tuple(dict.fromkeys(arm for weights in contrasts.values() for arm in weights))
    null, rows = matched_risk(risk), []
    for stratum, (m, record) in ((s, item) for s in STRATA for item in enumerate(cuts[s, arms[0]])):
        alpha, base = record["nominal_alpha"], {arm: base_outcomes(hits[stratum, arm][m]) for arm in arms}
        risks = {f"{arm.lower()}_hold_risk": null[stratum, arm, alpha] for arm in arms}
        for (contrast, weights), outcome in product(contrasts.items(), base[arms[0]]):
            values = sum(weight * base[arm][outcome] for arm, weight in weights.items())
            rows.append(dict(
                stratum=stratum, calibration=stratum, contrast=contrast,
                offline_oracle=any(ARMS[arm][0] == ORACLE for arm in weights),
                formula=" ".join(f"{weight:+d}*{arm}" for arm, weight in weights.items()), nominal_alpha=alpha,
                attainable=record["attainable"], outcome=outcome, n_base=len(values), **mean_interval(values), **risks,
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY"))
    return rows


def run_panel(worlds, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per aggregate table; CALIBRATION covers every world before any HOLD or ALT draw."""
    operators = {key: fit_operators(world) for key, world in worlds.items()}
    ledgers = {key: [] for key in worlds}

    def export(table, rows_of):
        save(table, [dict(**tag(key), **row) for key in worlds for row in rows_of(key)])

    export("FITS", lambda key: fit_rows(worlds[key], operators[key]))
    cal = {key: cal_cohort(world, operators[key], n_cal, ledgers[key]) for key, world in worlds.items()}
    cuts = {key: MappingProxyType({
        (stratum, arm): calibrate({stratum: maxima}) for (stratum, arm), maxima in cal[key].items()})
        for key in worlds}
    export("CALIBRATION", lambda key: calibration_rows(cuts[key], cal[key]))
    hold = {key: hold_cohort(world, operators[key], n_hold, cuts[key], ledgers[key]) for key, world in worlds.items()}
    risk = {key: hold_rows(cuts[key], hold[key]) for key in worlds}
    export("HOLD", lambda key: risk[key])
    alt = {key: alt_cohort(world, operators[key], n_alt, cuts[key], ledgers[key]) for key, world in worlds.items()}
    export("OUTCOMES", lambda key: outcome_rows(worlds[key], cuts[key], *alt[key], risk[key]))
    export("PAIRED", lambda key: contrast_rows(WORKING_CONTRASTS, cuts[key], alt[key][0], risk[key]))
    export("ORACLE_DIAGNOSTIC", lambda key: contrast_rows(ORACLE_CONTRASTS, cuts[key], alt[key][0], risk[key]))
    export("COST", lambda key: cost_rows(ledgers[key]))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before CAL."""
    base = describe(seed, ())
    return dict(
        stage="IA_DAY_T1_INNOVATION_BY_RMS", status="EXPLORATORY_PILOT", seed=seed, namespace=base["namespace"],
        key=base["key"], codes=base["codes"], width=K20, sizes=dict(sizes), batch_paths=BATCH_PATHS,
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", numpy=np.__version__,
        order=("VOLATILITY", "AR RECURSION OF THE NOISE", "PHYSICAL SCALE D ON THE NOISE",
               "ADD THE AR-PROPAGATED INNOVATION MEAN, NOT MULTIPLIED BY D", "FIT CENTER AND SCALE",
               "LAG-ONE RESIDUAL IN ITS FIT RMS UNITS", "RMS OFF OR ON", "FIT WHITENER", "LR-JS SCORE"),
        data=dict(
            source="SYNTHETIC_ONLY", dataset=None, population=base["data"]["population"],
            ar_coefficients=COEFFICIENTS, ar_burn=AR_BURN, control="COEFFICIENT 0: ORACLE AND OBSERVED ARMS COINCIDE",
            innovations={name: CONVENTIONS[name] for name in NOISES},
            garch={name: DYNAMICS[name] for name in NOISES},
            coupling="COEFFICIENTS, STRATA, ARMS AND SIGNS SHARE THE LATENT BASES OF ONE BACKGROUND"),
        nuisance=dict(
            asdict(INITIAL.nuisance), kind="COVARIANCE_ONLY", strata=STRATA, coordinates="RAW, RANDOM PER BASE",
            transient="ON ITS FIRST DAY THE LAGGED ROW IS STILL UNSCALED, FOR THE ORACLE TOO"),
        target=dict(
            base["target"], kind="INNOVATION_MEAN_SHIFT", declared_j=STRONG_J,
            information="J PER DAY UNDER CLEAN; UNDER QUARTER_X2 THE J GIVEN THE TRUE D IS REPORTED, NOT FIXED",
            j_meaning={name: MEANING[name] for name in NOISES}),
        fit=dict(
            base["fit"], coefficient="ONE POOLED LAG-ONE COEFFICIENT IN FIT-WHITENED UNITS, FROZEN",
            row_scale="FIT ROOT MEAN SQUARE OF EACH KIND OF ROWS, DAY 1 EXCLUDED, NO RECENTERING"),
        arms={arm: labels(arm) for arm in ARMS},
        oracle=dict(
            sees="GENERATOR AR COEFFICIENT", blind_to="D, SUPPORT, DELTA, SIGN, ONSET, SIGMA AND VOLATILITY",
            maps="ROW SCALE AND WHITENER FITTED ON THE SAME FIT PANEL", use="OFFLINE TEMPORAL-COST DIAGNOSTIC"),
        normalizer=dict(
            window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS OF THE SAME KIND, FIT-PADDED",
            comparison="OFF AND ON SHARE ROWS, CENTER, ROW SCALE AND WHITENER"),
        contrasts=dict(working=dict(WORKING_CONTRASTS), oracle_offline=dict(ORACLE_CONTRASTS)),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            alphas=base["calibration"]["alphas"], rule="STRICT CUTOFF OF CAL EPOCH MAXIMA PER WORLD, STRATUM AND ARM",
            readings=READINGS, matched="QUARTER_X2 CUTOFFS PRESUME A KNOWN STRATUM; NO COMPOSITE IS USED",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            unit="INDEPENDENT KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95", alt="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FIT PER WORLD AND THE CUTOFFS"),
        not_run=("K97", "WEAK_J", "OBSERVED_MEAN_SHIFT", "EQUAL_J", "OTHER_NUISANCES", "G1_MAPS", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day residualization x RMS panel with an offline AR oracle at K20.")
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
