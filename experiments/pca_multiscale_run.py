"""IA-C6 runner: one causal soft-threshold residual member added to the C4 joint raw channels under one cutoff."""
import argparse
import json
from functools import partial
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    ALPHAS, BATCH_PATHS, LENGTH, LOSS_CAP, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS, cost_rows, path_maxima, timed)
from experiments.pca_info_direction_transfer import FIT_DAYS, SUPPORT
from experiments.pca_joint_channel_run import NAMESPACE as C4_NAMESPACE
from experiments.pca_joint_channel_run import PRIOR_NAMESPACES as C4_PRIOR_NAMESPACES
from experiments.pca_joint_channel_run import (
    AXES, JOINTS, MODES, OPT_IN_ARMS, alt_cohort, calibration_rows, cut_records, geometry_rows, null_cohort,
    outcome_rows, paired_rows, pc1_pair, readings, risk_rows)
from experiments.pca_scale_invariant_run import J_GRID, SEED, fit_rows, make_setup, raw_lr
from jepadrift.pipelines import save_fair_csv

NAMESPACE, C5_NAMESPACE, WIDTH = 0x534D, 0x5354, 97
PRIOR_NAMESPACES = (*C4_PRIOR_NAMESPACES, C4_NAMESPACE, C5_NAMESPACE)
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
TARGETS, STRATA, KIND = ("SPARSE_RESIDUAL", "DIFFUSE_RESIDUAL"), MODES["clean"], "NOT_RUN"
SOFT, SOFT_FAMILY, (EXTRA,) = "RESIDUAL_SOFT", "LR_SOFT1", OPT_IN_ARMS
KERNELS = MappingProxyType({
    "FULL_RAW_LR_JS": (partial(raw_lr, "LR_JS"), "FULL"), "PC1_ONLY": (pc1_pair, "PC1"),
    "RESIDUAL_RAW_LR_JS": (partial(raw_lr, "LR_JS"), "RESIDUAL"), SOFT: (partial(raw_lr, SOFT_FAMILY), "RESIDUAL")})
MEMBERS = MappingProxyType({"FULL_RAW_LR_JS": ("FULL_RAW_LR_JS",), "JOINT_RAW": JOINTS["JOINT_RAW"],
                            EXTRA: (*JOINTS["JOINT_RAW"], SOFT)})
CONTRASTS = ((EXTRA, "JOINT_RAW"), (EXTRA, "FULL_RAW_LR_JS"), ("JOINT_RAW", "FULL_RAW_LR_JS"))


def channel_paths(setup, X, cohort, ledger):
    """{kernel: (B, LENGTH) path} of KERNELS on frozen FIT coordinates, directions from earlier rows only."""
    Y, paths = (X - setup.fitted.center) @ setup.fitted.whitener.T, {}
    for name, (kernel, channel) in KERNELS.items():
        with timed(ledger, setup.width, cohort, name, len(X)):
            paths[name] = kernel(Y[..., AXES[channel]])
    return paths


def score(setup, X, kind, cohort, ledger):
    """{arm: (B, LENGTH) path}, each the unweighted maximum of its MEMBERS; kind only matches the C4 scorer."""
    paths = channel_paths(setup, X, cohort, ledger)
    return {arm: np.maximum.reduce([paths[name] for name in names]) for arm, names in MEMBERS.items()}


def sparsity_rows(setup, loadings):
    """One row per target: concentration of its shift energy on the fitted residual axes that are thresholded."""
    rows = []
    for target, loading in loadings.items():
        energy = (setup.population.returns(loading) @ setup.fitted.whitener[AXES["RESIDUAL"]].T) ** 2
        total = energy.sum(axis=1)
        top = np.sort(energy, axis=1)[:, -SUPPORT:].sum(axis=1)
        rows.append(dict(K=setup.width, target=target, n_base=len(loading),
                         population_axes=int(np.count_nonzero(loading, axis=1).max()),
                         fitted_effective_axes=float((total ** 2 / (energy ** 2).sum(axis=1)).mean()),
                         fitted_top_support_share=float((top / total).mean())))
    return rows


