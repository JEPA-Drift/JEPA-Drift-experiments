"""F28-I05: the C07 direction banks under an estimated null geometry, with targets drawn from keys no bank reads.

Commands, in two separate invocations:
  python -m experiments.dec28_ia_f28_i05 dev --output DEV
  python -m experiments.dec28_ia_f28_i05 pilot --output PILOT --binding DEV/BINDING.json
      --binding-sha256 DIGEST --max-seconds CEILING
Main arms: the C07 start mixture with its 16 or 64 fixed directions on rows whitened by one diagonal or one
Ledoit-Wolf map of the same clean FIT, about the same FIT centre. Their scores are working scores: under an estimated
covariance they have no mean-one or anytime reading, so every arm uses an empirical strict CAL cutoff.
References, never in the main contrast: the same banks under the true null map, and a sign-blind true-direction score.
Targets: one raw direction per base, sparse or diffuse in raw return coordinates, scaled to the C07 daily Gaussian KL.
Panels: each target has its own CAL, HOLD and ALT bases, hence its own cutoffs; no bank reads a target.
Limits: one synthetic K20 covariance and one FIT draw; the start grid holds day 126, the true onset, as in C07;
no C07 direction loads the first working coordinate, while a target may load the first raw one.
"""
import os

for _var, _value in dict(
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_CBWR="COMPATIBLE").items():
    os.environ[_var] = _value

import argparse
import hashlib
import json
import math
import platform
import sys
import time
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec27_ia_c07 as kernel
from experiments import dec27_ia_c07_run as c07
from experiments.audit_shape_runner import (
    CAP, LENGTH, ONSET, SCAN_START, USEFUL_LAST, endpoint, first_hit, mean_interval)
from experiments.dec26_ia_i09 import rate
from experiments.dec27_ia_c07_run import write_json
from experiments.dec27_ia_c14_calibration_scope import GateError, file_digest
from experiments.dec27_ia_c16 import peak_rss_mib
from experiments.ia_day_design import K20, read_only, root_seed
from experiments.ia_day_prior_lr import FinitePrior
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction_run import base_outcomes, day_counts, unit_direction
from experiments.pca_info_direction_transfer import Population, make_population, retained_kl
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent

TASK, ROOT, NAMESPACE, ALPHA = "F28-I05", 2026122805, 0x46323849, 0.05
J, FIT_ROWS, BATCH_PATHS, SIGNS, BOTH, REPEATS = c07.J, c07.FIT_ROWS, c07.BATCH_PATHS, c07.SIGNS, "BOTH", 2
ROLES = MappingProxyType(dict(DEV_FIT=1, DEV_NULL=2, DEV_ALT=3, FIT=4, CAL=5, HOLD=6, ALT=7))
SIZES = MappingProxyType(dict(DEV_NULL=64, DEV_ALT=32, CAL=512, HOLD=1024, ALT=128))
STREAMS = MappingProxyType(dict(NOISE=1, DIRECTION=2))
TARGETS = SPARSE, DIFFUSE = ("SPARSE_UNKNOWN", "DIFFUSE")
TARGET_LAWS = MappingProxyType({
    SPARSE: "5 OF 20 RAW COORDINATES DRAWN UNIFORMLY PER BASE, EQUAL MAGNITUDES, RANDOM SIGNS",
    DIFFUSE: "ISOTROPIC UNIT VECTOR OVER ALL 20 RAW COORDINATES, DRAWN PER BASE"})
ESTIMATED = DIAGONAL, LEDOIT_WOLF = ("FIT_DIAGONAL", "FIT_LEDOIT_WOLF")
KNOWN, NO_TARGET = "KNOWN_NULL", "NO_TARGET"
TAGS = MappingProxyType({
    DIAGONAL: kernel.FIT_WHITENED, LEDOIT_WOLF: kernel.FIT_WHITENED, KNOWN: kernel.KNOWN_NULL})
