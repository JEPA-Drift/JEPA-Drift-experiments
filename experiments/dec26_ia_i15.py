"""I15: marginal against prefix-conditioned market score beside one unchanged residual LR_JS channel.

Frame: every arm reads the STATIC_G0 rows of one clean FIT; the first axis is the market M, the others the block R.
Prefix: days 1..64 of each path give means, one Ledoit-Wolf covariance, beta and both variances, frozen from day 65.
Failure: a non-finite input, a failed solve or a nonpositive variance raises; nothing is floored or replaced.
Truth: the true covariance and shifts enter information_rows only, after every ALT path has been scored.
"""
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

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import K20, RAW_FIXED, STRONG_J, Cell, Nuisance, clean, describe, make_source, realize
from experiments.ia_day_design import SEED as P0_SEED
from experiments.ia_day_joint import INPUTS, TARGETS, alt_cohort, market_delta, member_paths, null_cohort
from experiments.ia_day_joint import SEED as C1_SEED
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate, spread
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, ONSET, base_outcomes, day_counts, path_maxima
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_joint_channel_run import PC1_AMPLITUDE, pc1_pair
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.covariance import ledoit_wolf
from jepadrift.stats.intervals import wilson

SEED, PREFIX_DAYS, GAP_TOLERANCE = 2026122615, SCORE_START - 1, 1e-8
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
STRATA = CLEAN, NUISANCE = "CLEAN", "QUARTER_X2_DAY1"
COORDINATES, RESIDUAL = ("MARGINAL", "CONDITIONAL"), "RESIDUAL_RAW"
ARMS = MappingProxyType({
    f"{channel}_{name}": (channel, name) for channel, name in product(("MARKET", "BANK"), COORDINATES)})
CONTRASTS = (("MARKET_CONDITIONAL", "MARKET_MARGINAL"), ("BANK_CONDITIONAL", "BANK_MARGINAL"))
PREFIX, BETA = "PREFIX", "BETA"
DIAGNOSTICS = ("lw_shrinkage", "marginal_variance", "conditional_variance", "conditional_share", "beta_norm")


@dataclass(frozen=True)
class PrefixFit:
    """Per-path regression frozen after day 64: means (B, K), beta (B, K - 1), both variances and shrinkage (B,)."""
    mean: np.ndarray
    beta: np.ndarray
    marginal: np.ndarray
    conditional: np.ndarray
    shrinkage: np.ndarray

    def diagnostics(self):
        """(DIAGNOSTICS, B) values computed from the observed prefix alone."""
        return np.stack([self.shrinkage, self.marginal, self.conditional, self.conditional / self.marginal,
                         np.linalg.norm(self.beta, axis=1)])


def strata_cells(width):
    """{stratum: raw-fixed cell} at the C1 reference J: CLEAN and the random quarter scaled by 2 from day 1."""
    cell = Cell(f"K{width}_STRONG_QUARTER_X2_DAY1_RAW", width, STRONG_J, RAW_FIXED, Nuisance(day=1))
    return MappingProxyType({CLEAN: clean(cell), NUISANCE: cell})


def schur(covariance):
    """(beta (B, K - 1), C_MM (B,), C_MM - C_MR beta (B,)) of (B, K, K) matrices; invalid results raise."""
    cross, marginal = covariance[:, 1:, 0], covariance[:, 0, 0]
    beta = np.linalg.solve(covariance[:, 1:, 1:], cross[..., None])[..., 0]
    conditional = marginal - np.sum(cross * beta, axis=1)
    for name, values in dict(marginal=marginal, conditional=conditional).items():
        bad = ~(np.isfinite(values) & (values > 0.0))
        if bad.any():
            raise ValueError(f"invalid {name} variance on batch paths {np.flatnonzero(bad).tolist()}")
    return beta, marginal, conditional


