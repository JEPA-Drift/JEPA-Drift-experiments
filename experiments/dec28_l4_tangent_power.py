"""R29-L02: raw, odd and tangent codes of three frozen W101 fits at one deployed Page policy.

CLI: python -m experiments.dec28_l4_tangent_power STAGE
    synthetic  toy views in the toy world through every stage; nothing is kept
    lock       --output JSON: every fixed choice, on the CPU; no NORM, CAL, HOLD or ALT row
    dev        RUN: all stages at the small DEV keys, after a causal witness
    final      RUN: NORM and CAL, the frozen cuts, HOLD, then ALT, in one call
RUN is --lock JSON --lock-sha256 HEX --source-csv CSV --checkpoint-dir DIR --tangents NPZ
--device cuda:0 --code-commit SHA --results-dir DIR --private-dir DIR, with two new directories.
Exit status is 0 for a complete run, which writes RUN.json last. Any mismatch raises. Nothing is
trained, selected, retuned or overwritten.

Codes: RAW is phi(x), ODD is (phi(x) - phi(2c - x)) / 2 and TANGENT is (x - c) J, all at width 8
of the same frozen fit. c is the FIT1024 center and J the Jacobian that R29-L01 qualified there.
PCA8 and its first four columns are affine controls, for which odd and tangent codes are raw codes
up to a constant. PCA4 is not matched in width. The odd arms of F28-L03 had the known center zero,
so equal names do not mean equal arms.

Scales: each arm has the population scale of its own codes on one fresh CLEAN NORM. RAW subtracts
its NORM mean, while ODD and TANGENT keep the nominal center zero of R29-L01.

Policy: the diagonal LR-JS Page score of sign +1, ranked by its maximum over 375 ticks. The cut of
an arm is the larger of its two strict CAL rank cuts and takes no condition. Nothing restarts at
the onset. HOLD starts only from the cuts read back from CAL.json, and ALT also needs HOLD.json.

Pairing: all arms, and both conditions of a role, share the bases. An episode adds the W101 MEAN
shift at ticks 126 to 189, and the X2 nuisance starts at tick 126 and lasts to the end.

Outcomes: a first hit is a prealarm before tick 126, useful through tick 189 and late after that. A
path without one is a miss, or invalid if its score fails first. useful_loss is the delay of a
useful hit and 125 otherwise, and episode_loss has 64 in place of 125. b15_loss ignores the offset.
mean_delay is conditional on a useful hit, so its bases differ between arms. An invalid base
withholds every mean that needs it.

Cost: median wall time of the codes of one 1,024-row batch, with host transfer, on the named
device. It leaves out the Page score, which all arms share, and the offline Jacobian.

Reading: one world and initialization, conditional on the fits and CAL. Intervals are pointwise.
Attained risks differ between arms, so every row shows them for both conditions.
"""
import argparse
import json
import resource
import tempfile
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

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
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import dec28_l4_tangent as tg
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, OBS_DIM, ONSET, TICKS)
from experiments.masked_night_reconstruction import (
    JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK = "R29_L02_TANGENT_POWER_V1", "R29-L02"
DESIGN = "RAW_ODD_AND_TANGENT_CODES_AT_ONE_COMPOSITE_PAGE_CUT"
ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "results" / "dec28_l4_r29_l01"
EVIDENCE = "d9a830412b5a6e2b6d63da8f56d3e2bb3acaf475"
READY_SHA256 = "57e31929251dd4888aab3f188e0239e63e3cc8238ad73edcf9d7ecaeca420574"
CENTER, PCA, PAGE = tg.PRIMARY_CENTER, risk.PCA, kernels.DIAGONAL
NEURAL = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA)
RAW, ODD, TANGENT = KINDS = (pc.RAW, pc.ODD, "TANGENT")
SYNTHETIC, DEV, FINAL = "SYNTHETIC", "DEV", "FINAL"
SCOPES = {SYNTHETIC: "TOY_FIXTURE_NOT_EVIDENCE", DEV: f28.WITNESS,
          FINAL: "SCREEN_OF_ONE_WORLD_AND_ONE_INITIALIZATION"}
CASE, WITNESS, RUN, SAMPLE = b15.Case("EPISODE_126_64", 126, 64), "WITNESS", "RUN", 2
BAND = range(4910000, 4920000)
RULES = {
    RAW: {"input_center": "NONE", "latent_center": ic.NORM_MEAN, "encoder_passes_per_row": 1},
    ODD: {"input_center": CENTER, "latent_center": ic.ZERO, "encoder_passes_per_row": 2},
    TANGENT: {"input_center": CENTER, "latent_center": ic.ZERO, "encoder_passes_per_row": 0}}
