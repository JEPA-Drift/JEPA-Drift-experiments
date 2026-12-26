"""IA-day I10: scalar controls that isolate the conditional symmetry requirement of the factor 1 + tanh(a_t X_t).

Requirement: with a_t fixed by strictly earlier rows, E[F_t | past] = 1 if X_t is symmetric about 0 GIVEN THE PAST.
Failures: a zero conditional mean without symmetry (IID_SKEWED) and a symmetric marginal without conditional symmetry
(MARKOV_FAIR_SIGN) both give E[F_t | past] > 1 in every stratum, so the product from day 65 is no test martingale.
Reading: LAW holds exact one-day expectations; HOLD holds observed crossings on days 65..375. A mean above 1 does not
fix the crossing rate, and E log F is a separate quantity that can be negative while E F > 1.
Order: DESIGN and LAW precede every draw. The true centre is known, so the I09 factor is used with radius 0.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_ia_i09 as i09
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import mean_interval
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import LENGTH
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

SEED, NAMESPACE, N_HOLD = 2026122610, 0x493130, 2048
ALPHA, THRESHOLD, STAY = 0.05, 20.0, 0.90
MONITORED, PREVIOUS = slice(SCORE_START - 1, LENGTH), slice(SCORE_START - 2, LENGTH - 1)


class Law(NamedTuple):
    """Two-point stationary chain: values (low, high), stationary probabilities and one transition row per value."""
    values: tuple
    marginal: tuple
    transition: tuple
    assumption: str


FAIR, SKEWED, MARKOV = FAMILIES = "IID_FAIR_SIGN", "IID_SKEWED", "MARKOV_FAIR_SIGN"
LAWS = MappingProxyType({
    FAIR: Law((-1.0, 1.0), (0.5, 0.5), ((0.5, 0.5),) * 2, "IID SIGNS; P(+1) = P(-1) = .5"),
    SKEWED: Law((-2.0, 0.5), (0.2, 0.8), ((0.2, 0.8),) * 2, "IID; P(.5) = .8, P(-2) = .2; NOT SYMMETRIC ABOUT 0"),
    MARKOV: Law((-1.0, 1.0), (0.5, 0.5), ((STAY, 1.0 - STAY), (1.0 - STAY, STAY)),
                "STATIONARY SIGN CHAIN, FAIR START, P(STAY) = .9; THE PAST ACTS THROUGH THE PREVIOUS SIGN ONLY")})
FIXED, LAGGED = "FIXED_PLUS_ONE", "PREVIOUS_OBSERVATION"
READINGS = MappingProxyType({
    "FAIR_FIXED": (FAIR, FIXED),
    "SKEWED_FIXED": (SKEWED, FIXED),
    "FAIR_LAGGED": (FAIR, LAGGED),
    "MARKOV_LAGGED": (MARKOV, LAGGED)})


def conditional_atoms(family):
    """{previous value: [(previous, x, probability)]}; None averages over the stationary previous value."""
    law = LAWS[family]
    strata = {previous: [(previous, x, p) for x, p in zip(law.values, row)]
              for previous, row in zip(law.values, law.transition)}
    mixed = [(previous, x, weight * p) for atoms, weight in zip(strata.values(), law.marginal)
             for previous, x, p in atoms]
    return {None: mixed, **strata}


def step_moments(atoms, policy):
    """Exact one-day moments of X and F over weighted atoms; the log factor mean is separate from the factor mean."""
    mass = {}
    for _, x, p in atoms:
        mass[x] = mass.get(x, 0.0) + p
    factors = [(1.0 + math.tanh((1.0 if policy == FIXED else previous) * x), p) for previous, x, p in atoms]
    mean = math.fsum(p * x for x, p in mass.items())
    return dict(
        symmetric_about_zero=all(math.isclose(p, mass.get(-x, 0.0)) for x, p in mass.items()),
        x_mean=mean, x_variance=math.fsum(p * (x - mean) ** 2 for x, p in mass.items()),
        positive_probability=math.fsum(p for x, p in mass.items() if x > 0.0),
        same_sign_probability=math.fsum(p for previous, x, p in atoms if previous * x > 0.0),
        factor_mean=math.fsum(p * f for f, p in factors),
        log_factor_mean=math.fsum(p * math.log(f) for f, p in factors))


def labels(name):
    """Identity columns; the .05 bound needs conditional symmetry in every stratum, else 20 is a numeric diagnostic."""
    family, policy = READINGS[name]
    strata = conditional_atoms(family).values()
    analytic = all(step_moments(atoms, policy)["symmetric_about_zero"] for atoms in strata)
    return dict(
        reading=name, family=family, coefficient=policy, analytic=analytic, threshold=THRESHOLD,
        null_bound=ALPHA if analytic else None, threshold_role="VILLE_BOUND" if analytic else "DIAGNOSTIC_ONLY")


def law_rows():
    """Exact rows per reading: the first factor on day 65, then one day given each previous value; no draw is used."""
    rows = []
    for name, (family, policy) in READINGS.items():
        law = LAWS[family]
        probabilities = {None: 1.0, **dict(zip(law.values, law.marginal))}
        for previous, atoms in conditional_atoms(family).items():
            rows.append(dict(
                **labels(name), condition="FIRST_STEP" if previous is None else "GIVEN_PREVIOUS_DAY",
                previous_value=previous, condition_probability=probabilities[previous],
                **step_moments(atoms, policy), assumption=law.assumption))
    return rows


def generator(seed, family, base):
    """Local generator of one path stream and base."""
    key = (FAMILIES.index(family) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def draw_rows(seed, family, bases):
    """(B, LENGTH) paths: day 1 from the stationary law, then each day from the transition row of the previous value."""
    law = LAWS[family]
    uniform = np.stack([generator(seed, family, base).random(LENGTH) for base in bases])
    high, state = np.array(law.transition)[:, 1], np.empty(uniform.shape, dtype=int)
    state[:, 0] = uniform[:, 0] < law.marginal[1]
    for t in range(1, LENGTH):
        state[:, t] = uniform[:, t] < high[state[:, t - 1]]
    return np.array(law.values)[state]


def coefficients(rows, policy):
    """(B, H) predictable coefficient: one, or the observation of the previous day with zero on day 1."""
    if policy == FIXED:
        return np.ones_like(rows)
    lagged = np.zeros_like(rows)
    lagged[:, 1:] = rows[:, :-1]
    return lagged


def log_increments(rows, policy):
    """(B, H) log F from the I09 factor in dimension one, true centre zero and radius zero."""
    return i09.log_factor(rows[..., None], (0.0,), coefficients(rows, policy)[..., None], 0.0)


def first_days(increments):
    """(B,) first one-based day with the product from day 65 at or above the threshold, or -1."""
    index = first_alarm(e0.start_products(increments, (SCORE_START,))[0], THRESHOLD)
    return np.where(index < 0, -1, index + 1)


def moment_rows(name, rows, increments):
    """Observed checks: time averages per base with intervals over bases, then pooled conditional means with counts."""
    now, previous = rows[:, MONITORED], rows[:, PREVIOUS]
    log_f = increments[:, MONITORED]
    factor = np.exp(log_f)
    daily = dict(
        X_MEAN=now, POSITIVE_FREQUENCY=now > 0.0, SAME_SIGN_RATE=now * previous > 0.0, FACTOR_MEAN=factor,
        LOG_FACTOR_MEAN=log_f)
    out = [dict(
        **labels(name), statistic=statistic, previous_value=None, unit="BASE_TIME_AVERAGE", n_base=len(values),
        n_pairs=values.size, **mean_interval(values.mean(axis=1))) for statistic, values in daily.items()]
    for value in LAWS[READINGS[name][0]].values:
        chosen = previous == value
        out.append(dict(
            **labels(name), statistic="FACTOR_MEAN", previous_value=value, unit="POOLED_PAIRS_DESCRIPTIVE",
            n_base=int(chosen.any(axis=1).sum()), n_pairs=int(chosen.sum()), estimate=float(factor[chosen].mean()),
            lower=math.nan, upper=math.nan))
    return out


def run_study(seed, save, n_hold):
    """Save the exact LAW before any draw, then observed crossings and moments of the same paths."""
    save("LAW", law_rows())
    paths = {family: draw_rows(seed, family, range(n_hold)) for family in FAMILIES}
    increments = {name: log_increments(paths[family], policy) for name, (family, policy) in READINGS.items()}
    save("HOLD", [dict(**labels(name), **i09.rate("crossing", (first_days(values) > 0).sum(), n_hold))
                  for name, values in increments.items()])
    save("MOMENTS", [row for name, values in increments.items()
                     for row in moment_rows(name, paths[READINGS[name][0]], values)])


def design_record(seed, n_hold):
    """JSON-ready plan, written before any draw."""
    return dict(
        stage="IA_DAY_I10_SYMMETRY_CONTROLS", status="EXPLORATORY; PRESPECIFIED SCALAR CONTROLS", seed=seed,
        n_hold=n_hold, size_profile="DEFAULT" if n_hold == N_HOLD else "CUSTOM", numpy=np.__version__,
        clock=dict(length=LENGTH, first_day=SCORE_START, last_day=LENGTH, start="FIXED; PRODUCT FROM DAY 65",
                   warmup="DAY 64 IS DRAWN, SO THE LAGGED COEFFICIENT OF DAY 65 READS A REAL OBSERVATION"),
        factor=dict(formula="1 + TANH(A_T X_T)", centre="TRUE CENTRE 0, KNOWN", radius=0.0,
                    coefficients={FIXED: "A_T = 1", LAGGED: "A_T = X_(T-1)"}),
        laws={family: law._asdict() for family, law in LAWS.items()},
        readings=[labels(name) for name in READINGS],
        requirement="SYMMETRY ABOUT 0 GIVEN THE PAST; NEITHER A ZERO MEAN NOR A SYMMETRIC MARGINAL IS ENOUGH",
        threshold="FIRST DAY AT OR ABOVE 20 FOR ALL READINGS; THE .05 VILLE BOUND HOLDS FOR ANALYTIC READINGS ONLY",
        streams=dict(
            key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(FAMILY, BASE)); FAMILY CODES FROM 1",
            namespace=NAMESPACE, families=FAMILIES,
            pairing="FAIR_FIXED AND FAIR_LAGGED READ THE SAME PATHS; THE OTHER FAMILIES HAVE THEIR OWN STREAMS"),
        tables=dict(
            LAW="EXACT ONE-DAY EXPECTATIONS; NO DRAW. E F ABOVE 1 DOES NOT GIVE A CROSSING RATE; E LOG F IS SEPARATE",
            HOLD="OBSERVED CROSSINGS ON DAYS 65..375; WILSON 95, POINTWISE, OVER INDEPENDENT BASES",
            MOMENTS="BASE_TIME_AVERAGE: NORMAL 95 OVER BASES. POOLED_PAIRS_DESCRIPTIVE: SERIAL PAIRS, NO INTERVAL"),
        not_run=("FITTED_CENTRE", "ALTERNATIVE", "CAL_CUTOFFS", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day I10 conditional symmetry failure controls.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--n-hold", type=int, default=N_HOLD)
    args = parser.parse_args(argv)
    if args.output.exists() or args.seed < 0 or args.n_hold < 2:
        parser.error("need a new output directory, seed >= 0 and at least two HOLD bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, args.n_hold), indent=2, sort_keys=True, allow_nan=False)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, args.n_hold)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
