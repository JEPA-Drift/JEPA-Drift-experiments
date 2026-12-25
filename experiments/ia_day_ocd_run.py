"""IA-day D1: the ocd components as one jointly calibrated finite-epoch bank beside two small LR-JS bridge arms.

Source: Chen, Wang and Samworth, doi:10.1111/rssb.12447, Algorithm 1, through experiments.ia_day_ocd.
Clock: days are one-based; every arm accumulates evidence from an empty state on day 65 and is scored on days 65..375.
Days 1..64 only feed the strictly earlier directions and divisors of the bridge arms; nothing restarts at the onset.
Order: plan, DEV_NULL profile, NORM scales, CAL cutoffs, HOLD risk, then ALT; each table is saved before the next role.
Reading: rows are whitened by an estimated FIT map and one null stratum changes scale, so they are not N(0, I) rows.
Patience levels hold for N(0, I) rows only; they are reported apart and are neither cutoffs nor false-positive rates.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    ALT_ROLES, K20, K97, RAW_FIXED, SEED, WEAK_J, apply_method, describe, make_source, read_only, realize, root_seed)
from experiments.ia_day_ocd import ACCESS, COMPONENTS, ocd_path, signed_grid
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, SCENARIOS, calibrate, declared_cells
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant_run import SIZES as PILOT_SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

OCD_BANK, RAW_OCD, PROFILE_ROLE = "OCD_BANK", "OCD_COMPONENTS", "DEV_NULL"
ARMS = MappingProxyType({
    "RAW_LR_JS": dict(input="STATIC_G0", role="BRIDGE", source="LR_JS PAGE BANK"),
    "PHYSICAL_RMS_LR_JS": dict(input="DYNAMIC_G0", role="BRIDGE", source="LR_JS PAGE BANK AFTER PHYSICAL RMS"),
    OCD_BANK: dict(input="STATIC_G0", role="COMPARATOR", source="DOI 10.1111/RSSB.12447 ALGORITHM 1")})
BETA = math.sqrt(2.0 * WEAK_J)
PATIENCE = 5000
STATE_COPIES, MEMORY_LIMIT, TIME_LIMIT = 4, 64 * 2 ** 20, 900.0
SIZES = MappingProxyType(dict(n_norm=64, **PILOT_SIZES))
SCORED_DAYS = LENGTH - SCORE_START + 1


def state_bytes(paths, width):
    """Declared ceiling on the bytes held by one ocd step: the tail sums and the temporaries of the same shape."""
    return STATE_COPIES * 8 * paths * signed_grid(width, BETA).size * width * width


def batch_paths(width):
    """Paths scored at once: the common batch, reduced until the ocd state fits MEMORY_LIMIT."""
    return min(BATCH_PATHS, MEMORY_LIMIT // state_bytes(1, width))


def planned_paths(sizes):
    """Scored paths of a full run: every null stratum of NORM, CAL and HOLD, then both signs of every ALT scenario."""
    nulls = sizes["n_norm"] + sizes["n_cal"] + sizes["n_hold"]
    return len(NULL_CELLS) * nulls + 2 * len(SCENARIOS) * sizes["n_alt"]


def labels(arm):
    """Identity columns of one arm: its input rows, role and source."""
    return dict(arm=arm, **ARMS[arm])


def ocd_components(operators, observed):
    """(paths, LENGTH, 3) raw ocd components of the FIT-whitened rows: empty state on day 65 and zero before it."""
    if observed.fit is not operators.fit:
        raise ValueError("operators were fitted on another FIT")
    rows, burn = operators.transform(ARMS[OCD_BANK]["input"], observed.rows)[0], SCORE_START - 1
    return np.pad(ocd_path(rows[:, burn:], BETA), ((0, 0), (burn, 0), (0, 0)))


def bank_path(components, scales):
    """(paths, LENGTH) largest component in units of its frozen NORM scale, the only ocd score that is calibrated."""
    return (components / scales).max(axis=-1)


def score(operators, scales, observed, role, ledger):
    """{arm: (paths, LENGTH) path} of ARMS on the same rows, with the raw ocd components under RAW_OCD."""
    paths, clock = {}, partial(timed, ledger, observed.rows.shape[2], role)
    for arm, spec in ARMS.items():
        with clock(arm, len(observed.rows)):
            if arm == OCD_BANK:
                paths[RAW_OCD] = ocd_components(operators, observed)
                paths[arm] = bank_path(paths[RAW_OCD], scales)
            else:
                paths[arm] = apply_method(partial(operators.path, spec["input"]), observed)
    return paths


def batches(source, cells, role, n, ledger):
    """Yield (name, observed) over bounded batches of n bases; cells share the bases and no truth is passed on."""
    signs = 2 if role in ALT_ROLES else 1
    size = batch_paths(source.width) // signs
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for name, cell in cells.items():
            with timed(ledger, source.width, role, "SOURCE", signs * len(bases)):
                observed, _ = realize(source, cell, role, bases)
            yield name, observed


def cohort(source, operators, scales, cells, role, n, reduce, ledger):
    """{(cell name, arm): reduce(arm, path)} with bases last; RAW_OCD keeps the (3, paths) component epoch maxima."""
    parts = {}
    for name, observed in batches(source, cells, role, n, ledger):
        for arm, path in score(operators, scales, observed, role, ledger).items():
            value = path_maxima(path).T if arm == RAW_OCD else reduce(arm, path)
            parts.setdefault((name, arm), []).append(value)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def norm_scales(source, operators, nulls, n, ledger):
    """(read-only scales (3,), {stratum: medians}): largest stratum median of the NORM epoch maxima per component."""
    parts = {}
    for stratum, observed in batches(source, nulls, "NORM", n, ledger):
        with timed(ledger, source.width, "NORM", OCD_BANK, len(observed.rows)):
            parts.setdefault(stratum, []).append(path_maxima(ocd_components(operators, observed)))
    medians = {stratum: np.median(np.concatenate(values), axis=0) for stratum, values in parts.items()}
    scales = np.max(list(medians.values()), axis=0)
    if not (scales > 0.0).all():
        raise ValueError(f"NORM scales must be positive, got {scales}")
    return read_only(scales), medians


def patience_levels(width, gamma=PATIENCE):
    """{component: level} whose joint >= rule has mean run length at least gamma on N(0, I) rows, by a union bound.

    Over 2 gamma days, all anchors and all signed scales, each component reaches its level with probability at most
    1 / 4. OFF_SPARSE has no level because this bound does not use its hard threshold.
    """
    count = 16.0 * width * gamma
    x = 2.0 * math.log(count * math.log2(2 * width))
    return {"DIAGONAL": math.log(count * math.log2(4 * width)),
            "OFF_DENSE": width - 1 + x + math.sqrt(2.0 * (width - 1) * x)}


def profile_rows(source, operators, nulls, sizes, limit):
    """One DEV_NULL row per suite from one full batch, with the projected seconds of the whole plan."""
    ledger, stratum, n = [], next(iter(nulls)), batch_paths(source.width)
    cohort(source, operators, np.ones(len(COMPONENTS)), {stratum: nulls[stratum]}, PROFILE_ROLE, n,
           lambda arm, path: path_maxima(path), ledger)
    rows, planned = cost_rows(ledger), planned_paths(sizes)
    projected = planned * sum(row["seconds_per_path"] for row in rows)
    return [dict(row, batch_paths=n, state_bytes=state_bytes(n, source.width), planned_paths=planned,
                 projected_total_seconds=projected, limit_seconds=limit, within_limit=projected <= limit)
            for row in rows]


def norm_rows(scales, medians, n):
    """One row per ocd component: its frozen scale and the stratum medians behind it."""
    return [dict(
        component=component, scale=float(scales[c]), rule="LARGEST_STRATUM_MEDIAN_OF_EPOCH_MAXIMA", n_norm=n,
        scored_days=SCORED_DAYS,
        **{f"median_{stratum.lower()}": float(values[c]) for stratum, values in medians.items()})
        for c, component in enumerate(COMPONENTS)]


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha with its stratum cutoffs and the CAL exceedances of the binding cutoff."""
    rows = []
    for arm, record in ((arm, record) for arm, records in cuts.items() for record in records):
        events = {f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0]
                  for stratum in NULL_CELLS}
        rows.append(dict(**labels(arm), **record, scored_days=SCORED_DAYS, **events))
    return rows


