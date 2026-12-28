"""R29-L04: odd-code Page and raw C08 as one bank on three frozen W101 views.

CLI: python -m experiments.dec28_l4_r29_l04 STAGE
    synthetic  toy codes through every stage on the CPU; nothing is kept
    lock       --output JSON: every fixed choice, on the CPU; no row of a new role is drawn
    profile    RUN: every stage at the small DEV keys, with the measured cost of C08
    final      RUN --profile JSON --profile-sha256 HEX: FIT, CAL, HOLD and ALT in one call
RUN is --lock JSON --lock-sha256 HEX --source-csv CSV --checkpoint-dir DIR --device cuda:0
--code-commit SHA --results-dir DIR --private-dir DIR, with two new directories. Exit status is 0
for a complete run, which writes RUN.json last. Any mismatch raises. Nothing is trained, selected,
retuned or overwritten.

Members: PAGE_ODD is the diagonal LR-JS Page score of (phi(x) - phi(2c - x)) / 2 at the FIT1024
center c of R29-L01. C08_RAW is the F28-L09 author maximum on phi(x) in raw NORM scales.

Rules: each member alone at alpha; the larger of both tail units at its own cut at alpha; and the
earlier of both member events at alpha / 2 each. A tail unit is the empirical null survival of a
running maximum, fitted on SCORE_FIT bases of which half are CLEAN and half X2. It saturates at
log(m + 1), and a joint cut at that level never alarms. joint_cut_status says so.

Cuts: every cut is the larger of its CLEAN and X2 strict CAL ranks. No rule reads a condition, a
target or an onset, and nothing restarts.

Order: FIT.json, CAL.json, HOLD.json, ALT.json. Each stage reads the earlier records back by
digest, so HOLD and ALT use the frozen cuts only.

Pairing: views, rules, conditions and targets of a role share bases. One base is one unit, and
only sign +1 is read. The profile and the final run share the NORM and C08 FIT rows by design.

Attribution: a bank alarm is PAGE_ONLY, C08_ONLY or SIMULTANEOUS by the members above their own
applicable cut at the triggering tick.

Worst target: the worse mean of both targets for one rule. A difference of two such values has no
interval here.

Reading: one world and initialization, conditional on the fits and CAL. Attained risks differ
between rules, so every row shows them for both conditions. No cut is anytime valid.
"""
import argparse
import json
import resource
import tempfile
import time
import tracemalloc
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l09 as l09
from experiments import dec28_l4_f28_l10 as l10
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, OBS_DIM, ONSET, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift.monitors import epoch_tail_bank as tails

SCHEMA, WORK = "R29_L04_COMPLEMENT_V1", "R29-L04"
DESIGN = "ODD_PAGE_AND_RAW_C08_AS_MEMBERS_TAIL_MAXIMUM_AND_ALPHA_ALLOCATION"
SYNTHETIC, PROFILE, FINAL = "SYNTHETIC", "PROFILE", "FINAL"
FIT, SCORE_FIT, KERNEL_FIT, RUN = "FIT", "SCORE_FIT", l09.KERNEL_FIT, "RUN"
SCOPES = {SYNTHETIC: "TOY_FIXTURE_NOT_EVIDENCE", PROFILE: f28.WITNESS,
          FINAL: "SCREEN_OF_ONE_WORLD_AND_ONE_INITIALIZATION"}
VIEWS, NONE, CENTER = l09.VIEWS, l09.NONE, tp.CENTER
PAGE, C08, JOINT, UNION = RULES = (
    "PAGE_ODD", "C08_RAW", "JOINT_TAIL_MAXIMUM", "ALPHA_HALF_UNION")
MEMBERS, CLOCK = (PAGE, C08), tails.ScoringClock(monitor.FIRST_TICK, TICKS)
HALF, BUDGET, BATCH, COST_BASES = pc.ALPHA / 2, (48, 15), 16, 8
CUTS = {"PAGE_ALPHA": (0, pc.ALPHA), "C08_ALPHA": (1, pc.ALPHA), "JOINT_ALPHA": (2, pc.ALPHA),
        "PAGE_HALF": (0, HALF), "C08_HALF": (1, HALF)}
RULE_CUTS = {
    PAGE: {"page": "PAGE_ALPHA"}, C08: {"c08": "C08_ALPHA"}, JOINT: {"joint": "JOINT_ALPHA"},
    UNION: {"page": "PAGE_HALF", "c08": "C08_HALF"}}
HITS = (*RULES, "JOINT_PAGE", "JOINT_C08", "UNION_PAGE", "UNION_C08")
MEMBER_HITS = {JOINT: [4, 5], UNION: [6, 7]}
CONTRIBUTIONS = ("NONE", "PAGE_ONLY", "C08_ONLY", "SIMULTANEOUS")
PASSES = {PAGE: 2, C08: 1, JOINT: 2, UNION: 2}
COSTS = {
    PAGE: ("encode_both", "page"), C08: ("encode_raw", "c08"),
    JOINT: ("encode_both", "page", "c08", "tail"), UNION: ("encode_both", "page", "c08")}
