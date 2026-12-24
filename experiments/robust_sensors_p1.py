"""IA-P1 synthetic pilot: separated location and dependence sensors carried to PCA and ZCA coordinates.

Gaussian worlds of width 8, 20 and 32 and a common-volatility GARCH t7 stress of width 20, on the F15-R clock. Identity
draws receive the target in pre-transform coordinates, then a fixed mixing of same-parity coordinates and fixed
positive scales, then the nuisance: the last observed margin is doubled from day 126, without feedback.

Reading limits:
- Targets live in pre-transform coordinates, which ZCA of the FIT correlation recovers up to FIT error. The sparse pair
  is aligned with ZCA by construction; a ZCA gain here says nothing about drifts aligned with principal axes.
- Every arm divides margins by FIT or past-only scales, so the fixed scales only set units and cannot separate arms.
- DEP_PRODUCT32 is a new transfer readout (largest standardized 32-day mean product over all pairs), not R1's scan.
- J is an exact Gaussian KL per day; on GARCH_T7 it only labels a change applied after generation.
- One FIT path per world, one J and one nuisance margin, away from the sparse targets; cutoffs cover two CAL strata.
- Recall is read at a common nominal alpha; compare attained HOLD risks in RISK.csv before ranking arms.

Usage: python -m experiments.robust_sensors_p1 --output DIR --namespace INT [--width {8,20,32}] [--n-cal 256]
       [--n-hold 256] [--n-alt 64] [--bounded-location]
"""
import argparse
import json
import math
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import audit_shape_transport as ia1
from experiments.audit_shape_runner import SCAN_START, endpoint, first_hit, mean_interval, row_maxima
from experiments.pca_drift_benchmark import fit_basis
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_online import cost_vectors, masked_scan, online_masks
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import NU, garch_panel, gaussian_latent
from jepadrift.stats.intervals import wilson

BACKGROUNDS, ROLES = ("GAUSSIAN", "GARCH_T7"), ("FIT", "CAL", "HOLD", "ALT")
WORLDS = (("GAUSSIAN", 8), ("GAUSSIAN", 20), ("GAUSSIAN", 32), ("GARCH_T7", 20))
WIDTHS = (8, 20, 32)
STRATA, ALPHAS = ("CLEAN", "SCALE_X2"), (.025, .05, .075)
LENGTH, ONSET, INIT_DAYS = ia1.LENGTH, ia1.ONSET, ia1.INIT_DAYS
J = ia1.J_TARGETS["WEAK"]
FAMILIES, SHAPES = ("LOCATION", "DEPENDENCE"), ("SPARSE", "DIFFUSE")
TARGETS = tuple(product(FAMILIES, SHAPES, ia1.SIDES))
LOC_FIXED, LOC_EWMA = "LOC_INFO_PCA_FIXED", "LOC_INFO_PCA_EWMA"
LOC_CLIP, CLIP = "LOC_INFO_PCA_EWMA_CLIP2", 2.
DEP_PCA, DEP_ZCA = "DEP_PRODUCT32_PCA", "DEP_PRODUCT32_ZCA"
ARMS = {LOC_FIXED: "LOCATION", LOC_EWMA: "LOCATION", DEP_PCA: "DEPENDENCE", DEP_ZCA: "DEPENDENCE"}
BOUNDED_ARMS = dict.fromkeys((LOC_FIXED, LOC_EWMA, LOC_CLIP), "LOCATION")
FAMILY = {**ARMS, **BOUNDED_ARMS}
CONTRASTS = ((LOC_EWMA, LOC_FIXED), (DEP_ZCA, DEP_PCA), (LOC_CLIP, LOC_EWMA))
MEMBER_PHI, SCALE_RANGE = (.4, .2), (.5, 2.)
FIT_DAYS, BATCH = 4096, 32
MASK_WINDOW, BANK_WINDOW = 128, 32
COST_GAMMA, PRIOR_DAYS, PRIOR_ALPHA = 504, 250, .05


@dataclass(frozen=True)
class Fit:
    """Frozen transforms of one clean FIT path; every entry is fixed before CAL."""

    center: np.ndarray
    scale: np.ndarray
    floor: np.ndarray
    location: dict
    dependence: dict


def draw(namespace, background, width, role, base, days):
    """Unit-variance uncorrelated (days, width) draw keyed by namespace, background, width, role and base."""
    key = (BACKGROUNDS.index(background), width, ROLES.index(role), base)
    rng = np.random.default_rng(np.random.SeedSequence(namespace, spawn_key=key))
    if background == "GARCH_T7":
        return garch_panel(days, width, ia1.GARCH_ALPHA, ia1.GARCH_BETA, NU, rng)
    return gaussian_latent(days, width, rng)


