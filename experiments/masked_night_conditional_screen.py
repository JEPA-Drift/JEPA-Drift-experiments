"""Y2 paired conditional-drift screen, one cell per invocation.

CLI: python -m experiments.masked_night_conditional_screen --cell CELL --device DEVICE
     --e0-csv CSV --e0-checkpoint-dir DIR --output CSV [--smoke]
Exit status is 0 for a published table and nonzero without a table for any error. The output
parent must exist and nothing is overwritten. The table holds aggregates and digests only.

Input: the E0 CSV and private directory of the same cell and profile, verified as in R0. No
representation is trained, and an arm that E0 rejected keeps its rows with that status.

Cohorts: heads use replicate 0 of HEAD_TRAIN and HEAD_DEV, and NORM is replicate NORM_REPLICATE.
Base b of CAL, HOLD and ALT is replicate b, shared by all arms. Both KL targets have one null
law, so null roles and heads are drawn and fitted once. The two cells share source draws, so
they are paired and not independent. A label is available at its own tick, before the next one.

Wiring: FIXED_SHARED gives every residual arm the probabilities of the RAW head. JOINT gives
each feature arm its own head, beside SCALAR and RAW controls on that same head. NO_HEAD marks
the X-only arm and the oracle.

Semantics: OUTCOME_RESIDUAL is Y - p. RAW_VECTOR_RESIDUAL and LATENT_VECTOR_RESIDUAL are
[1, B] * (Y - p). X_ONLY_NEGATIVE never sees labels. PRIVILEGED_ORACLE is a CUSUM that knows p0
and p1 from tick 1 but not the onset; no other arm receives them.

Table: HEAD rows hold the selected recipe and its HEAD_DEV scores, optimistic because HEAD_DEV
also selects. ARM rows cover CAL, HOLD and ALT at each alpha. Their loss, useful, prealarm, late
and no_alarm are means over ALT bases, and delay averages useful alarms only. CONTRAST rows are
JEPA minus a reference at one wiring, head and budget, with one difference per base and deff 1.
Read them beside hold_risk and reference_hold_risk. Rows share bases and are dependent.

Gate: if any twin of either target differs in X or in X-only scores, every ALT and CONTRAST row
of the cell is WITHHELD. HOLD risk uses no twin and stays.
"""
import argparse
import json
import time
from dataclasses import asdict, dataclass, field
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_conditional_data as y0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import (
    CLIP, DEFF, ENDPOINTS, SCALAR, VECTOR, WITHHELD, X_ONLY, NullProbabilities, PairGate,
    alt_contrast, alt_report, calibrate_scores, conditional_scores, fit_kernel, hold_risk,
    oracle_scores, pair_gate)
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HEAD_DEV, HEAD_TRAIN, HOLD, NONLINEAR_SHARED, NORM, OBS_DIM, ONSET,
    PRETRAIN, TICKS, make_world, sample_rows)
from experiments.masked_night_heads import (
    BUDGETS, CANDIDATES, DEV_ROWS, KINDS, TRAIN_ROWS, fit_head, predict_proba, sample_head_rows)
from experiments.masked_night_linear import RAW
from experiments.masked_night_monitor import (
    FIRST_TICK, LOSS_CAP, OK, WIDTHS, first_alarms, fit_reference)
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

FIXED_SHARED, JOINT, NO_HEAD = "FIXED_SHARED", "JOINT", "NO_HEAD"
HEAD, ARM, CONTRAST = "HEAD", "ARM", "CONTRAST"
ORACLE, RAW_X, ALT_NULL = "ORACLE", "RAW_X", "ALT_NULL"
FIT_NONFINITE, GATE_VALID, LABEL_DELAY = "FIT_NONFINITE", "VALID", 0
TRAIN_KEY, DEV_KEY, NORM_KEY = (HEAD_TRAIN, None), (HEAD_DEV, None), (NORM, None)
CAL_KEY, HOLD_KEY = (CAL, None), (HOLD, None)

ARM_FIELDS = (
    "wiring", "head", "budget", "form", "feature", "predictor", "semantics", "source",
    "head_sha256", "feature_state_sha256", "predictor_state_sha256")
