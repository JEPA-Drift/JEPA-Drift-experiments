"""R29-I04: past-label direction learning against the frozen 17-direction bank in a small synthetic world.

Commands, in two separate invocations:
  python -m experiments.r29_ia_i04 dev --output DEV
  python -m experiments.r29_ia_i04 pilot --output PILOT --ready DEV/READY.json --ready-sha256 DIGEST
      --max-seconds CEILING
World: a changed world, not W101. Eight independent normal inputs, clipped at 3 SD, drive a fixed nonlinear Bernoulli
null. The alternative adds one dense direction on ticks 126..250, with both signs on shared inputs and uniforms.
Arms: the bank averages the complete capitals of 17 fixed columns, the learner is the unchanged R29-I03 predictor on
the eight bounded inputs, and the reference is told the true direction. All use one clock, start grid and p0 stratum.
Readings: hits on ticks 126..250, and secondarily 126..189. No score depends on the offset, so the useful hits and
capped loss of the short reading are those of a 64-tick episode.
Gate: on DEV roles alone, the true-p0 learner must gain five points of plus-sign recall over the bank. A failed gate
closes the route. Only the pilot command draws CAL, HOLD and ALT, after it has rechecked the gate.
Strata: DEV scores TRUE_P0 only; the final roles score both. The FIT head is frozen in both commands.
"""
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

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import first_hit, mean_interval, row_maxima
from experiments.dec27_ia_c07_run import WallCeilingError, WallClock, no_check, write_json
from experiments.dec27_ia_c14_calibration_scope import GateError, file_digest
from experiments.dec28_ia_f28_i03 import LOSS, RECALL, array_digest, episode_values, file_digests, reading
from experiments.ia_day_large_dimension import peak_rss_mb
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction_run import LENGTH, ONSET
from jepadrift.monitors.bernoulli_tilt import FROZEN_ESTIMATE, GENERATOR_TRUTH, PREDICTABLE, score_bernoulli_tilt
from jepadrift.monitors.prequential_bernoulli import (
    EMPIRICAL_EPOCH_ONLY, FEATURE_DIM, TRUE_P0_CONDITIONAL_NULL, score_prequential_logistic)
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

TASK, SCHEMA, SEED, ALPHA = "R29-I04", "R29_IA_DIRECTION_LEARNING_READY_V1", 2026122804, 0.05
FIRST_SCORED, EPISODE_TICKS, SHORT_TICKS = 65, 125, 64
OFFSET, WINDOWS = ONSET + EPISODE_TICKS, (EPISODE_TICKS, SHORT_TICKS)
SCORED_TICKS, STARTS = tuple(range(FIRST_SCORED, LENGTH + 1)), tuple(range(FIRST_SCORED, 354, 24))
ETAS = (-0.4, -0.2, -0.1, 0.1, 0.2, 0.4)
CLIP_SD, BANK_SIZE, KL_TARGET = 3.0, 1 + 2 * FEATURE_DIM, 0.02
DIRECTION = tuple(weight / math.sqrt(141.0) for weight in (5.0, -4.0, 3.0, -5.0, 4.0, -3.0, 5.0, -4.0))
ORIENTATIONS = MappingProxyType(dict(PLUS=1.0, MINUS=-1.0))
ROLES = ("NORM", "FIT", "DEV_CAL", "DEV_HOLD", "DEV_ALT", "CAL", "HOLD", "ALT")
STAGES, STREAMS = MappingProxyType(dict(DEV=ROLES[2:5], FINAL=ROLES[5:])), ("INPUT", "LABEL")
ROWS = MappingProxyType(dict(NORM=4096, FIT=8192))
BASES = MappingProxyType(dict(DEV_CAL=256, DEV_HOLD=256, DEV_ALT=128, CAL=512, HOLD=1024, ALT=128))
BATCH, RIDGE, NEWTON_STEPS = 64, 1.0, 25
TRUE_P0, FITTED_P0 = "TRUE_P0", "FITTED_P0"
BANK, LEARNER, ORACLE = "FIXED_BANK17", "PREQUENTIAL_LEARNER", "TRUE_DIRECTION"
ARMS = MappingProxyType({BANK: PREDICTABLE, LEARNER: PREDICTABLE, ORACLE: GENERATOR_TRUTH})
STRATA = MappingProxyType({
    TRUE_P0: (GENERATOR_TRUTH, TRUE_P0_CONDITIONAL_NULL), FITTED_P0: (FROZEN_ESTIMATE, EMPIRICAL_EPOCH_ONLY)})
