"""IA-R1B synthetic pilot: HOLD risk and ALT power of the robust sensors under three CAL threshold profiles."""
import argparse
import json
import time
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import audit_shape_transport as ia1
from experiments import robust_sensors_r1 as r1
from experiments.audit_shape_runner import SCAN_START, binding_stratum, endpoint, first_hit, mean_interval, world_key
from experiments.pca_ia_continuous import strict_cutoff
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

ALPHAS = (.01, .025, .05, .075)
PROFILES = ("CLEAN_ONLY", "COMPOSITE", "NUISANCE_KNOWN")
SETTINGS = tuple(product(ALPHAS, PROFILES))
STRATA = ia1.NUISANCES
DEPLOYABLE, DIAGNOSTIC = "DEPLOYABLE", "DIAGNOSTIC"
ACCESS = {**dict.fromkeys(r1.ARMS, "DELIVERED_AND_FIT"),
          ia1.ORACLE: ia1.PRIVILEGED_ACCESS,
          "ORACLE_UNDO": ia1.PRIVILEGED_ACCESS + "_AND_EXACT_NUISANCE_INVERSE",
          "SIGN_ZERO_DIAG": "ZERO_GENERATOR_CENTER"}
BATCH, SEED, FIT_ID = 64, 0, 0


def checked(arm, w):
    """w unchanged, once verified finite exactly on the arm's active days (pair ends for PAIRS) and NaN elsewhere."""
    active = np.zeros(ia1.LENGTH, dtype=bool)
    active[SCAN_START - 1::(2 if arm == r1.PAIRS else 1)] = True
    if w.shape[1:] != active.shape or np.isinf(w).any() or (np.isfinite(w) != active).any():
        raise ValueError(f"{arm}: scores must be finite on every active day and NaN on every other day")
    return w


def fit_cutoffs(maxima):
    """{alpha: (rank k, {stratum: strict cutoff})} from the CAL null epoch maxima of each stratum."""
    out = {}
    for alpha in ALPHAS:
        fitted = {s: strict_cutoff(maxima[s], alpha) for s in STRATA}
        out[alpha] = fitted["CLEAN"][1], {s: cutoff for s, (cutoff, _) in fitted.items()}
    return out


def threshold(per, profile, stratum):
    """Cutoff applied on one evaluated stratum; only NUISANCE_KNOWN looks at which stratum that is."""
    return {"CLEAN_ONLY": per["CLEAN"], "COMPOSITE": max(per.values()), "NUISANCE_KNOWN": per[stratum]}[profile]


def labels(rho0, arm, profile=None):
    """Identity columns; privileged arms and the NUISANCE_KNOWN profile are never read as deployable."""
    known = profile == "NUISANCE_KNOWN"
    return dict(rho0=rho0, arm=arm, access=ACCESS[arm] + "_AND_STRATUM_LABEL" * known,
                interpretation=DEPLOYABLE if arm in r1.ARMS and not known else DIAGNOSTIC)


def cohort(key, role, n, rho0, fitted, reduce, cost, targets):
    """{(target, stratum, arm): reduced scores, bases last} over batches of matched bases; each path is scored once."""
    out, seconds = {}, {DEPLOYABLE: 0., DIAGNOSTIC: 0.}
    for start in range(0, n, BATCH):
        normals = ia1.innovations(role, range(start, min(start + BATCH, n)), namespace=key)
        for target, rho1 in targets.items():
            paths = ia1.simulate(normals, rho0, rho1)
            for stratum in STRATA:
                delivered = ia1.deliver(paths, stratum, fitted.reference)
                clock = time.perf_counter()
                scores = r1.statistics(delivered, fitted)
                middle = time.perf_counter()
                privileged = r1.diagnostics(delivered, paths, fitted)
                seconds[DIAGNOSTIC] += time.perf_counter() - middle
                seconds[DEPLOYABLE] += middle - clock
                for arm, w in {**scores, **privileged}.items():
                    out.setdefault((target, stratum, arm), []).append(reduce(arm, stratum, checked(arm, w)))
    n_paths = n * len(targets) * len(STRATA)
    cost += [dict(rho0=rho0, role=role, suite=suite, n_paths=n_paths, seconds=s, seconds_per_path=s / n_paths)
             for suite, s in seconds.items()]
    return {cell: np.concatenate(parts, axis=-1) for cell, parts in out.items()}


def cutoff_rows(rho0, n, cuts):
    """One CAL row per arm, alpha and stratum, with the composite cutoff and every stratum attaining it."""
    rows = []
    for arm, alpha in product(ACCESS, ALPHAS):
        k, per = cuts[arm][alpha]
        tied = ";".join(binding_stratum(per)[1])
        rows += [dict(**labels(rho0, arm), alpha=alpha, stratum=s, n=n, rank_k=k, attainable=k <= n, cutoff=per[s],
                      composite_cutoff=max(per.values()), binding_strata=tied) for s in STRATA]
    return rows