def fit_prefix(rows):
    """PrefixFit of (B, H, K) STATIC_G0 rows; only days 1..64 are read."""
    prefix = rows[:, :PREFIX_DAYS]
    if prefix.shape[1] != PREFIX_DAYS or prefix.shape[2] < 2 or not np.isfinite(prefix).all():
        raise ValueError(f"need {PREFIX_DAYS} finite prefix rows with a market and a residual block")
    mean = prefix.mean(axis=1)
    covariance, shrinkage = zip(*(ledoit_wolf(panel) for panel in prefix - mean[:, None]))
    return PrefixFit(mean, *schur(np.stack(covariance)), np.array(shrinkage))


def market_coordinates(rows, fitted):
    """{coordinate: (B, H, 1) market rows} under one frozen PrefixFit; days 1..64 are history and set to zero."""
    if not np.isfinite(rows).all():
        raise ValueError("rows must be finite")
    centered = rows - fitted.mean[:, None]
    market = centered[..., 0]
    innovation = market - np.einsum("bhk,bk->bh", centered[..., 1:], fitted.beta)
    scaled = (market / np.sqrt(fitted.marginal)[:, None], innovation / np.sqrt(fitted.conditional)[:, None])
    for values in scaled:
        values[:, :PREFIX_DAYS] = 0.0
    return {name: values[..., None] for name, values in zip(COORDINATES, scaled)}


def arm_paths(operators, observed):
    """({arm: (paths, LENGTH) path}, PrefixFit); both banks take their maximum with one shared residual path."""
    rows = INPUTS["RAW"](operators, observed.rows)
    fitted = fit_prefix(rows)
    residual = member_paths(operators, observed, "SHARED", [], members=(RESIDUAL,))[RESIDUAL]
    market = {name: pc1_pair(values) for name, values in market_coordinates(rows, fitted).items()}
    return {arm: market[name] if channel == "MARKET" else np.maximum(market[name], residual)
            for arm, (channel, name) in ARMS.items()}, fitted


def reader(operators, read):
    """Cohort reduction: read(arm, path) of every arm with the prefix diagnostics and beta of the same paths."""
    def reduce(observed):
        paths, fitted = arm_paths(operators, observed)
        return {**{(arm,): read(arm, path) for arm, path in paths.items()},
                (PREFIX,): fitted.diagnostics(), (BETA,): fitted.beta.T}
    return reduce


def labels(arm):
    """Identity columns of one arm."""
    channel, coordinate = ARMS[arm]
    return dict(arm=arm, channel=channel, market_coordinate=coordinate,
                residual_channel=RESIDUAL if channel == "BANK" else "NONE")


