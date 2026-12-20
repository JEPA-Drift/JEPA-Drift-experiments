import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_financial_risk import SOURCES, financial_scenarios, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_next import FINANCIAL_JOINT, financial_joint_normalizer
from jepadrift.pipelines import save_fair_csv

NAMESPACE = 20261220
EXPANSION_NAMESPACE = 2026122001
CAP = 125
ALPHAS = (0.025, 0.05, 0.10)
STRENGTHS = (0.008, 0.05, 0.125)


def _nuisance(paths):
    changed = paths.copy()
    changed[:, ONSET - 1:] *= np.sqrt(1.5)
    return changed


def _attribution(scores, scales, day):
    has_day = day > 0
    axis = np.arange(len(day))[has_day]
    a, b = (scores[name][axis, day[has_day] - 1] / scales[name] for name in FINANCIAL_JOINT)
    return dict(huber=int((a > b).sum()), moments=int((b > a).sum()), ties=int((a == b).sum()))


def pilot(source, fit, n_norm=256, n_cal=400, n_hold=1000, n_alt=128, *, namespace=NAMESPACE):
    """Run a paired two-endpoint pilot with independent trajectory cohorts."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
    normalizer, scorer = financial_joint_normalizer(basis, variance, draw, n_norm)

    def score(paths):
        return normalizer.score(scorer, paths)

    cal, hold = draw("CAL", n_cal), draw("HOLD", n_hold)
    _checked_adapter(score, cal[:2])
    control = {("CAL", "CLEAN"): score(cal), ("CAL", "NUISANCE_VOL"): score(_nuisance(cal)),
               ("HOLD", "CLEAN"): score(hold), ("HOLD", "NUISANCE_VOL"): score(_nuisance(hold))}
    maxima = {key: {arm: x.max(axis=1) for arm, x in arms.items()} for key, arms in control.items()}
    thresholds = {}
    rows, attribution = [], []
    for (role, scenario), arms in control.items():
        day = arms["JOINT"].argmax(axis=1) + 1
        attribution.append(dict(source=source, role=role, scenario=scenario, at="MAXIMUM",
                                **_attribution(arms, normalizer.scales, day)))
    for alpha in ALPHAS:
        for endpoint in ("LOCATION", "ANY_CHANGE"):
            strata = ("CLEAN", "NUISANCE_VOL") if endpoint == "LOCATION" else ("CLEAN",)
            cuts = {arm: max(strict_cutoff(maxima["CAL", s][arm], alpha)[0] for s in strata)
                    for arm in control["CAL", "CLEAN"]}
            thresholds[alpha, endpoint] = cuts
            for (role, scenario), arms in control.items():
                for arm, values in arms.items():
                    first = _first(values, cuts[arm], strict=True)
                    rows.append(dict(source=source, alpha=alpha, endpoint=endpoint, arm=arm,
                                     threshold=cuts[arm], role=role, scenario=scenario, n_base=len(first),
                                     alarm_rate=(first > 0).mean(),
                                     early_rate=((first > 0) & (first < ONSET)).mean(),
                                     off_target_rate=(first >= ONSET).mean()))

    for scenario, support, strength, signs, paths in financial_scenarios(draw("ALT", n_alt), basis, variance):
        if scenario == "NUISANCE_VOL" or (scenario == "MEAN" and strength not in STRENGTHS):
            continue
        arms = score(paths.reshape(-1, LENGTH, fit.shape[1]))
        for (alpha, endpoint), cuts in thresholds.items():
            if endpoint == "LOCATION" and scenario != "MEAN":
                continue
            first = {arm: _first(values, cuts[arm], strict=True) for arm, values in arms.items()}
            found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in first.items()}
            loss = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in first.items()}
            cell = dict(source=source, alpha=alpha, endpoint=endpoint, role="ALT", scenario=scenario,
                        support=support, j_proxy=strength, n_base=n_alt, n_signs=len(signs))
            for arm, day in first.items():
                paired = (loss[arm] - loss["FULL"]).reshape(len(signs), n_alt).mean(axis=0)
                rows.append(dict(**cell, arm=arm, threshold=cuts[arm], alarm_rate=(day > 0).mean(),
                                 early_rate=((day > 0) & (day < ONSET)).mean(), recall=found[arm].mean(),
                                 capped_loss_days=loss[arm].mean(), loss_diff_vs_full=paired.mean(),
                                 paired_base_sem=paired.std(ddof=1) / np.sqrt(n_alt) if n_alt > 1 else np.nan))
            day = np.where(found["JOINT"], first["JOINT"], -1)
            attribution.append(dict(**cell, at="ON_TARGET_ALARM",
                                    **_attribution(arms, normalizer.scales, day)))
    spec = dict(source=source, namespace=namespace, length=LENGTH, onset=ONSET, loss_cap_days=CAP,
                n_norm=n_norm, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, **normalizer.scales)
    return pd.DataFrame(rows), pd.DataFrame(attribution), spec


def main():
    parser = argparse.ArgumentParser(description="Public D0 financial normalization pilot.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    parser.add_argument("--expanded", action="store_true", help="Run the independent 400/800/2000/256 cohort.")
    args = parser.parse_args()
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    specs = []
    for source in SOURCES:
        if args.expanded:
            results, attribution, spec = pilot(source, fit, 400, 800, 2000, 256, namespace=EXPANSION_NAMESPACE)
        else:
            results, attribution, spec = pilot(source, fit)
        save_fair_csv(results, args.out / f"d0_{source.lower()}.csv")
        save_fair_csv(attribution, args.out / f"d0_attribution_{source.lower()}.csv")
        specs.append(spec)
        print(f"{source}: {len(results)} risk and detection rows", flush=True)
    save_fair_csv(pd.DataFrame(specs), args.out / "d0_contract.csv")


if __name__ == "__main__":
    main()
