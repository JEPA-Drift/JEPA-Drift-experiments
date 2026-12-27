"""DEC27 IA C13 DEV driver: an information-access ladder on one held-out C07 K20 target condition.

Exact: the known-shift log LR, from the true onset or under the C07 start mixture, reads the true signed shift.
Finite prior: the C07 D64 start mixture on true-null rows and on rows whitened by the independent C07 FIT.
Working: past-only R1 increments of the 64-row mean window on the same FIT rows, identity or rolling covariance.
Scope: the full R1 detector also has a dynamic RMS and a Page bank over windows; neither is compared here.
Reading: nats over days 126..250, a window that only the measurement knows; neither a delay nor an alarm risk.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import math
import sys
from functools import partial
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec27_ia_c07 as kernel
from experiments import dec27_ia_c07_run as c07
from experiments import ia_day_variance_score as r1
from experiments.audit_shape_runner import LENGTH, ONSET, USEFUL_LAST, mean_interval
from experiments.ia_day_design import K20, RAW_FIXED, read_only
from experiments.ia_day_prior_lr import FinitePrior
from experiments.pca_info_direction import gaussian_increments
from experiments.pca_info_direction_run import cost_rows, timed
from jepadrift.pipelines import save_fair_csv

ROLE, MAX_BASES, MEAN_WINDOW = "DEV_ALT", c07.SIZES["DEV_ALT"], 64
DAYS, MEMBER = USEFUL_LAST - ONSET + 1, r1.WINDOWS.index(MEAN_WINDOW)
FINAL_RULE = "CAL, HOLD AND ALT ARE REFUSED HERE; THEY NEED A SEPARATELY FROZEN FRESH ROOT"
UNIT = FinitePrior([[1.0]], [1.0])
IDENTITY, ROLLING = COVARIANCES = ("IDENTITY", "SHRUNK_ROLLING")
KNOWN_ONSET, KNOWN_SHIFT = "KNOWN_SHIFT_KNOWN_ONSET", "KNOWN_SHIFT_START_MIXTURE"
D64_NULL, D64_FIT = "D64_TRUE_NULL_START_MIXTURE", "D64_FIT_START_MIXTURE"
WORKING = MappingProxyType({IDENTITY: "WORKING_IDENTITY_START_MIXTURE", ROLLING: "WORKING_ROLLING_START_MIXTURE"})
FIELDS = ("reading", "direction_access", "start_access", "null_access", "deployable")
GRID, FITTED = "PRESPECIFIED_GRID", "INDEPENDENT_FIT"
DICTIONARY = "D64_AT_THE_TARGET_RAW_J"
ARMS = MappingProxyType({
    KNOWN_ONSET: ("EXACT_KNOWN_SHIFT_LOG_LR", "TRUE_SIGNED_SHIFT", "TRUE_ONSET", "TRUE_NULL", False),
    KNOWN_SHIFT: ("EXACT_KNOWN_SHIFT_START_MIXTURE_LOG_LR", "TRUE_SIGNED_SHIFT", GRID, "TRUE_NULL", False),
    D64_NULL: ("FINITE_PRIOR_LOG_CAPITAL", DICTIONARY, GRID, "TRUE_NULL", False),
    D64_FIT: ("FINITE_PRIOR_WORKING_LOG_CAPITAL", DICTIONARY, GRID, FITTED, True),
    **{arm: ("WORKING_ADDITIVE_LOG_CAPITAL", "PAST_ROWS_ONLY", GRID, FITTED, True) for arm in WORKING.values()}})
CONTRASTS = MappingProxyType({
    "ONSET_ACCESS_COST": (KNOWN_ONSET, KNOWN_SHIFT),
    "DIRECTION_ACCESS": (KNOWN_SHIFT, D64_NULL),
    "NULL_GEOMETRY": (D64_NULL, D64_FIT),
    "DICTIONARY_VS_PAST_ONLY_DIRECTION": (D64_FIT, WORKING[IDENTITY]),
    "WORKING_COVARIANCE": (WORKING[ROLLING], WORKING[IDENTITY])})
OPENING, CLOSING, CHANGE, ADDITIVE = OUTCOMES = (
    "LOG_CAPITAL_DAY_125", "LOG_CAPITAL_DAY_250", "LOG_CAPITAL_CHANGE_126_250", "INCREMENT_SUM_126_250")
CANCELLED = "NONE: THE TWO SIGNS CANCEL THE NOISE, SO EVERY BASE EQUALS THE EXACT EXPECTATION"


def signed_world(role, bases):
    """(read-only raw paths (2B, H, K), signed shifts (2B, K), entries (B,), shifts (B, K)) on C07 DEV_ALT keys."""
    if role != ROLE:
        raise ValueError(f"role {role!r} is not {ROLE}: {FINAL_RULE}")
    if not bases or min(bases) < 0 or max(bases) >= MAX_BASES:
        raise ValueError(f"bases must lie in 0..{MAX_BASES - 1}, the existing C07 DEV keys")
    entries, shifts = c07.draw_targets(role, c07.HELD_OUT, bases)
    raw = read_only(c07.signed_paths(c07.noise(role, bases), shifts))
    return raw, np.concatenate([shifts, -shifts]), entries, shifts


def scalar_rows(increments):
    """(paths, H, 1) rows whose UNIT log factor y - 1/2 is the given increment, so the C07 kernel scores it."""
    return increments[:, :, None] + 0.5


def start_capital(increments, starts, input_tag):
    """(paths, H) log capital of additive increments under the C07 start mixture, unopened starts included."""
    return kernel.start_mixture_score(scalar_rows(increments), UNIT, starts, input_tag=input_tag).log_capital


def known_shift_increments(raw, signed):
    """PRIVILEGED (paths, H) exact N(s, I) against N(0, I) log-LR increments s'(x - s / 2) at each true shift s."""
    return gaussian_increments(raw, signed[:, None])


