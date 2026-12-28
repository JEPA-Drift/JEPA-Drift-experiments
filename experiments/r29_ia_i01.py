"""R29-I01: the pinned identity, diagonal and full LR-JS scores under a noncommuting covariance stress.

Commands:
  python -m experiments.r29_ia_i01 dev --output DEV
  python -m experiments.r29_ia_i01 pilot --output PILOT --max-seconds CEILING --max-rss-mb CEILING
Rows: IID Gaussian K20 days. Sigma0 has unequal eigenvalues in a fixed dense basis. From day 126 the stress frame
follows Sigma1 = Sigma0^(1/2) C1 Sigma0^(1/2), where C1 has a unit diagonal and four correlated pairs.
Scores: the F28-I13 arms, unchanged: frozen FIT centre and scales, strictly lagged RMS, static map G0, C02 metrics.
Gate: both FITs must deliver a mostly off-diagonal change to the scored rows, else no final role is drawn.
Shift: two raw directions on days 126..189, plus orientation only, with one Gaussian KL for every direction and frame.
Limits: the FIT map whitens the reference law, so the commutator after the map is small by construction and the gate
reads off-diagonal content instead. Cutoffs are per FIT, frame and score, and attained risks are not matched.
"""
import os

for _var, _value in dict(
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_CBWR="COMPATIBLE").items():
    os.environ[_var] = _value

import argparse
import math
import platform
import sys
import time
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec28_ia_f28_i03 as i03
from experiments import dec28_ia_f28_i13 as i13
from experiments.audit_shape_runner import endpoint
from experiments.dec27_ia_c07_run import batches, no_check, write_json
from experiments.dec27_ia_c14_calibration_scope import ARMS, file_digest
from experiments.ia_day_design import K20, STRONG_J, CanonicalFit, Observed, read_only
from experiments.ia_day_large_dimension import Guard, ResourceLimit, peak_rss_mb
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import TRUTH_ACCESS
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, ONSET, day_counts
from experiments.pca_info_direction_transfer import FIT_DAYS, retained_kl
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

TASK = "R29-I01"
ROOT, DESIGN_SEED, NAMESPACE = 2026122829, 20261228291, 0x523239493031
FIT_IDS = (1, 2)
ROLES = MappingProxyType(dict(FIT=1, DEV_NULL=2, DEV_ALT=3, CAL=4, HOLD=5, ALT=6))
SIZES = MappingProxyType(dict(CAL=512, HOLD=1024, ALT=256))
LARGEST, SMALLEST, RHO, PAIRS = 4.0, 0.5, 0.65, ((0, 1), (2, 3), (4, 5), (6, 7))
REFERENCE, STRESS, INTERACTION = "REFERENCE", "NONCOMMUTING", "NONCOMMUTING_MINUS_REFERENCE"
FRAMES = (REFERENCE, STRESS)
DIRECTIONS = MappingProxyType(dict(LOW_VARIANCE=-1.0, HIGH_VARIANCE=1.0))
EPISODE, WINDOW, LAST_SHIFT_DAY = i13.EPISODE, i13.WINDOW, i13.LAST_SHIFT_DAY
GEOMETRY_BASES, MIN_SHARE, MIN_RELATIVE = 64, 0.75, 0.10
SCOPES = MappingProxyType({REFERENCE: (1, 0), STRESS: (0, 1), INTERACTION: (-1, 1)})
LOSS_125, LOSS_64, RECALL, PREALARM = "LOSS_125", "LOSS_64", "USEFUL_RECALL", "PREALARM"
FALSE_ALARM, NO_SHIFT = "FALSE_ALARM", "NO_SHIFT"
PRINCIPAL = (STRESS, "FULL_MINUS_DIAGONAL", LOSS_125)
GEOMETRY_FAILED = "STOPPED_DELIVERED_GEOMETRY_FAILED_BEFORE_ANY_FINAL_DRAW"
COMMUTATOR = "FROBENIUS NORM OF S0 S1 - S1 S0 OVER THE PRODUCT OF THE FROBENIUS NORMS OF S0 AND S1"
NOTICE = "CONDITIONAL ON THE FIT, THE DESIGN AND THE CAL CUTOFFS; COMMON NOMINAL RISK IS NOT MATCHED ATTAINED RISK"
INTERVAL = "NORMAL_95_OVER_INDEPENDENT_BASES_POINTWISE"


