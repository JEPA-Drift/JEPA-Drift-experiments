"""Transfer matched JEPA and PCA scores to fresh public-parameter financial backgrounds."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_fast.financial_core import sim_f2
from experiments.pca_ia_hapt_bridge import LAG, Unit, build_representations, lag_windows
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _public_d1_inputs, evaluate, paired_paths, pca_scores
from experiments.pca_ia_real_next import fit_pca
from experiments.pca_ia_risk_transport import HUBER, fit_geometry, predictable_scale
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import garch_panel


NAMESPACE, DIMENSION, STEPS = 2026121975, 2, 200
SOURCES = ("PUBLIC_F1_LIKE_GARCH_T", "PUBLIC_F2_FIT_BOOTSTRAP")
ROLES = ("TRAIN", "DEV", "CAL", "HOLD", "ALT")
ARMS = ("RAW_HEAD", "RAW_TAIL", "LAG_PCA", "ALIGNED", "SHUFFLED", "SCRATCH", "MOMENT")
STRENGTHS = (.05, .125)


def draw_source(source, centered_fit, basis, variance):
    """Draw role-disjoint paths conditional on the public pre-2013 FIT panel."""
    source_id = SOURCES.index(source)
    geometry = np.sqrt(variance)[:, None] * basis.T

    def draw(role, n):
        rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, source_id, ROLES.index(role)]))
        if source_id == 1:
            return sim_f2(centered_fit, n, LENGTH, rng, mean_block=21)
        return np.stack([garch_panel(LENGTH, len(variance), .05, .93, 7, rng, burn=500) @ geometry
                         for _ in range(n)])

    return draw


def _units(paths):
    times = np.arange(LENGTH)
    return [Unit(str(i), i, float(LENGTH), np.empty(0), (), ((times, path),)) for i, path in enumerate(paths)]


def _score(z):
    dimension = z.shape[-1]
    return pca_scores(z, np.eye(dimension), np.ones(dimension), arms=("FULL",))["FULL"]


def scorer(frame, representations, basis, variance):
    """Return causal static and robust adaptive scans with a common clock across arms."""
    center, scale, _ = frame
    names = {name: representations[name, DIMENSION] for name in ARMS}
    burn = LAG - 1

    def scoring(paths):
        history = [lag_windows((x - center) / scale) for x in paths]
        mapped = {name: np.stack([transform(w) for w in history]) for name, transform in names.items()}
        mapped["FULL"] = (paths[:, burn:] @ basis) / np.sqrt(variance)
        output = {}
        for arm, z in mapped.items():
            adaptive, _ = predictable_scale(z)
            output[arm] = np.pad(_score(z), ((0, 0), (burn, 0)), constant_values=-np.inf)
            output[f"HUBER_{arm}"] = np.pad(_score(np.clip(adaptive, -HUBER, HUBER)),
                                           ((0, 0), (burn, 0)), constant_values=-np.inf)
        return output

    return scoring


def _scenarios(base, basis, variance):
    for kind, support, strength, signs, paths in paired_paths(base, basis, variance):
        if kind != "MEAN" or strength in STRENGTHS:
            yield kind, support, strength, signs, paths


def run(panel_dir, output, steps, seed, n_null=256, n_alt=64):
    """Train each public-source representation on normal paths and calibrate with IA evaluate."""
    _, _, fit = _public_d1_inputs(panel_dir)
    center, basis, variance = fit_geometry(fit)
    training, metrics, comparisons = [], [], []
    for source in SOURCES:
        draw = draw_source(source, fit - center, basis, variance)
        train, dev = draw("TRAIN", 64), draw("DEV", 32)
        frame = fit_pca(train.reshape(-1, train.shape[-1]))
        reps, log = build_representations(_units(train), _units(dev), frame, steps, seed, dimensions=(DIMENSION,),
                                          dataset=source)
        training.extend(log)
        result = evaluate(source, draw, scorer(frame, reps, basis, variance), basis, variance, n_null, n_null,
                          n_alt, strict=True, scenarios=_scenarios)
        result = result.assign(namespace=NAMESPACE, epoch=LENGTH, onset=ONSET, first_score_day=LAG,
                               eval_dimension=np.where(result.arm.isin(("FULL", "HUBER_FULL")), len(variance),
                                                       DIMENSION))
        result.loc[result.scenario.ne("MEAN"), ["capped_mean_loss_days", "paired_loss_diff_vs_full"]] = np.nan
        location = result[result.scenario.eq("MEAN")]
        keys = ["source", "scenario", "support", "J_gaussian_proxy", "horizon_days"]
        cells = location.set_index(keys + ["arm"])
        for norm in ("", "HUBER_"):
            focal = cells.xs(norm + "ALIGNED", level="arm")
            for name in ("RAW_HEAD", "RAW_TAIL", "LAG_PCA", "SHUFFLED"):
                comparator = norm + name
                ref = cells.xs(comparator, level="arm").reindex(focal.index)
                comparisons.append(focal[["hold_risk", "n_base"]].assign(
                    arm=norm + "ALIGNED", comparator=comparator, hold_risk_ref=ref.hold_risk,
                    loss_difference_days=focal.capped_mean_loss_days - ref.capped_mean_loss_days).reset_index())
        metrics.append(result)
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.concat(metrics, ignore_index=True), output / "l5_finance_metrics.csv")
    save_fair_csv(pd.concat(comparisons, ignore_index=True), output / "l5_finance_comparisons.csv")
    save_fair_csv(pd.DataFrame(training), output / "l5_finance_training.csv")


def main(argv=None):
    """Run a fresh synthetic public FIT comparison at equal monitored dimension."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/derived/d1_etf4"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    if args.steps < 1 or args.seed < 0:
        parser.error("--steps must be positive and --seed nonnegative")
    run(args.panel, args.output, args.steps, args.seed)


if __name__ == "__main__":
    main()
