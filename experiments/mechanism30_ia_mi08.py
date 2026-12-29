"""MI08 scale comparator: one two-sided Page score under exact and past-only fitted predictable scales."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import beta, chi2

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi05 as mi05
from experiments.pca_info_online import cp_bounds

SEED_ROOT, WORLD, DRAW = 202612293008, 0, 0
ROLE_CODES = dict(FIT=1, CAL=2, HOLD=3, ALT=4)
STREAM_CODES = dict(INNOVATION=1, STATE=2)
COUNTS = dict(FIT=769, CAL=2048, HOLD=4096, ALT=256)
SCALES = np.array([1.0, 1.5])
ARMS = ("EXACT", "FITTED")
ALPHA, FIRST_SCORE = mi02.PRIMARY_ALPHA, 65
BET_WEIGHTS = 1.0 / SCALES
NOTES = dict(
    law="Synthetic: X_t = s(A_t) e_t, A_t fair and independent, e_t independent N(0, 1), known centre 0",
    access="Both arms read the same rows and the state revealed before each tick; neither is told sign or onset",
    change="Only the scale differs: exact (1, 1.5) or one frozen state-wise fit on an independent earlier sample",
    conditioning="HOLD and ALT results are conditional on one FIT draw and one CAL draw",
    risk_interval="Pointwise: Clopper-Pearson per arm, asymptotic Tango score for the pair; no joint claim",
    loss="L64 is T-80 for a useful alarm and 64 otherwise; it is not a conditional delay or a run length",
    martingale="Conditional mean one holds for single exact-LR factors; not for fitted factors, resets or maxima",
    unchanged="On HOLD the useful and late cells are chance references on the target clock, not detections")


def generator(role, stream, base):
    """Isolated PCG64 stream of one base, one role and one variable."""
    key = WORLD, ROLE_CODES[role], DRAW, base, STREAM_CODES[stream]
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def null_paths(role, bases, ticks=mi02.HORIZON):
    """((bases, ticks) rows, states): each state comes from its own stream and sets the scale of its tick."""
    states = np.stack([generator(role, "STATE", base).integers(2, size=ticks) for base in range(bases)])
    noise = np.stack([generator(role, "INNOVATION", base).standard_normal(ticks) for base in range(bases)])
    return SCALES[states] * noise, states


def changed_paths(rows):
    """(signs, bases, ticks) copies with the raw mean shift of each sign on ticks 81 to 144."""
    copies = np.repeat(rows[None], len(mi02.SIGNS), axis=0)
    for copy, sign in zip(copies, mi02.SIGNS):
        copy[:, mi02.CHANGED] += sign * mi02.SHIFT
    return copies


def fit_scales(rows, states):
    """(scales, counts) by state: root mean square about the known centre 0."""
    counts = np.bincount(states, minlength=len(SCALES))
    if not counts.all():
        raise RuntimeError("FIT_STATE_EMPTY")
    return np.sqrt(np.bincount(states, weights=rows ** 2, minlength=len(SCALES)) / counts), counts


def lr_steps(rows, scales, sign):
    """Gaussian log-likelihood-ratio increments of mean sign/2 against 0 at the stated conditional scales."""
    return (sign * mi02.SHIFT * rows - 0.5 * mi02.SHIFT ** 2) / scales ** 2


def page_scores(rows, states, table):
    """(paths, ticks) larger of two one-sided Page statistics started at tick 65, NaN rows for invalid paths."""
    steps = np.stack([lr_steps(rows, table[states], sign) for sign in mi02.SIGNS])
    capital, scores = np.zeros(steps.shape[:2]), np.full(rows.shape, -np.inf)
    for tick in range(FIRST_SCORE - 1, rows.shape[1]):
        capital = np.maximum(0.0, capital + steps[..., tick])
        scores[:, tick] = capital.max(axis=0)
    scores[~np.isfinite(rows).all(axis=1)] = np.nan
    return scores


def arm_scores(rows, states, tables):
    """(arms, paths, ticks) scores; the scale table is the only argument that differs between arms."""
    return np.stack([page_scores(rows, states, table) for table in tables])


def arm_alarms(rows, states, tables, cutoffs):
    """(arms, paths) first alarms at each arm's own frozen cutoff."""
    return np.stack([mi02.first_alarms(*pair) for pair in zip(arm_scores(rows, states, tables), cutoffs)])


