"""MI02/MI07 known-centre covariance ablation: static precisions of nested TRAIN fits on shared evaluation bases."""
import argparse
import hashlib
import json
import math
import time
from itertools import combinations, product
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as mi02
from experiments import pca_info_online as intervals
from jepadrift.monitors import bridge_scores as kernel

PARENT = "b3741ab30f8c358fdcae0f07ab7ae3230eedd067"
SEED_ROOT, WORLD, DRAW = 202612293207, 0, 0
ROLE_CODES = dict(mi02.ROLE_CODES, TRAIN=5, PILOT_TRAIN=6)
ALPHA, WIDTHS, WIDE_LOSS = mi02.PRIMARY_ALPHA, (8, 20), 125.0
TRAIN_SIZES, TRAIN_DRAWS, LEAD_FIT, NO_FIT = (256, 769, 4096), 8, (0, 769), (-1, 0)
SCHEDULE = tuple(sorted(product(range(TRAIN_DRAWS), TRAIN_SIZES), key=lambda fit: fit != LEAD_FIT))
FITTED = ("LEDOIT_WOLF", "EMPIRICAL")
COVARIANCES = (*FITTED, "ORACLE", "ADAPTIVE")
TIERS = dict(PREFERRED=(16384, 16384, 1024), INTERMEDIATE=(8192, 8192, 512), REDUCED=(2048, 4096, 256))
NOTES = dict(
    law="Synthetic independent N(0, I_26) ticks with known centre 0; raw shift +/- 0.5 on coordinate 1, not rotated",
    arms="LEDOIT_WOLF, EMPIRICAL and ORACLE use one static precision in gain, norm and score; ADAPTIVE is the "
         "unchanged past-64 diagonal kernel and differs from them in more than the covariance estimate",
    fit="TRAIN only, uncentred: X'X/n, or Ledoit-Wolf towards (trace/p) I; sizes are prefixes of one draw",
    sentinel="train_draw -1 and train_size 0 mark arms or contrasts without a TRAIN fit",
    sharing="All arms and fits share CAL, HOLD and ALT bases; each fit and arm has its own cutoff",
    spread="within_fit_se is evaluation sampling error at fixed fit and cutoff; between_fit_sd is the observed "
           "spread over TRAIN draws on one shared CAL, HOLD and ALT draw, not a pure variance component",
    sizes="Nested sizes and shared bases are dependent; spread rows are descriptive and carry no interval",
    calibration="The Beta range describes redrawing CAL for one arm with continuous maxima, not redrawing TRAIN",
    risk_interval="Asymptotic Tango score intervals, pointwise and exploratory, conditional on the fit and CAL draw",
    loss="L64 and L125 equal T-80 for a useful alarm and 64 or 125 otherwise; neither is a conditional delay",
    omitted="Differences of differences, other alphas, centre estimation, rotated bases, correlated laws and "
            "HOLD or CAL redraws: UNMEASURED")


def arm_name(width, covariance, fit):
    """Arm label; the fit is dropped for the two covariances that use no TRAIN row."""
    return f"PCA{width}_{covariance}" + ("_N{1}_D{0}".format(*fit) if covariance in FITTED else "")


def arm_design():
    """Arms by width: ADAPTIVE, ORACLE, then both estimators at every scheduled fit."""
    cells = [("ADAPTIVE", NO_FIT), ("ORACLE", NO_FIT), *((name, fit) for fit in SCHEDULE for name in FITTED)]
    return {
        arm_name(width, covariance, fit): dict(
            width=width, covariance=covariance, train_draw=fit[0], train_size=fit[1])
        for width in WIDTHS for covariance, fit in cells}


def contrast_design():
    """[(labels, arm A, arm B)]: width 20 minus 8 per covariance, then covariance pairs per width, at equal fits."""
    pairs = [("WIDTH", name, "PCA20-PCA8", (20, name), (8, name)) for name in COVARIANCES]
    pairs += [
        ("COVARIANCE", f"PCA{width}", f"{one}-{two}", (width, one), (width, two))
        for width in WIDTHS for one, two in combinations(COVARIANCES, 2)]
    return [
        (dict(effect=effect, held=held, pair=pair, train_draw=fit[0], train_size=fit[1]),
         arm_name(*one, fit), arm_name(*two, fit))
        for effect, held, pair, one, two in pairs for fit in (SCHEDULE if one[1] in FITTED else (NO_FIT,))]