def units(width):
    """Map from pre-transform rows to observed margins: AR(1) correlation roots within each parity, then scales.

    No observed margin loads on both members of a changed pair (0, 1), (2, 3), ..., so a correlation change leaves
    every observed variance unchanged; there is no common factor.
    """
    mix = np.zeros((width, width))
    for member, phi in enumerate(MEMBER_PHI):
        index = np.arange(member, width, 2)
        value, vector = np.linalg.eigh(phi ** (np.abs(np.subtract.outer(index, index)) / 2))
        mix[np.ix_(index, index)] = (vector * np.sqrt(value)) @ vector.T
    return mix * np.geomspace(*SCALE_RANGE, width)


def correlation_root(width, blocks, side):
    """Symmetric root of the unit-diagonal correlation with `blocks` changed pairs and total Gaussian KL equal to J."""
    rho = side * math.sqrt(-math.expm1(-2 * J / blocks))
    plus, minus = math.sqrt(1 + rho), math.sqrt(1 - rho)
    root = np.eye(width)
    for a in range(0, 2 * blocks, 2):
        root[a:a + 2, a:a + 2] = np.array([[plus + minus, plus - minus], [plus - minus, plus + minus]]) / 2
    return root


def transform(latent, family, shape, side):
    """Copy of (base, day, width) draws with one signed target of size J applied from day ONSET."""
    out, width = latent.copy(), latent.shape[-1]
    if family == "LOCATION":
        loaded = 1 if shape == "SPARSE" else width
        out[:, ONSET - 1:, :loaded] += side * math.sqrt(2 * J / loaded)
    else:
        root = correlation_root(width, 1 if shape == "SPARSE" else width // 2, side)
        out[:, ONSET - 1:] = out[:, ONSET - 1:] @ root
    return out


def deliver(latent, stratum, target=None):
    """Observed rows: optional target, fixed units, then the last margin doubled from day ONSET under SCALE_X2."""
    rows = (latent if target is None else transform(latent, *target)) @ units(latent.shape[-1])
    if stratum == "SCALE_X2":
        rows[:, ONSET - 1:, -1] *= ia1.SCALE_FACTOR
    return rows


def ewma_states(rows):
    """Per-axis EWMA variance of the previous days only, started at 1; any-width form of ia1.ewma_states."""
    state, out = np.ones((rows.shape[0], rows.shape[2])), np.empty_like(rows)
    for t in range(rows.shape[1]):
        out[:, t] = state
        state = ia1.EWMA_DECAY * state + (1 - ia1.EWMA_DECAY) * rows[:, t] ** 2
    return out


def state_floor(rows):
    """Per-axis low quantile of the EWMA states of one FIT path after the support days."""
    return np.quantile(ewma_states(rows)[0, INIT_DAYS:], ia1.EWMA_FLOOR_QUANTILE, axis=0)


def previsible(rows, floor):
    """Rows over the square root of their floored past-only EWMA variance; the mean is never re-estimated."""
    return rows / np.sqrt(np.maximum(ewma_states(rows), floor))


def pair_products(rows):
    """Products of all axis pairs i < j, so no pair is privileged."""
    i, j = np.triu_indices(rows.shape[-1], 1)
    return rows[..., i] * rows[..., j]


def whitener(rows):
    """(mean, PCA whitening matrix, eigenvectors) of one FIT path after the support days."""
    kept = rows[0, INIT_DAYS:]
    basis = fit_basis(kept)
    return kept.mean(axis=0), basis["eigvec"] / np.sqrt(basis["eigval"]), basis["eigvec"]


def fit(rows, bounded=False):
    """Frozen Fit from one clean (1, day, width) FIT path, each whitener fitted on rows processed as at scoring time."""
    kept = rows[0, INIT_DAYS:]
    center, scale = kept.mean(axis=0), kept.std(axis=0)
    unit = (rows - center) / scale
    floor = state_floor(unit)
    mean, pca, vectors = whitener(unit)
    stream = previsible(unit, floor)
    ewma = whitener(stream)[:2]
    location, dependence = {LOC_FIXED: (mean, pca), LOC_EWMA: ewma}, {}
    if bounded:
        clipped = np.clip((stream[0, INIT_DAYS:] - ewma[0]) @ ewma[1], -CLIP, CLIP)
        location[LOC_CLIP] = (*ewma, clipped.mean(axis=0), clipped.std(axis=0))
        return Fit(center, scale, floor, location, dependence)
    for arm, matrix in ((DEP_PCA, pca), (DEP_ZCA, pca @ vectors.T)):
        scores = unit @ matrix
        score_floor = state_floor(scores)
        products = pair_products(previsible(scores, score_floor)[0, INIT_DAYS:])
        dependence[arm] = matrix, score_floor, products.mean(axis=0), products.std(axis=0)
    return Fit(center, scale, floor, location, dependence)


def fit_world(namespace, background, width, bounded=False):
    """Fit from the single FIT path of one world."""
    return fit(deliver(draw(namespace, background, width, "FIT", 0, INIT_DAYS + FIT_DAYS)[None], "CLEAN"), bounded)


def clocked(active):
    """Scores of days 65..375 on the full clock, NaN on the support days."""
    return np.concatenate([np.full((len(active), INIT_DAYS), np.nan), active], axis=1)


def location_scores(unit, fitted):
    ewma, out = previsible(unit, fitted.floor), {}
    for arm, (mean, matrix, *moments) in fitted.location.items():
        scores = ((unit if arm == LOC_FIXED else ewma) - mean) @ matrix
        if moments:
            scores = (np.clip(scores, -CLIP, CLIP) - moments[0]) / moments[1]
        out[arm] = scores
    return out


def statistics(rows, fitted):
    """{arm: (base, day) scores}; all location arms share one scan and both dependence arms share one pair bank."""
    width, out = rows.shape[-1], {}
    cost = cost_vectors(COST_GAMMA, width)["MIX"]
    s2 = 2 * math.log(PRIOR_DAYS / PRIOR_ALPHA) / (PRIOR_DAYS * width)
    unit = (rows - fitted.center) / fitted.scale
    for arm, scores in location_scores(unit, fitted).items():
        masks = online_masks(scores, MASK_WINDOW, cost, "INFO")[:, INIT_DAYS:]
        out[arm] = clocked(masked_scan(scores[:, INIT_DAYS:], masks, s2)[0])
    for arm, (matrix, floor, mean, sd) in fitted.dependence.items():
        scores = previsible(unit @ matrix, floor)[:, SCAN_START - BANK_WINDOW:]
        total = np.cumsum((pair_products(scores) - mean) / sd, axis=1)
        rolled = total[:, BANK_WINDOW - 1:].copy()
        rolled[:, 1:] -= total[:, :-BANK_WINDOW]
        out[arm] = clocked(np.abs(rolled).max(axis=-1) / math.sqrt(BANK_WINDOW))
    return out


def cohort(world, role, n, fitted, reduce, targets=(None,)):
    """{(target, stratum, arm): reduced scores, bases last}; one draw per base serves every target and stratum."""
    namespace, background, width = world
    out = {}
    for start in range(0, n, BATCH):
        latent = np.stack([draw(namespace, background, width, role, base, LENGTH)
                           for base in range(start, min(start + BATCH, n))])
        for target, stratum in product(targets, STRATA):
            for arm, w in statistics(deliver(latent, stratum, target), fitted).items():
                out.setdefault((target, stratum, arm), []).append(reduce(arm, w))
    return {cell: np.concatenate(parts, axis=-1) for cell, parts in out.items()}


def calibrate(maxima, n):
    """One cutoff record per alpha: strict CAL cutoffs by stratum and their maximum, the deployed threshold."""
    out = []
    for alpha in ALPHAS:
        per = {stratum: strict_cutoff(maxima[stratum], alpha) for stratum in STRATA}
        rank = per["CLEAN"][1]
        out.append(dict(alpha=alpha, n_cal=n, rank_k=rank, attainable=rank <= n,
                        threshold=max(cutoff for cutoff, _ in per.values()),
                        **{f"cutoff_{stratum.lower()}": cutoff for stratum, (cutoff, _) in per.items()}))
    return out


def risk_rows(labels, cuts, hold, n):
    """HOLD null rows by arm, alpha and stratum; worst_* repeats the larger attained stratum risk."""
    rows = []
    for arm, m in product(cuts, range(len(ALPHAS))):
        group = []
        for stratum in STRATA:
            first = hold[None, stratum, arm][m]
            category, events = endpoint(first)[0], int((first > 0).sum())
            lower, upper = wilson(events, n)
            group.append(dict(**labels, method=arm, objective=FAMILY[arm], stratum=stratum, **cuts[arm][m], n_hold=n,
                              events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                              pre_onset=int((category == "PRE_ONSET").sum()),
                              useful_window=int((category == "USEFUL").sum())))
        worst = max(group, key=lambda row: row["risk"])
        rows += [dict(**row, worst_risk=worst["risk"], worst_stratum=worst["stratum"]) for row in group]
    return rows


def power_rows(labels, cuts, alt, n):
    """(POWER, PAIRED) rows; both signs of a base are averaged first, so every interval is over independent bases."""
    power, paired, families = [], [], dict.fromkeys(target[0] for target, _, _ in alt)
    for family, shape, stratum, m in product(families, SHAPES, STRATA, range(len(ALPHAS))):
        cell, base = dict(**labels, family=family, shape=shape, j=J, stratum=stratum), {}
        for arm in cuts:
            objective = FAMILY[arm]
            category, loss = endpoint(np.stack([alt[(family, shape, side), stratum, arm][m] for side in ia1.SIDES]))
            useful = category == "USEFUL"
            base[arm] = dict(recall=useful.mean(axis=0), loss=loss.mean(axis=0))
            power.append(dict(**cell, method=arm, objective=objective, on_target=objective == family, **cuts[arm][m],
                              n_base=n, recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                              **{f"{outcome}_{name}": value for outcome, values in base[arm].items()
                                 for name, value in mean_interval(values).items()},
                              delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan,
                              **{f"count_{name.lower()}": int((category == name).sum())
                                 for name in ("USEFUL", "PRE_ONSET", "LATE", "NONE")}))
        paired += [dict(**cell, alpha=ALPHAS[m], method=arm, minus=other, outcome=outcome, n_base=n,
                        **mean_interval(base[arm][outcome] - base[other][outcome]))
                   for arm, other in CONTRASTS if arm in cuts and FAMILY[arm] == family
                   for outcome in ("recall", "loss")]
    return power, paired


def run_world(namespace, background, width, n_cal, n_hold, n_alt, bounded=False):
    """RISK, POWER and PAIRED rows of one world: FIT, CAL cutoffs, then fresh HOLD and ALT bases."""
    world, fitted = (namespace, background, width), fit_world(namespace, background, width, bounded)
    cal = cohort(world, "CAL", n_cal, fitted, lambda arm, w: row_maxima(w))
    cuts = {arm: calibrate({stratum: cal[None, stratum, arm] for stratum in STRATA}, n_cal)
            for arm in (*fitted.location, *fitted.dependence)}

    def hits(arm, w):
        return np.stack([first_hit(w, cut["threshold"]) for cut in cuts[arm]])

    labels = dict(background=background, width=width,
                  j_meaning="GAUSSIAN_KL" if background == "GAUSSIAN" else "GAUSSIAN_REFERENCE_ONLY")
    hold = cohort(world, "HOLD", n_hold, fitted, hits)
    targets = [target for target in TARGETS if not bounded or target[0] == "LOCATION"]
    alt = cohort(world, "ALT", n_alt, fitted, hits, targets)
    power, paired = power_rows(labels, cuts, alt, n_alt)
    return dict(RISK=risk_rows(labels, cuts, hold, n_hold), POWER=power, PAIRED=paired)


def main(argv=None):
    """Command-line entry point: run the requested worlds and write the aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="IA-P1 pilot of separated location and dependence sensors.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--namespace", type=int, required=True)
    parser.add_argument("--width", type=int, choices=WIDTHS, help="worlds of one width only; default runs all four")
    for name, default in (("--n-cal", 256), ("--n-hold", 256), ("--n-alt", 64)):
        parser.add_argument(name, type=int, default=default)
    parser.add_argument("--bounded-location", action="store_true", help="location only, with the clipped EWMA arm")
    args = parser.parse_args(argv)
    if args.output.exists() or args.namespace < 0 or min(args.n_cal, args.n_hold, args.n_alt) < 1:
        parser.error("need a new output directory, a non-negative namespace and positive counts")
    worlds = [world for world in WORLDS if args.width in (None, world[1])]
    results = [run_world(args.namespace, *world, args.n_cal, args.n_hold, args.n_alt, args.bounded_location)
               for world in worlds]
    args.output.mkdir(parents=True)
    for table in results[0]:
        save_fair_csv(pd.DataFrame([row for result in results for row in result[table]]), args.output / f"{table}.csv")
    design = dict(stage="IA_P1_PILOT", namespace=args.namespace, worlds=worlds, n_cal=args.n_cal, n_hold=args.n_hold,
                  n_alt=args.n_alt, alphas=ALPHAS, strata=STRATA, j=J, arms=ARMS, fit_days=FIT_DAYS, batch=BATCH,
                  first_scored_day=SCAN_START, onset=ONSET, length=LENGTH, nuisance_margin="LAST",
                  mask_window=MASK_WINDOW, bank_window=BANK_WINDOW, cost_gamma=COST_GAMMA,
                  prior="2*ln(250/.05)/(250*width)", member_phi=MEMBER_PHI, scale_range=SCALE_RANGE)
    if args.bounded_location:
        design.update(stage="IA_P1B_BOUNDED_LOCATION", arms=BOUNDED_ARMS, clip=CLIP)
    (args.output / "DESIGN.json").write_text(json.dumps(design, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