CELLS, CONTRASTS = tuple(product(STRATA, ARMS)), ((LEARNER, BANK), (LEARNER, ORACLE))
STAGE_STRATA = MappingProxyType(dict(DEV=(TRUE_P0,), FINAL=tuple(STRATA)))
GATE_POINTS = 5
GATE_RULE = "TRUE-P0 LEARNER MINUS BANK, PLUS SIGN, USEFUL HITS ON TICKS 126..250 AT OWN 5% CUTS: AT LEAST 5 POINTS"
CLOSED, PASSED = "CLOSED_AT_THE_DEV_GATE", "DEV_GATE_PASSED_FINAL_PILOT_PENDING"
COMPLETE, BLOCKED = "FINAL_PILOT_COMPLETE_FOR_REVIEW", "BLOCKED_BY_THE_RUNTIME_GATE_BEFORE_ANY_FINAL_DRAW"
REFUSED = "REFUSED_WORLD_DIFFERS_FROM_THE_DEV_WORLD"
WORLD_LABEL = "CHANGED WORLD: SYNTHETIC EIGHT-INPUT STAND-IN, NOT W101; NO ENCODER, CHECKPOINT OR NATIVE DATA"
L07_COMMIT = "d9a830412b5a6e2b6d63da8f56d3e2bb3acaf475"
L07_FINDING = (
    "F28-L07 ON W101 STANDS: AT MOST 7 OF 128 USEFUL HITS IN EVERY UNKNOWN-DIRECTION ARM, 48 TO 59 WITH THE TRUE "
    "DIRECTION. THIS WORLD NEITHER REPLACES THAT DIRECTION-ACCESS GAP NOR REOPENS ITS FINITE-BANK ROUTE")
LIMITS = (
    "ONE SYNTHETIC WORLD, DIRECTION, NORM DRAW AND FIT DRAW; INTERVALS DO NOT COVER OTHERS",
    "TRUE_P0 READS GENERATOR TRUTH; FITTED_P0 IS EMPIRICAL FOR THIS EPOCH WITH NO LIFETIME CLAIM",
    "CUTOFFS SHARE A NOMINAL 5% RISK; ATTAINED HOLD RISKS ARE REPORTED, NOT MATCHED",
    "TRUE_DIRECTION IS PRIVILEGED; A DEV GAIN IS NECESSARY BEFORE L4 AND IS NO PROOF OF SUPERIORITY")
REPO = Path(__file__).resolve().parents[1]
PINS = MappingProxyType({
    "jepadrift/monitors/prequential_bernoulli.py": "7b1f3c6decbf5d451106b5a83eb9f457c6b4be51727b9d2b80332c66ca3c309a",
    "jepadrift/monitors/bernoulli_tilt.py": "bce2489721b8d53fb77c7233b86666c35b0e1ea1894edf4fe67276b273bd264a"})
CODE = (
    *PINS, "experiments/r29_ia_i04.py", "experiments/dec28_ia_f28_i03.py", "experiments/audit_shape_runner.py",
    "experiments/pca_ia_continuous.py", "experiments/pca_info_direction_run.py")