def known_onset_capital(increments):
    """PRIVILEGED (paths, H) log LR of the same increments summed from the true onset, zero before it."""
    return kernel.fixed_start_score(
        scalar_rows(increments), UNIT, ONSET, LENGTH, input_tag=kernel.KNOWN_NULL).log_capital


def finite_prior_capital(raw, whitening, prior, starts, input_tag):
    """(paths, H) log capital of the C07 direction and start mixture on rows in the supplied whitening."""
    return kernel.start_mixture_score(whitening.apply(raw), prior, starts, input_tag=input_tag).log_capital


def working_increments(raw, whitening, covariance):
    """(paths, H) R1 increments of the 64-row mean window, each day from earlier rows only, zero before day 65."""
    if covariance not in COVARIANCES:
        raise ValueError(f"covariance must be one of {COVARIANCES}, got {covariance!r}")
    rows, scores = whitening.apply(raw), []
    identity = np.broadcast_to(np.eye(rows.shape[2]), (rows.shape[1] - r1.BURN, rows.shape[2], rows.shape[2]))
    for path, means in zip(rows, r1.window_means(rows)):
        state = identity if covariance == IDENTITY else r1.past_covariance(path)[0]
        scores.append(r1.working_increments(path[r1.BURN:], *r1.direction(means, state))[:, MEMBER])
    return np.pad(np.stack(scores), ((0, 0), (r1.BURN, 0)))