def hold_rows(cuts, hold):
    """One HOLD row per arm, alpha and stratum: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in NULL_CELLS:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **labels(arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n,
                scored_days=SCORED_DAYS, events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def patience_rows(width, hold):
    """Diagnostic counts of HOLD epochs whose raw component reaches its patience level; no decision reads them."""
    rows = []
    for (component, level), stratum in product(patience_levels(width).items(), NULL_CELLS):
        maxima = hold[stratum, RAW_OCD][COMPONENTS.index(component)]
        rows.append(dict(
            component=component, stratum=stratum, patience_days=PATIENCE, level=level, n_hold=len(maxima),
            epochs_at_or_above=int((maxima >= level).sum()), status="DIAGNOSTIC_LEVEL_NOT_A_CUTOFF_NOT_A_FPR"))
    return rows


def outcome_rows(cells, cuts, hits, risk):
    """One ALT row per scenario, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (scenario, stratum), arm in product(SCENARIOS.items(), ARMS):
        for record, days in zip(cuts[arm], hits[scenario, arm]):
            matched, (category, loss) = null[arm, record["nominal_alpha"], stratum], endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(arm), scenario=scenario, declared_j=cells[scenario].j, null_stratum=stratum,
                **{name: record[name] for name in CUT}, hold_risk=matched["risk"],
                max_stratum_hold_risk=matched["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base ocd-minus-bridge differences at a common nominal alpha, signs averaged first."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    references = [arm for arm in ARMS if arm != OCD_BANK]
    for (scenario, stratum), reference, (m, record) in product(
            SCENARIOS.items(), references, enumerate(cuts[OCD_BANK])):
        alpha = record["nominal_alpha"]
        values, other = (base_outcomes(hits[scenario, arm][m]) for arm in (OCD_BANK, reference))
        rows += [dict(
            scenario=scenario, null_stratum=stratum, arm=OCD_BANK, reference=reference, nominal_alpha=alpha,
            attainable=record["attainable"], outcome=outcome, n_base=len(values[outcome]),
            **mean_interval(values[outcome] - other[outcome]), arm_hold_risk=null[OCD_BANK, alpha, stratum],
            reference_hold_risk=null[reference, alpha, stratum],
            comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY") for outcome in values]
    return rows


def run_comparison(source, cells, save, sizes, limit=TIME_LIMIT, profile_only=False):
    """Save each table as it completes and return the status; a projection over the limit stops before NORM."""
    operators, ledger = fit_operators(source.fit), []
    nulls = {stratum: cells[scenario] for stratum, scenario in NULL_CELLS.items()}
    profile = profile_rows(source, operators, nulls, sizes, limit)
    save("PROFILE", profile)
    if profile_only or not profile[0]["within_limit"]:
        return "PROFILE_ONLY" if profile_only else "OVER_TIME_LIMIT"
    scales, medians = norm_scales(source, operators, nulls, sizes["n_norm"], ledger)
    save("NORM", norm_rows(scales, medians, sizes["n_norm"]))
    run = partial(cohort, source, operators, scales)
    cal = run(nulls, "CAL", sizes["n_cal"], lambda arm, path: path_maxima(path), ledger)
    cuts = MappingProxyType({arm: calibrate({name: cal[name, arm] for name in nulls}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = run(nulls, "HOLD", sizes["n_hold"], lambda arm, path: first_hits(path, cuts[arm]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    save("PATIENCE", patience_rows(source.width, hold))
    hits = run(cells, "ALT", sizes["n_alt"],
               lambda arm, path: first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1), ledger)
    save("OUTCOMES", outcome_rows(cells, cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))
    save("COST", cost_rows(ledger))
    return "COMPLETE"


def design_record(seed, cells, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    width = cells[RAW_FIXED].width
    base, roles = describe(seed, tuple(cells.values())), ("FIT", PROFILE_ROLE, "NORM", "CAL", "HOLD", "ALT")
    return dict(
        base, stage="IA_DAY_D1_OCD_FINITE_EPOCH", status="EXPLORATORY_PILOT", initial=cells[RAW_FIXED].name,
        dimension=width, sizes=dict(sizes), size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM",
        numpy=np.__version__, scenarios=dict(SCENARIOS), arms={arm: labels(arm) for arm in ARMS},
        role_roots={role: str(root_seed(seed, width, role, "NOISE")) for role in roles},
        ocd=dict(
            components=COMPONENTS, access=dict(ACCESS), beta=BETA,
            beta_rule="SQRT(2 J) AT THE SMALLEST GRID J, IN POPULATION-WHITENED UNITS; COMMON TO EVERY SCENARIO",
            score="MAX OVER COMPONENTS OF COMPONENT / NORM SCALE, CALIBRATED JOINTLY",
            scales="PER COMPONENT, LARGEST STRATUM MEDIAN OF NORM EPOCH MAXIMA, FROZEN BEFORE CAL",
            tail="ITS LENGTH READS THE CURRENT ANCHOR COORDINATE, AS IN THE SOURCE; NO MEAN OR SCALE IS FITTED ONLINE",
            departures="ESTIMATED FIT CENTER AND WHITENING; THE QUARTER_X2 STRATUM IS NOT N(0, I)"),
        patience=dict(
            days=PATIENCE, levels=patience_levels(width), rows="N(0, I) ONLY",
            use="DIAGNOSTIC TABLE ONLY; NEVER A CUTOFF AND NEVER AN EPOCH FPR",
            origin="UNION BOUND DERIVED IN THIS MODULE; NOT CHECKED AGAINST THE CONSTANTS PRINTED IN THE SOURCE"),
        clock=dict(
            base["clock"], evidence_start=SCORE_START, scored_days=SCORED_DAYS, hit="FIRST_STRICT_GT", onset_reset=False,
            exposure="EVERY ARM STARTS EMPTY ON DAY 65 AND IS SCORED ON DAYS 65..375",
            prefix="DAYS 1..64 FEED EARLIER-ROW DIRECTIONS AND DIVISORS ONLY; OCD DOES NOT READ THEM"),
        calibration=dict(
            base["calibration"], strata=dict(NULL_CELLS), score="EPOCH MAXIMUM OF ONE PATH PER ARM",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        limits=dict(
            batch_paths=batch_paths(width), state_bytes=state_bytes(batch_paths(width), width),
            memory_bytes=MEMORY_LIMIT, seconds=limit, rule="ONE DEV_NULL BATCH IS TIMED AND PROJECTED BEFORE NORM"),
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            scope="CONDITIONAL ON ONE FIT, THE NORM SCALES AND THE CUTOFFS"),
        not_run=("WEAK_J", "OTHER_SPECTRA", "SPARSE_PHYSICAL_SUPPORT", "INFO_PREFIX_FULL_CONTROLS"))


def known_cost(path):
    """Whether path is the saved PROFILE table of a K20 run, which K97 requires."""
    if path is None or not path.is_file():
        return False
    table = pd.read_csv(path)
    return {"K", "seconds_per_path"} <= set(table) and set(table["K"]) == {K20}


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day finite-epoch ocd comparison.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimension", type=int, choices=(K20, K97), default=K20)
    parser.add_argument("--k20-profile", type=Path, help="PROFILE.csv of a K20 run, required by --dimension 97")
    parser.add_argument("--profile-only", action="store_true", help="time one DEV_NULL batch and stop")
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if (args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 1
            or sizes["n_alt"] < 2):
        parser.error("need a new output directory, seed >= 0, a positive limit, positive counts and two ALT bases")
    if args.dimension == K97 and not known_cost(args.k20_profile):
        parser.error("--dimension 97 needs --k20-profile, the PROFILE.csv of a K20 run")
    args.output.mkdir(parents=True)
    cells = declared_cells(args.dimension)
    metadata = json.dumps(design_record(args.seed, cells, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_comparison(make_source(args.seed, args.dimension), cells, save, sizes, args.max_seconds,
                            args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())
