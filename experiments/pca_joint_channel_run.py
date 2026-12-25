"""IA-C4 runner: one-cutoff joint PC1 and residual Page banks on fresh synthetic Gaussian factor epochs."""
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
from experiments.pca_info_direction import SCORE_START, gaussian_increments, page_path
from experiments.pca_info_direction_run import (
    ALPHAS, BATCH_PATHS, DIMENSIONS, GAMMA, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, WINDOWS, base_outcomes, cost_rows,
    day_counts, make_world, path_maxima, timed)
from experiments.pca_info_direction_transfer import NAMESPACE as M2_NAMESPACE
from experiments.pca_info_direction_transfer import (
    FIT_DAYS, SCALE_FACTOR, STRATA, SUPPORT, VARIANCE_FACTOR, calibrate, deliver, first_hits, retained_kl)
from experiments.pca_scale_invariant import ARMS as KINDS
from experiments.pca_scale_invariant import _window, local_information_ratio, spatial_rows
from experiments.pca_scale_invariant_run import NAMESPACE as C1_NAMESPACE
from experiments.pca_scale_invariant_run import (
    ANGULAR_NAMESPACE, ANGULAR_ROLES, CUT, HORIZONS, J_GRID, SCENARIOS, SEED, SIZES, STREAMS, alternative, draws,
    exact_j, fit_rows, make_setup, raw_lr, signed_shift)
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

NAMESPACE = 0x43344A
PRIOR_NAMESPACES = (M2_NAMESPACE, C1_NAMESPACE, ANGULAR_NAMESPACE)
MODES = MappingProxyType({"clean": STRATA[:1], "clean-scale": STRATA})
TARGETS = ("MARKET", "SPARSE_RESIDUAL", "DIFFUSE_RESIDUAL", "MIXED_SPARSE")
DIFFUSE_STREAM, DEFAULT_KIND, PC1_AMPLITUDE = len(STREAMS) + 1, KINDS[0], math.sqrt(2.0 * J_GRID[0])
AXES = MappingProxyType({"PC1": slice(0, 1), "RESIDUAL": slice(1, None), "FULL": slice(None)})
REFERENCE, RESTRICTED, JOINT = "FULL_VECTOR_REFERENCE", "RESTRICTED_TARGET_DIAGNOSTIC", "DEPLOYABLE_JOINT"
ARMS = MappingProxyType({
    "FULL_RAW_LR_JS": (REFERENCE, "FULL_VECTOR"),
    "RESIDUAL_RAW_LR_JS": (RESTRICTED, "RESIDUAL_AXES"),
    "PC1_ONLY": (RESTRICTED, "PC1_AXIS"),
    "JOINT_RAW": (JOINT, "FULL_VECTOR"),
    "FULL_ANGULAR": (REFERENCE, "FULL_VECTOR"),
    "RESIDUAL_ANGULAR": (RESTRICTED, "RESIDUAL_AXES_AND_FULL_RADIUS"),
    "PC1_ANGULAR": (RESTRICTED, "PC1_AXIS_AND_FULL_RADIUS"),
    "JOINT_ANGULAR": (JOINT, "FULL_VECTOR")})
JOINTS = MappingProxyType({"JOINT_RAW": ("PC1_ONLY", "RESIDUAL_RAW_LR_JS"),
                           "JOINT_ANGULAR": ("PC1_ANGULAR", "RESIDUAL_ANGULAR")})
OPT_IN_ARMS = MappingProxyType({"MULTISCALE_WORKING": (JOINT, "FULL_VECTOR")})
CHANNELS, ATTRIBUTIONS = ("PC1", "RESIDUAL"), ("NO_ALARM", "PC1", "RESIDUAL", "BOTH")
CONTRASTS = (("JOINT_RAW", "FULL_RAW_LR_JS"), ("JOINT_ANGULAR", "FULL_ANGULAR"), ("JOINT_ANGULAR", "JOINT_RAW"))


def diffuse_generator(seed, namespace, width, role, base):
    """Generator of the diffuse residual signs of one base, keyed apart from the noise and sparse streams."""
    key = (width, ANGULAR_ROLES.index(role) + 1, DIFFUSE_STREAM, base)
    return np.random.default_rng(np.random.SeedSequence([seed, namespace], spawn_key=key))