def calibration_rows(cuts, cal):
    """One row per arm and alpha: the scope cutoff, the stratum cutoffs below it and its CAL exceedances."""
    return [dict(**labels(arm), **record, **{
        f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0] for stratum in STRATA})
            for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One row per arm, alpha and stratum: observed epoch risk, Wilson bounds and first-hit partition."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in STRATA:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **labels(arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n, events=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcome_rows(cuts, hits, information, risk):
    """One row per target, stratum, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (target, stratum), arm in product(information, ARMS):
        for record, days in zip(cuts[arm], hits[target, stratum, arm]):
            matched, (category, loss) = null[arm, record["nominal_alpha"], stratum], endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                target=target, stratum=stratum, **labels(arm), **{name: record[name] for name in CUT},
                reference_j=STRONG_J, **spread("generator_j", information[target, stratum]),
                hold_risk=matched["risk"], max_stratum_hold_risk=matched["max_stratum_risk"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, information, risk):
    """Per-base conditional-minus-marginal differences at a common nominal alpha, signs averaged first."""
    null = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}
    rows = []
    for (target, stratum), (arm, reference) in product(information, CONTRASTS):
        for m, record in enumerate(cuts[arm]):
            alpha = record["nominal_alpha"]
            values, base = (base_outcomes(hits[target, stratum, name][m]) for name in (arm, reference))
            rows += [dict(
                target=target, stratum=stratum, contrast=ARMS[arm][0], arm=arm, reference=reference,
                nominal_alpha=alpha, attainable=record["attainable"], outcome=outcome, n_base=len(values[outcome]),
                **mean_interval(values[outcome] - base[outcome]), arm_hold_risk=null[arm, alpha, stratum],
                reference_hold_risk=null[reference, alpha, stratum], status="EXPLORATORY_NOT_RISK_MATCHED")
                for outcome in values]
    return rows


def gaussian_information(covariance, shift):
    """{quantity: (B,)} exact daily J of market-first shifts (B, K) and the relative gap of the chain rule."""
    beta, marginal, conditional = schur(covariance)
    market, residual = shift[:, 0], shift[:, 1:]
    joint = 0.5 * np.sum(shift * np.linalg.solve(covariance, shift[..., None])[..., 0], axis=1)
    block = 0.5 * np.sum(residual * np.linalg.solve(covariance[:, 1:, 1:], residual[..., None])[..., 0], axis=1)
    increment = 0.5 * (market - np.sum(beta * residual, axis=1)) ** 2 / conditional
    gap = np.abs(joint - block - increment) / joint
    if not (gap <= GAP_TOLERANCE).all():
        raise ValueError(f"J_full differs from J_R + J_M_given_R by a relative {gap.max():.3g}")
    return dict(j_market_marginal=0.5 * market ** 2 / marginal, j_full=joint, j_residual=block,
                j_market_given_residual=increment, schur_relative_gap=gap)


def deployed_information(covariance, shift, beta):
    """(B,) J of the one-dimensional statistic M - R' beta for measured beta (B, K - 1); its scale cancels."""
    direction = np.column_stack([np.ones(len(beta)), -beta])
    variance = np.einsum("bi,bij,bj->b", direction, covariance, direction)
    return 0.5 * np.sum(direction * shift, axis=1) ** 2 / variance


def schur_row(reading, access, role, target, stratum, quantity, values):
    """One labelled SCHUR row over bases."""
    return dict(reading=reading, access=access, role=role, target=target, stratum=stratum, quantity=quantity,
                n_base=len(values), **spread("value", values))


def prefix_rows(cohorts):
    """Prefix diagnostics per role and stratum from {role: {stratum: (DIAGNOSTICS, n)}}; no truth is read."""
    return [schur_row("PREFIX_DIAGNOSTIC", "OBSERVED_DAYS_1_64", role, "SHARED", stratum, quantity, values)
            for role, strata in cohorts.items() for stratum, table in strata.items()
            for quantity, values in zip(DIAGNOSTICS, table)]


def information_rows(source, operators, cells, hits, n):
    """Offline J per target and stratum in STATIC_G0 coordinates; the deployed reading uses the measured ALT beta."""
    A, rows = operators.fitted["G0"].whitener / source.fit.scale, []
    for stratum, cell in cells.items():
        _, truth = realize(source, cell, "ALT", range(n))
        scaled = A * truth.scale[:, ONSET - 1, None]
        covariance = scaled @ source.population.sigma @ scaled.transpose(0, 2, 1)
        for target, delta in zip(TARGETS, (market_delta(source, cell, truth.bases), truth.delta)):
            shift, beta = delta @ A.T, hits[target, stratum, BETA][:, 0].T
            readings = [("TRUE_INFORMATION", name, values)
                        for name, values in gaussian_information(covariance, shift).items()]
            readings.append(("DEPLOYED_DIRECTION_INFORMATION", "j_deployed_direction",
                             deployed_information(covariance, shift, beta)))
            rows += [schur_row(reading, TRUTH_ACCESS, "ALT", target, stratum, name, values)
                     for reading, name, values in readings]
    return rows