PARTS = {"prealarm": "n_prealarm", "before_offset": "n_useful", "late": "n_late",
         "missed": "n_miss", "invalid": "n_invalid"}
EPISODE_LOSS = "EPISODE_LOSS"
METRICS = {
    b15.BEFORE_OFFSET: "before_offset_recall", r0.PREALARM: "prealarm_rate",
    f28.USEFUL_LOSS: "useful_loss", EPISODE_LOSS: "episode_loss", r0.LOSS: "b15_loss"}
BINARY = (r0.ALARM, b15.BEFORE_OFFSET, r0.PREALARM)
REUSE = {
    "bases": "ALL_ARMS_AND_BOTH_CONDITIONS_OF_A_ROLE_SHARE_BASES_AND_INNOVATIONS",
    "reflection": "2C_MINUS_X_IS_A_FUNCTION_OF_THE_SAME_ROW_AND_NO_NEW_BASE",
    "alt_null_twin": "SAME_ALT_DRAW_FOR_GENERATOR_AND_CAUSAL_CHECKS_NEVER_AS_HOLD",
    "center_fit": "HISTORICAL_F28_L01_STREAM_THROUGH_THE_R29_L01_TANGENT",
    "target": "SAME_W101_MEAN_TARGET_AS_B03_B15_AND_F28"}
NOT_RUN = {"two_window_detector": "OPTIONAL_DIAGNOSTIC_SKIPPED",
           "frozen_random": "DIAGNOSTIC_STAYS_IN_R29_L01"}
COST_SCOPE = "CODES_OF_ONE_BATCH_WITH_HOST_TRANSFER_WITHOUT_PAGE_SCORE_OR_OFFLINE_JACOBIAN"


class Arm(NamedTuple):
    """Codes of one arm: a frozen view, RAW, ODD or TANGENT, and the leading columns kept."""
    view: str
    kind: str
    width: int


class Inputs(NamedTuple):
    """Frozen views, the qualified tangent of each neural view and their common input center."""
    views: dict
    tangents: dict
    center: np.ndarray


class Job(NamedTuple):
    """Everything fixed before CAL: inputs, NORM fits, measured cost, provenance and places."""
    plan: ic.Plan
    inputs: Inputs
    fits: dict
    norm: dict
    cost: dict
    lock_sha256: str
    code_commit: str
    device: str
    results: Path
    private: Path


class Found(NamedTuple):
    """One streamed role: {(arm, condition): values}, input digests and a few whole paths."""
    values: dict
    inputs: dict
    sample: dict


ARMS = {f"{kind}_{view}{b01.WIDTH}": Arm(view, kind, b01.WIDTH)
        for view, kind in product(NEURAL, KINDS)}
ARMS.update(RAW_PCA8=Arm(PCA, RAW, 8), RAW_PCA4=Arm(PCA, RAW, 4))
PRIMARY_PAIRS = tuple((f"{ODD}_{view}8", f"{TANGENT}_{view}8") for view in NEURAL)
PAIRS = (
    *PRIMARY_PAIRS,
    *((f"{kind}_{view}8", f"{RAW}_{view}8") for view, kind in product(NEURAL, KINDS[1:])),
    ("ODD_JEPA8", "ODD_RECONSTRUCTION8"), ("ODD_JEPA8", "ODD_SHUFFLED_JEPA8"),
    ("ODD_JEPA8", "RAW_PCA8"), ("TANGENT_JEPA8", "RAW_PCA8"), ("RAW_PCA4", "RAW_PCA8"))
PLANS = {
    FINAL: ic.Plan(FINAL, b01.UNIT.world_id, {
        NORM: b01.Key(NORM, 4910000, 32), CAL: b01.Key(CAL, 4912000, 512),
        HOLD: b01.Key(HOLD, 4914000, 1024), ALT: b01.Key(ALT, 4916000, 128)}),
    DEV: ic.Plan(DEV, b01.UNIT.world_id, {
        NORM: b01.Key(NORM, 4911000, 32), CAL: b01.Key(DIAG, 4911100, 40),
        HOLD: b01.Key(DIAG, 4911200, 8), ALT: b01.Key(ALT, 4911300, 4),
        WITNESS: b01.Key(ALT, 4911400, 2)}),
    SYNTHETIC: ic.Plan(SYNTHETIC, e0.SMOKE.world_id, {
        NORM: b01.Key(NORM, 4919000, 4), CAL: b01.Key(DIAG, 4919100, 40),
        HOLD: b01.Key(DIAG, 4919200, 8), ALT: b01.Key(ALT, 4919300, 6),
        WITNESS: b01.Key(ALT, 4919400, 2)})}