class Run:
    """One output directory, the ordered ledger of its draws and saved tables, and its scoring costs."""

    def __init__(self, output, check=no_check):
        self.output, self.check, self.order, self.costs = output, check, [], []

    def note(self, event, name, count, digest=""):
        """Append one ledger row; the step numbers are the evidence of role order."""
        self.order.append(dict(step=len(self.order) + 1, event=event, name=name, count=count, sha256=digest))

    def save(self, name, rows):
        """Write one aggregate table, then log its digest."""
        path = self.output / f"{name}.csv"
        save_fair_csv(pd.DataFrame(rows), path)
        self.note("SAVED", name, len(rows), file_digest(path))


@dataclass(frozen=True, eq=False)
class World:
    """Frozen bank moments (17,), fitted null head (9,), and signed shift sizes with the KL each attains on NORM."""
    center: np.ndarray
    scale: np.ndarray
    head: np.ndarray
    amplitude: np.ndarray
    norm_kl: np.ndarray

    def __post_init__(self):
        for name, values in vars(self).items():
            if not np.isfinite(values).all():
                raise ValueError(f"world {name} must be finite")
            values.setflags(write=False)

    def digest(self):
        """SHA-256 over every frozen parameter."""
        return array_digest(*vars(self).values())


def generator(role, base, stream):
    """Local generator of one keyed stream."""
    key = (ROLES.index(role) + 1, base, STREAMS.index(stream) + 1)
    return np.random.default_rng(np.random.SeedSequence(SEED, spawn_key=key))


def draw(role, bases, rows):
    """(contexts (bases, rows, 8) in [-1, 1], label uniforms (bases, rows)) of one role; every random draw is here."""
    inputs = np.stack([generator(role, base, "INPUT").standard_normal((rows, FEATURE_DIM)) for base in bases])
    uniforms = np.stack([generator(role, base, "LABEL").random(rows) for base in bases])
    return np.clip(inputs, -CLIP_SD, CLIP_SD) / CLIP_SD, uniforms


def probability(log_odds):
    """Bernoulli mean at finite log-odds."""
    return 1.0 / (1.0 + np.exp(-log_odds))


def raw_columns(contexts):
    """(..., 17) constant, eight bounded inputs and their squares, before centring."""
    return np.concatenate([np.ones(contexts.shape[:-1] + (1,)), contexts, contexts ** 2], axis=-1)


def bank_columns(world, contexts):
    """(..., 17) directions of the frozen bank at its NORM centre and scale."""
    return (raw_columns(contexts) - world.center) / world.scale


def dense_direction(columns):
    """Generator truth: a unit combination of the eight standardized linear columns; of the arms, only ORACLE reads it."""
    return columns[..., 1:1 + FEATURE_DIM] @ np.array(DIRECTION)


def true_log_odds(contexts):
    """Generator null log-odds; the product term lies outside the fitted head."""
    z = CLIP_SD * contexts
    return -0.4 + 0.6 * z[..., 0] - 0.4 * z[..., 1] + 0.3 * z[..., 2] * z[..., 3]


def fitted_log_odds(head, contexts):
    """Log-odds of the frozen fitted null head."""
    return head[0] + (CLIP_SD * contexts) @ head[1:]


def mean_kl(null, change):
    """Mean KL in nats per tick of the Bernoulli law at log-odds null + change from the law at null."""
    shifted = null + change
    cumulant = np.logaddexp(0.0, shifted) - np.logaddexp(0.0, null)
    return float(np.mean(probability(shifted) * change - cumulant))


def match_amplitude(null, direction):
    """(amplitude, attained KL) whose shift by amplitude * direction has the target mean KL, by bisection."""
    low, high = 0.0, 4.0
    if not mean_kl(null, high * direction) > KL_TARGET:
        raise ValueError("the KL target is outside the amplitude bracket")
    for _ in range(60):
        middle = (low + high) / 2.0
        low, high = (middle, high) if mean_kl(null, middle * direction) < KL_TARGET else (low, middle)
    return high, mean_kl(null, high * direction)