def target_loadings(setup, role, bases, sparse):
    """{target: (B, K) unit latent loadings} from the sparse draws; MIXED_SPARSE splits its energy equally."""
    market, diffuse = np.zeros_like(sparse), np.zeros_like(sparse)
    market[:, 0] = 1.0
    for row, base in zip(diffuse, bases):
        rng = diffuse_generator(setup.seed, setup.namespace, setup.width, role, base)
        row[1:] = rng.choice((-1.0, 1.0), setup.width - 1) / math.sqrt(setup.width - 1)
    return dict(zip(TARGETS, (market, sparse, diffuse, math.sqrt(0.5) * (market + sparse))))


def pc1_pair(y):
    """(B, LENGTH) larger of two scalar working Page paths at plus and minus PC1_AMPLITUDE."""
    return np.maximum(*(page_path(gaussian_increments(y, np.array([sign * PC1_AMPLITUDE]))) for sign in (1.0, -1.0)))


def angular_path(Z, kind):
    """(B, LENGTH) Page maximum over WINDOWS of one spatial kind on rows already divided by the full radius."""
    return np.maximum.reduce([page_path(_window(Z, window)[1][kind]) for window in WINDOWS])


def score(setup, X, kind, cohort, ledger):
    """{arm: (B, LENGTH) path} from the frozen FIT; each joint is the unweighted maximum of its two channels."""
    Y = (X - setup.fitted.center) @ setup.fitted.whitener.T
    Z, paths, raw, angular = spatial_rows(Y), {}, partial(raw_lr, "LR_JS"), partial(angular_path, kind=kind)
    for arm, kernel, rows in (
            ("FULL_RAW_LR_JS", raw, Y), ("RESIDUAL_RAW_LR_JS", raw, Y[..., 1:]), ("PC1_ONLY", pc1_pair, Y[..., :1]),
            ("FULL_ANGULAR", angular, Z), ("RESIDUAL_ANGULAR", angular, Z[..., 1:]),
            ("PC1_ANGULAR", angular, Z[..., :1])):
        with timed(ledger, setup.width, cohort, arm, len(X)):
            paths[arm] = kernel(rows)
    paths.update({joint: np.maximum(*(paths[arm] for arm in channels)) for joint, channels in JOINTS.items()})
    return paths


def attribution(channels, days, records):
    """(records, B) ATTRIBUTIONS codes of (2, B, LENGTH) channel paths read on the joint first-hit days."""
    codes, rows = [], np.arange(channels.shape[1])
    for day, record in zip(days, records):
        pc1, residual = (channels[:, rows, day - 1] > record["cutoff"]) & (day > 0)
        codes.append(pc1 + 2 * residual)
    return np.stack(codes)


def readings(paths, cuts):
    """{(arm, reading): (records, B)}: first-hit days per arm, then attribution and channels of fully scored joints."""
    out = {(arm, "DAY"): first_hits(path, cuts[arm]) for arm, path in paths.items()}
    for joint, arms in JOINTS.items():
        if not paths.keys() >= set(arms):
            continue
        out[joint, "ATTRIBUTION"] = attribution(np.stack([paths[arm] for arm in arms]), out[joint, "DAY"], cuts[joint])
        out.update({(joint, name): first_hits(paths[arm], cuts[joint]) for name, arm in zip(CHANNELS, arms)})
    return out


def cut_records(maxima):
    """Cut records of one arm: CLEAN and COMPOSITE for both strata, CLEAN alone in the quick mode."""
    if len(maxima) > 1:
        return calibrate(maxima)
    records = calibrate(dict.fromkeys(STRATA, maxima["CLEAN"]))
    return [{name: value for name, value in record.items() if name != "cutoff_scale_x2"}
            for record in records if record["calibration"] == "CLEAN"]