def score_ladder(raw, signed, scorer, ledger):
    """({arm: log capital}, {working arm: increments}) on the same raw paths; signed shifts reach two arms only."""
    timer, capital, additive = partial(timed, ledger, K20, ROLE), {}, {}
    starts, prior, count = scorer.starts, scorer.priors[kernel.SOURCE_SIZE], len(raw)
    with timer("SHARED_KNOWN_SHIFT_INCREMENTS", count):
        exact = known_shift_increments(raw, signed)
    with timer(KNOWN_ONSET, count):
        capital[KNOWN_ONSET] = known_onset_capital(exact)
    with timer(KNOWN_SHIFT, count):
        capital[KNOWN_SHIFT] = start_capital(exact, starts, kernel.KNOWN_NULL)
    for arm, tag in ((D64_NULL, kernel.KNOWN_NULL), (D64_FIT, kernel.FIT_WHITENED)):
        with timer(arm, count):
            capital[arm] = finite_prior_capital(raw, scorer.whitenings[tag], prior, starts, tag)
    for covariance, arm in WORKING.items():
        with timer(arm, count):
            additive[arm] = working_increments(raw, scorer.whitenings[kernel.FIT_WHITENED], covariance)
            capital[arm] = start_capital(additive[arm], starts, kernel.FIT_WHITENED)
    return capital, additive


def window_readings(capital, additive):
    """{(arm, outcome): (2 signs, bases)} nats; days 126..250 are the generator clock, read after scoring."""
    values = {}
    for arm, path in capital.items():
        opening, closing = path[:, ONSET - 2], path[:, USEFUL_LAST - 1]
        values.update({(arm, OPENING): opening, (arm, CLOSING): closing, (arm, CHANGE): closing - opening})
    for arm, increments in additive.items():
        values[arm, ADDITIVE] = increments[:, ONSET - 1:USEFUL_LAST].sum(axis=1)
    return {key: value.reshape(len(c07.SIGNS), -1) for key, value in values.items()}


def summary_rows(labels, values, cancelled=False):
    """One row per sign, then the per-base sign average with its interval, each with counts of the value's sign."""
    base, unbounded = values.mean(axis=0), dict(lower=math.nan, upper=math.nan)
    interval = dict(unbounded, interval=CANCELLED) if cancelled else dict(mean_interval(base), interval=c07.INTERVAL)
    groups = [(sign, part, dict(unbounded, interval="NONE")) for sign, part in zip(c07.SIGNS, values)]
    return [{**labels, "unit": "NATS", "over": over, "n": len(part), "estimate": float(part.mean()), **bounds,
             "count_positive": int((part > 0.0).sum()), "count_negative": int((part < 0.0).sum()),
             "count_zero": int((part == 0.0).sum())}
            for over, part, bounds in (*groups, ("BASE_SIGNS_AVERAGED", base, interval))]


def arm_rows(values):
    """Signed and per-base readings of every arm, labelled by what the arm reads and what its score is."""
    return [row for (arm, outcome), value in values.items() for row in summary_rows(
        dict(arm=arm, **dict(zip(FIELDS, ARMS[arm])), outcome=outcome), value, arm == KNOWN_ONSET)]


def contrast_rows(values):
    """Paired arm-minus-reference readings on identical raw paths, for every outcome that both arms have."""
    return [row for name, (arm, reference) in CONTRASTS.items() for outcome in OUTCOMES
            if (arm, outcome) in values and (reference, outcome) in values for row in summary_rows(
                dict(contrast=name, arm=arm, reference=reference, outcome=outcome),
                values[arm, outcome] - values[reference, outcome])]


def reference_row(starts):
    """Exact known-shift expectation, per-path deviation and weight cost of the on-grid onset; nothing is sampled."""
    weight, nats = starts.weights[starts.ticks == ONSET].item(), DAYS * c07.J
    return dict(reading="EXACT_KNOWN_SHIFT_GAUSSIAN_EXPECTATION", daily_j=c07.J, days=DAYS, expected_nats=nats,
                per_path_sd=math.sqrt(2.0 * nats), onset_start_weight=weight,
                largest_closing_onset_cost=-math.log(weight), access="GENERATOR_ONLY")


