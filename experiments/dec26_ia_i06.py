"""I06 tolerance-rank calibration: order-statistic ranks with a stated confidence against the standard strict rank.

Law: for iid continuous CAL maxima of one stratum and alarms iff score > M_(k), the risk q = 1 - F(M_(k)) is
Beta(n + 1 - k, k). The tolerance rank is the smallest k with P(q > alpha) <= delta / J over J null strata.
Composite: the largest stratum cutoff is used everywhere. A union bound gives every stratum risk <= alpha with
probability >= 1 - delta over CAL without independent strata; no Beta law is claimed for the composite cutoff itself.
Ties only lower the strict risk. If no finite rank qualifies, the cutoff is infinite, flagged, with rank n + 1.
Order: ranks and every cutoff are written before HOLD or ALT is drawn. HOLD risk is an estimate for one frozen FIT
and CAL realization, not the calibration-tail probability. Crossed FIT and CAL rows and nested CAL sizes are dependent.
I07 (--conditional-replication) repeats this with fresh keys, more FIT draws and CAL panels and a larger common HOLD.
CONDITIONAL describes the spread of attained risk and ALT cost over the CAL panels of each fixed FIT draw.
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
from scipy.stats import beta

from experiments.audit_shape_runner import binding_stratum, endpoint, mean_interval
from experiments.ia_day_calibration_variation import POINTWISE, fit_sources
from experiments.ia_day_design import ALPHAS, K20, apply_method, describe, realize
from experiments.ia_day_joint import strata_cells
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import NULL_CELLS
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LR_FAMILIES, WINDOWS, base_outcomes, day_counts, path_maxima)
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, ARM, N_FIT, N_PANEL, EDGE_N = 2026122606, "DYNAMIC_G0", 2, 2, 256
SIZES = MappingProxyType(dict(n_prefix=512, n_cal=1024, n_hold=1024, n_alt=128))
PILOT, REPLICATION = "I06_PILOT", "I07_CONDITIONAL_REPLICATION"
MODES = MappingProxyType({
    PILOT: MappingProxyType(dict(seed=SEED, n_fit=N_FIT, n_panel=N_PANEL, **SIZES)),
    REPLICATION: MappingProxyType(dict(
        seed=2026122607, n_fit=4, n_panel=6, n_prefix=512, n_cal=1024, n_hold=4096, n_alt=256))})
STANDARD = "STANDARD"
READINGS = MappingProxyType({STANDARD: None, "TOLERANCE_D0.10": 0.10, "TOLERANCE_D0.05": 0.05})
CELL = ("fit_draw", "cal_panel", "n_cal", "nominal_alpha", "reading")
CUT = ("delta", "rank_k", "attainable", "cutoff", "binding_stratum")
GROUP = ("fit_draw", "n_cal", "nominal_alpha", "reading", "stratum")
PANELS = "DESCRIPTIVE_OVER_CAL_PANELS_AT_FIXED_FIT_ON_COMMON_HOLD_NOT_CAL_TAIL_NOT_SIMULTANEOUS"


def order_tail(n, alpha, rank):
    """P(q > alpha) over CAL for one iid continuous stratum at rank 1..n, which is P(Bin(n, 1 - alpha) >= rank)."""
    return beta.sf(alpha, n + 1 - rank, rank)


def tolerance_rank(n, alpha, delta, strata):
    """Smallest rank whose tail is at most delta / strata, or the sentinel n + 1 when even the maximum fails."""
    for name, value in dict(n=n, strata=strata).items():
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
            raise ValueError(f"{name} must be a positive integer, got {value!r}")
    if not 0.0 < alpha < 1.0 or not 0.0 < delta < 1.0:
        raise ValueError("alpha and delta must lie in (0, 1)")
    qualifies = order_tail(n, alpha, np.arange(1, n + 1)) <= delta / strata
    return int(qualifies.argmax()) + 1 if qualifies[-1] else int(n) + 1


def fit_cutoff(maxima, alpha, delta=None):
    """Composite strict cutoff record of {stratum: CAL maxima}; delta None applies the standard strict rank.

    Ties for the binding stratum go to the first one in the order of maxima.
    """
    values = {name: np.asarray(column, dtype=float) for name, column in maxima.items()}
    if not values or not all(isinstance(name, str) and name for name in values):
        raise ValueError("need at least one named null stratum")
    if any(column.ndim != 1 or not len(column) or not np.isfinite(column).all() for column in values.values()):
        raise ValueError("each stratum needs nonempty, finite, one-dimensional CAL maxima")
    if len({len(column) for column in values.values()}) != 1:
        raise ValueError("strata must have the same number of CAL maxima")
    n = len(next(iter(values.values())))
    if delta is None:
        fitted = {name: strict_cutoff(column, alpha) for name, column in values.items()}
        rank, cutoffs = next(iter(fitted.values()))[1], {name: cutoff for name, (cutoff, _) in fitted.items()}
    else:
        rank = tolerance_rank(n, alpha, delta, len(values))
        cutoffs = {name: float(np.sort(column)[rank - 1]) if rank <= n else math.inf
                   for name, column in values.items()}
    binding = binding_stratum(cutoffs)[0]
    return dict(
        n_cal=n, rank_k=rank, attainable=rank <= n, cutoff=cutoffs[binding], binding_stratum=binding,
        **{f"cutoff_{name.lower()}": cutoff for name, cutoff in cutoffs.items()})


def rank_rows(sizes, label="PILOT"):
    """Scalar rank table of the scored sizes, plus the infeasible analytic edge that no detector is scored on."""
    strata, rows = len(NULL_CELLS), []
    designs = [(n, alpha, label) for n, alpha in product((sizes["n_prefix"], sizes["n_cal"]), ALPHAS)]
    designs.append((EDGE_N, ALPHAS[0], "ANALYTIC_EDGE_NOT_SCORED"))
    for (n, alpha, use), (reading, delta) in product(designs, READINGS.items()):
        standard = delta is None
        rank = strict_cutoff(np.arange(n), alpha)[1] if standard else tolerance_rank(n, alpha, delta, strata)
        attainable = rank <= n
        tail = float(order_tail(n, alpha, rank)) if attainable else math.nan
        rows.append(dict(
            use=use, reading=reading, n_cal=n, nominal_alpha=alpha, delta=math.nan if standard else delta,
            n_strata=strata, stratum_level=math.nan if standard else delta / strata, rank_k=rank,
            attainable=attainable, stratum_tail=tail, any_stratum_tail_bound=float(np.minimum(1.0, strata * tail)),
            tail_at_maximum=float(order_tail(n, alpha, n)),
            guarantee="NONE_NO_FINITE_RANK" if not attainable else "MARGINAL" if standard else "TOLERANCE",
            tail_scope="IID_CONTINUOUS_SINGLE_STRATUM_OVER_CAL_DRAWS_NOT_HOLD_RISK"))
    return rows


def cohort(sources, operators, cells, role, n, reduce):
    """{(FIT draw, stratum): reduce(draw, path), bases last} of ARM over bounded batches; all keys share bases."""
    step, parts = BATCH_PATHS // (2 if role == "ALT" else 1), {}
    for start, (draw, source), (stratum, cell) in product(range(0, n, step), enumerate(sources), cells.items()):
        observed, _ = realize(source, cell, role, range(start, min(start + step, n)))
        path = apply_method(partial(operators[draw].path, ARM), observed)
        parts.setdefault((draw, stratum), []).append(reduce(draw, path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def calibration_rows(cal, sizes, n_fit=N_FIT, n_panel=N_PANEL):
    """One row per FIT draw, CAL panel, nested size, alpha and reading; the small size is a prefix of its panel."""
    rows = []
    for draw, panel, n, alpha, (reading, delta) in product(
            range(n_fit), range(n_panel), (sizes["n_prefix"], sizes["n_cal"]), ALPHAS, READINGS.items()):
        first = panel * sizes["n_cal"]
        maxima = {stratum: cal[draw, stratum][first:first + n] for stratum in NULL_CELLS}
        record = fit_cutoff(maxima, alpha, delta)
        rows.append(dict(
            fit_draw=draw, cal_panel=panel, reading=reading, nominal_alpha=alpha,
            delta=math.nan if delta is None else delta, **record,
            **{f"cal_events_{stratum.lower()}": quiet_risk(values, record["cutoff"])[0]
               for stratum, values in maxima.items()}))
    return rows


def indexed(cuts):
    """(FIT draw, position, record) of every frozen cutoff in {FIT draw: records}."""
    return [(draw, m, record) for draw, records in cuts.items() for m, record in enumerate(records)]


def identity(record):
    """Key columns and frozen cutoff columns of one calibration row."""
    return {name: record[name] for name in (*CELL, *CUT)}


def hold_rows(cuts, hold):
    """One row per cutoff and stratum: attained HOLD risk of this frozen realization, with pointwise bounds."""
    rows = []
    for draw, m, record in indexed(cuts):
        group = []
        for stratum in NULL_CELLS:
            days = hold[draw, stratum][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **identity(record), stratum=stratum, n_hold=n, events=events, risk=events / n, wilson_lower=lower,
                wilson_upper=upper, interval_scope=POINTWISE, **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcome_rows(cuts, hits):
    """One ALT row per cutoff and stratum; intervals are over bases after averaging both signs."""
    rows = []
    for (draw, m, record), stratum in product(indexed(cuts), NULL_CELLS):
        days = hits[draw, stratum][m]
        category, loss = endpoint(days)
        useful = category == "USEFUL"
        rows.append(dict(
            **identity(record), stratum=stratum, n_base=days.shape[1], n_paths=days.size, **day_counts(category),
            **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
               for name, value in mean_interval(values).items()},
            recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
            mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base tolerance-minus-standard differences within one FIT, CAL panel, size and alpha, signs averaged first."""
    null, rows = {(*(row[name] for name in CELL), row["stratum"]): row["risk"] for row in risk}, []
    for draw, records in cuts.items():
        position = {tuple(record[name] for name in CELL): m for m, record in enumerate(records)}
        for (key, m), stratum in product(position.items(), NULL_CELLS):
            reference = (*key[:-1], STANDARD)
            if key == reference:
                continue
            values, base = (base_outcomes(hits[draw, stratum][index]) for index in (m, position[reference]))
            rows += [dict(
                **identity(records[m]), reference=STANDARD, stratum=stratum, outcome=outcome,
                reference_attainable=records[position[reference]]["attainable"], n_base=len(values[outcome]),
                **mean_interval(values[outcome] - base[outcome]), hold_risk=null[(*key, stratum)],
                reference_hold_risk=null[(*reference, stratum)], comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK",
                status="EXPLORATORY") for outcome in values]
    return rows