HOLD_FIELDS = ("hold_n_base", "hold_n_alarm", "hold_n_invalid", "hold_risk")
COLUMNS = (
    "profile", "cell", "seed", "world_id", "device", "setup_sha256", "e0_recipe_sha256",
    "e0_csv_sha256", "pretrain_sha256", "head_train_sha256", "head_dev_sha256", "norm_sha256",
    "norm_replicate", "n_norm", "n_cal", "n_hold", "n_alt", "label_delay_ticks", "gate",
    "gate_x_failed", "gate_score_failed", "record", *ARM_FIELDS,
    *(f"reference_{name}" for name in ARM_FIELDS), "alpha", "role", "stratum", "kl_target",
    "kl_fit", "kl_audit", "kl_audit_se", "lam", "endpoint", "status", "n_base", "rows_sha256",
    "null_twin_sha256", "rank_level", "boundary", "n_failed", "n_invalid", *ENDPOINTS, "delay",
    "delay_status", *HOLD_FIELDS, *(f"reference_{name}" for name in HOLD_FIELDS), "delta",
    "sem", "deff", "input_dim", "active_dim", "n_candidates", "n_incomplete", "train_positive",
    "dev_positive", "head_labels_sha256", "selected_kind", "selected_l2",
    "selected_iterations", "selected_width", "selected_learning_rate", "train_log_loss",
    "train_brier", "train_n_rows", "train_n_clipped", "dev_log_loss", "dev_brier",
    "dev_n_rows", "dev_n_clipped")


@dataclass(frozen=True)
class Study:
    """R0 cohort sizes and alphas with the head label budgets of one run type."""
    screen: r0.Screen
    budgets: tuple


PRIMARY = Study(r0.PRIMARY, BUDGETS)
SMOKE = Study(r0.SMOKE, BUDGETS[:1])


class Arm(NamedTuple):
    """One score arm; predictor names the representation whose head gives p."""
    wiring: str
    head: Optional[str]
    budget: Optional[int]
    form: str
    feature: Optional[str]
    predictor: Optional[str]

    @property
    def source(self):
        """Key of the fitted head behind p, or None without one."""
        return self.predictor and (self.predictor, self.head, self.budget)

    @property
    def semantics(self):
        """What the score of this arm measures."""
        if self.form == VECTOR:
            return "RAW_VECTOR_RESIDUAL" if self.feature == RAW else "LATENT_VECTOR_RESIDUAL"
        return {SCALAR: "OUTCOME_RESIDUAL", X_ONLY: "X_ONLY_NEGATIVE",
                ORACLE: "PRIVILEGED_ORACLE"}[self.form]


X_ONLY_ARM = Arm(NO_HEAD, None, None, X_ONLY, RAW_X, None)
ORACLE_ARM = Arm(NO_HEAD, None, None, ORACLE, None, None)


@dataclass(frozen=True, eq=False)
class Features:
    """Frozen features of one E0 arm by cohort, empty unless status is COMPLETE."""
    status: str
    state_sha256: Optional[str] = None
    values: dict = field(default_factory=dict)


@dataclass(frozen=True, eq=False)
class Monitor:
    """Thresholds by alpha and first hits by (alpha, cohort), empty unless COMPLETE."""
    status: str
    failed: dict = field(default_factory=dict)
    thresholds: dict = field(default_factory=dict)
    hits: dict = field(default_factory=dict)


def score_arms(budgets):
    """Every head-based score arm, with the wiring, head and budget in its key."""
    arms = []
    for head, budget in product(KINDS, budgets):
        shared, joint = (FIXED_SHARED, head, budget), (JOINT, head, budget)
        arms.append(Arm(*shared, SCALAR, None, RAW))
        arms.extend(Arm(*shared, VECTOR, arm, RAW) for arm in e0.ARMS)
        for arm in e0.ARMS:
            arms.append(Arm(*joint, SCALAR, None, arm))
            arms.extend(Arm(*joint, VECTOR, name, arm) for name in dict.fromkeys((RAW, arm)))
    return arms


def comparisons(arms):
    """JEPA against each reference at one wiring, head and budget.

    A JOINT reference is another arm on its own head, or a control on the JEPA head.
    """
    for left in arms:
        if left.feature != JEPA:
            continue
        for right in arms:
            aligned = right[:3] == left[:3] and right != left
            if aligned and right.predictor in (left.predictor, right.feature):
                yield left, right
        yield left, X_ONLY_ARM
        yield left, ORACLE_ARM


