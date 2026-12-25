"""IA-day C1: market and residual members under one jointly calibrated maximum on shared physical-nuisance paths.

Frame: every member reads the frozen G0 map of the clean canonical FIT; MARKET is its first axis, RESIDUAL the rest.
PC1: the first axis is a FIT estimate of the market direction, so the blocks leak into each other; see FRAME.
RMS: members read W (v / d) with causal coordinate divisors d instead of W v, so unequal divisors tilt the axes and
past shifted rows attenuate the shift, while W stays the static map.
Order: NORM scales are saved before CAL is drawn, and CAL cutoffs before HOLD or ALT.
Attribution: members above the joint cutoff on the first joint alarm day; it describes the alarm, not the drift.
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
from experiments.ia_day_design import SEED as P0_SEED
from experiments.ia_day_design import (
    K97, NORM_ROLE, Observed, daily_j, describe, make_source, read_only, realize, root_seed)
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, calibrate, declared_cells, spread
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction_run import (
    BATCH_PATHS, ONSET, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits, retained_kl, unit_targets
from experiments.pca_joint_channel_run import (
    JOINT, PC1_AMPLITUDE, REFERENCE, RESTRICTED, angular_path, attribution, pc1_pair)
from experiments.pca_scale_invariant import spatial_rows
from experiments.pca_scale_invariant_run import KERNELS
from experiments.pca_scale_invariant_run import SIZES as PILOT_SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, NORM_ALPHA, MIN_NORM, SPATIAL_KIND = 2026122901, 0.05, 19, "SPATIAL_JS_GAUSS"
SIZES = MappingProxyType(dict(n_norm=128, **PILOT_SIZES))
TARGETS, OUTPUTS = ("MARKET", "SPARSE_RESIDUAL"), ("NO_ALARM", "MARKET", "RESIDUAL", "BOTH")
BLOCKS = MappingProxyType({"FULL": slice(None), "MARKET": slice(0, 1), "RESIDUAL": slice(1, None)})
INPUTS = MappingProxyType({
    "RAW": lambda operators, rows: operators.transform("STATIC_G0", rows)[0],
    "SPATIAL": lambda operators, rows: spatial_rows(operators.transform("STATIC_G0", rows)[0]),
    "RMS": lambda operators, rows: operators.transform("DYNAMIC_G0", rows)[0]})
MEMBERS = MappingProxyType({f"{block}_{name}": (block, name) for name, block in product(INPUTS, BLOCKS)})
JOINTS = MappingProxyType({f"JOINT_{name}": (f"MARKET_{name}", f"RESIDUAL_{name}") for name in INPUTS})
DESIGNATED, BALANCED = "JOINT_RAW", "JOINT_RAW_NORM_BALANCED"
ARMS = (*MEMBERS, *JOINTS, BALANCED)
CONTRASTS = (*((f"JOINT_{name}", f"{block}_{name}") for name, block in product(INPUTS, BLOCKS)),
             (BALANCED, DESIGNATED))


def labels(arm):
    """Identity columns of one arm; single-block members are target diagnostics, not deployable comparisons."""
    if arm in MEMBERS:
        block, name = MEMBERS[arm]
        return dict(arm=arm, block=block, input=name, scales="UNIT", role=REFERENCE if block == "FULL" else RESTRICTED)
    scales = "NORM" if arm == BALANCED else "UNIT"
    return dict(arm=arm, block="JOINT", input=arm.split("_")[1], scales=scales, role=JOINT)


def member_paths(operators, observed, role, ledger, members=tuple(MEMBERS)):
    """{member: (paths, LENGTH) path} from canonical rows and the frozen FIT only."""
    if observed.fit is not operators.fit:
        raise ValueError("operators were fitted on another FIT")
    rows, paths = {}, {}
    for member in members:
        block, name = MEMBERS[member]
        if name not in rows:
            rows[name] = INPUTS[name](operators, observed.rows)
        kernel = (partial(angular_path, kind=SPATIAL_KIND) if name == "SPATIAL"
                  else pc1_pair if block == "MARKET" else KERNELS["RAW_LR_JS"])
        with timed(ledger, observed.rows.shape[2], role, member, len(observed.rows)):
            paths[member] = kernel(rows[name][..., BLOCKS[block]])
    return paths


def bank(members, scales):
    """({arm: path}, {joint: (2, paths, LENGTH) channels}); a joint path is the maximum of its scaled channels."""
    channels = {joint: np.stack([members[name] for name in names]) for joint, names in JOINTS.items()}
    channels[BALANCED] = np.stack([members[name] / scales[name] for name in JOINTS[DESIGNATED]])
    return {**members, **{joint: pair.max(axis=0) for joint, pair in channels.items()}}, channels


def readings(paths, channels, cuts):
    """{(arm, reading): (alphas, paths)}: first-hit days, and member crossings at the first alarm of each joint."""
    out = {(arm, "DAY"): first_hits(path, cuts[arm]) for arm, path in paths.items()}
    out.update({(joint, "CROSSING"): attribution(pair, out[joint, "DAY"], cuts[joint])
                for joint, pair in channels.items()})
    return out


def norm_scales(maxima):
    """({member: scale}, rows): largest stratum cutoff of each designated member alone at NORM_ALPHA, NORM only."""
    rows = []
    for member in JOINTS[DESIGNATED]:
        fitted = {stratum: strict_cutoff(maxima[stratum, member], NORM_ALPHA) for stratum in NULL_CELLS}
        binding = max(fitted, key=lambda stratum: fitted[stratum][0])
        scale = fitted[binding][0]
        if not 0.0 < scale < math.inf:
            raise ValueError(f"{member} needs a positive finite NORM scale, got {scale}")
        rows.append(dict(
            bank=BALANCED, member=member, scale=scale, norm_alpha=NORM_ALPHA, binding_stratum=binding,
            n_norm=len(maxima[binding, member]),
            **{f"scale_{stratum.lower()}": value for stratum, (value, _) in fitted.items()}))
    return MappingProxyType({row["member"]: row["scale"] for row in rows}), rows


def null_cohort(source, cells, role, n, reduce):
    """{(stratum, *key): values, bases last} of reduce(observed); both strata share every base."""
    parts = {}
    for start, (stratum, cell) in product(range(0, n, BATCH_PATHS), cells.items()):
        observed, _ = realize(source, cell, role, range(start, min(start + BATCH_PATHS, n)))
        for key, values in reduce(observed).items():
            parts.setdefault((stratum, *key), []).append(values)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def market_delta(source, cell, bases):
    """(B, K) raw market shifts at the declared J under Sigma, the rule of the raw-fixed residual target."""
    return math.sqrt(cell.j) * unit_targets(source.seed, source.population, "MARKET", bases)


def market_paths(source, cell, observed, truth):
    """(Observed, (B, K) delta): the same ALT noise with its residual shift replaced by the market shift."""
    delta = market_delta(source, cell, truth.bases)
    change, rows = (delta - truth.delta) / source.fit.scale, observed.rows.copy()
    rows[:, ONSET - 1:] += np.concatenate([change, -change])[:, None]
    return Observed(read_only(rows), observed.fit), delta


def alt_cohort(source, cells, n, reduce):
    """({(target, stratum, *key): (alphas, 2 signs, n)}, {(target, stratum): (n,) J under D Sigma D})."""
    parts, information = {}, {}
    for start, (stratum, cell) in product(range(0, n, BATCH_PATHS // 2), cells.items()):
        residual, truth = realize(source, cell, "ALT", range(start, min(start + BATCH_PATHS // 2, n)))
        market, delta = market_paths(source, cell, residual, truth)
        for target, observed, shift in zip(TARGETS, (market, residual), (delta, truth.delta)):
            attained = daily_j(source.population, shift, truth.scale)[:, ONSET - 1]
            information.setdefault((target, stratum), []).append(attained)
            for key, values in reduce(observed).items():
                days = values.reshape(-1, 2, len(truth.bases))
                parts.setdefault((target, stratum, *key), []).append(days)
    return ({key: np.concatenate(values, axis=-1) for key, values in parts.items()},
            {key: np.concatenate(values) for key, values in information.items()})


def frame_rows(source, operators, cell, n):
    """Offline share of the clean J that each fitted block keeps, per target, with the PC1 to market cosine."""
    population, A = source.population, operators.fitted["G0"].whitener / source.fit.scale
    cosine = abs(A[0] @ population.vectors[:, 0]) / np.linalg.norm(A[0])
    key = root_seed(source.seed, source.width, "ALT", "TARGET")
    residual = math.sqrt(cell.j) * unit_targets(key, population, "RESIDUAL", range(n))
    rows = []
    for (target, delta), (block, axes) in product(
            zip(TARGETS, (market_delta(source, cell, range(n)), residual)), BLOCKS.items()):
        share = retained_kl(A[axes], population.sigma, delta.T) / cell.j
        rows.append(dict(
            target=target, block=block, axes=len(A[axes]), declared_j=cell.j, n_base=n, **spread("j_share", share),
            pc1_market_cosine=float(cosine), covariance="CLEAN_SIGMA", access="GENERATOR_TRUTH_OFFLINE"))
    return rows


def calibration_rows(cuts, cal):
    """One row per arm and alpha: its single cutoff, the stratum cutoffs below it and its CAL exceedances."""
    return [dict(**labels(arm), **record, **{f"cal_events_{stratum.lower()}": quiet_risk(
                cal[stratum, arm], record["cutoff"])[0] for stratum in NULL_CELLS})
            for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One row per arm, alpha and stratum: attained epoch risk, Wilson bounds and first-hit counts."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in NULL_CELLS:
            days = hold[stratum, arm, "DAY"][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **labels(arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n, events=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcome_rows(cells, cuts, hits, information, risk):
    """One row per target, stratum, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (target, stratum), arm in product(information, ARMS):
        for record, days in zip(cuts[arm], hits[target, stratum, arm, "DAY"]):
            matched, (category, loss) = null[arm, record["nominal_alpha"], stratum], endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                target=target, stratum=stratum, **labels(arm), **{name: record[name] for name in CUT},
                declared_j=cells[stratum].j, **spread("generator_j", information[target, stratum]),
                hold_risk=matched["risk"], max_stratum_hold_risk=matched["max_stratum_risk"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, information, risk):
    """Per-base arm-minus-reference differences of CONTRASTS at a common nominal alpha, signs averaged first."""
    null = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}
    rows = []
    for (target, stratum), pair in product(information, CONTRASTS):
        for m, record in enumerate(cuts[pair[0]]):
            alpha = record["nominal_alpha"]
            values, reference = (base_outcomes(hits[target, stratum, arm, "DAY"][m]) for arm in pair)
            rows += [dict(
                target=target, stratum=stratum, arm=pair[0], reference=pair[1], nominal_alpha=alpha,
                attainable=record["attainable"], outcome=outcome, n_base=len(values[outcome]),
                **mean_interval(values[outcome] - reference[outcome]), arm_hold_risk=null[pair[0], alpha, stratum],
                reference_hold_risk=null[pair[1], alpha, stratum], status="EXPLORATORY_NOT_RISK_MATCHED")
                for outcome in values]
    return rows