def null_cohort(setup, kind, role, n, strata, reduce, ledger, scorer=score):
    """{(stratum, *reading): values, bases last} of reduce(paths); every stratum shares every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        noise, _ = draws(setup, role, range(start, min(start + BATCH_PATHS, n)))
        for stratum in strata:
            for key, values in reduce(scorer(setup, deliver(noise, stratum), kind, role, ledger)).items():
                parts.setdefault((stratum, *key), []).append(values)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def alt_cohort(setup, kind, n, cuts, scenarios, ledger, scorer=score, names=TARGETS):
    """({(j, target, scenario, arm, reading): (records, 2 signs, n)}, {target: (n, K) loadings}) on shared bases."""
    parts, loadings = {}, {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        noise, sparse = draws(setup, "ALT", bases)
        targets = target_loadings(setup, "ALT", bases, sparse)
        targets = {name: targets[name] for name in names}
        for target, loading in targets.items():
            loadings.setdefault(target, []).append(loading)
        for j, (target, loading), scenario in product(J_GRID, targets.items(), scenarios):
            X = alternative(setup.population, noise, loading, j, scenario)
            for key, values in readings(scorer(setup, X, kind, "ALT", ledger), cuts).items():
                parts.setdefault((j, target, scenario, *key), []).append(values.reshape(-1, 2, len(bases)))
    return ({key: np.concatenate(values, axis=-1) for key, values in parts.items()},
            {target: np.concatenate(values) for target, values in loadings.items()})


def labels(setup, arm, kind):
    """Identity columns of one arm; restricted channel monitors are target diagnostics, not deployable comparisons."""
    role, observes = {**ARMS, **OPT_IN_ARMS}[arm]
    return dict(K=setup.width, arm=arm, score_kind=kind if "ANGULAR" in arm else "RAW", role=role,
                deployable=role != RESTRICTED, observes=observes)


def calibration_rows(setup, kind, cuts):
    """One CAL row per arm and cut record with every stratum cutoff that was fitted."""
    return [dict(**labels(setup, arm, kind), **record) for arm, records in cuts.items() for record in records]


def risk_rows(setup, kind, cuts, hold, strata):
    """One HOLD row per arm, cut record and stratum: risk by horizon, Wilson bounds and the worst stratum."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in strata:
            days = hold[stratum, arm, "DAY"][m]
            row = dict(**labels(setup, arm, kind), **{name: record[name] for name in CUT}, stratum=stratum,
                       n_hold=len(days))
            for horizon, last in HORIZONS.items():
                events = int(((days > 0) & (days <= last)).sum())
                lower, upper = wilson(events, len(days))
                row.update({f"{horizon}_events": events, f"{horizon}_risk": events / len(days),
                            f"{horizon}_lower": lower, f"{horizon}_upper": upper})
            group.append(row)
        worst = {f"worst_stratum_{name}_risk": max(row[f"{name}_risk"] for row in group) for name in HORIZONS}
        rows += [dict(row, **worst, n_strata=len(group)) for row in group]
    return rows


def outcome_rows(setup, kind, cuts, hits, risk):
    """One ALT row per arm, cut record and cell; intervals are over bases after averaging both signs."""
    null = {(row["arm"], row["calibration"], row["nominal_alpha"], row["stratum"]): row for row in risk}
    rows = []
    for (j, target, scenario, arm, reading), cell in hits.items():
        if reading != "DAY":
            continue
        stratum = SCENARIOS[scenario][0]
        for record, days in zip(cuts[arm], cell):
            matched = null[arm, record["calibration"], record["nominal_alpha"], stratum]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(setup, arm, kind), **{name: record[name] for name in CUT}, target=target, j=j,
                scenario=scenario, exact_j=exact_j(j, scenario), null_stratum=stratum,
                hold_epoch_risk=matched["epoch_risk"],
                worst_stratum_hold_epoch_risk=matched["worst_stratum_epoch_risk"], n_base=days.shape[1],
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()), **day_counts(category),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(setup, kind, cuts, hits, risk, contrasts=CONTRASTS):
    """Paired base-level differences of deployable arms with the attained worst-stratum HOLD risk of both sides."""
    worst = {(row["arm"], row["calibration"], row["nominal_alpha"]): row["worst_stratum_epoch_risk"] for row in risk}
    rows = []
    for (j, target, scenario), (arm, other) in product(dict.fromkeys(key[:3] for key in hits), contrasts):
        left, right = (hits[j, target, scenario, name, "DAY"] for name in (arm, other))
        for m, record in enumerate(cuts[arm]):
            cut, reference = (record["calibration"], record["nominal_alpha"]), base_outcomes(right[m])
            rows += [dict(K=setup.width, angular_kind=kind, target=target, j=j, scenario=scenario, arm=arm,
                          reference=other, calibration=cut[0], nominal_alpha=cut[1], outcome=outcome,
                          n_base=len(values), **mean_interval(values - reference[outcome]),
                          arm_worst_hold_risk=worst[(arm, *cut)], reference_worst_hold_risk=worst[(other, *cut)],
                          status="EXPLORATORY_AT_COMMON_NOMINAL_ALPHA")
                     for outcome, values in base_outcomes(left[m]).items()]
    return rows