def grouped(rows, names):
    """{values of the named columns: rows}, both in first-seen order."""
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[name] for name in names), []).append(row)
    return groups


def spread(name, values):
    """Descriptive mean, minimum and maximum columns of name; NaN when there is nothing to compare."""
    return {f"{name}_{stat}": float(getattr(np, stat)(values)) if len(values) else math.nan
            for stat in ("mean", "min", "max")}


def conditional_rows(risk, outcomes, paired):
    """One row per fixed FIT draw, size, alpha, reading and stratum, over its CAL panels on the common HOLD.

    Intervals are above (lower > alpha), at or below (upper <= alpha) or straddling; the counts partition panels.
    Differences are tolerance minus standard in the same cell and NaN for the standard reading. An unattainable
    reading keeps its row and counts, flagged, because its zero risk is not evidence of control.
    """
    hold, alt = grouped(risk, GROUP), grouped(outcomes, GROUP)
    gaps, rows = grouped(paired, (*GROUP, "outcome")), []
    for key, group in hold.items():
        draw, n, alpha, reading, stratum = key
        first, reference = group[0], hold[draw, n, alpha, STANDARD, stratum]
        risks = [row["risk"] for row in group]
        record = dict(
            zip(GROUP, key), delta=first["delta"], rank_k=first["rank_k"], attainable=first["attainable"],
            n_panel=len({row["cal_panel"] for row in group}), n_hold=first["n_hold"], **spread("risk", risks),
            risk_sd=float(np.std(risks, ddof=1)), n_risk_above_alpha=sum(value > alpha for value in risks),
            n_interval_above_alpha=sum(row["wilson_lower"] > alpha for row in group),
            n_interval_at_or_below_alpha=sum(row["wilson_upper"] <= alpha for row in group),
            n_interval_straddling_alpha=sum(row["wilson_lower"] <= alpha < row["wilson_upper"] for row in group),
            risk_reading="HOLD_ESTIMATES" if first["attainable"] else "INFINITE_CUTOFF_NOT_EVIDENCE_OF_CONTROL",
            interval_scope=POINTWISE, n_base=alt[key][0]["n_base"], reference=STANDARD,
            reference_attainable=reference[0]["attainable"],
            reference_risk_mean=float(np.mean([row["risk"] for row in reference])))
        for outcome in ("USEFUL_RECALL", "CAPPED_LOSS"):
            name = outcome.lower()
            record[f"{name}_mean"] = float(np.mean([row[f"{name}_estimate"] for row in alt[key]]))
            record.update(spread(f"{name}_difference", [row["estimate"] for row in gaps.get((*key, outcome), ())]))
        rows.append(dict(
            record, comparison="NONE" if reading == STANDARD else "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK",
            summary_scope=PANELS, status="EXPLORATORY"))
    return rows