PRIORS = MappingProxyType({f"D{size}": size for size in kernel.NESTED_SIZES})
SMALL, LARGE = PRIORS
MAIN, ACCESS, PRIVILEGED = "MAIN_ESTIMATED_GEOMETRY", "ACCESS_REFERENCE_KNOWN_NULL", "PRIVILEGED_TRUE_DIRECTION"
SCOPE_ACCESS = MappingProxyType({
    MAIN: "ROWS, ONE CLEAN FIT, FIXED DIRECTIONS, START GRID AND J; NO TARGET, SIGN, ONSET OR TRUE COVARIANCE",
    ACCESS: "AS MAIN, WITH THE TRUE NULL CENTRE AND COVARIANCE IN PLACE OF THE FIT",
    PRIVILEGED: "TRUE NULL GEOMETRY, J AND THE TARGET DIRECTION UP TO SIGN; NOT THE SIGN OR THE ONSET"})
USE = "EMPIRICAL STRICT CAL CUTOFF; NO MEAN-ONE, VILLE OR ANYTIME CLAIM"
COMPARISON = "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"
INTERVAL = "NORMAL_95_OVER_BASES_GIVEN_THE_FRAME_THE_FIT_AND_THE_CUTOFFS"
OFFLINE = "OFFLINE_DIAGNOSTIC_FROM_GENERATOR_TRUTH"
DEV_COMPLETE, COMPLETE = "DEV_PROFILE_COMPLETE", "PILOT_COMPLETE"
BLOCKED = "BLOCKED_BY_THE_RUNTIME_GATE_BEFORE_ANY_FINAL_DRAW"
SIGN_PAIR = FinitePrior([[math.sqrt(2.0 * J)], [-math.sqrt(2.0 * J)]], [0.5, 0.5])
REPO = Path(__file__).resolve().parents[1]
CODE = (
    "experiments/dec28_ia_f28_i05.py", "experiments/dec27_ia_c07.py", "experiments/dec27_ia_c07_run.py",
    "experiments/ia_day_prior_lr.py", "experiments/ia_day_design.py", "experiments/pca_info_direction_run.py",
    "experiments/pca_info_direction_transfer.py", "experiments/pca_ia_continuous.py",
    "experiments/audit_shape_runner.py", "experiments/dec26_ia_i09.py", "jepadrift/sim.py",
    "jepadrift/stats/covariance.py", "jepadrift/stats/intervals.py")


class Arm(NamedTuple):
    """One arm: a direction prior and the null geometry that whitens its rows."""
    prior: str
    geometry: str

    @property
    def name(self):
        """Short arm name."""
        return f"{self.prior}_{self.geometry}"

    @property
    def scope(self):
        """Whether the arm is a main arm, the known-null access reference or the privileged reference."""
        if self.prior not in PRIORS:
            return PRIVILEGED
        return ACCESS if self.geometry == KNOWN else MAIN


BANKS = tuple(Arm(prior, geometry) for geometry, prior in product((*ESTIMATED, KNOWN), PRIORS))
ORACLE = Arm("TRUE_DIRECTION_SIGN_BLIND", KNOWN)
ARMS = (*BANKS, ORACLE)
MAIN_CONTRASTS = tuple(("D64_MINUS_D16", Arm(LARGE, name), Arm(SMALL, name)) for name in ESTIMATED)
ACCESS_CONTRASTS = (
    ("D64_MINUS_D16", Arm(LARGE, KNOWN), Arm(SMALL, KNOWN)),
    *(("FIT_MINUS_KNOWN_NULL", Arm(prior, name), Arm(prior, KNOWN)) for name, prior in product(ESTIMATED, PRIORS)))


@dataclass(frozen=True, eq=False)
class World:
    """The fixed covariance (generator side), then every frozen input of the scores."""
    population: Population
    whitenings: MappingProxyType
    priors: MappingProxyType
    starts: kernel.StartPrior


def generator(role, target, stream, base=0):
    """Generator of one (role, target, stream, base) key; sign, arm, size and geometry never enter it."""
    key = (ROLES[role], (NO_TARGET, *TARGETS).index(target), STREAMS[stream], base)
    return np.random.default_rng(np.random.SeedSequence([ROOT, NAMESPACE], spawn_key=key))


def make_frame():
    """The one K20 population: the existing factor spectrum and eigenvectors at a fresh FRAME key."""
    return make_population(root_seed(ROOT, K20, "FRAME", "NOISE"), K20)


