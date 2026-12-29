"""MI04 direction prior and sparse reference: seven frozen scans under two laws of one fixed-size shift."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as mi02
from jepadrift.monitors import bridge_scores as kernel

SEED_ROOT, WORLD, DRAW = 202612293004, 0, 0
ROLE_CODES = dict(PILOT=1, CAL=2, HOLD=3, ALT=4, PILOT_GEOMETRY=5, GEOMETRY=6)
GEOMETRY_OF = dict(PILOT="PILOT_GEOMETRY", ALT="GEOMETRY")
DIMENSION, SUBSPACE, HORIZON = mi02.DIMENSION, 8, mi02.HORIZON
REST = DIMENSION - SUBSPACE
ALPHA, BUDGET = mi02.PRIMARY_ALPHA, mi02.SHIFT ** 2
FINAL_TIER = dict(CAL=2048, HOLD=4096, ALT=256)
LAWS = dict(UNIFORM_FIRST8=SUBSPACE, UNIFORM_SPHERE26=DIMENSION)
PRIORS = dict(
    ISO=np.full(DIMENSION, BUDGET / DIMENSION),
    WEIGHTED=np.repeat((0.8 * BUDGET / SUBSPACE, 0.2 * BUDGET / REST), (SUBSPACE, REST)))
ARMS = dict(
    RADIAL8="Maximum over windows of |S|^2/m on the first eight coordinates",
    RADIAL26="Maximum over windows of |S|^2/m on all coordinates",
    COORDMAX26="Maximum over windows and coordinates of S_j^2/m; simple two-sided scan, no sparse optimality claim",
    GMIX26_ISO="Maximum over windows of the Gaussian-prior log LR with V = (.25/26) Id",
    GMIX26_WEIGHTED="Maximum over windows of the Gaussian-prior log LR with .8 of trace .25 on the first eight",
    JS8="Unchanged diagonal-metric LR-JS Page bank of MI02 on the first eight coordinates",
    JS26="Unchanged diagonal-metric LR-JS Page bank of MI02 on all coordinates")
NAMES = tuple(ARMS)
SCANS = NAMES[:5]
CONTRASTS = dict(
    TRUNCATION_RADIAL=("RADIAL26", "RADIAL8"), TRUNCATION_JS=("JS26", "JS8"),
    PRIOR_ALLOCATION=("GMIX26_WEIGHTED", "GMIX26_ISO"), SPARSE_COMPARATOR=("COORDMAX26", "RADIAL26"))
LAW_CONTRAST = ("UNIFORM_SPHERE26", "UNIFORM_FIRST8")
NOTES = dict(
    law="Independent N(0, I_26) ticks, known centre 0 and scale 1; one direction per ALT base and law, shift norm .5",
    subspace="First-eight access is a design prior of RADIAL8, JS8 and GMIX26_WEIGHTED, not a learned quantity",
    mixtures="The prior fixes E|shift|^2 = .25, not |shift| = .5; the window maximum is a scan, not a likelihood ratio",
    sparse="Both ALT laws are dense on their support; the one-coordinate law is pending, so sparse gain is UNMEASURED",
    clocks="Window scans include the current row; LR-JS estimates from strictly past rows and accumulates Page capital",
    conditioning="HOLD and ALT are conditional on one CAL draw; the Beta range describes redrawing CAL for one arm",
    risk_interval="Asymptotic Tango score intervals, pointwise; no joint or finite-sample claim",
    endpoint="Differences are A minus B; positive L64 favours B, positive USEFUL favours A; pointwise and exploratory",
    deferred="One-coordinate law, LR-JS gain and cap readings, estimated covariance: UNMEASURED")


def generator(role, *key):
    """Isolated PCG64 stream of one role and key, under a root distinct from MI02."""
    spawn = WORLD, ROLE_CODES[role], DRAW, *key
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=spawn)))


def draw(role, first, stop):
    """(bases, 180, 26) standard normal ticks shared by every arm, law and sign."""
    return np.stack([generator(role, base).standard_normal((HORIZON, DIMENSION)) for base in range(first, stop)])


def draw_shifts(role, width, first, stop):
    """(bases, 26) shifts of norm one half, uniform in direction on the first width coordinates."""
    shifts = np.zeros((stop - first, DIMENSION))
    for shift, base in zip(shifts, range(first, stop)):
        normal = generator(role, width, base).standard_normal(width)
        shift[:width] = mi02.SHIFT * normal / np.linalg.norm(normal)
    return shifts


def changed_paths(rows, shifts):
    """(2, bases, 180, 26) copies with plus and minus each base's shift at ticks 81 to 144."""
    copies = np.repeat(rows[None], len(mi02.SIGNS), axis=0)
    copies[:, :, mi02.CHANGED] += np.multiply.outer(mi02.SIGNS, shifts)[:, :, None]
    return copies