def bounded_bet(rows, weights):
    """Nonnegative factor 1 + weight f(x) with the odd f clipping x to [-1, 1] and predictable |weight| <= 1."""
    if np.any(np.abs(weights) > 1.0):
        raise ValueError("BET_WEIGHT_EXCEEDS_ONE")
    return 1.0 + weights * np.clip(rows, -1.0, 1.0)


def lr_mean(true, used):
    """Conditional null mean of one Gaussian LR factor computed at scale used when the scale is true."""
    return math.exp(0.5 * (mi02.SHIFT / used) ** 2 * ((true / used) ** 2 - 1.0))


def analytic_table(tables):
    """Closed-form and quadrature conditional null means of the one-tick factors in each state."""
    nodes, weights = np.polynomial.hermite_e.hermegauss(80)
    weights, table = weights / weights.sum(), []
    for state, true in enumerate(SCALES):
        rows = true * nodes
        factors = [
            (f"LR_{arm}", used[state], lr_mean(true, used[state]), np.exp(lr_steps(rows, used[state], 1.0)))
            for arm, used in zip(ARMS, tables)]
        bet = bounded_bet(rows, BET_WEIGHTS[state])
        for name, parameter, closed, values in (*factors, ("BOUNDED_BET", BET_WEIGHTS[state], 1.0, bet)):
            table.append(dict(
                factor=name, state=state, true_scale=true, parameter=parameter, closed_form=closed,
                quadrature=float(weights @ values), status="DERIVED"))
    return table


def fit_table(fitted, counts):
    """Fitted scales, their variance ratios and the 95% sampling range of each ratio given its row count."""
    ratios = (fitted / SCALES) ** 2
    return [
        dict(
            state=state, rows=int(n), true_scale=SCALES[state], fitted_scale=fitted[state],
            variance_ratio=ratios[state], ratio_low95=chi2.ppf(0.025, n) / n, ratio_high95=chi2.ppf(0.975, n) / n,
            between_state_ratio=ratios[1] / ratios[0])
        for state, n in enumerate(counts)]


def calibrate(maxima):
    """((arms,) cutoffs, table) from the (arms, bases) whole-path maxima of common CAL bases."""
    cutoffs, table, n = [], [], maxima.shape[1]
    for arm, sample in zip(ARMS, maxima):
        cutoff, k = mi02.strict_cutoff(sample, ALPHA)
        low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (math.nan, math.nan)
        cutoffs.append(cutoff)
        table.append(dict(
            arm=arm, alpha=ALPHA, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff, marginal_bound=k / (n + 1),
            status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", recalibration_beta_low=low,
            recalibration_beta_high=high))
    return np.array(cutoffs), table


def partition_row(ticks):
    """Counts of the complete first-alarm partition."""
    return dict(paths=len(ticks), **{key: int(mask.sum()) for key, mask in mi02.partition(ticks).items()})


def hold_tables(alarms):
    """(risk and partition per arm, paired FITTED minus EXACT contrast) of (arms, bases) HOLD alarms."""
    alarmed, risks = np.where(np.isnan(alarms), np.nan, np.isfinite(alarms)), []
    for arm, ticks, column in zip(ARMS, alarms, alarmed):
        valid = column[~np.isnan(column)]
        count, n = int(valid.sum()), len(valid)
        low, high = cp_bounds(count, n, 0.025)
        risks.append(dict(
            arm=arm, alpha=ALPHA, n=n, alarmed=count, attained_risk=count / n, fixed_cutoff_low95=low,
            fixed_cutoff_high95=high, **partition_row(ticks)))
    contrast = dict(arm_a="FITTED", arm_b="EXACT", alpha=ALPHA, **mi02.risk_contrast(alarmed[1], alarmed[0]))
    return risks, [contrast]