def _stack(samples):
    return tuple(np.stack(part) for part in zip(*samples))


def draw(concepts, screen):
    """Learner-side (X, Y) by (role, KL target); null roles serve both targets under None."""
    null = concepts[0]
    if any((c.center, c.scale) != (null.center, null.scale) for c in concepts):
        raise ValueError("KL targets must share one null law to share null cohorts and heads")
    train, dev = sample_head_rows(null)
    norm = y0.sample_labeled(null, NORM, screen.n_norm, replicate=r0.NORM_REPLICATE)
    cohorts = {TRAIN_KEY: train, DEV_KEY: dev, NORM_KEY: norm}
    for key, n in ((CAL_KEY, screen.n_cal), (HOLD_KEY, screen.n_hold)):
        cohorts[key] = _stack(
            y0.sample_labeled(null, key[0], TICKS, replicate=base) for base in range(n))
    for concept in concepts:
        twins = zip(*(y0.sample_pair(concept, replicate=base) for base in range(screen.n_alt)))
        for role, samples in zip((ALT_NULL, ALT), twins):
            cohorts[role, concept.kl_target] = _stack(samples)
    return cohorts


def _represent(arm, tabled, directory, pretrain, cohorts, device):
    """Features of one verified E0 arm; a rejected arm is verified too if it has a state."""
    state, encode = tabled["state_sha256"].iloc[0], None
    if isinstance(state, str):
        encode = r0._restore(arm, directory, pretrain, state, device)
    else:
        state = None
    rejected = tabled.loc[tabled["status"] != COMPLETE, "status"]
    if len(rejected):
        return Features(rejected.iloc[0], state)
    values = {key: encode(x.reshape(-1, OBS_DIM)).reshape(*x.shape[:-1], -1)
              for key, (x, _) in cohorts.items() if key[0] != ALT_NULL}
    if not all(np.isfinite(values[key]).all() for key in (TRAIN_KEY, DEV_KEY, NORM_KEY)):
        return Features(FIT_NONFINITE, state)
    if not fit_reference(values[NORM_KEY], NORM).active.any():
        return Features(r0.NORM_CONSTANT, state)
    return Features(COMPLETE, state, values)


def fit_heads(features, labels, budgets, world_id):
    """HeadResult by (arm, head, budget), each fitted once; unusable arms have none."""
    return {(arm, head, budget): fit_head(
                head, part.values[TRAIN_KEY], labels[TRAIN_KEY], part.values[DEV_KEY],
                labels[DEV_KEY], train_role=HEAD_TRAIN, dev_role=HEAD_DEV, budget=budget,
                seed=e0.SEED, world_id=world_id)
            for (arm, part), head, budget in product(features.items(), KINDS, budgets)
            if part.status == COMPLETE}


def _source_name(source):
    return source and "/".join(map(str, source))


def _predict(head, rows):
    """P(Y = 1 | features) over the leading axes of rows, NaN where a row is nonfinite."""
    flat = rows.reshape(-1, rows.shape[-1])
    finite, p = np.isfinite(flat).all(axis=1), np.full(len(flat), np.nan)
    if finite.any():
        p[finite] = predict_proba(head, flat[finite])
    return p.reshape(rows.shape[:-1])


def null_probabilities(features, heads, keys):
    """{source: {cohort: NullProbabilities}} of every complete head on its own features."""
    table = {}
    for source, result in heads.items():
        if result.status == COMPLETE:
            name, values = _source_name(source), features[source[0]].values
            table[source] = {key: NullProbabilities(name, _predict(result.head, values[key]))
                             for key in keys}
    return table


def _scores(form, values, labels, probabilities, paths):
    """{cohort: (n, 375)} scores of one kernel fitted on NORM only; unused inputs are None."""
    inputs = {"representation": values, "labels": labels, "probabilities": probabilities}

    def at(key):
        return {name: part[key] for name, part in inputs.items() if part is not None}

    kernel = fit_kernel(form, NORM, **at(NORM_KEY))
    return {key: conditional_scores(kernel, **at(key))[0] for key in paths}