def attribution_rows(setup, kind, cuts, hold, hits):
    """One row per joint arm, cut record and HOLD or ALT cell: first-hit attribution and channel crossings."""
    cells = [(dict(cohort="HOLD", target="NO_DRIFT", j=0.0, scenario="NO_DRIFT", stratum=stratum), hold, (stratum,))
             for stratum in dict.fromkeys(key[0] for key in hold)]
    cells += [(dict(cohort="ALT", target=target, j=j, scenario=scenario, stratum=SCENARIOS[scenario][0]), hits,
               (j, target, scenario)) for j, target, scenario in dict.fromkeys(key[:3] for key in hits)]
    rows = []
    for (cell, values, key), joint in product(cells, JOINTS):
        for m, record in enumerate(cuts[joint]):
            codes, category = values[(*key, joint, "ATTRIBUTION")][m], endpoint(values[(*key, joint, "DAY")][m])[0]
            row = dict(**labels(setup, joint, kind), **cell, **{name: record[name] for name in CUT}, n_paths=codes.size)
            for code, name in enumerate(ATTRIBUTIONS):
                row[f"attributed_{name.lower()}"] = int((codes == code).sum())
                row[f"useful_attributed_{name.lower()}"] = int(((codes == code) & (category == "USEFUL")).sum())
            for channel in CHANNELS:
                counts = day_counts(endpoint(values[(*key, joint, channel)][m])[0])
                row.update({f"{channel.lower()}_at_joint_cutoff_{name}": value for name, value in counts.items()})
            rows.append(row)
    return rows


def geometry_rows(setup, loadings, scenarios):
    """One row per ALT cell and fitted channel: raw projected KL, shares of J and the separate cost proxy."""
    rows, population, A = [], setup.population, setup.fitted.whitener
    cost = make_world(setup.seed, setup.width).cost
    for j, (target, loading), scenario in product(J_GRID, loadings.items(), scenarios):
        sigma = VARIANCE_FACTOR[SCENARIOS[scenario][0]] * population.sigma
        delta = signed_shift(population, loading, j, scenario)[:len(loading)].T
        exact = retained_kl(np.eye(setup.width), sigma, delta)
        kl = {channel: retained_kl(A[axes], sigma, delta) for channel, axes in AXES.items()}
        overlap = float(((kl["PC1"] + kl["RESIDUAL"] - kl["FULL"]) / exact).mean())
        for channel, values in kl.items():
            d = len(A[AXES[channel]])
            rows.append(dict(
                K=setup.width, target=target, j=j, scenario=scenario, channel=channel, d=d, n_base=len(values),
                population_j=float(exact.mean()),
                population_j_max_error=float(np.abs(exact - exact_j(j, scenario)).max()),
                projected_kl_mean=float(values.mean()), projected_kl_min=float(values.min()),
                projected_kl_max=float(values.max()), projected_kl_share=float((values / exact).mean()),
                channel_overlap_share=overlap, mixture_cost=float(cost[d - 1]),
                information_over_cost=float(values.mean() / cost[d - 1])))
    return rows


def local_fisher_rows(setup, loadings):
    """Local angular-to-raw Fisher ratios per target and channel in the ideal N(delta, I) geometry only."""
    rows, ratio = [], local_information_ratio(setup.width)
    for (target, loading), (channel, axes) in product(loadings.items(), AXES.items()):
        factor = float(np.sum(loading[:, axes] ** 2, axis=1).mean())
        rows.append(dict(K=setup.width, target=target, channel=channel, full_angular_fisher_ratio=ratio,
                         projection_factor=factor, channel_fisher_ratio=ratio * factor,
                         geometry="IDEAL_WHITENED_ISOTROPIC_GAUSSIAN_LOCAL"))
    return rows