def run_pilot(seed, cells, save, sizes, n_fit=N_FIT, n_panel=N_PANEL, conditional=False):
    """Call save(name, rows) as tables complete; every cutoff is saved before any HOLD or ALT base is drawn.

    conditional labels the ranks as the I07 replication and adds CONDITIONAL; scoring is the same in both modes.
    """
    sources = fit_sources(seed, n_fit)
    operators = [fit_operators(source.fit) for source in sources]
    score = partial(cohort, sources, operators, cells)
    save("RANKS", rank_rows(sizes, "REPLICATION" if conditional else "PILOT"))
    cal = score("CAL", n_panel * sizes["n_cal"], lambda draw, path: path_maxima(path))
    rows = calibration_rows(cal, sizes, n_fit, n_panel)
    cuts = {draw: tuple(row for row in rows if row["fit_draw"] == draw) for draw in range(n_fit)}
    save("CALIBRATION", rows)
    hold = score("HOLD", sizes["n_hold"], lambda draw, path: first_hits(path, cuts[draw]))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits = score("ALT", sizes["n_alt"],
                 lambda draw, path: first_hits(path, cuts[draw]).reshape(len(cuts[draw]), 2, -1))
    outcomes, paired = outcome_rows(cuts, hits), paired_rows(cuts, hits, risk)
    save("OUTCOMES", outcomes)
    save("PAIRED", paired)
    if conditional:
        save("CONDITIONAL", conditional_rows(risk, outcomes, paired))