def gaussian_log_lr(square, counts, prior):
    """Log LR of N(0, diag(prior)) mean shifts from squared sums (..., coordinates) over counts (...) ticks."""
    load = counts[..., None] * prior
    return 0.5 * np.sum(square * prior / (1.0 + load) - np.log1p(load), axis=-1)


def scan_scores(rows):
    """(scans, paths, ticks) window maxima: minus infinity before tick 65, NaN rows for an invalid path."""
    paths, ticks, _ = rows.shape
    clock = np.arange(kernel.SCORE_START, ticks + 1)
    best = np.full((len(SCANS), paths, len(clock)), -np.inf)
    with np.errstate(over="ignore", invalid="ignore"):
        total = np.concatenate([np.zeros_like(rows[:, :1]), np.cumsum(rows, axis=1)], axis=1)
        for window in kernel.WINDOWS:
            counts = np.minimum(window, clock)
            square = (total[:, clock] - total[:, clock - counts]) ** 2
            energy = square / counts[:, None]
            best = np.maximum(best, np.stack([
                energy[..., :SUBSPACE].sum(axis=-1), energy.sum(axis=-1), energy.max(axis=-1),
                *(gaussian_log_lr(square, counts, prior) for prior in PRIORS.values())]))
    scores = np.full((len(SCANS), paths, ticks), -np.inf)
    scores[..., kernel.SCORE_START - 1:] = best
    scores[:, ~np.isfinite(best).all(axis=(0, 2))] = np.nan
    return scores


def score_arms(rows):
    """(arms, paths, ticks) scores in the order of ARMS; no arm receives a direction, sign or onset."""
    reference = [mi02.score_paths(rows[..., :width]) for width in (SUBSPACE, DIMENSION)]
    return np.concatenate([scan_scores(rows), np.stack(reference)])