def fit_head(contexts, labels):
    """(9,) ridge logistic head on an intercept and the eight clipped inputs; raises unless Newton has converged."""
    x = np.column_stack([np.ones(len(contexts)), CLIP_SD * contexts])
    penalty, head = np.diag([0.0] + [RIDGE] * FEATURE_DIM), np.zeros(1 + FEATURE_DIM)
    for _ in range(NEWTON_STEPS):
        p = probability(x @ head)
        hessian = (x * (p * (1.0 - p))[:, None]).T @ x + penalty
        step = np.linalg.solve(hessian, x.T @ (labels - p) - penalty @ head)
        head = head + step
    if not np.abs(step).max() < 1e-8:
        raise ValueError("the fitted null head did not converge")
    return head


def make_world(run):
    """Bank moments and shift sizes from the NORM inputs alone, then the null head from independent FIT null labels."""
    run.note("DRAW", "NORM", ROWS["NORM"])
    contexts = draw("NORM", (0,), ROWS["NORM"])[0][0]
    raw, null = raw_columns(contexts), true_log_odds(contexts)
    center, scale = raw.mean(axis=0), raw.std(axis=0)
    center[0], scale[0] = 0.0, 1.0
    direction = dense_direction((raw - center) / scale)
    matched = [match_amplitude(null, sign * direction) for sign in ORIENTATIONS.values()]
    amplitude, norm_kl = np.array(matched).T.copy()
    run.note("DRAW", "FIT", ROWS["FIT"])
    contexts, uniforms = (values[0] for values in draw("FIT", (0,), ROWS["FIT"]))
    head = fit_head(contexts, (uniforms < probability(true_log_odds(contexts))).astype(float))
    return World(center, scale, head, amplitude, norm_kl)


def role_paths(world, role, bases):
    """(contexts, labels) over all ticks: one null path per base, or plus then minus ALT paths on shared draws."""
    contexts, uniforms = draw(role, bases, LENGTH)
    log_odds = true_log_odds(contexts)
    if not role.endswith("ALT"):
        return contexts, (uniforms < probability(log_odds)).astype(float)
    episode = slice(ONSET - 1, OFFSET - 1)
    change = dense_direction(bank_columns(world, contexts))[:, episode]
    labels = []
    for sign, amplitude in zip(ORIENTATIONS.values(), world.amplitude):
        shifted = log_odds.copy()
        shifted[:, episode] += sign * amplitude * change
        labels.append(uniforms < probability(shifted))
    return np.concatenate([contexts, contexts]), np.concatenate(labels).astype(float)


def tilt_path(labels, direction, access, common):
    """Start-mixture log capital of one fixed direction under the six signed tilts."""
    return score_bernoulli_tilt(labels, h=direction, eta=ETAS, h_access=access, **common).log_start_mixture


def cell_scores(world, contexts, labels, strata=tuple(STRATA)):
    """{(stratum, arm): log capital (paths, ticks)}; each stratum passes one p0 and its access label to every arm."""
    contexts, labels = contexts[:, FIRST_SCORED - 1:], labels[:, FIRST_SCORED - 1:]
    columns, scores = bank_columns(world, contexts), {}
    for stratum in strata:
        log_odds = true_log_odds(contexts) if stratum == TRUE_P0 else fitted_log_odds(world.head, contexts)
        common = dict(
            p0=probability(log_odds), event_days=SCORED_TICKS, arrival_days=SCORED_TICKS, horizon=LENGTH,
            mixture_starts=STARTS, p0_access=STRATA[stratum][0])
        bank = [tilt_path(labels, columns[..., j], ARMS[BANK], common) for j in range(BANK_SIZE)]
        scores[stratum, BANK] = np.logaddexp.reduce(bank, axis=0) - math.log(BANK_SIZE)
        scores[stratum, LEARNER] = score_prequential_logistic(labels, features=contexts, **common).log_start_mixture
        scores[stratum, ORACLE] = tilt_path(labels, dense_direction(columns), ARMS[ORACLE], common)
    if not all(np.isfinite(path).all() for path in scores.values()):
        raise ValueError("every score must be finite; a NaN would read as a missed alarm")
    return scores