def design_record(seed, cells, sizes):
    """JSON-ready plan written before any draw: roles, sampling, threshold convention, guarantees and limits."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="DEC26_IA_I06_TOLERANCE_RANK", status="EXPLORATORY_PILOT", initial=cells["QUARTER_X2"].name,
        sizes=dict(sizes), size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, strata=list(cells), readings=dict(READINGS),
        detector=dict(
            LR_FAMILIES["LR_JS"], arm=ARM, windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY",
            choice="ONE EXISTING DETECTOR FIXED BEFORE THE RUN; NOTHING IS SELECTED OR TUNED"),
        fit=dict(base["fit"], draws=N_FIT, key="FIT ROLE, CHILD = FIT DRAW; POPULATION AND FRAME FIXED"),
        sampling=dict(
            roles="INDEPENDENT KEYED FIT, CAL, HOLD AND ALT STREAMS; CUTOFFS FROZEN BEFORE HOLD AND ALT",
            crossed="EVERY FIT DRAW X EVERY CAL PANEL; FIT DRAWS SHARE ALL RAW CAL, HOLD AND ALT BASES",
            panels=N_PANEL, panel="CAL BASES PANEL * N_CAL .. (PANEL + 1) * N_CAL - 1, DISJOINT",
            nested="THE N_PREFIX PANEL IS THE FIRST N_PREFIX BASES OF THE SAME N_CAL PANEL",
            pairing="STRATA SHARE BASES; ALL READINGS SHARE HOLD AND ALT; BOTH ALT SIGNS SHARE A BASE",
            unit="KEYED BASE; CROSSED OR NESTED ROWS ARE DEPENDENT, NEVER REPLICATES, AND NEVER POOLED"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", useful_loss="DAY - 125",
                   onset_reset=False),
        calibration=dict(
            base["calibration"], alarm="SCORE > CUTOFF", rank="ONE-BASED ORDER STATISTIC OF CAL MAXIMA PER STRATUM",
            standard="K = CEIL((N + 1)(1 - ALPHA)) PER STRATUM, THEN THE LARGEST CUTOFF",
            tolerance="SMALLEST K WITH BETA.SF(ALPHA, N + 1 - K, K) <= DELTA / J, THEN THE LARGEST CUTOFF",
            binding_ties="FIRST STRATUM IN DECLARED ORDER", ties="CONSERVATIVE UNDER THE STRICT ALARM",
            unattainable="INFINITE CUTOFF, RANK N + 1, FLAGGED; ITS ZERO HOLD EVENTS ARE NOT EVIDENCE OF CONTROL"),
        guarantees=dict(
            marginal="STANDARD: P(NEW NULL MAXIMUM > CUTOFF) <= ALPHA PER STRATUM, AVERAGED OVER CAL DRAWS",
            tolerance="P(ALL STRATUM RISKS <= ALPHA) >= 1 - DELTA OVER CAL GIVEN FIT; UNION BOUND, ANY DEPENDENCE",
            stratum_tail="EXACT FOR ONE IID CONTINUOUS STRATUM AT ITS OWN CUTOFF; NO BETA LAW FOR THE COMPOSITE",
            hold="ESTIMATES THE RISK OF ONE FROZEN FIT AND CAL REALIZATION; NOT THE CAL-TAIL PROBABILITY"),
        uncertainty=dict(
            hold=f"WILSON 95, {POINTWISE}", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            paired="TOLERANCE MINUS STANDARD PER ALT BASE AT A COMMON NOMINAL ALPHA; RISKS ARE NOT MATCHED"),
        limitations=(
            "SYNTHETIC IID GAUSSIAN DAYS, K20, ONE POPULATION, ONE DETECTOR AND TWO DECLARED NULL STRATA",
            "TWO FIT DRAWS AND TWO CAL PANELS DO NOT ESTIMATE CONDITIONAL VARIATION OR TOLERANCE COVERAGE",
            "THE GUARANTEE COVERS THE NAMED STRATA ONLY AND ASSUMES IID CAL EPOCHS OF THE MONITORED LAW"),
        not_run=("K97", "OTHER_DETECTORS", "OTHER_NUISANCES", "WIDER_CONDITIONAL_VARIATION_I07", "NATIVE_DATA"))


def replication_record(seed, cells, sizes):
    """I07 plan: the I06 record with its own mode, draws, panels, common HOLD, CONDITIONAL reading and limits."""
    base, defaults = design_record(seed, cells, sizes), MODES[REPLICATION]
    synthetic, _, guarantee = base["limitations"]
    return dict(
        base, stage="DEC26_IA_I07_CONDITIONAL_REPLICATION", status="EXPLORATORY_REPLICATION", mode=REPLICATION,
        mode_defaults={name: dict(mode) for name, mode in MODES.items()},
        size_profile="REPLICATION" if all(sizes[name] == defaults[name] for name in SIZES) else "CUSTOM",
        fit=dict(base["fit"], draws=defaults["n_fit"]),
        sampling=dict(
            base["sampling"], panels=defaults["n_panel"],
            hold="ONE HOLD PANEL PER STRATUM FOR EVERY FIT, CAL PANEL, SIZE, ALPHA AND READING; ITS ERROR IS SHARED"),
        uncertainty=dict(
            base["uncertainty"],
            conditional="MEAN, RANGE AND SD (DDOF 1) OVER CAL PANELS AT FIXED FIT; DESCRIPTIVE, NO INTERVAL OR BETA FIT",
            categories="LOWER > ALPHA, UPPER <= ALPHA, ELSE STRADDLING; COUNTS OF FINITE-HOLD ESTIMATES, NOT CAL TAILS",
            spread="THE RISK SD MIXES CAL-PANEL VARIATION WITH THE ERROR OF THE SHARED FINITE HOLD"),
        limitations=(
            synthetic,
            "FOUR FIT DRAWS AND SIX CAL PANELS DESCRIBE CONDITIONAL VARIATION; THEY DO NOT ESTIMATE TOLERANCE COVERAGE",
            guarantee),
        not_run=("K97", "OTHER_DETECTORS", "OTHER_NUISANCES", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="I06 tolerance ranks against standard strict ranks at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--conditional-replication", action="store_true",
                        help="run I07: more FIT draws and CAL panels, a larger common HOLD and CONDITIONAL.csv")
    for name in ("seed", *SIZES):
        pilot, replication = (mode[name] for mode in MODES.values())
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, help=f"default {pilot}, or {replication} in I07")
    args = parser.parse_args(argv)
    conditional = args.conditional_replication
    given = {name: getattr(args, name) for name in ("seed", *SIZES) if getattr(args, name) is not None}
    plan = {**MODES[REPLICATION if conditional else PILOT], **given}
    seed, sizes = plan["seed"], {name: plan[name] for name in SIZES}
    if args.output.exists() or seed < 0 or sizes["n_hold"] < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, a HOLD base and at least two ALT bases")
    if not 1 <= sizes["n_prefix"] < sizes["n_cal"]:
        parser.error("the CAL prefix must be nonempty and smaller than its panel")
    args.output.mkdir(parents=True)
    cells = strata_cells(K20)
    record = (replication_record if conditional else design_record)(seed, cells, sizes)
    metadata = json.dumps(record, indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_pilot(seed, cells, save, sizes, plan["n_fit"], plan["n_panel"], conditional)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