def run(source, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as each table completes: CAL cutoffs, HOLD risk, ALT outcomes, then offline readings."""
    operators = fit_operators(source.fit)
    cal = null_cohort(source, cells, "CAL", n_cal, reader(operators, lambda arm, path: path_maxima(path)))
    cuts = MappingProxyType({arm: calibrate({stratum: cal[stratum, arm] for stratum in STRATA}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    read = reader(operators, lambda arm, path: first_hits(path, cuts[arm]))
    hold = null_cohort(source, cells, "HOLD", n_hold, read)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, information = alt_cohort(source, cells, n_alt, read)
    save("OUTCOMES", outcome_rows(cuts, hits, information, risk))
    save("PAIRED", paired_rows(cuts, hits, information, risk))
    cohorts = dict(
        CAL={stratum: cal[stratum, PREFIX] for stratum in STRATA},
        HOLD={stratum: hold[stratum, PREFIX] for stratum in STRATA},
        ALT={stratum: hits[TARGETS[0], stratum, PREFIX][:, 0] for stratum in STRATA})
    save("SCHUR", prefix_rows(cohorts) + information_rows(source, operators, cells, hits, n_alt))


def design_record(seed, cells, sizes):
    """JSON-ready plan written before any draw: the P0 record plus arms, prefix rule and reading limits."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DEC26_I15_ESTIMATED_SCHUR", status="EXPLORATORY", initial=cells[NUISANCE].name,
        sizes=dict(sizes), batch_paths=BATCH_PATHS, numpy=np.__version__, strata=STRATA, targets=TARGETS,
        reference_j=STRONG_J, arms={arm: labels(arm) for arm in ARMS},
        contrasts=[" MINUS ".join(pair) for pair in CONTRASTS],
        channels=dict(
            market=f"C1 TWO-SIGN PAGE PAIR AT FIXED AMPLITUDE {PC1_AMPLITUDE:.6f} ON THE ARM'S MARKET COORDINATE",
            residual="C1 LR_JS ON STATIC_G0 AXES AFTER THE FIRST, COMPUTED ONCE AND SHARED BY BOTH BANKS",
            bank="UNWEIGHTED MAXIMUM OF THE TWO CHANNEL PATHS"),
        prefix=dict(
            days=PREFIX_DAYS, covariance="LEDOIT_WOLF OF THE CENTERED FULL ROWS", center="PREFIX COLUMN MEANS",
            beta="SOLVE(C_RR, C_RM)", marginal="C_MM", conditional="C_MM - C_MR BETA", floor=None,
            invalid="RAISE ON NON-FINITE INPUT, FAILED SOLVE OR NONPOSITIVE VARIANCE", updates=False,
            access="CANONICAL ROWS AND THE FROZEN FIT; NO ROLE, STRATUM, SUPPORT, ONSET, TARGET OR TRUE COVARIANCE"),
        scope_cutoff="PER ARM AND ALPHA, THE LARGER OF THE TWO STRATUM CUTOFFS; NO STRATUM LABEL AT EVALUATION",
        pairing="STRATA, TARGETS AND SIGNS SHARE BASES WITHIN A ROLE; ROLES HAVE SEPARATE STREAMS",
        information=dict(
            access=TRUTH_ACCESS, coordinates="STATIC_G0", gap_tolerance=GAP_TOLERANCE,
            identity="J_FULL = J_R + J_M_GIVEN_R; THE MARGINAL J_M IS NOT ADDITIVE WITH J_R",
            deployed="J OF M - R' BETA WITH MEASURED BETA UNDER THE TRUE COVARIANCE; NOT J_M_GIVEN_R"),
        uncertainty="HOLD WILSON 95; ALT NORMAL 95 OVER BASES; CONDITIONAL ON ONE FIT AND THE CUTOFFS")


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="I15 estimated Schur market residual comparator at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or args.seed in (P0_SEED, C1_SEED):
        parser.error("need a new output directory and a non-negative seed other than the P0 and C1 seeds")
    if min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = strata_cells(K20)
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run(make_source(args.seed, K20), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