def diagonal_whitening(rows, centre):
    """Whitening by the FIT coordinate standard deviations about a supplied FIT centre."""
    return c07.Whitening(centre, read_only(np.diag(1.0 / rows.std(axis=0))), len(rows), math.nan)


def make_world(role):
    """World of one FIT role: diagonal and Ledoit-Wolf maps of the same rows and centre, and the true null map."""
    population = make_frame()
    rows = population.returns(gaussian_latent(FIT_ROWS, K20, generator(role, NO_TARGET, "NOISE")))
    shrunk = c07.fit_whitening(rows)
    root = (population.vectors / np.sqrt(population.values)) @ population.vectors.T
    known = c07.Whitening(read_only(np.zeros(K20)), read_only(root), 0, math.nan)
    return World(
        population,
        MappingProxyType({DIAGONAL: diagonal_whitening(rows, shrunk.centre), LEDOIT_WOLF: shrunk, KNOWN: known}),
        MappingProxyType({name: kernel.nested_prior(K20, J, size) for name, size in PRIORS.items()}),
        kernel.StartPrior(c07.START_TICKS, np.full(len(c07.START_TICKS), 1.0 / len(c07.START_TICKS)), LENGTH))


def noise(population, role, target, bases):
    """(B, LENGTH, K) raw null rows of independent keyed bases."""
    return population.returns(np.stack([
        gaussian_latent(LENGTH, K20, generator(role, target, "NOISE", base)) for base in bases]))


def target_shifts(population, role, target, bases):
    """(B, K) raw shifts of one target law with 0.5 d' Sigma^-1 d = J; no bank, FIT or monitored row is read."""
    units = np.stack([unit_direction(generator(role, target, "DIRECTION", base), target, K20) for base in bases])
    energy = 0.5 * np.sum((units @ population.vectors) ** 2 / population.values, axis=1)
    return np.sqrt(J / energy)[:, None] * units


def bank_scores(raw, world):
    """{bank: log capital (paths, ticks)} of the unchanged C07 start mixture from raw rows and frozen inputs."""
    rows = {name: whitening.apply(raw) for name, whitening in world.whitenings.items()}
    return {arm: kernel.start_mixture_score(
        rows[arm.geometry], world.priors[arm.prior], world.starts, input_tag=TAGS[arm.geometry]).log_capital
        for arm in BANKS}


def true_direction_score(raw, shifts, world):
    """(paths, ticks) C07 start mixture over plus and minus each path's own direction, under the exact null map.

    Rows are projected on the unit whitened direction, which leaves the two log factors unchanged; the supplied sign
    cannot matter because both signs have weight 1/2.
    """
    known = world.whitenings[KNOWN]
    units = shifts @ known.matrix.T / math.sqrt(2.0 * J)
    projected = np.sum(known.apply(raw) * units[:, None], axis=2, keepdims=True)
    return kernel.start_mixture_score(projected, SIGN_PAIR, world.starts, input_tag=TAGS[KNOWN]).log_capital


def all_scores(raw, shifts, world):
    """{arm: path}; the supplied (paths, K) directions reach the privileged reference only."""
    return {**bank_scores(raw, world), ORACLE: true_direction_score(raw, shifts, world)}


def null_cohort(world, role, target, n, reduce, check=c07.no_check):
    """{arm: (n,) reduced paths} of clean bases; the reference gets fresh target-law directions, never injected."""
    parts = {arm: [] for arm in ARMS}
    for bases in c07.batches(n, BATCH_PATHS):
        check(role)
        raw = noise(world.population, role, target, bases)
        for arm, path in all_scores(raw, target_shifts(world.population, role, target, bases), world).items():
            parts[arm].append(reduce(arm, path))
    return {arm: np.concatenate(values) for arm, values in parts.items()}