def cohort(world, role, reduce, run):
    """({cell: reduce(cell, path)}, {cell: log capital at tick 250}) of one whole role, each shaped (signs, bases)."""
    n, begun, readings, capital = BASES[role], time.perf_counter(), {}, {}
    strata = STAGE_STRATA["DEV" if role in STAGES["DEV"] else "FINAL"]
    for first in range(0, n, BATCH):
        run.check(role)
        bases = range(first, min(first + BATCH, n))
        run.note("DRAW", role, len(bases))
        for cell, path in cell_scores(world, *role_paths(world, role, bases), strata).items():
            readings.setdefault(cell, []).append(reduce(cell, path).reshape(-1, len(bases)))
            capital.setdefault(cell, []).append(path[:, OFFSET - 2].reshape(-1, len(bases)))
    readings, capital = ({cell: np.concatenate(parts, axis=1) for cell, parts in group.items()}
                         for group in (readings, capital))
    run.costs.append(dict(role=role, bases=n, scored_paths=readings[CELLS[0]].size,
                          seconds=time.perf_counter() - begun))
    return readings, capital


def identity(stage, cell):
    """Stage, stratum and arm columns with the access of p0 and of the direction."""
    (stratum, arm), (p0_access, claim) = cell, STRATA[cell[0]]
    return dict(stage=stage, p0_stratum=stratum, arm=arm, p0_access=p0_access, direction_access=ARMS[arm], claim=claim)


def cut_rows(stage, cuts, maxima):
    """One row per cell: its own strict CAL rank cutoff and the CAL paths above it."""
    return [dict(identity(stage, cell), nominal_alpha=ALPHA, n_bases=maxima[cell].size, rank_k=rank, cutoff=cutoff,
                 cal_events=int((maxima[cell] > cutoff).sum())) for cell, (cutoff, rank) in cuts.items()]


def risk_rows(stage, cuts, hold, capital):
    """One row per cell: attained null crossings on ticks 65..375 with Wilson bounds, and the null log capital."""
    rows = []
    for cell, (days,) in hold.items():
        events, n = int((days > 0).sum()), len(days)
        lower, upper = wilson(events, n)
        rows.append(dict(
            identity(stage, cell), nominal_alpha=ALPHA, cutoff=cuts[cell][0], n_bases=n, events=events,
            risk=events / n, wilson_lower=lower, wilson_upper=upper,
            prealarms=reading(days, EPISODE_TICKS)["count_early"],
            **{f"first_hits_in_{w}_tick_window": reading(days, w)["count_useful"] for w in WINDOWS},
            mean_log_capital_tick_250=float(capital[cell].mean())))
    return rows


def outcome_rows(stage, cuts, alt, capital, risk):
    """One row per cell, window and sign: first-hit partition, recall, useful delay and loss at the window's cap."""
    held, rows = {(row["p0_stratum"], row["arm"]): row for row in risk}, []
    for (cell, days), window, (i, sign) in product(alt.items(), WINDOWS, enumerate(ORIENTATIONS)):
        part, n = reading(days[i], window), days.shape[1]
        lower, upper = wilson(part["count_useful"], n)
        rows.append(dict(
            identity(stage, cell), window=window, loss_cap=window, primary=window == EPISODE_TICKS and sign == "PLUS",
            orientation=sign, cutoff=cuts[cell][0], n_bases=n, **part, recall=part["count_useful"] / n,
            recall_lower=lower, recall_upper=upper, mean_capped_loss=part["total_capped_loss"] / n,
            mean_log_capital_tick_250=float(capital[cell][i].mean()), hold_events=held[cell]["events"],
            hold_bases=held[cell]["n_bases"], hold_risk=held[cell]["risk"]))
    return rows


