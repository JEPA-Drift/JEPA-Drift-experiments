"""December 27 IA-C17: a shared PAIR channel alone, then with a private rescue channel by joint maximum or average.

Channels: coordinates 0 (shared) and 1 (private) of the same K20 rows and fresh references, each read through the
unchanged PAIR factor 1 + tanh(+/-(x - r) / 4), its complete start mixture and the half-half sign mixture.
Validity: given the past, (X_t, R_t) is exchangeable under the null. Swapping the two vectors negates every projection
at once, so each factor has conditional mean one given the same past, which holds both channels and both signs.
Average: conditional means are linear. A fixed weighted sum of capitals that each have conditional mean one keeps that
mean under any dependence between channels or between signs. A product across channels would need more; none is used.
Maximum: the larger of two capitals has no such property; it only has one joint cutoff fitted on its CAL epoch maxima.
Order: DESIGN and DEV alone; then, behind a reviewed fingerprint, CAL cutoffs, HOLD risk and only then ALT.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import platform
import sys
import time
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import scipy

from experiments import dec26_ia_center as center
from experiments import dec26_ia_i09 as i09
from experiments import dec26_ia_pair as pair
from experiments import dec27_ia_c11 as c11
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec27_ia_c16 import peak_rss_mib
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, ONSET, day_counts, path_maxima
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

SEED, NAMESPACE = 2026122717, 0x433137
SIZES = MappingProxyType(dict(n_dev=64, n_cal=512, n_hold=1024, n_alt=128))
ROLES, STREAMS = ("DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT"), ("OBSERVATION", "REFERENCE")
WORKLOADS = MappingProxyType(dict(CAL="DEV_NULL", HOLD="DEV_NULL", ALT="DEV_ALT"))
K, FIRST_DAY, SCORE_DAYS, ALPHA = pair.K, pair.FIRST_DAY, pair.SCORE_DAYS, center.ALPHA
AXES = MappingProxyType(dict(SHARED=0, PRIVATE=1))
SIGNS, NO_STEP, BOTH = MappingProxyType(dict(PLUS=1.0, MINUS=-1.0)), "NO_STEP", "BOTH"
AMPLITUDE, EPISODE_DAYS = 0.75, 64
LAST_STEP_DAY = ONSET + EPISODE_DAYS - 1
CELLS = MappingProxyType({
    role: tuple(product(AXES, SIGNS)) if role.endswith("ALT") else ((NO_STEP, NO_STEP),) for role in ROLES})
STATISTICS = SHARED_ONLY, JOINT_MAX, AVERAGE = "SHARED_ONLY", "JOINT_MAX", "HALF_HALF_AVERAGE"
AVERAGE_ANALYTIC, SHARED_AT_JOINT, JOINT_AT_SHARED = (
    "HALF_HALF_AVERAGE_ANALYTIC", "SHARED_ONLY_AT_JOINT_CUTOFF", "JOINT_MAX_AT_SHARED_CUTOFF")
ANALYTIC, ANALYTIC_CAPITAL = "ANALYTIC_CAPITAL_20", 20.0
EMPIRICAL, SEPARATE, NESTED = "EMPIRICAL_CAL_STRICT", "SEPARATE_ANALYTIC_VILLE", "NESTED_CUTOFF_DIAGNOSTIC"
READOUTS = MappingProxyType({
    SHARED_ONLY: (SHARED_ONLY, SHARED_ONLY, EMPIRICAL), JOINT_MAX: (JOINT_MAX, JOINT_MAX, EMPIRICAL),
    AVERAGE: (AVERAGE, AVERAGE, EMPIRICAL), AVERAGE_ANALYTIC: (AVERAGE, ANALYTIC, SEPARATE),
    SHARED_AT_JOINT: (SHARED_ONLY, JOINT_MAX, NESTED), JOINT_AT_SHARED: (JOINT_MAX, SHARED_ONLY, NESTED)})
CONTRASTS = (
    ("SHARED_ONLY_MINUS_JOINT_MAX", SHARED_ONLY, JOINT_MAX),
    ("JOINT_MAX_MINUS_HALF_HALF_AVERAGE", JOINT_MAX, AVERAGE),
    ("NESTED_PRIVATE_SEARCH_AT_SHARED_CUTOFF", JOINT_AT_SHARED, SHARED_ONLY),
    ("NESTED_CUTOFF_INCREASE_ON_SHARED_CHANNEL", SHARED_AT_JOINT, SHARED_ONLY),
    ("NESTED_PRIVATE_SEARCH_AT_JOINT_CUTOFF", JOINT_MAX, SHARED_AT_JOINT))
MARTINGALE = "TEST_MARTINGALE_GIVEN_CONDITIONAL_EXCHANGEABILITY"
PROPERTIES = MappingProxyType({
    SHARED_ONLY: MARTINGALE, AVERAGE: MARTINGALE, JOINT_MAX: "MAXIMUM_OF_TWO_TEST_MARTINGALES_NO_MARTINGALE_CLAIM"})
GUARANTEES = MappingProxyType({
    EMPIRICAL: e0.GUARANTEES[e0.EMPIRICAL], SEPARATE: pair.EXCHANGEABLE, NESTED: "NONE_DIAGNOSTIC_ONLY"})
PINNED = (
    "experiments.dec26_ia_pair", "experiments.dec26_ia_center", "experiments.dec26_ia_i09",
    "experiments.ia_day_evidence", "experiments.dec27_ia_c11", "experiments.audit_shape_runner",
    "experiments.pca_ia_continuous", "experiments.pca_info_direction", "experiments.pca_info_direction_run",
    "experiments.pca_info_direction_transfer", "jepadrift.monitors.eprocess", "jepadrift.pipelines",
    "jepadrift.stats.intervals")


def generator(seed, role, stream, base):
    """Generator of one role, stream and base in the C17 key domain; cells, channels and signs never enter the key."""
    key = (ROLES.index(role) + 1, STREAMS.index(stream) + 1, base)
    return np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=key))


def draw_rows(seed, role, bases):
    """(cells, B, LENGTH, K) Gaussian rows; cells share the noise and step one axis on days 126..189 only."""
    noise = np.stack([generator(seed, role, "OBSERVATION", base).standard_normal((LENGTH, K)) for base in bases])
    rows = np.stack([noise] * len(CELLS[role]))
    for path, (target, sign) in zip(rows, CELLS[role]):
        if target != NO_STEP:
            path[:, ONSET - 1:LAST_STEP_DAY, AXES[target]] += SIGNS[sign] * AMPLITUDE
    return rows


def draw_references(seed, role, bases):
    """(B, SCORE_DAYS, K) fresh null references; vector j is read on day 65 + j only, by every cell of its base."""
    return np.stack([generator(seed, role, "REFERENCE", base).standard_normal((SCORE_DAYS, K)) for base in bases])


def channel_path(rows, references, axis):
    """(B, H) two-sided log capital of the unchanged PAIR bank after swapping coordinate 0 with the channel axis."""
    order = np.arange(K)
    order[[0, axis]] = axis, 0
    factors = pair.pair_log_factors(rows[..., order], references[..., order])
    return center.capital_paths(factors)[center.TWO_SIDED]


def aggregate(shared, private):
    """{statistic: (B, H) log path} of the shared capital, the joint maximum and the half-half capital average."""
    return {SHARED_ONLY: shared, JOINT_MAX: np.maximum(shared, private),
            AVERAGE: np.logaddexp(shared, private) - math.log(2.0)}


def statistic_paths(rows, references):
    """{statistic: (B, H) log path} of the same rows and references through both fixed channels."""
    return aggregate(*(channel_path(rows, references, axis) for axis in AXES.values()))


def maxima(paths):
    """{statistic: (B,) maximum log path over days 65..375}."""
    return {statistic: path_maxima(path) for statistic, path in paths.items()}


def cut_records(peaks):
    """{cutoff source: record}: one strict CAL rank cutoff per statistic, and the fixed analytic capital 20."""
    cuts = {}
    for statistic in STATISTICS:
        values = peaks[statistic][0]
        cutoff, rank = strict_cutoff(values, ALPHA)
        cuts[statistic] = dict(
            nominal_alpha=ALPHA, cutoff=cutoff, capital_cutoff=math.exp(cutoff), rank_k=rank, n_cal=len(values),
            attainable=rank <= len(values), uses_cal=True, cal_events=int((values > cutoff).sum()))
    cuts[ANALYTIC] = dict(
        nominal_alpha=1.0 / ANALYTIC_CAPITAL, cutoff=math.log(ANALYTIC_CAPITAL), capital_cutoff=ANALYTIC_CAPITAL,
        rank_k=0, n_cal=0, attainable=True, uses_cal=False, cal_events=0)
    return cuts


def search_cost_rows(peaks, cuts):
    """One row: the cutoff increase paid for the private search, and CAL events of both statistics at both cutoffs."""
    shared, joint = (cuts[name]["cutoff"] for name in (SHARED_ONLY, JOINT_MAX))
    events = {f"cal_events_{statistic.lower()}_at_{source.lower()}_cutoff": int(
        (peaks[statistic][0] > cuts[source]["cutoff"]).sum())
        for statistic, source in product((SHARED_ONLY, JOINT_MAX), repeat=2)}
    return [dict(shared_cutoff=shared, joint_cutoff=joint, log_cutoff_increase=joint - shared,
                 capital_cutoff_ratio=math.exp(joint - shared), n_cal=cuts[JOINT_MAX]["n_cal"], **events,
                 order="JOINT_MAX IS AT LEAST SHARED_ONLY ON EVERY DAY, SO ITS CUTOFF AT THE SAME RANK IS NO SMALLER")]


def reader(cuts):
    """read(paths): {readout: (B,) first day strictly above its CAL cutoff, or at or above capital 20, else -1}."""
    def read(paths):
        days = {}
        for readout, (statistic, source, _) in READOUTS.items():
            if source == ANALYTIC:
                index = first_alarm(paths[statistic], ANALYTIC_CAPITAL)
                days[readout] = np.where(index < 0, -1, index + 1)
            else:
                days[readout] = first_hits(paths[statistic], (cuts[source],))[0]
        return days

    return read


def cohort(seed, role, n, read):
    """({key: (cells, n) values of read(paths)}, {stage: seconds}); all cells of a base share noise and references."""
    parts, seconds = {}, dict(draw_seconds=0.0, score_seconds=0.0)
    for start in range(0, n, BATCH_PATHS):
        bases, begun = range(start, min(start + BATCH_PATHS, n)), time.perf_counter()
        rows, references = draw_rows(seed, role, bases), draw_references(seed, role, bases)
        drawn = time.perf_counter()
        values = [read(statistic_paths(path, references)) for path in rows]
        for key in values[0]:
            parts.setdefault(key, []).append(np.stack([value[key] for value in values]))
        seconds["draw_seconds"] += drawn - begun
        seconds["score_seconds"] += time.perf_counter() - drawn
    return {key: np.concatenate(values, axis=1) for key, values in parts.items()}, seconds


def measured_cohort(seed, workload, role, n, read):
    """(cohort values, cost row): wall and CPU seconds, vectors drawn, path reads and process peak memory."""
    wall, cpu = time.perf_counter(), time.process_time()
    values, stages = cohort(seed, role, n, read)
    paths = n * len(CELLS[role])
    return values, dict(
        workload=workload, role=role, n_base=n, n_paths=paths, batch_bases=BATCH_PATHS,
        seconds=time.perf_counter() - wall, cpu_seconds=time.process_time() - cpu, **stages,
        observation_vectors=n * LENGTH, reference_vectors=n * SCORE_DAYS,
        reference_path_reads=paths * SCORE_DAYS, normal_scalars=n * (LENGTH + SCORE_DAYS) * K,
        process_peak_rss_mib=peak_rss_mib())


def profile_rows(seed, sizes):
    """CAL, HOLD and ALT work timed on DEV roles with separate projections; every DEV reading is discarded."""
    n_dev, rows = sizes["n_dev"], []

    def probe(workload, read):
        values, cost = measured_cohort(seed, workload, WORKLOADS[workload], n_dev, read)
        planned = sizes[f"n_{workload.lower()}"]
        rows.append(dict(
            cost, planned_bases=planned, planned_paths=planned * len(CELLS[workload]),
            planned_reference_vectors=planned * SCORE_DAYS, seconds_per_base=cost["seconds"] / n_dev,
            projected_seconds=cost["seconds"] / n_dev * planned,
            projected_cpu_seconds=cost["cpu_seconds"] / n_dev * planned))
        return values

    cohort(seed, WORKLOADS["CAL"], min(n_dev, BATCH_PATHS), maxima)
    read = reader(cut_records(probe("CAL", maxima)))
    probe("HOLD", read)
    probe("ALT", read)
    return rows


def labels(readout):
    """Identity, projection dimension and claim of one readout; only the separate analytic reading has a Ville bound."""
    statistic, source, reading = READOUTS[readout]
    analytic = source == ANALYTIC
    return dict(
        readout=readout, reading_class=reading, statistic=statistic, cutoff_source=source,
        projection_dimension=1 if statistic == SHARED_ONLY else len(AXES),
        decision="CAPITAL_GE_20" if analytic else "LOG_CAPITAL_GT_CAL_CUTOFF",
        capital_property=PROPERTIES[statistic], guarantee=GUARANTEES[reading],
        ville_bound=1.0 / ANALYTIC_CAPITAL if analytic else None)


def identity(readout, cuts):
    """Claim columns of one readout beside the frozen cutoff it uses."""
    cut = cuts[READOUTS[readout][1]]
    names = ("nominal_alpha", "cutoff", "capital_cutoff", "attainable")
    return dict(labels(readout), **{name: cut[name] for name in names})


def episode_endpoint(days):
    """(category, capped days) with USEFUL on days 126..189 only; the cap of 64 applies to every other path."""
    category, _ = endpoint(days)
    category = np.where((category == "USEFUL") & (days > LAST_STEP_DAY), "LATE", category)
    return category, np.where(category == "USEFUL", days - ONSET + 1, EPISODE_DAYS)


def strata(days):
    """[(target, sign, (signs, n) first days)] of one null cell, or of each axis by sign and over both signs."""
    if len(days) == 1:
        return [(NO_STEP, NO_STEP, days)]
    return [(target, sign, part) for target, block in zip(AXES, days.reshape(len(AXES), len(SIGNS), -1))
            for sign, part in (*zip(SIGNS, (block[:1], block[1:])), (BOTH, block))]


def base_values(target, days):
    """{outcome: (n,) per-base value} of first days (signs, n), averaged over the signs present."""
    category, loss = episode_endpoint(days)
    early = (category == "PRE_ONSET").mean(axis=0)
    if target == NO_STEP:
        return dict(CROSSING=(days > 0).mean(axis=0), PREALARM=early)
    return dict(CAPPED_DAYS=loss.mean(axis=0), USEFUL_RECALL=(category == "USEFUL").mean(axis=0), PREALARM=early)


def hold_rows(cuts, hold):
    """One HOLD row per readout: attained risk on days 65..375, prealarms and first-hit classes."""
    rows = []
    for readout, (days,) in hold.items():
        category, _ = episode_endpoint(days)
        rows.append(dict(
            **identity(readout, cuts), n_base=days.size, **i09.rate("observed_risk", (days > 0).sum(), days.size),
            **i09.rate("prealarm", (category == "PRE_ONSET").sum(), days.size), **day_counts(category)))
    return rows


def attained_risk(table):
    """{readout: own observed HOLD events, denominator, estimate and Wilson limits}."""
    return {row["readout"]: {name: row[f"observed_risk_{name}"] for name in center.RATE} for row in table}


def outcome_rows(cuts, alt, risk):
    """One ALT row per readout, target axis and sign group with its own path and base denominators."""
    rows = []
    for readout, hits in alt.items():
        for target, sign, days in strata(hits):
            category, loss = episode_endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **identity(readout, cuts), **{f"hold_risk_{name}": value for name, value in risk[readout].items()},
                target=target, sign=sign, n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                prealarm_bases=int((category == "PRE_ONSET").any(axis=0).sum()),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_values(target, days).items()
                   for name, value in mean_interval(values).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(role, hits, risk):
    """Per-base left-minus-right differences of every contrast at the realized cutoffs, by target and sign group."""
    rows = []
    for contrast, left, right in CONTRASTS:
        for (target, sign, own), (_, _, other) in zip(strata(hits[left]), strata(hits[right])):
            values, reference = base_values(target, own), base_values(target, other)
            for outcome in values:
                difference = values[outcome] - reference[outcome]
                rows.append(dict(
                    role=role, contrast=contrast, readout=left, reference_readout=right, target=target, sign=sign,
                    outcome=outcome, n_base=difference.size, n_left_larger=int((difference > 0).sum()),
                    n_right_larger=int((difference < 0).sum()), **mean_interval(difference),
                    **{f"{side}_hold_risk_{name}": value for side, key in (("left", left), ("right", right))
                       for name, value in risk[key].items()},
                    comparison="NOT_MATCHED_RISK", interval="NORMAL_95_OVER_BASES_GIVEN_THE_CUTOFFS"))
    return rows


def first_hit_rows(role, hits):
    """One row per cell and base with the first hit day, or -1, of every readout."""
    return [dict(role=role, base=base, target=target, sign=sign,
                 **{readout.lower(): int(days[cell, base]) for readout, days in hits.items()})
            for cell, (target, sign) in enumerate(CELLS[role]) for base in range(hits[SHARED_ONLY].shape[1])]


def run_pilot(seed, save, sizes):
    """Fix every cutoff on CAL, save all HOLD tables, and only then draw the paired ALT bases."""
    costs = []

    def draw(role, read):
        values, cost = measured_cohort(seed, role, role, sizes[f"n_{role.lower()}"], read)
        costs.append(cost)
        return values

    peaks = draw("CAL", maxima)
    cuts = cut_records(peaks)
    save("CALIBRATION", [dict(cutoff_source=source, **record) for source, record in cuts.items()])
    save("SEARCH_COST", search_cost_rows(peaks, cuts))
    hold = draw("HOLD", reader(cuts))
    table = hold_rows(cuts, hold)
    risk = attained_risk(table)
    save("HOLD", table)
    save("HOLD_PAIRED", paired_rows("HOLD", hold, risk))
    save("HOLD_FIRST_HITS", first_hit_rows("HOLD", hold))
    alt = draw("ALT", reader(cuts))
    save("OUTCOMES", outcome_rows(cuts, alt, risk))
    save("PAIRED", paired_rows("ALT", alt, risk))
    save("ALT_FIRST_HITS", first_hit_rows("ALT", alt))
    save("COST", costs)


def reference_budget(sizes):
    """Distinct reference vectors and path reads planned per role, with their totals."""
    bases = dict(DEV_NULL=sizes["n_dev"], DEV_ALT=sizes["n_dev"], **{
        role: sizes[f"n_{role.lower()}"] for role in WORKLOADS})
    roles = {role: dict(bases=n, distinct_vectors=n * SCORE_DAYS, path_reads=n * SCORE_DAYS * len(CELLS[role]))
             for role, n in bases.items()}
    return dict(
        vectors_per_base=SCORE_DAYS, roles=roles,
        total_distinct_vectors=sum(row["distinct_vectors"] for row in roles.values()),
        final_distinct_vectors=sum(roles[role]["distinct_vectors"] for role in WORKLOADS),
        sharing="ONE VECTOR PER SCORED DAY SERVES BOTH CHANNELS, BOTH SIGN COMPONENTS AND EVERY CELL OF ITS BASE",
        order="VECTOR J IS REVEALED WITH THE OBSERVATION OF DAY 65 + J AND READ ON THAT DAY ONLY",
        depletion="EVERY SCORED DAY SPENDS ITS VECTOR, ALSO AFTER AN ALARM",
        dev="DEV_NULL IS REGENERATED FROM THE SAME KEYS FOR WARM-UP AND THE CAL AND HOLD PROBES")


def design_record(seed, sizes):
    """JSON-ready plan whose digest ties a DEV profile to its pilot, its constants and its source files."""
    files = [Path(__file__), *(Path(sys.modules[name].__file__) for name in PINNED)]
    return dict(
        stage="IA_DEC27_C17_RESCUE_CHANNEL", status="ONE BOUNDED SYNTHETIC GAUSSIAN K20 EXPERIMENT", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_bases=BATCH_PATHS,
        environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                         machine=platform.machine()),
        source_sha256={path.name: c11.digest(path.read_bytes()) for path in files},
        source=dict(
            rows="K20 IID N(0, I) OBSERVATIONS AND REFERENCES, INDEPENDENT OF EACH OTHER",
            step=dict(axes=dict(AXES), signs=dict(SIGNS), amplitude=AMPLITUDE, days=(ONSET, LAST_STEP_DAY)),
            pairing="BOTH AXES AND BOTH SIGNS OF A BASE SHARE ITS OBSERVATION NOISE AND ITS REFERENCES",
            hidden="NO SCORER READS THE TRUE SIGN, TARGET AXIS, ONSET OR OFFSET"),
        score=dict(
            factor="1 + TANH(+/-A'(X_T - R_T)), UNCHANGED FROM IA-PAIR", coefficient=i09.COEFFICIENT,
            axes="COORDINATE 0 IS SHARED; A SWAP OF COORDINATES 0 AND 1 GIVES PRIVATE THE SAME COEFFICIENT",
            sign_components=dict(PLUS=0.5, MINUS=0.5), start_days=e0.START_DAYS, start_weights=e0.START_WEIGHTS,
            windows="NONE; EACH START PRODUCT RUNS FROM ITS START DAY TO DAY 375",
            unopened="A START NOT YET REACHED HOLDS CAPITAL 1", channel_products="NEVER FORMED"),
        statistics={
            SHARED_ONLY: "SHARED CAPITAL; ONE-CHANNEL DIAGNOSTIC",
            JOINT_MAX: "MAXIMUM OF THE TWO COMPLETE CHANNEL CAPITALS",
            AVERAGE: "0.5 * SHARED CAPITAL + 0.5 * PRIVATE CAPITAL, WEIGHTS FIXED IN CODE"},
        validity=dict(
            null="GIVEN THE PAST, (X_T, R_T) IS EXCHANGEABLE AND R_T IS UNSEEN BEFORE DAY T",
            average="CONDITIONAL MEANS ARE LINEAR: FIXED AVERAGES KEEP MEAN 1 UNDER ANY DEPENDENCE OF CHANNELS OR SIGNS",
            maximum="THE MAXIMUM CAN HAVE CONDITIONAL MEAN ABOVE 1; IT HAS NO VILLE READING HERE",
            analytic="P(AVERAGE CAPITAL EVER >= 20) <= 0.05; SEPARATE FROM EVERY CAL CUTOFF",
            empirical="EACH CAL CUTOFF IS MARGINAL OVER EXCHANGEABLE CAL AND HOLD EPOCHS OF ITS OWN STATISTIC"),
        readouts=[labels(readout) for readout in READOUTS],
        contrasts=[dict(name=name, left=left, right=right) for name, left, right in CONTRASTS],
        calibration=dict(
            alpha=ALPHA, rule="STRICT RANK CUTOFF OF THE DAY 65..375 MAXIMUM, RANK CEIL((N + 1)(1 - ALPHA))",
            joint="ONE CUTOFF ON THE JOINT MAXIMUM; NO ALPHA IS SPLIT OR SPENT PER CHANNEL", unit="LOG CAPITAL"),
        clock=dict(length=LENGTH, first_scored=FIRST_DAY, onset=ONSET, useful_last=LAST_STEP_DAY, cap=EPISODE_DAYS,
                   classes="PREALARM 65..125, USEFUL 126..189, LATE 190..375, ABSENT", onset_reset=False),
        references=reference_budget(sizes),
        streams=dict(
            namespace=NAMESPACE, roles=ROLES, streams=STREAMS,
            key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE, STREAM, BASE)); CODES FROM 1"),
        gate="THE PILOT NEEDS A COMPLETED DEV RUN, THE REVIEWED SHA-256 OF ITS SEAL AND A CEILING IN SECONDS",
        order=("DESIGN", "DEV", "REVIEW", "CAL", "HOLD", "ALT"),
        uncertainty="WILSON 95 FOR HOLD RATES; NORMAL 95 OVER BASES, SIGNS AVERAGED FIRST; NO MULTIPLICITY CORRECTION")


def reviewed_profile(directory, design_sha256, fingerprint):
    """PROFILE rows of a DEV run that matches this design and whose SEAL.json has the reviewed SHA-256."""
    rows = c11.admitted_profile(directory, design_sha256)
    if c11.digest((directory / "SEAL.json").read_bytes()) != fingerprint:
        raise ValueError("--dev-fingerprint is not the SHA-256 of the reviewed SEAL.json")
    return rows


def main(argv=None):
    """Run DEV only by default; run the pilot only behind a reviewed DEV fingerprint and an explicit ceiling."""
    parser = argparse.ArgumentParser(description="IA-C17 shared-only channel versus a private rescue channel.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--dev-profile", type=Path, help="completed DEV output of this design; starts the pilot")
    parser.add_argument("--dev-fingerprint", help="reviewed SHA-256 of SEAL.json in that DEV output")
    parser.add_argument("--max-seconds", type=float, help="ceiling on the projected CAL, HOLD and ALT seconds")
    args = parser.parse_args(argv)
    sizes, ceiling = {name: getattr(args, name) for name in SIZES}, args.max_seconds
    if (args.output.exists() or args.seed < 0 or sizes["n_dev"] < 1 or sizes["n_cal"] < c11.MIN_CAL
            or min(sizes["n_hold"], sizes["n_alt"]) < 2):
        parser.error(f"need a new output, seed >= 0, a DEV base, {c11.MIN_CAL} CAL and two HOLD and ALT bases")
    gate = (args.dev_profile, args.dev_fingerprint, ceiling)
    pilot = None not in gate
    if not pilot and gate != (None, None, None):
        parser.error("the pilot needs --dev-profile, --dev-fingerprint and --max-seconds; the DEV run takes none")
    if pilot and not 0.0 < ceiling < math.inf:
        parser.error("--max-seconds must be positive and finite")
    plan, admitted = design_record(args.seed, sizes), None
    design_sha256 = c11.digest(json.dumps(plan, sort_keys=True, allow_nan=False).encode())
    if pilot:
        try:
            admitted = reviewed_profile(args.dev_profile, design_sha256, args.dev_fingerprint)
        except ValueError as error:
            parser.error(str(error))
    args.output.mkdir(parents=True)
    record = dict(plan, design_sha256=design_sha256, mode="PILOT" if pilot else "DEV_ONLY", max_seconds=ceiling,
                  dev_fingerprint=args.dev_fingerprint)
    (args.output / "DESIGN.json").write_text(json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    if not pilot:
        save("PROFILE", profile_rows(args.seed, sizes))
        seal = dict(status=c11.DEV_COMPLETE, design_sha256=design_sha256,
                    profile_sha256=c11.digest((args.output / "PROFILE.csv").read_bytes()))
        (args.output / "SEAL.json").write_text(json.dumps(seal, indent=2, sort_keys=True) + "\n")
        print(f"dev_fingerprint {c11.digest((args.output / 'SEAL.json').read_bytes())}")
        return 0
    rows = c11.gate_rows(admitted, ceiling)
    save("GATE", rows)
    if rows[0]["gate"] != center.WITHIN:
        print(f"gate refused: {rows[0]['total_projected_seconds']:.1f} s projected", file=sys.stderr, flush=True)
        return 1
    run_pilot(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
