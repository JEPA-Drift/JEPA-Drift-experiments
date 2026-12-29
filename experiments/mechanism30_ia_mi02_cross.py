"""MI02 factorial: widths 20 and 8 crossed with metric and gain inside the reference recursion on shared bases."""
import argparse
import hashlib
import json
import math
import time
from itertools import combinations, product
from pathlib import Path

import numpy as np
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as mi02
from experiments.pca_info_online import cp_bounds
from jepadrift.monitors import bridge_scores as kernel

SEED_ROOT, WORLD, DRAW = 202612293003, 0, 0
ALPHA = mi02.PRIMARY_ALPHA
FACTORS = dict(width=(20, 8), metric=("diagonal", "identity"), gain=("JS", "MEAN"))
ARMS = {"PCA{}_{}_{}".format(*cell).upper(): dict(zip(FACTORS, cell)) for cell in product(*FACTORS.values())}
VARIANTS = ("PLUS", "MINUS", "TWIN")
READINGS = (
    "path_ticks", "signal", "amplitude", "angle", "metric_mismatch", "expected", "realized", "zero_gain", "capped")
NOTES = dict(
    law="Synthetic law modeled on I05: independent N(0, I_26) ticks, known centre 0 and scale 1, no native fit",
    ablation="MEAN sets the gain to one in the identical capped recursion; it is not a named published algorithm",
    contrasts="Pointwise exploratory effects at stated levels of the other factors; no additive attribution",
    risk_interval="Asymptotic Tango score intervals for the 12 pairwise contrasts, conditional on one CAL draw",
    loss="L64 is T-80 for a useful alarm and 64 otherwise; it is not a conditional delay or a run length",
    increments="Pre-Page means over all changed ticks of valid paths; dependent ticks, no standard error",
    twin="One unchanged path per base serves both signs and adds no independent history",
    omitted="Three-way contrast, risk intervals for differences of differences, other alphas, radial benchmark and "
            "estimated covariance: UNMEASURED")


def contrast_design():
    """[(labels, arm weights)] of 12 pairwise effects and 6 differences of differences, first level minus second."""
    table = []
    for order in (1, 2):
        for effect in combinations(FACTORS, order):
            held = [factor for factor in FACTORS if factor not in effect]
            for levels in product(*(FACTORS[factor] for factor in held)):
                fixed = dict(zip(held, levels))
                weights = {
                    name: math.prod(1 if cell[factor] == FACTORS[factor][0] else -1 for factor in effect)
                    for name, cell in ARMS.items() if fixed.items() <= cell.items()}
                labels = dict(
                    effect="*".join(effect), held=" ".join(f"{key}={value}" for key, value in fixed.items()),
                    expression=" ".join(f"{'+' if sign > 0 else '-'}{name}" for name, sign in weights.items()))
                table.append((labels, weights))
    return table


CONTRASTS = contrast_design()


def generator(role, base):
    """Isolated PCG64 stream of one base in one role, under a root distinct from the published reference."""
    key = WORLD, mi02.ROLE_CODES[role], DRAW, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def draw(role, first, stop):
    """(bases, 180, 26) standard normal ticks shared by every arm."""
    shape = mi02.HORIZON, mi02.DIMENSION
    return np.stack([generator(role, base).standard_normal(shape) for base in range(first, stop)])


def working(means, tilt, counts, gain):
    """(gain, radius before the cap, theta, effective tilt), with the kernel shrinkage or a gain fixed at one."""
    factor = np.ones((*means.shape[:-1], 1))
    if gain == "JS":
        excess = means.shape[-1] - 2.0
        factor = 1.0 - excess / np.maximum(counts * np.sum(means * tilt, axis=-1, keepdims=True), excess)
    means, tilt = means * factor, tilt * factor
    radius = np.sqrt(np.sum(means * tilt, axis=-1, keepdims=True))
    cap = kernel.CAP / np.maximum(radius, kernel.CAP)
    return factor[..., 0], radius[..., 0], means * cap, tilt * cap


