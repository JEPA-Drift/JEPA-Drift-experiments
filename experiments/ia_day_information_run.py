"""IA-day I1 runner: information and access ladder on a finite prior of signed directions in known N(0, I) units.

Reading limits:
- The known-onset mixture is an empirical reference to the best average power under this prior at one horizon. Its
  cutoff and power are estimates, so it is neither a confidence bound nor the envelope of another support.
- Known-onset tests look once; scanning tests look on every day 65..375. Their HOLD risks cover different exposures
  and no gap between them is a matched-risk comparison.
- n J = KL(P_mix^n || P0^n) + I(index; Y_1:n) holds for this finite prior; both terms use the same ALT draws.
- Cells of one width share noise and index draws, so they are dependent on each other.
"""
import argparse
import json
import math
import sys
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
from scipy.special import log_softmax

from experiments import ia_day_prior_lr as kernel
from experiments.audit_shape_runner import Z95, endpoint, mean_interval
from experiments.ia_day_design import ALPHAS, K20, K97, STRONG_J, WEAK_J
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import SCORE_START, gaussian_increments, page_path
from experiments.pca_info_direction_run import (
    ANCHORS, BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE = 20261230, 0x49314C44
ROLES, STREAMS = ("CAL", "HOLD", "ALT"), ("NOISE", "INDEX")
CELLS = MappingProxyType({"K97_WEAK": (K97, WEAK_J), "K97_STRONG": (K97, STRONG_J), "K20_WEAK": (K20, WEAK_J)})
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=512))
HORIZONS, LOOKBACK = tuple(day - ONSET + 1 for day in ANCHORS), LOSS_CAP
REFERENCE, ORACLE = "KNOWN_ONSET_PRIOR_MIXTURE", "KNOWN_ONSET_KNOWN_DIRECTION"
SCAN, PAGE = "SCANNED_ONSET_PRIOR_MIXTURE", "SCANNED_ONSET_KNOWN_DIRECTION_PAGE"
FIXED, ONLINE = (REFERENCE, ORACLE), (SCAN, PAGE)
DENSITY = "INFORMATION_DENSITY"
ONE_LOOK = dict(exposure=f"ONE LOOK, ON DAY {ONSET - 1} + HORIZON", endpoint="REJECTION AT THAT LOOK")
EVERY_DAY = dict(exposure=f"EVERY DAY {SCORE_START}..{LENGTH}", endpoint=f"FIRST ALARM ON DAYS {ONSET}..{USEFUL_LAST}")
LADDER = MappingProxyType({
    REFERENCE: dict(
        onset="KNOWN", direction="PRIOR", access=kernel.ACCESS["PRIOR_MIXTURE"], **ONE_LOOK,
        reading="EMPIRICAL REFERENCE TO THE BEST AVERAGE POWER UNDER THIS PRIOR; NOT A CONFIDENCE BOUND"),
    ORACLE: dict(
        onset="KNOWN", direction="REALIZED", access=kernel.ACCESS["KNOWN_DIRECTION"], **ONE_LOOK,
        reading="ORACLE; ITS GAP IS NOT ATTRIBUTED TO LEARNABLE INFORMATION"),
    SCAN: dict(
        onset="SCANNED", direction="PRIOR", **EVERY_DAY,
        access="NULL GEOMETRY, DICTIONARY, WEIGHTS AND J; NEVER THE ONSET, REALIZED INDEX OR SHIFT",
        reading=f"BOUNDED SCAN OF ONSETS FROM DAY {SCORE_START}, AT MOST {LOOKBACK} DAYS BACK"),
    PAGE: dict(
        onset="SCANNED", direction="REALIZED", **EVERY_DAY,
        access="ORACLE: NULL GEOMETRY AND THE REALIZED SHIFT, A PRIOR DUMMY UNDER THE NULL; NEVER THE ONSET",
        reading="DIRECTION ORACLE; NOT DEPLOYABLE")})


