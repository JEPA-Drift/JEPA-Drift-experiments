import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description="Plot public PCA event recall against held-out quiet-block risk.")
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    events = pd.read_csv(args.results / "metrics.csv", float_precision="round_trip")
    risk = pd.read_csv(args.results / "risk.csv", float_precision="round_trip")
    keys = ["dataset", "score", "arm", "dimension"]
    combined = events.merge(risk, on=keys, validate="many_to_one")
    fig, panels = plt.subplots(1, 3, figsize=(11.4, 3.7), sharey=True, layout="constrained")
    for ax, (dataset, h, d) in zip(panels, (("HAPT", 5, 2), ("PAMAP2", 5, 4), ("HAI", 60, 4))):
        x = combined[(combined.dataset == dataset) & (combined.horizon_s == h)]
        for score, arm, dimension, label, mark in (
            ("MIXTURE", "INFO", 0, "INFO", "o"),
            ("MIXTURE", "PREFIX", 0, "PREFIX", "^"),
            ("MIXTURE", "FULL", None, "FULL mixture", "s"),
            ("MIXTURE", "INFO_TOPD", d, "INFO fixed d", "D"),
            ("MIXTURE", "BANK", d, "Bank fixed d", "v"),
            ("TWO_WINDOW_MEAN", "FULL", None, "FULL mean", "P"),
            ("TWO_WINDOW_ENERGY", "FULL", None, "FULL energy", "X"),
        ):
            matched = x[(x.score == score) & (x.arm == arm)]
            if dimension is not None:
                matched = matched[matched.dimension == dimension]
            ax.scatter(matched.hold_risk * 100, matched.recall * 100, label=label,
                       marker=mark, s=48, alpha=0.8, edgecolors="white", linewidths=0.4)
        ax.set_title(f"{dataset} · {h} s · fixed d={d}")
        ax.set_xlabel("Quiet HOLD blocks with alarm (%)")
        ax.grid(alpha=0.2)
    panels[0].set_ylabel("Eligible onsets matched (%)")
    handles, labels = panels[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=4, frameon=False)
    for extension in ("png", "pdf"):
        fig.savefig(args.results / f"risk_recall.{extension}", dpi=170)


if __name__ == "__main__":
    main()