def predictions(rows, tick):
    """Working values of every arm for the zero-based tick, read from strictly earlier rows."""
    windows, past = kernel.WINDOWS, rows[:, tick - kernel.MEMORY:tick]
    means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in windows], axis=1)
    counts = np.minimum(tick, windows)[:, None]
    tilts = {
        (width, metric): kernel._tilt(means[..., :width], past[..., :width], metric)
        for width, metric in product(FACTORS["width"], FACTORS["metric"])}
    return [
        working(means[..., :arm["width"]], tilts[arm["width"], arm["metric"]], counts, arm["gain"])
        for arm in ARMS.values()]


def increments(row, theta, tilt):
    """(paths, windows) realized pre-Page increments at the current row."""
    return np.sum(tilt * (row[:, None, :tilt.shape[-1]] - 0.5 * theta), axis=-1)


def score_paths(rows):
    """(arms, paths, ticks) joint Page maxima: minus infinity before tick 65, NaN in every arm for an invalid path."""
    scores = np.full((len(ARMS), *rows.shape[:2]), -np.inf)
    capital = np.zeros((len(ARMS), len(rows), len(kernel.WINDOWS)))
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            if not np.isfinite(rows).all():
                raise FloatingPointError("nonfinite rows")
            for tick in range(kernel.MEMORY, rows.shape[1]):
                for arm, (_, _, theta, tilt) in enumerate(predictions(rows, tick)):
                    capital[arm] = np.maximum(0.0, capital[arm] + increments(rows[:, tick], theta, tilt))
                scores[:, :, tick] = capital.max(axis=-1)
    except FloatingPointError:
        if len(rows) == 1:
            return np.full_like(scores, np.nan)
        return np.concatenate([score_paths(row[None]) for row in rows], axis=1)
    return scores