PAIRS = ((JOINT, UNION), (JOINT, PAGE), (JOINT, C08), (UNION, PAGE), (UNION, C08))
WORST, WORST_CONTRAST = "WORST_TARGET", "WORST_TARGET_CONTRAST"
WORSE = {b15.BEFORE_OFFSET: min, f28.USEFUL_LOSS: max, tp.EPISODE_LOSS: max}
TAGS = {CLEAN: "clean", PRIVATE_SCALE_X2: "x2"}
BAND = range(4960000, 4970000)
FIT_KEYS = {NORM: b01.Key(NORM, 4960000, 32), KERNEL_FIT: b01.Key(NORM, 4960100, 1)}
PLANS = {
    FINAL: {
        **FIT_KEYS, SCORE_FIT: b01.Key(DIAG, 4960200, 256), CAL: b01.Key(CAL, 4961000, 512),
        HOLD: b01.Key(HOLD, 4962000, 1024), ALT: b01.Key(ALT, 4964000, 128)},
    PROFILE: {
        **FIT_KEYS, SCORE_FIT: b01.Key(DIAG, 4965200, 16), CAL: b01.Key(DIAG, 4965300, 40),
        HOLD: b01.Key(DIAG, 4965400, 8), ALT: b01.Key(ALT, 4965500, 4)},
    SYNTHETIC: {
        NORM: b01.Key(NORM, 4969000, 8), KERNEL_FIT: b01.Key(NORM, 4969100, 1),
        SCORE_FIT: b01.Key(DIAG, 4969200, 16), CAL: b01.Key(DIAG, 4969300, 40),
        HOLD: b01.Key(DIAG, 4969400, 8), ALT: b01.Key(ALT, 4969500, 6)}}
REUSE = {
    "fit": "PROFILE_AND_FINAL_SHARE_NORM_AND_KERNEL_FIT_ROWS_AND_MUST_REPEAT_THEIR_DIGESTS",
    "bases": "ALL_VIEWS_RULES_CONDITIONS_AND_TARGETS_OF_A_ROLE_SHARE_BASES",
    "score_fit": "CLEAN_AND_X2_HALVES_HAVE_DISTINCT_BASES",
    "reflection": "2C_MINUS_X_IS_A_FUNCTION_OF_THE_SAME_ROW_AND_NO_NEW_BASE",
    "center_fit": "HISTORICAL_F28_L01_STREAM_QUALIFIED_IN_R29_L01",
    "targets": "REGISTERED_W101_TARGETS_OF_F28_L09"}
STOP = ("CLOSE_THE_COMBINATION_IF_BOTH_TARGETS_WORSEN_OR_IT_ADDS_NO_USEFUL_COMPLEMENTARITY_OVER_"
        "ALPHA_ALLOCATION")
COST_SCOPE = "MEDIAN_WALL_TIME_PER_PATH_OF_ONE_BATCH_WITHOUT_DRAWING_OR_CUT_COMPARISON"


class ViewFit(NamedTuple):
    """Odd and raw NORM maps, the C08 state and, once SCORE_FIT is read, the tail map."""
    odd: b02.Fit
    raw: b02.Fit
    kernel: l09.c08.KernelCusumFit
    tail_map: Optional[tails.EpochTailMap] = None


class Job(NamedTuple):
    """Everything fixed before CAL: plan, inputs, fits, measured cost, provenance and places."""
    plan: str
    study: l09.Study
    center: np.ndarray
    fits: dict
    members: dict
    cost: dict
    lock_sha256: str
    code_commit: str
    device: str
    results: Path
    private: Path

    @property
    def keys(self):
        """Generator keys by role."""
        return PLANS[self.plan]


class Found(NamedTuple):
    """One streamed role: {(view, target, condition): values} and input digests by cell."""
    values: dict
    inputs: dict