@dataclass(frozen=True, eq=False)
class Design:
    """Generator truth per frame: factors L with rows L z, covariances L L' and the raw (K,) shift of each direction."""
    factors: MappingProxyType
    sigmas: MappingProxyType
    shifts: MappingProxyType


def daily_kl(sigma, shift):
    """Exact Gaussian KL per day of a raw mean shift relative to the null with the same covariance."""
    return float(retained_kl(np.eye(K20), sigma, shift[:, None])[0])


def make_design():
    """The one frozen design; both directions are eigenvectors of C1 mapped to raw units by Sigma0^(1/2)."""
    normal = np.random.default_rng(np.random.SeedSequence([DESIGN_SEED, NAMESPACE])).standard_normal((K20, K20))
    vectors, _ = np.linalg.qr(normal)
    root = (vectors * np.sqrt(np.geomspace(LARGEST, SMALLEST, K20))) @ vectors.T
    correlation = np.eye(K20)
    for first, second in PAIRS:
        correlation[first, second] = correlation[second, first] = RHO
    factors = {REFERENCE: read_only(root), STRESS: read_only(root @ np.linalg.cholesky(correlation))}
    sigmas = {frame: read_only(factor @ factor.T) for frame, factor in factors.items()}
    shifts = {}
    for (frame, sigma), (direction, sign) in product(sigmas.items(), DIRECTIONS.items()):
        loading = np.zeros(K20)
        for first, second in PAIRS:
            loading[first], loading[second] = 1.0, sign
        raw = root @ loading
        shifts[frame, direction] = read_only(raw * math.sqrt(STRONG_J / daily_kl(sigma, raw)))
    return Design(*map(MappingProxyType, (factors, sigmas, shifts)))


def seed_sequence(fit_id, role, base):
    """SeedSequence of one FIT ID, role and base; frame, direction and score never enter the key."""
    return np.random.SeedSequence([ROOT, NAMESPACE], spawn_key=(fit_id, ROLES[role], base))


def raw_rows(design, fit_id, frame, role, bases, days=LENGTH):
    """(B, days, K) raw null rows; frames share innovations and follow the reference law through day 125."""
    latent = np.stack([
        np.random.default_rng(seed_sequence(fit_id, role, base)).standard_normal((days, K20)) for base in bases])
    rows = latent @ design.factors[REFERENCE].T
    if frame == STRESS:
        rows[:, ONSET - 1:] = latent[:, ONSET - 1:] @ design.factors[STRESS].T
    return rows


def make_operators(design, fit_id):
    """Frozen centre, scales and maps of one reference FIT: all that a score knows besides its causal rows."""
    panel = raw_rows(design, fit_id, REFERENCE, "FIT", (0,), FIT_DAYS)[0]
    center, scale = panel.mean(axis=0), panel.std(axis=0)
    return fit_operators(CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale))))


def observe(design, operators, fit_id, frame, role, bases, direction=None):
    """Observed canonical rows of one frame, with the raw shift of a direction on days 126..189 if one is given."""
    rows = raw_rows(design, fit_id, frame, role, bases)
    if direction is not None:
        rows[:, WINDOW] += design.shifts[frame, direction]
    return Observed(read_only(operators.fit.canonical(rows)), operators.fit)


def cohort(design, operators, fit_id, role, n, read, directions=(None,), check=no_check):
    """{(frame, arm) or (frame, direction, arm): (n,) read values}; the pinned scores receive Observed rows only."""
    values = {}
    for bases, frame, direction in product(batches(n, BATCH_PATHS), FRAMES, directions):
        check(role)
        observed = observe(design, operators, fit_id, frame, role, bases, direction)
        for arm, path in i13.arm_scores(operators, observed).items():
            key = (frame, arm) if direction is None else (frame, direction, arm)
            values.setdefault(key, []).append(read((frame, arm), path))
    return joined(values)


def geometry_columns(reference, stress):
    """Frobenius sizes of a covariance change, diagonal and off-diagonal apart, and the normalized commutator."""
    norm, change = np.linalg.norm, stress - reference
    diagonal = np.diag(np.diag(change))
    size, total, off = float(norm(reference)), float(norm(change)), float(norm(change - diagonal))
    return dict(
        reference_norm=size, total_change_norm=total, diagonal_change_norm=float(norm(diagonal)),
        offdiagonal_change_norm=off, offdiagonal_share_of_change=off / total, offdiagonal_over_reference=off / size,
        normalized_commutator=float(norm(reference @ stress - stress @ reference) / (size * norm(stress))))