def run_width(setup, kind, strata, n_cal, n_hold, n_alt):
    """{table: rows} of one width: CAL cutoffs frozen first, then HOLD risk and ALT outcomes on disjoint bases."""
    ledger, scenarios = [], tuple(name for name, (stratum, _) in SCENARIOS.items() if stratum in strata)
    cal = null_cohort(setup, kind, "CAL", n_cal, strata,
                      lambda paths: {(arm,): path_maxima(path) for arm, path in paths.items()}, ledger)
    cuts = {arm: cut_records({stratum: cal[stratum, arm] for stratum in strata}) for arm in ARMS}
    hold = null_cohort(setup, kind, "HOLD", n_hold, strata, partial(readings, cuts=cuts), ledger)
    risk = risk_rows(setup, kind, cuts, hold, strata)
    hits, loadings = alt_cohort(setup, kind, n_alt, cuts, scenarios, ledger)
    print(f"K={setup.width}: done", file=sys.stderr, flush=True)
    return dict(
        CALIBRATION=calibration_rows(setup, kind, cuts), HOLD=risk,
        OUTCOMES=outcome_rows(setup, kind, cuts, hits, risk),
        PAIRED=paired_rows(setup, kind, cuts, hits, risk),
        ATTRIBUTION=attribution_rows(setup, kind, cuts, hold, hits),
        GEOMETRY=geometry_rows(setup, loadings, scenarios), LOCAL_FISHER=local_fisher_rows(setup, loadings),
        FIT=fit_rows(setup), COST=cost_rows(ledger))


def design(seed, namespace, dimensions, mode, kind, source, sizes):
    """Deterministic design metadata of one run; wall times stay in COST.csv."""
    return dict(
        stage="IA_C4_JOINT_CHANNELS", seed=seed, namespace=namespace, prior_namespaces=PRIOR_NAMESPACES, mode=mode,
        strata=MODES[mode], dimensions=dimensions, sizes=sizes, numpy=np.__version__, batch_paths=BATCH_PATHS,
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM",
        key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(K, ROLE, STREAM, BASE)), ROLE AND STREAM CODES FROM 1",
        codes=dict(role=ANGULAR_ROLES, stream=(*STREAMS, "DIFFUSE_SIGNS")),
        data=dict(source="SYNTHETIC_ONLY", noise="IID_GAUSSIAN", population="M2 FACTOR SPECTRUM, FRESH FRAME"),
        fit=dict(days=FIT_DAYS, draws=1, updates=False, covariance="LEDOIT_WOLF", center="FIT COLUMN MEANS",
                 intervals="CONDITIONAL ON THE SINGLE FIT DRAW OF EACH WIDTH"),
        targets=dict(
            names=TARGETS, j=J_GRID, definition="0.5 d' SIGMA^-1 d WITH POPULATION SIGMA, EQUAL ACROSS TARGETS",
            MARKET="FIRST POPULATION EIGENVECTOR",
            SPARSE_RESIDUAL=f"{SUPPORT} RANDOM RESIDUAL EIGENVECTORS, EQUAL LOADINGS, RANDOM SIGNS",
            DIFFUSE_RESIDUAL="ALL RESIDUAL EIGENVECTORS, EQUAL LOADINGS, RANDOM SIGNS",
            MIXED_SPARSE="HALF OF J ON MARKET, HALF ON THE SPARSE RESIDUAL TARGET OF THE SAME BASE",
            pairing="NOISE, BASES AND SIGN PAIRS ARE SHARED BY TARGETS, J AND SCENARIOS; SIGNS ARE AVERAGED FIRST"),
        scenarios={name: dict(null_stratum=stratum, shift_gain=gain, exact_j=[exact_j(j, name) for j in J_GRID])
                   for name, (stratum, gain) in SCENARIOS.items() if stratum in MODES[mode]},
        scale=dict(factor=SCALE_FACTOR, start=ONSET, run_here=mode != "clean"),
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   useful_loss="DAY - 125", hit="FIRST_STRICT_GT", onset_reset=False),
        arms={arm: dict(role=role, observes=observes) for arm, (role, observes) in ARMS.items()},
        channels=dict(
            joints=dict(JOINTS), weights=(1.0, 1.0), windows=WINDOWS,
            residual="LR_JS KERNEL ON EVERY FITTED AXIS EXCEPT THE FIRST",
            pc1=dict(amplitude=PC1_AMPLITUDE, signs="BOTH",
                     rule="SQRT(2 J) OF THE WEAKEST DECLARED J; MATCHES THE MARKET SHIFT OF THAT CELL, NEVER TUNED"),
            joint="ONE CAL CUTOFF ON THE MAXIMUM OF BOTH CHANNEL PATHS; NO FAMILY LABEL OR SUPPORT ACCESS",
            attribution="CHANNELS STRICTLY ABOVE THE JOINT CUTOFF ON ITS FIRST-HIT DAY; A MONITOR OUTPUT, NOT A "
                        "DRIFT-FAMILY LABEL",
            channel_counts="FIRST HITS OF EACH CHANNEL PATH AT THE JOINT CUTOFF, NOT AT A CUTOFF OF ITS OWN"),
        angular=dict(
            kind=kind, kind_source=source, rows="SQRT(K) Y / ||Y|| OF THE FULL FITTED VECTOR, SPLIT AFTERWARDS",
            pc1="FIRST ANGULAR COORDINATE WITH ITS MAGNITUDE, DIRECTION FROM EARLIER ANGULAR ROWS ONLY",
            caveat="SPATIAL_SIGN_BET BETS ON THE SIGN OF EACH CHANNEL PROJECTION, SO ITS PC1 BET DROPS THE MAGNITUDE"),
        calibration=dict(alphas=ALPHAS, CLEAN="CLEAN CAL CUTOFF",
                         COMPOSITE="MAXIMUM OF PER-STRATUM CAL CUTOFFS, CLEAN-SCALE MODE ONLY",
                         rule="STRICT_CUTOFF_OF_CAL_EPOCH_MAXIMA", unattainable="INFINITE_ALL_MISS",
                         sharing="ONE CUTOFF PER ARM AND K FOR EVERY TARGET, J AND SCENARIO"),
        selection="NONE ON HOLD OR ALT; THE ANGULAR KIND IS FIXED BY THE CALLER",
        uncertainty=dict(hold="WILSON 95", alt="NORMAL 95 OVER BASES", worst_stratum="PLUG-IN MAXIMUM"),
        geometry=dict(
            projected_kl="0.5 (A d)' (A SIGMA A')^-1 (A d) OF THE RAW FITTED ROWS IN A; PC1 AND RESIDUAL SHARES "
                         "OVERLAP BECAUSE A SIGMA A' IS NOT DIAGONAL",
            proxy="I(A) / M(d, GAMMA), THE DESCRIPTIVE H6/H7 MIXTURE-COST RATIO; NOT A BOUND ON ANY PAGE BANK HERE",
            gamma=GAMMA,
            local_fisher="N(DELTA, I) ROWS ABOUT THE TRUE CENTER AS DELTA -> 0; THE RADIUS IS INDEPENDENT OF THE "
                         "ANGLE, SO ANY COORDINATE BLOCK OF THE FULL ANGULAR ROW KEEPS THE FULL RATIO TIMES ITS SHARE "
                         "OF ||DELTA||^2; NO FITTED-FRAME, FINITE-J OR DETECTION CLAIM"),
        timing="PER KERNEL; JOINTS COST THEIR TWO CHANNELS; SIMULATION, WHITENING AND NORMALIZATION EXCLUDED",
        not_run=("NATIVE_DATA", "HEAVY_TAIL_STRESS", "SUBSPACE_MASKS"))


