"""IA-day I09: a bounded tanh factor about an independent FIT mean, corrected for the error of that centre.

Null: given the past and the independent FIT, each raw row X_t is centrally symmetric about a fixed true centre mu.
Factor: F_t = (1 + tanh(a_t' (X_t - muhat))) / (1 + min(1, r ||a_t||)), with a_t fixed by FIT and earlier rows.
Bound: let s = a_t' (mu - muhat) and U = a_t' (X_t - mu). Oddness gives E tanh(U) = 0 and tanh is 1-Lipschitz, so
E tanh(U + s) <= |s| <= r ||a_t|| when ||mu - muhat|| <= r; also tanh <= 1. Hence E[F_t | past, FIT] <= 1 there.
Evidence: on a covering FIT the fixed-start product and the start mixture, unstarted mass included, are test
supermartingales. Ville at alpha0 = alpha - delta plus noncoverage delta gives an overall crossing bound alpha.
Radius: r = sigma sqrt(chi2.ppf(1 - delta, K) / n_fit) is exact for isotropic Gaussian FIT rows with KNOWN sigma.
Order: DESIGN, HOLD risk, then ALT. Every base has its own FIT draw, shared by its three arms.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import scipy
from scipy.stats import chi2

from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE = 2026122609, 0x4939
SIZES = MappingProxyType(dict(n_fit=1024, n_hold=1024, n_alt=512))
K, SIGMA, ALPHA, DELTA = 20, 1.0, 0.05, 0.01
MU, COEFFICIENT = (0.0,) * K, (0.25,) + (0.0,) * (K - 1)
SHIFTS = MappingProxyType(dict(HOLD=(0.0,), ALT=(0.5, -0.5)))
ROLES, STREAMS = tuple(SHIFTS), ("FIT", "NOISE")
ARMS = TRUE, RAW, CORRECTED = "TRUE_CENTRE", "FIT_MEAN_UNCORRECTED", "FIT_MEAN_CORRECTED"
STATISTICS = e0.E_PROCESSES
PROPERTIES = MappingProxyType({
    TRUE: "TEST_MARTINGALE",
    RAW: "NO_GUARANTEE_DIAGNOSTIC_ONLY",
    CORRECTED: "TEST_SUPERMARTINGALE_GIVEN_GOOD_FIT"})


def confidence_radius(sigma, delta, dimension, n_fit):
    """Radius r with P(||FIT mean - mu|| > r) = delta for n_fit iid N(mu, sigma^2 I) rows and a known sigma."""
    counts = (dimension, n_fit)
    if (any(isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 1 for n in counts)
            or not (0.0 < delta < 1.0 and 0.0 < sigma < math.inf)):
        raise ValueError("need positive integer dimension and n_fit, 0 < delta < 1 and a finite sigma > 0")
    return sigma * math.sqrt(chi2.ppf(1.0 - delta, dimension) / n_fit)


def evidence_level(alpha, delta):
    """alpha0 = alpha - delta: the crossing level left after the FIT noncoverage budget."""
    if not 0.0 < delta < alpha < 1.0:
        raise ValueError("need 0 < delta < alpha < 1")
    return alpha - delta


def log_factor(rows, centre, coefficients, radius):
    """(..., H) log F of raw rows (..., H, K) about a centre (K,) or (..., K); radius 0 gives the uncorrected factor.

    Coefficients are (K,), (H, K) or (..., H, K) in raw coordinates; a_t may not read rows t and later.
    """
    rows, centre, coefficients = (np.asarray(values, dtype=float) for values in (rows, centre, coefficients))
    if rows.ndim < 2 or centre.shape not in (rows.shape[-1:], rows.shape[:-2] + rows.shape[-1:]):
        raise ValueError("need rows (..., H, K) and a centre (K,) or (..., K)")
    if coefficients.shape not in (rows.shape[-1:], rows.shape[-2:], rows.shape):
        raise ValueError("coefficients must have shape (K,), (H, K) or the shape of rows")
    if not (0.0 <= radius < math.inf and all(np.isfinite(values).all() for values in (rows, centre, coefficients))):
        raise ValueError("need finite rows, centre and coefficients and a finite radius >= 0")
    projection = np.sum(coefficients * (rows - centre[..., None, :]), axis=-1)
    adjustment = np.minimum(1.0, radius * np.linalg.norm(coefficients, axis=-1))
    return math.log(2.0) - np.logaddexp(0.0, -2.0 * projection) - np.log1p(adjustment)


def evidence_paths(increments):
    """{statistic: (B, H) log path} of the fixed-start product and the E0 start mixture with unstarted mass at 1."""
    products = e0.start_products(increments, e0.START_DAYS)
    return {e0.FIXED: products[0], e0.MIXTURE: e0.log_mixture(products, e0.START_WEIGHTS)}


def arm_settings(n_fit):
    """{arm: (radius, level)}; an arm crosses at 1 / level and only the corrected arm pays for its centre."""
    return {TRUE: (0.0, ALPHA), RAW: (0.0, ALPHA),
            CORRECTED: (confidence_radius(SIGMA, DELTA, K, n_fit), evidence_level(ALPHA, DELTA))}


def arm_days(rows, fit_means, n_fit):
    """{(arm, statistic): (B,) first one-based day at or above 1 / level, or -1} of the same raw rows (B, H, K)."""
    centres, out = {TRUE: MU, RAW: fit_means, CORRECTED: fit_means}, {}
    for arm, (radius, level) in arm_settings(n_fit).items():
        for statistic, path in evidence_paths(log_factor(rows, centres[arm], COEFFICIENT, radius)).items():
            index = first_alarm(path, 1.0 / level)
            out[arm, statistic] = np.where(index < 0, -1, index + 1)
    return out


def generator(seed, role, stream, base):
    """Generator of one role, stream and base; FIT and monitoring noise never share a key."""
    key = (ROLES.index(role) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def draw_fit_means(seed, role, bases, n_fit):
    """(B, K) independent FIT means from their exact law N(MU, SIGMA^2 I / n_fit), one per base."""
    noise = np.stack([generator(seed, role, "FIT", base).standard_normal(K) for base in bases])
    return noise * (SIGMA / math.sqrt(n_fit)) + MU


def draw_rows(seed, role, bases):
    """(shifts, B, LENGTH, K) raw rows; shifts share the noise of a base and move coordinate one from ONSET."""
    noise = np.stack([generator(seed, role, "NOISE", base).standard_normal((LENGTH, K)) for base in bases])
    rows = np.stack([noise * SIGMA + MU] * len(SHIFTS[role]))
    rows[:, :, ONSET - 1:, 0] += np.array(SHIFTS[role])[:, None, None]
    return rows


def cohort(seed, role, n, n_fit):
    """({(arm, statistic): (shifts, n) first days}, (n,) FIT coverage) over bounded batches of independent bases."""
    radius, parts, covered = confidence_radius(SIGMA, DELTA, K, n_fit), {}, []
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        means = draw_fit_means(seed, role, bases, n_fit)
        covered.append(np.linalg.norm(means - MU, axis=1) <= radius)
        shifted = [arm_days(rows, means, n_fit) for rows in draw_rows(seed, role, bases)]
        for key in shifted[0]:
            parts.setdefault(key, []).append(np.stack([days[key] for days in shifted]))
    return {key: np.concatenate(values, axis=1) for key, values in parts.items()}, np.concatenate(covered)


def labels(arm, statistic, n_fit):
    """Identity columns of one reading; bounds concern the null only and are absent for the uncorrected FIT mean."""
    radius, level = arm_settings(n_fit)[arm]
    return dict(
        arm=arm, statistic=statistic, property=PROPERTIES[arm], radius=radius, threshold=1.0 / level,
        null_bound_given_good_fit=None if arm == RAW else level,
        null_bound_unconditional=None if arm == RAW else ALPHA)


def rate(name, events, n):
    """Count, denominator, estimate and Wilson interval of one proportion; an empty denominator stays undefined."""
    events, n = int(events), int(n)
    lower, upper = wilson(events, n) if n else (math.nan, math.nan)
    return {f"{name}_events": events, f"{name}_n": n, f"{name}_estimate": events / n if n else math.nan,
            f"{name}_lower": lower, f"{name}_upper": upper}


def hold_rows(hold, covered, n_fit):
    """One null row per reading: total risk over FIT/epoch bases, FIT noncoverage, then crossings on good FITs only."""
    rows = []
    for (arm, statistic), days in hold.items():
        crossed = days > 0
        rows.append(dict(
            **labels(arm, statistic, n_fit), **rate("total_risk", crossed.sum(), crossed.size),
            **rate("fit_noncoverage", (~covered).sum(), covered.size),
            **rate("good_fit_risk", crossed[covered].sum(), covered.sum()), **e0.class_counts(days)))
    return rows


def sign_columns(days):
    """First-hit partition, useful recall and mean capped loss of each shift sign; diagnostics of days (2, n)."""
    out = {}
    for sign, own in zip(("plus", "minus"), days):
        category, loss = endpoint(own)
        out.update({f"{name}_{sign}": count for name, count in e0.class_counts(own).items()})
        out.update(rate(f"recall_{sign}", (category == "USEFUL").sum(), own.size))
        out[f"capped_loss_{sign}"] = float(loss.mean())
    return out


def outcome_rows(alt, covered, risk, n_fit):
    """One ALT row per reading; intervals average both signs within each base first."""
    rows = []
    for (arm, statistic), days in alt.items():
        category, loss = endpoint(days)
        useful = category == "USEFUL"
        rows.append(dict(
            **labels(arm, statistic, n_fit), hold_risk=risk[arm, statistic], n_base=days.shape[1], n_paths=days.size,
            **e0.class_counts(days),
            **{f"{outcome.lower()}_{name}": value for outcome, base in base_outcomes(days).items()
               for name, value in mean_interval(base).items()},
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan,
            **sign_columns(days), **rate("fit_noncoverage", (~covered).sum(), covered.size)))
    return rows


def paired_rows(hold, alt, risk):
    """Per-base corrected-minus-uncorrected differences: HOLD crossings, then ALT capped loss and useful recall."""
    rows = []
    for (role, values, outcomes), statistic in product(
            (("HOLD", hold, e0.crossings), ("ALT", alt, base_outcomes)), STATISTICS):
        left, right = (outcomes(values[arm, statistic]) for arm in (CORRECTED, RAW))
        for outcome in left:
            difference = left[outcome] - right[outcome]
            rows.append(dict(
                role=role, statistic=statistic, arm=CORRECTED, reference_arm=RAW, outcome=outcome,
                n_base=difference.size, n_nonzero=int(np.count_nonzero(difference)), **mean_interval(difference),
                arm_hold_risk=risk[CORRECTED, statistic], reference_hold_risk=risk[RAW, statistic],
                comparison="NOT_MATCHED_RISK", status="EXPLORATORY"))
    return rows


def run_study(seed, save, sizes):
    """Save HOLD before any ALT base is drawn, then ALT outcomes and the paired contrasts."""
    n_fit = sizes["n_fit"]
    values, covered = cohort(seed, "HOLD", sizes["n_hold"], n_fit)
    hold = {key: days[0] for key, days in values.items()}
    table = hold_rows(hold, covered, n_fit)
    save("HOLD", table)
    risk = {(row["arm"], row["statistic"]): row["total_risk_estimate"] for row in table}
    alt, covered = cohort(seed, "ALT", sizes["n_alt"], n_fit)
    save("OUTCOMES", outcome_rows(alt, covered, risk, n_fit))
    save("PAIRED", paired_rows(hold, alt, risk))


def design_record(seed, sizes):
    """JSON-ready plan, written before any draw: conditions, bounds, constants and what the estimates do not show."""
    radius, alpha0 = arm_settings(sizes["n_fit"])[CORRECTED]
    adjustment = min(1.0, radius * math.hypot(*COEFFICIENT))
    return dict(
        stage="IA_DAY_I09_CENTRE_CORRECTION", status="EXPLORATORY; ONE PRESPECIFIED GAUSSIAN EXPERIMENT", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, scipy=scipy.__version__,
        constants=dict(dimension=K, sigma=SIGMA, alpha=ALPHA, delta=DELTA, alpha0=alpha0, radius=radius,
                       coefficient=COEFFICIENT, adjustment=adjustment),
        null=dict(
            symmetry="GIVEN THE PAST AND THE INDEPENDENT FIT, EACH RAW ROW IS CENTRALLY SYMMETRIC ABOUT ONE FIXED MU",
            coefficients="PREDICTABLE, IN RAW COORDINATES; HERE ONE CONSTANT VECTOR ON A KNOWN COORDINATE",
            radius="EXACT FOR INDEPENDENT ISOTROPIC GAUSSIAN FIT ROWS WITH KNOWN SIGMA ONLY",
            pilot="MU = 0 IS READ BY THE GENERATOR, THE TRUE-CENTRE ARM AND THE COVERAGE DIAGNOSTIC ONLY"),
        factor=dict(
            formula="(1 + TANH(A'(X - CENTRE))) / (1 + MIN(1, RADIUS ||A||))",
            coordinates="RAW; NO SPATIAL NORMALIZATION, WHITENING, MONITORING REFIT OR PLUG-IN COVARIANCE"),
        bounds=dict(
            given_good_fit="P(CROSS 1 / ALPHA0 | FIT) <= ALPHA0 FOR EACH FIT WITH ||MU - MUHAT|| <= RADIUS",
            unconditional="P(CROSS 1 / ALPHA0) <= ALPHA0 + DELTA = ALPHA OVER FIT AND EPOCH",
            true_centre="P(CROSS 1 / ALPHA) <= ALPHA; ORACLE CENTRE",
            uncorrected="NONE; SAME NUMERIC THRESHOLD AS THE TRUE-CENTRE ARM",
            estimates="OBSERVED RISKS ARE FINITE-SAMPLE ESTIMATES AND DO NOT ESTABLISH FORMAL VALIDITY"),
        streams=dict(
            key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE, STREAM, BASE)); ROLE AND STREAM CODES FROM 1",
            namespace=NAMESPACE, roles=ROLES, streams=STREAMS,
            fit="ONE DIRECT DRAW OF THE SUFFICIENT FIT MEAN N(MU, SIGMA^2 I / N_FIT) PER BASE",
            pairing="THE ARMS, STATISTICS AND SIGNS OF A BASE SHARE ITS FIT MEAN AND ROW NOISE"),
        starts=dict(
            days=e0.START_DAYS, weights=e0.START_WEIGHTS, weight_sum=math.fsum(e0.START_WEIGHTS),
            unstarted="A START NOT YET REACHED STAYS AT VALUE 1"),
        clock=dict(length=LENGTH, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP, useful_loss="DAY - 125",
                   hit="FIRST DAY AT OR ABOVE THE THRESHOLD, ONCE PER PATH"),
        alternative=dict(
            shifts=SHIFTS["ALT"], coordinate=1, persistence="FROM ONSET TO THE LAST DAY",
            scope="ONE-SIDED POSITIVE CONTROL: THE COEFFICIENT TARGETS THE PLUS SHIFT, SO MINUS IS THE WRONG SIDE"),
        readings=[labels(arm, statistic, sizes["n_fit"]) for arm, statistic in product(ARMS, STATISTICS)],
        contrast=f"{CORRECTED} MINUS {RAW}",
        power_cost=dict(
            log_penalty_per_active_day=math.log1p(adjustment), extra_log_threshold=math.log(ALPHA / alpha0),
            reading="THE CORRECTION CAN ONLY LOWER A PATH AND RAISE ITS THRESHOLD; HITS CAN BE LATER OR LOST"),
        uncertainty=dict(
            hold="WILSON 95, POINTWISE, OVER INDEPENDENT FIT/EPOCH BASES; UNDEFINED WHEN THE DENOMINATOR IS ZERO",
            alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS; SIGN COLUMNS ARE DIAGNOSTICS",
            paired="NORMAL 95 OVER BASES, NO MULTIPLICITY CORRECTION; ZERO WIDTH WHEN NO BASE DIFFERS"),
        not_run=("ESTIMATED_SIGMA", "PREDICTABLE_DIRECTION", "PAGE", "CAL_CUTOFFS", "HEAVY_TAILS", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day I09 confidence-ball correction for a fitted centre.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or sizes["n_fit"] < 1 or min(sizes["n_hold"], sizes["n_alt"]) < 2:
        parser.error("need a new output directory, seed >= 0, n_fit >= 1 and at least two HOLD and ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True, allow_nan=False)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