def alternative_tables(alarms):
    """(partition per sign, sign-averaged estimates, paired contrasts) of (arms, signs, bases) ALT alarms."""
    outcomes = [
        dict(arm=arm, sign=sign, **partition_row(ticks))
        for arm, block in zip(ARMS, alarms) for sign, ticks in zip(mi02.SIGNS, block)]
    estimates, contrasts = [], []
    for endpoint, values in mi02.endpoints(alarms).items():
        means = values.mean(axis=1)
        estimates += [dict(arm=arm, endpoint=endpoint, **mi05.estimate(row)) for arm, row in zip(ARMS, means)]
        contrasts.append(dict(arm_a="FITTED", arm_b="EXACT", endpoint=endpoint, **mi02.paired_mean(means[1] - means[0])))
    return outcomes, estimates, contrasts


def write_design(output, counts):
    """Freeze counts, seeds, clock, law and code digests before the first draw."""
    sources = dict(adapter=__file__, reference=mi02.__file__, nuisance=mi05.__file__)
    record = dict(
        schema="MI08_SCALE_V1", counts=counts, fixed_default=counts == COUNTS, arms=ARMS, notes=NOTES,
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, world=WORLD, training_draw=DRAW, initialization="NONE",
            calibration_draw=DRAW, role_codes=ROLE_CODES, stream_codes=STREAM_CODES,
            spawn_key="(world, role code, draw, base, stream code)", bases="0 to count-1; FIT is base 0 only"),
        clock=dict(
            first_score=FIRST_SCORE, horizon=mi02.HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            shift=mi02.SHIFT, reset_at_onset="NONE"),
        law=dict(scales=SCALES.tolist(), state_probability=0.5), alpha=ALPHA, deff=mi02.DEFF,
        primary=dict(risk="HOLD FITTED minus EXACT", endpoint="L64"),
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, sparse_below=mi02.SPARSE), numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in sources.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def run(output, counts):
    """Freeze the design, fit, calibrate, then score HOLD and ALT once at the saved cutoffs."""
    write_design(output, counts)
    rows, states = null_paths("FIT", 1, counts["FIT"])
    fitted, sizes = fit_scales(rows[0], states[0])
    tables = np.stack([SCALES, fitted])
    mi02.save(output, "FIT", fit_table(fitted, sizes))
    mi02.save(output, "ANALYTIC", analytic_table(tables))
    cutoffs, table = calibrate(arm_scores(*null_paths("CAL", counts["CAL"]), tables).max(axis=2))
    mi02.save(output, "CALIBRATION", table)
    risks, contrasts = hold_tables(arm_alarms(*null_paths("HOLD", counts["HOLD"]), tables, cutoffs))
    mi02.save(output, "HOLD_RISK", risks)
    mi02.save(output, "HOLD_CONTRAST", contrasts)
    rows, states = null_paths("ALT", counts["ALT"])
    alarms = np.stack([arm_alarms(copy, states, tables, cutoffs) for copy in changed_paths(rows)], axis=1)
    for name, table in zip(("ALT_PARTITION", "ALT_ESTIMATES", "ALT_CONTRASTS"), alternative_tables(alarms)):
        mi02.save(output, name, table)


def main(argv=None):
    """Command-line entry point of the one fixed default run."""
    parser = argparse.ArgumentParser(description="MI08 synthetic contrast of exact and fitted predictable scales.")
    parser.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    output = parser.parse_args(argv).output
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    run(output, COUNTS)


if __name__ == "__main__":
    main()