ARMS, CONTRASTS = arm_design(), contrast_design()


def generator(role, index, base):
    """Isolated PCG64 stream of one base, or of one TRAIN draw at base 0, in this module's namespace."""
    key = WORLD, ROLE_CODES[role], index, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def draw(role, first, stop):
    """(bases, 180, 26) standard normal ticks shared by every arm and fit."""
    shape = mi02.HORIZON, mi02.DIMENSION
    return np.stack([generator(role, DRAW, base).standard_normal(shape) for base in range(first, stop)])


def known_centre_covariance(rows, covariance):
    """(sigma, shrinkage) about centre 0: X'X/n, or Ledoit-Wolf (2004) towards its scaled identity."""
    n, width = rows.shape
    second = rows.T @ rows / n
    if covariance == "EMPIRICAL":
        return second, 0.0
    target = np.trace(second) / width * np.eye(width)
    distance = np.sum((second - target) ** 2)
    noise = (np.mean(np.sum(rows ** 2, axis=1) ** 2) - np.sum(second ** 2)) / n
    share = float(min(max(noise, 0.0), distance) / distance) if distance > 0.0 else 0.0
    return (1.0 - share) * second + share * target, share


def invert(sigma):
    """(precision, ascending eigenvalues, status); a numerically singular matrix gets NaN, never a pseudo-inverse."""
    width, status = len(sigma), "SINGULAR"
    precision, eigenvalues = np.full((width, width), np.nan), np.full(width, np.nan)
    try:
        eigenvalues = np.linalg.eigvalsh(sigma)
        if eigenvalues[0] > width * np.finfo(float).eps * eigenvalues[-1]:
            inverse = np.linalg.solve(sigma, np.eye(width))
            precision, status = (inverse + inverse.T) / 2.0, "OK"
    except np.linalg.LinAlgError:
        status = "SOLVER_ERROR"
    return precision, eigenvalues, status


def fit_precisions(role):
    """({width: precisions, oracle identity first}, fit table, eigenvalue table) from TRAIN rows only."""
    shape = max(TRAIN_SIZES), mi02.DIMENSION
    training = [generator(role, index, 0).standard_normal(shape) for index in range(TRAIN_DRAWS)]
    precisions, fits, spectrum = {width: [np.eye(width)] for width in WIDTHS}, [], []
    for name, arm in ARMS.items():
        if arm["covariance"] not in FITTED:
            continue
        rows = training[arm["train_draw"]][:arm["train_size"], :arm["width"]]
        sigma, share = known_centre_covariance(rows, arm["covariance"])
        precision, eigenvalues, status = invert(sigma)
        precisions[arm["width"]].append(precision)
        fits.append(dict(
            arm=name, **arm, status=status, shrinkage=share, mean_variance=float(np.trace(sigma) / len(sigma)),
            eigenvalue_min=float(eigenvalues[0]), eigenvalue_max=float(eigenvalues[-1]),
            condition=float(eigenvalues[-1] / eigenvalues[0]) if status == "OK" else math.nan,
            precision_sha256=hashlib.sha256(precision.tobytes()).hexdigest()))
        spectrum += [dict(arm=name, order=order, eigenvalue=float(v)) for order, v in enumerate(eigenvalues, 1)]
    return {width: np.stack(block) for width, block in precisions.items()}, fits, spectrum