def geometry_rows(design, operators, fit_id, n, check=no_check):
    """One offline row per stage; the last stage averages the conditional covariances of the rows really scored."""
    static, delivered = operators.fitted["G0"].whitener / operators.fit.scale, dict.fromkeys(FRAMES, 0.0)
    for bases, frame in product(batches(n, BATCH_PATHS), FRAMES):
        check("DEV_NULL")
        rows = observe(design, operators, fit_id, frame, "DEV_NULL", bases).rows
        divisors = operators.transform("DYNAMIC_G0", rows)[1][:, WINDOW]
        maps = (static / divisors[:, :, None]).reshape(-1, K20, K20)
        total = (maps @ design.sigmas[frame] @ maps.transpose(0, 2, 1)).sum(axis=0)
        delivered[frame] = delivered[frame] + total / (n * EPISODE)
    stages = {
        i13.RAW: design.sigmas,
        i13.STATIC: {frame: static @ sigma @ static.T for frame, sigma in design.sigmas.items()},
        i13.DELIVERED: delivered}
    return [dict(
        fit_id=fit_id, stage=stage, meaning=i13.STAGES[stage],
        aggregation="MEAN OVER NULL PATHS AND DAYS 126..189" if stage == i13.DELIVERED else "ONE MATRIX PER FRAME",
        role="DEV_NULL" if stage == i13.DELIVERED else "NONE", n_base=n if stage == i13.DELIVERED else 0,
        **geometry_columns(group[REFERENCE], group[STRESS]), commutator_normalization=COMMUTATOR, access=TRUTH_ACCESS)
        for stage, group in stages.items()]


def geometry_gate(table):
    """Preregistered decision on the delivered stage; every declared FIT must meet both lower limits."""
    fits = {}
    for row in table:
        if row["stage"] == i13.DELIVERED:
            share, relative = row["offdiagonal_share_of_change"], row["offdiagonal_over_reference"]
            fits[str(row["fit_id"])] = dict(
                offdiagonal_share_of_change=share, offdiagonal_over_reference=relative,
                passed=bool(share >= MIN_SHARE and relative >= MIN_RELATIVE))
    complete = set(fits) == {str(fit_id) for fit_id in FIT_IDS}
    return dict(
        stage=i13.DELIVERED, min_offdiagonal_share_of_change=MIN_SHARE, min_offdiagonal_over_reference=MIN_RELATIVE,
        fits=fits, passed=complete and all(record["passed"] for record in fits.values()))


def information_rows(design):
    """Generator KL of each direction relative to the null of its own frame, per day and over the useful window."""
    return [dict(
        frame=frame, direction=direction, orientation="PLUS", first_shift_day=ONSET, last_shift_day=LAST_SHIFT_DAY,
        raw_shift_norm=float(np.linalg.norm(shift)), daily_gaussian_kl=daily_kl(design.sigmas[frame], shift),
        window_gaussian_kl=EPISODE * daily_kl(design.sigmas[frame], shift), access=TRUTH_ACCESS)
        for (frame, direction), shift in design.shifts.items()]


def interval(values):
    """Mean, SEM and normal 95% bounds of independent base-level values, hence a design effect of one."""
    values = np.asarray(values, dtype=float)
    estimate, sem = float(values.mean()), float(values.std(ddof=1) / math.sqrt(values.size))
    return dict(
        estimate=estimate, sem=sem, lower=estimate - 1.96 * sem, upper=estimate + 1.96 * sem, design_effect=1.0)


def alt_values(days):
    """{outcome: (n,)} of hit days: the legacy loss accepts days 126..250, recall and the 64-tick loss 126..189."""
    category, loss = i03.episode_endpoint(days, EPISODE)
    values = {LOSS_125: endpoint(days)[1], LOSS_64: loss, RECALL: category == "USEFUL",
              PREALARM: category == "PRE_ONSET"}
    return {name: np.asarray(value, dtype=float) for name, value in values.items()}


def calibration_rows(fit_id, cuts, cal):
    """One CAL row per frame and score of one FIT: strict rank, cutoff and in-sample crossings."""
    return [dict(
        notice=NOTICE, fit_id=fit_id, frame=frame, arm=arm, metric=ARMS[arm], n_cal=cal[frame, arm].size,
        nominal_alpha=i13.ALPHA, rank_k=rank, attainable=math.isfinite(cutoff), cutoff=cutoff,
        cal_events=quiet_risk(cal[frame, arm], cutoff)[0], crossing="SCORE > CUTOFF")
        for (frame, arm), (cutoff, rank) in cuts.items()]


