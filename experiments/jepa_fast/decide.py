import argparse
import json
from pathlib import Path

import pandas as pd

from .run_grid import write_json

BASELINES = ("PCA_TOP", "PCA_SPREAD20", "RANDOM_FULL", "RANDOM_WHITE20", "PCA_SPREAD_q", "RANDOM_WHITE_q")


def open_table(path):
    return pd.read_csv(path, float_precision="round_trip", low_memory=False)


def complete_recipes(table):
    return {recipe for recipe, group in table.groupby("recipe") if set(group["panel"]) == {0, 1}}


def gaussian(stage, additional=None):
    """Use DEV risk then equal-family RMST to promote recipes on both panels."""
    table = open_table(stage / "detection.csv")
    risks = open_table(stage / "paired.csv").query("contrast == 'HOLD_FPR'")
    if additional is not None:
        extra = open_table(additional / "detection.csv")
        axes = ["cohort_id", "n_cal", "n_hold", "n_alt", "d", "n_train", "family", "intensity", "onset", "horizon"]
        if set(map(tuple, extra[axes].to_numpy())) != set(map(tuple, table[axes].to_numpy())):
            raise ValueError("additional recipe evaluation must use the same DEV design")
        new = set(extra.recipe) - set(table.recipe)
        table = pd.concat([table, extra[extra.recipe.isin(new)]], ignore_index=True)
        extra_risk = open_table(additional / "paired.csv")
        risks = pd.concat([risks, extra_risk[extra_risk.recipe.isin(new) & extra_risk.contrast.eq("HOLD_FPR")]], ignore_index=True)
    if set(table["stage"]) != {"DEV"}:
        raise ValueError("Gaussian promotion requires DEV exclusively")
    aggregate = table.groupby(["recipe", "panel", "family"])[["rmst", "power", "fpr"]].mean()
    aggregate = aggregate.groupby("recipe").mean()
    complete = complete_recipes(table)
    best = aggregate.loc[sorted(set(BASELINES) & complete)].sort_values("rmst", kind="stable").index[0]
    alerts = risks[risks.reference == best].assign(alert=lambda x: x.risk_status.eq("FPR_ALERT")).groupby("recipe").alert.mean()
    candidates = aggregate.loc[sorted(complete - set(BASELINES))].assign(alert_fraction=alerts)
    candidates = candidates.sort_values(["alert_fraction", "rmst", "power"], ascending=[True, True, False], kind="stable")
    ranked = candidates.index.tolist()
    dense = next((name for name in ranked if name.startswith("RMLP_")), None)
    attention = next((name for name in ranked if name.startswith("T_")), None)
    linear = next((name for name in ranked if name in ("L_GATE", "L_ANALYTIC")), None)
    preferred = [name for name in ("L_ADD", dense, attention, linear) if name in ranked]
    return dict(reference=best, reference_rmst=float(aggregate.loc[best, "rmst"]), promotion=preferred,
                financial=[name for name in ("L_ADD", dense, attention) if name in ranked],
                ranks=candidates.reset_index().to_dict("records"))


def financial(stage):
    """Choose comparators and prioritize finalists using only weak DEV and null cohorts."""
    table = open_table(stage / "events_metrics.csv")
    pairs = open_table(stage / "paired.csv")
    if set(table["stage"]) != {"DEV"} or set(table["variant"]) != {"PRIMARY"}:
        raise ValueError("financial promotion requires primary DEV exclusively")
    weak = table[table.H.eq(125) & table.J_ref.isin([.002, .008]) & table.support.isin(["DIFFUSE", "TAIL"])]
    reference, score = {}, []
    for generator, values in weak.groupby("generator_id"):
        complete = complete_recipes(values)
        group = values[values.recipe.isin(complete)].groupby(["recipe", "panel", "J_ref", "support"])[["loss_H0", "recall"]].mean()
        group = group.groupby("recipe").mean()
        best = group.loc[sorted(set(BASELINES) & complete)].sort_values(["loss_H0", "recall"], ascending=[True, False], kind="stable").index[0]
        reference[generator] = best
        alert = pairs[(pairs.generator_id == generator) & (pairs.contrast == "HOLD_FPR") & (pairs.reference == best)]
        alert = alert.assign(alert=alert.risk_status.eq("FPR_ALERT")).groupby("recipe").alert.mean()
        for recipe in sorted(complete - set(BASELINES)):
            subset = table[(table.generator_id == generator) & table.H.eq(125) & table.recipe.eq(recipe)]
            witness = table[(table.generator_id == generator) & table.H.eq(125) & table.recipe.eq(best)]
            strong = subset[subset.J_ref.eq(.125)].loss_H0.mean() - witness[witness.J_ref.eq(.125)].loss_H0.mean()
            nuisance = subset[subset.support.eq("VOL")].nuisance_alert.mean() - witness[witness.support.eq("VOL")].nuisance_alert.mean()
            score.append(dict(generator_id=generator, recipe=recipe, reference=best, alert_fraction=float(alert.get(recipe, 1.)),
                              delta_loss_H0=float(group.loc[recipe, "loss_H0"] - group.loc[best, "loss_H0"]),
                              delta_recall=float(group.loc[recipe, "recall"] - group.loc[best, "recall"]),
                              delta_strong=float(strong), delta_nuisance=float(nuisance)))
    frame = pd.DataFrame(score)
    common = [recipe for recipe, rows in frame.groupby("recipe") if set(rows.generator_id) == set(reference)]
    ranked = frame[frame.recipe.isin(common)].groupby("recipe").mean(numeric_only=True)
    ranked = ranked.sort_values(["alert_fraction", "delta_loss_H0", "delta_recall", "delta_nuisance", "delta_strong"],
                                ascending=[True, True, False, True, True], kind="stable")
    nonlinear = [name for name in ranked.index if name != "L_ADD"]
    return dict(reference=reference, final=["L_ADD", *nonlinear[:2]] if "L_ADD" in common else nonlinear[:2],
                representative=nonlinear[0] if nonlinear else "L_ADD", scores=score)


def main():
    p = argparse.ArgumentParser(description="Freeze comparisons and recipe choices from completed DEV tables")
    p.add_argument("kind", choices=("G", "F"))
    p.add_argument("stage", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--additional-dev", type=Path)
    args = p.parse_args()
    if json.loads((args.stage / "STATUS.json").read_text())["state"] not in ("COMPLETE", "PARTIAL"):
        raise ValueError("wait for a terminal DEV stage receipt")
    result = gaussian(args.stage, args.additional_dev) if args.kind == "G" else financial(args.stage)
    write_json(args.output, result)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