def _alarms(scores, alphas):
    """Monitor of one score arm, with thresholds from CAL only."""
    failed = {key: int(np.isnan(part).any(axis=1).sum()) for key, part in scores.items()}
    cal, bases = scores[CAL_KEY], np.arange(len(scores[CAL_KEY]))
    status = r0._cal_status({CLEAN: cal.max(axis=1)})
    if status != COMPLETE:
        return Monitor(status, failed)
    thresholds = {alpha: calibrate_scores({CLEAN: cal}, bases, role=CAL, alpha=alpha)
                  for alpha in alphas}
    hits = {(alpha, key): first_alarms(scores[key], thresholds[alpha])
            for alpha, key in product(alphas, scores) if key != CAL_KEY}
    return Monitor(COMPLETE, failed, thresholds, hits)


def _residual_monitor(arm, features, heads, probabilities, labels, paths, alphas):
    """Monitor of one head-based arm, or an empty one with the first status that blocks it."""
    used = [features[name].status for name in (arm.feature, arm.predictor) if name]
    used += [heads[arm.source].status] if arm.source in heads else []
    blocked = [status for status in used if status != COMPLETE]
    if blocked:
        return Monitor(blocked[0])
    values = features[arm.feature].values if arm.feature else None
    return _alarms(_scores(arm.form, values, labels, probabilities[arm.source], paths), alphas)


def _oracle_monitor(concept, cohorts, alphas):
    """Privileged reference and the only reader of p0 and p1, accumulating from tick 1."""
    scores = {}
    for key in (CAL_KEY, HOLD_KEY, (ALT, concept.kl_target)):
        x, y = cohorts[key]
        p0, p1 = y0.oracle_probabilities(concept, x.reshape(-1, OBS_DIM))
        scores[key], _ = oracle_scores(y, p0.reshape(y.shape), p1.reshape(y.shape))
    return _alarms(scores, alphas)


def cell_gate(raw, scores, targets):
    """One PairGate for the cell, failing each base that fails for any KL target."""
    gates = [pair_gate(raw[ALT_NULL, kl], raw[ALT, kl], scores[ALT_NULL, kl], scores[ALT, kl])
             for kl in targets]
    failed = [{base for gate in gates for base in getattr(gate, name)}
              for name in ("x_failed", "score_failed")]
    return PairGate(gates[0].n_base, *(tuple(sorted(bases)) for bases in failed))


def _cohort_sha256(cohort):
    return e0._sha256("".join(map(array_sha256, cohort)).encode())


def _head_sha256(result):
    if result is None or result.head is None:
        return None
    arrays = result.head.center, result.head.gain, *result.head.parameters
    return e0._sha256("".join(map(array_sha256, arrays)).encode())


def _describe(arm, features, heads):
    states = [features[name].state_sha256 if name in features else None
              for name in (arm.feature, arm.predictor)]
    identity = (*arm, arm.semantics, _source_name(arm.source),
                _head_sha256(heads.get(arm.source)), *states)
    return dict(zip(ARM_FIELDS, identity))


def _head_rows(features, heads, budgets):
    """Head diagnostics; the RAW head appears under both wirings because both use it."""
    users = [(FIXED_SHARED, RAW), *((JOINT, arm) for arm in e0.ARMS)]
    for (wiring, arm), head, budget in product(users, KINDS, budgets):
        source = arm, head, budget
        result = heads.get(source)
        row = {"record": HEAD, "wiring": wiring, "head": head, "budget": budget,
               "predictor": arm, "source": _source_name(source),
               "predictor_state_sha256": features[arm].state_sha256,
               "head_sha256": _head_sha256(result), "status": features[arm].status}
        if result is not None:
            incomplete = sum(c.status != COMPLETE for c in result.candidates)
            row.update(status=result.status, input_dim=result.input_dim,
                       active_dim=result.active_dim, n_candidates=len(result.candidates),
                       n_incomplete=incomplete, train_positive=result.train_counts[1],
                       dev_positive=result.dev_counts[1],
                       head_labels_sha256=result.labels_sha256)
            parts = {"selected": result.selected, "train": result.train_score,
                     "dev": result.dev_score}
            row.update({f"{prefix}_{name}": value for prefix, part in parts.items() if part
                        for name, value in asdict(part).items()})
        yield row


def _hold(monitor, alpha):
    hits = monitor.hits[alpha, HOLD_KEY]
    report = hold_risk({CLEAN: hits}, np.arange(len(hits)), role=HOLD)[CLEAN]
    return {f"hold_{name}": value for name, value in report.items()}