def paired_rows(stage, alt):
    """Paired base differences of the learner per stratum, window and outcome: each sign, then their base average."""
    signs, rows = dict(PLUS=slice(0, 1), MINUS=slice(1, 2), SIGN_AVERAGE=slice(0, 2)), []
    for stratum, (arm, other), window, (sign, part) in product(STAGE_STRATA[stage], CONTRASTS, WINDOWS, signs.items()):
        first, second = (episode_values(alt[stratum, name][part], window) for name in (arm, other))
        for outcome in (RECALL, LOSS):
            change = first[outcome] - second[outcome]
            rows.append(dict(
                stage=stage, p0_stratum=stratum, arm=arm, minus=other, window=window, orientation=sign, outcome=outcome,
                n_bases=len(change), n_nonzero=int(np.count_nonzero(change)), **mean_interval(change),
                comparison="COMMON_NOMINAL_RISK_ONLY"))
    return rows


def gain_record(stage, risk, outcomes):
    """The declared gate reading of one stage, recomputed from the integer counts of its two tables."""
    def only(rows, **keys):
        found = [row for row in rows if all(row[name] == value for name, value in keys.items())]
        if len(found) != 1:
            raise GateError(f"the gate needs exactly one row with {keys}")
        return found[0]

    arms = {}
    for arm in (LEARNER, BANK):
        cell = dict(stage=stage, p0_stratum=TRUE_P0, arm=arm)
        alt, null = only(outcomes, **cell, orientation="PLUS", window=EPISODE_TICKS), only(risk, **cell)
        events, hold_bases = int(null["events"]), int(null["n_bases"])
        lower, upper = wilson(events, hold_bases)
        arms[arm] = dict(
            useful=int(alt["count_useful"]), bases=int(alt["n_bases"]), hold_events=events, hold_bases=hold_bases,
            hold_risk=events / hold_bases, hold_wilson_lower=float(lower), hold_wilson_upper=float(upper))
    n, gain = arms[BANK]["bases"], arms[LEARNER]["useful"] - arms[BANK]["useful"]
    if arms[LEARNER]["bases"] != n:
        raise GateError("the gate arms must share their bases")
    return dict(rule=GATE_RULE, stage=stage, arms=arms, gain_points=100.0 * gain / n, minimum_points=GATE_POINTS,
                reaches_minimum=100 * gain >= GATE_POINTS * n)


def run_stage(world, stage, run):
    """Gate reading of one stage; its cuts are on disk before HOLD is drawn and its risks before ALT is drawn."""
    cal, hold, alt = STAGES[stage]
    maxima, _ = cohort(world, cal, lambda cell, path: row_maxima(path), run)
    cuts = MappingProxyType({cell: strict_cutoff(values[0], ALPHA) for cell, values in maxima.items()})
    run.save("CUTS", cut_rows(stage, cuts, maxima))

    def hits(cell, path):
        return first_hit(path, cuts[cell][0])

    risk = risk_rows(stage, cuts, *cohort(world, hold, hits, run))
    run.save("RISK", risk)
    days, capital = cohort(world, alt, hits, run)
    outcomes = outcome_rows(stage, cuts, days, capital, risk)
    run.save("OUTCOMES", outcomes)
    run.save("PAIRED", paired_rows(stage, days))
    return gain_record(stage, risk, outcomes)


def profile_rows(run, setup):
    """One cost row per DEV role; the final projection scales the pooled rate by the number of strata scored."""
    rate = sum(row["seconds"] for row in run.costs) / sum(row["scored_paths"] for row in run.costs)
    rate *= len(STAGE_STRATA["FINAL"]) / len(STAGE_STRATA["DEV"])
    paths = sum(BASES[role] * (len(ORIENTATIONS) if role.endswith("ALT") else 1) for role in STAGES["FINAL"])
    return [dict(row, seconds_per_path=row["seconds"] / row["scored_paths"], setup_seconds=setup,
                 final_scored_paths=paths, final_projected_seconds=setup + rate * paths, peak_rss_mb=peak_rss_mb())
            for row in run.costs]


