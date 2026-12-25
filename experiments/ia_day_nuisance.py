"""IA-day P3 pilot: random nuisance support and time under STATIC_G0 and DYNAMIC_G0 in four frozen K97 cells.

Clock: days are one-based; alarms start on day 65, the target on day 126, and no state is reset at any onset.
Order: the design record and then the CAL cutoffs are written before any HOLD or ALT path is drawn.
Cutoffs: each cell and arm takes the larger strict cutoff of its CLEAN and NUISANCE CAL strata on the same bases.
Access: arms read canonical rows and the frozen FIT; supports, nuisance days, overlaps and J stay offline.
Overlap: share of the squared target norm on the scaled physical coordinates; zero is a value, NaN is undefined.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import fields
from functools import partial
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    ALPHAS, K97, PILOT, RANDOM_DAY, RAW_FIXED, STRONG_J, Cell, Nuisance, apply_method, clean, describe, make_source,
    realize)
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import (
    CUT, DIAGNOSTIC_BASES, TRUTH_ACCESS, calibrate, diagnostic_rows, labels, map_rows, spread)
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    ANCHORS, BATCH_PATHS, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima,
    timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR, SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, ANCHOR, STRATA = 20261230, "QUARTER_X2", ("CLEAN", "NUISANCE")
RETAINED, NORMALIZER = ("STATIC_G0", "DYNAMIC_G0"), "DYNAMIC_G0_MINUS_STATIC_G0"
NUISANCES = MappingProxyType({
    ANCHOR: Nuisance("QUARTER", 2.0, ONSET), "ONE_X2_RANDOM_DAY": Nuisance("ONE", 2.0, RANDOM_DAY),
    "ALL_X1.5_DAY1": Nuisance("ALL", 1.5, 1), "QUARTER_X0.5": Nuisance("QUARTER", 0.5, ONSET)})


def declared_cells(width=K97):
    """{cell: Cell} of the four frozen strong raw-fixed nuisance cells, anchor first."""
    return MappingProxyType({name: Cell(f"K{width}_STRONG_{name}_RAW", width, STRONG_J, RAW_FIXED, nuisance, PILOT)
                             for name, nuisance in NUISANCES.items()})


def changed_fields(cell):
    """Nuisance fields in which one declared cell differs from the anchor."""
    anchor, other = NUISANCES[ANCHOR], NUISANCES[cell]
    return tuple(f.name for f in fields(Nuisance) if getattr(anchor, f.name) != getattr(other, f.name))


def contrast_kind(cell):
    """Reading of one cell-minus-anchor comparison."""
    return "SINGLE_FIELD" if len(changed_fields(cell)) == 1 else "JOINT_STRESS"


def joined(parts):
    """{key: batches concatenated over bases on the last axis}."""
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def score(operators, observed, role, ledger):
    """{arm: (paths, LENGTH) path} of both retained arms on the same observed rows."""
    paths = {}
    for arm in RETAINED:
        with timed(ledger, observed.rows.shape[2], role, arm, len(observed.rows)):
            paths[arm] = apply_method(partial(operators.path, arm), observed)
    return paths


def null_scores(source, operators, cells, role, n, ledger):
    """Yield (CLEAN or cell, arm, path) over bounded batches; CLEAN is scored once and shares every base."""
    nulls = {"CLEAN": clean(cells[ANCHOR]), **cells}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        for name, cell in nulls.items():
            observed, _ = realize(source, cell, role, bases)
            for arm, path in score(operators, observed, role, ledger).items():
                yield name, arm, path


def cal_cohort(source, operators, cells, n, ledger):
    """{(CLEAN or cell, arm): (n,) CAL path maxima}."""
    parts = {}
    for name, arm, path in null_scores(source, operators, cells, "CAL", n, ledger):
        parts.setdefault((name, arm), []).append(path_maxima(path))
    return joined(parts)


def hold_cohort(source, operators, cells, n, cuts, ledger):
    """{(cell, stratum, arm): (alphas, n) HOLD hit days}; CLEAN paths are read at the cutoffs of every cell."""
    parts = {}
    for name, arm, path in null_scores(source, operators, cells, "HOLD", n, ledger):
        stratum, owners = ("CLEAN", cells) if name == "CLEAN" else ("NUISANCE", (name,))
        for cell in owners:
            parts.setdefault((cell, stratum, arm), []).append(first_hits(path, cuts[cell, arm]))
    return joined(parts)


def overlap(delta, support):
    """(B,) share of the squared shift norm on the nuisance coordinates; NaN without a shift or a support."""
    energy = delta * delta
    total, share = energy.sum(axis=1), np.full(len(delta), np.nan)
    np.divide((energy * support).sum(axis=1), total, out=share, where=(total > 0.0) & support.any(axis=1))
    return share


def truth_facts(truth, fit):
    """Per-base generator facts kept for offline tables, bases first."""
    support = truth.nuisance_support
    return dict(
        raw_overlap=overlap(truth.delta, support), canonical_overlap=overlap(truth.delta / fit.scale, support),
        support_size=support.sum(axis=1), nuisance_day=truth.nuisance_day, daily_j=truth.daily_j)


def alt_cohort(source, operators, cells, n, cuts, ledger):
    """({(cell, arm): hit days (alphas, 2 signs, n)}, {cell: {fact: per-base array}}) on common ALT bases."""
    hits, facts = {}, {name: {} for name in cells}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        for name, cell in cells.items():
            observed, truth = realize(source, cell, "ALT", bases)
            for arm, path in score(operators, observed, "ALT", ledger).items():
                days = first_hits(path, cuts[name, arm]).reshape(-1, 2, len(bases))
                hits.setdefault((name, arm), []).append(days)
            for fact, values in truth_facts(truth, source.fit).items():
                facts[name].setdefault(fact, []).append(values)
    return joined(hits), {name: {fact: np.concatenate(values) for fact, values in parts.items()}
                          for name, parts in facts.items()}


def calibration_rows(cuts, cal):
    """One CAL row per cell, arm and alpha with both stratum cutoffs and the exceedances of the binding one."""
    return [dict(cell=cell, **labels(arm), **record,
                 cal_events_clean=quiet_risk(cal["CLEAN", arm], record["cutoff"])[0],
                 cal_events_nuisance=quiet_risk(cal[cell, arm], record["cutoff"])[0])
            for (cell, arm), records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per cell, arm, alpha and stratum: attained risk, Wilson bounds and first-hit class counts."""
    rows = []
    for (cell, arm), records in cuts.items():
        for m, record in enumerate(records):
            group = []
            for stratum in STRATA:
                days = hold[cell, stratum, arm][m]
                events, n = int((days > 0).sum()), len(days)
                lower, upper = wilson(events, n)
                group.append(dict(
                    cell=cell, **labels(arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n,
                    design_effect=1.0, events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                    **day_counts(endpoint(days)[0])))
            worst = max(row["risk"] for row in group)
            rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def hold_pair_rows(cuts, hold):
    """Paired HOLD alarms per cell, alpha and stratum: discordant counts and dynamic-minus-static risk."""
    rows = []
    for cell in NUISANCES:
        for m, record in enumerate(cuts[cell, RETAINED[0]]):
            for stratum in STRATA:
                static, dynamic = (hold[cell, stratum, arm][m] > 0 for arm in RETAINED)
                rows.append(dict(
                    cell=cell, stratum=stratum, contrast=NORMALIZER, nominal_alpha=record["nominal_alpha"],
                    attainable=record["attainable"], n_hold=len(static), dynamic_only=int((dynamic & ~static).sum()),
                    static_only=int((static & ~dynamic).sum()), both=int((static & dynamic).sum()),
                    risk_difference=float(dynamic.mean() - static.mean()), status="EXPLORATORY"))
    return rows


def attained(risk):
    """{(cell, arm, alpha): {hold_risk_<stratum>: attained risk}} from the HOLD rows."""
    table = {}
    for row in risk:
        key = row["cell"], row["arm"], row["nominal_alpha"]
        table.setdefault(key, {})[f"hold_risk_{row['stratum'].lower()}"] = row["risk"]
    return table


def outcome_rows(cells, cuts, hits, risk):
    """One ALT row per cell, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = attained(risk), []
    for (cell, arm), blocks in hits.items():
        for record, days in zip(cuts[cell, arm], blocks):
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                cell=cell, **labels(arm), declared_j=cells[cell].j, **{name: record[name] for name in CUT},
                **null[cell, arm, record["nominal_alpha"]], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def effects(hits, cell, m):
    """{arm or NORMALIZER: {outcome: (n,) values}} of one cell and alpha, signs averaged before any difference."""
    static, dynamic = (base_outcomes(hits[cell, arm][m]) for arm in RETAINED)
    difference = {outcome: dynamic[outcome] - static[outcome] for outcome in static}
    return {**dict(zip(RETAINED, (static, dynamic))), NORMALIZER: difference}


def paired_rows(cuts, hits, risk):
    """Per-base dynamic-minus-static differences within each cell, with the HOLD risks of both arms and strata."""
    null, rows = attained(risk), []
    for cell in NUISANCES:
        for m, record in enumerate(cuts[cell, RETAINED[0]]):
            alpha = record["nominal_alpha"]
            risks = {f"{arm.lower()}_{name}": value
                     for arm in RETAINED for name, value in null[cell, arm, alpha].items()}
            rows += [dict(
                cell=cell, contrast=NORMALIZER, nominal_alpha=alpha, attainable=record["attainable"], outcome=outcome,
                n_base=len(values), **mean_interval(values), **risks,
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY")
                for outcome, values in effects(hits, cell, m)[NORMALIZER].items()]
    return rows


def contrast_rows(cuts, hits):
    """Per-base cell-minus-anchor differences of each arm and of the normalizer effect; J is not matched."""
    rows = []
    for cell in (name for name in NUISANCES if name != ANCHOR):
        changed = "+".join(changed_fields(cell))
        for m, record in enumerate(cuts[cell, RETAINED[0]]):
            own, anchor = (effects(hits, name, m) for name in (cell, ANCHOR))
            rows += [dict(
                cell=cell, reference_cell=ANCHOR, kind=contrast_kind(cell), changed_fields=changed, effect=effect,
                nominal_alpha=record["nominal_alpha"], attainable=record["attainable"], outcome=outcome,
                n_base=len(values), **mean_interval(values - anchor[effect][outcome]),
                comparison="SAME_RAW_SHIFT_J_CUTOFF_AND_RISK_DIFFER", status="EXPLORATORY")
                for effect, group in own.items() for outcome, values in group.items()]
    return rows


def overlap_columns(name, share):
    """Counts of defined, exactly zero and missing shares, and the spread of the defined ones."""
    defined = share[~np.isnan(share)]
    return {f"{name}_defined": len(defined), f"{name}_zero": int((defined == 0.0).sum()),
            f"{name}_missing": len(share) - len(defined), **(spread(name, defined) if len(defined) else {})}


def overlap_rows(cells, facts):
    """One offline row per cell over every ALT base: support, overlap in both units, timing and useful-window J."""
    rows = []
    for name, cell in cells.items():
        fact, nuisance = facts[name], cell.nuisance
        first, size = fact["nuisance_day"], fact["support_size"]
        scaled = np.clip(USEFUL_LAST + 1 - np.maximum(first, ONSET), 0, None) / (USEFUL_LAST + 1 - ONSET)
        rows.append(dict(
            cell=name, support=nuisance.support, factor=nuisance.factor, day_rule=str(nuisance.day), n_base=len(first),
            **spread("support_size", size), support_fraction=float(size.mean() / cell.width),
            **overlap_columns("raw_overlap", fact["raw_overlap"]),
            **overlap_columns("canonical_overlap", fact["canonical_overlap"]), **spread("nuisance_day", first),
            nuisance_before_target=float((first < ONSET).mean()), **spread("useful_days_scaled", scaled),
            **spread("useful_j_sum", fact["daily_j"][:, ONSET - 1:USEFUL_LAST].sum(axis=1)), access=TRUTH_ACCESS))
    return rows


def daily_j_rows(cells, facts):
    """One offline row per cell and anchor day: J under that day's D Sigma D and the share of bases already scaled."""
    return [dict(cell=name, day=day, declared_j=cells[name].j, n_base=len(fact["daily_j"]),
                 **spread("generator_j", fact["daily_j"][:, day - 1]),
                 nuisance_active_share=float((fact["nuisance_day"] <= day).mean()), access=TRUTH_ACCESS)
            for name, fact in facts.items() for day in ANCHORS]


def retained(rows):
    """Rows of the two retained arms from a P2 table, with its scenario column named cell."""
    return [{"cell" if name == "scenario" else name: value for name, value in row.items()}
            for row in rows if row["arm"] in RETAINED]


def first_hit_table(hold, hits):
    """Path-level first-hit days of HOLD and ALT; private, never an aggregate result."""
    blocks = [("HOLD", *key, "NO_SHIFT", days) for key, days in hold.items()]
    blocks += [("ALT", cell, "NUISANCE", arm, sign, days[:, i]) for (cell, arm), days in hits.items()
               for i, sign in enumerate(("PLUS", "MINUS"))]
    return pd.concat([pd.DataFrame(dict(
        role=role, cell=cell, stratum=stratum, arm=arm, sign=sign, nominal_alpha=alpha, base=np.arange(len(first)),
        first_hit_day=first)) for role, cell, stratum, arm, sign, days in blocks
        for alpha, first in zip(ALPHAS, days)], ignore_index=True)


def run_pilot(source, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per aggregate table, CALIBRATION before any HOLD or ALT draw; return the private hits."""
    operators, ledger = fit_operators(source.fit), []
    save("MAPS", retained(map_rows(source, operators)))
    cal = cal_cohort(source, operators, cells, n_cal, ledger)
    cuts = MappingProxyType({
        (cell, arm): calibrate({"CLEAN": cal["CLEAN", arm], "NUISANCE": cal[cell, arm]})
        for cell in cells for arm in RETAINED})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = hold_cohort(source, operators, cells, n_hold, cuts, ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    save("HOLD_PAIRED", hold_pair_rows(cuts, hold))
    hits, facts = alt_cohort(source, operators, cells, n_alt, cuts, ledger)
    save("OUTCOMES", outcome_rows(cells, cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))
    save("CELL_CONTRASTS", contrast_rows(cuts, hits))
    save("OVERLAP", overlap_rows(cells, facts))
    save("DAILY_J", daily_j_rows(cells, facts))
    target, past = diagnostic_rows(source, operators, cells, min(n_alt, DIAGNOSTIC_BASES))
    for name, rows in dict(TARGET=retained(target), PAST_RMS=retained(past), COST=cost_rows(ledger)).items():
        save(name, rows)
    return first_hit_table(hold, hits)


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before CAL: the P0 record plus cells, contrasts, access and limits."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_P3_RANDOM_NUISANCE_PILOT", status="EXPLORATORY_PILOT", sizes=dict(sizes),
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        initial=cells[ANCHOR].name, arms={arm: labels(arm) for arm in RETAINED},
        contrasts=dict(
            within_cell=NORMALIZER, anchor=ANCHOR,
            cells={cell: dict(kind=contrast_kind(cell), changed_fields=changed_fields(cell))
                   for cell in cells if cell != ANCHOR},
            reading="RAW SHIFTS MATCH ACROSS CELLS; J, CUTOFFS AND ATTAINED RISKS DO NOT"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        normalizer=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=STRATA, scope="ONE COMPOSITE CUTOFF PER CELL AND ARM, NOT ONE OVER ALL CELLS",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            design_effect=1.0, unit="INDEPENDENT KEYED BASE; SIGNS ARE AVERAGED; ARMS, STRATA AND CELLS SHARE BASES",
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES", scope="CONDITIONAL ON ONE FIT AND THE CUTOFFS"),
        overlap=dict(
            measure="SHARE OF SQUARED TARGET NORM ON THE SCALED PHYSICAL COORDINATES", access=TRUTH_ACCESS,
            raw_unit="DELTA IN RAW RETURN UNITS", canonical_unit="DELTA / D0 IN FIT STANDARD DEVIATIONS",
            zero="SUPPORT AND TARGET EXIST WITHOUT COMMON ENERGY", missing="NAN: NO SUPPORT OR NO TARGET"),
        daily_j="0.5 DELTA' (D_T SIGMA D_T)^-1 DELTA ON EACH TARGET DAY T, FROM THE TRUE SCALE OF THAT DAY",
        diagnostics=dict(
            bases=min(sizes["n_alt"], DIAGNOSTIC_BASES), days=ANCHORS, subset="FIRST ALT BASES, BOTH SIGNS"),
        private="FIRST_HITS ONLY ON REQUEST, UNDER local/; AGGREGATE TABLES ARE THE RESULT",
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("K20", "WEAK_J", "EQUAL_J", "RAMP", "G1_ARMS", "CLEAN_ALT", "FULL_GRID"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day random nuisance support and time pilot at K97.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--private-first-hits", action="store_true", help="also write local/FIRST_HITS.csv")
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = declared_cells()
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    hits = run_pilot(make_source(args.seed, K97), cells, save, **sizes)
    if args.private_first_hits:
        (args.output / "local").mkdir()
        save_fair_csv(hits, args.output / "local" / "FIRST_HITS.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