def static_scores(rows, precisions):
    """(precisions, paths, ticks) scores of the kernel recursion with a static tilt; NaN for an invalid path."""
    paths, ticks, width = rows.shape
    arms, windows, joined = len(precisions), len(kernel.WINDOWS), np.concatenate(precisions, axis=1)
    scores, capital = np.full((arms, paths, ticks), -np.inf), np.zeros((paths, arms * windows))
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            if not np.isfinite(rows).all():
                raise FloatingPointError("nonfinite rows")
            for tick in range(kernel.MEMORY, ticks):
                spans = [rows[:, max(0, tick - window):tick] for window in kernel.WINDOWS]
                means = np.stack([span.mean(axis=1) for span in spans], axis=1)
                tilt = (means.reshape(-1, width) @ joined).reshape(paths, windows, arms, width)
                tilt = tilt.transpose(0, 2, 1, 3).reshape(paths, -1, width)
                counts = np.tile(np.minimum(tick, kernel.WINDOWS), arms)[:, None]
                steps = kernel._increments(rows[:, tick], np.tile(means, (1, arms, 1)), tilt, counts)
                capital = np.maximum(0.0, capital + steps)
                scores[:, :, tick] = capital.reshape(paths, arms, windows).max(axis=2).T
    except FloatingPointError:
        if paths == 1:
            return np.full_like(scores, np.nan)
        return np.concatenate([static_scores(row[None], precisions) for row in rows], axis=1)
    return scores


def score_paths(rows, precisions):
    """(arms, paths, ticks) scores in ARMS order; a path invalid in one arm is invalid in all."""
    blocks = []
    for width in WIDTHS:
        blocks += [mi02.score_paths(rows[..., :width])[None], static_scores(rows[..., :width], precisions[width])]
    scores = np.concatenate(blocks)
    scores[:, np.isnan(scores).any(axis=(0, 2))] = np.nan
    return scores