def null_maxima(role, first, stop):
    """(bases, arms) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    return np.concatenate([score_arms(draw(role, *span)).max(axis=2).T for span in mi02.batches(first, stop)])


def calibrate(maxima):
    """((arms,) cutoffs, table): one strict cutoff per arm, reused for HOLD and for both ALT laws."""
    cutoffs, table, n = [], [], len(maxima)
    for name, column in zip(NAMES, maxima.T):
        cutoff, k = mi02.strict_cutoff(column, ALPHA)
        low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (np.nan, np.nan)
        cutoffs.append(cutoff)
        table.append(dict(
            arm=name, alpha=ALPHA, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff,
            status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", marginal_bound=k / (n + 1),
            recalibration_beta_low=low, recalibration_beta_high=high))
    return np.array(cutoffs), table


def hold_tables(maxima, cutoffs):
    """(observed risk per arm, paired risk contrasts) at the frozen cutoffs."""
    alarmed = np.where(np.isnan(maxima), np.nan, maxima > cutoffs)
    risks = []
    for name, column in zip(NAMES, alarmed.T):
        valid = column[~np.isnan(column)]
        count, n = int(valid.sum()), len(valid)
        low, high = mi02.cp_bounds(count, n, 0.025)
        risks.append(dict(
            arm=name, alpha=ALPHA, n=n, invalid=len(column) - n, alarmed=count, observed_risk=count / n,
            fixed_cutoff_low95=low, fixed_cutoff_high95=high))
    contrasts = [
        dict(comparison=label, arm_a=one, arm_b=two, alpha=ALPHA, **mi02.risk_contrast(
            alarmed[:, NAMES.index(one)], alarmed[:, NAMES.index(two)]))
        for label, (one, two) in CONTRASTS.items()]
    return risks, contrasts


def alternative(role, first, stop, cutoffs):
    """((laws, arms, signs, bases) first alarms, (laws, bases, 26) shifts) on shared innovations."""
    shifts = np.stack([draw_shifts(GEOMETRY_OF[role], width, first, stop) for width in LAWS.values()])
    alarms = np.empty((len(LAWS), len(ARMS), len(mi02.SIGNS), stop - first))
    for low, high in mi02.batches(first, stop):
        rows, here = draw(role, low, high), slice(low - first, high - first)
        for law in range(len(LAWS)):
            copies = changed_paths(rows, shifts[law, here])
            scores = score_arms(copies.reshape(-1, HORIZON, DIMENSION))
            for arm, cutoff in enumerate(cutoffs):
                alarms[law, arm, :, here] = mi02.first_alarms(scores[arm], cutoff).reshape(len(mi02.SIGNS), -1)
    return alarms, shifts


def alternative_tables(alarms):
    """(partition per law, arm and sign; paired arm contrasts per law; paired diffuse-law cost per arm)."""
    outcomes, contrasts, laws = [], [], tuple(LAWS)
    values = mi02.endpoints(alarms)
    masks = mi02.partition(alarms)
    for cell in np.ndindex(alarms.shape[:3]):
        law, arm, side = cell
        counts = {key: int(mask[cell].sum()) for key, mask in masks.items()}
        means = {f"mean_{key}": float(value[cell].mean()) for key, value in values.items()}
        outcomes.append(dict(
            law=laws[law], arm=NAMES[arm], sign=mi02.SIGNS[side], alpha=ALPHA, bases=alarms.shape[-1], **counts,
            **means))
    law_costs = []
    for endpoint, value in values.items():
        averaged = value.mean(axis=2)
        for law, block in zip(laws, averaged):
            for label, (one, two) in CONTRASTS.items():
                change = block[NAMES.index(one)] - block[NAMES.index(two)]
                contrasts.append(dict(
                    law=law, comparison=label, arm_a=one, arm_b=two, alpha=ALPHA, endpoint=endpoint,
                    **mi02.paired_mean(change)))
        one, two = (averaged[laws.index(law)] for law in LAW_CONTRAST)
        for name, change in zip(NAMES, one - two):
            law_costs.append(dict(
                arm=name, law_a=LAW_CONTRAST[0], law_b=LAW_CONTRAST[1], alpha=ALPHA, endpoint=endpoint,
                **mi02.paired_mean(change)))
    return outcomes, contrasts, law_costs


def retention_table(shifts):
    """Realized first-eight information retention per law; descriptive and never shown to an arm."""
    table = []
    for (law, width), shift in zip(LAWS.items(), shifts):
        energy = shift ** 2
        full, kept = energy.sum(axis=1), energy[:, :SUBSPACE].sum(axis=1)
        share = kept / full
        low, middle, high = np.quantile(share, (0.05, 0.5, 0.95))
        table.append(dict(
            law=law, bases=len(share), mean_full_information=full.mean() / 2.0,
            mean_truncated_information=kept.mean() / 2.0, mean_retention=share.mean(), sd_retention=share.std(ddof=1),
            q05_retention=low, median_retention=middle, q95_retention=high, law_mean_retention=SUBSPACE / width,
            mean_largest_coordinate_share=(energy.max(axis=1) / full).mean()))
    return table


def write_design(output, counts):
    """Freeze counts, laws, priors, comparisons, seeds and code digests before the first final draw."""
    sources = dict(adapter=__file__, mi02=mi02.__file__, kernel=kernel.__file__)
    record = dict(
        schema="MI04_DIRECTION_PRIOR_V1", counts=counts, tier="FINAL" if counts == FINAL_TIER else "UNLISTED",
        batch=mi02.BATCH, arms=ARMS, laws=LAWS, contrasts=CONTRASTS, law_contrast=LAW_CONTRAST, notes=NOTES,
        alpha=ALPHA, priors={name: prior.tolist() for name, prior in PRIORS.items()},
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, innovation_key="(world, role code, calibration draw, base)",
            geometry_key="(world, role code, calibration draw, law width, base)", world=WORLD, calibration_draw=DRAW,
            role_codes=ROLE_CODES, bases="0 to count-1 in every final role", training_draw="NONE",
            initialization="NONE"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            shift_norm=mi02.SHIFT, windows=kernel.WINDOWS),
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, sparse_below=mi02.SPARSE), deff=mi02.DEFF,
        alternative_interval="Pointwise 95% paired t interval on sign-averaged bases", numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in sources.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def final(output, counts=None):
    """Freeze the design, calibrate once, then score HOLD and both ALT laws at the same cutoffs."""
    counts = dict(counts or FINAL_TIER)
    write_design(output, counts)
    clock = [time.perf_counter()]
    cutoffs, table = calibrate(null_maxima("CAL", 0, counts["CAL"]))
    mi02.save(output, "CALIBRATION", table)
    clock.append(time.perf_counter())
    risks, contrasts = hold_tables(null_maxima("HOLD", 0, counts["HOLD"]), cutoffs)
    mi02.save(output, "HOLD_RISK", risks)
    mi02.save(output, "HOLD_CONTRASTS", contrasts)
    clock.append(time.perf_counter())
    alarms, shifts = alternative("ALT", 0, counts["ALT"], cutoffs)
    for name, rows in zip(("ALT_PARTITION", "ALT_CONTRASTS", "ALT_LAW_COST"), alternative_tables(alarms)):
        mi02.save(output, name, rows)
    mi02.save(output, "ALT_RETENTION", retention_table(shifts))
    clock.append(time.perf_counter())
    mi02.save(output, "STAGE_COST", [
        dict(role=role, bases=counts[role], seconds=seconds)
        for role, seconds in zip(("CAL", "HOLD", "ALT"), np.diff(clock))])


def pilot(output, bases):
    """Time the exact implementation on excluded PILOT roles; every score is discarded unread."""
    begun = time.perf_counter()
    null_maxima("PILOT", 0, bases)
    middle = time.perf_counter()
    alternative("PILOT", bases, 2 * bases, np.zeros(len(ARMS)))
    null, changed = (middle - begun) / bases, (time.perf_counter() - middle) / bases
    projected = (FINAL_TIER["CAL"] + FINAL_TIER["HOLD"]) * null + FINAL_TIER["ALT"] * changed
    mi02.save(output, "PILOT_COST", [
        dict(stage="NULL", unit="SECONDS_PER_BASE", bases=bases, seconds=null),
        dict(stage="ALT_BOTH_LAWS_AND_SIGNS", unit="SECONDS_PER_BASE", bases=bases, seconds=changed),
        dict(stage="PROJECTED_FINAL_TIER", unit="SECONDS_TOTAL", bases=sum(FINAL_TIER.values()), seconds=projected)])


def main(argv=None):
    """Command-line entry point with a timing-only pilot and one fixed final tier."""
    parser = argparse.ArgumentParser(description="MI04 synthetic direction-prior and sparse-reference contrast.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on its own roles")
    timing.add_argument("--bases", type=int, default=mi02.BATCH, help="null bases and changed bases to time")
    scored = modes.add_parser("final", help="calibrate and score the fixed final tier once")
    for entry in (timing, scored):
        entry.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = vars(parser.parse_args(argv))
    mode, output = options.pop("mode"), options.pop("output")
    if options.get("bases", 2) < 2:
        parser.error("--bases must be at least 2")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    (pilot if mode == "pilot" else final)(output, **options)


if __name__ == "__main__":
    main()
