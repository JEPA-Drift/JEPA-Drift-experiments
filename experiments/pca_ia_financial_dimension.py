import argparse
import os
from pathlib import Path
import runpy

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import SHAPE, AngularScorer, null_reading, stratified_cutoff
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, _first, paired_paths, pca_scores
from experiments.pca_ia_risk_transport import HUBER, fit_geometry, predictable_scale
from experiments.pca_ia_robust_financial import CAP
from jepadrift.pipelines import save_fair_csv

NAMESPACE, ALPHA, WIDTH = 2026122004, .05, 4
DESIGNS = ((20, "F1_FGJR_T"), (20, "F2_SBOOT"), (97, "F2_SBOOT"))
ROLES, COHORTS = ("CAL", "HOLD", "ALT"), (96, 192, 48)
NULLS = ("CLEAN", "NUISANCE_VOL", "NUISANCE_CORRELATION")


def masks(p):
    """Fixed PCA controls with PC1 present in FULL and SPREAD4."""
    if p < 2 * WIDTH + 1:
        raise ValueError("the dimension must support distinct PC2–5 and tail masks")
    return {"FULL": np.arange(p), "HEAD4_PC2_5": np.arange(1, 1 + WIDTH),
            "SPREAD4": np.linspace(0, p - 1, WIDTH, dtype=int), "TAIL4": np.arange(p - WIDTH, p)}


def location_shape_scores(basis, variance, centered):
    """Fit the angular arm and score the same causal clipped paths under fixed axis masks."""
    angular = AngularScorer.fit(basis, variance, centered)
    axes = masks(len(variance))

    def score(paths):
        z = (paths @ basis) / np.sqrt(variance)
        scaled, _ = predictable_scale(z)
        clipped = np.clip(scaled, -HUBER, HUBER)
        scores = {}
        for arm, idx in axes.items():
            d = len(idx)
            scores[arm] = pca_scores(clipped[..., idx], np.eye(d), np.ones(d), arms=("FULL",))["FULL"]
        scores[SHAPE] = angular(paths)[SHAPE]
        return scores

    return score


def pilot(legacy, fit, p, source, counts=COHORTS):
    """Compare fixed masks on common historical-generator draws with separate endpoint CAL."""
    center, basis, variance = fit_geometry(fit)
    centered = fit - center
    fitted = legacy["fit_model"](fit) if source == "F1_FGJR_T" else {"R": centered}
    if source == "F1_FGJR_T" and (not fitted["resid"]["converged"]
                                 or not all(f["converged"] for f in fitted["factors"])):
        raise ValueError("the frozen historical GJR-t fitting procedure did not converge")
    score = location_shape_scores(basis, variance, centered)
    cell = DESIGNS.index((p, source))

    def draw(role, n):
        replicas = []
        for rep in range(n):
            seed = np.random.SeedSequence(NAMESPACE, spawn_key=(cell, ROLES.index(role), rep))
            replicas.append(legacy["simulate"](source, fitted, 1, LENGTH, np.random.default_rng(seed))[0])
        return np.stack(replicas)

    cal, hold, alt = (draw(role, n) for role, n in zip(ROLES, counts))
    _checked_adapter(score, cal[:2])
    by_cal = {name: score(null_reading(cal, basis, variance, name)) for name in NULLS}
    by_hold = {name: score(null_reading(hold, basis, variance, name)) for name in NULLS}
    results, thresholds = [], []
    cuts = {}
    for arm in by_cal["CLEAN"]:
        endpoint = "SHAPE" if arm == SHAPE else "LOCATION"
        strata = NULLS[:2] if endpoint == "SHAPE" else NULLS
        maxima = {name: by_cal[name][arm].max(axis=1) for name in NULLS}
        spec = stratified_cutoff(maxima, strata, ALPHA)
        cut = spec["threshold"]
        cuts[arm] = cut
        common = dict(source=source, dimension=p, arm=arm, endpoint=endpoint, alpha=ALPHA)
        thresholds.append(dict(**common, n_cal=len(cal), **spec))
        for role, scored in (("CAL", by_cal), ("HOLD", by_hold)):
            for name in NULLS:
                day = _first(scored[name][arm], cut, strict=True)
                results.append(dict(**common, threshold=cut, role=role, scenario=name,
                                    n_base=len(day), in_calibration=name in strata,
                                    alarm_rate=(day > 0).mean(), prealarm_rate=((day > 0) & (day < ONSET)).mean()))

    def outcomes(scenario, support, j, paths):
        scores = score(paths.reshape(-1, LENGTH, p))
        for arm, values in scores.items():
            day = _first(values, cuts[arm], strict=True)
            found = (day >= ONSET) & (day < ONSET + CAP)
            endpoint = "SHAPE" if arm == SHAPE else "LOCATION"
            results.append(dict(source=source, dimension=p, arm=arm, endpoint=endpoint, alpha=ALPHA,
                                threshold=cuts[arm], role="ALT", scenario=scenario, support=support, j_proxy=j,
                                n_base=len(alt), n_signs=len(paths), alarm_rate=(day > 0).mean(),
                                prealarm_rate=((day > 0) & (day < ONSET)).mean(), recall=found.mean(),
                                capped_loss_days=np.where(found, day - ONSET + 1, CAP).mean()))

    for kind, support, j, _, paths in paired_paths(alt, basis, variance):
        if kind == "MEAN" and j == .05:
            outcomes("MEAN", support, j, paths)
        if kind == "TARGET_VOL":
            outcomes("TAIL_VARIANCE", support, np.nan, paths)
    outcomes("TAIL_CORRELATION", "TAIL", np.nan, null_reading(alt, basis, variance, "NUISANCE_CORRELATION")[None])
    return pd.DataFrame(results), pd.DataFrame(thresholds)


def main():
    parser = argparse.ArgumentParser(description="Bounded pre-2020 historical simulator dimension comparison.")
    parser.add_argument("legacy", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if Path(os.environ["WORKTREE"]).resolve() != Path.cwd():
        raise ValueError("WORKTREE must identify the current campaign checkout")
    legacy = runpy.run_path(str(args.legacy))
    args.out.mkdir(parents=True, exist_ok=True)
    fits = {}
    for p, source in DESIGNS:
        if p not in fits:
            fits[p] = legacy["load_pre2020"](p)[0]
        rows, thresholds = pilot(legacy, fits[p], p, source)
        save_fair_csv(rows, args.out / f"f3_dimension_{p}_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f3_thresholds_{p}_{source.lower()}.csv")
        print(f"{p} {source}: {len(rows)} aggregate rows", flush=True)
    save_fair_csv(pd.DataFrame([dict(dimension=p, source=source, namespace=NAMESPACE,
                                    n_cal=COHORTS[0], n_hold=COHORTS[1], n_alt=COHORTS[2],
                                    length=LENGTH, onset=ONSET, loss_cap_days=CAP) for p, source in DESIGNS]),
                  args.out / "f3_contract.csv")


if __name__ == "__main__":
    main()