def null_maxima(role, first, stop, precisions):
    """(bases, arms) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    spans = mi02.batches(first, stop)
    return np.concatenate([score_paths(draw(role, *span), precisions).max(axis=2).T for span in spans])


def calibrate(maxima):
    """(cutoff per arm, table) from the strict joint rank of each fitted arm on the shared CAL bases."""
    table, n = [], len(maxima)
    for (name, arm), column in zip(ARMS.items(), maxima.T):
        cutoff, k = mi02.strict_cutoff(column, ALPHA)
        low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (math.nan, math.nan)
        table.append(dict(
            arm=name, **arm, alpha=ALPHA, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff,
            status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", marginal_bound=k / (n + 1),
            recalibration_beta_low=low, recalibration_beta_high=high, tied_at_cutoff=int((column == cutoff).sum())))
    return np.array([row["cutoff"] for row in table]), table


def hold_tables(maxima, cutoffs):
    """(attained risk per arm, paired risk contrasts) at the frozen cutoffs."""
    alarmed = dict(zip(ARMS, np.where(np.isnan(maxima), np.nan, maxima > cutoffs).T))
    risks, contrasts = [], []
    for name, column in alarmed.items():
        valid = column[~np.isnan(column)]
        count, n = int(valid.sum()), len(valid)
        low, high = intervals.cp_bounds(count, n, 0.025)
        risks.append(dict(
            arm=name, **ARMS[name], alpha=ALPHA, n=n, invalid=len(column) - n, alarmed=count,
            attained_risk=count / n, attained_minus_nominal=count / n - ALPHA,
            standard_error=math.sqrt(count * (n - count) / n ** 3), fixed_cutoff_low95=low, fixed_cutoff_high95=high))
    for labels, one, two in CONTRASTS:
        row = mi02.risk_contrast(alarmed[one], alarmed[two])
        moved = row["a_only"] + row["b_only"]
        error = math.sqrt(moved / row["n"] - row["difference"] ** 2) / math.sqrt(row["n"])
        contrasts.append(dict(labels, arm_a=one, arm_b=two, alpha=ALPHA, **row, standard_error=error))
    return risks, contrasts


def alternative(role, first, stop, precisions, cutoffs):
    """(arms, signs, bases) first alarms of the sign-paired changed paths."""
    parts = []
    for low, high in mi02.batches(first, stop):
        rows = mi02.signed_copies(draw(role, low, high)).reshape(-1, mi02.HORIZON, mi02.DIMENSION)
        alarms = [mi02.first_alarms(*pair) for pair in zip(score_paths(rows, precisions), cutoffs)]
        parts.append(np.reshape(alarms, (len(ARMS), len(mi02.SIGNS), -1)))
    return np.concatenate(parts, axis=-1)


def endpoints(alarms):
    """L64, L125 and useful indicators, NaN for an invalid path."""
    values = mi02.endpoints(alarms)
    return dict(values, L125=values["L64"] + (WIDE_LOSS - mi02.LOSS_CAP) * (1.0 - values["USEFUL"]))


def alternative_tables(alarms):
    """(partition per arm and sign, paired contrasts with the signs averaged inside each base)."""
    values, outcomes, contrasts = endpoints(alarms), [], []
    for row, (name, arm) in enumerate(ARMS.items()):
        for side, sign in enumerate(mi02.SIGNS):
            counts = {key: int(mask.sum()) for key, mask in mi02.partition(alarms[row, side]).items()}
            means = {f"mean_{key}": float(value[row, side].mean()) for key, value in values.items()}
            outcomes.append(dict(arm=name, **arm, alpha=ALPHA, sign=sign, bases=alarms.shape[-1], **counts, **means))
    position = {name: row for row, name in enumerate(ARMS)}
    for labels, one, two in CONTRASTS:
        for endpoint, value in values.items():
            change = (value[position[one]] - value[position[two]]).mean(axis=0)
            contrasts.append(dict(
                labels, arm_a=one, arm_b=two, alpha=ALPHA, endpoint=endpoint, **mi02.paired_mean(change)))
    return outcomes, contrasts


def spread_table(rows, keys, value):
    """Within-fit error and between-draw spread of one estimate at each TRAIN size, for fitted arms only."""
    frame, table = pd.DataFrame(rows), []
    for labels, block in frame[frame["train_size"] > 0].groupby(keys, sort=False):
        estimates, errors = block[value].to_numpy(), block["standard_error"].to_numpy()
        table.append(dict(
            zip(keys, labels), estimate=value, train_draws=len(block), mean=float(np.mean(estimates)),
            within_fit_se_rms=float(np.sqrt(np.mean(errors ** 2))), between_fit_sd=float(np.std(estimates, ddof=1)),
            minimum=float(np.min(estimates)), maximum=float(np.max(estimates))))
    return table


def digest(path):
    """SHA256 of one file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, record):
    """Write one new JSON record."""
    with open(path, "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def write_design(output, tier):
    """Freeze tier, parent, schedule, seeds, estimands and code digests before the first final draw."""
    modules = dict(adapter=__file__, reference=mi02.__file__, intervals=intervals.__file__, kernel=kernel.__file__)
    write_json(output / "DESIGN.json", dict(
        schema="MI02_MI07_COVARIANCE_V1", parent=PARENT, tier=tier, batch=mi02.BATCH, notes=NOTES,
        counts=dict(zip(("CAL", "HOLD", "ALT"), TIERS[tier])), strata=["N(0, I_26)"],
        arms=ARMS, contrasts=[dict(labels, arm_a=one, arm_b=two) for labels, one, two in CONTRASTS],
        training=dict(sizes=TRAIN_SIZES, draws=TRAIN_DRAWS, schedule=SCHEDULE, nested="first n rows of one draw"),
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, world=WORLD, role_codes=ROLE_CODES,
            spawn_key="(world, role code, draw, base)", evaluation_draw=DRAW, initialization="NONE",
            bases="0 to count-1 in every final role; base 0 of draws 0 to 7 in TRAIN"),
        excluded_roles=["PILOT", "PILOT_TRAIN"],
        clock=dict(
            first_score=kernel.SCORE_START, horizon=mi02.HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            shift=mi02.SHIFT),
        score=dict(windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP), alpha=ALPHA,
        primary=dict(effect="WIDTH", pair="PCA20-PCA8", fit=LEAD_FIT, endpoint="L64", covariances=COVARIANCES),
        losses=dict(L64=mi02.LOSS_CAP, L125=WIDE_LOSS), deff=mi02.DEFF,
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, sparse_below=mi02.SPARSE),
        alternative_interval="Pointwise 95% paired t interval on sign-averaged bases", numpy=np.__version__,
        sha256={name: digest(path) for name, path in modules.items()}))


