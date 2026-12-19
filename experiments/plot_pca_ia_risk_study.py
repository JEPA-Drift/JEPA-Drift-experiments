import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter
import pandas as pd


def plot(results, out):
    """Plot EVAL recall against precision and elapsed-time alarm burden from the aggregate CSVs."""
    colors = {"TWO_WINDOW_MEAN": ("#28618a", "Two-window mean"),
              "TWO_WINDOW_ENERGY": ("#a75026", "Two-window energy"),
              "MIXTURE": ("#34705a", "Mixture")}
    styles = {"FIXED_CLOCK": ("--", "Fixed clock"), "CONTINUOUS": ("-", "Continuous")}
    figure, axes = plt.subplots(2, 2, figsize=(9.3, 7.1))
    for (dataset, horizon), row in zip((("HAPT", 5), ("HAI", 60)), axes):
        table = pd.read_csv(results / f"{dataset.lower()}_continuous_risk_events.csv",
                            float_precision="round_trip")
        selected = table.query(
            "role == 'EVAL' and target == 'ORIGINAL_TARGET' and policy == 'REPEATED_CROSSING'"
            " and horizon_s == @horizon")
        for axis, field, label in zip(
                row, ("precision", "unmatched_per_elapsed_hour"), ("Event precision", "Unmatched alarms per elapsed hour")):
            for (stat, clock), data in selected.groupby(["statistic", "clock"]):
                data = data.sort_values("alpha")
                color, _ = colors[stat]
                style, _ = styles[clock]
                axis.plot(data[field], data.recall_all_annotated, linestyle=style, color=color, linewidth=1.5)
                axis.scatter(data[field], data.recall_all_annotated,
                             s=data.alpha.map({0.01: 18, 0.05: 38, 0.10: 70}), color=color, zorder=3)
            axis.set(xlabel=label, ylabel="All-annotated recall", title=f"{dataset} · {horizon} s", ylim=(-0.03, 1.03))
            axis.yaxis.set_major_formatter(PercentFormatter(1))
            if field == "precision":
                axis.xaxis.set_major_formatter(PercentFormatter(1))
                axis.set_xlim(-0.02, 1.02)
            else:
                axis.set_xlim(left=0)
            axis.grid(alpha=0.16)
    handles = [Line2D([], [], color=color, label=label) for color, label in colors.values()]
    handles.extend(Line2D([], [], color="#373737", linestyle=style, label=label)
                   for style, label in styles.values())
    figure.legend(handles=handles, loc="lower center", ncols=5, frameon=False, fontsize=9)
    figure.suptitle("Event recall, precision and alarm burden")
    figure.text(0.5, 0.945, "Repeated crossings · marker size increases from 1% to 5% to 10% nominal CAL risk",
                ha="center", fontsize=9)
    figure.tight_layout(rect=(0, 0.065, 1, 0.93))
    out.mkdir(parents=True, exist_ok=True)
    for suffix in ("png", "pdf"):
        figure.savefig(out / f"event_operating_points.{suffix}", dpi=180)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description="Plot public sensor event operating points.")
    parser.add_argument("results", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    plot(args.results, args.out)


if __name__ == "__main__":
    main()