def _tabled(report):
    return {**report, "status": COMPLETE if report["status"] == OK else report["status"]}


def _arm_rows(fields, monitor, keys, sets, alphas, gate):
    """CAL, HOLD and ALT aggregates of one arm, without measurements if it is unusable."""
    for alpha, key in product(alphas, keys):
        role = key[0]
        row = {"record": ARM, "alpha": alpha, "role": role, "stratum": CLEAN, **sets[key],
               **fields, "status": monitor.status, "n_failed": monitor.failed.get(key)}
        if monitor.status == COMPLETE:
            threshold = monitor.thresholds[alpha]
            row.update(rank_level=threshold.rank_level, boundary=threshold.boundary)
            if role != CAL:
                row.update(_hold(monitor, alpha))
            if role == HOLD:
                row["n_invalid"] = row["hold_n_invalid"]
                row["status"] = WITHHELD if row["hold_risk"] is None else COMPLETE
            if role == ALT:
                hits = monitor.hits[alpha, key]
                row.update(_tabled(alt_report(hits, np.arange(len(hits)), gate, role=ALT)))
        yield row


def _contrast_rows(fields, monitors, key, sets, alphas, gate):
    """Left minus reference ALT endpoints on shared bases, with both attained HOLD risks."""
    usable = all(monitor.status == COMPLETE for monitor in monitors)
    for alpha, endpoint in product(alphas, ENDPOINTS):
        row = {"record": CONTRAST, "alpha": alpha, "role": ALT, "stratum": CLEAN, **sets[key],
               **fields, "endpoint": endpoint, "status": r0.PAIR_UNUSABLE}
        for prefix, monitor in zip(("", "reference_"), monitors):
            if monitor.status == COMPLETE:
                row.update({f"{prefix}{name}": value
                            for name, value in _hold(monitor, alpha).items()})
        if usable:
            left, right = (monitor.hits[alpha, key] for monitor in monitors)
            row.update(_tabled(alt_contrast(
                left, right, np.arange(len(left)), gate, role=ALT, endpoint=endpoint)))
        yield row


def evaluate(concepts, cohorts, features, study, world_id):
    """Aggregate rows and the PairGate of one cell from drawn cohorts and frozen features."""
    alphas, targets = study.screen.alphas, [concept.kl_target for concept in concepts]
    paths = [CAL_KEY, HOLD_KEY, *((ALT, kl) for kl in targets)]
    raw, labels = ({key: cohort[i] for key, cohort in cohorts.items()} for i in (0, 1))
    twins = [(ALT_NULL, kl) for kl in targets]
    x_only = _scores(X_ONLY, raw, None, None, paths + twins)
    gate = cell_gate(raw, x_only, targets)
    heads = fit_heads(features, labels, study.budgets, world_id)
    probabilities = null_probabilities(features, heads, [NORM_KEY, *paths])
    arms, scored = score_arms(study.budgets), {}
    monitors = {X_ONLY_ARM: _alarms({key: x_only[key] for key in paths}, alphas)}
    for arm in arms:
        same = arm._replace(wiring=None)
        if same not in scored:
            scored[same] = _residual_monitor(
                arm, features, heads, probabilities, labels, paths, alphas)
        monitors[arm] = scored[same]
    designs = {c.kl_target: {"kl_target": c.kl_target, "kl_fit": c.fit_kl,
                             "kl_audit": c.audit_kl, "kl_audit_se": c.audit_se, "lam": c.lam}
               for c in concepts}
    sets = {key: {"n_base": len(labels[key]), "rows_sha256": _cohort_sha256(cohorts[key])}
            for key in paths}
    for kl in targets:
        sets[ALT, kl].update(
            designs[kl], null_twin_sha256=_cohort_sha256(cohorts[ALT_NULL, kl]))
    described = {arm: _describe(arm, features, heads) for arm in (*arms, X_ONLY_ARM, ORACLE_ARM)}
    rows = list(_head_rows(features, heads, study.budgets))
    for arm, monitor in monitors.items():
        rows.extend(_arm_rows(described[arm], monitor, paths, sets, alphas, gate))
    for concept in concepts:
        key = ALT, concept.kl_target
        oracle = _oracle_monitor(concept, cohorts, alphas)
        fields = {**described[ORACLE_ARM], **designs[concept.kl_target]}
        rows.extend(_arm_rows(fields, oracle, [CAL_KEY, HOLD_KEY, key], sets, alphas, gate))
        for left, right in comparisons(arms):
            pair = monitors[left], oracle if right == ORACLE_ARM else monitors[right]
            reference = {f"reference_{name}": v for name, v in described[right].items()}
            rows.extend(_contrast_rows(
                {**described[left], **reference}, pair, key, sets, alphas, gate))
    return rows, gate