def main(argv=None):
    """Command-line entry point: run the requested widths and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="Joint PC1 and residual detection under one calibration.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=tuple(MODES), default="clean",
                        help="clean is the quick mode; clean-scale adds the scale stratum, RAW_FIXED and SNR_FIXED")
    parser.add_argument("--dimension", type=int, nargs="+", choices=DIMENSIONS, default=list(DIMENSIONS))
    parser.add_argument("--angular-kind", choices=KINDS, help=f"C2 finalist kind; default {DEFAULT_KIND}")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--namespace", type=int, default=NAMESPACE)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes, dimensions = {name: getattr(args, name) for name in SIZES}, tuple(dict.fromkeys(args.dimension))
    if (args.output.exists() or args.seed < 0 or args.namespace < 1 or args.namespace in PRIOR_NAMESPACES
            or min(sizes.values()) < 1):
        parser.error("need a new output directory, seed >= 0, a positive unused namespace and positive counts")
    kind, source = args.angular_kind or DEFAULT_KIND, "CLI" if args.angular_kind else "DEFAULT_NO_FINALIST_SUPPLIED"
    args.output.mkdir(parents=True)
    runs = [run_width(make_setup(args.seed, args.namespace, "FACTOR", width), kind, MODES[args.mode], **sizes)
            for width in dimensions]
    for table in runs[0]:
        save_fair_csv(pd.DataFrame([row for run in runs for row in run[table]]), args.output / f"{table}.csv")
    meta = design(args.seed, args.namespace, dimensions, args.mode, kind, source, sizes)
    (args.output / "DESIGN.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