def alt_cohort(world, role, target, n, reduce, check=c07.no_check):
    """{arm: (2 signs, n) reduced paths}; both signs of a base share its innovations and its direction."""
    parts = {arm: [] for arm in ARMS}
    for bases in c07.batches(n, BATCH_PATHS // 2):
        check(role)
        shifts = target_shifts(world.population, role, target, bases)
        raw = c07.signed_paths(noise(world.population, role, target, bases), shifts)
        for arm, path in all_scores(raw, np.concatenate([shifts, shifts]), world).items():
            parts[arm].append(reduce(arm, path).reshape(len(SIGNS), len(bases)))
    return {arm: np.concatenate(values, axis=1) for arm, values in parts.items()}


WORKLOADS = MappingProxyType(dict(
    CAL=(null_cohort, "DEV_NULL"), HOLD=(null_cohort, "DEV_NULL"), ALT=(alt_cohort, "DEV_ALT")))


def freeze_cuts(cal):
    """{arm: (strict cutoff, rank)} of the CAL path maxima of one target panel."""
    return MappingProxyType({arm: strict_cutoff(values, ALPHA) for arm, values in cal.items()})


def reader(cuts):
    """read(arm, path): (paths,) first strict crossing days at the frozen cutoffs, else -1."""
    def read(arm, path):
        return first_hit(path, cuts[arm][0])

    return read


def labels(target, arm):
    """Target panel, arm identity, access, score reading and calibration use."""
    return dict(
        target=target, arm=arm.name, scope=arm.scope, prior=arm.prior, geometry=arm.geometry,
        access=SCOPE_ACCESS[arm.scope], score_reading=kernel.INPUT_READING[TAGS[arm.geometry]], use=USE,
        nominal_alpha=ALPHA)


def geometry_rows(world):
    """Map, centre and true covariance of null rows in the working coordinates of each geometry."""
    rows, sigma = [], world.population.sigma
    for name, item in world.whitenings.items():
        covariance = item.matrix @ sigma @ item.matrix.T
        spread = np.linalg.eigvalsh(covariance)
        rows.append(dict(
            geometry=name, input_tag=TAGS[name], score_reading=kernel.INPUT_READING[TAGS[name]],
            centre="TRUE_ZERO_MEAN" if name == KNOWN else "FROZEN_FIT_MEAN", fit_rows=item.fit_rows,
            shrinkage=item.shrinkage, centre_sha256=array_digest(item.centre), map_sha256=array_digest(item.matrix),
            working_null_mean_norm=float(np.linalg.norm(item.matrix @ item.centre)),
            working_covariance_eigenvalue_min=float(spread[0]), working_covariance_eigenvalue_max=float(spread[-1]),
            working_covariance_error=float(np.linalg.norm(covariance - np.eye(K20))),
            raw_covariance_condition=float(np.linalg.cond(sigma)), access=OFFLINE))
    return rows


def cutoff_rows(cuts, cal):
    """Strict CAL rank and cutoff per target panel and arm, with the in-sample CAL crossings."""
    rows = []
    for target, arm in product(TARGETS, ARMS):
        (cutoff, rank), (events, count) = cuts[target][arm], quiet_risk(cal[target][arm], cuts[target][arm][0])
        rows.append(dict(
            labels(target, arm), n_cal=count, rank_k=rank, attainable=rank <= count, cutoff=cutoff, cal_events=events))
    return rows


def cal_rules(world, cuts):
    """Frozen maps and cutoffs, written before the first HOLD draw."""
    return dict(
        status="FROZEN_BEFORE_HOLD", design_hash=design_hash(), nominal_alpha=ALPHA, crossing="SCORE > CUTOFF",
        geometry_sha256={name: array_digest(item.centre, item.matrix) for name, item in world.whitenings.items()},
        cutoffs={target: {arm.name: dict(cutoff=cutoff, rank_k=rank) for arm, (cutoff, rank) in group.items()}
                 for target, group in cuts.items()})


def hold_rows(cuts, hold):
    """Observed null risk, null prealarms and first-hit classes per target panel and arm at the frozen cutoffs."""
    rows = []
    for target, arm in product(TARGETS, ARMS):
        days = hold[target][arm]
        category, _ = endpoint(days)
        rows.append(dict(
            labels(target, arm), cutoff=cuts[target][arm][0], **rate("hold_risk", (days > 0).sum(), days.size),
            **rate("hold_prealarm", (category == "PRE_ONSET").sum(), days.size), **day_counts(category)))
    return rows


def risk_columns(table):
    """{(target, arm name): HOLD events, denominators, estimates and Wilson limits} of the HOLD rows."""
    return {(row["target"], row["arm"]): {name: value for name, value in row.items() if name.startswith("hold_")}
            for row in table}


def sign_groups(days):
    """[(sign, (signs, n) hit days)] of each sign and then of both."""
    return [*((sign, days[i:i + 1]) for i, sign in enumerate(SIGNS)), (BOTH, days)]


def base_values(days):
    """{outcome: (n,)} of hit days (signs, n), averaged over the given signs of each base."""
    return dict(base_outcomes(days), PREALARM=((days > 0) & (days < ONSET)).mean(axis=0))


def outcome_rows(cuts, alt, risk):
    """Signed and pooled ALT first-hit classes, capped loss and delay given a useful hit, beside the HOLD risk."""
    rows = []
    for target, arm in product(TARGETS, ARMS):
        for sign, days in sign_groups(alt[target][arm]):
            rows.append(dict(
                labels(target, arm), sign=sign, raw_daily_j=J, cutoff=cuts[target][arm][0], n_base=days.shape[1],
                **c07.reading(days), **risk[target, arm.name],
                **{f"{outcome.lower()}_{stat}": value for outcome, values in base_values(days).items()
                   for stat, value in mean_interval(values).items()}, interval=INTERVAL))
    return rows


def paired_rows(contrasts, alt, hold, risk):
    """Per-base arm-minus-reference differences by sign group, with both HOLD risks and the discordant HOLD bases."""
    rows = []
    for target, (name, arm, other) in product(TARGETS, contrasts):
        own_null, other_null = hold[target][arm] > 0, hold[target][other] > 0
        for (sign, days), (_, reference) in zip(sign_groups(alt[target][arm]), sign_groups(alt[target][other])):
            values, baseline = base_values(days), base_values(reference)
            for outcome in values:
                change = values[outcome] - baseline[outcome]
                rows.append(dict(
                    target=target, contrast=name, arm=arm.name, reference=other.name, arm_scope=arm.scope,
                    reference_scope=other.scope, sign=sign, outcome=outcome, nominal_alpha=ALPHA, n_base=change.size,
                    n_paths=days.size, n_arm_larger=int((change > 0).sum()),
                    n_reference_larger=int((change < 0).sum()), **mean_interval(change), interval=INTERVAL,
                    **{f"arm_{key}": value for key, value in risk[target, arm.name].items()},
                    **{f"reference_{key}": value for key, value in risk[target, other.name].items()},
                    hold_arm_only=int((own_null & ~other_null).sum()),
                    hold_reference_only=int((~own_null & other_null).sum()), comparison=COMPARISON, use=USE))
    return rows


def target_rows(world, n):
    """Raw information and bank coverage of the n ALT shifts in each geometry; no score, cutoff or arm reads them."""
    rows, sigma = [], world.population.sigma
    for target in TARGETS:
        shifts = target_shifts(world.population, "ALT", target, range(n))
        support, raw = np.count_nonzero(shifts, axis=1), retained_kl(np.eye(K20), sigma, shifts.T)
        for name, item in world.whitenings.items():
            images, centre = shifts @ item.matrix.T, item.matrix @ item.centre
            working, coverage = retained_kl(item.matrix, sigma, shifts.T), {}
            for (prior, bank), (sign, signed) in product(world.priors.items(), zip(SIGNS, (images, -images))):
                products = signed @ bank.shifts.T
                cosine = products.max(axis=1) / (np.linalg.norm(signed, axis=1) * math.sqrt(2.0 * J))
                drift = (products - bank.shifts @ centre).max(axis=1) - J
                coverage[f"mean_max_cosine_{prior.lower()}_{sign.lower()}"] = float(cosine.mean())
                coverage[f"mean_best_daily_log_factor_{prior.lower()}_{sign.lower()}"] = float(drift.mean())
            rows.append(dict(
                target=target, law=TARGET_LAWS[target], geometry=name, n_base=n, declared_daily_j=J,
                raw_daily_j_min=float(raw.min()), raw_daily_j_max=float(raw.max()),
                working_rows_daily_kl_min=float(working.min()), working_rows_daily_kl_max=float(working.max()),
                support_size_min=int(support.min()), support_size_max=int(support.max()),
                mean_half_squared_working_norm=float(0.5 * np.mean(np.sum(images * images, axis=1))),
                working_norm_note="NOT A KL UNLESS WORKING COVARIANCE IS IDENTITY", **coverage, access=OFFLINE))
    return rows


def probe(world, role, target, reduce):
    """(reduced paths, PROFILE row) of one final workload and target, timed on DEV keys; the slowest repeat counts."""
    cohort, probe_role = WORKLOADS[role]
    count, seconds = SIZES[probe_role], []
    for _ in range(REPEATS):
        start = time.perf_counter()
        values = cohort(world, probe_role, target, count, reduce)
        seconds.append(time.perf_counter() - start)
    return values, dict(
        workload=role, target=target, probe_role=probe_role, probe_bases=count, repeats=REPEATS,
        slowest_seconds=max(seconds), planned_bases=SIZES[role], arms=len(ARMS),
        projected_seconds=max(seconds) / count * SIZES[role])


def profile_rows(begun):
    """One PROFILE row per target and final workload on DEV roles; DEV fits, cutoffs and hits are discarded."""
    world, rows = make_world("DEV_FIT"), []
    null_cohort(world, "DEV_NULL", SPARSE, BATCH_PATHS, c07.maxima)
    setup = time.perf_counter() - begun
    for target in TARGETS:
        cal, row = probe(world, "CAL", target, c07.maxima)
        read = reader(freeze_cuts(cal))
        rows += [row, probe(world, "HOLD", target, read)[1], probe(world, "ALT", target, read)[1]]
    common = dict(
        setup_seconds=setup, pilot_projected_seconds=setup + math.fsum(row["projected_seconds"] for row in rows),
        process_peak_rss_mib=peak_rss_mib())
    return [dict(row, **common) for row in rows]


def array_digest(*arrays):
    """SHA-256 of the shapes and little-endian float64 bytes of some arrays, in order."""
    state = hashlib.sha256()
    for array in arrays:
        values = np.ascontiguousarray(array, dtype="<f8")
        state.update(repr(values.shape).encode() + values.tobytes())
    return state.hexdigest()


def design():
    """JSON-ready plan fixed before any draw, sources included; its digest ties a DEV profile to its pilot."""
    population, bank = make_frame(), kernel.nested_prior(K20, J, PRIORS[LARGE])
    return dict(
        task=TASK, status="EXPLORATORY_SYNTHETIC_PILOT", root=ROOT, namespace=NAMESPACE, roles=dict(ROLES),
        sizes=dict(SIZES), sizes_note="CAL, HOLD AND ALT BASES PER TARGET", streams=dict(STREAMS), fit_rows=FIT_ROWS,
        key="SEEDSEQUENCE([ROOT, NAMESPACE], SPAWN_KEY=(ROLE, TARGET, STREAM, BASE)); TARGET 0 IS THE FIT",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(REPO / name) for name in CODE},
        data=dict(
            source="SYNTHETIC_IID_GAUSSIAN", width=K20, null_centre="ZERO", eigenvalues=population.values.tolist(),
            covariance="EXISTING FACTOR SPECTRUM: ONE COMMON AXIS AND 19 RESIDUAL AXES, ONE FRESH FRAME",
            frame_sha256=array_digest(population.vectors, population.values)),
        geometry=dict(
            centre="ONE FROZEN FIT MEAN FOR BOTH ESTIMATED MAPS", diagonal="FIT COORDINATE SD, NO CORRELATION",
            ledoit_wolf="SYMMETRIC INVERSE ROOT OF THE LEDOIT-WOLF COVARIANCE OF THE SAME FIT, AS IN C07",
            known_null="SYMMETRIC INVERSE ROOT OF THE TRUE COVARIANCE ABOUT ZERO",
            scope="ONE FIT DRAW; EVERY RATE AND INTERVAL IS CONDITIONAL ON IT"),
        score=dict(
            source="EXPERIMENTS.DEC27_IA_C07.START_MIXTURE_SCORE", start_ticks=c07.START_TICKS, start_weights="EQUAL",
            unopened=kernel.CONTRACT["weights"], daily_j=J, directions_sha256=array_digest(bank.shifts),
            directions="ENTRIES 1..16 AND 1..64 OF THE C07 SOURCE, THE SAME VECTORS IN EVERY WORKING SYSTEM",
            grid_note=f"TICK {ONSET} IS ALSO THE TRUE ONSET, WHICH FAVOURS THIS GRID OVER AN OFF-GRID ONSET",
            state="PER PATH, ONE LOG CAPITAL PER DIRECTION: 16, 64 OR 2"),
        arms={arm.name: labels("EACH_TARGET", arm) for arm in ARMS},
        alternative=dict(
            laws=dict(TARGET_LAWS), coordinates="RAW RETURN COORDINATES X, BEFORE ANY CENTRING OR WHITENING",
            normalization="0.5 D' SIGMA^-1 D = J FOR EVERY BASE; AN INVERTIBLE WORKING MAP KEEPS THIS KL",
            shifted_days=(ONSET, LENGTH), signs="BOTH SIGNS SHARE THE INNOVATIONS AND DIRECTION OF THEIR BASE",
            independence="TARGETS, DIRECTIONS AND NOISE HAVE SEPARATE KEYS; NO BANK OR FIT ENTERS A TARGET"),
        privileged=dict(
            score="C07 START MIXTURE OVER PLUS AND MINUS THE TRUE DIRECTION, WEIGHTS 1/2; SIGN-BLIND, SAME CLOCK",
            null="CAL AND HOLD BASES GET THEIR OWN DIRECTION OF THE SAME LAW, NEVER INJECTED, ONE STRATUM PER TARGET",
            contrasts="NONE"),
        clock=dict(length=LENGTH, score_start=SCAN_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=CAP,
                   hit="FIRST_STRICT_GT", prealarm=f"DAYS {SCAN_START}..{ONSET - 1}", onset_reset=False),
        calibration=dict(
            alpha=ALPHA, rule="K = CEIL((N + 1)(1 - ALPHA)) OF CAL PATH MAXIMA, PER TARGET PANEL AND ARM", use=USE,
            panels="A BANK HAS TWO CUTOFFS BECAUSE EACH TARGET HAS ITS OWN NULL PANEL; NO BANK READS THE TARGET"),
        contrasts=dict(
            main=[(name, arm.name, other.name) for name, arm, other in MAIN_CONTRASTS],
            access=[(name, arm.name, other.name) for name, arm, other in ACCESS_CONTRASTS],
            comparison=COMPARISON, interval=INTERVAL, multiplicity="NONE"),
        decision="CLOSE THE D64 ADVANTAGE WHERE ITS MAIN POOLED RECALL INTERVAL REACHES ZERO OR LESS",
        profile=dict(repeats=REPEATS, roles=("DEV_FIT", "DEV_NULL", "DEV_ALT"), use="TIMING ONLY"),
        order=("DESIGN", "FIT", "CAL", "CUTOFFS", "CAL_RULES", "HOLD", "ALT"))


