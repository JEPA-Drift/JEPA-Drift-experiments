"""December 26 IA I14: one R1 score, an unknown noise background and three prespecified threshold policies.

Score: the full-covariance R1 path of ia_day_variance_score, unchanged, under one FIT operator learned on the clean
Gaussian reference panel and used for both backgrounds.
Policies: a privileged known-family cutoff, one broad cutoff over every declared null cell, and a gated score whose
origin is picked by a tail feature of days 1..64 and which is then calibrated as one procedure.
Roles: DEV_NULL fits the gate and both score offsets, CAL fits every cutoff, HOLD is read and saved, then ALT.
Access: the gate and the gated path read observed rows and frozen objects; only the known-family cutoff reads a label.
Reading: a working score with empirical finite-epoch cutoffs for the declared cells. It is not an e-process, and
nothing is said about any other family.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i01 import GAIN, reading
from experiments.ia_day_attenuation import UNMATCHED
from experiments.ia_day_design import ALPHAS, ALT_ROLES, K20, STRONG_J, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import NULL_CELLS, calibrate, declared_cells
from experiments.ia_day_score_risk import batch_size, deliver_law
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, GAUSSIAN, MEANING, make_worlds
from experiments.ia_day_variance_score import BURN, FORMULA, OPERATOR, outcomes, variance_path
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import LENGTH, day_counts, path_maxima
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, PREFIX, OFFSET_ALPHA, MIN_DEV = 2026122614, BURN, 0.05, 19
SIZES = MappingProxyType(dict(n_dev=128, n_cal=256, n_hold=512, n_alt=128))
FAMILIES, STRATA = (GAUSSIAN, GARCH_T7), tuple(NULL_CELLS)
CELLS = tuple(product(FAMILIES, STRATA))
KNOWN, BROAD, GATED = "KNOWN_FAMILY_REFERENCE", "BROAD_COMPOSITE", "GATED_COMPOSITE"
R1, ANY, OBSERVED = "R1", "ALL_FOUR_NULL_CELLS", "OBSERVED_ROWS_AND_FROZEN_OBJECTS"
POLICIES = MappingProxyType({
    KNOWN: (R1, "READS_THE_TRUE_BACKGROUND_LABEL"), BROAD: (R1, OBSERVED),
    GATED: ("R1_MINUS_DEV_OFFSET_OF_PREDICTED_FAMILY", OBSERVED)})
EDGES = MappingProxyType({"GATED_MINUS_BROAD": (GATED, BROAD), "KNOWN_MINUS_BROAD": (KNOWN, BROAD)})
CUT = ("cutoff_id", "nominal_alpha", "cutoff", "binding_cell", "attainable")
FIRST_HIT, NO_HIT_DAY = "FIRST_HIT_DAY_MISS_AS_376", LENGTH + 1
TIE_RULE = "A FEATURE AT THE CUTOFF, OR EQUAL DEV MEDIANS, GIVES GAUSSIAN"


@dataclass(frozen=True)
class Gate:
    """DEV medians of the prefix feature and DEV score offsets, both in the order of FAMILIES."""
    medians: tuple
    offsets: tuple

    @property
    def cutoff(self):
        """Midpoint of the two DEV medians."""
        return 0.5 * (self.medians[0] + self.medians[1])

    @property
    def side(self):
        """1 if GARCH-t7 lies above the cutoff, -1 if it lies below and 0 if the DEV medians are equal."""
        return int(np.sign(self.medians[1] - self.medians[0]))

    def predict(self, feature):
        """(paths,) predicted index into FAMILIES; every tie gives 0, the Gaussian family."""
        return (self.side * (np.asarray(feature) - self.cutoff) > 0.0).astype(int)

    def columns(self):
        """The frozen gate and offsets as table columns."""
        names = [family.lower() for family in FAMILIES]
        return dict(
            gate_cutoff=self.cutoff, garch_side={1: "ABOVE", -1: "BELOW", 0: "NONE"}[self.side], tie_rule=TIE_RULE,
            **{f"dev_clean_feature_median_{name}": value for name, value in zip(names, self.medians)},
            **{f"dev_offset_{name}": value for name, value in zip(names, self.offsets)})


def make_inputs(seed):
    """({family: World}, Operators, {stratum: cell}); every world carries the one clean Gaussian reference FIT."""
    worlds, declared = make_worlds(seed, K20), declared_cells(K20)
    fit = worlds[GAUSSIAN].fit
    return ({family: replace(worlds[family], fit=fit) for family in FAMILIES}, fit_operators(fit),
            {stratum: declared[scenario] for stratum, scenario in NULL_CELLS.items()})


def prefix_feature(operators, raw):
    """(paths,) mean over coordinates of m4 / m2^2 about the FIT center on days 1..64 in canonical FIT units.

    Rows are divided by their largest size first, which leaves the ratio unchanged and finite. A coordinate that
    stays at the center has a zero second moment and gets 1, the smallest value of the ratio.
    """
    rows = np.asarray(raw, dtype=float)
    if rows.ndim != 3 or not len(rows) or rows.shape[1] < PREFIX or rows.shape[2] != len(operators.fit.center):
        raise ValueError(f"need raw rows (paths, at least {PREFIX} days, K), got shape {rows.shape}")
    rows = operators.fit.canonical(rows[:, :PREFIX])
    if not np.isfinite(rows).all():
        raise ValueError("the gate prefix must be finite")
    peak = np.abs(rows).max(axis=1, keepdims=True)
    square = np.divide(rows, peak, out=np.ones_like(rows), where=peak > 0.0) ** 2
    return np.mean(np.mean(square * square, axis=1) / np.mean(square, axis=1) ** 2, axis=1)


def r1_path(operators, raw):
    """(paths, LENGTH) unchanged full-covariance R1 path of raw rows under the frozen operator."""
    if not np.isfinite(raw).all():
        raise ValueError("raw rows must be finite")
    rows, _ = operators.transform(OPERATOR, operators.fit.canonical(raw))
    return variance_path(rows)[0]


def gated_score(operators, gate, raw):
    """(R1 path, gated path, predicted family indices) from observed rows and frozen objects only."""
    predicted = gate.predict(prefix_feature(operators, raw))
    path = r1_path(operators, raw)
    return path, path - np.take(gate.offsets, predicted)[:, None], predicted


def first_days(path, records):
    """(alphas, paths) first day in 65..375 with score > cutoff, else -1.

    A gated path and its cutoff may be negative, so the unscored days 1..64 are left out explicitly.
    """
    cutoffs = np.array([record["cutoff"] for record in records])
    crossed = path[:, BURN:] > cutoffs[:, None, None]
    return np.where(crossed.any(axis=-1), crossed.argmax(axis=-1) + SCORE_START, -1)


def cohort(inputs, role, n, measure):
    """{(family, stratum): {name: values, bases last}} of measure(family, raw); ALT values hold (2 signs, bases)."""
    (worlds, _, cells), size, parts = inputs, batch_size(role), {}
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for family, stratum in CELLS:
            raw, _ = deliver_law(worlds[family], cells[stratum], role, bases)
            group = parts.setdefault((family, stratum), {})
            for name, values in measure(family, raw).items():
                signed = values.reshape(*values.shape[:-1], 2, -1) if role in ALT_ROLES else values
                group.setdefault(name, []).append(signed)
    return {cell: joined(group) for cell, group in parts.items()}


def freeze_gate(dev):
    """Gate from labelled DEV cells: CLEAN feature medians, and the larger stratum cutoff of R1 maxima per family."""
    medians = tuple(float(np.median(dev[family, "CLEAN"]["feature"])) for family in FAMILIES)
    offsets = tuple(max(strict_cutoff(dev[family, stratum][R1], OFFSET_ALPHA)[0] for stratum in STRATA)
                    for family in FAMILIES)
    if not np.isfinite([*medians, *offsets]).all():
        raise ValueError(f"finite gate medians and offsets need at least {MIN_DEV} DEV bases")
    return Gate(medians, offsets)


def cut_key(policy, family):
    """Key of the cutoffs one policy applies; the true family matters to the privileged reference alone."""
    return (policy, family if policy == KNOWN else ANY)


def cut_records(key, maxima):
    """Read-only cut records, one per alpha: the largest strict cutoff over {cell name: CAL maxima}."""
    records = []
    for fitted in calibrate(maxima):
        alpha, cutoff, rank, n = (fitted[name] for name in ("nominal_alpha", "cutoff", "rank_k", "n_cal"))
        own = {f"cutoff_{name.lower()}": fitted[f"cutoff_{name.lower()}"] for name in maxima}
        records.append(MappingProxyType(dict(
            cutoff_id="/".join((*key, str(alpha))), policy=key[0], scope=key[1], nominal_alpha=alpha, cutoff=cutoff,
            binding_cell=fitted["binding_stratum"],
            tied_cells="|".join(name for name, value in zip(maxima, own.values()) if value == cutoff),
            n_cal_per_cell=n, rank_k=rank, attainable=fitted["attainable"],
            marginal_risk_bound_over_cal=1.0 - rank / (n + 1), **own,
            **{f"cal_events_{name.lower()}": quiet_risk(values, cutoff)[0] for name, values in maxima.items()})))
    return tuple(records)


def freeze_cutoffs(cal):
    """{(policy, scope): cut records}; the gated policy is calibrated on the maxima of its own transformed path."""
    def pool(score, families=FAMILIES):
        return {"_".join(cell): cal[cell][score] for cell in CELLS if cell[0] in families}

    pools = {(KNOWN, family): pool(R1, (family,)) for family in FAMILIES}
    pools.update({(BROAD, ANY): pool(R1), (GATED, ANY): pool(GATED)})
    return MappingProxyType({key: cut_records(key, maxima) for key, maxima in pools.items()})


def evaluate(operators, gate, cuts, family, raw):
    """First strict days of every policy and the gate decision; family only looks up the privileged cutoff."""
    path, gated, predicted = gated_score(operators, gate, raw)
    days = {policy: first_days(gated if policy == GATED else path, cuts[cut_key(policy, family)])
            for policy in POLICIES}
    return dict(days, predicted=predicted)


def labels(policy):
    """Identity columns of one policy."""
    score, access = POLICIES[policy]
    return dict(policy=policy, score=score, access=access, privileged=policy == KNOWN)


def gate_rows(gate, role, decisions):
    """One confusion row per cell, one count per base; decisions of both ALT signs must agree."""
    rows = []
    for (family, stratum), predicted in decisions.items():
        if predicted.ndim == 2:
            if (predicted[0] != predicted[1]).any():
                raise RuntimeError("the signs of one base have different gate decisions")
            predicted = predicted[0]
        counts = np.bincount(predicted, minlength=len(FAMILIES))
        rows.append(dict(
            role=role, family=family, stratum=stratum, n_base=len(predicted), fitted_on_this_role=role == "DEV_NULL",
            **{f"predicted_{name.lower()}": int(count) for name, count in zip(FAMILIES, counts)},
            correct_share=float(counts[FAMILIES.index(family)] / len(predicted)),
            dependence="STRATA_AND_SIGNS_REPEAT_ONE_PREFIX_PER_BASE", **gate.columns()))
    return rows


def hold_rows(cuts, hold):
    """One HOLD row per cell, policy and alpha: attained risk at the frozen cutoff, Wilson bounds and hit classes."""
    rows, worst = [], {}
    for cell, policy in product(CELLS, POLICIES):
        for record, days in zip(cuts[cut_key(policy, cell[0])], hold[cell][policy]):
            events, n, key = int((days > 0).sum()), len(days), (policy, record["nominal_alpha"])
            lower, upper = wilson(events, n)
            worst[key] = max(worst.get(key, 0.0), events / n)
            rows.append(dict(
                family=cell[0], stratum=cell[1], **labels(policy), **{name: record[name] for name in CUT}, n_hold=n,
                events=events, attained_hold_risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
    return [dict(row, max_cell_hold_risk=worst[row["policy"], row["nominal_alpha"]]) for row in rows]


def risk_table(risk):
    """{(family, stratum, policy, alpha): HOLD row}."""
    return {(row["family"], row["stratum"], row["policy"], row["nominal_alpha"]): row for row in risk}


def base_measures(days):
    """{outcome: (n,) per-base value} of ALT hit days (2, n), both signs averaged."""
    return {**outcomes(days), FIRST_HIT: np.where(days > 0, days, NO_HIT_DAY).mean(axis=0)}


def outcome_rows(cuts, hits, risk):
    """One ALT row per cell, policy and alpha beside its attained HOLD risk; intervals are over bases."""
    held, rows = risk_table(risk), []
    for cell, policy in product(CELLS, POLICIES):
        for record, days in zip(cuts[cut_key(policy, cell[0])], hits[cell][policy]):
            null = held[(*cell, policy, record["nominal_alpha"])]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                family=cell[0], stratum=cell[1], **labels(policy), **{name: record[name] for name in CUT},
                attained_hold_risk=null["attained_hold_risk"], hold_wilson_lower=null["wilson_lower"],
                hold_wilson_upper=null["wilson_upper"], max_cell_hold_risk=null["max_cell_hold_risk"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_measures(days).items()
                   for name, value in mean_interval(values).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hold, hits, risk):
    """Per-base policy differences in each cell at one nominal alpha, beside both attained HOLD risks."""
    held, rows = risk_table(risk), []
    for cell, (edge, pair), (m, alpha) in product(CELLS, EDGES.items(), enumerate(ALPHAS)):
        own, other = (cuts[cut_key(policy, cell[0])][m] for policy in pair)
        risks = [held[(*cell, policy, alpha)]["attained_hold_risk"] for policy in pair]
        measures = dict(
            HOLD=[dict(EPOCH_ALARM=(hold[cell][policy][m] > 0).astype(float)) for policy in pair],
            ALT=[base_measures(hits[cell][policy][m]) for policy in pair])
        for role, (values, reference) in measures.items():
            for outcome, value in values.items():
                interval = mean_interval(value - reference[outcome])
                label = reading(outcome, interval, *risks)
                rows.append(dict(
                    role=role, family=cell[0], stratum=cell[1], edge=edge, policy=pair[0], reference_policy=pair[1],
                    privileged=KNOWN in pair, nominal_alpha=alpha, attainable=own["attainable"], outcome=outcome,
                    n_base=len(value), **interval, policy_hold_risk=risks[0], reference_hold_risk=risks[1],
                    cutoff_id=own["cutoff_id"], reference_cutoff_id=other["cutoff_id"],
                    binding_cell=own["binding_cell"], reference_binding_cell=other["binding_cell"],
                    comparison=UNMATCHED, reading=label, non_gain=label not in (GAIN, "DESCRIPTIVE")))
    return rows


def run_study(seed, save, sizes):
    """Call save(name, rows) as tables complete: the gate before CAL, the cutoffs before HOLD, HOLD before ALT."""
    inputs = make_inputs(seed)
    operators = inputs[1]

    def developed(_, raw):
        return {R1: path_maxima(r1_path(operators, raw)), "feature": prefix_feature(operators, raw)}

    dev = cohort(inputs, "DEV_NULL", sizes["n_dev"], developed)
    gate = freeze_gate(dev)
    confusion = gate_rows(gate, "DEV_NULL", {cell: gate.predict(group["feature"]) for cell, group in dev.items()})
    save("GATE", confusion)

    def calibrated(_, raw):
        path, gated, predicted = gated_score(operators, gate, raw)
        return {R1: path_maxima(path), GATED: path_maxima(gated), "predicted": predicted}

    def decided(role, groups):
        confusion.extend(gate_rows(gate, role, {cell: group["predicted"] for cell, group in groups.items()}))
        save("GATE", confusion)

    cal = cohort(inputs, "CAL", sizes["n_cal"], calibrated)
    cuts = freeze_cutoffs(cal)
    save("CALIBRATION", [{**labels(record["policy"]), **record} for records in cuts.values() for record in records])
    decided("CAL", cal)

    def evaluated(family, raw):
        return evaluate(operators, gate, cuts, family, raw)

    hold = cohort(inputs, "HOLD", sizes["n_hold"], evaluated)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    decided("HOLD", hold)
    hits = cohort(inputs, "ALT", sizes["n_alt"], evaluated)
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hold, hits, risk))
    decided("ALT", hits)


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    declared = declared_cells(K20)
    base = describe(seed, tuple(declared[scenario] for scenario in NULL_CELLS.values()))
    return dict(
        {name: base[name] for name in ("seed", "namespace", "key", "cells", "clock", "target", "nuisance")},
        stage="IA_DEC26_I14_UNKNOWN_BACKGROUND_CALIBRATION", status="PRESPECIFIED_PILOT", width=K20,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", numpy=np.__version__,
        role_roots={role: str(root_seed(seed, K20, role, "NOISE"))
                    for role in ("FIT", "DEV_NULL", "CAL", "HOLD", "ALT")},
        families={family: CONVENTIONS[family] for family in FAMILIES}, strata=STRATA,
        alternative=dict(j=STRONG_J, meaning={family: MEANING[family] for family in FAMILIES}),
        fit="ONE CLEAN GAUSSIAN REFERENCE FIT, INDEPENDENT OF EVERY MONITORED BASE; SAME OPERATOR FOR BOTH FAMILIES",
        score=dict(operator=OPERATOR, source="experiments/ia_day_variance_score.py, IMPORTED UNCHANGED",
                   formula={name: rule for name, rule in FORMULA.items() if name not in ("anchor", "oracle")}),
        policies={policy: labels(policy) for policy in POLICIES},
        edges={edge: " MINUS ".join(pair) for edge, pair in EDGES.items()},
        gate=dict(
            feature="MEAN OVER COORDINATES OF M4 / M2^2 ABOUT THE FIT CENTER, RAW DAYS 1..64 IN CANONICAL FIT UNITS",
            zero_second_moment="THE COORDINATE COUNTS AS 1", cutoff="MIDPOINT OF THE TWO CLEAN DEV MEDIANS",
            side="ORDER OF THE TWO DEV MEDIANS", ties=TIE_RULE, fitted_on="DEV_NULL ONLY, GENERATOR LABELS"),
        offsets=dict(
            rule="LARGER STRATUM STRICT DEV CUTOFF OF R1 PER TRUE FAMILY", alpha=OFFSET_ALPHA,
            meaning="A SCORE ORIGIN CHOSEN ON DEV; NO RISK STATEMENT IS ATTACHED"),
        calibration=dict(
            alphas=ALPHAS, rule="STRICT CUTOFF OF CAL EPOCH MAXIMA PER CELL, THEN THE MAXIMUM OVER THE SCOPE",
            scope={KNOWN: "BOTH STRATA OF THE TRUE FAMILY", BROAD: ANY, GATED: ANY},
            gated="MAXIMA OF THE TRANSFORMED PATH OF THE WHOLE PROCEDURE; NO KNOWN-FAMILY CUTOFF IS REUSED",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        risk=dict(
            marginal="P(EPOCH ALARM) <= ALPHA AVERAGED OVER CAL DRAWS, PER DECLARED CELL, GIVEN FRAME, FIT AND DEV",
            attained="HOLD FREQUENCY AT THE ONE REALIZED CAL CUTOFF; IT MAY EXCEED ALPHA", interval="WILSON 95"),
        dependence=dict(
            strata="SAME BASES AND IDENTICAL ROWS BEFORE DAY 126: BOTH STRATA REPEAT ONE SET OF GATE DECISIONS",
            signs="SAME UNSHIFTED PREFIX, ONE GATE DECISION PER BASE, COUNTED ONCE",
            families="SAME BASE KEYS, SUPPORTS AND TARGETS; NOT INDEPENDENT SAMPLES OF EACH OTHER",
            unit="KEYED BASE WITHIN ONE CELL, AFTER AVERAGING BOTH SIGNS"),
        order=("DEV_NULL", "GATE AND OFFSETS", "CAL", "CUTOFFS", "HOLD", "ALT"),
        reading=dict(
            score="A WORKING SCORE: NO LIKELIHOOD, E-PROCESS OR ARL STATEMENT",
            scope="THE FOUR DECLARED NULL CELLS ONLY; NO STATEMENT ABOUT OTHER FAMILIES",
            contrasts="COMMON NOMINAL ALPHA, NOT MATCHED RISK; EVERY NON-GAIN ROW IS KEPT",
            first_hit=f"{FIRST_HIT} IS DESCRIPTIVE AND INCLUDES EARLY ALARMS"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA I14 calibration of R1 under an unknown background.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or sizes["n_dev"] < MIN_DEV or min(sizes.values()) < 2:
        parser.error(f"need a new output directory, seed >= 0, at least {MIN_DEV} DEV bases and two per other role")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