def hold_rows(fit_id, cuts, hold):
    """One HOLD row per frame and score of one FIT: attained epoch risk and where the null first hits fall."""
    rows = []
    for (frame, arm), days in hold.items():
        events, n = int((days > 0).sum()), days.size
        lower, upper = wilson(events, n)
        rows.append(dict(
            notice=NOTICE, fit_id=fit_id, frame=frame, arm=arm, metric=ARMS[arm], nominal_alpha=i13.ALPHA,
            cutoff=cuts[frame, arm][0], n_hold=n, hold_events=events, hold_risk=events / n,
            hold_wilson_lower=lower, hold_wilson_upper=upper,
            hold_prealarms=int(((days > 0) & (days < ONSET)).sum()),
            hold_hits_before_offset=int(((days > 0) & (days <= LAST_SHIFT_DAY)).sum()),
            hold_hits_after_offset=int((days > LAST_SHIFT_DAY).sum())))
    return rows


def outcome_rows(fit_id, hits, risk):
    """One ALT row per frame, direction and score: first-alarm partition, recall, conditional delay and both losses."""
    held, rows = {(row["frame"], row["arm"]): row for row in risk}, []
    for (frame, direction, arm), days in hits.items():
        category, loss = i03.episode_endpoint(days, EPISODE)
        useful, values, null = category == "USEFUL", alt_values(days), held[frame, arm]
        rows.append(dict(
            notice=NOTICE, fit_id=fit_id, frame=frame, direction=direction, orientation="PLUS", arm=arm,
            metric=ARMS[arm], n_alt=days.size, **day_counts(category), n_useful=int(useful.sum()),
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan,
            **{f"{name.lower()}_{stat}": value for name in (RECALL, LOSS_125, LOSS_64)
               for stat, value in interval(values[name]).items()}, interval=INTERVAL,
            **{name: null[name] for name in (
                "cutoff", "n_hold", "hold_events", "hold_risk", "hold_wilson_lower", "hold_wilson_upper")}))
    return rows


def null_groups(hold):
    """{NO_SHIFT: {FALSE_ALARM: {(frame, arm): (n,)}}} of HOLD hit days."""
    return {NO_SHIFT: {FALSE_ALARM: {cell: (days > 0).astype(float) for cell, days in hold.items()}}}


def alt_groups(hits):
    """{direction: {outcome: {(frame, arm): (n,)}}} of ALT hit days."""
    groups = {}
    for (frame, direction, arm), days in hits.items():
        for outcome, values in alt_values(days).items():
            groups.setdefault(direction, {}).setdefault(outcome, {})[frame, arm] = values
    return groups


def paired_rows(fit_id, role, groups):
    """Score contrasts on common bases within each frame, and their difference between frames, for one FIT."""
    rows = []
    for direction, outcomes in groups.items():
        for outcome, cells in outcomes.items():
            values = np.stack([np.stack([cells[frame, arm] for arm in ARMS]) for frame in FRAMES])
            for (scope, frames), (contrast, arms) in product(SCOPES.items(), i13.CONTRASTS.items()):
                change = np.einsum("f,a,fan->n", np.array(frames, float), np.array(arms, float), values)
                effect = interval(change)
                reading = "LOWER" if effect["upper"] < 0.0 else "HIGHER" if effect["lower"] > 0.0 else "UNRESOLVED"
                rows.append(dict(
                    notice=NOTICE, fit_id=fit_id, cohort=role, direction=direction, scope=scope, contrast=contrast,
                    outcome=outcome, principal=(scope, contrast, outcome) == PRINCIPAL, n_base=change.size,
                    n_bases_larger=int((change > 0).sum()), n_bases_smaller=int((change < 0).sum()), **effect,
                    interval=INTERVAL, reading=reading))
    return rows


def disposition(paired):
    """{direction: reading of full minus diagonal legacy loss under stress}; the FITs must agree, never be pooled."""
    result = {}
    for direction in DIRECTIONS:
        found = {row["reading"] for row in paired if row["principal"] and row["direction"] == direction}
        result[direction] = f"FULL_MINUS_DIAGONAL_{found.pop()}_IN_EACH_FIT" if len(found) == 1 else "FITS_DISAGREE"
    return result