def design_hash():
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode()).hexdigest()


def file_digests(directory):
    """{file name: SHA-256} of the files of one output directory."""
    return {path.name: file_digest(path) for path in sorted(directory.iterdir()) if path.is_file()}


def reviewed_binding(path, digest):
    """The reviewed BINDING.json of an intact DEV profile of this exact plan; GateError on anything else."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("the binding is missing or is not the reviewed file")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("status") != DEV_COMPLETE or record.get("design_hash") != design_hash():
        raise GateError("the binding has another design, code, environment or size plan")
    found = file_digests(path.parent)
    if any(found.get(name) != value for name, value in record["files"].items()):
        raise GateError("a DEV file changed after the binding was written")
    return record


def run_dev(output, save, begun):
    """Draw DEV roles only, then write BINDING.json, whose presence marks a completed profile."""
    rows = profile_rows(begun)
    save("PROFILE", rows)
    write_json(output / "BINDING.json", dict(
        status=DEV_COMPLETE, task=TASK, design_hash=design_hash(),
        projected_seconds=rows[0]["pilot_projected_seconds"], files=file_digests(output)))


def run_pilot(output, save, check):
    """Freeze every CAL rule before HOLD is drawn and save the full HOLD risk before ALT is drawn."""
    world, costs = make_world("FIT"), []

    def staged(role, reducers):
        found = {}
        for target in TARGETS:
            start = time.perf_counter()
            found[target] = WORKLOADS[role][0](world, role, target, SIZES[role], reducers[target], check)
            costs.append(dict(
                role=role, target=target, n_base=SIZES[role], arms=len(ARMS), seconds=time.perf_counter() - start,
                process_peak_rss_mib=peak_rss_mib()))
        return found

    save("GEOMETRY", geometry_rows(world))
    cal = staged("CAL", dict.fromkeys(TARGETS, c07.maxima))
    cuts = MappingProxyType({target: freeze_cuts(values) for target, values in cal.items()})
    save("CUTOFFS", cutoff_rows(cuts, cal))
    write_json(output / "CAL_RULES.json", cal_rules(world, cuts))
    readers = {target: reader(group) for target, group in cuts.items()}
    hold = staged("HOLD", readers)
    table = hold_rows(cuts, hold)
    save("HOLD", table)
    alt, risk = staged("ALT", readers), risk_columns(table)
    save("TARGETS", target_rows(world, SIZES["ALT"]))
    save("OUTCOMES", outcome_rows(cuts, alt, risk))
    save("PAIRED_MAIN", paired_rows(MAIN_CONTRASTS, alt, hold, risk))
    save("PAIRED_ACCESS", paired_rows(ACCESS_CONTRASTS, alt, hold, risk))
    save("COST", costs)


def main(argv=None):
    """Command-line entry point: 0 completed, 3 blocked before any final draw, 4 stopped at the ceiling."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I05 finite direction priors under an estimated null geometry.")
    modes = parser.add_subparsers(dest="mode", required=True)
    dev = modes.add_parser("dev", help="time every workload on DEV roles and write the binding")
    pilot = modes.add_parser("pilot", help="draw FIT, CAL, HOLD and ALT behind a reviewed binding")
    for command in (dev, pilot):
        command.add_argument("--output", type=Path, required=True, help="new output directory")
    pilot.add_argument("--binding", type=Path, required=True, help="BINDING.json of the reviewed DEV profile")
    pilot.add_argument("--binding-sha256", required=True, help="digest of the binding that was reviewed")
    pilot.add_argument("--max-seconds", type=float, required=True, help="ceiling on elapsed plus projected seconds")
    args = parser.parse_args(argv)
    final, gate, invocation = args.mode == "pilot", None, dict(mode=args.mode)
    if args.output.exists():
        parser.error("need a new output directory")
    if final:
        if not (math.isfinite(args.max_seconds) and args.max_seconds > 0.0):
            parser.error("--max-seconds must be finite and positive")
        try:
            binding = reviewed_binding(args.binding, args.binding_sha256)
        except GateError as error:
            parser.error(str(error))
        clock = c07.WallClock(begun, args.max_seconds)
        gate = clock.gate(binding["projected_seconds"])
        invocation.update(binding_sha256=args.binding_sha256, max_seconds=args.max_seconds)
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", dict(design(), design_hash=design_hash(), invocation=invocation))

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status, code = COMPLETE if final else DEV_COMPLETE, 0
    try:
        if not final:
            run_dev(args.output, save, begun)
            print(f"BINDING sha256 {file_digest(args.output / 'BINDING.json')}", file=sys.stderr, flush=True)
        elif gate["passed"]:
            run_pilot(args.output, save, clock.check)
        else:
            status, code = BLOCKED, 3
    except c07.WallCeilingError as stop:
        status, code = f"STOPPED_AT_THE_CEILING_BEFORE_A_{stop}_BATCH", 4
    write_json(args.output / "STATUS.json", dict(
        status=status, gate=gate, elapsed_seconds=time.perf_counter() - begun, files=file_digests(args.output)))
    print(status, file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