def world_rows(world):
    """The frozen parameters in long form: bank moments, null head, signed shift sizes and their NORM KL."""
    return [dict(quantity=name, index=i, value=float(value))
            for name, values in vars(world).items() for i, value in enumerate(values)]


def design():
    """JSON-ready frozen plan with source digests; its hash ties a DEV result to its pilot."""
    return dict(
        task=TASK, seed=SEED, world=WORLD_LABEL, prior=dict(commit=L07_COMMIT, finding=L07_FINDING), limits=LIMITS,
        key="SEEDSEQUENCE(SEED, SPAWN_KEY=(ROLE, BASE, STREAM)), CODES FROM 1", roles=ROLES, streams=STREAMS,
        rows=dict(ROWS), bases=dict(BASES), batch=BATCH,
        clock=dict(ticks=LENGTH, first_scored=FIRST_SCORED, onset=ONSET, last_shifted=OFFSET - 1, label_delay=0,
                   starts=STARTS, windows=WINDOWS, loss="TICK - 125 FOR A USEFUL HIT, ELSE THE WINDOW LENGTH"),
        null="LOGIT = -0.4 + 0.6 Z1 - 0.4 Z2 + 0.3 Z3 Z4; Z ARE N(0, I) INPUTS CLIPPED AT 3 SD",
        alternative=dict(direction=DIRECTION, kl_target=KL_TARGET, kl="ALTERNATIVE FROM NULL, PER SIGN, ON NORM ONLY",
                         signs=dict(ORIENTATIONS), pairing="SIGNS SHARE INPUTS AND LABEL UNIFORMS"),
        arms={BANK: "MEAN COMPLETE CAPITAL OVER [1, 8 INPUTS, 8 SQUARES], CENTRED AND SCALED ON NORM",
              LEARNER: "R29-I03 PREDICTOR, UNCHANGED, ON THE 8 CLIPPED INPUTS / 3; FIRST LABEL AT TICK 65",
              ORACLE: "THE GENERATOR DIRECTION WITH THE SAME TILTS AND STARTS; NO ONSET"},
        etas=ETAS, strata={name: dict(p0_access=access, claim=claim) for name, (access, claim) in STRATA.items()},
        stage_strata=dict(STAGE_STRATA),
        fitted_p0=dict(head="RIDGE LOGISTIC ON 1 AND 8 CLIPPED INPUTS", ridge=RIDGE, labels="FIT ROLE, NULL ONLY"),
        calibration=dict(alpha=ALPHA, rule="STRICT RANK CUTOFF OF CAL PATH MAXIMA, ONE PER CELL AND STAGE"),
        gate=dict(rule=GATE_RULE, points=GATE_POINTS, if_failed="CLOSE; NO FINAL ROLE, LARGER BANK OR LATENCY"),
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(REPO / name) for name in CODE})


def design_hash():
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode("utf-8")).hexdigest()


