import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_matched_transfer import (
    LENGTH, ONSET, ROLES, _public_d1, _public_d1_inputs, evaluate, paired_paths, pca_scores,
)
from experiments.pca_ia_risk_transport import fit_geometry, transport_scorer
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import garch_panel

SOURCES = ("PUBLIC_F1_LIKE_GARCH_T", "PUBLIC_F2_FIT_BOOTSTRAP")
DRAW_ROLES = (*ROLES, "NORM")


def _stationary_fit(fit, rng):
    restart = rng.random(LENGTH) < 1 / 21
    change = np.where(restart, np.arange(LENGTH), 0)
    last = np.maximum.accumulate(change)
    starts = rng.integers(len(fit), size=LENGTH)
    indices = (starts[last] + np.arange(LENGTH) - last) % len(fit)
    return fit[indices]


def portable_draw(source, centered_fit, basis, variance, *, namespace=20261219):
    """Draw independent public-parameter GARCH-t or public FIT whole-vector bootstrap paths."""
    source_id = SOURCES.index(source)
    geometry = np.sqrt(variance)[:, None] * basis.T

    def draw(role, n):
        role_id = DRAW_ROLES.index(role)
        paths = []
        for rep in range(n):
            seed = np.random.SeedSequence(namespace, spawn_key=(source_id, role_id, rep))
            rng = np.random.default_rng(seed)
            if source_id == 0:
                path = garch_panel(LENGTH, len(variance), 0.05, 0.93, 7, rng, burn=500) @ geometry
            else:
                path = _stationary_fit(centered_fit, rng)
            paths.append(path)
        return np.stack(paths)

    return draw


def financial_scenarios(base, basis, variance):
    """Pair four signed location strengths and the declared scale and tail correlation changes."""
    for kind, support, strength, signs, paths in paired_paths(base, basis, variance):
        if kind != "MEAN" or strength in (0.002, 0.008, 0.05, 0.125):
            yield kind, support, strength, signs, paths
    altered = base.copy()
    post = altered[:, ONSET - 1:]
    last = ((post @ basis[:, -2]) / np.sqrt(variance[-2])) * np.sqrt(variance[-1])
    update = 0.6 * last - 0.2 * (post @ basis[:, -1])
    post += update[..., None] * basis[:, -1]
    yield "TARGET_CORRELATION", "TAIL", np.nan, (0,), altered[None]


def financial_scorer(basis, variance):
    """Match PCA location arms and add a FIT-anchored tail-moment arm and a maximum bank."""
    transport = transport_scorer(basis, variance, adaptive_arms=("FULL",))
    eye = np.eye(3)
    unit = np.ones(3)

    def score(paths):
        batches = []
        for start in range(0, len(paths), 64):
            raw = paths[start:start + 64]
            out = transport(raw)
            tail = np.clip((raw @ basis[:, -2:]) / np.sqrt(variance[-2:]), -8, 8)
            moments = np.concatenate(((tail ** 2 - 1) / np.sqrt(2),
                                      (tail[..., 0] * tail[..., 1])[..., None]), axis=-1)
            out["STATIC_TAIL_MOMENTS"] = pca_scores(moments, eye, unit, arms=("FULL",))["FULL"]
            out["HYBRID"] = np.maximum(out["EWMA_FULL"], out["STATIC_TAIL_MOMENTS"])
            batches.append(out)
        return {key: np.concatenate([batch[key] for batch in batches]) for key in batches[0]}

    return score


def main():
    parser = argparse.ArgumentParser(description="Public 375-session null risk and paired alternatives.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    parser.add_argument("--n-cal", type=int, default=400)
    parser.add_argument("--n-hold", type=int, default=1000)
    parser.add_argument("--n-alt", type=int, default=128)
    args = parser.parse_args()
    if min(args.n_cal, args.n_hold, args.n_alt) < 1:
        parser.error("path counts must be positive")
    args.out.mkdir(parents=True, exist_ok=True)
    values, bounds, fit = _public_d1_inputs(args.d1)
    center, basis, variance = fit_geometry(fit)
    score = financial_scorer(basis, variance)
    roles = []
    for source in SOURCES:
        draw = portable_draw(source, fit - center, basis, variance)
        result = evaluate(source, draw, score, basis, variance, args.n_cal, args.n_hold, args.n_alt,
                          strict=True, scenarios=financial_scenarios)
        save_fair_csv(result, args.out / f"financial_{source.lower()}.csv")
        print(f"{source}: {len(result)} rows", flush=True)
        roles.append(dict(source=source, sessions=LENGTH, onset=ONSET, dimension=len(variance),
                          n_cal=args.n_cal, n_hold=args.n_hold, n_alt=args.n_alt,
                          background="parametric" if source == SOURCES[0] else "public FIT resampled"))
    draw, basis, variance = _public_d1(args.d1)
    score = financial_scorer(basis, variance)
    native = "PUBLIC_D1_CONTIGUOUS"
    overlap = evaluate(native, draw, score, basis, variance, 48, 48, 0, strict=True)
    starts = np.arange(bounds[2] + 65, bounds[3] - LENGTH + 1)
    eligible = starts[np.isfinite(values[starts[:, None] + np.arange(LENGTH)]).all(axis=(1, 2))]
    earliest = int(eligible[0])

    def disjoint_draw(role, n):
        if role == "HOLD":
            return (values[earliest:earliest + LENGTH] - center)[None]
        return draw(role, n)

    disjoint = evaluate("PUBLIC_D1_DISJOINT_HOLD", disjoint_draw, score, basis, variance, 48, 1, 0, strict=True)
    save_fair_csv(pd.concat((overlap, disjoint), ignore_index=True), args.out / "financial_d1_native_risk.csv")
    for source, n_hold, background in ((native, 48, "overlapping contiguous D1"),
                                        ("PUBLIC_D1_DISJOINT_HOLD", 1, "earliest eligible disjoint HOLD")):
        roles.append(dict(source=source, sessions=LENGTH, onset=ONSET, dimension=len(variance),
                          n_cal=48, n_hold=n_hold, n_alt=0, background=background))
    save_fair_csv(pd.DataFrame(roles), args.out / "financial_source_roles.csv")


if __name__ == "__main__":
    main()