def run_dev(count, save):
    """Score the first count C07 DEV_ALT bases once and save inputs, readings, contrasts and cost."""
    scorer = c07.make_scorer(c07.fit_whitening(c07.noise("FIT", (0,), c07.FIT_ROWS)[0]))
    raw, signed, entries, shifts = signed_world(ROLE, range(count))
    save("INPUTS", c07.selection_rows(c07.HELD_OUT, range(count), entries, shifts, scorer))
    save("GEOMETRY", c07.geometry_rows(scorer))
    save("REFERENCE", [reference_row(scorer.starts)])
    ledger = []
    values = window_readings(*score_ladder(raw, signed, scorer, ledger))
    save("ARMS", arm_rows(values))
    save("CONTRASTS", contrast_rows(values))
    save("COST", cost_rows(ledger))


def design(count):
    """JSON-ready fixed design, written before any path is drawn."""
    return dict(
        domain="DEC27_IA_C13", status="DEV_ONLY_DIAGNOSTIC", bases=count, numpy=np.__version__,
        keys=dict(source=c07.DOMAIN, root=c07.ROOT, roles={name: c07.ROLES[name] for name in ("FIT", ROLE)},
                  reading="EXISTING C07 DEV_ALT KEYS AND THE C07 FIT DRAW, NOT FRESH DATA; NO NULL PATH IS DRAWN",
                  final_roles=FINAL_RULE),
        data=dict(source="SYNTHETIC_IID_GAUSSIAN", width=K20, case=c07.HELD_OUT, target=RAW_FIXED, raw_daily_j=c07.J,
                  signs="BOTH SIGNS SHARE THE NOISE AND ENTRY OF A BASE"),
        window=dict(first_day=ONSET, last_day=USEFUL_LAST, use="MEASUREMENT ONLY; NO DEPLOYED SCORE RECEIVES IT"),
        starts=dict(ticks=c07.START_TICKS, weights="EQUAL", unopened=kernel.CONTRACT["weights"],
                    grid_note=f"TICK {ONSET} IS THE TRUE ONSET, WHICH FAVOURS THIS GRID OVER AN OFF-GRID ONSET"),
        arms={arm: dict(zip(FIELDS, fields)) for arm, fields in ARMS.items()},
        contrasts={name: " MINUS ".join(pair) for name, pair in CONTRASTS.items()},
        working=dict(mean_window=MEAN_WINDOW, covariance_memory=r1.MEMORY, cap=r1.CAP, states=COVARIANCES,
                     scope="WORKING-COVARIANCE DIAGNOSTIC UNDER FIXED FIT WHITENING",
                     outside="DYNAMIC RMS AND THE PAGE WINDOW BANK OF THE FULL R1 DETECTOR"),
        reading=dict(
            exact="THE KNOWN-ONSET EXPECTATION IS DAYS TIMES J; ITS SIGN AVERAGE EQUALS IT ON EVERY BASE",
            prior="THE HELD-OUT TARGET IS NOT A D64 ENTRY, AND THE D64 NORM IS SET BY THE TARGET RAW J",
            working="PLUG-IN GAUSSIAN INCREMENTS; NO LIKELIHOOD-RATIO OR MEAN-ONE CLAIM",
            excluded="LOG GAIN IS NEITHER A DELAY NOR AN EMPIRICAL RISK; NOTHING IS CALIBRATED OR SELECTED"),
        interval=c07.INTERVAL)


def main(argv=None):
    """Command-line entry point: write the design, then the aggregate DEV tables, to a new directory."""
    parser = argparse.ArgumentParser(description="C13 DEV information-access ladder on C07 keys.")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--bases", type=int, default=MAX_BASES, help=f"DEV_ALT bases, 2 to {MAX_BASES}")
    args = parser.parse_args(argv)
    if args.output.exists() or not 2 <= args.bases <= MAX_BASES:
        parser.error(f"need a new output directory and 2 to {MAX_BASES} bases")
    args.output.mkdir(parents=True)
    c07.write_json(args.output / "DESIGN.json", design(args.bases))

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_dev(args.bases, save)
    print(f"DEV_COMPLETE: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