def reviewed_ready(path, digest):
    """The reviewed DEV READY.json, its gate recomputed from the saved tables; GateError unless that gate passes."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("READY.json is missing or is not the reviewed file")
    ready = json.loads(path.read_text(encoding="utf-8"))
    if ready.get("design_hash") != design_hash():
        raise GateError("READY.json has another design, code, environment or size plan")
    found = file_digests(path.parent)
    if any(found.get(name) != value for name, value in ready["files"].items()):
        raise GateError("a DEV file changed after READY.json was written")
    if ready["status"] != PASSED:
        raise GateError(f"no final role may be drawn: the DEV status is {ready['status']}")
    risk, outcomes = (pd.read_csv(path.parent / f"{name}.csv", float_precision="round_trip").to_dict("records")
                      for name in ("RISK", "OUTCOMES"))
    gate = gain_record("DEV", risk, outcomes)
    if not gate["reaches_minimum"] or gate != ready["dev_gate"]:
        raise GateError("the DEV tables do not reproduce a passing gate")
    return ready


def run_dev(run, begun):
    """READY fields of the DEV roles; a gate below its minimum closes the route here."""
    world = make_world(run)
    setup = time.perf_counter() - begun
    run.save("WORLD", world_rows(world))
    gate = run_stage(world, "DEV", run)
    profile = profile_rows(run, setup)
    run.save("PROFILE", profile)
    return dict(status=PASSED if gate["reaches_minimum"] else CLOSED, world_sha256=world.digest(), dev_gate=gate,
                final_projected_seconds=profile[0]["final_projected_seconds"])


def run_final(run, ready):
    """READY fields of the final roles in the DEV world; the final reading is descriptive and retunes nothing."""
    world = make_world(run)
    if world.digest() != ready["world_sha256"]:
        raise GateError("the rebuilt world differs from the DEV world")
    run.save("WORLD", world_rows(world))
    final = run_stage(world, "FINAL", run)
    run.save("COST", run.costs)
    return dict(status=COMPLETE, world_sha256=ready["world_sha256"], final_reading=final)


def main(argv=None):
    """Command-line entry point: 0 completed or closed at the gate, 3 blocked or refused, 4 stopped at the ceiling."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="R29-I04 synthetic direction-learning pilot.")
    modes = parser.add_subparsers(dest="mode", required=True)
    dev = modes.add_parser("dev", help="draw the DEV roles only and decide the gate")
    pilot = modes.add_parser("pilot", help="recheck a passed gate, then draw CAL, HOLD and ALT")
    for command in (dev, pilot):
        command.add_argument("--output", type=Path, required=True, help="new output directory")
    pilot.add_argument("--ready", type=Path, required=True, help="READY.json of the reviewed DEV run")
    pilot.add_argument("--ready-sha256", required=True, help="digest of the READY.json that was reviewed")
    pilot.add_argument("--max-seconds", type=float, required=True, help="ceiling on elapsed plus projected seconds")
    args = parser.parse_args(argv)
    final, ready, code = args.mode == "pilot", None, 0
    if args.output.exists():
        parser.error("need a new output directory")
    if any(file_digest(REPO / name) != pin for name, pin in PINS.items()):
        parser.error("a score kernel differs from its R29-I03 pin")
    if final:
        if not (math.isfinite(args.max_seconds) and args.max_seconds > 0.0):
            parser.error("--max-seconds must be finite and positive")
        try:
            ready = reviewed_ready(args.ready, args.ready_sha256)
        except GateError as error:
            parser.error(str(error))
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", dict(design(), design_hash=design_hash()))
    record = dict(schema=SCHEMA, task=TASK, world=WORLD_LABEL, prior_finding=L07_FINDING, limits=LIMITS,
                  design_hash=design_hash())
    clock = WallClock(begun, args.max_seconds) if final else None
    run = Run(args.output, clock.check if final else no_check)
    try:
        if not final:
            record.update(run_dev(run, begun))
        else:
            record.update(dev_gate=ready["dev_gate"], runtime_gate=clock.gate(ready["final_projected_seconds"]))
            if record["runtime_gate"]["passed"]:
                record.update(run_final(run, ready))
            else:
                record["status"], code = BLOCKED, 3
    except GateError as error:
        print(error, file=sys.stderr, flush=True)
        record["status"], code = REFUSED, 3
    except WallCeilingError as stop:
        record["status"], code = f"STOPPED_AT_THE_CEILING_BEFORE_A_{stop}_BATCH", 4
    run.save("ORDER", run.order)
    record.update(elapsed_seconds=time.perf_counter() - begun, peak_rss_mb=peak_rss_mb(),
                  files=file_digests(args.output))
    write_json(args.output / "READY.json", record)
    print(f"{record['status']} READY sha256 {file_digest(args.output / 'READY.json')}", file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