def risk_rows(rho0, n, cuts, hold):
    """One HOLD null row per arm, alpha, profile and stratum; worst_* repeats the profile's largest stratum risk."""
    rows = []
    for arm, (m, (alpha, profile)) in product(ACCESS, enumerate(SETTINGS)):
        group = []
        for stratum in STRATA:
            first = hold[None, stratum, arm][m]
            category, events = endpoint(first)[0], int((first > 0).sum())
            lower, upper = wilson(events, n)
            group.append(dict(**labels(rho0, arm, profile), alpha=alpha, profile=profile, stratum=stratum,
                              threshold=threshold(cuts[arm][alpha][1], profile, stratum), n=n, events=events,
                              risk=events / n, wilson_lower=lower, wilson_upper=upper,
                              pre_onset=int((category == "PRE_ONSET").sum()),
                              useful_window=int((category == "USEFUL").sum())))
        worst = max(group, key=lambda row: row["risk"])
        rows += [dict(**row, worst_risk=worst["risk"], worst_stratum=worst["stratum"]) for row in group]
    return rows


def power_rows(rho0, n, cuts, alt):
    """One ALT row per J, stratum, arm, alpha and profile; intervals are over bases after averaging both signs."""
    rows = []
    for j, stratum, arm, (m, (alpha, profile)) in product(ia1.J_TARGETS, STRATA, ACCESS, enumerate(SETTINGS)):
        category, loss = endpoint(np.stack([alt[(j, side), stratum, arm][m] for side in ia1.SIDES]))
        useful = category == "USEFUL"
        recall, capped = mean_interval(useful.mean(axis=0)), mean_interval(loss.mean(axis=0))
        rows.append(dict(**labels(rho0, arm, profile), j=j, alpha=alpha, profile=profile, stratum=stratum,
                         threshold=threshold(cuts[arm][alpha][1], profile, stratum), n_base=n,
                         useful_plus=int(useful[0].sum()), useful_minus=int(useful[1].sum()),
                         **{f"recall_{name}": v for name, v in recall.items()},
                         **{f"loss_{name}": v for name, v in capped.items()},
                         mean_useful_delay=float(loss[useful].mean()) if useful.any() else np.nan,
                         pre_onset=int((category == "PRE_ONSET").sum()), late=int((category == "LATE").sum()),
                         none=int((category == "NONE").sum())))
    return rows


def run_world(rho0, namespace, n_cal, n_hold, n_alt):
    """CUTOFFS, RISK, POWER and COST rows of one rho0 world: one FIT path, then independent CAL, HOLD, ALT bases."""
    key, grid, cost = world_key(SEED, namespace, rho0, FIT_ID), ia1.target_grid(), []
    fitted = r1.fit(ia1.simulate(ia1.innovations("FIT", (0,), ia1.FIT_LENGTH, namespace=key), rho0))
    cal = cohort(key, "CAL", n_cal, rho0, fitted,
                 lambda arm, stratum, w: np.nanmax(w[:, SCAN_START - 1:], axis=1), cost, {None: None})
    cuts = {arm: fit_cutoffs({s: cal[None, s, arm] for s in STRATA}) for arm in ACCESS}

    def hits(arm, stratum, w):
        return np.stack([first_hit(w, threshold(cuts[arm][alpha][1], profile, stratum))
                         for alpha, profile in SETTINGS])

    hold = cohort(key, "HOLD", n_hold, rho0, fitted, hits, cost, {None: None})
    alt = cohort(key, "ALT", n_alt, rho0, fitted, hits, cost,
                 {(j, side): grid[rho0, j, side] for j in ia1.J_TARGETS for side in ia1.SIDES})
    return dict(CUTOFFS=cutoff_rows(rho0, n_cal, cuts), RISK=risk_rows(rho0, n_hold, cuts, hold),
                POWER=power_rows(rho0, n_alt, cuts, alt), COST=cost)


def main(argv=None):
    """Command-line entry point: run the requested rho0 worlds and write the aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="IA-R1B synthetic pilot and threshold profiles.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--namespace", type=int, required=True)
    parser.add_argument("--rho0", type=float, choices=ia1.RHO0S, help="one baseline; default runs both")
    for name, default in (("--n-cal", 128), ("--n-hold", 256), ("--n-alt", 64)):
        parser.add_argument(name, type=int, default=default)
    args = parser.parse_args(argv)
    if args.output.exists() or args.namespace < 0 or min(args.n_cal, args.n_hold, args.n_alt) < 1:
        parser.error("need a new output directory, a non-negative namespace and positive counts")
    rho0s = (.4, 0.) if args.rho0 is None else (args.rho0,)
    worlds = [run_world(rho0, args.namespace, args.n_cal, args.n_hold, args.n_alt) for rho0 in rho0s]
    args.output.mkdir(parents=True)
    for table in worlds[0]:
        save_fair_csv(pd.DataFrame([row for world in worlds for row in world[table]]), args.output / f"{table}.csv")
    design = dict(stage="IA_R1B_PILOT", namespace=args.namespace, seed=SEED, fit_id=FIT_ID, rho0s=rho0s,
                  n_cal=args.n_cal, n_hold=args.n_hold, n_alt=args.n_alt, alphas=ALPHAS, profiles=PROFILES,
                  strata=STRATA, j_targets=ia1.J_TARGETS, first_scored_day=SCAN_START, onset=ia1.ONSET,
                  length=ia1.LENGTH, batch=BATCH, cost="STATISTICS_AND_DIAGNOSTICS_CALLS_ONLY")
    (args.output / "DESIGN.json").write_text(json.dumps(design, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