def profile_rows(design, operators, check=no_check):
    """One timed DEV batch per final role on the first FIT, projected to the planned bases of every FIT."""
    rows = []
    for role, n in SIZES.items():
        probe, directions = ("DEV_ALT", tuple(DIRECTIONS)) if role == "ALT" else ("DEV_NULL", (None,))
        start = time.perf_counter()
        cohort(design, operators, FIT_IDS[0], probe, BATCH_PATHS, i13.maxima, directions, check)
        seconds, planned = time.perf_counter() - start, -(-n // BATCH_PATHS) * len(FIT_IDS)
        rows.append(dict(
            role=role, probe_role=probe, probe_bases=BATCH_PATHS, seconds_per_batch=seconds, planned_bases_per_fit=n,
            planned_batches=planned, projected_seconds=seconds * planned, peak_rss_mb=peak_rss_mb()))
    return rows


def run_power(design, fits, save, check=no_check):
    """Save every CAL cutoff before HOLD is drawn and every HOLD table before ALT is drawn; return the disposition."""
    costs, cuts, risk = [], {}, {}

    def staged(fit_id, role, read, directions=(None,)):
        start = time.perf_counter()
        found = cohort(design, fits[fit_id], fit_id, role, SIZES[role], read, directions, check)
        costs.append(dict(
            fit_id=fit_id, role=role, n_base=SIZES[role], scored_paths=SIZES[role] * len(FRAMES) * len(directions),
            seconds=time.perf_counter() - start, peak_rss_mb=peak_rss_mb()))
        return found

    table = []
    for fit_id in fits:
        cal = staged(fit_id, "CAL", i13.maxima)
        cuts[fit_id] = i13.freeze_cuts(cal)
        table += calibration_rows(fit_id, cuts[fit_id], cal)
    save("CALIBRATION", table)
    paired = []
    for fit_id in fits:
        hold = staged(fit_id, "HOLD", i13.reader(cuts[fit_id]))
        risk[fit_id] = hold_rows(fit_id, cuts[fit_id], hold)
        paired += paired_rows(fit_id, "HOLD", null_groups(hold))
    save("HOLD", [row for rows in risk.values() for row in rows])
    save("HOLD_PAIRED", paired)
    table, paired = [], []
    for fit_id in fits:
        hits = staged(fit_id, "ALT", i13.reader(cuts[fit_id]), tuple(DIRECTIONS))
        table += outcome_rows(fit_id, hits, risk[fit_id])
        paired += paired_rows(fit_id, "ALT", alt_groups(hits))
    save("OUTCOMES", table)
    save("PAIRED", paired)
    save("COST", costs)
    return disposition(paired)


def run(mode, output, save, check=no_check):
    """(status, disposition) of one mode; both modes first rebuild the FITs and the DEV-null geometry decision."""
    design = make_design()
    fits = {fit_id: make_operators(design, fit_id) for fit_id in FIT_IDS}
    save("INFORMATION", information_rows(design))
    table = [row for fit_id, operators in fits.items()
             for row in geometry_rows(design, operators, fit_id, GEOMETRY_BASES, check)]
    save("GEOMETRY", table)
    gate = geometry_gate(table)
    write_json(output / "GATE.json", gate)
    if not gate["passed"]:
        return GEOMETRY_FAILED, "DESIGN_FAILURE_EVIDENCE_ONLY; NO READING OF FULL-COVARIANCE NECESSITY"
    if mode == "dev":
        save("PROFILE", profile_rows(design, fits[FIT_IDS[0]], check))
        return i03.DEV_COMPLETE, "DELIVERED_GEOMETRY_CERTIFIED"
    return i03.COMPLETE, run_power(design, fits, save, check)


def design_record():
    """JSON-ready plan written before any draw, with the digests of the sources it relies on."""
    return dict(
        task=TASK, status="EXPLORATORY_SYNTHETIC_PILOT", notice=NOTICE, width=K20, fit_ids=FIT_IDS, fit_days=FIT_DAYS,
        sizes_per_fit=dict(SIZES), geometry_bases=GEOMETRY_BASES, batch_paths=BATCH_PATHS,
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(i03.REPO / name) for name in ("experiments/r29_ia_i01.py", *i13.CODE)},
        keys=dict(
            root=ROOT, namespace=NAMESPACE, roles=dict(ROLES), design_seed=DESIGN_SEED,
            rule="SEEDSEQUENCE([ROOT, NAMESPACE], SPAWN_KEY=(FIT_ID, ROLE, BASE))",
            pairing="FRAME, DIRECTION AND SCORE ARE ABSENT FROM EVERY KEY, SO THEY SHARE THE DRAWS OF THEIR BASE"),
        generator=dict(
            sigma0="GEOMETRIC EIGENVALUES IN THE QR BASIS OF ONE SEEDED NORMAL MATRIX", eigenvalues=(LARGEST, SMALLEST),
            sigma1="SIGMA0^(1/2) C1 SIGMA0^(1/2) FROM DAY 126 TO DAY 375", pairs=PAIRS, correlation=RHO,
            access="GENERATOR ONLY: COVARIANCE, FRAME, DIRECTION AND ONSET NEVER REACH A SCORE"),
        gate=dict(
            stage=i13.DELIVERED, role="DEV_NULL", min_offdiagonal_share_of_change=MIN_SHARE,
            min_offdiagonal_over_reference=MIN_RELATIVE, rule="BOTH LIMITS IN EVERY FIT, BEFORE CAL, HOLD OR ALT"),
        alternative=dict(
            directions="SIGMA0^(1/2) TIMES THE PAIR DIFFERENCES (LOW_VARIANCE) OR PAIR SUMS (HIGH_VARIANCE)",
            orientation="PLUS", days=(ONSET, LAST_SHIFT_DAY), daily_gaussian_kl=STRONG_J,
            window_gaussian_kl=EPISODE * STRONG_J, kl_scope="RELATIVE TO THE NULL OF THE SAME FRAME"),
        scorer=dict(arms=dict(ARMS), source="F28-I13 ARM_SCORES: STRICTLY LAGGED RMS, STATIC G0, THEN C02 LR-JS"),
        calibration=dict(alpha=i13.ALPHA, scope="PER FIT, FRAME AND SCORE", rule="STRICT RANK CUTOFF OF CAL MAXIMA"),
        endpoints=dict(
            clock=dict(length=LENGTH, score_start=i13.SCORE_START, onset=ONSET, useful_last=LAST_SHIFT_DAY),
            recall="FIRST HIT ON DAYS 126..189", loss_125="DAY - 125 FOR A FIRST HIT ON DAYS 126..250, ELSE 125",
            loss_64="DAY - 125 FOR A FIRST HIT ON DAYS 126..189, ELSE 64", principal=PRINCIPAL, interval=INTERVAL,
            design_effect="ONE: EACH CONTRAST HAS ONE VALUE PER INDEPENDENT BASE", multiplicity="NONE"),
        not_run=("COUNTERFACTUAL PREPROCESSING ORDER", "FIXED RAW SHIFT", "MINUS ORIENTATION", "K239"))