def generator(seed, width, role, stream, base):
    """Generator of one base; J is absent from the key, so cells of one width share their draws."""
    key = (width, ROLES.index(role) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def draw_index(seed, prior, role, bases):
    """(B,) direction indices drawn from the exact prior weights; under the null they are dummy oracle labels."""
    size, width = prior.shifts.shape
    return np.array([generator(seed, width, role, "INDEX", base).choice(size, p=prior.weights) for base in bases])


def draw_rows(seed, prior, role, index, bases):
    """(B, LENGTH, K) whitened rows; only ALT adds the shift of its index from ONSET on."""
    width = prior.shifts.shape[1]
    rows = np.stack([generator(seed, width, role, "NOISE", base).standard_normal((LENGTH, width)) for base in bases])
    if role == "ALT":
        rows[:, ONSET - 1:] += prior.shifts[index, None]
    return rows


def horizon_sums(rows):
    """((B, horizons, K) sums from the known onset, (horizons,) day counts) at the declared HORIZONS."""
    (sums, days), at = kernel.post_change_sums(rows, HORIZONS[-1]), np.subtract(HORIZONS, 1)
    return sums[:, at], days[at]


def scan_path(rows, prior):
    """(B, LENGTH) largest mixture log LR over starts from SCORE_START at most LOOKBACK days back; zero before."""
    first = SCORE_START - 1
    prefix = np.pad(np.cumsum(rows[:, first:], axis=1), ((0, 0), (1, 0), (0, 0)))
    path = np.full((len(rows), prefix.shape[1] - 1), -np.inf)
    for days in range(1, LOOKBACK + 1):
        values = kernel.mixture_log_lr(prefix[:, days:] - prefix[:, :-days], days, prior)
        path[:, days - 1:] = np.maximum(path[:, days - 1:], values)
    return np.pad(path, ((0, 0), (first, 0)))


def score(arm, rows, shift, prior):
    """(B, horizons) statistics of a FIXED arm or the (B, LENGTH) ONLINE path; only oracles read shift (B, 1, K)."""
    if arm == SCAN:
        return scan_path(rows, prior)
    if arm == PAGE:
        return page_path(gaussian_increments(rows, shift))
    sums, days = horizon_sums(rows)
    if arm == REFERENCE:
        return kernel.mixture_log_lr(sums, days, prior)
    return kernel.known_direction_log_lr(sums, days, shift)


def information_density(rows, index, prior):
    """(B, horizons) log posterior minus log prior of the realized index, the sample value of log dP_j / dP_mix."""
    sums, days = horizon_sums(rows)
    spread = np.broadcast_to(sums[:, :, None], (*sums.shape[:2], *prior.shifts.shape))
    terms = kernel.known_direction_log_lr(spread, days[:, None], prior.shifts)
    posterior = log_softmax(terms + np.log(prior.weights), axis=-1)
    return posterior[np.arange(len(index)), :, index] - np.log(prior.weights[index])[:, None]


def cohort(seed, prior, role, n, ledger, cuts=None):
    """{arm: values, bases last} over keyed batches; ALT adds DENSITY.

    FIXED arms give (horizons, n) statistics. ONLINE arms give (1, n) epoch maxima, or (alphas, n) hit days at cuts.
    """
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        index = draw_index(seed, prior, role, bases)
        rows, shift = draw_rows(seed, prior, role, index, bases), prior.shifts[index, None]
        for arm in LADDER:
            with timed(ledger, rows.shape[2], role, arm, len(rows)):
                values = score(arm, rows, shift, prior)
            if arm in FIXED:
                values = values.T
            else:
                values = path_maxima(values)[None] if cuts is None else first_hits(values, cuts[arm, None])
            parts.setdefault(arm, []).append(values)
        if role == "ALT":
            parts.setdefault(DENSITY, []).append(information_density(rows, index, prior).T)
    return {arm: np.concatenate(values, axis=-1) for arm, values in parts.items()}


def calibrate(cal):
    """{(arm, horizon): cut records, one per alpha} from CAL values only; ONLINE arms have horizon None."""
    cuts = {}
    for arm, values in cal.items():
        for horizon, maxima in zip(HORIZONS if arm in FIXED else (None,), values):
            fitted = [(alpha, *strict_cutoff(maxima, alpha)) for alpha in ALPHAS]
            cuts[arm, horizon] = tuple(
                dict(nominal_alpha=alpha, cutoff=cutoff, n_cal=len(maxima), rank_k=rank, attainable=rank <= len(maxima))
                for alpha, cutoff, rank in fitted)
    return cuts


def proportion(name, flags):
    """Count, rate and Wilson 95 columns of one boolean value per independent base, conditional on the cutoffs."""
    events, n = int(flags.sum()), len(flags)
    lower, upper = wilson(events, n)
    return {f"{name}_events": events, f"{name}_n": n, name: events / n, f"{name}_lower": lower, f"{name}_upper": upper}


def outcome_rows(cell, cuts, hold, alt):
    """(rows, {(arm, horizon, alpha, outcome): per-base ALT values}) with HOLD risk over each test's own exposure."""
    rows, bases = [], {}
    for (arm, horizon), records in cuts.items():
        for m, record in enumerate(records):
            key = (arm, horizon, record["nominal_alpha"])
            if arm in FIXED:
                h = HORIZONS.index(horizon)
                alarm, detected = hold[arm][h] > record["cutoff"], alt[arm][h] > record["cutoff"]
                delay = {}
            else:
                category, loss = endpoint(alt[arm][m])
                alarm, detected, bases[(*key, "CAPPED_LOSS")] = hold[arm][m] > 0, category == "USEFUL", loss
                delay = dict(
                    **{f"capped_loss_{name}": value for name, value in mean_interval(loss).items()},
                    mean_useful_delay=float(loss[detected].mean()) if detected.any() else math.nan,
                    **day_counts(category))
            bases[(*key, "DETECTION")] = detected
            rows.append(dict(
                cell=cell, arm=arm, horizon=horizon, **LADDER[arm], **record, **proportion("hold_risk", alarm),
                **proportion("detection", detected), **delay))
    return rows, bases


def information_rows(cell, prior, alt):
    """One row per horizon: both terms on the same ALT draws and the paired standard error of their sum against n J."""
    mixture, component, density = (alt[name] for name in (REFERENCE, ORACLE, DENSITY))
    residual, n = np.abs(mixture + density - component).max(axis=1), mixture.shape[1]
    if not residual.max() <= kernel.TOLERANCE * max(1.0, np.abs(component).max()):
        raise ValueError(f"{cell}: the per-sample identity fails by {residual.max()}; this is a score failure")
    entropy, rows = -float(np.sum(prior.weights * np.log(prior.weights))), []
    for h, horizon in enumerate(HORIZONS):
        covariance = np.cov(mixture[h], density[h]) / n
        divergence, information = float(mixture[h].mean()), float(density[h].mean())
        target, se = horizon * prior.j, math.sqrt(covariance.sum())
        error = divergence + information - target
        rows.append(dict(
            cell=cell, horizon=horizon, n_base=n, n_j=target, mixture_kl=divergence,
            mixture_kl_se=math.sqrt(covariance[0, 0]), index_information=information,
            index_information_se=math.sqrt(covariance[1, 1]), term_covariance=float(covariance[0, 1]),
            index_entropy=entropy, total=divergence + information, total_se=se, error=error, z=error / se,
            within_95=abs(error) <= Z95 * se, max_sample_residual=float(residual[h]),
            status="MONTE CARLO ESTIMATE ON ONE FINITE PRIOR"))
    return rows


def contrast_rows(cells, bases):
    """Every cell minus the first at common nominal alphas; paired over bases when both cells have the same width."""
    (first, (width, _)), rows = next(iter(cells.items())), []
    for cell, values in bases.items():
        if cell == first:
            continue
        paired = cells[cell][0] == width
        for key, value in values.items():
            a, b = (np.asarray(item, dtype=float) for item in (value, bases[first][key]))
            spread = np.var(a - b, ddof=1) if paired else np.var(a, ddof=1) + np.var(b, ddof=1)
            estimate, margin = float(a.mean() - b.mean()), Z95 * math.sqrt(spread / len(a))
            rows.append(dict(
                cell=cell, reference=first, **dict(zip(("arm", "horizon", "nominal_alpha", "outcome"), key)),
                n_base=len(a), estimate=estimate, lower=estimate - margin, upper=estimate + margin,
                uncertainty="PAIRED_BASES" if paired else "INDEPENDENT_BASES",
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY"))
    return rows


def run_ladder(seed, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per table; CALIBRATION of every cell is saved before any HOLD or ALT draw."""
    priors, ledgers = {cell: kernel.make_prior(*spec) for cell, spec in cells.items()}, {cell: [] for cell in cells}
    cuts = {cell: calibrate(cohort(seed, prior, "CAL", n_cal, ledgers[cell])) for cell, prior in priors.items()}
    save("CALIBRATION", [
        dict(cell=cell, arm=arm, horizon=horizon, **record)
        for cell in cells for (arm, horizon), records in cuts[cell].items() for record in records])
    information, outcomes, bases = [], [], {}
    for cell, prior in priors.items():
        hold = cohort(seed, prior, "HOLD", n_hold, ledgers[cell], cuts[cell])
        alt = cohort(seed, prior, "ALT", n_alt, ledgers[cell], cuts[cell])
        information += information_rows(cell, prior, alt)
        rows, bases[cell] = outcome_rows(cell, cuts[cell], hold, alt)
        outcomes += rows
        bases[cell].update({
            ("FINITE_PRIOR", horizon, None, "MIXTURE_KL_SHARE_OF_N_J"): values / (horizon * prior.j)
            for horizon, values in zip(HORIZONS, alt[REFERENCE])})
    save("INFORMATION", information)
    save("OUTCOMES", outcomes)
    save("CONTRASTS", contrast_rows(cells, bases))
    save("COST", [dict(cell=cell, **row) for cell in cells for row in cost_rows(ledgers[cell])])


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before CAL."""
    return dict(
        stage="IA_DAY_I1_INFORMATION_LADDER", status="EXPLORATORY", seed=seed, namespace=NAMESPACE, sizes=dict(sizes),
        batch_paths=BATCH_PATHS, numpy=np.__version__, roles=ROLES, streams=STREAMS,
        cells={cell: dict(width=width, j=j) for cell, (width, j) in cells.items()},
        key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(K, ROLE, STREAM, BASE)), CODES FROM 1, J ABSENT",
        data=dict(source="SYNTHETIC_ONLY", noise="KNOWN_WHITENED_IID_N(0,I)", alt="ONE PRIOR INDEX PER BASE",
                  null="DUMMY ORACLE INDEX FROM THE SAME PRIOR, INDEPENDENT OF THE NOISE"),
        prior=dict(size=kernel.SIZES[0], seed=kernel.SEED, namespace=kernel.NAMESPACE, weights="UNIFORM",
                   antipodal="NOT REQUIRED; NO NEGATIVES ARE ADDED TO ALT"),
        ladder=dict(LADDER), horizons=HORIZONS, lookback=LOOKBACK,
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP),
        calibration=dict(
            alphas=ALPHAS, known_onset="STRICT CUTOFF OF CAL STATISTICS, ONE PER HORIZON",
            scanned_onset=f"STRICT CUTOFF OF CAL PATH MAXIMA OVER DAYS {SCORE_START}..{LENGTH}",
            unattainable="INFINITE CUTOFF, NO ALARM; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        identities=dict(
            estimated="N J = KL(P_MIX^N || P0^N) + I(INDEX; Y_1:N), PAIRED STANDARD ERROR OF THE SUM",
            plug_in="E[A'Y - |A|^2 / 2 | PAST] = J - |A - THETA|^2 / 2, KNOWN NULL ONLY; PRIOR ART, NOT ESTIMATED"),
        uncertainty="ONE ALT BASE IS ONE UNIT; INTERVALS ARE CONDITIONAL ON THE PRIOR AND THE CAL CUTOFFS")


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day information and access ladder on a finite prior.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, CELLS, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_ladder(args.seed, CELLS, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