def check_domains():
    """Raise if two roles of any plans share a replicate or one leaves the reserved band."""
    used = [base for plan in PLANS.values() for key in plan.keys.values()
            for base in range(key.first, key.first + key.n_base)]
    if len(set(used)) < len(used) or not set(used) <= set(BAND):
        raise ValueError("R29-L02 roles share a replicate or leave their band")


def read_ready(path=PARENT / tg.READY_FILE):
    """Published R29-L01 qualification, if each neural FIT1024 tangent is usable here."""
    data = Path(path).read_bytes()
    l12._match("tangent READY sha256", e0._sha256(data), READY_SHA256)
    ready = json.loads(data)
    l12._match("tangent state", (ready["schema"], ready["status"], ready["primary_center"]),
               (tg.SCHEMA, tg.READY, CENTER))
    rows = {row["view"]: row for row in ready["controls"] if row["center"] == CENTER}
    expected = {"status": tg.QUALIFIED, "access": ic.DEPLOYABLE, "depends_on_truth": False,
                "width": b01.WIDTH, "center_sha256": ready["centers"][CENTER]["sha256"]}
    for view in NEURAL:
        found = {name: rows[view].get(name) for name in expected}
        l12._match(f"{view} tangent qualification", found, expected)
    return ready


def check_parent(ready):
    """F28-L01 encoder lineage, if this code still gives the whole R29-L01 lock and centers."""
    published = tg.read_published()
    lock = tg.read_lock(
        PARENT / "LOCK.json", ready["lock_sha256"], tg.PLANS[tg.W101], published)
    l12._match("tangent centers", ready["centers"], lock["centers"])
    return published["encoders"]


def check_lineage(views, ready):
    """Raise unless every loaded view is the one whose tangent R29-L01 qualified."""
    l12._match("views", list(views), list(b03.VIEWS))
    for view, name in product(views, tg.IDENTITY):
        l12._match(f"{view} {name}", views[view].fields.get(name), ready["encoders"][view][name])


def load_inputs(source_csv, directory, arrays, *, device, ready, lineage):
    """Inputs of the frozen W101 fits, in the library versions of the tangent qualification."""
    versions = {"torch": str(torch.__version__), "numpy": np.__version__}
    l12._match("library versions", versions, ready["versions"])
    stored = tg.load_tangents(PARENT / tg.READY_FILE, arrays)
    tangents = {view: stored[view, CENTER] for view in NEURAL}
    for view, tangent in tangents.items():
        l12._match(f"{view} tangent center", array_sha256(tangent.center),
                   ready["centers"][CENTER]["sha256"])
    views = l24.load_views(source_csv, directory, device=device)
    pt.check_views(views, lineage)
    check_lineage(views, ready)
    return Inputs(views, tangents, tangents[JEPA].center)