def setup_payload(study):
    """Every fixed choice of one run type, as JSON types."""
    return {**asdict(study), "seed": e0.SEED, "norm_replicate": r0.NORM_REPLICATE,
            "ticks": TICKS, "onset": ONSET, "first_tick": FIRST_TICK, "widths": WIDTHS,
            "loss_cap": LOSS_CAP, "clip": CLIP, "deff": DEFF, "stratum": CLEAN,
            "label_delay_ticks": LABEL_DELAY, "kl_targets": y0.KL_TARGETS,
            "design_rows": y0.DESIGN_ROWS, "head_train_rows": TRAIN_ROWS,
            "head_dev_rows": DEV_ROWS, "wirings": (FIXED_SHARED, JOINT), "arms": e0.ARMS,
            "heads": {kind: [asdict(recipe) for recipe in CANDIDATES.get(kind, ())]
                      for kind in KINDS}}


def run_cell(cell, study, csv, directory, *, device):
    """Restore every E0 arm of one cell and screen it; returns the table and setup payload."""
    device, screen, profile = resolve_device(device), study.screen, study.screen.profile
    e0_table, manifest = r0.load_e0(csv, directory, cell, profile)
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    pretrain_sha256 = array_sha256(pretrain)
    if pretrain_sha256 != manifest["sets"][PRETRAIN]["sha256"]:
        raise ValueError("PRETRAIN rows do not reproduce the E0 digest")
    concepts = [y0.make_concept(world, kl) for kl in y0.KL_TARGETS]
    cohorts, features = draw(concepts, screen), {}
    for arm in e0.ARMS:
        started, tabled = time.perf_counter(), e0_table[e0_table["arm"] == arm]
        features[arm] = _represent(arm, tabled, directory, pretrain, cohorts, device)
        print(f"{arm} status={features[arm].status} "
              f"seconds={time.perf_counter() - started:.1f}", flush=True)
    started = time.perf_counter()
    rows, gate = evaluate(concepts, cohorts, features, study, profile.world_id)
    print(f"evaluated rows={len(rows)} seconds={time.perf_counter() - started:.1f}", flush=True)
    setup = setup_payload(study)
    identity = {
        "profile": profile.name, "cell": cell, "seed": e0.SEED, "world_id": profile.world_id,
        "device": str(device),
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "e0_recipe_sha256": manifest["recipe_sha256"], "e0_csv_sha256": manifest["csv_sha256"],
        "pretrain_sha256": pretrain_sha256,
        "head_train_sha256": _cohort_sha256(cohorts[TRAIN_KEY]),
        "head_dev_sha256": _cohort_sha256(cohorts[DEV_KEY]),
        "norm_sha256": _cohort_sha256(cohorts[NORM_KEY]), "norm_replicate": r0.NORM_REPLICATE,
        "n_norm": screen.n_norm, "n_cal": screen.n_cal, "n_hold": screen.n_hold,
        "n_alt": screen.n_alt, "label_delay_ticks": LABEL_DELAY,
        "gate": GATE_VALID if gate.valid else WITHHELD, "gate_x_failed": len(gate.x_failed),
        "gate_score_failed": len(gate.score_failed)}
    table = pd.DataFrame([{**identity, **row} for row in rows], columns=list(COLUMNS))
    return table, setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="Y2 conditional-drift screen of one cell")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--e0-csv", type=Path, required=True, help="published E0 table")
    parser.add_argument("--e0-checkpoint-dir", type=Path, required=True,
                        help="private E0 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="E0 smoke world, one budget and small cohorts with full head rows")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(
        args.cell, SMOKE if args.smoke else PRIMARY, args.e0_csv, args.e0_checkpoint_dir,
        device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"columns={','.join(table)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