def run_pilot(setup, n_cal, n_hold, n_alt):
    """{table: rows}: one CAL cutoff per arm frozen first, then HOLD risk and paired ALT outcomes on fresh bases."""
    ledger = []
    cal = null_cohort(setup, KIND, "CAL", n_cal, STRATA,
                      lambda paths: {(arm,): path_maxima(path) for arm, path in paths.items()}, ledger, score)
    cuts = {arm: cut_records({stratum: cal[stratum, arm] for stratum in STRATA}) for arm in MEMBERS}
    hold = null_cohort(setup, KIND, "HOLD", n_hold, STRATA, partial(readings, cuts=cuts), ledger, score)
    risk = risk_rows(setup, KIND, cuts, hold, STRATA)
    hits, loadings = alt_cohort(setup, KIND, n_alt, cuts, ("CLEAN",), ledger, score, TARGETS)
    return dict(
        CALIBRATION=calibration_rows(setup, KIND, cuts), HOLD=risk,
        OUTCOMES=outcome_rows(setup, KIND, cuts, hits, risk),
        PAIRED=paired_rows(setup, KIND, cuts, hits, risk, CONTRASTS),
        GEOMETRY=geometry_rows(setup, loadings, ("CLEAN",)), FITTED_SPARSITY=sparsity_rows(setup, loadings),
        FIT=fit_rows(setup), COST=cost_rows(ledger))


def design(seed, sizes):
    """Deterministic design metadata of one run; wall times stay in COST.csv."""
    return dict(
        stage="IA_C6_SPARSE_DENSE_CHECK", label="WORKING SPARSE/DENSE BENCHMARK, NOT AN IMPLEMENTATION OF OCD",
        seed=seed, namespace=NAMESPACE, prior_namespaces=PRIOR_NAMESPACES, dimension=WIDTH, sizes=sizes,
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        key="C4 KEYS: SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(K, ROLE, STREAM, BASE))",
        data=dict(source="SYNTHETIC_ONLY", noise="IID_GAUSSIAN", population="M2 FACTOR SPECTRUM, FRESH FRAME"),
        fit=dict(days=FIT_DAYS, draws=1, updates=False, covariance="LEDOIT_WOLF", center="FIT COLUMN MEANS",
                 intervals="CONDITIONAL ON THE SINGLE FIT DRAW"),
        targets=dict(
            names=TARGETS, j=J_GRID, definition="0.5 d' SIGMA^-1 d WITH POPULATION SIGMA, EQUAL ACROSS TARGETS",
            pairing="NOISE, BASES AND SIGN PAIRS ARE SHARED BY TARGETS AND J; SIGNS ARE AVERAGED FIRST",
            caveat="SPARSE IN POPULATION EIGENVECTORS; FITTED_SPARSITY SHOWS THE SPREAD OVER THE THRESHOLDED AXES"),
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   useful_loss="DAY - 125", hit="FIRST_STRICT_GT", onset_reset=False),
        arms=dict(MEMBERS), windows=WINDOWS, soft=dict(LR_FAMILIES[SOFT_FAMILY], axes="RESIDUAL"),
        calibration=dict(alphas=ALPHAS, rule="STRICT_CUTOFF_OF_CAL_EPOCH_MAXIMA", unattainable="INFINITE_ALL_MISS",
                         sharing="ONE CUTOFF PER ARM ON THE MAXIMUM OF ITS MEMBERS FOR EVERY TARGET AND J"),
        selection="NONE; EVERY ARM AND CELL IS REPORTED",
        uncertainty=dict(hold="POINTWISE WILSON 95", alt="POINTWISE NORMAL 95 OVER BASES"),
        timing="PER KERNEL; SIMULATION AND WHITENING EXCLUDED")


def main(argv=None):
    """Command-line entry point: run the K97 pilot and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="One sparse member added to the joint PC1 and residual channels.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1:
        parser.error("need a new output directory, seed >= 0 and positive counts")
    args.output.mkdir(parents=True)
    for table, rows in run_pilot(make_setup(args.seed, NAMESPACE, "FACTOR", WIDTH), **sizes).items():
        save_fair_csv(pd.DataFrame(rows), args.output / f"{table}.csv")
    (args.output / "DESIGN.json").write_text(json.dumps(design(args.seed, sizes), indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