def make_lock(ready):
    """Every choice fixed before a final row, with the tangents and the sources behind it."""
    check_domains()
    modules = (tg, cr, f28, f28r, b15, b01, b02, b03, kernels, ic, pc, pr, pt, l12, l24, risk, d0,
               monitor, r0, e0, audit_metrics)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    rows = {row["view"]: row for row in ready["controls"] if row["center"] == CENTER}
    ranks = {name: [round(audit_metrics.rank_boundary(np.arange(n), pc.ALPHA)[1] * (n + 1)), n]
             for name, n in ((plan.name, plan.keys[CAL].n_base) for plan in PLANS.values())}
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "scopes": SCOPES,
        "status": "LOCKED_BEFORE_NORM_CAL_HOLD_AND_ALT",
        "roles": {plan.name: {role: ic.identity(key, plan.world_id, TICKS)
                              for role, key in plan.keys.items()} for plan in PLANS.values()},
        "band": [BAND.start, BAND.stop], "reuse": REUSE, "not_run": NOT_RUN,
        "stage_order": [NORM, CAL, "FREEZE_CUTS", HOLD, ALT], "retuning": "NONE",
        "conditions": b01.STRATA, "nuisance_first_tick": ONSET + 1, "kl_alt_null": b01.KL,
        "episode": {**CASE._asdict(), "last": CASE.last, "target": d0.MEAN},
        "arms": {name: {**arm._asdict(), **RULES[arm.kind]} for name, arm in ARMS.items()},
        "normalization": "OWN_CODES_ON_ONE_CLEAN_NORM_COHORT", "geometry": b02.DIAGONAL,
        "pairs": PAIRS, "primary_pairs": PRIMARY_PAIRS, "metrics": METRICS,
        "loss_caps": {"useful_loss": monitor.LOSS_CAP, "episode_loss": CASE.n_changed},
        "detector": PAGE, "windows": kernels.WINDOWS, "clock": f28.CLOCK,
        "endpoint": pc.PLUS, "alpha": pc.ALPHA, "rank_and_n_cal": ranks,
        "policy": "LARGER_OF_BOTH_CONDITION_CUTS_WITHOUT_CONDITION_INPUT",
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY", "cost_scope": COST_SCOPE,
        "tangent": {
            "evidence_commit": EVIDENCE, "ready_sha256": READY_SHA256, "center": CENTER,
            "lock_sha256": ready["lock_sha256"], "arrays_sha256": ready["arrays"]["sha256"],
            "center_sha256": ready["centers"][CENTER]["sha256"],
            "tangents": {view: rows[view]["tangent_sha256"] for view in NEURAL}},
        "encoders": {view: ready["encoders"][view] for view in b03.VIEWS},
        "versions": ready["versions"],
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, digest, ready):
    """Raise unless the published lock has this digest and this code gives it again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock(ready)
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))


def draw(plan, role, condition, bases, case=CASE):
    """Observed sign +1 rows (base, 375, 64) of some bases of one role in one condition."""
    key, world = plan.keys[role], d0.make_world(e0.SEED, plan.world_id)
    if key.role == ALT:
        source = b15.Source(world, *tg.target_shift(plan))
        return np.stack([b15.draw_base(source, (case, condition), base)[1][0] for base in bases])
    paths = np.stack([d0.sample_rows(world, key.role, TICKS, replicate=base) for base in bases])
    return r0.apply_stratum(paths, condition, world.nonlinear)


def encode(inputs, rows):
    """({arm: (base, tick, width) codes}, {view: largest code by column}) of raw paths."""
    neural = {view: inputs.views[view] for view in NEURAL}
    stored = {**ic.encode(neural, rows, {CENTER: inputs.center}),
              **ic.encode({PCA: inputs.views[PCA]}, rows, {})}
    codes = {}
    for name, (view, kind, width) in ARMS.items():
        if kind == TANGENT:
            found = tg.tangent_codes(inputs.tangents[view], rows)
        else:
            found = stored[view][:, 0] if kind == RAW else ic.odd(stored[view], 1)
        codes[name] = found[..., :width]
    return codes, {view: np.abs(part).max(axis=(0, 1, 2)) for view, part in stored.items()}


def fit_arms(codes, sizes):
    """{arm: b02.Fit} of NORM codes; a column that is constant in NORM raises."""
    fits = {}
    for name, arm in ARMS.items():
        if arm.kind == RAW:
            fit = b02.fit_geometry(codes[name].reshape(-1, arm.width), role=NORM)
        else:
            fit = tg.fit_zero(codes[name], sizes[arm.view])
        if fit.status != COMPLETE or not fit.reference.active.all():
            raise ValueError(f"{name} has a constant column in NORM")
        fits[name] = fit
    return fits


def score(name, fit, codes):
    """(base, 375) Page scores of one arm, zero before tick 65 and NaN from a failed tick on."""
    scores = b03.score(PAGE, fit, b02.diagonal(fit, codes))
    early, scored = scores[:, :f28.START], scores[:, f28.START:]
    if scores.shape[1] != TICKS or (early > 0.0).any() or np.isinf(scored).any():
        raise ValueError(f"{name} needs scores from tick {f28.START + 1} to {TICKS} only")
    return scores


def measure_cost(inputs, rows):
    """{view: wall times and work} of the codes of one batch, for every kind that a view has."""
    found = {}
    for name, view in inputs.views.items():
        raw = {"rows": len(rows), "repeats": tg.REPEATS, "raw_view_passes": 1,
               "raw_median_seconds": tg._median_seconds(partial(view, rows))}
        if name in inputs.tangents:
            raw.update(tg.inference_cost(
                tg.Control(view, None, {}), inputs.tangents[name], rows))
        found[name] = raw
    return found


def prepare(plan, inputs, **identity):
    """Job with the NORM fits and the cost of one NORM batch; it draws NORM alone."""
    key = plan.keys[NORM]
    rows = draw(plan, NORM, CLEAN, range(key.first, key.first + key.n_base))
    fits = fit_arms(*encode(inputs, rows))
    norm = {**ic.identity(key, plan.world_id, TICKS), "condition": CLEAN,
            "input_sha256": array_sha256(rows),
            "transforms": {name: b02.transform_sha256(fit, b02.DIAGONAL)
                           for name, fit in fits.items()}}
    cost = measure_cost(inputs, rows.reshape(-1, OBS_DIM)[:b01.ENCODE_ROWS])
    return Job(plan, inputs, fits, b03._plain(norm), cost, **identity)


def stream(job, role, read):
    """Found of one role, with the values that read(arm, scores) keeps of every path.

    Both conditions have equal rows through tick 125 and must have equal scores there.
    """
    key = job.plan.keys[role]
    bases = range(key.first, key.first + key.n_base)
    digests = {condition: b01._stream_digest((key.n_base, TICKS, OBS_DIM))
               for condition in b01.STRATA}
    parts, sample = {place: [] for place in product(ARMS, b01.STRATA)}, {}
    for start in range(0, key.n_base, b03.CHUNK):
        prefix = {}
        for condition in b01.STRATA:
            rows = draw(job.plan, role, condition, bases[start:start + b03.CHUNK])
            digests[condition].update(rows.tobytes())
            codes = encode(job.inputs, rows)[0]
            for name, fit in job.fits.items():
                scores = score(name, fit, codes[name])
                early = prefix.setdefault(name, scores[:, :ONSET])
                if not np.array_equal(scores[:, :ONSET], early, equal_nan=True):
                    raise ValueError(f"{role} {name} scores differ before the first changed row")
                parts[name, condition].append(read(name, scores))
                sample.setdefault((name, condition), (codes[name][:SAMPLE], scores[:SAMPLE]))
    return Found({place: np.concatenate(part) for place, part in parts.items()},
                 {condition: digest.hexdigest() for condition, digest in digests.items()}, sample)


def witness(job):
    """Equal leading ticks by condition, if an episode agrees with its null twin on equal rows."""
    key, leads = job.plan.keys[WITNESS], {}
    bases = range(key.first, key.first + key.n_base)
    for condition in b01.STRATA:
        same = b15.same_rows((CASE, condition), (f28.TWIN, condition))
        lead = leads[condition] = monitor._leading(same)
        episode, twin = (encode(job.inputs, draw(job.plan, WITNESS, condition, bases, case))[0]
                         for case in (CASE, f28.TWIN))
        for name, fit in job.fits.items():
            scores = [score(name, fit, codes[name])[:, :lead] for codes in (episode, twin)]
            if not (np.array_equal(episode[name][:, same], twin[name][:, same])
                    and np.array_equal(*scores)):
                raise ValueError(f"{condition} {name} reads rows outside its own past")
    return leads


def save_private(job, stage, found):
    """Write values and sample paths of one role to the private directory; returns the digest."""
    arrays, path = {}, job.private / f"{stage}.npz"
    for (name, condition), values in found.values.items():
        codes, scores = found.sample[name, condition]
        parts = {"values": values, "codes": codes, "scores": scores}
        arrays.update({f"{name}-{condition}-{part}": array for part, array in parts.items()})
    with open(path, "xb") as file:
        np.savez(file, **arrays)
    return e0._sha256(path.read_bytes())


def write_record(job, stage, body):
    """Write one published JSON file once; returns its file digest."""
    path = job.results / f"{stage}.json"
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "work_item": WORK, "stage": stage, "plan": job.plan.name,
        "scope": SCOPES[job.plan.name], "lock_sha256": job.lock_sha256,
        "code_commit": job.code_commit, **body}), path)
    digest = e0._sha256(path.read_bytes())
    print(f"{job.plan.name} {path.name} sha256={digest}", flush=True)
    return digest


def read_record(job, stage, digest):
    """Content of one published JSON file of this run, if its file digest is the given one."""
    data = (job.results / f"{stage}.json").read_bytes()
    l12._match(f"{stage}.json sha256", e0._sha256(data), digest)
    body, names = json.loads(data), ("schema", "stage", "plan", "lock_sha256")
    l12._match(f"{stage}.json identity", [body[name] for name in names],
               [SCHEMA, stage, job.plan.name, job.lock_sha256])
    return body


def cohort(job, role, found):
    """Generator coordinates and input digests of one streamed role."""
    return {**ic.identity(job.plan.keys[role], job.plan.world_id, TICKS),
            "input_sha256": found.inputs}


def run_cal(job):
    """Rank CAL, write every composite cut and read it back; returns the file digest."""
    found, key = stream(job, CAL, b03._maxima), job.plan.keys[CAL]
    bases, cuts = np.arange(key.first, key.first + key.n_base), {}
    for name in ARMS:
        maxima = {condition: found.values[name, condition][:, None] for condition in b01.STRATA}
        cuts[name] = pc.calibrate(maxima, bases)[pc.PLUS]
    digest = write_record(job, CAL, {
        "norm": job.norm, "cohort": cohort(job, CAL, found), "cost": job.cost,
        "cost_scope": COST_SCOPE, "private_sha256": save_private(job, CAL, found),
        "cuts": [{"arm": name, "cut": asdict(cut)} for name, cut in cuts.items()]})
    l12._match("cuts read back", read_cuts(job, digest), cuts)
    return digest


def read_cuts(job, digest):
    """{arm: Threshold} of CAL.json, if NORM is its own and each cut is the locked composite."""
    body = read_record(job, CAL, digest)
    l12._match("CAL NORM", body["norm"], job.norm)
    l12._match("CAL arms", [row["arm"] for row in body["cuts"]], list(ARMS))
    cuts, n_base = {}, job.plan.keys[CAL].n_base
    for row in body["cuts"]:
        cut = cr.threshold(row["cut"]["stratum_boundaries"], n_base)
        l12._match(f"{row['arm']} composite cut", row["cut"], b03._plain(asdict(cut)))
        cuts[row["arm"]] = cut
    return cuts


def _hits(cuts, name, scores):
    return monitor.first_alarms(scores, cuts[name])


def run_hold(job, cal):
    """Score HOLD at the cuts of CAL.json and publish the attained risks; returns the digest."""
    cuts = read_cuts(job, cal)
    found = stream(job, HOLD, partial(_hits, cuts))
    risks = {place: alarm_fields(hits) for place, hits in found.values.items()}
    table = build_table(job, HOLD, found, cuts, risks, cal_sha256=cal)
    private = save_private(job, HOLD, found)
    return write_record(job, HOLD, {
        "cal_sha256": cal, "cohort": cohort(job, HOLD, found), "private_sha256": private,
        "csv_sha256": e0.publish(table, job.results / f"{HOLD}.csv"), "rows": len(table),
        "risks": [{"arm": name, "condition": condition, **fields}
                  for (name, condition), fields in risks.items()]})


def run_alt(job, cal, hold):
    """(file digest, table) of ALT at the cuts of CAL.json, beside the risks of HOLD.json."""
    cuts, record = read_cuts(job, cal), read_record(job, HOLD, hold)
    l12._match("HOLD cal_sha256", record["cal_sha256"], cal)
    risks = {(row.pop("arm"), row.pop("condition")): row for row in record["risks"]}
    l12._match("HOLD arms", list(risks), list(product(ARMS, b01.STRATA)))
    found = stream(job, ALT, partial(_hits, cuts))
    table = build_table(job, ALT, found, cuts, risks, cal_sha256=cal, hold_sha256=hold)
    private = save_private(job, ALT, found)
    target = tg.target_shift(job.plan)[0]
    return write_record(job, ALT, {
        "cal_sha256": cal, "hold_sha256": hold, "cohort": cohort(job, ALT, found),
        "target_sha256": risk._json_sha256(asdict(target)), "private_sha256": private,
        "csv_sha256": e0.publish(table, job.results / f"{ALT}.csv"), "rows": len(table)}), table


def alarm_values(hits):
    """{ALARM: (base,) indicators} of HOLD first hits, NaN for an invalid base."""
    return {r0.ALARM: np.where(hits == monitor.INVALID, np.nan, hits > 0)}


def alarm_fields(hits):
    """Attained-risk counts of HOLD first hits, with the risk withheld beside an invalid base."""
    return f28r.null_risk(pc.PLUS, hits[:, None])


def base_values(hits):
    """{metric: (base,) values} of episode first hits, NaN in every metric for an invalid base."""
    found = f28r.base_values(CASE, pc.PLUS, hits[:, None])
    useful, loss = found[b15.BEFORE_OFFSET], found[f28.USEFUL_LOSS]
    found[EPISODE_LOSS] = np.where(useful == 0.0, float(CASE.n_changed), loss)
    return {metric: found[metric] for metric in METRICS}


def arm_fields(hits):
    """Exhaustive first-hit partition, means with intervals and the delay of useful hits."""
    found = b15.outcomes(CASE, monitor._checked_hits(hits, TICKS))
    members = np.sum([found[part] for part in PARTS], axis=0)
    if not (members == 1).all():
        raise ValueError("first-hit partition must hold every base exactly once")
    fields = {"n_base": len(hits)}
    fields.update({name: int(found[part].sum()) for part, name in PARTS.items()})
    for metric, values in base_values(hits).items():
        name, measured = METRICS[metric], b03.contrast(metric, values, np.zeros(len(hits)))
        fields[name] = measured.get("delta")
        fields.update({f"{name}_{end}": measured.get(end) for end in ("se", "lo95", "hi95")})
    useful, withheld = found["before_offset"], found["invalid"].any()
    if useful.any() and not withheld:
        fields["mean_delay"] = float((hits[useful] - CASE.first + 1).mean())
    return {**fields, "status": risk.WITHHELD if withheld else COMPLETE}


def contrast_fields(read, left, right):
    """One paired row per metric for the first hits of two arms on the same ordered bases."""
    values, reference, rows = read(left), read(right), []
    for metric, part in values.items():
        binary = b03.ALARM_ANY if metric in BINARY else metric
        rows.append({
            "metric": metric,
            "delta_favoring_arm": "POSITIVE" if metric == b15.BEFORE_OFFSET else "NEGATIVE",
            **b03.contrast(binary, part, reference[metric])})
    return rows


def side(job, cuts, risks, name):
    """Arm, cut, measured cost and the attained HOLD risks of both conditions."""
    arm, cut, cost = ARMS[name], cuts[name], job.cost[ARMS[name].view]
    local = arm.kind == TANGENT or arm.view == PCA
    fields = {
        "arm": name, **arm._asdict(), **RULES[arm.kind],
        "transform_sha256": job.norm["transforms"][name], "boundary": cut.boundary,
        "binding_conditions": " ".join(cut.binding), "cost_rows": cost["rows"],
        "code_device": "cpu" if local else job.device,
        "code_median_seconds": cost[f"{arm.kind.lower()}_median_seconds"],
        "tangent_multiply_adds_per_row": (
            cost["tangent_multiply_adds_per_row"] if arm.kind == TANGENT else None)}
    for condition, tag in cr.TAGS.items():
        found = risks[name, condition]
        fields.update({
            f"boundary_{tag}": cut.stratum_boundaries[condition],
            f"hold_risk_{tag}": found["attained_risk"],
            f"hold_n_alarm_{tag}": found["risk_n_alarm_base"],
            f"hold_n_invalid_{tag}": found["risk_n_invalid_base"]})
    return fields


def build_table(job, role, found, cuts, risks, **provenance):
    """ARM rows of every arm, then CONTRAST rows of every pair; no row is filtered."""
    key, rows = job.plan.keys[role], []
    read, describe = (alarm_values, alarm_fields) if role == HOLD else (base_values, arm_fields)
    shared = {
        "schema": SCHEMA, "plan": job.plan.name, "scope": SCOPES[job.plan.name],
        "lock_sha256": job.lock_sha256, "code_commit": job.code_commit, **provenance,
        "role": role, "generator_role": key.role, "first_replicate": key.first,
        "detector": PAGE, "alpha": pc.ALPHA, "endpoint": pc.PLUS,
        "reading": pr.READINGS[role, pc.PLUS], **f28.CLOCK, "cost_scope": COST_SCOPE,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED}
    if role == ALT:
        shared.update(target_first_tick=CASE.first, target_last_tick=CASE.last)
    for condition, name in product(b01.STRATA, ARMS):
        rows.append({**shared, "condition": condition, "record": r0.ARM,
                     **side(job, cuts, risks, name), **describe(found.values[name, condition])})
    for condition, pair in product(b01.STRATA, PAIRS):
        left, right = (side(job, cuts, risks, name) for name in pair)
        row = {**shared, "condition": condition, "record": r0.CONTRAST,
               "pair_role": "PRIMARY" if pair in PRIMARY_PAIRS else "SECONDARY",
               "dim_matched": left["width"] == right["width"], **left,
               **{f"reference_{name}": value for name, value in right.items()}}
        hits = (found.values[name, condition] for name in pair)
        rows.extend({**row, **fields} for fields in contrast_fields(read, *hits))
    return pd.DataFrame(rows)


def run_job(plan, inputs, *, results, private, **identity):
    """Run every stage of one plan in its fixed order; returns the ALT table."""
    started = time.perf_counter()
    results.mkdir()
    private.mkdir(mode=0o700)
    (private / ".gitignore").write_text("*\n")
    job = prepare(plan, inputs, results=results, private=private, **identity)
    leads = witness(job) if WITNESS in plan.keys else None
    marks = [time.perf_counter()]
    cal = run_cal(job)
    marks.append(time.perf_counter())
    hold = run_hold(job, cal)
    marks.append(time.perf_counter())
    alt, table = run_alt(job, cal, hold)
    marks.append(time.perf_counter())
    usage = {"seconds": marks[-1] - started,
             "stage_seconds": dict(zip((CAL, HOLD, ALT), np.diff(marks).tolist())),
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if job.device.startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(job.device)
    write_record(job, RUN, {
        "status": COMPLETE, "cal_sha256": cal, "hold_sha256": hold, "alt_sha256": alt,
        "witness_equal_ticks": leads, "usage": usage,
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}})
    return table


def toy_inputs():
    """Three curved views and an affine one, with the exact Jacobian at a toy FIT1024 center."""
    center = ic.fit_centers(ic.PLANS[ic.SYNTHETIC], tg.NULL)[1][CENTER]
    features = {JEPA: lambda values: torch.tanh(values) + 0.2 * values ** 2,
                RECONSTRUCTION: torch.tanh, SHUFFLED_JEPA: torch.sin, PCA: lambda values: values}
    views, tangents, axes = {}, {}, np.eye(OBS_DIM)
    for index, (name, call) in enumerate(features.items()):
        loadings = axes[:, 8 * index:8 * index + 8] + axes[:, -8:]
        smooth = tg.SmoothMap(
            call, np.zeros(OBS_DIM), np.ones(OBS_DIM), np.zeros(OBS_DIM), loadings)
        views[name] = partial(tg.evaluate, smooth)
        if name in NEURAL:
            tangents[name] = tg.make_tangent(center, tg.jacobian(smooth, center)[1])
    return Inputs(views, tangents, center)


def report(table):
    """Print every primary contrast beside the attained HOLD risks of both arms."""
    rows = table[(table["record"] == r0.CONTRAST) & (table["pair_role"] == "PRIMARY")]
    for row in rows.itertuples():
        print(f"{row.condition} {row.arm} minus {row.reference_arm} {row.metric} "
              f"delta={row.delta} lo95={row.lo95} hi95={row.hi95} hold_risk_clean="
              f"{row.hold_risk_clean}/{row.reference_hold_risk_clean} hold_risk_x2="
              f"{row.hold_risk_x2}/{row.reference_hold_risk_x2}")


def check_places(parser, results, private):
    """Refuse existing, nested or, for private arrays, repository directories."""
    found, hidden = results.resolve(), private.resolve()
    if found in (hidden, *hidden.parents) or hidden in found.parents:
        parser.error("--results-dir and --private-dir must be separate directories")
    if ROOT in (hidden, *hidden.parents):
        parser.error("--private-dir must be outside the repository")
    for path in (results, private):
        e0._check_new(path)


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="R29-L02 raw, odd and tangent power screen")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    stages.add_parser("lock").add_argument("--output", type=Path, required=True, help="new file")
    paths = {"--lock": "file of stage lock", "--source-csv": "L05 table",
             "--checkpoint-dir": "private L13 directory",
             "--tangents": "private R29-L01 array file",
             "--results-dir": "new directory of the small tables and records",
             "--private-dir": "new local directory of first hits and sample paths"}
    for stage in (DEV, FINAL):
        options = stages.add_parser(stage.lower())
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        options.add_argument("--lock-sha256", type=pc._digest, required=True,
                             help="its published lock_sha256")
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    ready = read_ready()
    if args.stage == "synthetic":
        digest = make_lock(ready)["lock_sha256"]
        with tempfile.TemporaryDirectory(prefix="r29-l02-") as folder:
            report(run_job(
                PLANS[SYNTHETIC], toy_inputs(), lock_sha256=digest, code_commit=SYNTHETIC,
                device="cpu", results=Path(folder) / "results", private=Path(folder) / "private"))
    elif args.stage == "lock":
        e0._check_new(args.output)
        check_parent(ready)
        lock = make_lock(ready)
        b03.write_seal(lock, args.output)
        digest = lock["lock_sha256"]
    else:
        check_places(parser, args.results_dir, args.private_dir)
        digest = args.lock_sha256
        read_lock(args.lock, digest, ready)
        inputs = load_inputs(args.source_csv, args.checkpoint_dir, args.tangents,
                             device=args.device, ready=ready, lineage=check_parent(ready))
        report(run_job(
            PLANS[args.stage.upper()], inputs, lock_sha256=digest, code_commit=args.code_commit,
            device=args.device, results=args.results_dir, private=args.private_dir))
    print(f"stage={args.stage} lock_sha256={digest}")
    print(f"torch={torch.__version__} numpy={np.__version__} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
