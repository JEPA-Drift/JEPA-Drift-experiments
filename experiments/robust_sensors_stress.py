"""IA-R2S synthetic stress: cutoffs frozen on the original CAL strata, read at nuisance days and sizes outside them."""
import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import audit_shape_transport as ia1
from experiments import robust_sensors_r1 as r1
from experiments import robust_sensors_run as run
from experiments.audit_shape_runner import SCAN_START, endpoint, first_hit, mean_interval, world_key
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

RHO0, J, FIT_ID = .4, "WEAK", 1
ALPHAS, PROFILES = (.025, .05, .075), ("CLEAN_ONLY", "COMPOSITE")
SETTINGS = tuple(product(ALPHAS, PROFILES))
SPEC = ("nuisance", "amplitude", "start_day")
ORIGINAL = {"CLEAN": ("NONE", np.nan, np.nan), "SCALE_AXIS_X2": ("SCALE", ia1.SCALE_FACTOR, ia1.ONSET),
            **{case: ("OFFSET", size, 1) for case, size in ia1.OFFSETS.items()}}
ADDED = {"SCALE_X1_5_DAY1": ("SCALE", 1.5, 1), "SCALE_X1_5_DAY126": ("SCALE", 1.5, ia1.ONSET),
         "SCALE_X2_DAY1": ("SCALE", ia1.SCALE_FACTOR, 1),
         **{f"{case}_DAY126": ("OFFSET", size, ia1.ONSET) for case, size in ia1.OFFSETS.items()}}
SUPPORTS = {"ORIGINAL": ORIGINAL, "ADDED": ADDED}
DIRECTIONS = {"BOTH": ia1.SIDES, "PLUS": (1,), "MINUS": (-1,)}


def deliver(latent, kind, amplitude, day, fit_sd):
    """Copy of latent (base, day, 2) with axis 2 scaled, or shifted by amplitude * fit_sd, from one-based day on."""
    if kind not in ("SCALE", "OFFSET") or not 1 <= day <= latent.shape[1]:
        raise ValueError("need a SCALE or OFFSET nuisance and a one-based start day inside the path")
    delivered = np.array(latent, dtype=float)
    if kind == "SCALE":
        delivered[:, day - 1:, 1] *= amplitude
    else:
        delivered[:, day - 1:, 1] += amplitude * fit_sd
    return delivered


def world(namespace):
    """(key, frozen RobustFit) of the one rho0 world; FIT_ID keeps its draws apart from the pilot's."""
    key = world_key(run.SEED, namespace, RHO0, FIT_ID)
    return key, r1.fit(ia1.simulate(ia1.innovations("FIT", (0,), ia1.FIT_LENGTH, namespace=key), RHO0))


def targets():
    """{side: rho1} of the weak correlation change."""
    return {side: ia1.target_rho(RHO0, ia1.J_TARGETS[J], side) for side in ia1.SIDES}


def added_cohort(key, role, n, fitted, reduce, rho1s):
    """{(target, case, arm): reduced scores, bases last} of the ADDED cases, on the bases run.cohort draws for role."""
    out = {}
    for start in range(0, n, run.BATCH):
        normals = ia1.innovations(role, range(start, min(start + run.BATCH, n)), namespace=key)
        for target, rho1 in rho1s.items():
            paths = ia1.simulate(normals, RHO0, rho1)
            for case, spec in ADDED.items():
                delivered = deliver(paths.latent, *spec, fitted.reference.scale[1])
                scores = {**r1.statistics(delivered, fitted), **r1.diagnostics(delivered, paths, fitted)}
                for arm, w in scores.items():
                    out.setdefault((target, case, arm), []).append(reduce(arm, case, run.checked(arm, w)))
    return {cell: np.concatenate(parts, axis=-1) for cell, parts in out.items()}


def evaluate(key, role, n, fitted, reduce, rho1s):
    """Reduced scores on both supports: run.cohort for the original strata, added_cohort for the rest."""
    return {**run.cohort(key, role, n, RHO0, fitted, reduce, [], rho1s),
            **added_cohort(key, role, n, fitted, reduce, rho1s)}


def heading(arm, alpha, profile, support, frozen):
    """Identity columns of one frozen detector read on one support."""
    return dict(**run.labels(RHO0, arm, profile), alpha=alpha, profile=profile,
                threshold=frozen[arm, alpha, profile], support=support)


