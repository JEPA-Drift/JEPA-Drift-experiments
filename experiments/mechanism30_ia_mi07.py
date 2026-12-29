"""MI07 calibration variability: one fixed width-8 LR-JS score, two CAL draws, common HOLD and ALT bases."""
import argparse
import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.stats import beta, betabinom

from experiments import mechanism30_ia_mi02 as reference
from experiments import pca_info_online as intervals
from experiments.mechanism30_ia_mi02 import save
from jepadrift.monitors import bridge_scores as kernel

SEED_ROOT, WORLD, WIDTH, ALPHA = 202612293007, 0, 8, 0.05
STREAMS = dict(CAL_A=(1, 0), CAL_B=(1, 1), HOLD=(2, 0), ALT=(3, 0))
COUNTS = dict(CAL_A=2048, CAL_B=2048, HOLD=4096, ALT=256)
CALIBRATIONS = ("CAL_A", "CAL_B")
PURPOSES = dict(
    CAL_A="cutoff A only", CAL_B="cutoff B only", HOLD="null risk of both frozen cutoffs",
    ALT="paired endpoint loss of both frozen cutoffs")
THEORY_SIZES = (512, 2048, 8192, 16384)
PROBABILITIES = (0.025, 0.05, 0.5, 0.95, 0.975)
NOTES = dict(
    rank="k = floor(alpha (n + 1)); cutoff = ascending 1-based rank n + 1 - k; strict >; k = 0 gives infinity",
    law="Beta(k, n + 1 - k) is a reference for independent continuous maxima and one stratum, over redrawn CAL",
    ties="Ties at the cutoff do not alarm: k / (n + 1) stays an upper bound and risk can fall below the Beta law",
    atom="A Page maximum can be exactly zero; CALIBRATION reports zero maxima and ties at the cutoff",
    conditioning="HOLD and ALT intervals are conditional on the fixed score and both realized cutoffs",
    replication="A and B share every HOLD and ALT base: threshold sensitivity, not independent replications",
    nesting="One score with two cutoffs gives nested alarms, so at most one of a_only and b_only is positive",
    tango="Asymptotic Tango score intervals, pointwise; sparse or one-sided discordance weakens the approximation",
    draws="Two CAL draws illustrate the spread and cannot estimate its distribution",
    loss="L64 is T - 80 for a useful alarm and 64 otherwise; not a conditional delay or a run length",
    scope="Synthetic N(0, I_8) ticks, known centre 0 and scale 1, width-8 diagonal LR-JS; no market data",
    deferred="TRAIN size 256, 769, 4096 and sample versus shrinkage covariance: DEFERRED, UNMEASURED")


def generator(role, base):
    """Isolated PCG64 stream of one base in one role of the MI07 namespace."""
    code, draw_index = STREAMS[role]
    sequence = np.random.SeedSequence(SEED_ROOT, spawn_key=(WORLD, code, draw_index, base))
    return np.random.Generator(np.random.PCG64(sequence))


def draw(role, first, stop):
    """(bases, 180, 8) standard normal ticks."""
    shape = reference.HORIZON, WIDTH
    return np.stack([generator(role, base).standard_normal(shape) for base in range(first, stop)])