def main(argv=None):
    """Command-line entry point: 0 completed, 3 delivered geometry failed, 4 stopped at a resource limit."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="R29-I01 delivered noncommuting covariance stress.")
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode, text in (("dev", "certify the delivered geometry and time DEV batches"),
                       ("pilot", "repeat the geometry gate, then run CAL, HOLD and ALT")):
        command = modes.add_parser(mode, help=text)
        command.add_argument("--output", type=Path, required=True, help="new output directory")
        command.add_argument("--max-seconds", type=float, default=900.0, help="ceiling on elapsed seconds")
        command.add_argument("--max-rss-mb", type=float, default=2048.0, help="ceiling on peak resident memory in MiB")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("need a new output directory")
    if not all(0.0 < limit < math.inf for limit in (args.max_seconds, args.max_rss_mb)):
        parser.error("--max-seconds and --max-rss-mb must be finite and positive")
    guard = Guard(args.max_seconds, args.max_rss_mb, begun)
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", design_record())

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    try:
        status, found = run(args.mode, args.output, save, lambda role: guard.check())
        code = 3 if status == GEOMETRY_FAILED else 0
    except ResourceLimit as limit:
        status, found, code = "STOPPED_AT_A_RESOURCE_LIMIT", str(limit), 4
    write_json(args.output / "STATUS.json", dict(
        task=TASK, mode=args.mode, status=status, disposition=found, max_seconds=args.max_seconds,
        max_rss_mb=args.max_rss_mb, elapsed_seconds=time.perf_counter() - begun, peak_rss_mb=peak_rss_mb(),
        files=i03.file_digests(args.output)))
    print(status, file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