def risk_rows(n, frozen, hold):
    """(HOLD null rows per case, worst case per support); Wilson intervals are pointwise, also on the worst case."""
    rows, worst = [], []
    for arm, (m, setting), (support, cases) in product(run.ACCESS, enumerate(SETTINGS), SUPPORTS.items()):
        head, group = heading(arm, *setting, support, frozen), []
        for case, spec in cases.items():
            first = hold[None, case, arm][m]
            category, events = endpoint(first)[0], int((first > 0).sum())
            lower, upper = wilson(events, n)
            group.append(dict(**head, case=case, **dict(zip(SPEC, spec)), n=n, events=events, risk=events / n,
                              wilson_lower=lower, wilson_upper=upper,
                              pre_onset=int((category == "PRE_ONSET").sum()),
                              useful_window=int((category == "USEFUL").sum()),
                              late=int((category == "LATE").sum())))
        rows += group
        top = max(group, key=lambda row: row["events"])
        worst.append(dict(**head, n_cases=len(group),
                          **{name: top[name] for name in ("n", "events", "risk", "wilson_lower", "wilson_upper")},
                          worst_cases=";".join(row["case"] for row in group if row["events"] == top["events"])))
    return rows, worst


def power_rows(n, frozen, alt):
    """ALT rows per case and direction; BOTH averages the two signs within each base before any interval."""
    rows = []
    for arm, (m, setting), (support, cases) in product(run.ACCESS, enumerate(SETTINGS), SUPPORTS.items()):
        head = heading(arm, *setting, support, frozen)
        for (case, spec), (direction, sides) in product(cases.items(), DIRECTIONS.items()):
            category, loss = endpoint(np.stack([alt[side, case, arm][m] for side in sides]))
            useful = category == "USEFUL"
            recall, capped = mean_interval(useful.mean(axis=0)), mean_interval(loss.mean(axis=0))
            if len(sides) == 1:
                recall["lower"], recall["upper"] = wilson(int(useful.sum()), n)
            rows.append(dict(**head, case=case, **dict(zip(SPEC, spec)), j=J, direction=direction, n_base=n,
                             n_paths=useful.size, useful=int(useful.sum()),
                             pre_onset=int((category == "PRE_ONSET").sum()), late=int((category == "LATE").sum()),
                             none=int((category == "NONE").sum()),
                             **{f"recall_{name}": v for name, v in recall.items()},
                             recall_interval="WILSON_95" if len(sides) == 1 else "NORMAL_95_BASE_MEANS",
                             **{f"loss_{name}": v for name, v in capped.items()},
                             mean_useful_delay=float(loss[useful].mean()) if useful.any() else np.nan))
    return rows


def run_stress(namespace, n_cal, n_hold, n_alt):
    """CUTOFFS, RISK, RISK_WORST and POWER rows; every cutoff is frozen on CAL before an ADDED case is delivered."""
    key, fitted = world(namespace)
    cal = run.cohort(key, "CAL", n_cal, RHO0, fitted,
                     lambda arm, stratum, w: np.nanmax(w[:, SCAN_START - 1:], axis=1), [], {None: None})
    cuts = {arm: run.fit_cutoffs({s: cal[None, s, arm] for s in run.STRATA}) for arm in run.ACCESS}
    frozen = {(arm, alpha, profile): run.threshold(cuts[arm][alpha][1], profile, "CLEAN")
              for arm in run.ACCESS for alpha, profile in SETTINGS}

    def hits(arm, case, w):
        return np.stack([first_hit(w, frozen[(arm, *setting)]) for setting in SETTINGS])

    risk, worst = risk_rows(n_hold, frozen, evaluate(key, "HOLD", n_hold, fitted, hits, {None: None}))
    power = power_rows(n_alt, frozen, evaluate(key, "ALT", n_alt, fitted, hits, targets()))
    cutoffs = [row for row in run.cutoff_rows(RHO0, n_cal, cuts) if row["alpha"] in ALPHAS]
    return dict(CUTOFFS=cutoffs, RISK=risk, RISK_WORST=worst, POWER=power)


def main(argv=None):
    """Command-line entry point: run the stress world and write its aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="IA-R2S nuisance timing and size sensitivity.")
    parser.add_argument("--namespace", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    for name, default in (("--n-cal", 128), ("--n-hold", 256), ("--n-alt", 64)):
        parser.add_argument(name, type=int, default=default)
    args = parser.parse_args(argv)
    if args.out.exists() or args.namespace < 0 or min(args.n_cal, args.n_hold, args.n_alt) < 1:
        parser.error("need a new output directory, a non-negative namespace and positive counts")
    tables = run_stress(args.namespace, args.n_cal, args.n_hold, args.n_alt)
    args.out.mkdir(parents=True)
    for table, rows in tables.items():
        save_fair_csv(pd.DataFrame(rows), args.out / f"{table}.csv")
    design = dict(stage="IA_R2S_STRESS", namespace=args.namespace, seed=run.SEED, fit_id=FIT_ID, rho0=RHO0, j=J,
                  rho1=dict(zip(("PLUS", "MINUS"), targets().values())), n_cal=args.n_cal, n_hold=args.n_hold,
                  n_alt=args.n_alt, alphas=ALPHAS, profiles=PROFILES, cal_strata=run.STRATA, added_cases=ADDED,
                  offset_unit="FIT_SD_OF_AXIS_2", first_scored_day=SCAN_START, onset=ia1.ONSET, length=ia1.LENGTH)
    (args.out / "DESIGN.json").write_text(json.dumps(design, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