def final(output, tier):
    """Freeze the design, fit on TRAIN, calibrate every fit and arm, then score HOLD and ALT once."""
    write_design(output, tier)
    cal, hold, alt = TIERS[tier]
    clock = [time.perf_counter()]
    precisions, fits, spectrum = fit_precisions("TRAIN")
    mi02.save(output, "FITS", fits)
    mi02.save(output, "EIGENVALUES", spectrum)
    if any(row["status"] != "OK" for row in fits):
        raise RuntimeError("TRAIN_SOLVER_FAILURE")
    clock.append(time.perf_counter())
    cutoffs, table = calibrate(null_maxima("CAL", 0, cal, precisions))
    mi02.save(output, "CALIBRATION", table)
    clock.append(time.perf_counter())
    risks, contrasts = hold_tables(null_maxima("HOLD", 0, hold, precisions), cutoffs)
    mi02.save(output, "HOLD_RISK", risks)
    mi02.save(output, "HOLD_CONTRASTS", contrasts)
    groups = ["effect", "held", "pair", "train_size"]
    mi02.save(output, "HOLD_RISK_SPREAD", spread_table(risks, ["width", "covariance", "train_size"], "attained_risk"))
    mi02.save(output, "HOLD_CONTRAST_SPREAD", spread_table(contrasts, groups, "difference"))
    clock.append(time.perf_counter())
    outcomes, contrasts = alternative_tables(alternative("ALT", 0, alt, precisions, cutoffs))
    mi02.save(output, "ALT_PARTITION", outcomes)
    mi02.save(output, "ALT_CONTRASTS", contrasts)
    mi02.save(output, "ALT_CONTRAST_SPREAD", spread_table(contrasts, [*groups, "endpoint"], "mean_difference"))
    clock.append(time.perf_counter())
    stages = zip(("TRAIN", "CAL", "HOLD", "ALT"), (TRAIN_DRAWS, cal, hold, alt), np.diff(clock))
    mi02.save(output, "STAGE_COST", [dict(role=role, bases=n, seconds=seconds) for role, n, seconds in stages])
    files = [path for path in sorted(output.iterdir()) if path.is_file()]
    write_json(output / "MANIFEST.json", {path.name: digest(path) for path in files})


def pilot(output, bases):
    """Time the exact implementation on the excluded pilot roles; every score and table is discarded unread."""
    clock = [time.perf_counter()]
    precisions = fit_precisions("PILOT_TRAIN")[0]
    clock.append(time.perf_counter())
    maxima = null_maxima("PILOT", 0, bases, precisions)
    clock.append(time.perf_counter())
    alarms = alternative("PILOT", bases, 2 * bases, precisions, np.zeros(len(ARMS)))
    clock.append(time.perf_counter())
    hold_tables(maxima, calibrate(maxima)[0])
    alternative_tables(alarms)
    clock.append(time.perf_counter())
    fitting, null, changed, tables = np.diff(clock)
    null, changed, fixed = null / bases, changed / bases, fitting + tables
    mi02.save(output, "PILOT_COST", [
        dict(stage="FIXED_FITS_AND_TABLES", units=1, seconds_per_unit=fixed),
        dict(stage="NULL_BASE_ALL_ARMS", units=bases, seconds_per_unit=null),
        dict(stage="ALT_BASE_BOTH_SIGNS_ALL_ARMS", units=bases, seconds_per_unit=changed)])
    mi02.save(output, "PILOT_TIERS", [
        dict(tier=tier, cal=cal, hold=hold, alt=alt, projected_seconds=fixed + (cal + hold) * null + alt * changed)
        for tier, (cal, hold, alt) in TIERS.items()])


def main(argv=None):
    """Command-line entry point with a timing-only pilot and a final run of one fixed tier."""
    parser = argparse.ArgumentParser(description="MI02/MI07 known-centre covariance ablation.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on the excluded roles")
    timing.add_argument("--bases", type=int, default=mi02.BATCH, help="null bases and changed bases to time")
    scored = modes.add_parser("final", help="fit, calibrate and score the final roles once")
    scored.add_argument("--tier", choices=tuple(TIERS), required=True, help="count tier chosen after the pilot")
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