def crossing_rows(cuts, hold, hits, information):
    """Member crossings at the first joint alarm per HOLD or ALT cell: counts about alarms, not drift-type labels."""
    cells = [("HOLD", "NO_DRIFT", stratum, hold, (stratum,)) for stratum in NULL_CELLS]
    cells += [("ALT", *key, hits, key) for key in information]
    rows = []
    for (cohort, target, stratum, values, key), joint in product(cells, (*JOINTS, BALANCED)):
        for m, record in enumerate(cuts[joint]):
            codes = values[(*key, joint, "CROSSING")][m]
            useful = endpoint(values[(*key, joint, "DAY")][m])[0] == "USEFUL"
            row = dict(cohort=cohort, target=target, stratum=stratum, **labels(joint),
                       **{name: record[name] for name in CUT}, n_paths=codes.size)
            for code, name in enumerate(OUTPUTS):
                row[f"crossing_{name.lower()}"] = int((codes == code).sum())
                row[f"useful_crossing_{name.lower()}"] = int(((codes == code) & useful).sum())
            rows.append(row)
    return rows


def run(source, cells, save, n_norm, n_cal, n_hold, n_alt):
    """Call save(name, rows) as each table completes: NORM, then CAL cutoffs, then HOLD risk and ALT outcomes."""
    operators, ledger = fit_operators(source.fit), []
    score = partial(member_paths, operators, ledger=ledger)

    def maxima(paths):
        return {(arm,): path_maxima(path) for arm, path in paths.items()}

    norm = null_cohort(source, cells, NORM_ROLE, n_norm,
                       lambda observed: maxima(score(observed, NORM_ROLE, members=JOINTS[DESIGNATED])))
    scales, rows = norm_scales(norm)
    save("NORM", rows)
    cal = null_cohort(source, cells, "CAL", n_cal, lambda observed: maxima(bank(score(observed, "CAL"), scales)[0]))
    cuts = MappingProxyType({arm: calibrate({stratum: cal[stratum, arm] for stratum in NULL_CELLS}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))

    def read(role):
        return lambda observed: readings(*bank(score(observed, role), scales), cuts)

    hold = null_cohort(source, cells, "HOLD", n_hold, read("HOLD"))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, information = alt_cohort(source, cells, n_alt, read("ALT"))
    save("OUTCOMES", outcome_rows(cells, cuts, hits, information, risk))
    save("PAIRED", paired_rows(cuts, hits, information, risk))
    save("CROSSINGS", crossing_rows(cuts, hold, hits, information))
    save("FRAME", frame_rows(source, operators, cells["CLEAN"], n_alt))
    save("COST", cost_rows(ledger))


def strata_cells(width):
    """{null stratum: raw-fixed cell} of one width: CLEAN and the random-quarter x2 step from the onset."""
    declared = declared_cells(width)
    return MappingProxyType({stratum: declared[scenario] for stratum, scenario in NULL_CELLS.items()})


def design_record(seed, cells, sizes):
    """JSON-ready plan written before any draw: the P0 record plus arms, banks, scales and reading limits."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_C1_JOINT_BANK", status="EXPLORATORY", sizes=dict(sizes), batch_paths=BATCH_PATHS,
        numpy=np.__version__, strata=list(cells), targets=TARGETS, arms={arm: labels(arm) for arm in ARMS},
        joints={**JOINTS, BALANCED: JOINTS[DESIGNATED]}, contrasts=[" MINUS ".join(pair) for pair in CONTRASTS],
        members=dict(
            FULL="LR_JS PAGE MAXIMUM OVER WINDOWS ON ALL FITTED AXES",
            RESIDUAL="SAME KERNEL WITHOUT THE FIRST AXIS",
            MARKET=f"TWO-SIGN PAGE PAIR ON THE FIRST AXIS AT FIXED AMPLITUDE {PC1_AMPLITUDE:.6f}, NOT THE CELL SHIFT",
            SPATIAL=f"{SPATIAL_KIND} ON SQRT(K) Y / ||Y||; EVERY BLOCK, MARKET INCLUDED, READS THE FULL RADIUS",
            RMS="RAW KERNELS ON W (V / D): CAUSAL COORDINATE RMS BEFORE THE STATIC G0 MAP, SO AXES TILT WITH D"),
        scales=dict(
            UNIT="MEMBER SCALES FIXED AT ONE", role=NORM_ROLE, alpha=NORM_ALPHA, designated=DESIGNATED,
            rule="EACH MEMBER DIVIDED BY ITS LARGEST STRATUM NORM CUTOFF; FIXED BEFORE CAL, NEVER RETUNED"),
        joint_calibration="ONE STRICT CUTOFF PER ARM AND ALPHA ON THE JOINT PATH MAXIMUM; NO STANDALONE CUTOFF",
        market_target="FIRST POPULATION EIGENVECTOR; J UNDER SIGMA, NOISE, SCALES AND SIGNS AS THE RESIDUAL",
        crossing="MEMBERS ABOVE THE JOINT CUTOFF ON ITS FIRST ALARM DAY; NOT IDENTIFICATION OF THE DRIFT TYPE",
        risk="HOLD RISK IS PER NULL STRATUM AND COMMON TO BOTH TARGETS",
        uncertainty="HOLD WILSON 95; ALT NORMAL 95 OVER BASES; CONDITIONAL ON ONE FIT, SCALES AND CUTOFFS")


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day joint market and residual bank at K97.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or args.seed == P0_SEED:
        parser.error("need a new output directory and a non-negative seed other than the P0 seed")
    if sizes["n_norm"] < MIN_NORM or sizes["n_alt"] < 2 or min(sizes.values()) < 1:
        parser.error(f"need at least {MIN_NORM} NORM bases, two ALT bases and positive counts")
    args.output.mkdir(parents=True)
    cells = strata_cells(K97)
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run(make_source(args.seed, K97), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