def null_maxima(role, bases):
    """Whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    parts = [reference.score_paths(draw(role, *pair)).max(axis=1) for pair in reference.batches(0, bases)]
    return np.concatenate(parts)


def order_count(n, alpha):
    """k = floor(alpha (n + 1)) in exact decimal arithmetic."""
    return math.floor(Fraction(str(alpha)) * (n + 1))


def law_row(rule, n, k):
    """Cutoff-risk law over redrawn CAL for independent continuous maxima; identically zero when k is zero."""
    law = beta(k, n + 1 - k) if k else None
    quantiles = law.ppf(PROBABILITIES) if k else np.zeros(len(PROBABILITIES))
    deviation = float(law.std()) if k else 0.0
    return dict(
        rule=rule, n=n, k=k, rank=n + 1 - k, cutoff="ORDER_STATISTIC" if k else "PLUS_INFINITY",
        status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL",
        law=f"Beta({k},{n + 1 - k})" if k else "POINT_MASS_AT_ZERO", marginal_bound=k / (n + 1),
        **{f"risk_q{1000 * level:03.0f}": float(value) for level, value in zip(PROBABILITIES, quantiles)},
        risk_sd=deviation, two_draw_difference_sd=math.sqrt(2.0) * deviation)


def theory_table():
    """Standard rule at the four requested sizes and at three, then the strict maximum of three."""
    rows = [law_row("STANDARD_ALPHA_0.05", n, order_count(n, ALPHA)) for n in (*THEORY_SIZES, 3)]
    return [*rows, law_row("STRICT_MAXIMUM_OF_THREE", 3, 1)]


def calibrate(draws):
    """(cutoffs, table) with one cutoff per CAL draw."""
    cutoffs, table = [], []
    for name, maxima in zip(CALIBRATIONS, draws):
        cutoff, k = reference.strict_cutoff(maxima, ALPHA)
        cutoffs.append(cutoff)
        table.append(dict(
            calibration=name, alpha=ALPHA, n_cal=len(maxima), k=k, rank=len(maxima) + 1 - k, cutoff=cutoff,
            marginal_bound=k / (len(maxima) + 1), tied_at_cutoff=int((maxima == cutoff).sum()),
            zero_maxima=int((maxima == 0.0).sum())))
    return cutoffs, table


def hold_tables(maxima, cutoffs, n_cal):
    """(risk at each frozen cutoff, paired A minus B contrast) on the same HOLD paths."""
    k = order_count(n_cal, ALPHA)
    law, alarmed, risks = law_row("STANDARD", n_cal, k), [], []
    for name, cutoff in zip(CALIBRATIONS, cutoffs):
        column = np.where(np.isnan(maxima), np.nan, maxima > cutoff)
        alarmed.append(column)
        valid = column[~np.isnan(column)]
        count, n = int(valid.sum()), len(valid)
        low, high = intervals.cp_bounds(count, n, 0.025)
        counts = betabinom.ppf((0.025, 0.975), n, k, n_cal + 1 - k)
        risks.append(dict(
            calibration=name, cutoff=cutoff, n=n, invalid=len(column) - n, alarmed=count, nominal=ALPHA,
            marginal_bound=law["marginal_bound"], attained_risk=count / n, attained_minus_nominal=count / n - ALPHA,
            fixed_cutoff_low95=low, fixed_cutoff_high95=high, beta_low95=law["risk_q025"],
            beta_high95=law["risk_q975"], hold_estimate_low95=counts[0] / n, hold_estimate_high95=counts[1] / n,
            deff=reference.DEFF))
    contrast = dict(
        a="CAL_A", b="CAL_B", alpha=ALPHA, cutoff_difference=cutoffs[0] - cutoffs[1],
        **reference.risk_contrast(*alarmed), two_draw_difference_sd=law["two_draw_difference_sd"],
        deff=reference.DEFF)
    return risks, [contrast]


def alternative_alarms(bases, cutoffs):
    """(cutoffs, signs, bases) first alarms from one scoring of each sign-paired ALT path."""
    parts, signs = [], len(reference.SIGNS)
    for low, high in reference.batches(0, bases):
        rows = reference.signed_copies(draw("ALT", low, high)).reshape(-1, reference.HORIZON, WIDTH)
        scores = reference.score_paths(rows)
        parts.append(np.stack([reference.first_alarms(scores, cutoff).reshape(signs, -1) for cutoff in cutoffs]))
    return np.concatenate(parts, axis=-1)


def loss_tables(alarms):
    """(complete partition per cutoff and sign, A minus B sensitivity with signs averaged within base)."""
    outcomes, sensitivity, values = [], [], reference.endpoints(alarms)
    for row, name in enumerate(CALIBRATIONS):
        for side, sign in enumerate(reference.SIGNS):
            counts = {key: int(mask.sum()) for key, mask in reference.partition(alarms[row, side]).items()}
            means = {f"mean_{key}": float(value[row, side].mean()) for key, value in values.items()}
            outcomes.append(dict(calibration=name, sign=sign, bases=alarms.shape[-1], **counts, **means))
    for endpoint, value in values.items():
        change = (value[0] - value[1]).mean(axis=0)
        lower, higher = int((change < 0.0).sum()), int((change > 0.0).sum())
        equal = int((change == 0.0).sum())
        sensitivity.append(dict(
            a="CAL_A", b="CAL_B", alpha=ALPHA, endpoint=endpoint, mean_a=float(value[0].mean()),
            mean_b=float(value[1].mean()), a_lower=lower, a_higher=higher, equal=equal,
            invalid=len(change) - lower - higher - equal, **reference.paired_mean(change),
            discordance="NONE" if lower + higher == 0 else "SPARSE" if lower + higher < reference.SPARSE else "OK"))
    return outcomes, sensitivity


def lineage(counts):
    """Frozen role streams in opening order."""
    return [dict(
        order=order, role=role, world=WORLD, role_code=code, draw=draw_index, first_base=0, bases=counts[role],
        seed_root=SEED_ROOT, training_draw="NONE", initialization="NONE", purpose=PURPOSES[role])
        for order, (role, (code, draw_index)) in enumerate(STREAMS.items(), 1)]


def write_design(output, counts):
    """Freeze roles, clock, score, endpoints and code digests before the first draw."""
    modules = dict(adapter=__file__, reference=reference.__file__, intervals=intervals.__file__, kernel=kernel.__file__)
    record = dict(
        schema="MI07_CALIBRATION_SPREAD_V1", alpha=ALPHA, counts=counts, roles=lineage(counts), notes=NOTES,
        seeds=dict(generator="PCG64", root=SEED_ROOT, spawn_key="(world, role code, draw, base)"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=reference.HORIZON, onset=reference.ONSET,
            duration=reference.DURATION, shift=reference.SHIFT),
        score=dict(
            width=WIDTH, metric="diagonal", windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP),
        primary=dict(contrast=CALIBRATIONS, endpoint="L64"), equivalence_margin=reference.MARGIN,
        deff=reference.DEFF, loss_interval="Pointwise 95% paired t interval on sign-averaged bases",
        numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in modules.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def run(output, counts):
    """Freeze the design, set both cutoffs, then score HOLD and ALT once each."""
    write_design(output, counts)
    save(output, "ROLE_LINEAGE", lineage(counts))
    save(output, "THEORY", theory_table())
    cutoffs, table = calibrate([null_maxima(name, counts[name]) for name in CALIBRATIONS])
    save(output, "CALIBRATION", table)
    risks, contrast = hold_tables(null_maxima("HOLD", counts["HOLD"]), cutoffs, counts["CAL_A"])
    save(output, "HOLD_RISK", risks)
    save(output, "HOLD_CONTRAST", contrast)
    outcomes, sensitivity = loss_tables(alternative_alarms(counts["ALT"], cutoffs))
    save(output, "ALT_PARTITION", outcomes)
    save(output, "ALT_SENSITIVITY", sensitivity)


def main(argv=None):
    """Single bounded run at the frozen counts."""
    parser = argparse.ArgumentParser(description="MI07 calibration variability of one fixed width-8 LR-JS score.")
    parser.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    output = parser.parse_args(argv).output
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    run(output, COUNTS)


if __name__ == "__main__":
    main()