def null_maxima(role, first, stop):
    """(bases, arms) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    return np.concatenate([score_paths(draw(role, *span)).max(axis=2).T for span in mi02.batches(first, stop)])


def calibrate(maxima):
    """(cutoff per arm, table) from the strict joint rank of each arm on the shared CAL bases."""
    table, n = [], len(maxima)
    for name, column in zip(ARMS, maxima.T):
        cutoff, k = mi02.strict_cutoff(column, ALPHA)
        low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (math.nan, math.nan)
        table.append(dict(
            arm=name, **ARMS[name], alpha=ALPHA, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff,
            status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", marginal_bound=k / (n + 1),
            recalibration_beta_low=low, recalibration_beta_high=high))
    return np.array([row["cutoff"] for row in table]), table


def hold_tables(maxima, cutoffs):
    """(attained risk of all arms, paired risk differences of the 12 pairwise contrasts) at the frozen cutoffs."""
    alarmed = dict(zip(ARMS, np.where(np.isnan(maxima), np.nan, maxima > cutoffs).T))
    risks, contrasts = [], []
    for name, column in alarmed.items():
        valid = column[~np.isnan(column)]
        count, n = int(valid.sum()), len(valid)
        low, high = cp_bounds(count, n, 0.025)
        risks.append(dict(
            arm=name, alpha=ALPHA, n=n, invalid=len(column) - n, alarmed=count, attained_risk=count / n,
            fixed_cutoff_low95=low, fixed_cutoff_high95=high))
    for labels, weights in CONTRASTS:
        if len(weights) == 2:
            one, two = sorted(weights, key=weights.get, reverse=True)
            contrasts.append(dict(
                labels, arm_a=one, arm_b=two, alpha=ALPHA, **mi02.risk_contrast(alarmed[one], alarmed[two])))
    return risks, contrasts


def terms(row, signs, values):
    """(readings, paths, windows) expected and realized pre-Page increments at one changed tick, given the truth."""
    gain, radius, theta, tilt = values
    power = np.sum(tilt * tilt, axis=-1)
    length, signal = np.sqrt(power), np.full_like(power, 0.5 * mi02.SHIFT ** 2)
    amplitude = -0.5 * (length - mi02.SHIFT) ** 2
    angle = mi02.SHIFT * (signs[:, None] * tilt[..., 0] - length)
    mismatch = 0.5 * (power - np.sum(theta * tilt, axis=-1))
    return np.stack([
        np.ones_like(power), signal, amplitude, angle, mismatch, signal + amplitude + angle + mismatch,
        increments(row, theta, tilt), gain == 0.0, radius > kernel.CAP])


def increment_totals(rows, signs):
    """(arms, readings, windows) sums over every changed tick of every given path, regardless of alarms."""
    totals = np.zeros((len(ARMS), len(READINGS), len(kernel.WINDOWS)))
    for tick in range(mi02.CHANGED.start, mi02.CHANGED.stop):
        for arm, values in enumerate(predictions(rows, tick)):
            totals[arm] += terms(rows[:, tick], signs, values).sum(axis=1)
    return totals


def increment_table(totals):
    """Mean pre-Page terms by arm and window."""
    table = []
    for name, block in zip(ARMS, totals):
        for window, (count, *sums) in zip(kernel.WINDOWS, block.T):
            means = {key: value / count if count else math.nan for key, value in zip(READINGS[1:], sums)}
            table.append(dict(arm=name, window=window, path_ticks=int(count), **means))
    return table


def alternative(role, first, stop, cutoffs):
    """((arms, variants, bases) first alarms, increment totals) of both signs and the unchanged twin of each base."""
    alarms, totals = np.empty((len(ARMS), len(VARIANTS), stop - first)), 0.0
    for low, high in mi02.batches(first, stop):
        base = draw(role, low, high)
        rows = np.concatenate([*mi02.signed_copies(base), base])
        scores = score_paths(rows)
        for arm, cutoff in enumerate(cutoffs):
            ticks = mi02.first_alarms(scores[arm], cutoff)
            alarms[arm, :, low - first:high - first] = ticks.reshape(len(VARIANTS), -1)
        signs = np.repeat(mi02.SIGNS, high - low)
        valid = ~np.isnan(scores[0, :len(signs)]).any(axis=1)
        totals = totals + increment_totals(rows[:len(signs)][valid], signs[valid])
    return alarms, totals


def alternative_tables(alarms):
    """(partition per variant, paired contrasts with the signs averaged inside each base)."""
    values, outcomes, contrasts = mi02.endpoints(alarms), [], []
    for arm, name in enumerate(ARMS):
        for side, variant in enumerate(VARIANTS):
            counts = {key: int(mask.sum()) for key, mask in mi02.partition(alarms[arm, side]).items()}
            means = {f"mean_{key}": float(value[arm, side].mean()) for key, value in values.items()}
            outcomes.append(dict(arm=name, variant=variant, bases=alarms.shape[-1], **counts, **means))
    for labels, weights in CONTRASTS:
        vector = np.array([weights.get(name, 0) for name in ARMS])
        for endpoint, value in values.items():
            change = vector @ value[:, :2].mean(axis=1)
            contrasts.append(dict(labels, alpha=ALPHA, endpoint=endpoint, **mi02.paired_mean(change)))
    return outcomes, contrasts


def twin_tables(alarms):
    """(useful 2x2 counts and timing per sign, sign-averaged paired changes) of changed paths minus their twins."""
    counts, changes = [], []
    for arm, name in enumerate(ARMS):
        twin = alarms[arm, 2]
        for side, variant in enumerate(VARIANTS[:2]):
            valid = ~(np.isnan(alarms[arm, side]) | np.isnan(twin))
            pair = alarms[arm, side][valid], twin[valid]
            hit, kept = (mi02.partition(ticks)["useful"] for ticks in pair)
            moved = pair[0][hit & kept] - pair[1][hit & kept]
            gained, lost = int((hit & ~kept).sum()), int((~hit & kept).sum())
            counts.append(dict(
                arm=name, variant=variant, bases=len(valid), invalid=int((~valid).sum()), both_useful=len(moved),
                changed_only=gained, twin_only=lost, neither=int((~hit & ~kept).sum()), net_useful=gained - lost,
                both_earlier=int((moved < 0).sum()), both_same=int((moved == 0).sum()),
                both_later=int((moved > 0).sum()), mean_both_change=float(moved.mean()) if len(moved) else math.nan))
        for endpoint, value in mi02.endpoints(alarms[arm]).items():
            change = value[:2].mean(axis=0) - value[2]
            changes.append(dict(arm=name, alpha=ALPHA, endpoint=endpoint, **mi02.paired_mean(change)))
    return counts, changes


def write_design(output, tier):
    """Freeze tier, seeds, factorial, clock and code digests before the first final draw."""
    sources = dict(adapter=__file__, reference=mi02.__file__, kernel=kernel.__file__)
    record = dict(
        schema="MI02_CROSS_V1", tier=tier, counts=dict(zip(("CAL", "HOLD", "ALT"), mi02.TIERS[tier])),
        batch=mi02.BATCH, factors=FACTORS, arms=ARMS, contrasts=[labels for labels, _ in CONTRASTS], notes=NOTES,
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, reference_root=mi02.SEED_ROOT, world=WORLD, calibration_draw=DRAW,
            spawn_key="(world, role code, calibration draw, base)", role_codes=mi02.ROLE_CODES,
            bases="0 to count-1 in every final role", training_draw="NONE", initialization="NONE"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=mi02.HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            shift=mi02.SHIFT),
        score=dict(windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP), alpha=ALPHA, endpoint="L64",
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, sparse_below=mi02.SPARSE), deff=mi02.DEFF,
        alternative_interval="Pointwise 95% paired t interval on sign-averaged bases", numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in sources.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def final(output, tier):
    """Freeze the design, calibrate every arm once, then score HOLD and ALT at the saved cutoffs."""
    write_design(output, tier)
    cal, hold, alt = mi02.TIERS[tier]
    clock = [time.perf_counter()]
    cutoffs, table = calibrate(null_maxima("CAL", 0, cal))
    mi02.save(output, "CALIBRATION", table)
    clock.append(time.perf_counter())
    risks, contrasts = hold_tables(null_maxima("HOLD", 0, hold), cutoffs)
    mi02.save(output, "HOLD_RISK", risks)
    mi02.save(output, "HOLD_CONTRASTS", contrasts)
    clock.append(time.perf_counter())
    alarms, totals = alternative("ALT", 0, alt, cutoffs)
    names = "ALT_PARTITION", "ALT_CONTRASTS", "ALT_TWIN_COUNTS", "ALT_TWIN_CHANGES", "ALT_INCREMENTS"
    for name, table in zip(names, (*alternative_tables(alarms), *twin_tables(alarms), increment_table(totals))):
        mi02.save(output, name, table)
    clock.append(time.perf_counter())
    stages = zip(("CAL", "HOLD", "ALT"), (cal, hold, alt), np.diff(clock))
    mi02.save(output, "STAGE_COST", [dict(role=role, bases=n, seconds=seconds) for role, n, seconds in stages])


def pilot(output, bases):
    """Time the exact implementation on the excluded PILOT role; every score is discarded unread."""
    begun = time.perf_counter()
    null_maxima("PILOT", 0, bases)
    middle = time.perf_counter()
    alternative("PILOT", bases, 2 * bases, np.zeros(len(ARMS)))
    null, changed = (middle - begun) / bases, (time.perf_counter() - middle) / bases
    mi02.save(output, "PILOT_COST", [
        dict(stage="NULL_BASE", bases=bases, seconds_per_base=null),
        dict(stage="ALT_BASE_SIGNS_TWIN_AND_TERMS", bases=bases, seconds_per_base=changed)])
    mi02.save(output, "PILOT_TIERS", [
        dict(tier=tier, cal=cal, hold=hold, alt=alt, projected_seconds=(cal + hold) * null + alt * changed)
        for tier, (cal, hold, alt) in mi02.TIERS.items()])


def main(argv=None):
    """Command-line entry point with a timing-only pilot and a final run of one fixed tier."""
    parser = argparse.ArgumentParser(description="MI02 synthetic cross of width, metric and gain.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on its own role")
    timing.add_argument("--bases", type=int, default=mi02.BATCH, help="null bases and changed bases to time")
    scored = modes.add_parser("final", help="calibrate and score the final roles once")
    scored.add_argument("--tier", choices=tuple(mi02.TIERS), required=True, help="count tier chosen after the pilot")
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