def check_plans():
    """Raise unless each role has its own replicates in the band, apart from the shared FIT."""
    keys = {key for plan in PLANS.values() for key in plan.values()}
    used = [base for key in keys for base in l10.key_bases(key)]
    l12._match("replicates outside the band", [base for base in used if base not in BAND], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def read_center(ready):
    """FIT1024 input center, if the historical stream still gives the qualified one."""
    center = ic.fit_centers(tg.PLANS[tg.W101], tg.NULL)[1][CENTER]
    l12._match("FIT1024 center", array_sha256(center), ready["centers"][CENTER]["sha256"])
    return center


def make_lock(ready):
    """Every choice fixed before a row of this work is drawn, with the sources behind it."""
    check_plans()
    l09.check_c08()
    out.read_exact(Path(tails.__file__), l10.PEER["kernel_sha256"])
    modules = (tp, tg, l09, l09.c08, l10, tails, ic, b01, b02, b03, kernels, b15, f28, f28r, out,
               pc, pr, pt, l12, l24, risk, d0, monitor, r0, e0, audit_metrics)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    n_cal = PLANS[FINAL][CAL].n_base
    ranks = {str(level): round(audit_metrics.rank_boundary(np.arange(n_cal), level)[1]
                               * (n_cal + 1)) for level in (pc.ALPHA, HALF)}
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "scopes": SCOPES,
        "status": "LOCKED_BEFORE_ANY_ROW_OF_A_NEW_ROLE", "band": [BAND.start, BAND.stop],
        "roles": {name: {role: ic.identity(
            key, b01.UNIT.world_id, l09.KERNEL_ROWS if role == KERNEL_FIT else TICKS)
            for role, key in plan.items()} for name, plan in PLANS.items()},
        "reuse": REUSE, "stage_order": [FIT, CAL, HOLD, ALT, RUN], "retuning": "NONE",
        "init_id": b01.UNIT.init_id, "views": VIEWS, "width": b01.WIDTH,
        "members": {
            PAGE: {"detector": l09.PAGE, "windows": kernels.WINDOWS, "codes": "ODD_ABOUT_FIT1024",
                   "latent_center": ic.ZERO},
            C08: {"detector": l09.KERNEL, "codes": "RAW", "latent_center": ic.NORM_MEAN,
                  "fit_rows": l09.KERNEL_ROWS, "block_sizes": l09.BLOCK_SIZES,
                  "reference_and_warm_start_rows": BUDGET, "port": l09.C08}},
        "score_fit": {"balance": "ALTERNATING_CLEAN_AND_X2_BASES", "unit": "TAIL_UNIT",
                      "kernel_sha256": l10.PEER["kernel_sha256"], "weights": "NONE"},
        "rules": RULE_CUTS, "cuts": CUTS, "ranks": ranks, "pairs": PAIRS, "stop": STOP,
        "policy": "LARGER_OF_BOTH_CONDITION_RANKS_WITHOUT_CONDITION_INPUT",
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY", "clock": f28.CLOCK, "endpoint": pc.PLUS,
        "conditions": b01.STRATA, "nuisance_first_tick": ONSET + 1, "kl_alt_null": b01.KL,
        "episode": [*tp.CASE, tp.CASE.last], "targets": l09.TARGETS,
        "target_sha256": l10.TARGET_SHA256, "metrics": tp.METRICS,
        "loss_caps": {"useful_loss": monitor.LOSS_CAP, "episode_loss": tp.CASE.n_changed},
        "not_run": ["SAME_REGIME_POLICY", "NAIVE_MAXIMUM_AT_A_MEMBER_CUT"],
        "cost_scope": COST_SCOPE, "ready_sha256": tp.READY_SHA256,
        "center_sha256": ready["centers"][CENTER]["sha256"],
        "encoders": {view: ready["encoders"][view] for view in VIEWS},
        "versions": ready["versions"],
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, digest, ready):
    """Raise unless the published lock has this digest and this code gives it again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock(ready)
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))


def load_study(source_csv, directory, *, device, ready, lineage):
    """Study of the three frozen W101 views, in the versions and lineage of R29-L01."""
    versions = {"torch": str(torch.__version__), "numpy": np.__version__}
    l12._match("library versions", versions, ready["versions"])
    views = l24.load_views(source_csv, directory, device=device)
    pt.check_views(views, lineage)
    tp.check_lineage(views, ready)
    world = d0.make_world(e0.SEED, b01.UNIT.world_id)
    study = l09.make_study({view: views[view] for view in VIEWS}, world, {
        "encoders": {view: ready["encoders"][view] for view in VIEWS}})
    l12._match("registered targets", study.identity["target_sha256"], l10.TARGET_SHA256)
    return study


def role_cells(role, key):
    """{(target, condition): bases} of one role; only SCORE_FIT splits its bases."""
    if role == SCORE_FIT:
        return {(NONE, condition): bases for condition, bases in l10.regime_bases(key).items()}
    targets = tuple(l09.TARGETS) if role == ALT else (NONE,)
    return {cell: l10.key_bases(key) for cell in product(targets, b01.STRATA)}


def draw(study, key, cell, bases):
    """Observed sign +1 rows (base, 375, 64) of some bases of one cell."""
    return l09.draw_batch(study, key, l09.Cell(key.role, *cell), bases)[1][:, 0]


def check_budget(view, fields):
    """Raise unless a C08 state has the accepted reference and warm-up rows."""
    found = fields["reference_rows"], fields["warm_start_rows"]
    l12._match(f"{view} C08 reference and warm-up rows", found, BUDGET)


def fit_members(study, center, plan):
    """({view: ViewFit}, sealed fields) from the NORM and C08 FIT rows of one plan alone."""
    keys = PLANS[plan]
    rows = draw(study, keys[NORM], (NONE, CLEAN), l10.key_bases(keys[NORM]))
    clean = d0.sample_rows(study.world, keys[KERNEL_FIT].role, l09.KERNEL_ROWS,
                           replicate=keys[KERNEL_FIT].first)[None]
    codes = ic.encode(study.views, rows, {CENTER: center})
    reference = ic.encode(study.views, clean, {})
    fits, sealed = {}, {}
    for view, found in codes.items():
        raw = b02.fit_geometry(found[:, 0].reshape(-1, b01.WIDTH), role=NORM)
        odd = tg.fit_zero(ic.odd(found, 1), np.abs(found).max(axis=(0, 1, 2)))
        if any(fit.status != COMPLETE or not fit.reference.active.all() for fit in (odd, raw)):
            raise ValueError(f"{view} has a constant column in NORM")
        state, attempts = l09.fit_kernel(b02.diagonal(raw, reference[view][0, 0]))
        if state is None:
            raise ValueError(f"{view} C08 FIT is refused: {attempts[-1]['reason']}")
        fields = l09.kernel_fields(state)
        if plan != SYNTHETIC:
            check_budget(view, fields)
        fits[view] = ViewFit(odd, raw, state)
        sealed[view] = {
            "odd_transform_sha256": b02.transform_sha256(odd, b02.DIAGONAL),
            "raw_transform_sha256": b02.transform_sha256(raw, b02.DIAGONAL),
            "norm_rows": raw.n_rows, "kernel_fit_rows": l09.KERNEL_ROWS,
            "kernel_fit_pairs": l09.KERNEL_ROWS * (l09.KERNEL_ROWS - 1) // 2,
            "kernel_attempts": attempts, **fields}
    inputs = {"norm_sha256": array_sha256(rows), "kernel_fit_sha256": array_sha256(clean)}
    return fits, b03._plain({"inputs": inputs, "views": sealed})


def page_scores(fit, codes):
    """(base, 375) Page scores of the odd part of codes (base, endpoint, tick, 8)."""
    return tp.score(PAGE, fit.odd, ic.odd(codes, 1))


def kernel_scores(fit, codes):
    """(base, 375) C08 author maxima of the raw codes, -inf before tick 65."""
    return l09.kernel_scores(fit.kernel, b02.diagonal(fit.raw, codes[:, 0]))


def member_scores(fit, codes):
    """(base, 375, 2) scores in the order of MEMBERS; a failed or early score raises."""
    scores = np.stack([page_scores(fit, codes), kernel_scores(fit, codes)], axis=-1)
    early, scored = scores[:, :CLOCK.first - 1], scores[:, CLOCK.first - 1:]
    if (early > 0.0).any() or not np.isfinite(scored).all():
        raise ValueError(f"members need finite scores from tick {CLOCK.first} only")
    return scores


def stream(job, role, read):
    """Found of one role, with the values that read(view, scores) keeps of every path.

    Cells on the same bases have equal rows through tick 125 and must have equal scores there.
    """
    key, cells = job.keys[role], role_cells(role, job.keys[role])
    n_base, digests, parts = len(next(iter(cells.values()))), {}, {}
    for cell in cells:
        digests[cell] = b01._stream_digest((n_base, TICKS, OBS_DIM))
    for start in range(0, n_base, BATCH):
        prefix = {}
        for cell, bases in cells.items():
            rows = draw(job.study, key, cell, bases[start:start + BATCH])
            digests[cell].update(rows.tobytes())
            codes = ic.encode(job.study.views, rows, {CENTER: job.center})
            for view, fit in job.fits.items():
                scores = member_scores(fit, codes[view])
                early = prefix.setdefault((view, bases), scores[:, :ONSET])
                if not np.array_equal(scores[:, :ONSET], early):
                    raise ValueError(f"{role} {view} scores differ before the first change")
                parts.setdefault((view, *cell), []).append(read(view, scores))
    return Found({place: np.concatenate(part) for place, part in parts.items()},
                 {" ".join(cell): digest.hexdigest() for cell, digest in digests.items()})


def cal_values(fits, view, scores):
    """(base, 3) path maxima: both raw members, then the joint tail statistic."""
    joint = tails.joint_path(scores, fits[view].tail_map).max(axis=1)
    return np.column_stack([tails.epoch_maxima(scores, CLOCK), joint])


def rule_hits(fits, cuts, view, scores):
    """(base, 8) first hits in the order of HITS, by strict crossings of the frozen cuts."""
    own, raw = cuts[view], scores[:, None]
    units = tails.tail_units(scores, fits[view].tail_map)[:, None]
    alone, joint, union = (
        l10.member_hits(values, [own[name].boundary for name in names]) for values, names in (
            (raw, ("PAGE_ALPHA", "C08_ALPHA")), (units, ("JOINT_ALPHA", "JOINT_ALPHA")),
            (raw, ("PAGE_HALF", "C08_HALF"))))
    banks = [l10.lead(members)[0] for members in (joint, union)]
    return np.column_stack([alone[:, 0], *banks, joint[:, 0], union[:, 0]])


def contributions(hits, rule):
    """(base,) index in CONTRIBUTIONS of the members that cross at the triggering tick."""
    return l10.lead(hits[:, None, MEMBER_HITS[rule]])[1][:, 0] @ np.array([1, 2])


def measure_cost(job):
    """{view: median seconds per path of each part, C08 memory} on the first NORM bases."""
    key, found = job.keys[NORM], {}
    rows = draw(job.study, key, (NONE, CLEAN), l10.key_bases(key)[:COST_BASES])
    for view, encoder in job.study.views.items():
        one, fit = {view: encoder}, job.fits[view]
        codes = ic.encode(one, rows, {CENTER: job.center})[view]
        calls = {
            "encode_raw": partial(ic.encode, one, rows, {}),
            "encode_both": partial(ic.encode, one, rows, {CENTER: job.center}),
            "page": partial(page_scores, fit, codes), "c08": partial(kernel_scores, fit, codes),
            "tail": partial(tails.joint_path, member_scores(fit, codes), fit.tail_map)}
        found[view] = {name: tg._median_seconds(call) / len(rows) for name, call in calls.items()}
        tracemalloc.start()
        calls["c08"]()
        found[view]["c08_traced_bytes"] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    return found


def save_private(job, stage, values):
    """Write the arrays of one role to the private directory; returns the file digest."""
    path = job.private / f"{stage}.npz"
    with open(path, "xb") as file:
        np.savez(file, **{"-".join(place): part for place, part in values.items()})
    return e0._sha256(path.read_bytes())


def write_record(job, stage, body):
    """Write one published JSON file once; returns its file digest."""
    path = job.results / f"{stage}.json"
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "work_item": WORK, "stage": stage, "plan": job.plan,
        "scope": SCOPES[job.plan], "lock_sha256": job.lock_sha256,
        "code_commit": job.code_commit, **body}), path)
    digest = e0._sha256(path.read_bytes())
    print(f"{job.plan} {path.name} sha256={digest}", flush=True)
    return digest


def read_record(path, digest, **expected):
    """Content of one published JSON file, if its file digest and named fields are as given."""
    data = Path(path).read_bytes()
    l12._match(f"{Path(path).name} sha256", e0._sha256(data), digest)
    body = json.loads(data)
    for name, value in {"schema": SCHEMA, **expected}.items():
        l12._match(f"{Path(path).name} {name}", body.get(name), value)
    return body


def read_stage(job, stage, digest, **expected):
    """read_record of one stage of this run."""
    return read_record(job.results / f"{stage}.json", digest, stage=stage, plan=job.plan,
                       lock_sha256=job.lock_sha256, **expected)


def cohort(job, role, found):
    """Generator coordinates and input digests of one streamed role."""
    return {**ic.identity(job.keys[role], b01.UNIT.world_id, TICKS), "input_sha256": found.inputs}


def tail_digests(job):
    """{view: digest of its tail map}."""
    return {view: fit.tail_map.sha256() for view, fit in job.fits.items()}


def run_fit(job):
    """(job with tail maps and cost, file digest of FIT.json) from SCORE_FIT null paths alone."""
    found, fits = stream(job, SCORE_FIT, lambda _, scores: scores), {}
    for view, fit in job.fits.items():
        paths = [found.values[view, NONE, condition] for condition in b01.STRATA]
        fits[view] = fit._replace(
            tail_map=tails.fit_tail_map(np.concatenate(paths), CLOCK, MEMBERS))
    job = job._replace(fits=fits)
    job = job._replace(cost=measure_cost(job))
    maxima = {place: tails.epoch_maxima(part, CLOCK) for place, part in found.values.items()}
    return job, write_record(job, FIT, {
        "study": job.study.identity, "members": job.members, "tail_maps": tail_digests(job),
        "score_fit": cohort(job, SCORE_FIT, found), "cost": job.cost, "cost_scope": COST_SCOPE,
        "private_sha256": save_private(job, SCORE_FIT, maxima)})


def run_cal(job, fit):
    """Rank CAL, write every composite cut and read it back; returns the file digest."""
    read_stage(job, FIT, fit, members=job.members, tail_maps=tail_digests(job))
    found = stream(job, CAL, partial(cal_values, job.fits))
    bases, rows = np.array(l10.key_bases(job.keys[CAL])), []
    for view, (name, (column, alpha)) in product(VIEWS, CUTS.items()):
        maxima = {condition: found.values[view, NONE, condition][:, column]
                  for condition in b01.STRATA}
        cut = monitor.calibrate(maxima, bases, role=CAL, alpha=alpha)
        rows.append({"view": view, "cut": name, **asdict(cut)})
    digest = write_record(job, CAL, {
        "fit_sha256": fit, "cohort": cohort(job, CAL, found), "cuts": rows,
        "private_sha256": save_private(job, CAL, found.values)})
    read_cuts(job, digest)
    return digest


def read_cuts(job, digest):
    """{view: {cut: Threshold}} of CAL.json, if each is the locked composite of its ranks."""
    body, n_base = read_stage(job, CAL, digest), job.keys[CAL].n_base
    read_stage(job, FIT, body["fit_sha256"], members=job.members, tail_maps=tail_digests(job))
    places = [(row["view"], row["cut"]) for row in body["cuts"]]
    l12._match("CAL cuts", places, list(product(VIEWS, CUTS)))
    cuts = {view: {} for view in VIEWS}
    for row in body["cuts"]:
        parts, alpha = row["stratum_boundaries"], CUTS[row["cut"]][1]
        boundary = max(parts.values())
        cut = monitor.Threshold(
            boundary, alpha, audit_metrics.rank_boundary(np.arange(n_base), alpha)[1],
            tuple(name for name in b01.STRATA if parts[name] == boundary), parts, n_base, TICKS)
        place = {"view": row["view"], "cut": row["cut"]}
        l12._match(f"{place} composite", row, {**place, **b03._plain(asdict(cut))})
        cuts[row["view"]][row["cut"]] = cut
    return cuts


def run_hold(job, cal):
    """Score HOLD at the cuts of CAL.json and publish the attained risks; returns the digest."""
    cuts = read_cuts(job, cal)
    found = stream(job, HOLD, partial(rule_hits, job.fits, cuts))
    risks = {(view, condition, rule): tp.alarm_fields(hits[:, column])
             for (view, _, condition), hits in found.values.items()
             for column, rule in enumerate(RULES)}
    table = build_table(job, HOLD, found, cuts, risks, cal_sha256=cal)
    private = save_private(job, HOLD, found.values)
    return write_record(job, HOLD, {
        "cal_sha256": cal, "cohort": cohort(job, HOLD, found), "hit_columns": HITS,
        "private_sha256": private, "rows": len(table),
        "csv_sha256": e0.publish(table, job.results / f"{HOLD}.csv"),
        "risks": [{"view": view, "condition": condition, "rule": rule, **fields}
                  for (view, condition, rule), fields in risks.items()]})


def run_alt(job, cal, hold):
    """(file digest, table) of ALT at the cuts of CAL.json, beside the risks of HOLD.json."""
    cuts, record = read_cuts(job, cal), read_stage(job, HOLD, hold, cal_sha256=cal)
    risks = {tuple(row.pop(name) for name in ("view", "condition", "rule")): row
             for row in record["risks"]}
    l12._match("HOLD risks", set(risks), set(product(VIEWS, b01.STRATA, RULES)))
    found = stream(job, ALT, partial(rule_hits, job.fits, cuts))
    table = build_table(job, ALT, found, cuts, risks, cal_sha256=cal, hold_sha256=hold)
    private = save_private(job, ALT, found.values)
    return write_record(job, ALT, {
        "cal_sha256": cal, "hold_sha256": hold, "cohort": cohort(job, ALT, found),
        "hit_columns": HITS, "private_sha256": private, "rows": len(table),
        "csv_sha256": e0.publish(table, job.results / f"{ALT}.csv")}), table


def attribution_fields(role, hits, rule):
    """Counts of bank alarms by contribution, for all alarms and for each ALT outcome."""
    first, found = hits[:, RULES.index(rule)], contributions(hits, rule)
    groups = {"alarm": first > 0}
    if role == ALT:
        parts = b15.outcomes(tp.CASE, first)
        groups.update(prealarm=parts["prealarm"], useful=parts["before_offset"],
                      late=parts["late"])
    return {f"n_{group}_{name.lower()}": int((mask & (found == index)).sum())
            for (group, mask), (index, name) in product(
                groups.items(), list(enumerate(CONTRIBUTIONS))[1:])}


def side(job, cuts, risks, view, rule):
    """Rule, cuts, budgets, cost and the attained HOLD risks of both conditions."""
    sealed, cost = job.members["views"][view], job.cost[view]
    page, kernel = rule != C08, rule != PAGE
    fields = {
        "rule": rule, "encoder_passes_per_row": PASSES[rule], "norm_rows": sealed["norm_rows"],
        "center_fit_rows": ic.SIZES[CENTER] if page else 0,
        "page_history_rows": CLOCK.first - 1 if page else 0,
        "c08_fit_rows": sealed["kernel_fit_rows"] if kernel else 0,
        "c08_reference_rows": sealed["reference_rows"] if kernel else 0,
        "c08_warm_start_rows": sealed["warm_start_rows"] if kernel else 0,
        "score_fit_bases": job.keys[SCORE_FIT].n_base if rule == JOINT else 0,
        "c08_seconds_per_path": cost["c08"] if kernel else 0.0,
        "seconds_per_path": sum(cost[part] for part in COSTS[rule])}
    for member, name in RULE_CUTS[rule].items():
        cut = cuts[view][name]
        fields.update({
            f"{member}_alpha": cut.alpha, f"{member}_boundary": cut.boundary,
            f"{member}_binding": " ".join(cut.binding),
            **{f"{member}_boundary_{tag}": cut.stratum_boundaries[condition]
               for condition, tag in TAGS.items()}})
    if rule == JOINT:
        raw = job.fits[view].tail_map.raw_cutoffs(fields["joint_boundary"])
        saturated = bool(np.isinf(raw).any())
        fields["joint_cut_status"] = "SATURATED" if saturated else "ATTAINABLE"
        if not saturated:
            fields.update(joint_page_raw_cut=float(raw[0]), joint_c08_raw_cut=float(raw[1]))
    for condition, tag in TAGS.items():
        found = risks[view, condition, rule]
        fields.update({f"hold_risk_{tag}": found["attained_risk"],
                       f"hold_n_alarm_{tag}": found["risk_n_alarm_base"],
                       f"hold_n_base_{tag}": found["risk_n_base"]})
    return fields


def worst_values(found, view, condition, rule):
    """{metric: {target: mean}} of one rule in one condition."""
    values = {target: tp.base_values(
        found.values[view, target, condition][:, RULES.index(rule)]) for target in l09.TARGETS}
    return {metric: {target: float(part[metric].mean()) for target, part in values.items()}
            for metric in WORSE}


def worst_rows(found, sides, shared):
    """WORST rows of every rule and their contrasts, which have no interval."""
    rows = []
    for condition, view in product(b01.STRATA, VIEWS):
        place = {**shared, "target": "WORSE_OF_BOTH", "condition": condition, "view": view}
        means = {rule: worst_values(found, view, condition, rule) for rule in RULES}
        for rule, (metric, pick) in product(RULES, WORSE.items()):
            by_target = means[rule][metric]
            worst = pick(by_target.values())
            names = [target for target, value in by_target.items() if value == worst]
            rows.append({**place, "record": WORST, **sides[view, rule], "metric": metric,
                         "worst_target": " ".join(names), "worst_value": worst,
                         **{f"value_{l09.TARGETS[target].lower()}": value
                            for target, value in by_target.items()}})
        for (left, right), (metric, pick) in product(PAIRS, WORSE.items()):
            values = [pick(means[rule][metric].values()) for rule in (left, right)]
            rows.append({
                **place, "record": WORST_CONTRAST, **pair_fields(sides, view, left, right),
                "metric": metric, "delta": values[0] - values[1], "status": COMPLETE,
                "delta_favoring_arm": "POSITIVE" if pick is min else "NEGATIVE",
                "interval": "NOT_GIVEN_FOR_A_DIFFERENCE_OF_WORST_MEANS"})
    return rows


def pair_fields(sides, view, left, right):
    """Both sides of one contrast and whether it is the comparison with alpha allocation."""
    return {"pair_role": "OVER_ALPHA_ALLOCATION" if right == UNION else "OVER_A_MEMBER",
            **sides[view, left],
            **{f"reference_{name}": value for name, value in sides[view, right].items()}}


def build_table(job, role, found, cuts, risks, **provenance):
    """ARM rows, CONTRAST rows and, for ALT, the worst-target rows; no row is filtered."""
    key, rows = job.keys[role], []
    read, describe = ((tp.alarm_values, tp.alarm_fields) if role == HOLD
                      else (tp.base_values, tp.arm_fields))
    shared = {
        "schema": SCHEMA, "plan": job.plan, "scope": SCOPES[job.plan],
        "lock_sha256": job.lock_sha256, "code_commit": job.code_commit, **provenance,
        "role": role, "generator_role": key.role, "first_replicate": key.first,
        "n_role_base": key.n_base, "endpoint": pc.PLUS, "reading": pr.READINGS[role, pc.PLUS],
        **f28.CLOCK, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}
    if role == ALT:
        shared.update(target_first_tick=tp.CASE.first, target_last_tick=tp.CASE.last)
    sides = {place: side(job, cuts, risks, *place) for place in product(VIEWS, RULES)}
    cells = list(product(role_cells(role, key), VIEWS))
    for ((target, condition), view), rule in product(cells, RULES):
        hits = found.values[view, target, condition]
        rows.append({
            **shared, "target": target, "condition": condition, "view": view, "record": r0.ARM,
            **sides[view, rule], **describe(hits[:, RULES.index(rule)]),
            **(attribution_fields(role, hits, rule) if rule in MEMBER_HITS else {})})
    for ((target, condition), view), pair in product(cells, PAIRS):
        hits = found.values[view, target, condition]
        row = {**shared, "target": target, "condition": condition, "view": view,
               "record": r0.CONTRAST, **pair_fields(sides, view, *pair)}
        rows.extend({**row, **fields} for fields in tp.contrast_fields(
            read, *(hits[:, RULES.index(rule)] for rule in pair)))
    return pd.DataFrame(rows + (worst_rows(found, sides, shared) if role == ALT else []))


def base_cells(plan, role):
    """Bases of one role of one plan, counted in every cell."""
    return sum(map(len, role_cells(role, PLANS[plan][role]).values()))


def projection(job, seconds):
    """C08 and wall time of every FINAL role at the rates measured in this profile."""
    rate = seconds[CAL] / base_cells(job.plan, CAL)
    kernel, found = sum(part["c08"] for part in job.cost.values()), {}
    for role in (SCORE_FIT, CAL, HOLD, ALT):
        cells = base_cells(FINAL, role)
        found[role] = {"base_cells": cells, "c08_paths": cells * len(VIEWS),
                       "projected_c08_seconds": cells * kernel,
                       "projected_wall_seconds": cells * rate}
    return found


def run_job(plan, study, center, *, results, private, profile=None, **identity):
    """Run every stage of one plan in its fixed order; returns the ALT table.

    profile is the checked RUN.json of the profile, whose member fits must repeat exactly.
    """
    marks = [time.perf_counter()]
    results.mkdir()
    private.mkdir(mode=0o700)
    (private / ".gitignore").write_text("*\n")
    fits, members = fit_members(study, center, plan)
    if profile is not None:
        l12._match("member fits repeat the profile", members == profile["members"], True)
    job = Job(plan, study, center, fits, members, {}, results=results, private=private, **identity)
    job, fit = run_fit(job)
    marks.append(time.perf_counter())
    cal = run_cal(job, fit)
    marks.append(time.perf_counter())
    hold = run_hold(job, cal)
    marks.append(time.perf_counter())
    alt, table = run_alt(job, cal, hold)
    marks.append(time.perf_counter())
    seconds = dict(zip((FIT, CAL, HOLD, ALT), np.diff(marks).tolist()))
    usage = {"seconds": marks[-1] - marks[0], "stage_seconds": seconds,
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if job.device.startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(job.device)
    write_record(job, RUN, {
        "status": COMPLETE, "fit_sha256": fit, "cal_sha256": cal, "hold_sha256": hold,
        "alt_sha256": alt, "members": members, "cost": job.cost, "cost_scope": COST_SCOPE,
        "usage": usage, "projection": projection(job, seconds),
        "profile_fit_sha256": None if profile is None else profile["fit_sha256"],
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}})
    return table


def report(table):
    """Print each contrast with alpha allocation beside the attained HOLD risks of both rules."""
    rows = table[(table["pair_role"] == "OVER_ALPHA_ALLOCATION")
                 & table["metric"].isin(list(WORSE))]
    for row in rows.itertuples():
        print(f"{row.condition} {row.target} {row.view} {row.rule} minus {row.reference_rule} "
              f"{row.metric} delta={row.delta} lo95={row.lo95} hi95={row.hi95} "
              f"hold_risk_clean={row.hold_risk_clean}/{row.reference_hold_risk_clean} "
              f"hold_risk_x2={row.hold_risk_x2}/{row.reference_hold_risk_x2}")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="R29-L04 odd Page and raw C08 complementarity")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    stages.add_parser("lock").add_argument("--output", type=Path, required=True, help="new file")
    paths = {"--lock": "file of stage lock", "--source-csv": "L05 table",
             "--checkpoint-dir": "private L13 directory",
             "--results-dir": "new directory of the small tables and records",
             "--private-dir": "new local directory of maxima and first hits"}
    for stage in (PROFILE, FINAL):
        options = stages.add_parser(stage.lower())
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        options.add_argument("--lock-sha256", type=pc._digest, required=True,
                             help="its published lock_sha256")
        options.add_argument("--device", required=True, help="cuda:0, for the encoders alone")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
        if stage == FINAL:
            options.add_argument("--profile", type=Path, required=True,
                                 help="RUN.json of the complete profile")
            options.add_argument("--profile-sha256", type=pc._digest, required=True,
                                 help="its file SHA-256")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    ready = tp.read_ready()
    if args.stage == "synthetic":
        digest = make_lock(ready)["lock_sha256"]
        with tempfile.TemporaryDirectory(prefix="r29-l04-") as folder:
            report(run_job(
                SYNTHETIC, l09.toy_study(), read_center(ready), lock_sha256=digest,
                code_commit=SYNTHETIC, device="cpu", results=Path(folder) / "results",
                private=Path(folder) / "private"))
    elif args.stage == "lock":
        e0._check_new(args.output)
        tp.check_parent(ready)
        read_center(ready)
        lock = make_lock(ready)
        b03.write_seal(lock, args.output)
        digest = lock["lock_sha256"]
    else:
        plan, digest, profile = args.stage.upper(), args.lock_sha256, None
        tp.check_places(parser, args.results_dir, args.private_dir)
        read_lock(args.lock, digest, ready)
        if plan == FINAL:
            profile = read_record(args.profile, args.profile_sha256, stage=RUN, plan=PROFILE,
                                  status=COMPLETE, lock_sha256=digest)
        study = load_study(args.source_csv, args.checkpoint_dir, device=args.device, ready=ready,
                           lineage=tp.check_parent(ready))
        report(run_job(
            plan, study, read_center(ready), lock_sha256=digest, code_commit=args.code_commit,
            device=args.device, results=args.results_dir, private=args.private_dir,
            profile=profile))
    print(f"stage={args.stage} lock_sha256={digest}")
    print(f"torch={torch.__version__} numpy={np.__version__} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
